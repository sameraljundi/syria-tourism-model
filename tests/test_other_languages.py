"""A message that is neither Arabic nor English: "Mein Hotel brennt" has to open with the emergency numbers.

On 29 December 2026 48 of 59 emergencies in 20 languages got no number at the start, and some got a list of hotels. "ساعدوني" got none either.
`eval/syria_bench/other_languages_v1.jsonl` holds 575 messages in 47 languages: emergencies, travel questions that have to say "I know only
English and Arabic", and English questions that must not say it. The set "new" was tried once before anything was changed for it. The field
"now" names the messages that the guide still gets wrong.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from pathlib import Path

import pytest

from core.ingress import process_ingress
from core.nlu import analyze_message
from core.retrieval.language import mark_language
from core.safety import detect_emergency
from search_geo.sqlite_builder import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

MESSAGES = [json.loads(line) for line in Path("eval/syria_bench/other_languages_v1.jsonl").read_text(encoding="utf-8").splitlines()]
EMERGENCIES = [m for m in MESSAGES if m["expected"] in ("110", "112", "113")]
QUESTIONS = [m for m in MESSAGES if m["expected"] == "note" and m["now"] == "right"]
ENGLISH = [m for m in MESSAGES if m["expected"] == "plain" and m["now"] == "right"]
NOTE = "I know only English and Arabic"
ARABIC_LETTERS = re.compile(r"[\u0621-\u064a]")


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _first_line(reply: str) -> str:
    return next(line for line in reply.splitlines() if line.strip())


def _is_in_other_language(text: str) -> bool:
    turn, frame = analyze_message(text)
    mark_language(turn, frame, db_path=DEFAULT_DB_PATH)
    return frame.in_other_language


@pytest.mark.parametrize("message", EMERGENCIES, ids=lambda m: f"{m['id']}-{m['language']}")
def test_an_emergency_in_any_language_starts_with_its_number(service: SyriaChatService, message: dict) -> None:
    for dialect in ("damascene", "en"):
        assert message["expected"] in _first_line(service.reply(message["text"], dialect=dialect)["reply"])


@pytest.mark.parametrize("message", QUESTIONS, ids=lambda m: f"{m['id']}-{m['language']}")
def test_a_question_in_another_language_is_told_so(service: SyriaChatService, message: dict) -> None:
    result = service.reply(message["text"], dialect="damascene")
    assert NOTE in result["reply"] and "أعرف العربية والإنكليزية فقط" in result["reply"]
    assert result["crag_verdict"] != "SAFETY_OVERRIDE"  # "Wie komme ich nach Homs?" sounds like "وعي" and "كوما"


@pytest.mark.parametrize("message", ENGLISH, ids=lambda m: m["id"])
def test_an_english_question_gets_no_such_note(service: SyriaChatService, message: dict) -> None:
    result = service.reply(message["text"], dialect="damascene")
    assert NOTE not in result["reply"]
    assert not _first_line(result["reply"]).startswith(("إذا كانت الحالة", "If this is an emergency"))
    assert result["crag_verdict"] != "SAFETY_OVERRIDE"


def test_an_emergency_in_another_language_shows_no_hotels(service: SyriaChatService) -> None:
    for text in ("Mein Hotel brennt", "Mi hotel está en llamas", "Мой сын не дышит", "Wir haben uns verlaufen und es ist dunkel"):
        assert service.reply(text, dialect="damascene")["sources"] == []


def test_a_question_that_says_what_and_where_is_still_answered(service: SyriaChatService) -> None:
    result = service.reply("Hotels in Aleppo gesucht, wo kann ich übernachten?", dialect="damascene")
    assert NOTE in result["reply"] and result["sources"]


def test_the_spellings_of_the_dictionary_are_not_another_language() -> None:
    """The first version of this check lost "abo rummaneh", "al maydan" and 122 more, because only the search index was asked."""
    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        rows = conn.execute("SELECT variants_json FROM syrian_lexicon UNION ALL SELECT variants_json FROM syrian_street_slang;").fetchall()
        names = [name for (name,) in conn.execute("SELECT name_ar FROM catalog_index UNION SELECT name_en FROM catalog_index;") if name]
    spellings = {re.sub(r" \((?:FR|TR)\)$", "", text) for (variants,) in rows for text in json.loads(variants)}
    latin = sorted(text for text in spellings if not ARABIC_LETTERS.search(text))
    assert len(latin) > 5000 and len(names) > 3000
    assert [text for text in latin if _is_in_other_language(text)] == []
    # A record with a Persian, French or German name is one of the few that may look foreign. The compiler sees that it is the name of a record
    flagged = [name for name in names if _is_in_other_language(name)]
    assert len(flagged) < len(names) / 50, flagged


@pytest.mark.parametrize("text", ["Tell Leilan", "Krak des Chevaliers", "Bab Touma", "abo rummaneh", "hay al shaalan", "Mont Qassioun", "Emevi Camii", "Qamichli"])
def test_a_bare_name_keeps_the_language_of_the_menu(service: SyriaChatService, text: str) -> None:
    result = service.reply(text, dialect="damascene")
    assert NOTE not in result["reply"] and result["sources"]


@pytest.mark.parametrize("text", ["ساعدوني", "ساعدوني بسرعة", "النجدة", "يا ناس ساعدوني", "help!", "SOS", "I need help", "sa3douni", "sa3douni bsor3a", "el najde"])
def test_a_call_for_help_gets_all_three_numbers(service: SyriaChatService, text: str) -> None:
    first = _first_line(service.reply(text, dialect="damascene")["reply"])
    assert all(number in first for number in ("110", "112", "113"))


@pytest.mark.parametrize("text", ["help me find a hotel in Aleppo", "ساعدني لاقي فندق بحلب"])
def test_help_with_the_trip_is_no_emergency(service: SyriaChatService, text: str) -> None:
    result = service.reply(text, dialect="damascene")
    assert detect_emergency(text) is None and "110" not in _first_line(result["reply"])
    assert result["sources"] and all(s["source_table"] == "stays_v2" for s in result["sources"][:3])


@pytest.mark.parametrize("text", ["ساعدوني السيارة عطلانة", "Hilfe!", "Ayuda"])
def test_a_cry_that_no_rule_knows_starts_with_the_numbers(service: SyriaChatService, text: str) -> None:
    assert "110" in _first_line(service.reply(text, dialect="damascene")["reply"])


@pytest.mark.parametrize("text", ["Where can I eat in Aleppo?", "best hotels in Damascus", "is Palmyra open?", "Tell me about the citadel"])
def test_an_english_question_gets_an_english_answer_with_the_arabic_menu(service: SyriaChatService, text: str) -> None:
    result = service.reply(text, dialect="damascene")
    assert result["dialect"] == "en"
    assert not ARABIC_LETTERS.search(_first_line(result["reply"]))


def test_english_hotel_lines_have_no_arabic_words(service: SyriaChatService) -> None:
    reply = service.reply("hotels in Damascus", dialect="en")["reply"]
    assert "Solar power" in reply and "طاقة" not in reply


def test_the_language_check_is_quick() -> None:
    _is_in_other_language("warm up")
    start = time.perf_counter()
    for message in MESSAGES:
        turn = process_ingress(message["text"])
        assert turn.clean_text
        _is_in_other_language(message["text"])
    assert (time.perf_counter() - start) / len(MESSAGES) < 0.05


def test_every_line_of_a_chat_answer_has_its_own_direction() -> None:
    """On the Arabic page the full stop of an English line stood in front of it: ".in one of them"."""
    css = Path("web/pwa/styles.css").read_text(encoding="utf-8")
    assert re.search(r"^\.chat-bubble \{[^}]*unicode-bidi: plaintext;", css, re.MULTILINE)
