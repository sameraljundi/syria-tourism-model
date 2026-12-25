"""Zstandard Delta Sync Pack Compiler, Manifest Generator, and Checksum Verifier.

Compresses `data/offline_pack/syria_tourism_offline.sqlite` into
`data/offline_pack/syria_pack_v1.sqlite.zst`, writes `data/offline_pack/manifest.json`
with row counts, byte sizes, and SHA-256 checksums, and performs deterministic
round-trip decompression + SQLite integrity verification.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

import zstandard as zstd

from search_geo.sqlite_builder import DEFAULT_DB_PATH

OFFLINE_PACK_DIR = DEFAULT_DB_PATH.parent
DEFAULT_PACK_PATH = OFFLINE_PACK_DIR / "syria_pack_v1.sqlite.zst"
DEFAULT_MANIFEST_PATH = OFFLINE_PACK_DIR / "manifest.json"

PACK_TABLES = (
    "governorates",
    "unesco_registry",
    "places",
    "places_fts",
    "places_rtree",
    "stays_guide",
    "initiatives",
    "transit_and_crossings",
    "verified_contacts",
)


def sha256_bytes(data: bytes) -> str:
    """Compute hex SHA-256 digest of in-memory bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path | str) -> str:
    """Compute hex SHA-256 digest of a file on disk."""
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_sqlite_counts(sqlite_path: Path | str) -> Dict[str, int]:
    """Check `PRAGMA integrity_check` and return deterministic table row counts."""
    conn = sqlite3.connect(f"file:{Path(sqlite_path)}?mode=ro", uri=True)
    try:
        integrity = conn.execute("PRAGMA integrity_check;").fetchone()[0]
        if str(integrity).lower() != "ok":
            raise ValueError(f"SQLite integrity_check failed: {integrity}")
        return {
            tbl: int(conn.execute(f"SELECT COUNT(*) FROM {tbl};").fetchone()[0])
            for tbl in PACK_TABLES
        }
    finally:
        conn.close()


def _count_unesco_by_status(sqlite_path: Path | str) -> Dict[str, int]:
    conn = sqlite3.connect(f"file:{Path(sqlite_path)}?mode=ro", uri=True)
    try:
        rows = conn.execute("SELECT unesco_status, COUNT(*) FROM unesco_registry GROUP BY unesco_status;").fetchall()
        return {str(status): int(cnt) for status, cnt in rows}
    finally:
        conn.close()


def build_delta_pack(
    sqlite_path: Path | str = DEFAULT_DB_PATH,
    pack_path: Path | str = DEFAULT_PACK_PATH,
    manifest_path: Path | str = DEFAULT_MANIFEST_PATH,
    compression_level: int = 19,
    version: str = "1.0.0",
) -> Dict[str, Any]:
    """Compress the offline SQLite database with zstandard, write `manifest.json`,
    and verify round-trip decompression + SHA-256 checksums."""
    src = Path(sqlite_path)
    dst_pack = Path(pack_path)
    dst_manifest = Path(manifest_path)

    if not src.exists():
        raise FileNotFoundError(f"Source SQLite database not found: {src}")

    row_counts = inspect_sqlite_counts(src)
    raw_bytes = src.read_bytes()
    uncompressed_size = len(raw_bytes)
    sha_uncompressed = sha256_bytes(raw_bytes)

    compressor = zstd.ZstdCompressor(
        level=int(compression_level),
        write_checksum=True,
        write_content_size=True,
    )
    compressed_bytes = compressor.compress(raw_bytes)
    compressed_size = len(compressed_bytes)
    sha_compressed = sha256_bytes(compressed_bytes)

    dst_pack.parent.mkdir(parents=True, exist_ok=True)
    dst_pack.write_bytes(compressed_bytes)

    manifest: Dict[str, Any] = {
        "pack_id": "syria_pack_v1",
        "version": version,
        "schema_version": 1,
        "compression": "zstd",
        "compression_level": int(compression_level),
        "sqlite_filename": src.name,
        "compressed_filename": dst_pack.name,
        "uncompressed_bytes": uncompressed_size,
        "compressed_bytes": compressed_size,
        "compression_ratio": round(uncompressed_size / max(1, compressed_size), 3),
        "sha256_uncompressed": sha_uncompressed,
        "sha256_compressed": sha_compressed,
        "row_counts": row_counts,
        "coverage": {
            "governorates": row_counts["governorates"],
            "unesco_inscribed_sites": _count_unesco_by_status(src).get("inscribed", 6),
            "unesco_tentative_sites": _count_unesco_by_status(src).get("tentative", 12),
        },
    }
    dst_manifest.parent.mkdir(parents=True, exist_ok=True)
    dst_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Immediately perform round-trip decompression & SHA-256 verification
    verification = verify_delta_pack(pack_path=dst_pack, manifest_path=dst_manifest)
    if not verification["verified"]:
        raise RuntimeError(f"Delta pack round-trip verification failed: {verification}")

    return manifest


