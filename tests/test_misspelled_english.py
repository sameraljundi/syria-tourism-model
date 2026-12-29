"""English with typing mistakes: "cheep hotell in damascos" has to get the same answer as "cheap hotel in damascus".

On 29 December 2026 it was told "I know only English and Arabic", and "there is a fier in my hotel" got a list of hotels. Of 160 misspelled
messages 38 were answered like the ones that were meant, and 7 of 53 emergencies. `eval/syria_bench/misspelled_english_v1.jsonl` holds them, and
129 sentences with rare words that are spelled right. The sets "new" and "fresh" were each tried once before anything was changed for them: 39
and 46 of 50 were right.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Tuple

import pytest

from core.agent_loop import _tool_search_catalog
from core.nlu import shareable_question
from core.retrieval.language import read_message
from search_geo.sqlite_builder import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

ROWS = [json.loads(line) for line in Path("eval/syria_bench/misspelled_english_v1.jsonl").read_text(encoding="utf-8").splitlines()]
MISSPELLED = [r for r in ROWS if r["set"] != "right" and r["now"] == "alike"]
RIGHT = [r["text"] for r in ROWS if r["set"] == "right"]
OTHER_LANGUAGES = [
    json.loads(line)["text"]
    for line in Path("eval/syria_bench/other_languages_v1.jsonl").read_text(encoding="utf-8").splitlines()
    if json.loads(line)["language"] != "en"
]
NOTE = "I know only English and Arabic"


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _corrected(text: str) -> str | None:
    turn, _ = read_message(text, db_path=DEFAULT_DB_PATH)
    return turn.clean_text if turn.misspelled_text else None


def _answer(service: SyriaChatService, text: str) -> Tuple[Any, ...]:
    result = service.reply(text, dialect="en")
    is_emergency = result["crag_verdict"] == "SAFETY_OVERRIDE"
    return is_emergency, result["reply"].splitlines()[0] if is_emergency else [s["slug"] for s in result["sources"]][:3]


@pytest.mark.parametrize("row", MISSPELLED, ids=lambda r: r["id"])
def test_a_misspelled_message_is_answered_like_the_one_that_was_meant(service: SyriaChatService, row: dict) -> None:
    assert _answer(service, row["text"]) == _answer(service, row["meant"])
    assert NOTE not in service.reply(row["text"], dialect="damascene")["reply"]


def test_rare_words_that_are_right_change_no_answer(service: SyriaChatService) -> None:
    changed = {text: _corrected(text) for text in RIGHT if _corrected(text)}
    assert len(changed) <= 3, changed  # "carsick" becomes "car sick"
    for text in RIGHT:
        result = service.reply(text, dialect="en")
        assert NOTE not in result["reply"] and result["crag_verdict"] != "SAFETY_OVERRIDE"


@pytest.mark.parametrize("word", ["ambiance", "attached", "stubbed", "stale", "roped", "denial", "cannon", "brunt"])
def test_a_right_word_never_becomes_an_emergency_or_a_medical_word(word: str) -> None:
    """Without the longer list of words "ambiance" became "ambulance", "roped" "raped" and "denial" "dental"."""
    assert _corrected(f"is it {word} in the hotel") is None


def test_a_name_with_a_capital_letter_only_becomes_a_place() -> None:
    assert _corrected("my friend Mike wants to see Damascos") == "my friend Mike wants to see damascus"


def test_names_are_never_corrected() -> None:
    """The first version of the step turned "Al Pasha Hotel" into "Al pasta Hotel", because it did not ask the records."""
    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        names = [name for (name,) in conn.execute("SELECT DISTINCT name_en FROM catalog_index;") if name]
    assert len(names) > 1500
    assert [(text, _corrected(text)) for name in names for text in (name, f"hotels near {name}") if _corrected(text)] == []


def test_other_languages_stay_as_typed() -> None:
    """ "Tem fogo no quarto" (a fire in the room) is near "fog" and "quart"."""
    assert len([text for text in OTHER_LANGUAGES if _corrected(text)]) <= 1


@pytest.mark.parametrize(
    "text", ["Ist Aleppo sicher?", "Est-ce que Homs est sûr ?", "¿Es seguro Damasco?", "Şam güvenli mi?", "Ist As-Suwayda sicher?"]
)
def test_is_it_safe_in_another_language_shows_no_sights(service: SyriaChatService, text: str) -> None:
    result = service.reply(text, dialect="damascene")
    assert NOTE in result["reply"] and result["sources"] == []


def test_what_was_typed_is_kept() -> None:
    turn, frame = read_message("cheep hotell in damascos", db_path=DEFAULT_DB_PATH)
    assert (turn.misspelled_text, turn.clean_text) == ("cheep hotell in damascos", "cheap hotel in damascus")
    assert shareable_question(turn, frame) == "cheep hotell in damascos"


def test_the_search_tool_reads_mistakes_too() -> None:
    assert "[stays_v2]" in _tool_search_catalog(DEFAULT_DB_PATH, "cheep hotell in damascos")


def test_strange_text_does_not_take_long() -> None:
    read_message("warm up please", db_path=DEFAULT_DB_PATH)
    start = time.perf_counter()
    unknown = " ".join(f"abcdefgh{chr(97 + i % 26)}{chr(97 + i // 26)}" for i in range(150))
    for text in (f"where {unknown}", "is the " + "hoootelll " * 200, "please " + "q" * 2000):
        read_message(text, db_path=DEFAULT_DB_PATH)
    assert time.perf_counter() - start < 3


@pytest.mark.parametrize("name", ["shish tawook", "kibbe homsiyye", "riz bi halib"])
def test_a_name_of_two_words_in_the_dictionary_stays(name: str) -> None:
    """ "shish" alone may be "shisha", but the dictionary has "shish tawook"."""
    assert _corrected(name) is None and _corrected(f"where can I eat {name}") is None
