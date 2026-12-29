"""What a traveler gets back: places instead of dictionary entries, restaurants for restaurant questions."""

from __future__ import annotations

import sqlite3

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.retrieval.lexicon import record_names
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


# --- The best record for a named place comes first ---

IMPORTED_TIERS = ("SOURCE_SYRIAN_ZONE", "SOURCE_PLEIADES")


@pytest.mark.parametrize("question", ["شو في بتدمر؟", "تدمر", "آثار تدمر", "وين قوس النصر بتدمر؟", "is Palmyra open?"])
def test_palmyra_answer_says_which_monuments_were_destroyed(service: SyriaChatService, question: str) -> None:
    out = service.reply(question, dialect="damascene")
    slugs = [s["slug"] for s in out["sources"]]
    assert slugs[0] == "site_of_palmyra"
    assert "sz_mishwar_48" not in slugs, "the short import lists the destroyed arch as a sight"
    said = "The triumphal arch and the temples of Bel and Baalshamin were destroyed in 2015" if question.isascii() else "دُمّر قوس النصر ومعبدا بل وبعلشمين عام 2015"
    assert said in out["reply"]


def test_list_of_a_governorate_describes_places_with_verified_records(service: SyriaChatService) -> None:
    reply = service.reply("شو في بحمص؟", dialect="damascene")["reply"]
    assert "تدمر — حمص، نحو 144 كم من مدينة حمص (يونسكو: مسجل رسمياً 1980)" in reply
    assert "دُمّر قوس النصر" in reply


def test_a_verified_place_is_never_lost_behind_an_import(service: SyriaChatService) -> None:
    conn = sqlite3.connect(DEFAULT_DB_PATH)
    try:
        verified = conn.execute(
            "SELECT slug, name_ar, aliases_ar FROM places "
            "WHERE trust_tier = 'T1_OFFICIAL_VERIFIED' AND category != 'governorate_hub'"
        ).fetchall()
        imported = {r[0] for r in conn.execute("SELECT slug FROM places WHERE trust_tier IN (?, ?)", IMPORTED_TIERS)}
    finally:
        conn.close()
    behind_import = []
    for _slug, name_ar, aliases_ar in verified:
        own_names = [" ".join(key) for key, is_own in record_names(name_ar, aliases_ar.split("|")) if is_own]
        for name in {min(own_names, key=len), max(own_names, key=len)}:
            sources = service.reply(f"شو بتعرف عن {name}؟", dialect="damascene")["sources"]
            if sources and sources[0]["slug"] in imported:
                behind_import.append((name, sources[0]["slug"]))
    assert len(verified) > 60
    assert behind_import == []


@pytest.mark.parametrize(
    ("question", "slug"),
    [
        ("متحف أفاميا", "mus-ham-003"),  # the museum, not the site it is named after
        ("المسجد العمري في بصرى", "al_omari_mosque_bosra"),
        ("قصر الحير الغربي", "qasr_al_heir_al_gharbi"),  # also listed as an alias of the eastern palace
        ("بصرى", "ancient_city_of_bosra"),
        ("شو بتعرف عن أوغاريت؟", "ugarit_ras_shamra"),
        ("بحيرة الفرات", "qalat_jabar_lake_euphrates"),  # used to answer with a walk in Damascus
    ],
)
def test_the_place_named_in_the_question_comes_first(service: SyriaChatService, question: str, slug: str) -> None:
    assert service.reply(question, dialect="damascene")["sources"][0]["slug"] == slug


# --- The valley near Crac des Chevaliers: «وادي النصارى» to its people, «وادي النضارة» on official papers ---


def test_no_record_mixes_the_two_names_of_the_valley() -> None:
    """The records, the voice prompts and even the correction of speech wrote «وادي النضارى», which is neither."""
    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        tables = [t for (t,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND sql NOT LIKE 'CREATE VIRTUAL%';")]
        wrong = [
            (table, column)
            for table in tables
            for (_, column, *_) in conn.execute(f"PRAGMA table_info({table});").fetchall()
            if column != "variants_json"  # what travelers may write
            and conn.execute(f"SELECT 1 FROM {table} WHERE {column} LIKE '%النضارى%' LIMIT 1;").fetchone()
        ]
    assert wrong == []


@pytest.mark.parametrize("name", ["وادي النصارى", "وادي النضارة", "وادي النضارى"])
def test_the_valley_is_found_by_each_name(service: SyriaChatService, name: str) -> None:
    out = service.reply(f"شو في ب{name}؟", dialect="damascene")
    assert out["sources"][0]["slug"] == "wadi_al_nadara_marmarita"


# --- Names in Latin letters ---


@pytest.mark.parametrize(
    ("name", "slugs"),
    [
        ("Qal'at Najm", {"sy-arch-002"}),
        ("Qal’at Najm", {"sy-arch-002"}),
        ("Qalat Najm", {"sy-arch-002"}),
        ("Qalat al-Hosn", {"crac_des_chevaliers", "sy-arch-003"}),
        ("Qal'at al-Hosn", {"crac_des_chevaliers", "sy-arch-003"}),
        ("Qalat Salah El-Din", {"qalat_salah_el_din_latakia", "sy-arch-039"}),
        ("Qalat al-Marqab", {"al_marqab_castle_baniyas", "sy-arch-051"}),
        ("Qalat Jabar", {"qalat_jabar_lake_euphrates"}),
    ],
)
def test_a_castle_is_found_with_or_without_the_apostrophe(service: SyriaChatService, name: str, slugs: set) -> None:
    """ "Qalat al-Hosn" used to answer with the road from Tartus, and "Qal'at Najm" with a camp site near the castle."""
    assert service.reply(name, dialect="en")["sources"][0]["slug"] in slugs
