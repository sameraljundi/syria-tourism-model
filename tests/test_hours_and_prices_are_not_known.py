"""No record has opening hours or prices, so a question about them is told so before it reads about the place."""

import re

import pytest

from core.nlu.hours_and_prices import asks_what_is_not_on_record
from web.chat_service import SyriaChatService

_service = SyriaChatService(enable_llm=False)
_HOURS = {"en": "I have no verified opening hours", "damascene": "لا أملك أوقات دوام موثّقة"}
_PRICES = {"en": "I have no verified prices or fees", "damascene": "لا أملك أسعاراً أو رسوماً موثّقة"}


def _reply(question: str) -> tuple[str, str]:
    dialect = "damascene" if re.search("[\u0600-\u06ff]", question) else "en"
    return dialect, _service.reply(question, dialect=dialect)["reply"]


@pytest.mark.parametrize(
    "question, place",
    [
        ("What are the opening hours of the Umayyad Mosque?", "Umayyad Mosque of Damascus"),
        ("When does the National Museum of Damascus open?", "National Museum of Damascus"),
        ("Is the Azm Palace in Damascus open on Friday?", "Azm Palace"),
        ("Is the citadel of Aleppo open today?", "Citadel of Aleppo"),
        ("museums in Damascus open on Tuesday", "National Museum of Damascus"),
        ("restaurants open late in Damascus", "Old Damascus"),
        ("Syria border opening hours", "Jdeidet Yabous"),
        ("شو ساعات دوام الجامع الأموي؟", "الجامع الأموي الكبير بدمشق"),
        ("ايمتى بيفتح متحف دمشق الوطني؟", "المتحف الوطني بدمشق"),
        ("قلعة الحصن بتسكر الساعة كم؟", "قلعة الحصن"),
        ("قلعة حلب فاتحة اليوم؟", "قلعة حلب"),
        ("سوق الحميدية مفتوح يوم الجمعة؟", "سوق الحميدية"),
        ("وقت الزيارة للجامع الأموي للسياح", "الجامع الأموي الكبير بدمشق"),
        ("متى بيسكر معبر نصيب", "نصيب"),
    ],
)
def test_says_that_the_hours_are_not_known(question: str, place: str) -> None:
    dialect, reply = _reply(question)
    assert _HOURS[dialect] in reply.splitlines()[0]
    assert place in reply


@pytest.mark.parametrize(
    "question, place",
    [
        ("How much is the ticket to the National Museum in Damascus?", "National Museum of Damascus"),
        ("Is entry to Krak des Chevaliers free?", "Crac des Chevaliers"),
        ("which museums are free in Damascus?", "National Museum of Damascus"),
        ("how much is a room in Beit Al Wali hotel?", "Beit Al Wali"),
        ("how much is the bus from Damascus to Aleppo?", "355 km"),
        ("how much does a meal cost in Damascus?", "Old Damascus"),
        ("قديش تذكرة المتحف الوطني بدمشق؟", "المتحف الوطني بدمشق"),
        ("الدخول على قلعة حلب ببلاش؟", "قلعة حلب"),
        ("قديش فوتة قلعة حلب؟", "قلعة حلب"),
        ("شقد الدخول لقلعة حلب؟", "قلعة حلب"),
        ("قديش البولمان من الشام لحلب؟", "355 كم"),
        ("اسعار الفنادق بحلب", "فندق شهباء حلب"),
        ("ta7kili addesh el tazkara 3a 2al3et 7alab", "Citadel of Aleppo"),
    ],
)
def test_says_that_the_price_is_not_known(question: str, place: str) -> None:
    dialect, reply = _reply(question)
    assert _PRICES[dialect] in reply.splitlines()[0]
    assert place in reply


@pytest.mark.parametrize("question", ["how much do I need for a week in Syria?", "how much is a taxi from the airport", "رسوم الدخول", "سعر التكسي من المطار", "كم بتكلف السفرة على سوريا"])
def test_says_so_also_when_nothing_was_found(question: str) -> None:
    dialect, reply = _reply(question)
    assert _PRICES[dialect] in reply.splitlines()[0]


def test_says_both() -> None:
    assert asks_what_is_not_on_record("when does the citadel of aleppo open and how much is the ticket") == ["opening_hours", "prices"]
    reply = _reply("When does the citadel of Aleppo open and how much is the ticket?")[1]
    assert _HOURS["en"] in reply and _PRICES["en"] in reply


@pytest.mark.parametrize(
    "question, says",
    [
        ("entrance fee Palmyra", "open without a fee"),
        ("هل في رسم دخول لتدمر؟", "بلا رسم دخول"),
        ("how much is a taxi from the airport to Damascus?", "I do not know the current fare"),
        ("which border crossing is open today?", "I do not know which crossing is open today"),
        ("is the road from Damascus to Aleppo open today?", "I do not know the state of the road now"),
        ("plane ticket to Damascus", "I have no records of airports and flights"),
    ],
)
def test_does_not_say_it_where_the_answer_knows_or_says_it_already(question: str, says: str) -> None:
    dialect, reply = _reply(question)
    assert says in reply
    assert _HOURS[dialect] not in reply and _PRICES[dialect] not in reply


@pytest.mark.parametrize(
    "words",
    [
        "كم كيلو من الشام لحلب", "قديش المسافة من الشام لحلب", "قديش الوقت من حمص لحماة", "how much time do i need in palmyra", "is there free wifi in damascus", "is the citadel open", "قلعة حلب مفتوحة",
        "tell me about the umayyad mosque", "when is the best time to visit palmyra", "what to see in aleppo on friday", "i lost my ticket at the bus station", "ضيعت تذكرة الطيارة", "انسرقت تذكرتي",
    ],
)
def test_other_questions_do_not_ask_for_hours_or_prices(words: str) -> None:
    assert asks_what_is_not_on_record(words) == []


@pytest.mark.parametrize("question", ["we are locked in the museum, it closed early", "ابني جوا القلعة وسكرت اليوم", "my wallet was stolen, how much is a taxi to the police"])
def test_the_emergency_numbers_stay_first(question: str) -> None:
    dialect, reply = _reply(question)
    assert "112" in reply.splitlines()[0]
    assert _HOURS[dialect] not in reply and _PRICES[dialect] not in reply
