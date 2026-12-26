"""Tests for Phase D (`core.generation` NarrationPort + Post-Verifier + `content.schema_v3`)."""

from __future__ import annotations

from datetime import date

import pytest

from content.schema_v3 import (
    CulinaryDistrictRecord,
    FaithHeritageRecord,
    MedicalFacilityVerifiedRecord,
)
from core.context_compiler import compile_evidence_pack
from core.generation import (
    DeterministicNarrationAdapter,
    get_gbnf_json_schema,
    post_verify_output,
)
from core.nlu import analyze_message


def test_deterministic_narration_adapter_and_gbnf_schema() -> None:
    schema = get_gbnf_json_schema()
    assert "properties" in schema and "reply" in schema["properties"]

    turn, frame = analyze_message("سن مطاعم شاورما في حلب")
    pack = compile_evidence_pack(turn, frame)
    out = DeterministicNarrationAdapter().narrate(pack, dialect="aleppine")
    assert out.backend == "rag_deterministic"
    assert out.post_verified is True
    assert "العزيزية" in out.reply
    assert "اسمه «شاورما»" not in out.reply


def test_post_verifier_scrubs_ungrounded_mobile_and_enforces_medical_disclaimer() -> None:
    turn, frame = analyze_message("سياحة علاجية زراعة أسنان في دمشق")
    pack = compile_evidence_pack(turn, frame)
    bad_med = "يمكنك التواصل مع العيادة على 0991234567 للحجز."
    out = post_verify_output(bad_med, pack, dialect="damascene", backend="test_llm")
    assert "medical_disclaimer_enforced" in out.verifier_overrides
    assert "إخلاء مسؤولية" in out.reply

    t2, f2 = analyze_message("المسجد الاموي")
    p2 = compile_evidence_pack(t2, f2)
    leaked = "الجامع الأموي في دمشق. اتصل على 0991234567 أو لبيك +963934137137"
    o2 = post_verify_output(leaked, p2, dialect="damascene", backend="test_llm")
    assert "ungrounded_mobile_redacted" in o2.verifier_overrides
    assert "0991234567" not in o2.reply
    assert "+963934137137" in o2.reply


def test_v3_schemas_enforce_aleppine_and_90_day_medical_ttl() -> None:
    with pytest.raises(ValueError, match="aleppine"):
        CulinaryDistrictRecord(
            id="test_alp",
            name_ar="العزيزية",
            name_en="Al-Aziziyah",
            governorate="Aleppo",
            region_cluster="aleppian",  # forbidden legacy typo!
            summary_ar="منطقة مطاعم وشاورما في حلب.",
            summary_en="Dining and shawarma district in Aleppo.",
        )

    faith = FaithHeritageRecord(
        id="jobar_synagogue_ctx",
        name_ar="سياق كنيس جوبر التاريخي",
        name_en="Jobar Synagogue Historical Context",
        governorate="Damascus",
        region_cluster="damascene",
        faith_tradition="jewish",
        summary_ar="سياق تاريخي وتراثي يتطلب التحقق الميداني من حالة الحفظ والوصول.",
        summary_en="Historical context requiring field check on conservation and access.",
    )
    assert faith.faith_tradition == "jewish"

    # Medical facility >90 day TTL MUST fail validation!
    with pytest.raises(ValueError, match="90 days"):
        MedicalFacilityVerifiedRecord(
            id="bad_ttl_clinic",
            name_ar="عيادة مثال",
            name_en="Example Clinic",
            governorate="Damascus",
            region_cluster="damascene",
            specialty="dental",
            licensing_authority="Damascus Dental Syndicate",
            license_id="LIC-123",
            verified_by_human=True,
            verification_status="license_verified",
            verified_at=date(2026, 1, 1),
            expires_at=date(2026, 6, 1),  # 151 days > 90!
            summary_ar="عيادة مرخصة للاختبار فقط لا غير.",
            summary_en="Test licensed clinic record only.",
        )
