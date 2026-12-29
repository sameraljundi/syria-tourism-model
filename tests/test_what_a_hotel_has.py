"""A question says what the hotel should have: "فندق فيه مسبح بحلب", "hotel with solar power in Raqqa".

The Arabic questions used to look for a hotel called "فيه مسبح" and found none. The English ones listed any hotel without
a word about the pool. Now hotels whose records say that they have it come alone, or the answer says that nobody knows.
"""

from __future__ import annotations

import sqlite3
from typing import Callable, Dict, List, Tuple

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.nlu import analyze_message
from core.nlu.stay_wishes import WISHES
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

UNKNOWN = {"ar": ("لا تذكر سجلاتي أي هذه الأماكن فيه", "لا تذكر سجلاتي إن كان فيه"), "en": ("My records do not say which of these have", "My records do not say whether it has")}
PRICES = {"ar": "لا أعرف أسعار اليوم", "en": "I do not know the prices of today"}

with sqlite3.connect(DEFAULT_DB_PATH) as _conn:
    _conn.row_factory = sqlite3.Row
    HOTELS: Dict[str, sqlite3.Row] = {r["slug"]: r for r in _conn.execute("SELECT * FROM stays_v2")}

# What the records can say, written down here once more
HAS: Dict[str, Callable[[sqlite3.Row], bool]] = {
    "كهربا ٢٤ ساعة": lambda r: r["power_24h_solar"] == 1,
    "طاقة شمسية": lambda r: r["power_24h_solar"] == 1,
    "مي سخنة": lambda r: r["hot_water_24h"] == 1,
    "مسبح": lambda r: "مسبح" in r["name_ar"],
    "solar power": lambda r: r["power_24h_solar"] == 1,
    "hot water": lambda r: r["hot_water_24h"] == 1,
    "a pool": lambda r: "مسبح" in r["name_ar"],
}
NOBODY_KNOWS: List[Tuple[str, str]] = [
    ("إنترنت", "إنترنت"), ("واي فاي", "إنترنت"), ("فطور", "فطور"), ("مصعد", "مصعد"), ("تكييف", "تكييف"), ("تدفئة", "تدفئة"), ("موقف سيارات", "موقف سيارات"),
    ("مطبخ", "مطبخ"), ("جيم", "نادٍ رياضي"), ("wifi", "internet"), ("breakfast", "breakfast"), ("an elevator", "an elevator"), ("air conditioning", "air conditioning"),
    ("heating", "heating"), ("parking", "parking"), ("a kitchen", "a kitchen"), ("a gym", "a gym"), ("wheelchair access", "wheelchair access"),
    ("غرف لغير المدخنين", "غرف لغير المدخنين"), ("non-smoking rooms", "non-smoking rooms"),
]


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str) -> Tuple[str, List[str], str]:
    language = "en" if question.isascii() else "ar"
    result = service.reply(question, dialect="en" if language == "en" else "damascene")
    return result["reply"], [s["slug"] for s in result["sources"]], language


@pytest.mark.parametrize("governorate", list(GOVERNORATE_NAMES))
@pytest.mark.parametrize("wish", list(HAS))
def test_hotels_that_have_it_come_alone_or_the_answer_says_that_it_does_not_know(service: SyriaChatService, governorate: str, wish: str) -> None:
    arabic, english = GOVERNORATE_NAMES[governorate]
    reply, found, language = _ask(service, f"hotel with {wish} in {english}" if wish.isascii() else f"فندق فيه {wish} ب{arabic}")
    having = {s for s, r in HOTELS.items() if r["governorate_id"] == governorate and HAS[wish](r)}
    assert found and {HOTELS[s]["governorate_id"] for s in found} == {governorate}
    assert set(found) <= having if having else not having & set(found)
    assert any(text in reply for text in UNKNOWN[language]) != bool(having)


@pytest.mark.parametrize("wish, name", NOBODY_KNOWS)
@pytest.mark.parametrize("way", ["{h} في {c}", "{c} {h}", "?"])
def test_what_no_record_speaks_about_is_said_to_be_unknown(service: SyriaChatService, wish: str, name: str, way: str) -> None:
    if wish.isascii():
        question = {"{h} في {c}": f"hotel with {wish} in Aleppo", "{c} {h}": f"I need a hotel in Aleppo with {wish}", "?": f"which hotels in Aleppo have {wish}?"}[way]
    else:
        question = {"{h} في {c}": f"بدي فندق مع {wish} بحلب", "{c} {h}": f"فندق بحلب فيه {wish}", "?": f"شو الفنادق اللي فيها {wish} بحلب؟"}[way]
    reply, found, language = _ask(service, question)
    assert f"{UNKNOWN[language][0]} {name}" in reply
    assert {HOTELS[s]["governorate_id"] for s in found} == {"aleppo"}


@pytest.mark.parametrize("question", [
    "hotel with a view of the sea in Tartus", "hotel overlooking the sea in Tartus", "hotel by the sea in Tartus", "فندق مطل على البحر بطرطوس", "فندق إطلالته عالبحر بطرطوس", "hotel in Tartus with sea view",
])
def test_the_sea_is_seen_from_hotels_that_stand_there(service: SyriaChatService, question: str) -> None:
    reply, found, language = _ask(service, question)
    assert found == _ask(service, "sea view hotel in Tartus")[1] and {HOTELS[s]["governorate_id"] for s in found} == {"tartus"}
    assert ("على البحر" if language == "ar" else "By the sea") in reply


