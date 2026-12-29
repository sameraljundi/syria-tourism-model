"""A question about two governorates gets places from both, and from no other.

"قلاع حمص وحماة" was read as "قلاع حمص", "بدي سافر لحلب" found no record, and "hotels in Damascus and Aleppo" listed hotels of one
city. The names were tested only with "ب" and "ع" in front, and never two in one question.
"""

from __future__ import annotations

from itertools import combinations
from typing import List

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.nlu import analyze_message
from core.nlu.lexicons import TOKEN_GOVERNORATE_ALIASES
from web.chat_service import SyriaChatService

PREFIXES = ("ب", "ع", "ل", "و", "وب", "وع", "ول")
# "كبة حلبية" is a dish, and "شهاب" stands only in "تل شهاب"
NOT_A_PLACE = {"حلبي", "حلبية", "شهاب"}
LISTS = ("شو في ب{0} و{1}؟", "مطاعم {0} و{1}", "فنادق {0} و{1}", "متاحف {0} و{1}", "What can I see in {2} and {3}?", "hotels in {2} and {3}")


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


@pytest.mark.parametrize("prefix", PREFIXES)
def test_a_name_is_understood_with_every_short_word_joined_to_it(prefix: str) -> None:
    names = {n: g for n, g in TOKEN_GOVERNORATE_ALIASES.items() if not n.isascii() and n not in NOT_A_PLACE and "ş" not in n}
    names |= {ar: g for g, (ar, _) in GOVERNORATE_NAMES.items()}
    joined = {n: prefix + "ل" + n[2:] if prefix.endswith("ل") and n.startswith("ال") else prefix + n for n in names}
    assert [w for n, w in joined.items() if names[n] not in analyze_message(f"سفر {w}")[1].governorate_ids] == (
        ["ورقة"] if prefix == "و" else []  # a sheet of paper
    )


@pytest.mark.parametrize("question", LISTS)
def test_every_pair_of_governorates_gets_places_from_both(service: SyriaChatService, question: str) -> None:
    wrong: List[tuple] = []
    for one, two in combinations(GOVERNORATE_NAMES.values(), 2):
        asked = question.format(one[0], two[0], one[1], two[1])
        sources = service.reply(asked, dialect="en" if asked.isascii() else "damascene")["sources"]
        shown = {s["governorate"] for s in sources} - {"Syria"}
        if shown != {one[1], two[1]}:
            wrong.append((asked, shown))
    assert wrong == []


@pytest.mark.parametrize(
    "message, governorates",
    {
        "معي ورقة كبيرة": [], "فلافل وحمص بدمشق": ["damascus"], "كباب بحلب وحمص": ["aleppo", "homs"], "ريف دمشق": ["rif_dimashq"], "بدي هدية لحماتي": [], "ليلة وسط البلد": [],
    }.items(),
)
def test_words_that_only_look_like_a_name(message: str, governorates: List[str]) -> None:
    assert analyze_message(message)[1].governorate_ids == governorates


def test_deir_ez_zor_is_a_city_and_not_a_monastery(service: SyriaChatService) -> None:
    assert analyze_message("متاحف دير الزور")[1].primary_intent == "heritage_places" and analyze_message("دير مار موسى")[1].primary_intent == "religious_heritage"
    assert len(service.reply("دير الزور")["sources"]) >= 4


@pytest.mark.parametrize("question", ["بدي فندق لما اوصل لدمشق", "وين نام لما اوصل لدمشق؟", "بتنصحني احجز فندق قبل ما سافر لدمشق؟"])
def test_a_hotel_for_the_arrival_is_not_the_name_of_a_hotel(service: SyriaChatService, question: str) -> None:
    sources = service.reply(question)["sources"]
    assert sources and all(s["source_table"].startswith("stays") and s["governorate"] == "Damascus" for s in sources)
