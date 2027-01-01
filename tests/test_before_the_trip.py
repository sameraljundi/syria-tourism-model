""" "What should I pack for Syria?" found nothing, "can I drink the tap water" listed juices, and "is alcohol allowed in Syria" spoke of visas."""

from __future__ import annotations

from typing import List

import pytest

from core.nlu.where_here import MAY_BE_IN_TROUBLE, SERVICES
from web.chat_service import SyriaChatService

NUMBERS = ("**Ambulance 110**", "**الإسعاف 110**")
PACKING_EN, PACKING_AR = "I have no packing list. These facts matter for what you take with you:", "لا أملك قائمة بما تأخذه معك. هذه معلومات تفيدك وأنت تحضّر أغراضك:"
NO_WEATHER_EN, NO_WEATHER_AR = "I have no weather records.", "لا أملك سجلات عن الطقس."
WHO_EN, WHO_AR = "I have no verified information about who may go in and when. Ask at the entrance.", "لا أملك معلومات موثّقة عمّن يُسمح له بالدخول ومتى. اسأل عند المدخل."


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _reply(service: SyriaChatService, question: str) -> str:
    return service.reply(question, dialect="en" if question.isascii() else "damascene")["reply"]


def _has_the_numbers(reply: str) -> bool:
    return any(numbers in reply for numbers in NUMBERS)


@pytest.mark.parametrize("question", [
    "what should I pack for Syria", "packing list", "packing list for Syria", "what should I bring to Syria", "what do I need to take with me", "what should I put in my suitcase", "شو لازم آخد معي على سوريا", "شو بحط بالشنطة", "شو جيب معي على سوريا",
])
def test_what_to_pack(service: SyriaChatService, question: str) -> None:
    reply = _reply(service, question)
    said = [PACKING_EN, "**Clothes:**", "**Paying, cards and changing money:**", "**Papers to carry:**"] if question.isascii() else [PACKING_AR, "**اللباس:**", "**الدفع والبطاقات وتصريف العملة:**"]
    assert all(words in reply for words in said) and not _has_the_numbers(reply), reply


@pytest.mark.parametrize("question, says_packing", [
    ("what to wear in winter in Syria", False), ("what should I wear in summer", False), ("شو البس بالشتا بسوريا", False), ("what to wear in Damascus in winter", False), ("شو البس بالشتا بدمشق", False), ("what should I pack for a winter trip to Aleppo", True), ("شو بحط بالشنطة لسوريا بالشتي", True),
])
def test_clothes_for_a_season(service: SyriaChatService, question: str, says_packing: bool) -> None:
    reply = _reply(service, question)
    assert reply.startswith(NO_WEATHER_EN if question.isascii() else NO_WEATHER_AR)
    assert ("**Clothes:**" in reply or "**اللباس:**" in reply) and (PACKING_EN in reply or PACKING_AR in reply) == says_packing


@pytest.mark.parametrize("question, place", [
    ("can non-Muslims enter the Umayyad Mosque?", "In mosques"), ("opening hours of the Umayyad Mosque for non-Muslims", "In mosques"), ("can tourists go into churches", "In churches and monasteries"), ("فيي فوت عالجامع الأموي وأنا مسيحي", "في الجوامع"),
    ("مسموح للأجانب يدخلوا عالجامع؟", "في الجوامع"),
])
def test_who_may_enter(service: SyriaChatService, question: str, place: str) -> None:
    reply = _reply(service, question)
    assert (WHO_EN if question.isascii() else WHO_AR) in reply and f"**{place}**" in reply and ("Clothes: " in reply or "اللباس: " in reply)


