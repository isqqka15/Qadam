"""Pre-render the Django app into docs/ for GitHub Pages.

The pages are rendered once here; dynamic requests (route calculation, city
switching) are answered in the browser by the same Django code running in
Pyodide, see docs/pages-backend.js.

Usage: python tools/build_pages.py [--base /Qadam]
"""
import argparse
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SRC = ROOT / "src"

parser = argparse.ArgumentParser()
parser.add_argument("--base", default="/Qadam", help="URL prefix of the Pages site")
args = parser.parse_args()
base = args.base.rstrip("/")

os.environ["DJANGO_SETTINGS_MODULE"] = "project.web.pages_settings"
os.environ["QADAM_PAGES_BASE"] = base
os.environ["QADAM_STATIC_DEMO"] = "1"
os.environ.pop("TWOGIS_API_KEY", None)
sys.path.insert(0, str(SRC))

import django  # noqa: E402

django.setup()

from django.test import Client  # noqa: E402

SCRIPT_TAG = f'<script src="{base}/pages-backend.js" defer></script>\n'
FOOTER = '<footer class="site-footer">Qadam · Culture &amp; TravelTech'
FOOTER_WITH_LINK = (
    FOOTER + f' · <a href="{base}/materials/" style="color:inherit">Материалы IT FEST</a>'
)

client = Client(SERVER_NAME="localhost")
for url_path, target in (("/", "index.html"), ("/walk/", "walk/index.html"), ("/taraz/", "taraz/index.html")):
    response = client.get(url_path)
    assert response.status_code == 200, (url_path, response.status_code)
    html = response.content.decode("utf-8")
    assert FOOTER in html
    html = html.replace(FOOTER, FOOTER_WITH_LINK, 1)
    html = html.replace("</body>", SCRIPT_TAG + "</body>", 1)
    out = DOCS / target
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print("wrote", out.relative_to(ROOT))

archive = DOCS / "py" / "project.zip"
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
    for path in sorted((SRC / "project").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            zf.write(path, path.relative_to(SRC).as_posix())
print("wrote", archive.relative_to(ROOT))
