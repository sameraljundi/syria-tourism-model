"""Names of places that no record has.

"سوق الجمعة بدمشق" showed a cake "for Friday mornings", "خان الورد بحماة" a rose drink and "I lost my gold ring in Damascus"
ring-shaped cookies: one shared word was enough. The names here are put together from the words of the recipes, so a new
recipe is checked on the day it is added.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from typing import Dict, List

import pytest

from search_geo.arabic_normalizer import normalize_arabic
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

KINDS_AR = ("سوق", "خان", "جامع", "قلعة", "متحف", "حمام", "كنيسة", "قصر", "ساحة", "شارع")
KINDS_EN = ("market", "khan", "mosque", "castle", "museum", "church", "palace", "square", "street")


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str) -> Dict[str, object]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene")


def _names(reply: str) -> List[str]:
    return [re.split(r" — |: ", line[2:])[0] for line in reply.splitlines() if line.startswith("• ")]


def _dishes() -> List[tuple]:
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        return conn.execute("SELECT name_ar, name_en FROM dishes ORDER BY slug").fetchall()


def _some_words(names: List[str], pattern: str, many: int) -> List[str]:
    words = sorted({word for name in names for word in re.findall(pattern, name)})
    return words[:: max(1, len(words) // many)]


WORDS_AR = _some_words([ar for ar, _ in _dishes()], r"[\u0621-\u064a]{4,}", 24)
WORDS_EN = _some_words([en or "" for _, en in _dishes()], r"[A-Z][a-z]{3,}", 24)


@pytest.mark.parametrize("kind", KINDS_AR)
def test_no_recipe_for_the_name_of_a_place(service: SyriaChatService, kind: str) -> None:
    dishes = {name for name, _ in _dishes()}
    for word in WORDS_AR:
        result = _ask(service, f"{kind} {word} بدمشق")
        if result["intent"] == "dining_discovery":  # "سوق بوظة"
            continue
        assert dishes.isdisjoint(_names(result["reply"])), (kind, word)


@pytest.mark.parametrize("kind", KINDS_EN)
def test_no_recipe_for_the_english_name_of_a_place(service: SyriaChatService, kind: str) -> None:
    dishes = {re.split(r" — |: ", name)[0] for _, name in _dishes() if name}
    for word in WORDS_EN:
        result = _ask(service, f"{word} {kind} in Aleppo")
        if result["intent"] == "dining_discovery":  # "Kebab street"
            continue
        assert dishes.isdisjoint(_names(result["reply"])), (kind, word)


@pytest.mark.parametrize("question, name", [("سوق الجمعة بدمشق", "سوق الجمعة"), ("وين سوق الجمعة بالشام؟", "سوق الجمعة"), ("خان الورد بحماة", "خان الورد")])
def test_says_that_it_does_not_know_the_place(service: SyriaChatService, question: str, name: str) -> None:
    reply = _ask(service, question)["reply"]
    assert name in normalize_arabic(reply, unify_teh_marbuta=False) or name in reply
    assert "لا أملك معلومات موثّقة عن مكان باسم" in reply and not _names(reply)


NOT_THERE = "ℹ️ I did not find exactly that. These are the closest results."


@pytest.mark.parametrize("question", ["museum of cars in Damascus", "car museum in Damascus", "Friday market in Damascus", "is there a toy museum?"])
def test_says_that_the_list_does_not_have_it(service: SyriaChatService, question: str) -> None:
    """The list of other museums stays, below a line that says so."""
    reply = _ask(service, question)["reply"]
    assert reply.startswith(NOT_THERE) and _names(reply)


@pytest.mark.parametrize("question", [
    "old market in Damascus", "museum in Damascus", "best mosque to visit in Damascus", "National Museum of Aleppo", "castles in Homs",
    "I visited the citadel in Aleppo, how old is it?", "medical museum in Damascus",
    # Other spellings of names on the list
    "Azem Palace in Damascus", "Omayyad Mosque in Damascus", "Mar Mousa monastery", "Nouri mosque in Hama", "Tadmor museum",
    # Somebody in trouble: no line that reads like an answer to the cry
    "my son market", "my daughter museum", "girl missing mosque", "missing child market", "explosion market", "bomb market", "help mosque",
    "fell citadel", "gunman church", "I am hurt at the church of stones", "locked in the museum of cars",
])
def test_no_such_line_where_it_would_be_wrong(service: SyriaChatService, question: str) -> None:
    assert "I did not find" not in _ask(service, question)["reply"]


def test_a_lost_ring_is_no_recipe(service: SyriaChatService) -> None:
    reply = _ask(service, "I lost my gold ring in Damascus")["reply"]
    assert not _names(reply) and "110" in reply


def test_a_dish_is_still_found_by_its_name(service: SyriaChatService) -> None:
    """Also "رز ببزاليا وجزر" and "قيمق جبل العرب", which have words for islands and mountains. Questions about food show restaurants."""
    missed = []
    for name in (re.split(r" [(/|]", ar)[0] for ar, _ in _dishes()):
        result = _ask(service, name)
        if result["intent"] != "dining_discovery" and "كيكة البيت" not in name and not (name in result["reply"] and not result["reply"].startswith("إذا كانت الحالة")):
            missed.append(name)
    assert not missed, missed


@pytest.mark.parametrize("message", ["وين مدير الفندق؟", "مدير المتحف الوطني بدمشق", "كتل جزراوية", "غدير الماء"])
def test_a_kind_of_place_does_not_begin_inside_a_word(service: SyriaChatService, message: str) -> None:
    """ "تل جزراوية" in "كتل جزراوية", "دير الفندق" in "مدير الفندق"."""
    assert "عن مكان باسم" not in _ask(service, message)["reply"]


@pytest.mark.parametrize("message", ["عن قلعة الورد بحلب", "وقلعة الورد بحلب", "بقلعة الورد بحلب", "عقلعة الورد بحلب", "لقلعة الورد بحلب"])
def test_a_kind_of_place_is_found_behind_a_joined_word(service: SyriaChatService, message: str) -> None:
    assert "«قلعة الورد»" in _ask(service, message)["reply"]


@pytest.mark.parametrize("question, shown", [
    ("شو هي قشطة الجزيرة؟", "قشطة (قيمق) الجزيرة"), ("شو مكونات قيمق جبل العرب", "قيمق جبل العرب"), ("كيف بعمل شنينة الجزيرة؟", "شنينة (عيران) الجزيرة"),
    ("وين بلاقي قطايف بالسوق؟", "قطايف"), ("where can I try qatayef in the market?", "Qatayef"), ("وين بلاقي لحمة بالصينية بالسوق", "لحمة بالصينية"),
])
def test_a_dish_is_found_also_with_a_word_for_a_place(service: SyriaChatService, question: str, shown: str) -> None:
    assert shown in " ".join(_names(_ask(service, question)["reply"])[:1]), _ask(service, question)["reply"]


@pytest.mark.parametrize("place", ["أعزاز", "رأس العين", "الشدادي"])
def test_the_road_to_a_bus_station_and_its_dangers_stay(service: SyriaChatService, place: str) -> None:
    """No record of the station, but one of the road there, with the warning of war remnants."""
    reply = _ask(service, f"وين كراج {place}؟")["reply"]
    assert _names(reply) and "مخلفات حرب" in reply


@pytest.mark.parametrize("message", ["wooden boat sea", "boat sail sea", "maritime wall sea"])
def test_the_numbers_stay_for_words_that_are_also_in_a_name(service: SyriaChatService, message: str) -> None:
    assert "110" in _ask(service, message)["reply"].split("• ")[0]


def test_a_market_street_is_a_market(service: SyriaChatService) -> None:
    assert "شارع الدبلان" in _names(_ask(service, "وين سوق الدبلان بحمص؟")["reply"])