@pytest.mark.parametrize("question, key", [
    ("where can I buy a sim card", "internet"), ("is there internet in Syria", "internet"), ("wifi?", "internet"), ("وين بلاقي انترنت", "internet"), ("وين بشتري شريحة موبايل", "internet"),
    ("do I need a power adapter in Syria", "electricity"), ("what type of plugs are used in Syria", "electricity"), ("شو نوع الكهربا بسوريا", "electricity"), ("في كهربا بحلب؟", "electricity"),
    ("what language do people speak in Syria", "language"), ("do they speak English in Syria", "language"), ("شو لغة الناس بسوريا", "language"), ("do I need to tip in restaurants", "tips"), ("كم بعطي بقشيش", "tips"),
    ("is alcohol allowed in Syria", "alcohol"), ("where can I drink beer in Damascus", "alcohol"), ("في كحول بسوريا", "alcohol"), ("when is the weekend in Syria", "calendar"), ("what time is it in Syria", "calendar"), ("public holidays in Syria", "calendar"),
    ("ايمتى العطلة بسوريا", "calendar"),
])
def test_what_has_no_record_is_said(service: SyriaChatService, question: str, key: str) -> None:
    reply = _reply(service, question)
    assert reply.startswith(f"I have no records of {SERVICES[key].name_en}." if question.isascii() else f"لا أملك سجلاً {SERVICES[key].name_ar}.") and "•" not in reply and _has_the_numbers(reply) == (key in MAY_BE_IN_TROUBLE)


@pytest.mark.parametrize("question", ["can I drink the tap water", "is the tap water safe", "فيني اشرب من الحنفية"])
def test_about_drinking_water_the_numbers_stay(service: SyriaChatService, question: str) -> None:
    reply = _reply(service, question)
    assert ("I have no records of drinking water." in reply or "لا أملك سجلاً لمياه الشرب." in reply) and _has_the_numbers(reply)


@pytest.mark.parametrize("message", [
    "no internet and we are lost", "we have no drinking water", "ما عنا مي شرب", "I drank the tap water and I feel sick", "he drank alcohol and does not wake up", "شرب خمر وغاب عن الوعي", "kid put a fork in the socket", "ابني حط ايدو بالفيش",
    "انقطعت الكهربا وعلقنا بالمصعد", "electricity cable on the street", "nobody speaks English and I need a doctor", "ما حدا بيحكي انكليزي وانا خايفة", "they drink alcohol and threaten us", "what should I take for a headache in Syria", "شو آخد للصداع",
    "we are cold without clothes", "بردانين وما معنا تياب", "my suitcase is lost", "my bag was stolen at the hotel", "take me with you to Syria", "we have no electricity",
])
def test_trouble_in_the_same_words_keeps_the_numbers(service: SyriaChatService, message: str) -> None:
    reply = _reply(service, message)
    assert _has_the_numbers(reply) and PACKING_EN not in reply and PACKING_AR not in reply and not reply.startswith(("I have no records", "لا أملك سجلاً"))


@pytest.mark.parametrize("question, road", [
    ("how long is the trip to Latakia", "• Damascus → Latakia: about 345 km"), ("how long does it take to Aleppo", "• Damascus → Aleppo: about 355 km"), ("how long is the bus ride to Homs", "• Damascus → Homs:"), ("مدة رحلة اللاذقية", "• من دمشق إلى اللاذقية: نحو 345 كم"),
    ("قديش مدة الرحلة للاذقية", "• من دمشق إلى اللاذقية:"), ("مدة السفر من حمص لحلب", "**من حمص إلى حلب:** نحو 192 كم"),
])
def test_how_long_a_trip_takes(service: SyriaChatService, question: str, road: str) -> None:
    assert road in _reply(service, question)


@pytest.mark.parametrize("question, not_said", [
    ("what to do in Aleppo on the weekend", ["I have no records"]), ("weekend in Damascus", ["I have no records"]), ("how long does it take to see the citadel of Aleppo", ["→"]), ("شو جيب معي هدايا من سوريا", [PACKING_AR]), ("hotel with wifi in Aleppo", ["I have no records"]),
    ("are drones allowed in Syria", ["visas"]), ("شو لازم جيب معي عالحمام", [PACKING_AR]), ("رحلة ٣ أيام بحلب", ["→"]), ("were tourists killed in the mosque", [WHO_EN]),
])
def test_a_question_about_something_else(service: SyriaChatService, question: str, not_said: List[str]) -> None:
    reply = _reply(service, question)
    assert not any(words in reply for words in not_said), reply


