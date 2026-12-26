"""End-to-end tests for Phase C (`core.retrieval`, `core.crag_gate`, `core.context_compiler`, `SyriaChatService`)."""

from __future__ import annotations

from core.context_compiler import compile_evidence_pack
from core.nlu import analyze_message
from web.chat_service import SyriaChatService


def test_shawarma_aleppo_never_leaks_stadium_or_fake_venue_refusal() -> None:
    svc = SyriaChatService(enable_llm=False)
    res = svc.reply("سن مطاعم شاورما في حلب", dialect="aleppine")
    assert res["crag_verdict"] == "CATEGORY_DISTRICT_FALLBACK"
    assert res["intent"] == "dining_discovery"
    assert "العزيزية" in res["reply"]
    assert "syrian.zone/mishwar" in res["reply"]
    assert "اسمه «شاورما»" not in res["reply"]
    assert "ملعب الحمدانية" not in res["reply"]
    assert "قصر جنبلاط" not in res["reply"]
    for src in res["sources"]:
        assert "ملعب" not in src["name_ar"]
        assert "قصر جنبلاط" not in src["name_ar"]


def test_hama_restaurants_returns_honest_district_note_and_food_only() -> None:
    svc = SyriaChatService(enable_llm=False)
    res = svc.reply("احسن خمس مطاعم في حماه", dialect="damascene")
    assert res["crag_verdict"] == "CATEGORY_DISTRICT_FALLBACK"
    assert "السوق الطويل" in res["reply"] or "العاصي" in res["reply"]
    assert "syrian.zone/mishwar" in res["reply"]
    for src in res["sources"]:
        assert src["source_table"] in ("culinary_districts", "dishes") or "food" in src.get("name_en", "").lower() or "بطرش" in src["name_ar"] or "حلاوة" in src["name_ar"]


def test_umayyad_mosque_alias_hits_damascus_first() -> None:
    svc = SyriaChatService(enable_llm=False)
    res = svc.reply("المسجد الاموي", dialect="damascene")
    assert res["crag_verdict"] == "CORRECT"
    assert res["sources"]
    assert "الأموي" in res["sources"][0]["name_ar"] or "الاموي" in res["sources"][0]["name_ar"]
    assert "Damascus" in res["sources"][0]["governorate"] or "دمشق" in res["sources"][0]["governorate"]


def test_unknown_named_restaurant_abstains_with_zero_pills() -> None:
    svc = SyriaChatService(enable_llm=False)
    res = svc.reply("وين صاير مطعم القمر الأزرق بحلب؟", dialect="damascene")
    assert res["crag_verdict"] == "UNKNOWN_NAMED_ENTITY"
    assert res["sources"] == []
    assert "القمر" in res["reply"]


def test_post_verifier_blocks_llm_shawarma_name_hallucination() -> None:
    svc = SyriaChatService(enable_llm=False)
    turn, frame = analyze_message("سن مطاعم شاورما في حلب")
    pack = compile_evidence_pack(turn, frame)
    bad_llm = "لا أملك معلومات مؤكدة عن مطعم اسمه «شاورما» في حلب."
    fixed = svc._post_verify_llm_output(bad_llm, pack, "aleppine")  # noqa: SLF001
    assert "اسمه «شاورما»" not in fixed
    assert "العزيزية" in fixed
    assert "syrian.zone/mishwar" in fixed


def test_city_commute_routes_and_underspecified_clarification() -> None:
    svc = SyriaChatService(enable_llm=False)
    vague = svc.reply("بدي سرفيس", dialect="damascene")
    assert vague["crag_verdict"] == "CLARIFICATION_NEEDED"
    assert vague["sources"] == []

    specific = svc.reply("كيف روح بالسرفيس من البرامكة للمزة؟", dialect="damascene")
    assert specific["crag_verdict"] == "CORRECT"
    assert specific["sources"]
    assert all(s["source_table"] == "city_transit_routes" for s in specific["sources"])


def test_medical_emergency_override_and_tourism_disclaimer() -> None:
    svc = SyriaChatService(enable_llm=False)
    emerg = svc.reply("عندي ألم شديد بالصدر ونزيف", dialect="damascene")
    assert emerg["crag_verdict"] == "SAFETY_OVERRIDE"
    assert "110" in emerg["reply"]

    med = svc.reply("سياحة علاجية زراعة أسنان في دمشق", dialect="damascene")
    assert med["intent"] == "medical_wellness"
    assert "إخلاء مسؤولية" in med["reply"]
    assert med["sources"] == []
