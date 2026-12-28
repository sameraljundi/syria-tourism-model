"""What a traveler gets back: places instead of dictionary entries, restaurants for restaurant questions."""

from __future__ import annotations

import sqlite3

import pytest

from core.governorates import GOVERNORATE_NAMES
from search_geo.sqlite_builder import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

DICTIONARY_TABLES = {"syrian_lexicon", "syrian_street_slang"}


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _names(out: dict) -> list[str]:
    return [s["name_ar"] for s in out["sources"]]


def test_dictionary_entries_are_not_in_the_place_catalogue() -> None:
    conn = sqlite3.connect(DEFAULT_DB_PATH)
    try:
        tables = {row[0] for row in conn.execute("SELECT DISTINCT source_table FROM catalog_index")}
        spellings = conn.execute("SELECT COUNT(*) FROM syrian_lexicon").fetchone()[0]
    finally:
        conn.close()
    assert tables.isdisjoint(DICTIONARY_TABLES)
    assert spellings > 1000, "the dictionary itself must stay in the pack: search uses it to read spellings"


def test_transit_routes_use_the_14_governorate_ids() -> None:
    conn = sqlite3.connect(DEFAULT_DB_PATH)
    try:
        ids = {row[0] for row in conn.execute("SELECT DISTINCT governorate_id FROM city_transit_routes")}
    finally:
        conn.close()
    assert ids <= set(GOVERNORATE_NAMES) | {"nationwide"}


@pytest.mark.parametrize("question", ["qal3et el 7osn", "وين بتقع قلعة الحصن؟", "قلعه الحصن"])
def test_crac_des_chevaliers_comes_first_and_is_in_homs(service: SyriaChatService, question: str) -> None:
    first = service.reply(question, dialect="damascene")["sources"][0]
    assert "الحصن" in first["name_ar"]
    assert (first["governorate"], first["governorate_ar"]) == ("Homs", "حمص")


@pytest.mark.parametrize("question", ["قلعة حلب", "نواعير حماة", "سوق الحميدية", "شو في بالسويداء؟", "معلولا"])
def test_every_source_shows_a_governorate_not_a_dialect_region(service: SyriaChatService, question: str) -> None:
    allowed_ar = {ar for ar, _ in GOVERNORATE_NAMES.values()} | {"سوريا"}
    allowed_en = {en for _, en in GOVERNORATE_NAMES.values()} | {"Syria"}
    sources = service.reply(question, dialect="damascene")["sources"]
    assert sources
    assert {s["governorate_ar"] for s in sources} <= allowed_ar
    assert {s["governorate"] for s in sources} <= allowed_en


@pytest.mark.parametrize("city", ["حلب", "دمشق", "حماة", "حمص", "اللاذقية"])
def test_restaurant_question_returns_places_to_eat(service: SyriaChatService, city: str) -> None:
    out = service.reply(f"مطاعم {city}", dialect="damascene")
    assert out["sources"], city
    conn = sqlite3.connect(DEFAULT_DB_PATH)
    try:
        category = dict(conn.execute("SELECT slug, category FROM places"))
    finally:
        conn.close()
    for source in out["sources"]:
        if source["source_table"] == "places":
            assert any(k in category[source["slug"]] for k in ("food", "restaurant", "cafe", "sweet")), source
        else:
            assert source["source_table"] in ("evidence_rankings", "culinary_districts", "evening_zones"), source


def test_only_rankings_allowed_on_screen_are_shown(service: SyriaChatService) -> None:
    conn = sqlite3.connect(DEFAULT_DB_PATH)
    try:
        hidden = {
            row[0]
            for row in conn.execute(
                "SELECT name_ar FROM evidence_rankings GROUP BY name_ar HAVING "
                "SUM(surface_policy IN ('eligible_top5', 'show_with_disclaimer_[تحقّق محلياً]')) = 0"
            )
        }
    finally:
        conn.close()
    assert hidden, "the pack should hold rankings that must stay hidden"
    for _, (ar, _) in GOVERNORATE_NAMES.items():
        for question in (f"مطاعم {ar}", ar):
            ranked = {s["name_ar"] for s in service.reply(question)["sources"] if s["source_table"] == "evidence_rankings"}
            assert ranked.isdisjoint(hidden), question


def test_word_meaning_question_is_answered_from_the_dictionary(service: SyriaChatService) -> None:
    for question, word in (("شو يعني تكرم عينك؟", "تكرم عينك"), ("what does yalla mean?", "يلا")):
        out = service.reply(question, dialect="damascene", debug=True)
        assert out["debug_trace"]["crag_reason"] == "dictionary_meaning", question
        assert word in out["reply"], question


def test_unknown_word_does_not_get_the_meaning_of_the_question_words(service: SyriaChatService) -> None:
    assert service.reply("شو يعني زنقليطة؟", dialect="damascene")["sources"] == []


def test_a_word_inside_a_longer_word_is_not_a_match(service: SyriaChatService) -> None:
    """"ولد" (a boy) must not bring up Khalid ibn al-Walid stadium."""
    assert not any("الوليد" in name for name in _names(service.reply("ولد زغير بيحب الرسم")))


def test_unknown_restaurant_is_not_replaced_by_another_place(service: SyriaChatService) -> None:
    out = service.reply("وين صاير مطعم القمر الأزرق بحلب؟", dialect="damascene")
    assert out["crag_verdict"] == "UNKNOWN_NAMED_ENTITY"
    assert out["sources"] == []
