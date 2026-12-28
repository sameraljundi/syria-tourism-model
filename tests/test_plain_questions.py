"""Plain questions about a governorate, in the ways that people ask them. None may find nothing."""

from __future__ import annotations

import pytest

from core.governorates import GOVERNORATE_NAMES, governorate_name
from web.chat_service import SyriaChatService

ARABIC = (
    "شو بشوف ب{}", "شو في ب{}", "شو بزور ب{} بيوم واحد؟", "شو بعمل ب{} بنص يوم", "بيومين ب{} وين بروح؟", "عندي يوم ب{} شو بشوف؟",
    "شو أحلى شي ب{}؟", "وين بنروح ب{} مع الولاد؟", "شو الأماكن الحلوة ب{}", "بدي زور {} يوم واحد", "ماذا أزور في {} خلال يومين؟",
    "أهم المعالم في {}", "شو بتنصحني شوف ب{}؟", "كم يوم بيكفي ب{}؟",
)
ENGLISH = (
    "What should I see in {} in one day?", "Things to do in {}", "What to visit in {}?", "I have two days in {}", "Best places in {}",
    "Half a day in {}, where should I go?", "What is worth seeing in {}?", "Is {} worth a visit?", "A weekend in {}", "{} with kids",
)


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False, llama_server_url="", model_writes_answers=False)


@pytest.mark.parametrize(("phrasings", "is_en"), [(ARABIC, False), (ENGLISH, True)], ids=["ar", "en"])
def test_every_governorate_has_an_answer_to_plain_questions(
    service: SyriaChatService, phrasings: tuple[str, ...], is_en: bool
) -> None:
    empty = []
    for phrasing in phrasings:
        for gid in GOVERNORATE_NAMES:
            question = phrasing.format(governorate_name(gid, is_en=is_en))
            out = service.reply(question, dialect="en" if is_en else "damascene")
            if not out["sources"] or out["crag_verdict"] == "UNKNOWN_NAMED_ENTITY":
                empty.append(question)
    assert empty == [], f"{len(empty)} of {len(phrasings) * len(GOVERNORATE_NAMES)} questions find nothing"


@pytest.mark.parametrize("question", ["دخلك شو يلي ما لازم نفوتو بحمص؟", "شو بيميز حمص؟", "Where do I start in Homs?", "What makes Homs special?"])
def test_words_without_a_record_bring_the_known_places_and_say_so(service: SyriaChatService, question: str) -> None:
    is_en = question.isascii()
    out = service.reply(question, dialect="en" if is_en else "damascene")
    lines = out["reply"].split("\n")
    assert lines[0] == ("I found no record that matches your question." if is_en else "لم أجد سجلاً يطابق سؤالك.")
    assert "110" in lines[1], "an emergency in unknown words needs the number before any place to visit"
    assert out["reply"].count("110") == 1
    assert out["crag_verdict"] == "UNKNOWN_NAMED_ENTITY", "the question must still count as not answered"
    assert {s["governorate"] for s in out["sources"]} == {"Homs"}


@pytest.mark.parametrize(
    "question", ["متحف اللوفر بحلب", "وين صاير مطعم القمر الأزرق بحلب؟", "Blue Crescent Hotel in Aleppo", "عندي حساسية من زنقليطة بحلب"]
)
def test_an_unknown_place_or_food_brings_no_other_places(service: SyriaChatService, question: str) -> None:
    out = service.reply(question, dialect="damascene")
    assert "أشهر الأماكن" not in out["reply"]


@pytest.mark.parametrize("message", ["أنا بحمص وزوجي صار لونه غريب وعم يعرق كتير", "في سيارة خبطت بعمود بطريق طرطوس وفي ناس جوا"])
def test_a_message_that_asks_nothing_brings_the_emergency_numbers_and_no_places(service: SyriaChatService, message: str) -> None:
    out = service.reply(message, dialect="damascene")
    assert "110" in out["reply"]
    assert out["sources"] == []


def test_the_governorate_of_the_conversation_does_not_answer_for_the_question(service: SyriaChatService) -> None:
    out = service.reply("شو يعني زنقليطة؟", dialect="damascene", context_governorate="Homs")
    assert out["sources"] == []
