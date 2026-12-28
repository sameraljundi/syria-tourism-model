"""The chat engine packed for the phone page, so it answers full questions without a connection.

The phone runs the same Python files as the server, inside the browser, on Pyodide (Python compiled to
WebAssembly). There is no second copy of the search or safety logic to keep in step.

- `phone_runtime.json` pins the runtime files. `scripts/fetch_phone_python.py` downloads them.
- `build_engine_zip()` packs the engine's source from this running version of the app.
- `web/pwa/phone_engine_core.js` starts both in the browser.
"""

from __future__ import annotations

import io
import json
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterator, Optional

ROOT_DIR = Path(__file__).resolve().parents[1]
RUNTIME_PINS_PATH = Path(__file__).with_name("phone_runtime.json")
RUNTIME_DIR = Path(__file__).resolve().parent / "pwa" / "vendor" / "python"
RUNTIME_URL = "/static/vendor/python"

# What `web.chat_service` imports outside `core/`
_ENGINE_FILES = (
    "audio/gazetteer_hotwords.py",
    "planner/crowd_timing.py",
    "search_geo/arabic_normalizer.py",
    "search_geo/query_engine.py",
    "web/chat_service.py",
)


def runtime_manifest() -> Optional[Dict[str, Any]]:
    """Where the phone finds the Python runtime, or None when it was not downloaded to this server."""
    version = json.loads(RUNTIME_PINS_PATH.read_text(encoding="utf-8"))["version"]
    folder = RUNTIME_DIR / version
    if not folder.is_dir():
        return None
    return {
        "version": version,
        "base_url": f"{RUNTIME_URL}/{version}/",
        "files": sorted(path.name for path in folder.iterdir()),
    }


def _engine_sources() -> Iterator[str]:
    for path in sorted((ROOT_DIR / "core").rglob("*")):
        if path.suffix in (".py", ".json"):
            yield path.relative_to(ROOT_DIR).as_posix()
    yield from _ENGINE_FILES


@lru_cache(maxsize=1)
def build_engine_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in _engine_sources():
            archive.write(ROOT_DIR / name, name)
        # The real `__init__` files of these packages load server-only modules (FastAPI, Pillow, the pack builder)
        for package in sorted({name.split("/")[0] for name in _ENGINE_FILES}):
            archive.writestr(f"{package}/__init__.py", "")
    return buffer.getvalue()
