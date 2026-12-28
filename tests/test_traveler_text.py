"""Record texts as travelers see them: no index notes, no machine tags, Arabic names in Arabic sentences."""

from __future__ import annotations

import re
import sqlite3

import pytest

from core.context_compiler.traveler_text import safety_note, site_danger_note, traveler_text, visit_note
from search_geo.sqlite_builder import DEFAULT_DB_PATH

INDEX_NOTE_RE = re.compile(r"هذا السجل|هذا الكيان|وليست? فندق|محافظة [A-Z]|\[[a-z]+_|Rural Damascus|(?i:not an? hotel)")


def test_no_summary_shows_index_notes_or_becomes_empty() -> None:
    conn = sqlite3.connect(DEFAULT_DB_PATH)
    try:
        summaries = [s for row in conn.execute("SELECT summary_ar, summary_en FROM catalog_index") for s in row if s]
    finally:
        conn.close()
    shown = [traveler_text(s) for s in summaries]
    assert len(shown) > 1500
    assert all(shown)
    assert [s for s in shown if INDEX_NOTE_RE.search(s)] == []


@pytest.mark.parametrize(
    "text",
    [
        "تستغرق الرحلة نحو 2.5–3 ساعات إلى حماة، ونحو 4.5 ساعات إلى حلب.",
        "دمشق وليست حلب. المتحف وليس القلعة.",
        "كنيسة القديس جاورجيوس (source: syrian.zone / Mishwar)",
        "Bosra is in Daraa, not Basra in Iraq. Open 9.5 months a year.",
    ],
)
def test_ordinary_text_is_unchanged(text: str) -> None:
    assert traveler_text(text) == text


def test_notes_are_removed_and_facts_stay() -> None:
    text = (
        "متحف تدمر هو متحف الموقع. يقع في محافظة Homs في سوريا. "
        "يُصنّف هذا السجل ضمن المتاحف والتراث الثقافي وليس فندقاً أو مطعماً أو منشأة سكنية."
    )
    assert traveler_text(text) == "متحف تدمر هو متحف الموقع. يقع في محافظة حمص في سوريا."


def test_every_warning_status_in_the_pack_has_words() -> None:
    conn = sqlite3.connect(DEFAULT_DB_PATH)
    try:
        statuses = {
            row[0]
            for table in ("museums", "archaeological_sites", "faith_sites", "historic_hammams", "souqs_and_khans")
            for row in conn.execute(f"SELECT DISTINCT conservation_access_status FROM {table}")
        }
        dangers = [r[0] for r in conn.execute("SELECT safety_advisory FROM nature_trails WHERE safety_advisory LIKE '%UXO%'")]
    finally:
        conn.close()
    without_words = {s for s in statuses if not all(visit_note(s))}
    assert without_words == {"open_to_visitors", "operating_bathhouse", "museum_or_cultural_venue"}
    assert dangers and all("مخلفات حرب" in safety_note(d) for d in dangers)


def test_farmland_borders_are_not_a_border_zone() -> None:
    note = "Stay on dirt tracks bordering farmland; avoid paved roads."
    assert safety_note(note) == note


def test_every_archaeological_danger_has_arabic_words() -> None:
    conn = sqlite3.connect(DEFAULT_DB_PATH)
    try:
        sites = dict(conn.execute("SELECT name_ar, safety_advisory FROM archaeological_sites"))
    finally:
        conn.close()
    # Read one by one: these advisories ask for a check on site, or name no danger
    without_danger = {
        "قلعة دمشق", "أسوار دمشق القديمة وباب شرقي", "تل أسود الأثري", "قلعة حماة", "الرقة - الرافقة (المدينة العباسية)",
        "برج صافيتا (شاستيل بلان)", "قلعة طرطوس (المدينة الصليبية المحصنة)", "قلعة جزيرة أرواد",
    }
    assert {name for name, advisory in sites.items() if not site_danger_note(advisory)} == without_danger
    mined = [a for a in sites.values() if re.search("UXO|ordnance|remnants of war", a) and "no active UXO" not in a and "low UXO" not in a]
    assert len(mined) >= 15
    assert all("مخلفات حرب" in site_danger_note(a) and "remnants of war" in site_danger_note(a, is_en=True) for a in mined)