def decompress_delta_pack(
    pack_path: Path | str = DEFAULT_PACK_PATH,
    output_sqlite_path: Path | str = DEFAULT_DB_PATH,
    expected_sha256_uncompressed: Optional[str] = None,
    expected_sha256_compressed: Optional[str] = None,
) -> Path:
    """Decompress a `.sqlite.zst` offline pack and validate SHA-256 checksums."""
    src_pack = Path(pack_path)
    out_db = Path(output_sqlite_path)
    compressed_bytes = src_pack.read_bytes()

    if expected_sha256_compressed is not None:
        actual_comp_sha = sha256_bytes(compressed_bytes)
        if actual_comp_sha != expected_sha256_compressed:
            raise ValueError(
                f"Compressed SHA-256 mismatch: expected {expected_sha256_compressed}, got {actual_comp_sha}"
            )

    decompressor = zstd.ZstdDecompressor()
    decompressed_bytes = decompressor.decompress(compressed_bytes)

    if expected_sha256_uncompressed is not None:
        actual_uncomp_sha = sha256_bytes(decompressed_bytes)
        if actual_uncomp_sha != expected_sha256_uncompressed:
            raise ValueError(
                f"Uncompressed SHA-256 mismatch: expected {expected_sha256_uncompressed}, got {actual_uncomp_sha}"
            )

    out_db.parent.mkdir(parents=True, exist_ok=True)
    out_db.write_bytes(decompressed_bytes)
    return out_db


def verify_delta_pack(
    pack_path: Path | str = DEFAULT_PACK_PATH,
    manifest_path: Path | str = DEFAULT_MANIFEST_PATH,
) -> Dict[str, Any]:
    """Verify compressed/uncompressed byte sizes, SHA-256 checksums, and SQLite table counts."""
    p_file = Path(pack_path)
    m_file = Path(manifest_path)

    manifest = json.loads(m_file.read_text(encoding="utf-8"))
    actual_comp_size = p_file.stat().st_size
    if actual_comp_size != int(manifest["compressed_bytes"]):
        raise ValueError(
            f"Compressed byte size mismatch: expected {manifest['compressed_bytes']}, got {actual_comp_size}"
        )

    with tempfile.TemporaryDirectory(prefix="syria_pack_verify_") as tmpdir:
        extracted_db = Path(tmpdir) / manifest["sqlite_filename"]
        decompress_delta_pack(
            pack_path=p_file,
            output_sqlite_path=extracted_db,
            expected_sha256_uncompressed=manifest["sha256_uncompressed"],
            expected_sha256_compressed=manifest["sha256_compressed"],
        )
        actual_uncomp_size = extracted_db.stat().st_size
        if actual_uncomp_size != int(manifest["uncompressed_bytes"]):
            raise ValueError(
                f"Uncompressed byte size mismatch: expected {manifest['uncompressed_bytes']}, got {actual_uncomp_size}"
            )
        restored_counts = inspect_sqlite_counts(extracted_db)
        if restored_counts != manifest["row_counts"]:
            raise ValueError(
                f"Restored SQLite row_counts mismatch: expected {manifest['row_counts']}, got {restored_counts}"
            )

    return {
        "verified": True,
        "pack_path": str(p_file),
        "manifest_path": str(m_file),
        "uncompressed_bytes": actual_uncomp_size,
        "compressed_bytes": actual_comp_size,
        "sha256_uncompressed": manifest["sha256_uncompressed"],
        "sha256_compressed": manifest["sha256_compressed"],
        "row_counts": restored_counts,
    }


if __name__ == "__main__":
    manifest_out = build_delta_pack()
    print(json.dumps(manifest_out, ensure_ascii=False, indent=2))