@pytest.mark.parametrize("question", [
    "فندق رخيص بحلب", "أرخص فندق بحلب", "أوتيل بحلب ما بيكون غالي", "a hotel in Aleppo that is not too expensive", "cheap hotel in Aleppo", "budget hotel in Aleppo", "فندق فخم بحلب",
    "luxury hotel in Aleppo",
])
def test_the_price_class_counts_and_is_no_price(service: SyriaChatService, question: str) -> None:
    reply, found, language = _ask(service, question)
    classes = {"boutique_luxury"} if "فخم" in question or "luxury" in question else {"budget", "shoestring"}
    assert found and {HOTELS[s]["budget_tier"] for s in found} <= classes
    assert PRICES[language] in reply


def test_two_wishes_keep_what_is_known_and_say_what_is_not(service: SyriaChatService) -> None:
    reply, found, _ = _ask(service, "بدي أوتيل رخيص وفيه انترنت بحمص")
    assert {HOTELS[s]["budget_tier"] for s in found} <= {"budget", "shoestring"}
    assert f"{UNKNOWN['ar'][0]} إنترنت" in reply


@pytest.mark.parametrize("question, hotel, says", [
    ("فندق المرجة فيه واي فاي؟", "stay_v2_dam_034", f"{UNKNOWN['ar'][1]} إنترنت"), ("هل فندق شهباء حلب فيه كهربا؟", "stay_v2_alp_002", "طاقة شمسية: نعم"),
])
def test_a_question_about_one_hotel_stays_about_it(service: SyriaChatService, question: str, hotel: str, says: str) -> None:
    reply, found, _ = _ask(service, question)
    assert found[0] == hotel and says in reply


@pytest.mark.parametrize("question", ["منتجع ومسبح عنوانك", "فندق ومطعم ومسبح البستان", "منتجع وسبا بورتو طرطوس"])
def test_a_pool_in_the_name_of_a_hotel_is_part_of_the_name(service: SyriaChatService, question: str) -> None:
    reply, found, _ = _ask(service, question)
    assert question in HOTELS[found[0]]["name_ar"] and not any(text in reply for text in UNKNOWN["ar"])


@pytest.mark.parametrize("question, governorate", [
    ("فندق للعيلة بصلنفة", "latakia"), ("فندق مناسب للأطفال بطرطوس", "tartus"), ("فندق لخمس أشخاص بحماة", "hama"), ("فندق عصري ونضيف بحمص", "homs"),
    ("فندق للعائلات بدمشق", "damascus"), ("شقة مع مطبخ بدمشق", "damascus"), ("غرفة بحمام خاص بحلب", "aleppo"), ("فندق مطل على البحر باللاذقية", "latakia"),
])
def test_what_a_hotel_is_like_is_not_its_name(service: SyriaChatService, question: str, governorate: str) -> None:
    reply, found, _ = _ask(service, question)
    assert found and {HOTELS[s]["governorate_id"] for s in found} == {governorate}, reply


@pytest.mark.parametrize("question, says", [
    ("فندق فيه جنينة بدمشق", f"{UNKNOWN['ar'][0]} جنينة"), ("does the guesthouse have a courtyard", f"{UNKNOWN['en'][0]} a courtyard"),
])
def test_a_wish_that_nobody_thought_of_is_called_as_the_traveler_calls_it(service: SyriaChatService, question: str, says: str) -> None:
    assert says in _ask(service, question)[0]


@pytest.mark.parametrize("question", ["مطعم فيه تراس بدمشق", "مطعم مناسب للأطفال بدمشق", "مقهى فيه انترنت بدمشق"])
def test_a_restaurant_is_not_called_that_either(service: SyriaChatService, question: str) -> None:
    reply, found, _ = _ask(service, question)
    assert found and "لا أملك معلومات موثّقة عن مكان باسم" not in reply


@pytest.mark.parametrize("question", [
    "بنت لحالها وين تنام بحلب بأمان؟", "فندق مع أهلي بحلب", "hotel in Aleppo with my family", "فندق بحلب", "وين نام بدمشق؟", "hotel with a friend in Homs", "فندق جنب محطة القطار بحلب",
])
def test_no_wish_is_read_into_other_words(question: str) -> None:
    assert analyze_message(question)[1].stay_wishes == []


@pytest.mark.parametrize("question", ["شو في مسابح بحلب؟", "الكهربا مقطوعة بالحي", "مطعم فطور بدمشق", "وين في واي فاي بحمص؟", "حرقت إيدي بمي سخنة"])
def test_other_questions_have_no_wishes(question: str) -> None:
    assert analyze_message(question)[1].stay_wishes == []


@pytest.mark.parametrize("question", ["فندق قريب من كراج البولمان بحلب", "hotel near the bus station in Homs", "فندق جنب محطة القطار بحلب"])
def test_a_bus_station_beside_the_hotel_makes_it_no_question_about_buses(service: SyriaChatService, question: str) -> None:
    reply, found, _ = _ask(service, question)
    assert found and set(found) <= set(HOTELS), reply


@pytest.mark.parametrize("question", [
    "كيف بروح من الفندق للكراج بحلب؟", "مطعم قريب من الفندق بحلب", "taxi from the hotel to the bus station in Homs", "وين كراج البولمان بحلب؟",
    "كيف بروح من الأوتيل عالقلعة بحلب؟", "bus from the hotel to Palmyra", "taxi from my hotel to the airport",
])
def test_a_hotel_beside_another_wish_is_not_what_is_looked_for(service: SyriaChatService, question: str) -> None:
    assert not set(_ask(service, question)[1]) & set(HOTELS)


def test_every_wish_has_a_name_in_both_languages() -> None:
    assert all(w.name_ar and w.name_en.isascii() for w in WISHES.values())
