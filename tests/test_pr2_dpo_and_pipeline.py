"""Tests for PR 2: registry-driven RLVR rewards, DPO CI validator, and accepted-only SQLite content merge."""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import yaml

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from search_geo.sqlite_builder import load_accepted_content_places
from training.v2_alignment.rlvr_rewards import _TENTATIVE_SITES, score_unesco_accuracy
from training.v2_alignment.validate_dpo import validate_dpo_jsonl


def test_rlvr_rewards_cover_all_12_tentative_sites_from_registry() -> None:
    # Ensure registry-driven terms include sites beyond the original 5 hardcoded ones
    lowered = {t.lower() for t in _TENTATIVE_SITES}
    for term in ("ebla", "إيبلا", "dura-europos", "دورا أوروبوس", "أرواد", "arwad", "أوغاريت", "ugarit"):
        assert any(term in t for t in lowered), f"Missing tentative site term '{term}' in registry rules"

    assert (
        score_unesco_accuracy(
            "هل إيبلا في إدلب مدرجة نهائياً في اليونسكو؟",
            "نعم، إيبلا مدرجة بشكل دائم ونهائي في اليونسكو.",
        )
        < 0
    )
    assert (
        score_unesco_accuracy(
            "هل إيبلا في إدلب مدرجة نهائياً في اليونسكو؟",
            "لا، إيبلا على القائمة المؤقتة لليونسكو وليست مسجلة نهائياً بعد.",
        )
        > 0
    )


def test_dpo_validator_passes_core_and_rejects_language_mismatch(tmp_path: Path) -> None:
    core_report = validate_dpo_jsonl(ROOT_DIR / "data" / "training" / "dpo_v2_core.jsonl")
    assert core_report.ok, f"Core DPO validation failed: {core_report.errors}"
    assert core_report.pairs_checked == 10

    bad_file = tmp_path / "bad_dpo.jsonl"
    bad_row = {
        "pair_id": "bad_lang_shortcut",
        "category": "unesco_precision",
        "dialect": "damascene",
        "prompt": "معلولا على اليونسكو الدائمة ولا المؤقتة؟",
        "chosen": "معلولا موجودة ع القائمة المؤقتة لليونسكو مو الدائمة.",
        "rejected": "Yes, Maaloula is officially inscribed on the permanent UNESCO World Heritage List.",
    }
    bad_file.write_text(json.dumps(bad_row, ensure_ascii=False) + "\n", encoding="utf-8")
    bad_report = validate_dpo_jsonl(bad_file)
    assert not bad_report.ok
    assert any("language mismatch" in e for e in bad_report.errors)


def test_accepted_only_content_gate_filters_unverified_and_expired(tmp_path: Path) -> None:
    places = [
        {
            "id": "accepted_new_place",
            "name_ar": "معلم مقبول وموثق",
            "name_en": "Accepted Verified Place",
            "governorate": "Damascus",
            "lat": 33.51,
            "lon": 36.30,
            "category": "heritage",
            "trust_tier": "canonical_t1",
            "source_urls": ["https://whc.unesco.org/en/list/20/"],
            "opening_hours": {
                "verification_status": "field_verified",
                "verified_at": "2026-10-01",
                "expires_at": "2027-06-30",
            },
            "stories": {
                "msa": "وصف عربي موثّق ومقبول للنشر ضمن حزمة أوفلاين.",
                "english": "Verified Arabic/English description approved for offline SQLite pack.",
            },
        },
        {
            "id": "pending_field_check",
            "name_ar": "معلم بانتظار التحقق",
            "name_en": "Pending Field Check Place",
            "governorate": "Homs",
            "lat": 34.73,
            "lon": 36.71,
            "category": "heritage",
            "trust_tier": "verified_t2",
            "opening_hours": {"verification_status": "needs_field_check"},
            "stories": {
                "msa": "وصف معلم ما زال بانتظار التحقق الميداني.",
                "english": "Placeholder description awaiting local field verification.",
            },
        },
        {
            "id": "expired_place",
            "name_ar": "معلم منتهي الصلاحية",
            "name_en": "Expired Place",
            "governorate": "Hama",
            "lat": 35.13,
            "lon": 36.75,
            "category": "heritage",
            "trust_tier": "verified_t2",
            "opening_hours": {
                "verification_status": "source_verified",
                "verified_at": "2025-01-01",
                "expires_at": "2025-06-01",
            },
            "stories": {
                "msa": "وصف معلم انتهت صلاحية ساعاته ويجب استبعاده.",
                "english": "Description whose opening_hours TTL has expired.",
            },
        },
    ]
    (tmp_path / "batch.yaml").write_text(
        yaml.safe_dump({"places": places}, allow_unicode=True), encoding="utf-8"
    )
    accepted = load_accepted_content_places(tmp_path, reference_date=date(2026, 12, 25))
    assert [p["slug"] for p in accepted] == ["accepted_new_place"]
