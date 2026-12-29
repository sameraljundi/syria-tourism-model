"""Asks the app for every closed, damaged or restricted place, and looks for the warning in the answer.

Many places are stored twice: once with the text that answers questions, once with the condition of the site. The two
records do not always have the same Arabic name, and then the warning was lost ("جامع حلب الكبير").
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from math import cos, hypot, radians

import pytest

from core.governorates import GOVERNORATE_NAMES, governorate_name
from search_geo.arabic_normalizer import normalize_arabic
from search_geo.sqlite_builder import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

SITE_TABLES = ("archaeological_sites", "museums", "faith_sites", "souqs_and_khans", "historic_hammams")
NOTES = {
    "ar": ("مغلق بحسب", "متضرّر", "مرمّم جزئياً", "الدخول مقيّد", "يُشاهد من الخارج"),
    "en": ("Closed according", "Damaged", "Partly restored", "Access is restricted", "Can be seen from the outside"),
}
with closing(sqlite3.connect(DEFAULT_DB_PATH)) as _conn:  # A dated event takes the place of the undated note
    for _ar, _en in _conn.execute("SELECT text_ar, text_en FROM place_events WHERE access != '';"):
        NOTES["ar"] += (_ar.rstrip("."),)
        NOTES["en"] += (_en.rstrip("."),)
BRACKETS_RE = re.compile(r"\([^)]*\)")
NOT_THE_SAME = {"shahba_philippopolis"}  # A town, named together with its museum. Only the museum is closed
SMALL_WORDS = {"the", "of", "and", "al", "el", "in", "at", "a"}


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False, llama_server_url="", model_writes_answers=False)


def _english_words(name: str, governorate: str) -> frozenset[str]:
    city = governorate_name(governorate, is_en=True).lower().split()
    return frozenset(re.findall("[a-z]+", BRACKETS_RE.sub(" ", name.lower().replace("'", "")))) - SMALL_WORDS - {*city}


def _arabic_words(name: str) -> list[str]:
    words = normalize_arabic(BRACKETS_RE.sub(" ", name), unify_teh_marbuta=True).split()
    return [w.removeprefix("ال") for w in words if w != "في"]


def _is_same_place(a: sqlite3.Row, b: sqlite3.Row) -> bool:
    """The same English name, or the same kind of place 250 m apart at most with one more word in its Arabic name.

    Written apart from core/retrieval/visit_facts.py on purpose, so that a mistake there is not repeated here.
    """
    if a["governorate_id"] != b["governorate_id"]:
        return False
    english = [_english_words(r["name_en"], r["governorate_id"]) for r in (a, b)]
    if len(english[0]) >= 2 and english[0] == english[1]:
        return True
    if None in (a["lat"], a["lon"], b["lat"], b["lon"]):
        return False
    meters = 111_320 * hypot(a["lat"] - b["lat"], (a["lon"] - b["lon"]) * cos(radians(a["lat"])))
    arabic = [_arabic_words(r["name_ar"]) for r in (a, b)]
    shorter, longer = sorted(arabic, key=len)
    return meters <= 250 and len(shorter) >= 2 and shorter[0] == longer[0] and set(shorter) <= set(longer)


def _places_with_a_condition() -> list[sqlite3.Row]:
    """The records that answer questions, whose place is closed, damaged or restricted in some record."""
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        sites = [
            row for table in SITE_TABLES
            for row in conn.execute(
                f"SELECT governorate_id, slug, name_ar, name_en, lat, lon FROM {table} "
                "WHERE conservation_access_status NOT IN ('open_to_visitors', 'operating_bathhouse', 'museum_or_cultural_venue');"
            )
        ]
        texts = conn.execute(
            "SELECT governorate_id, slug, name_ar, name_en, lat, lon FROM places UNION ALL "
            "SELECT governorate_id, list_id || '_' || rank, name_ar, name_en, NULL, NULL FROM evidence_rankings;"
        ).fetchall()
    return [t for t in [*texts, *sites] if t["slug"] not in NOT_THE_SAME and any(_is_same_place(t, site) for site in sites)]


@pytest.mark.parametrize("language", ["ar", "en"])
def test_every_answer_says_that_a_place_is_closed_damaged_or_restricted(service: SyriaChatService, language: str) -> None:
    places = {row["slug"]: row for row in _places_with_a_condition()}
    assert len(places) > 150
    questions = {row[f"name_{language}"] for row in places.values()}
    for gid in GOVERNORATE_NAMES:
        city = governorate_name(gid, is_en=language == "en")
        questions.add(f"What should I see in {city}?" if language == "en" else f"شو بشوف ب{city}؟")

    missing: set[str] = set()
    seen: set[str] = set()
    for question in sorted(q for q in questions if q):
        out = service.reply(question, dialect="en" if language == "en" else "damascene")
        is_en = out["dialect"] == "en"  # some places have only an English name, and a message in English is answered in English
        for source in out["sources"]:
            if source["slug"] not in places:
                continue
            name = (source["name_en"] or source["name_ar"]) if is_en else source["name_ar"]
            for line in out["reply"].split("\n"):
                if line.startswith(f"• {name} — "):
                    seen.add(source["slug"])
                    if not any(note in line for note in NOTES["en" if is_en else "ar"]):
                        missing.add(f"{name} ({source['slug']})")
    assert len(seen) > 120
    assert sorted(missing) == [], f"{len(missing)} of {len(seen)} places are shown without their condition"


@pytest.mark.parametrize(
    ("question", "condition"),
    [
        ("شو بشوف بحلب؟", "جامع حلب الكبير — حلب (يونسكو: مسجل رسمياً 1986): **8 تشرين الأول 2026: أُعيد افتتاحه"),
        ("قلعة شيزر وقصر ابن وردان", "متضرّر"),
        ("Tell Leilan", "الدخول مقيّد"),
        ("Monumental Arch of Palmyra", "Monumental Arch of Palmyra — حمص: **كانون الأول 2026: الموقع مفتوح"),  # the site around it
    ],
)
def test_a_condition_stored_under_another_name_is_found(service: SyriaChatService, question: str, condition: str) -> None:
    assert condition in service.reply(question, dialect="damascene")["reply"]


@pytest.mark.parametrize(
    ("question", "place", "wrong"),
    [
        ("جزيرة أرواد", "جزيرة أرواد", "يُشاهد من الخارج"),  # only its citadel
        ("مدينة شهبا الأثرية", "مدينة شهبا الأثرية", "مغلق"),  # only its museum
        ("المسجد العمري في بصرى", "المسجد العمري في بصرى", "متضرّر"),  # the one in Daraa al-Balad
    ],
)
def test_a_place_does_not_get_the_condition_of_another(service: SyriaChatService, question: str, place: str, wrong: str) -> None:
    lines = [line for line in service.reply(question, dialect="damascene")["reply"].split("\n") if line.startswith(f"• {place}")]
    assert lines
    assert not any(wrong in line for line in lines)
