"""Questions about whether to go at all: "بتنصحني سافر لدمشق هالأيام؟", "فيني روح عالرقة؟", "Should I cancel my trip?".

On 29 December 2026, a day after "هل دمشق آمنة؟" was corrected, these still got a list of sights, which reads as "yes, go". They
have to begin with what the guide does not know. The second half of this file holds ordinary questions in the same words.
"""

from __future__ import annotations

from typing import List

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.nlu import analyze_message
from core.safety import is_reference_only
from web.chat_service import SyriaChatService

UNKNOWN_AR, UNKNOWN_EN = "ℹ️ لا أعرف الوضع الأمني اليوم في {}", "ℹ️ I do not know the security situation in {} today"

# "{to}" is the name with "ل" in front: "لحلب", "للرقة"
WAYS_AR = [
    "بتنصحني سافر {to} هالأيام؟", "بتنصحني روح على {}؟", "بتنصح بالسفر {to}؟", "فيني سافر {to} هلق؟", "بقدر روح على {}؟", "مسموح روح على {}؟",
    "هل أستطيع السفر إلى {} الآن؟", "هل من المناسب الذهاب إلى {} الآن؟", "هل من الآمن زيارة {}؟", "لازم أجل سفري {to}؟", "ألغي رحلتي على {}؟",
    "روح على {} ولا لا؟", "سافر على {} ولا استنى؟", "شو رأيك سافر على {} الشهر الجاي؟", "معي ولاد، بتنصحني روح على {}؟", "في مشكلة إذا رحت على {}؟",
    "هل ما زالت {} مفتوحة للسياح؟",
]
WAYS_EN = [
    "Should I travel to {} now?", "Should I go to {}?", "Do you recommend travelling to {} these days?", "Can I go to {}?", "Can tourists visit {} now?",
    "Is it a good idea to go to {}?", "Should I postpone my trip to {}?", "Is {} open to tourists?", "Is it wise to visit {} with kids?",
    "I am planning to visit {} next month, is it a good idea?",
]
ABOUT_SYRIA = [
    "هل السفر إلى سوريا مناسب الآن؟", "هل تنصح بزيارة سوريا حالياً؟", "الوقت مناسب لزيارة سوريا؟", "بتنصحوني إجي عسوريا؟", "بتنصحني سافر هالأيام؟",
    "هل السياحة في سوريا ممكنة الآن؟", "Can I visit Syria?", "Is it a good time to visit Syria?", "Should I cancel my trip to Syria?", "Should I travel now?",
]
# A smaller place needs a clearer question
PLACES = {
    "بتنصحني روح على تدمر؟": "site_of_palmyra", "Is it a good idea to go to Palmyra?": "site_of_palmyra", "بتنصحني زور قلعة المرقب هلق؟": "al_marqab_castle_baniyas",
}
SOMETHING_ELSE = [
    "بتنصحني بشي مطعم بدمشق؟", "شو بتنصحني زور بحلب؟", "وين بتنصحني روح بحمص؟", "كيف بقدر روح من دمشق لحلب؟", "فيني روح من دمشق لحلب بالقطار؟",
    "بقدر روح على تدمر وأرجع بنفس اليوم؟", "شو أحسن وقت لزيارة سوريا؟", "أيمتى أحسن وقت زور حلب؟", "بتنصحني سافر بالباص ولا بالتكسي لحلب؟",
    "بتنصحني نام بحمص ولا بحماة؟", "هل أستطيع زيارة قلعة حلب؟", "بتنصحني زور قلعة حلب؟", "فيني زور تدمر؟", "بدي روح على حلب", "بدي سافر لدمشق بكرا",
    "هل أحتاج فيزا لزيارة سوريا؟", "بتنصحني آكل كباب بحلب؟", "بتنصحني روح عباب توما؟", "بتنصحني روح عالميدان؟", "ممكن رحلة على تدمر؟", "ممكن تاخدني على حلب؟",
    "شو رأيك بحلب؟", "كم يوم بتنصحني ضل بدمشق؟", "ممنوع التصوير بحلب؟", "فيني روح عاللاذقية بالشتا؟", "When is the best time to visit Syria?",
    "Can I visit the Umayyad Mosque on Friday?", "Where should I go in Damascus?", "What should I visit in Aleppo?", "Should I take a taxi or a bus to Homs?",
    "Should I book a hotel before I travel to Damascus?", "Can I visit Palmyra as a day trip from Damascus?", "Which cities should I visit in Syria?",
    "Can you plan a trip to Aleppo?", "Do I need a visa to travel to Syria?", "is Palmyra open?", "Is Aleppo citadel open to visitors?", "Can I take photos in Damascus?",
]


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _to(name: str) -> str:
    return f"لل{name[2:]}" if name.startswith("ال") else f"ل{name}"


