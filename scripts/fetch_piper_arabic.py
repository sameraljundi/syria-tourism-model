"""Download an interim open-source Piper Arabic voice (ar_JO-kareem-medium) for Linux servers.

NOTE: This Levantine/Jordanian-Arabic CC-licensed voice is ONLY an interim cross-platform
server fallback until our consented Syrian voice-actor Piper/VITS checkpoint is trained
using `docs/SYRIAN_VOICE_COLLECTION_PROTOCOL.md`.
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_OUT_DIR = ROOT_DIR / "audio" / "models"
BASE_URL = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
    "ar/ar_JO/kareem/medium"
)
FILES = (
    "ar_JO-kareem-medium.onnx",
    "ar_JO-kareem-medium.onnx.json",
)


def fetch_piper_voice(out_dir: Path = DEFAULT_OUT_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    downloaded: list[Path] = []
    for fname in FILES:
        dest = out_dir / fname
        if dest.exists() and dest.stat().st_size > 100:
            print(f"Already exists: {dest} ({dest.stat().st_size:,} bytes)")
            downloaded.append(dest)
            continue
        url = f"{BASE_URL}/{fname}"
        print(f"Downloading {url} -> {dest} ...")
        req = urllib.request.Request(url, headers={"User-Agent": "syria-tourism-model/2.2"})
        with urllib.request.urlopen(req, timeout=120) as resp, dest.open("wb") as fh:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                fh.write(chunk)
        print(f"Saved {dest} ({dest.stat().st_size:,} bytes)")
        downloaded.append(dest)
    return downloaded


def main() -> int:
    ap = argparse.ArgumentParser(description="Fetch interim Piper Arabic ONNX voice for Linux TTS")
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = ap.parse_args()
    try:
        fetch_piper_voice(args.out_dir)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
