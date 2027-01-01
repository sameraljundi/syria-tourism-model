"""Names of places that are also everyday words, asked in every governorate.

"معي ألف ليرة جديدة" was answered about الجديدة, a quarter of Aleppo. These checks read the names from the lists that
the app uses, so the next quarter with an everyday name is checked on the day it is added.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from typing import List, Set

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.nlu import analyze_message
from core.nlu.lexicons import NEIGHBORHOOD_MAP
from core.nlu.quarters import find_quarters
from core.retrieval import retrieve_for_frame
from search_geo.arabic_normalizer import normalize_arabic
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

GOVERNORATES = {gid: ar for gid, (ar, _) in GOVERNORATE_NAMES.items()}

EVERYDAY = [
    "بدي حول ألفين ليرة جديدة ب{}", "معي ألف ليرة جديدة، وين بتغدى ب{}؟", "شو في مطاعم جديدة ب{}؟", "المطاعم الجديدة ب{}",
    "بدفع بالقديمة ولا بالجديدة ب{}؟", "بياخدو الليرة القديمة والجديدة ب{}؟", "على سبيل المثال شو في ب{}؟", "حاضر، شو في ب{}؟",
    "أنا حمزة وبدي زور معالم ب{}", "بدي مزة وكباب ب{}", "بدي أعمل زراعة أسنان ب{}", "شو وضع الزراعة ب{}؟",
    "وين باكل كبة حلبية ب{}؟", "شو في بالوقت الحاضر ب{}؟",
]

EATING = [
    "وين بتغدى ب{}؟", "وين نتعشى ب{}؟", "وين بفطر ب{}؟", "وين الواحد بياكل ب{}؟", "بدنا نتغدى ب{}", "جوعان ب{}", "مكان للغدا ب{}",
    "بدي مطعم ب{}", "وين أحسن مكان للأكل ب{}؟",
]

# Dictionary entries of one city that are common words everywhere: "الكورنيش" is entered for Idlib, "المطار" for Daraa
DICTIONARY_WORDS = (
    "القلعة الكورنيش السياحي الجسر جامعة الجامعة العثمانية الوسطى الصالحية المحطة البلد الريف البعث الغوطة الناعورة الجلاء "
    "الروضة الثورة سباحة الزهراء القصور التكية المنصور النهضة التل المطار العمال الميناء الساحة الكراج"
).split()

# Texts of the guide where the name of a quarter elsewhere is right: a school, a quarter of the same name, a bus stop
QUARTERS_IN_TEXTS_OF_OTHER_CITIES = {
    ("aziziyah", "damascus"), ("jobar", "homs"), ("west_corniche_latakia", "damascus"), ("west_corniche_latakia", "homs"),
    ("bab_touma", "rif_dimashq"), ("bab_sharqi", "rif_dimashq"), ("baramkeh", "rif_dimashq"),
}


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _governorates(question: str) -> List[str]:
    return analyze_message(question)[1].governorate_ids


@pytest.mark.parametrize("question", EVERYDAY + EATING)
def test_an_everyday_word_adds_no_other_city(question: str) -> None:
    wrong = {gid: found for gid, ar in GOVERNORATES.items() if (found := _governorates(question.format(ar))) != [gid]}
    assert wrong == {}


@pytest.mark.parametrize("question", ["شو الفرق بين الليرة القديمة والجديدة؟", "بدفع بالقديمة ولا بالجديدة؟", "What is the new Syrian pound?"])
def test_a_question_about_money_shows_no_places(service: SyriaChatService, question: str) -> None:
    out = service.reply(question)
    assert {s["source_table"] for s in out["sources"]} == {"traveler_facts"} and "⛔" not in out["reply"]


@pytest.mark.parametrize("question", EATING)
def test_a_question_about_eating_finds_places_to_eat(question: str) -> None:
    """Whatever the verb: "وين بتغدى بحمص؟" showed a castle."""
    assert {analyze_message(question.format(ar))[1].primary_intent for ar in GOVERNORATES.values()} == {"dining_discovery"}


@pytest.mark.parametrize(
    "question",
    ["وين حي الجديدة؟", "الجديدة", "وين الجديدة؟", "وين بتغدى بالجديدة؟", "مطاعم الجديدة", "كنائس الجديدة", "وصلني عالجديدة",
     "العزيزية والجديدة", "قديش بدفع بمطعم بالجديدة؟"],
)
def test_the_quarter_in_aleppo_is_still_found(service: SyriaChatService, question: str) -> None:
    frame = analyze_message(question)[1]
    assert frame.governorate_ids == ["aleppo"] and "al_jdeideh" in frame.neighborhoods
    assert service.reply(question)["sources"][0]["governorate"] == "Aleppo"


@pytest.mark.parametrize("name, slug, governorate", NEIGHBORHOOD_MAP, ids=lambda v: str(v))
def test_every_quarter_is_found_in_its_own_city_only(name: str, slug: str, governorate: str) -> None:
    at_the_name = [f"وين حي {name}؟", f"{name} ب{GOVERNORATES[governorate]}"]
    assert [analyze_message(q)[1].neighborhoods for q in at_the_name] == [[slug]] * 2
    elsewhere = {gid: f"{name} ب{ar}" for gid, ar in GOVERNORATES.items() if gid != governorate}
    assert {gid: _governorates(q) for gid, q in elsewhere.items()} == {gid: [gid] for gid in elsewhere}


@pytest.mark.parametrize("word, governorates", [("المالكية", []), ("جديدة عرطوز", ["rif_dimashq"]), ("معرة صيدنايا", ["rif_dimashq"]),
                                                ("حلبية وزلبية", ["deir_ez_zor"]), ("الحميدية بحمص", ["homs"]), ("الميدان بدير الزور", ["deir_ez_zor"])])
def test_a_name_inside_another_name_is_not_that_place(word: str, governorates: List[str]) -> None:
    assert _governorates(word) == governorates


def test_the_guide_itself_uses_no_quarter_of_another_city_by_accident() -> None:
    """Thousands of Arabic sentences about known governorates: a quarter found in the wrong one is an everyday word."""
    found: Set[tuple] = set()
    sentences = 0
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE '%fts%';").fetchall():
            columns = [r[1] for r in conn.execute(f"PRAGMA table_info({table});")]
            texts = [c for c in columns if c.endswith("_ar")]
            if not texts or "governorate_id" not in columns or table == "syrian_lexicon":
                continue
            for gid, *row in conn.execute(f"SELECT governorate_id, {', '.join(texts)} FROM {table};"):
                for sentence in re.split(r"[^\w\s]+", " . ".join(filter(None, map(str, row)))) if gid in GOVERNORATES else ():
                    sentences += 1
                    found |= {(q.slug, gid) for q in find_quarters(normalize_arabic(sentence)) if q.governorate != gid}
    found -= {("sabil", "daraa")}  # Daraa has a quarter of this name too, where two of its bus lines stop
    assert sentences > 10_000
    assert found - QUARTERS_IN_TEXTS_OF_OTHER_CITIES == set()


@pytest.mark.parametrize("word", DICTIONARY_WORDS)
def test_a_common_word_in_the_dictionary_moves_no_question_to_its_city(word: str) -> None:
    for gid, ar in GOVERNORATES.items():
        turn, frame = analyze_message(f"وين {word} ب{ar}؟")
        assert frame.governorate_ids == [gid]
        first = next((c.governorate_id for c in retrieve_for_frame(turn, frame)), gid)
        says_that_none_is_there = frame.unknown_kind_in == [gid]  # "I know no places to swim in Idlib. These are the nearest"
        assert first in (gid, "nationwide") or says_that_none_is_there, f"{word} in {gid}"