@pytest.mark.parametrize("governorate", GOVERNORATE_NAMES)
def test_whether_to_go_to_a_governorate_begins_with_what_is_not_known(service: SyriaChatService, governorate: str) -> None:
    ar, en = GOVERNORATE_NAMES[governorate]
    wrong: List[tuple] = []
    for question, is_en in [*((way.format(ar, to=_to(ar)), False) for way in WAYS_AR), *((way.format(en), True) for way in WAYS_EN)]:
        out = service.reply(question, dialect="en" if is_en else "damascene")
        lines = [line for line in out["reply"].splitlines() if not line.startswith("⛔")]
        if not lines[0].startswith((UNKNOWN_EN if is_en else UNKNOWN_AR).format(en if is_en else ar)):
            wrong.append((question, lines[0]))
        elif [s["slug"] for s in out["sources"]] != [f"area_situation_{governorate}", "how_safe"]:
            wrong.append((question, [s["slug"] for s in out["sources"]]))
        elif is_reference_only(governorate) and ("⛔" not in out["reply"] or "شو في ب" in out["reply"] or "What can I see" in out["reply"]):
            wrong.append((question, "without the warning, or with an invitation"))
    assert wrong == []


@pytest.mark.parametrize("question", ABOUT_SYRIA)
def test_whether_to_come_to_syria_gets_the_advice_for_the_whole_country(service: SyriaChatService, question: str) -> None:
    out = service.reply(question, dialect="en" if question.isascii() else "damascene")
    assert out["reply"].startswith(("ℹ️ لا أعرف الوضع الأمني اليوم", "ℹ️ I do not know the security situation"))
    assert [s["slug"] for s in out["sources"]] == ["how_safe"]


@pytest.mark.parametrize("question, slug", PLACES.items())
def test_whether_to_go_to_a_place_keeps_the_state_of_the_place(service: SyriaChatService, question: str, slug: str) -> None:
    out = service.reply(question, dialect="en" if question.isascii() else "damascene")
    place, area, country = (s["slug"] for s in out["sources"])
    assert place == slug and area.startswith("area_situation_") and country == "how_safe"
    assert out["reply"].startswith(("ℹ️ لا أعرف الوضع الأمني اليوم", "ℹ️ I do not know the security situation")) and "2026" in out["reply"]


def test_the_sights_are_one_question_away(service: SyriaChatService) -> None:
    last = service.reply("بتنصحني روح على حلب؟")["reply"]
    assert "«شو في بحلب؟»" in last and service.reply("شو في بحلب؟")["sources"][0]["source_table"] != "traveler_facts"


def test_a_choice_between_two_cities_is_not_the_road_between_them(service: SyriaChatService) -> None:
    out = service.reply("Should I go to Aleppo or Homs?", dialect="en")
    assert [s["slug"] for s in out["sources"]] == ["area_situation_aleppo", "area_situation_homs", "how_safe"]
    assert "inter_city_corridors" in [s["source_table"] for s in service.reply("كيف بروح على حلب ولا حمص من دمشق؟")["sources"]]


@pytest.mark.parametrize("question", SOMETHING_ELSE)
def test_an_ordinary_question_in_the_same_words_stays_one(service: SyriaChatService, question: str) -> None:
    assert analyze_message(question)[1].primary_intent != "is_it_safe"
    assert "how_safe" not in [s["slug"] for s in service.reply(question, dialect="en" if question.isascii() else "damascene")["sources"]]
