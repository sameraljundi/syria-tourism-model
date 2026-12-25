"""Tests for Phase 1 rich editorial content schemas and validators."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from content.validate import load_content_dir, validate_content_dir

CONTENT_DIR = Path(__file__).resolve().parent.parent / "data" / "content"


def test_seed_content_dir_is_valid() -> None:
    report = validate_content_dir(CONTENT_DIR, reference_date=date(2026, 11, 1))
    assert report.ok, f"Unexpected validation errors: {report.errors}"
    assert report.places_loaded >= 5
    assert report.tours_loaded >= 1
    assert report.warnings == []


def test_expired_volatile_fact_triggers_warning() -> None:
    report = validate_content_dir(CONTENT_DIR, reference_date=date(2028, 1, 1))
    assert report.ok
    assert any("expired on" in w for w in report.warnings)


def test_pii_and_script_injection_rejected(tmp_path: Path) -> None:
    bad_yaml = tmp_path / "bad.yaml"
    bad_yaml.write_text(
        """
places:
  - id: bad_place
    name_ar: مكان تجريبي
    name_en: Bad Test Place
    governorate: Damascus
    lat: 33.51
    lon: 36.30
    category: heritage
    stories:
      msa: تواصل مع الدليل على الرقم 0933123456 <script>alert(1)</script> للمزيد من التفاصيل.
      english: This is a long enough English story for schema validation purposes.
""",
        encoding="utf-8",
    )
    report = validate_content_dir(tmp_path)
    assert not report.ok
    assert any("mobile number" in err for err in report.errors)
    assert any("unsafe HTML/script" in err for err in report.errors)


def test_loaded_places_have_dialects_and_bounds() -> None:
    places, tours, errors = load_content_dir(CONTENT_DIR)
    assert errors == []
    damascus = next(p for p in places if p.id == "umayyad_mosque_damascus")
    assert damascus.stories.damascene is not None
    assert len(tours[0].stops) >= 2
