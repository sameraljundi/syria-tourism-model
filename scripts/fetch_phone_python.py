"""Download the pinned Python runtime that lets the phone page answer without a connection.

Pyodide (Python compiled to WebAssembly) comes from npm and the pydantic wheels from PyPI. Every download must match
its SHA-256 in `web/phone_runtime.json`. The files, about 15 MB, go to `web/pwa/vendor/python/<version>/`, which git
ignores. The Dockerfile runs this script during the build.

Licences: Pyodide MPL-2.0, CPython PSF-2.0, pydantic / pydantic-core / annotated-types / typing-inspection MIT,
typing-extensions PSF-2.0.
"""

from __future__ import annotations

import hashlib
import io
import json
import sys
import tarfile
import urllib.request
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parents[1] / "web"


def _download(url: str, sha256: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as response:
        content = response.read()
    if hashlib.sha256(content).hexdigest() != sha256:
        raise RuntimeError(f"{url} does not match its pinned SHA-256")
    return content


def fetch_phone_python() -> Path:
    pins = json.loads((WEB_DIR / "phone_runtime.json").read_text(encoding="utf-8"))
    folder = WEB_DIR / "pwa" / "vendor" / "python" / pins["version"]
    if folder.exists():
        return folder
    files = {pin["url"].rsplit("/", 1)[1]: _download(pin["url"], pin["sha256"]) for pin in pins["wheels"]}
    with tarfile.open(fileobj=io.BytesIO(_download(pins["pyodide"]["url"], pins["pyodide"]["sha256"]))) as archive:
        for name in pins["pyodide"]["files"]:
            files[name] = archive.extractfile(f"package/{name}").read()
    # Complete or absent: the folder gets its real name only when every file is written
    part = folder.with_name(f"{folder.name}.part")
    part.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (part / name).write_bytes(content)
    part.rename(folder)
    return folder


if __name__ == "__main__":
    try:
        print(f"Phone Python ready in {fetch_phone_python()}")
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