@pytest.mark.parametrize("question", ["who is allowed in Syria", "are Americans allowed in Syria", "can I enter Syria without a visa", "am I allowed in Syria with an Israeli stamp"])
def test_who_may_enter_the_country_is_still_about_visas(service: SyriaChatService, question: str) -> None:
    assert "visas and the rules for entering Syria" in _reply(service, question)


@pytest.mark.parametrize("message", [
    "في كهربا بالشارع", "i am in electricity", "4 days electricity cut", "power cut for 3 days", "electricity not working", "the internet is not working", "my phone internet not working", "محتاج كهربا", "i need internet please",
    "شو اعمل بالبرد بدون تياب", "شو بعمل بالبرد وما معي تياب", "what to do in the cold without clothes", "we are cold what should we wear", "انا بردان شو البس", "برد كتير شو البس",
    "شنطة بالشارع شو اعمل", "شو هالشنطة بالباص", "what is in the bag", "what is in the suitcase in the bus", "what did they put in my bag", "شو حطولي بالشنطة", "ما بيحكوا عربي", "they speak kurdish",
])
def test_what_sounds_like_a_question_before_a_trip_keeps_the_numbers(service: SyriaChatService, message: str) -> None:
    """A separate review found these: each had the emergency numbers before the app knew about sockets and suitcases."""
    reply = _reply(service, message)
    assert _has_the_numbers(reply) and PACKING_EN not in reply and PACKING_AR not in reply


@pytest.mark.parametrize("question, warning", [
    ("شو جيب معي عالسويدا", "⛔ **السويداء:**"), ("شو بحط بالشنطة عالسويدا", "⛔ **السويداء:**"), ("شو البس عالسويدا", "⛔ **السويداء:**"), ("what should I pack for Shahba", "⛔ **As-Suwayda:**"),
    ("what should I wear in Shahba in winter", "⛔ **As-Suwayda:**"), ("what should I wear in Qanawat in summer", "⛔ **As-Suwayda:**"), ("what should I pack for Golan", "⛔ **Quneitra:**"),
])
def test_the_warning_of_the_area_comes_first(service: SyriaChatService, question: str, warning: str) -> None:
    assert _reply(service, question).startswith(warning)


@pytest.mark.parametrize("question, said, not_said", [
    ("what language is spoken in Maaloula", "Maaloula", "I have no records"), ("can tourists visit Maaloula churches", "Monastery", WHO_EN), ("christian churches open in Aleppo", "• ", WHO_EN), ("كنايس مسيحية مفتوحة بحلب", "• ", WHO_AR),
    ("دخل مسلح عالكنيسة والمسيحيين جوا", "", WHO_AR), ("i am a christian and they want to enter my church", "", WHO_EN), ("can tourists visit the mosque in Quneitra", "Historic Mosque of Quneitra", WHO_EN),
    ("قديش مدة الرحلة المناسبة لحلب", "• ", "كم،"), ("مدة رحلة قلعة حلب", "قلعة حلب", "كم،"), ("مدة رحلة الطيارة للشام", "", "من أين تنطلق؟"),
    ("مدة الطريق من بيروت للشام", "معبر جديدة يابوس", "لم أجد"),
    ("best restaurants in Damascus with wine", "Al-Midan", "I have no records"), ("مطعم فيه بيرة باللاذقية", "الكورنيش", "لا أملك سجلاً"),
])
def test_the_records_still_answer(service: SyriaChatService, question: str, said: str, not_said: str) -> None:
    reply = _reply(service, question)
    assert said in reply and not_said not in reply, reply
