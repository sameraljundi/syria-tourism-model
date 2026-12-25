"""Fetch & compress Wikimedia Commons thumbnails to <= 40 KB EXIF-stripped WebP files.

Reads `wikimedia_image_candidates*.csv` from staging, downloads thumbnails for the requested
place IDs, strips all metadata (`cwebp -metadata none`), verifies every output with
`content/validate.py#inspect_webp_bytes()`, and writes an attribution manifest with SHA-256 hashes.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from content.validate import inspect_webp_bytes

STAGING_DIR = ROOT_DIR / "data" / "content" / "staging"
DEFAULT_OUT_DIR = ROOT_DIR / "data" / "content" / "media"
MAX_WEBP_BYTES = 40 * 1024
USER_AGENT = "SyriaTourismAI-OfflineGuide/2.2 (open-heritage-pack; educational)"

# Map CSV IDs to places_core.yaml IDs where naming differs slightly
CORE_ID_ALIAS: Dict[str, str] = {
    "ugarit_tell_shamra": "ugarit_ras_shamra",
    "ancient_city_of_bosra": "bosra_roman_theatre",
    "palmyra_archaeological_site": "palmyra_tadmur",
}


def _load_candidates() -> Dict[str, Dict[str, str]]:
    out: Dict[str, Dict[str, str]] = {}
    csv_files = [
        STAGING_DIR / "places_tours" / "wikimedia_image_candidates.csv",
        STAGING_DIR / "places_batch_02" / "wikimedia_image_candidates_batch02.csv",
    ]
    for path in csv_files:
        if not path.exists():
            continue
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                raw_id = (row.get("place_id") or "").strip()
                if not raw_id:
                    continue
                canonical_id = CORE_ID_ALIAS.get(raw_id, raw_id)
                out.setdefault(canonical_id, {**row, "canonical_id": canonical_id})
    return out


def _resolve_thumb_url(commons_page_url: str, width: int = 640) -> str:
    parsed = urllib.parse.urlparse(commons_page_url)
    title = urllib.parse.unquote(parsed.path.split("/wiki/")[-1])
    api_url = (
        "https://commons.wikimedia.org/w/api.php?"
        + urllib.parse.urlencode(
            {
                "action": "query",
                "titles": title,
                "prop": "imageinfo",
                "iiprop": "url|size",
                "iiurlwidth": str(width),
                "format": "json",
            }
        )
    )
    req = urllib.request.Request(api_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    pages = data.get("query", {}).get("pages", {})
    for p in pages.values():
        infos = p.get("imageinfo") or []
        if infos:
            return infos[0].get("thumburl") or infos[0].get("url") or ""
    raise RuntimeError(f"Could not resolve thumbnail URL for {commons_page_url}")


def _download_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def _compress_to_webp(src_path: Path, dst_path: Path) -> bytes:
    for width, quality in ((640, 68), (560, 60), (480, 52), (400, 44)):
        proc = subprocess.run(
            [
                "cwebp",
                "-quiet",
                "-metadata",
                "none",
                "-resize",
                str(width),
                "0",
                "-q",
                str(quality),
                str(src_path),
                "-o",
                str(dst_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"cwebp failed: {proc.stderr.strip()}")
        raw = dst_path.read_bytes()
        if len(raw) <= MAX_WEBP_BYTES:
            return raw
    raise RuntimeError(f"Could not compress {src_path.name} under {MAX_WEBP_BYTES} bytes")


def main() -> int:
    ap = argparse.ArgumentParser(description="Fetch Wikimedia Commons <=40KB WebP thumbnails")
    ap.add_argument(
        "--ids",
        nargs="+",
        default=[
            "umayyad_mosque_damascus",
            "citadel_of_aleppo",
            "bosra_roman_theatre",
            "palmyra_tadmur",
            "ugarit_ras_shamra",
        ],
    )
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = ap.parse_args()

    candidates = _load_candidates()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest: List[Dict[str, object]] = []
    errors: List[Dict[str, str]] = []

    with tempfile.TemporaryDirectory(prefix="syria_webp_") as tmp:
        tmp_dir = Path(tmp)
        for pid in args.ids:
            cand = candidates.get(pid)
            if not cand:
                errors.append({"place_id": pid, "error": "Not found in wikimedia CSVs"})
                continue
            page_url = cand["wikimedia_page_url"].strip()
            try:
                thumb_url = _resolve_thumb_url(page_url, width=640)
                img_bytes = _download_bytes(thumb_url)
                src = tmp_dir / f"{pid}.jpg"
                src.write_bytes(img_bytes)
                dst = args.out_dir / f"{pid}.webp"
                webp_bytes = _compress_to_webp(src, dst)
                issues = inspect_webp_bytes(webp_bytes)
                if issues:
                    dst.unlink(missing_ok=True)
                    raise RuntimeError(f"WebP validation failed: {issues}")
                sha = hashlib.sha256(webp_bytes).hexdigest()
                manifest.append(
                    {
                        "place_id": pid,
                        "path": f"media/{pid}.webp",
                        "size_bytes": len(webp_bytes),
                        "sha256": sha,
                        "credit": cand.get("author_credit", "Wikimedia Commons").strip(),
                        "license": cand.get("license", "CC-BY-SA").strip(),
                        "source_url": page_url,
                    }
                )
                print(f"OK   {pid}.webp ({len(webp_bytes):,} B, sha256={sha[:12]}...)")
            except Exception as exc:
                errors.append({"place_id": pid, "error": str(exc)})
                print(f"ERR  {pid}: {exc}", file=sys.stderr)

    manifest_path = args.out_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps({"count": len(manifest), "images": manifest, "errors": errors}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Manifest saved: {manifest_path} ({len(manifest)} ok, {len(errors)} errors)")
    return 0 if manifest else 1


if __name__ == "__main__":
    raise SystemExit(main())
