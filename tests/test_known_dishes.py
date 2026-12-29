"""What a city is known to cook.

"شو أشهر أكلات حلب؟" showed the citadel, and "أكلات شعبية" the Azm Palace: "أكلات" was no word for food, although the pack holds 94 dishes and a
record on the cuisine of seven governorates.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from typing import Any, Dict

import pytest

from core.governorates import GOVERNORATE_NAMES, governorate_name
from core.nlu.dishes import asks_for_dishes
from core.retrieval.sqlite_retriever import DEFAULT_DB_PATH, _dishes_of
from web.chat_service import SyriaChatService

FOOD = {"dishes", "places"}


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str, **context: Any) -> Dict[str, Any]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene", **context)


@pytest.mark.parametrize("governorate", list(GOVERNORATE_NAMES))
@pytest.mark.parametrize("question", ["شو أشهر أكلات {}؟", "شو الأكل المشهور ب{}؟", "famous dishes of {}", "what food is {} famous for?"])
def test_each_governorate_has_its_dishes(service: SyriaChatService, governorate: str, question: str) -> None:
    name = governorate_name(governorate, is_en=question.isascii())
    out = _ask(service, question.format(name), context_governorate="homs")
    lines = [line for line in out["reply"].split("\n") if line.startswith("• ")]
    assert out["crag_verdict"] == "CORRECT" and out["active_governorate"] == governorate and len(lines) >= 3, out["reply"]
    assert f" — {name}" in lines[0], lines[0]
    others = {governorate_name(g, is_en=question.isascii()) for g in GOVERNORATE_NAMES} - {name}
    assert not [line for line in lines if any(line.split(" — ")[1].startswith(f"{other}:") for other in others)], lines


@pytest.mark.parametrize("question, first", [
    ("أكلات حلب", "المطبخ الحلبي"), ("المطبخ الحلبي", "المطبخ الحلبي"), ("الأكلات الحموية", "البطرش الحموي"), ("أكلات ديرية", "المطبخ الديري"), ("شو بتشتهر حمص بالأكل؟", "حلاوة الجبن"),
    ("أشهر أكلة بطرطوس", "المطبخ الساحلي"), ("أكلات إدلب", "شيش برك إدلبي"), ("شو الأكلات اللي لازم جربها باللاذقية؟", "المطبخ الساحلي"), ("شو أطيب أكلة لازم دوقها بإدلب", "شيش برك إدلبي"),
    ("شو أشهى أكلات حلب", "المطبخ الحلبي"), ("شو فيني جرب أكلات بحلب", "المطبخ الحلبي"), ("مطبخ الجزيرة السورية", "كتل جزراوية"), ("Damascene food", "Traditional Damascene Cuisine"),
    ("أكلات شعبية", "المطبخ الدمشقي"), ("Syrian cuisine", "Traditional Damascene Cuisine"), ("traditional Syrian dishes", "Traditional Damascene Cuisine"),
])
def test_the_own_cuisine_comes_first(service: SyriaChatService, question: str, first: str) -> None:
    reply = _ask(service, question)["reply"]
    assert next(line for line in reply.split("\n") if line.startswith("• ")).startswith(f"• {first}"), reply


@pytest.mark.parametrize("question, dish", [("شو أحسن أكلات رمضان؟", "تمر هندي شامي"), ("Ramadan dishes", "Tamr Hindi"), ("أكلات شتوية بحمص", "كبة حمصية بالسماق")])
def test_the_other_words_choose_the_dishes(service: SyriaChatService, question: str, dish: str) -> None:
    reply = _ask(service, question)["reply"]
    assert f"• {dish}" in reply and "فندق" not in reply, reply


def test_two_cities_and_a_region_have_dishes_from_each(service: SyriaChatService) -> None:
    for question, names in (("أكلات حلب والشام", ("حلب", "دمشق")), ("أكلات الساحل السوري", ("اللاذقية", "طرطوس"))):
        reply = _ask(service, question)["reply"]
        assert all(f" — {name}: " in reply for name in names), reply


def test_no_dish_is_given_to_another_governorate() -> None:
    """The Arabic name of a dish says where it is from: "شيش برك إدلبي" is not from Aleppo."""
    said = {"حلبي": "aleppo", "إدلبي": "idlib", "حمصية": "homs", "حموي": "hama", "طرطوسي": "tartus", "لاذقاني": "latakia", "رقاوي": "raqqa", "ديري": "deir_ez_zor", "جزراوي": "al_hasakah", "السويداء": "as_suwayda", "الجولان": "quneitra"}
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        wrong = [
            (governorate, dish.name_ar) for governorate in GOVERNORATE_NAMES for dish in _dishes_of(conn, governorate, [])
            if dish.source_table == "dishes" and (at := {g for word, g in said.items() if word in dish.name_ar}) and governorate not in at
        ]
    assert wrong == []


@pytest.mark.parametrize("words", [
    "وين باكل اكلات شعبيه بدمشق", "مطعم اكلات حلبيه بالشام", "طريقه عمل اكلات حلبيه", "اكلات نباتيه بحلب", "where can i eat traditional food in aleppo", "restaurants with local dishes",
    "vegetarian dishes in damascus", "بدي اكل", "قلعه حلب", "cooking class in aleppo",
])
def test_places_to_eat_recipes_and_diets_are_other_questions(words: str) -> None:
    assert not asks_for_dishes(words)


@pytest.mark.parametrize("message, expected", [
    ("i got hives after a dish in damascus", "110"), ("my tongue feels numb after that aleppo dish", "110"), ("بعد ما أكلت أكلات حلبية طلعلي طفح جلدي وحكة", "110"),
    ("does muhammara dish contain walnuts", "Muhammara"), ("شو تاريخ المطبخ الحلبي", "المطبخ الحلبي"), ("متحف المطبخ الحلبي", "المطبخ الحلبي"), ("مأكولات وائل", "مأكولات وائل"),
    ("بدي أكلات حلبية بس بتحسس من الفستق", "حساسية الطعام"),
])
def test_a_message_with_other_words_keeps_its_answer(service: SyriaChatService, message: str, expected: str) -> None:
    reply = _ask(service, message)["reply"]
    assert expected in reply, reply


def test_dishes_for_an_unknown_occasion_ask_for_the_city(service: SyriaChatService) -> None:
    assert _ask(service, "أكلات العرس")["crag_verdict"] == "CLARIFICATION_NEEDED"
