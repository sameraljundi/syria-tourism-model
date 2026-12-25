"""Tests for PR 1: 4-stage curation gate (schema, pure-Python WebP RIFF, UNESCO IDs, aleppine migration)."""

from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from content.schema import DialectStory, OpeningHours, RichPlaceContent, TrustTier, VerificationStatus
from content.validate import inspect_webp_bytes, load_content_dir, validate_content_dir


def _make_webp(extra_chunk_fourcc: bytes | None = None, payload: bytes = b"test") -> bytes:
    """Build a minimal valid RIFF WEBP binary with an optional extra chunk."""
    chunks = b"VP8 " + struct.pack("<I", 4) + b"\x00\x00\x00\x00"
    if extra_chunk_fourcc:
        padded = payload + (b"\x00" if len(payload) % 2 else b"")
        chunks += extra_chunk_fourcc + struct.pack("<I", len(payload)) + padded
    riff_size = 4 + len(chunks)
    return b"RIFF" + struct.pack("<I", riff_size) + b"WEBP" + chunks


def _minimal_place_dict(**overrides) -> dict:
    base = {
        "id": "test_place",
        "name_ar": "معلم تجريبي",
        "name_en": "Test Landmark",
        "governorate": "Damascus",
        "lat": 33.51,
        "lon": 36.30,
        "category": "heritage",
        "trust_tier": "canonical_t1",
        "source_urls": ["https://whc.unesco.org/en/list/20/"],
        "stories": {
            "msa": "وصف تاريخي عربي كافٍ لاجتياز الحد الأدنى المطلوب للتحقق.",
            "english": "Historical English narrative long enough to pass validation checks.",
        },
    }
    base.update(overrides)
    return base


def test_tier1_requires_source_urls_and_verified_hours_require_ttls() -> None:
    with pytest.raises(ValidationError):
        RichPlaceContent.model_validate(_minimal_place_dict(source_urls=[]))

    with pytest.raises(ValidationError):
        OpeningHours(verification_status=VerificationStatus.SOURCE_VERIFIED)

    with pytest.raises(ValidationError):
        OpeningHours(verification_status=VerificationStatus.FIELD_VERIFIED, verified_at="2026-10-01")

    # needs_field_check is honestly allowed without TTL dates
    oh = OpeningHours(verification_status=VerificationStatus.NEEDS_FIELD_CHECK)
    assert oh.verified_at is None


def test_pure_python_webp_inspector_blocks_exif_xmp_and_oversize() -> None:
    clean = _make_webp()
    assert inspect_webp_bytes(clean) == []

    exif = _make_webp(b"EXIF", b"gps=33.5,36.3")
    assert any("EXIF" in i for i in inspect_webp_bytes(exif))

    xmp = _make_webp(b"XMP ", b"<x:xmpmeta/>")
    assert any("XMP" in i for i in inspect_webp_bytes(xmp))

    big = _make_webp(b"VP8 ", b"\x00" * (41 * 1024))
    assert any("40 KB" in i for i in inspect_webp_bytes(big))

    assert any("header" in i for i in inspect_webp_bytes(b"NOT_A_WEBP_FILE"))


def test_validator_catches_bad_sha_exif_unesco_id_and_legacy_aleppian(tmp_path: Path) -> None:
    img_dir = tmp_path / "img"
    img_dir.mkdir()
    exif_webp = _make_webp(b"EXIF", b"secret")
    (img_dir / "bad.webp").write_bytes(exif_webp)

    place = _minimal_place_dict(
        unesco_id="unesco_fake_site",
        images=[
            {
                "path": "img/bad.webp",
                "credit": "Test Contributor",
                "license": "CC-BY-SA-4.0",
                "sha256": hashlib.sha256(b"wrong").hexdigest(),
            }
        ],
    )
    place["stories"]["aleppian"] = "يا خيو نص بلهجة قديمة لازم يرفضه الفاحص."
    (tmp_path / "bad.yaml").write_text(
        yaml.safe_dump({"places": [place]}, allow_unicode=True), encoding="utf-8"
    )

    # Ensure staging/ is ignored by load_content_dir
    staging = tmp_path / "staging"
    staging.mkdir()
    (staging / "draft.yaml").write_text("places: [invalid", encoding="utf-8")

    report = validate_content_dir(tmp_path)
    assert not report.ok
    joined = "\n".join(report.errors)
    assert "aleppian" in joined
    assert "unesco_fake_site" in joined
    assert "sha256 mismatch" in joined
    assert "EXIF" in joined


def test_live_content_and_staging_pass_pr1_gates() -> None:
    places, _, errors = load_content_dir(ROOT_DIR / "data" / "content")
    assert errors == []
    assert len(places) >= 5
    assert all(p.source_urls for p in places if p.trust_tier == TrustTier.CANONICAL_T1)

    report = validate_content_dir(ROOT_DIR / "data" / "content")
    assert report.ok, f"PR 1 validation failed: {report.errors}"
