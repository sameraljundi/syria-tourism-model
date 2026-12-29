"""A hotel is found by its name, also when the traveler writes a shorter one: "أوتيل بولمان الشهباء", "Razzouk hotel Latakia".

"أوتيل" for "فندق" was enough to miss a hotel, and "phone number of Talisman hotel" listed four others in Damascus.
"""

from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from typing import Dict, List, Set, Tuple

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.nlu import analyze_message
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

with sqlite3.connect(DEFAULT_DB_PATH) as _conn:
    HOTELS: List[Tuple[str, str, str, str]] = _conn.execute("SELECT slug, governorate_id, name_ar, name_en FROM stays_v2;").fetchall()
_CITIES = [name for names in GOVERNORATE_NAMES.values() for name in names] + ["Tartous", "تدمر", "Palmyra", "بلودان", "Bloudan", "القامشلي", "Qamishli", "كسب", "Kassab"]
# "أوتيل شهباء" is also a hotel in Aleppo, which is called "الشهباء". "الشاطئ الأزرق" is a beach with three hotels
AMBIGUOUS = {"فندق شهباء", "فندق ومنتجع الشاطئ الأزرق"}


def _short(name: str) -> str:
    """Without brackets and the city at the end: "فندق السفراء", "Razzouk Hotel"."""
    name = re.sub(r"\s*\(.*?\)", "", name).strip()
    return next((name[: -len(city) - 1] for city in _CITIES if name.endswith(f" {city}")), name)


CALLED: Dict[str, Set[str]] = defaultdict(set)  # every hotel with this short name
for _slug, _, *_names in HOTELS:
    for _name in _names:
        CALLED[_short(_name)].add(_slug)


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str) -> Tuple[str, List[str]]:
    result = service.reply(question, dialect="en" if question.isascii() else "damascene")
    return result["reply"], [s["slug"] for s in result["sources"]]


@pytest.mark.parametrize("governorate", list(GOVERNORATE_NAMES))
@pytest.mark.parametrize("way", ["{ar} ب{gov_ar}", "أوتيل {ar_name}", "{ar} فيه مسبح؟", "وين {ar}؟", "{en} in {gov_en}", "{en_name} hotel {gov_en}", "does {en} have wifi?", "price of {en}"])
def test_every_hotel_is_found_by_its_short_name(service: SyriaChatService, governorate: str, way: str) -> None:
    gov_ar, gov_en = GOVERNORATE_NAMES[governorate]
    missed = []
    for slug, _, name_ar, name_en in (h for h in HOTELS if h[1] == governorate):
        ar, en = _short(name_ar), _short(name_en)
        if ar in AMBIGUOUS or way == "{ar} ب{gov_ar}" and ar == "فيلا قصر":
            continue
        words = {"ar": ar, "en": en, "ar_name": re.sub(r"^(?:فندق|منتجع|نُ?زل|فيلا) ", "", ar), "en_name": re.sub(r" (?:Hotel|Resort)$", "", en)}
        question = way.format(gov_ar=gov_ar, gov_en=gov_en, **words)
        found = _ask(service, question)[1]
        if not (found and found[0] in CALLED[en if question.isascii() else ar] or slug in found[:2]):
            missed.append((question, slug, found[:3]))
    assert missed == []


@pytest.mark.parametrize("question, slugs", [
    ("فندق شيراتون", {"stay_v2_rdm_003", "stay_alp_004"}), ("فندق العامر", {"stay_v2_dam_032", "stay_v2_swd_001"}), ("Al-Bustan hotel", {"stay_v3_dez_001", "stay_v3_hsk_007"}),
])
def test_two_hotels_with_one_name_are_both_shown(service: SyriaChatService, question: str, slugs: Set[str]) -> None:
    assert set(_ask(service, question)[1]) == slugs


@pytest.mark.parametrize("question, name", [
    ("Sheraton hotel in Damascus", "Sheraton"), ("Hilton hotel in Aleppo", "Hilton"), ("فندق شيراتون دمشق", "شيراتون"), ("فندق نور الدين", "نور"), ("فندق نور الشام", "نور"),
])
def test_a_hotel_that_the_guide_does_not_know_there_is_unknown(service: SyriaChatService, question: str, name: str) -> None:
    reply, found = _ask(service, question)
    assert found == [] and name in reply


@pytest.mark.parametrize("question", [
    "cheap hotel in Damascus", "authentic hotel in Damascus", "Damascene hotel in Damascus", "old hotel in Damascus", "new hotel in Damascus", "best hotel in Damascus",
    "palace hotel with a view in Damascus", "hotel in Damascus", "فندق بدمشق", "فندق صالح للعائلات بدمشق", "فندق بالمدينة القديمة بدمشق", "مساء الخير، بدي فندق بدمشق", "فندق فخم وراقي بدمشق",
])
def test_what_a_hotel_is_like_is_no_name(service: SyriaChatService, question: str) -> None:
    reply, found = _ask(service, question)
    assert len(found) >= 3 and "do not have verified" not in reply and "لا أملك معلومات" not in reply


@pytest.mark.parametrize("question, governorate, intent", [
    ("restaurant near Talisman hotel", "damascus", "dining_discovery"), ("مطعم جنب فندق تاليسمان", "damascus", "dining_discovery"), ("قهوة قريبة من فندق بارون", "aleppo", "evening_culture"),
    ("taxi from Razzouk hotel to the airport", "latakia", "city_commute"),
])
def test_a_hotel_can_say_where_something_else_should_be(service: SyriaChatService, question: str, governorate: str, intent: str) -> None:
    assert analyze_message(question)[1].primary_intent == intent
    result = service.reply(question, dialect="en" if question.isascii() else "damascene")
    assert result["sources"] and result["active_governorate"] == governorate
    assert not any(s["source_table"].startswith("stays") for s in result["sources"])


def test_a_hotel_in_the_question_counts_more_than_the_city_of_the_conversation(service: SyriaChatService) -> None:
    result = service.reply("restaurant near Talisman hotel", dialect="en", context_governorate="aleppo")
    assert result["active_governorate"] == "damascus" and {s["governorate"] for s in result["sources"]} & {"damascus", "Damascus"}


@pytest.mark.parametrize("question, slug", [
    ("Shahbandar hotel", "stay_v2_dam_001"), ("Semiramis hotel Damascus", "stay_v2_dam_035"), ("phone of Shahbandar hotel", "stay_v2_dam_001"), ("فندق سميراميس", "stay_v2_dam_035"),
])
def test_one_word_that_only_this_hotel_has_is_enough(service: SyriaChatService, question: str, slug: str) -> None:
    assert _ask(service, question)[1] == [slug]


def test_the_conversation_chooses_between_two_hotels_with_one_name(service: SyriaChatService) -> None:
    result = service.reply("فندق العامر فيه انترنت؟", dialect="damascene", context_governorate="damascus")
    assert [s["slug"] for s in result["sources"]] == ["stay_v2_dam_032"] and "إن كان فيه إنترنت" in result["reply"]
