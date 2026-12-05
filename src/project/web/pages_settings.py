import os

from project.web.settings import *  # noqa: F401,F403


# Settings used to pre-render and serve the app as a static GitHub Pages demo.
SECRET_KEY = "qadam-static-demo"
ALLOWED_HOSTS = ["*"]
FORCE_SCRIPT_NAME = os.environ.get("QADAM_PAGES_BASE") or None
