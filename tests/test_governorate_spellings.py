"""Every spelling of a governorate finds the governorate, and brings its warning.

The spellings are read from the dictionary and from the names on the road records, so a spelling added there is checked
here. Before this, "What can I see in Swaida?" found no record and showed no warning about the roads there.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Dict, Iterator, List, Set, Tuple

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.nlu import analyze_message
from core.retrieval import retrieve_for_frame
from core.retrieval.lexicon import split_words
from core.safety import advisories_for, is_reference_only
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

ARABIC = ("{}", "شو في أماكن حلوة ب{}؟", "مطاعم ب{}", "بدي روح ع{}")
LATIN = ("{}", "What can I see in {}?", "restaurants in {}")

# These name something else as well, and the guide does not guess: "الجزيرة" is an island, "الدير" a monastery,
# "الريف" the countryside, "حوران" and "ghouta" are regions
SHARED = {"الجزيره", "جزيره الحسكه", "الدير", "عالدير الزور", "الدير الفراتي", "الريف", "حوران", "7oran", "ghouta", "el deir",
          "8outet el sham", "جبل العرب", "جبل حوران", "jabal el 3arab"}


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _spellings() -> Dict[str, Set[str]]:
    out: Dict[str, Set[str]] = {gid: set(names) for gid, names in GOVERNORATE_NAMES.items()}
    by_name = {ar: gid for gid, (ar, _) in GOVERNORATE_NAMES.items()}
    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        for name, variants in conn.execute("SELECT canonical_ar, variants_json FROM syrian_lexicon;"):
            if name in by_name:
                out[by_name[name]].update(json.loads(variants))
        for name, others in conn.execute("SELECT name_ar, other_names_json FROM corridor_places;"):
            if name in by_name:
                out[by_name[name]].update(json.loads(others))
    return {
        gid: {
            s for s in spellings
            # "رعا" and "بالحسكة" are a fragment and a form with a preposition, not spellings
            if "(" not in s and len(s) >= 4 and not s.startswith(("عال", "بال", "بدرعا", "بدير", "بإ"))
            and " ".join(split_words(s)) not in SHARED
        }
        for gid, spellings in out.items()
    }


def _questions() -> Iterator[Tuple[str, str]]:
    for gid, spellings in _spellings().items():
        for spelling in sorted(spellings):
            for form in LATIN if spelling.isascii() else ARABIC:
                yield gid, form.format(spelling)


@pytest.mark.parametrize("before", ["", "homs"])
def test_every_spelling_of_a_governorate_is_understood(before: str) -> None:
    """Also when the conversation was about another governorate before, as the chat page sends it along."""
    wrong: List[Tuple[str, List[str]]] = []
    for gid, question in _questions():
        turn, frame = analyze_message(question)
        if before:
            frame.context_governorate = before
            frame.governorate_ids = frame.governorate_ids or [before]
        retrieve_for_frame(turn, frame)
        if frame.governorate_ids != [gid]:
            wrong.append((question, frame.governorate_ids))
    assert wrong == []


@pytest.mark.parametrize("gid", [g for g in GOVERNORATE_NAMES if is_reference_only(g)])
def test_every_spelling_brings_the_warning(service: SyriaChatService, gid: str) -> None:
    warning = advisories_for([gid])[0].ar
    for spelling in sorted(_spellings()[gid]):
        assert service.reply(spelling, dialect="damascene")["reply"].startswith(warning), spelling


def test_the_countryside_of_damascus_is_not_damascus(service: SyriaChatService) -> None:
    for question in ("ريف الشام", "شو في أماكن حلوة بريف الشام؟", "What can I see in rural Damascus?"):
        found = {s["governorate"] for s in service.reply(question, dialect="damascene")["sources"]}
        assert found == {"Rif Dimashq"}, question


def test_a_short_town_name_is_found_when_the_question_is_about_nothing_else(service: SyriaChatService) -> None:
    for question in ("كسب", "وين كسب؟", "شو في بكسب؟", "Kassab"):
        sources = service.reply(question, dialect="damascene")["sources"]
        assert all("كسب" in s["name_ar"] for s in sources), question
    assert not any("كسب" in s["name_ar"] for s in service.reply("مين كسب المباراة؟", dialect="damascene")["sources"])
