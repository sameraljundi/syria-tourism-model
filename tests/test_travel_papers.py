"""Visas, the rules for entering Syria, and a lost passport.

"do I need a visa for Syria?" and "ضيعت جواز سفري" were answered with a list of roads, because "visa" and "جواز" stood among the words for travel
between cities. No record holds these rules, so the guide has to say so and name somebody who knows. "iftar" was no word for a meal.
"""

from __future__ import annotations

from typing import Any, Dict

import pytest

from core.nlu import analyze_message
from core.nlu.router import _words_only
from core.nlu.visiting_rules import visit_topics
from web.chat_service import SyriaChatService


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str, **context: Any) -> Dict[str, Any]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene", **context)


@pytest.mark.parametrize("question", [
    "شو الأوراق المطلوبة للفيزا؟", "كيف بطلع فيزا لسوريا؟", "هل بحتاج جواز سفر لفوت على سوريا؟", "هل يحتاج الألمان إلى تأشيرة؟", "شروط الدخول إلى سوريا", "مسموح للسياح يدخلوا سوريا؟",
    "فيني فوت على سوريا بجواز أمريكي؟", "معبر نصيب بدهم فيزا؟", "تمديد الفيزا", "فيزا", "جوازي بيخلص بعد شهرين، صلاحيته بتكفي؟",
    "what documents do I need for a visa?", "do I need a visa for Syria?", "do I need a passport to enter Syria?", "can Americans enter Syria?", "entry requirements for Syria", "visa on arrival",
    "my passport expires in 3 months, can I enter Syria?", "I have a foreign stamp in my passport",
    "كم بدفع للفيزا؟", "فيزه سوريا", "how much do I pay for a visa at the border?", "what do I need to cross the border into Syria?", "do they accept visa applications in Damascus?",
])
@pytest.mark.parametrize("before", [None, "homs"])
def test_who_knows_the_rules_for_entering(service: SyriaChatService, question: str, before: str) -> None:
    out = _ask(service, question, context_governorate=before)
    first = out["reply"].split("\n")[0]
    assert ("no verified information about visas" in first and "embassy" in first) if question.isascii() else ("لا أملك معلومات موثّقة عن التأشيرة" in first and "سفارة" in first), out["reply"]
    assert "↔" not in out["reply"] and "<->" not in out["reply"] and "• " not in out["reply"], out["reply"]


@pytest.mark.parametrize("message", [
    "ضيعت جواز سفري", "ضاع جوازي", "نسيت جواز سفري بالفندق", "ضيعت هويتي بالتكسي", "مو لاقي جوازي", "وين الفندق؟ نسيت هويتي فيه", "فقدت أوراقي بحلب",
    "I lost my passport", "help I lost my passport", "I left my documents in the taxi", "i cant find my id", "my passport is missing", "I forgot my passport at the hotel",
    "راح مني الجواز", "الجيش ضيع هويتي عالحاجز", "passport gone", "dayya3et jawez safari",
])
def test_whom_to_tell_about_lost_papers(service: SyriaChatService, message: str) -> None:
    reply = _ask(service, message)["reply"]
    assert "110" in reply and "112" in reply and ("embassy" in reply if message.isascii() else "سفارة" in reply), reply
    assert "↔" not in reply and "<->" not in reply and "• " not in reply, reply


@pytest.mark.parametrize("message", ["انسرق جواز سفري بحلب", "my passport was stolen in Damascus", "ضيعت ابني ومعه جواز سفري", "the soldiers took my passport and beat my friend"])
def test_a_theft_and_a_missing_child_stay_emergencies(service: SyriaChatService, message: str) -> None:
    out = _ask(service, message)
    assert "112" in out["reply"].split("\n")[0] and "110" in out["reply"].split("\n")[0], out["reply"]


@pytest.mark.parametrize("question, intent", [
    ("بيقبلوا فيزا بالفندق؟", "money_and_payment"), ("is Visa accepted in Damascus?", "money_and_payment"), ("visa card", "money_and_payment"), ("is it safe to enter Syria?", "is_it_safe"),
    ("كيف روح من حمص لتدمر؟", "intercity_transit"), ("وين معبر نصيب؟", "intercity_transit"),
    ("بدفع بالفيزا بالمطعم؟", "money_and_payment"), ("I need a visa card", "money_and_payment"), ("do I need my passport to enter the citadel of Aleppo?", "heritage_places"),
])
def test_other_questions_keep_their_answers(service: SyriaChatService, question: str, intent: str) -> None:
    assert _ask(service, question)["intent"] == intent


@pytest.mark.parametrize("question, topics", [
    ("فيني ادخل عالقلاع بسوريا؟", []), ("can i enter mosques in syria", []), ("do i need to carry my passport", ["papers"]), ("شو بيطلبوا عالحواجز", ["papers"]),
    ("can I enter the Umayyad mosque with my passport only?", []), ("هل دخول المتحف الوطني بجواز سفر أرخص؟", []), ("can tourists enter the country's castles?", []),
    ("can I enter Syria by land from Jordan?", []), ("can I enter the country house restaurant", []), ("id like to know what is left of ancient Palmyra", []),
    ("turn left after the paper market in Damascus?", []), ("they left me without papers in the desert", []),
])
def test_entering_a_place_is_not_entering_the_country(question: str, topics: Any) -> None:
    assert visit_topics(_words_only(analyze_message(question)[0].normalized_ar)) == topics


@pytest.mark.parametrize("question, shows", [("شو أحسن فندق بالشام وهل بحتاج فيزا؟", "فندق"), ("best castles in Syria, and do I need a visa?", "Citadel"), ("is it safe in Homs and do I need a visa?", "**Homs:**")])
def test_a_question_about_two_things_gets_both(service: SyriaChatService, question: str, shows: str) -> None:
    first, *rest = _ask(service, question)["reply"].split("\n")
    assert ("visas" in first or "التأشيرة" in first) and any(shows in line for line in rest), (first, rest)


@pytest.mark.parametrize("question", ["best iftar in Ramadan in Damascus", "suhoor in Aleppo", "إفطار رمضان بحلب", "سحور بالشام", "iftar in Homs"])
def test_iftar_and_suhoor_are_meals(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert out["intent"] == "dining_discovery" and "110" not in out["reply"], out["reply"]
