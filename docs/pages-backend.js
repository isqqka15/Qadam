// Runs the Django app in the browser (Pyodide) so the static GitHub Pages
// demo can answer the same fetch() requests as the local server.
(() => {
  const script = document.currentScript;
  const root = new URL(".", script.src);
  const basePath = root.pathname.replace(/\/$/, "");
  const PYODIDE_URL = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
  const WHEELS = ["asgiref-3.13.0-py3-none-any.whl", "sqlparse-0.6.1-py3-none-any.whl", "django-6.1.4-py3-none-any.whl"];
  const APP_PATHS = new Set(["/", "/walk/", "/taraz/"]);
  const originalFetch = window.fetch.bind(window);

  const PY_SETUP = `
import json, os, sys
sys.path.insert(0, "/app")
os.environ["DJANGO_SETTINGS_MODULE"] = "project.web.pages_settings"
os.environ["QADAM_PAGES_BASE"] = BASE
os.environ["QADAM_STATIC_DEMO"] = "1"
os.environ.pop("TWOGIS_API_KEY", None)
import django
django.setup()
from django.test import Client
from django.urls import set_script_prefix
_client = Client(SERVER_NAME="localhost")

def handle(method, path, body, content_type):
    set_script_prefix(BASE + "/")
    extra = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
    if method == "POST":
        response = _client.generic("POST", path, body, content_type=content_type, **extra)
    else:
        response = _client.get(path, **extra)
    return json.dumps({
        "status": response.status_code,
        "body": response.content.decode("utf-8"),
        "type": response["Content-Type"],
    })
`;

  let bootPromise = null;
  let toast = null;

  function showToast(text) {
    if (!toast) {
      toast = document.createElement("div");
      toast.setAttribute("role", "status");
      toast.style.cssText =
        "position:fixed;right:12px;bottom:12px;z-index:60;max-width:320px;padding:10px 14px;" +
        "border-radius:10px;background:#12354f;color:#fff;font:14px/1.4 system-ui;box-shadow:0 6px 24px rgba(0,0,0,.3)";
      document.body.appendChild(toast);
    }
    toast.textContent = text;
  }

  function hideToast() {
    if (toast) toast.remove();
    toast = null;
  }

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const el = document.createElement("script");
      el.src = src;
      el.onload = resolve;
      el.onerror = () => reject(new Error("Не удалось загрузить " + src));
      document.head.appendChild(el);
    });
  }

  function boot() {
    if (!bootPromise) {
      bootPromise = (async () => {
        await loadScript(PYODIDE_URL + "pyodide.js");
        const pyodide = await loadPyodide({ indexURL: PYODIDE_URL });
        await pyodide.loadPackage("micropip");
        const micropip = pyodide.pyimport("micropip");
        await micropip.install(WHEELS.map((name) => new URL("py/" + name, root).href), { deps: false });
        const archive = await (await originalFetch(new URL("py/project.zip", root))).arrayBuffer();
        pyodide.unpackArchive(archive, "zip", { extractDir: "/app" });
        pyodide.globals.set("BASE", basePath);
        await pyodide.runPythonAsync(PY_SETUP);
        return pyodide.globals.get("handle");
      })();
      bootPromise.catch((error) => {
        console.error(error);
        bootPromise = null;
      });
    }
    return bootPromise;
  }

  window.fetch = async function (input, init = {}) {
    const url = new URL(input instanceof Request ? input.url : String(input), location.href);
    const relative =
      url.origin === location.origin && url.pathname.startsWith(basePath + "/")
        ? url.pathname.slice(basePath.length)
        : null;
    if (!relative || !APP_PATHS.has(relative)) return originalFetch(input, init);

    const signal = init.signal;
    const abortError = () => new DOMException("Aborted", "AbortError");
    if (signal && signal.aborted) throw abortError();

    const method = (init.method || "GET").toUpperCase();
    let body = "";
    if (init.body instanceof FormData) body = new URLSearchParams(init.body).toString();
    else if (init.body) body = String(init.body);

    showToast("Запускаю Django в браузере — первый раз это занимает 10–20 секунд…");
    let handle;
    try {
      handle = await boot();
    } catch (error) {
      showToast("Не удалось запустить движок. Проверьте интернет и обновите страницу.");
      throw error;
    }
    if (signal && signal.aborted) throw abortError();

    const result = JSON.parse(handle(method, relative + url.search, body, "application/x-www-form-urlencoded"));
    hideToast();
    if (signal && signal.aborted) throw abortError();
    return new Response(result.body, {
      status: result.status,
      headers: { "Content-Type": result.type },
    });
  };

  window.addEventListener("load", () => {
    const warmUp = () => boot().catch(() => {});
    if ("requestIdleCallback" in window) requestIdleCallback(warmUp, { timeout: 3000 });
    else setTimeout(warmUp, 1500);
  });
})();
