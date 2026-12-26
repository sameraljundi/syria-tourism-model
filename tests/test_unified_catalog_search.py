"""Regression tests for unified `catalog_fts`, `ة ↔ ه` normalization, and cross-table NAMED_ENTITY resolution."""

from __future__ import annotations

from core.context_compiler.compiler import compile_evidence_pack
from core.nlu.router import analyze_message


def test_spoken_qahwat_al_nofara_resolves_to_evening_zones_first() -> None:
    turn, frame = analyze_message("قهوه النوفره")
    assert frame.entity_resolution_type == "NAMED_ENTITY"
    assert frame.named_entity_candidate is not None
    pack = compile_evidence_pack(turn, frame)
    assert pack.crag_verdict == "CORRECT"
    assert pack.filtered_ui_sources
    top = pack.filtered_ui_sources[0]
    assert top["source_table"] == "evening_zones"
    assert "النوفرة" in top["name_ar"]


def test_cross_table_named_entities_with_teh_marbuta_variants() -> None:
    cases = [
        ("حمام نور الدين", "historic_hammams", "نور الدين"),
        ("كراج السومريه", "pullman_terminals", "السومرية"),
        ("خان اسعد باشا", ("places", "souqs_and_khans"), "أسعد باشا"),
        ("قلعه جعبر", ("places", "archaeological_sites"), "جعبر"),
        ("نجارة النواعير", "artisan_crafts", "النواعير"),
    ]
    for query, expected_tables, expected_substr in cases:
        turn, frame = analyze_message(query)
        pack = compile_evidence_pack(turn, frame)
        assert pack.crag_verdict == "CORRECT", f"{query} -> {pack.crag_verdict} ({pack.reason})"
        assert pack.filtered_ui_sources, f"No sources for {query}"
        tables = (expected_tables,) if isinstance(expected_tables, str) else expected_tables
        assert any(
            (s["source_table"] in tables and expected_substr in s["name_ar"])
            for s in pack.filtered_ui_sources
        ), f"{query} returned {pack.filtered_ui_sources}"


def test_category_queries_and_fake_venues_still_safe() -> None:
    # Food category query must NEVER turn into a fake restaurant name
    t1, f1 = analyze_message("سن مطاعم شاورما في حلب")
    assert f1.entity_resolution_type == "CATEGORY_QUERY"
    p1 = compile_evidence_pack(t1, f1)
    assert p1.crag_verdict == "CATEGORY_DISTRICT_FALLBACK"

    # Specialty coffee must stay CATEGORY_QUERY (not NAMED_ENTITY named "مختصة")
    _, f2 = analyze_message("قهوة مختصة بدمشق")
    assert f2.entity_resolution_type == "CATEGORY_QUERY"

    # Fake restaurant name must still abstain cleanly as UNKNOWN_NAMED_ENTITY
    t3, f3 = analyze_message("وين صاير مطعم القمر الأزرق بحلب؟")
    p3 = compile_evidence_pack(t3, f3)
    assert p3.crag_verdict == "UNKNOWN_NAMED_ENTITY"
    assert p3.filtered_ui_sources == []

    # Fake cafe name must also abstain cleanly
    t4, f4 = analyze_message("مقهى سحابة الأرز بدمشق")
    p4 = compile_evidence_pack(t4, f4)
    assert p4.crag_verdict == "UNKNOWN_NAMED_ENTITY"
    assert p4.filtered_ui_sources == []
