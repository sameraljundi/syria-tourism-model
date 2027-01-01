""" "What to see in Al-Sukhnah?" listed a stadium in Al-Hasakah, and "2 days in Al-Sukhnah" trips to As-Suwayda."""

from __future__ import annotations

from typing import List

import pytest

from web.chat_service import SyriaChatService

NUMBERS = ("**Ambulance 110**", "**الإسعاف 110**")
NONE_EN, NONE_AR = "I have no places to visit on record in", "لا أملك سجلاً لأماكن تزورها في"


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _reply(service: SyriaChatService, question: str) -> str:
    return service.reply(question, dialect="en" if question.isascii() else "damascene")["reply"]


@pytest.mark.parametrize("question, town, nearest", [
    ("what to see in Al-Sukhnah", "Al-Sukhnah", "Qasr al-Hayr al-Sharqi — Homs, about 28 km from Al-Sukhnah"), ("2 days in Al-Sukhnah", "Al-Sukhnah", "Qasr al-Hayr al-Sharqi — Homs, about 28 km from Al-Sukhnah"),
    ("what to see in Azaz", "Azaz", "Lake Maydanki — Aleppo, about 14 km from Azaz"), ("2 days in Azaz", "Azaz", "Lake Maydanki"),
    ("what to see in Qardaha", "Qardaha", "Mahalibeh Castle — Latakia, about 6 km from Qardaha"), ("what to see in Al-Shaddadi", "Al-Shaddadi", "about 49 km from Al-Shaddadi"), ("what to see in Nasib", "Nasib", "about 11 km from Nasib"),
])
def test_the_nearest_places_with_their_distance(service: SyriaChatService, question: str, town: str, nearest: str) -> None:
    reply = _reply(service, question)
    assert f"{NONE_EN} {town}. These are some of the nearest ones I know:" in reply and nearest in reply and "As-Suwayda" not in reply and "Stadium" not in reply, reply


@pytest.mark.parametrize("question, town, nearest", [
    ("شو في بالسخنة", "السخنة", "قصر الحير الشرقي — حمص، نحو 28 كم من السخنة"), ("شو في باعزاز", "أعزاز", "بحيرة ميدانكي — حلب، نحو 14 كم من أعزاز"),
])
def test_the_same_in_arabic(service: SyriaChatService, question: str, town: str, nearest: str) -> None:
    reply = _reply(service, question)
    assert f"{NONE_AR} {town}. هذه بعض أقرب الأماكن التي أعرفها:" in reply and nearest in reply


@pytest.mark.parametrize("question, warnings", [
    ("what to see in Al-Sukhnah", ["Do not go there now.", "Danger from remnants of war", "**Unexploded ordnance:**"]), ("what to see in Manbij", ["Not open to visitors", "**Unexploded ordnance:**"]), ("what to see in Azaz", ["BORDER & UXO ADVISORY"]),
])
def test_what_is_closed_or_dangerous_is_said(service: SyriaChatService, question: str, warnings: List[str]) -> None:
    reply = _reply(service, question)
    assert "km from" in reply and all(warning in reply for warning in warnings)


@pytest.mark.parametrize("message", [
    "my car broke down in Azaz", "they arrested him in Manbij", "lost in Al-Sukhnah", "no water in Al-Sukhnah", "انقطعنا بالسخنة", "ضعت بالسخنة", "hotel in Azaz", "is Azaz safe", "bus to Manbij", "Nasib", "نصيب", "what to see in Palmyra", "what to see in Salkhad",
])
def test_a_message_that_says_something_else(service: SyriaChatService, message: str) -> None:
    reply = _reply(service, message)
    assert NONE_EN not in reply and NONE_AR not in reply


@pytest.mark.parametrize("question, road", [
    ("how do I get to Al-Sukhnah", "Palmyra → Al-Sukhnah"), ("how to get to Azaz", "Aleppo → Azaz"), ("can I go to Azaz", "Aleppo <-> Azaz"), ("how do I get to Manbij", "Aleppo → Manbij"), ("كيف بروح ع منبج", "من حلب إلى منبج"),
])
def test_the_way_to_the_town_is_still_answered(service: SyriaChatService, question: str, road: str) -> None:
    """A separate review found that these had lost the road."""
    reply = _reply(service, question)
    assert road in reply and NONE_EN not in reply and NONE_AR not in reply


@pytest.mark.parametrize("question", ["what to see in Manbij", "places to visit in Manbij", "شو في بمنبج"])
def test_the_ancient_city_in_the_town_comes_first(service: SyriaChatService, question: str) -> None:
    lines = [line for line in _reply(service, question).split("\n") if line.startswith("• ")]
    assert "Hierapolis" in lines[0] and ("28 km from Manbij" in lines[1] or "28 كم من منبج" in lines[1])
    assert NONE_EN not in _reply(service, question) and NONE_AR not in _reply(service, question)


def test_a_name_alone_keeps_the_numbers(service: SyriaChatService) -> None:
    assert all(any(numbers in _reply(service, name) for numbers in NUMBERS) for name in ("Al-Sukhnah", "السخنة"))


@pytest.mark.parametrize("question", ["what to see in Salkhad", "2 days in Salkhad", "شو في بصلخد"])
def test_no_trip_is_suggested_where_travel_is_not_advised(service: SyriaChatService, question: str) -> None:
    assert _reply(service, question).startswith(("⛔ **As-Suwayda:**", "⛔ **السويداء:**"))
