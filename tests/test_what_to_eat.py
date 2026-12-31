"""What somebody can eat in a city.

"شو ناكل بحلب؟" got four restaurants and no dish, although the pack knows what Aleppo cooks.
"""

from __future__ import annotations

from typing import Any, Dict, List

import pytest

from core.governorates import GOVERNORATE_NAMES, governorate_name
from web.chat_service import SyriaChatService

HEADINGS = ("**أكلات محلية:**", "**Local dishes:**")


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str, **context: Any) -> Dict[str, Any]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene", **context)


def _dishes(reply: str) -> List[str]:
    lines = reply.split("\n")
    start = next((i for i, line in enumerate(lines) if line in HEADINGS), None)
    if start is None:
        return []
    rest = lines[start + 1 :]
    return rest[: next((i for i, line in enumerate(rest) if not line.startswith("• ")), len(rest))]


@pytest.mark.parametrize("governorate", list(GOVERNORATE_NAMES))
@pytest.mark.parametrize("question", ["شو ناكل ب{}؟", "what should I eat in {}?"])
def test_each_governorate_names_its_dishes_and_places(service: SyriaChatService, governorate: str, question: str) -> None:
    out = _ask(service, question.format(governorate_name(governorate, is_en=question.isascii())), context_governorate="homs")
    dishes = _dishes(out["reply"])
    assert len(dishes) == 2 and out["active_governorate"] == governorate, out["reply"]
    assert "syrian.zone/mishwar" in out["reply"].split(dishes[-1])[1], "the places to eat are still there"
    lines = [line.split(":")[0] for line in out["reply"].split("\n") if line.startswith("• ")]
    assert len(lines) == len(set(lines)), "nothing stands there twice"


@pytest.mark.parametrize("question, dish", [
    ("شو آكل بالشام؟", "المطبخ الدمشقي"), ("شو باكل بحمص؟", "مبطنة حمصية"), ("شو في أكل بحلب؟", "المطبخ الحلبي"), ("شو بتنصحني آكل بحماة؟", "البطرش الحموي"),
    ("شو فيني آكل بطرطوس؟", "المطبخ الساحلي"), ("ايش ناكل بدرعا", "المطبخ الحوراني"), ("شو بياكلوا أهل الرقة؟", "ثريد اللحم الرقاوي"), ("شو ناكل ووين بحلب؟", "المطبخ الحلبي"),
    ("شو الأكل اللي لازم جربه بإدلب؟", "شيش برك إدلبي"), ("شو ناكل عالغدا بحلب؟", "المطبخ الحلبي"), ("what to eat in Aleppo", "Traditional Aleppine Cuisine"),
    ("what food is there in Hama?", "Hamawi Batrash"), ("what do people eat in Raqqa?", "Raqqawi Lamb Thareed"), ("sho nakol b 7alab", "Traditional Aleppine Cuisine"),
])
def test_many_ways_to_ask(service: SyriaChatService, question: str, dish: str) -> None:
    reply = _ask(service, question)["reply"]
    assert _dishes(reply) and _dishes(reply)[0].startswith(f"• {dish}"), reply


def test_several_governorates_take_turns(service: SyriaChatService) -> None:
    for question in ("شو ناكل بالساحل؟", "شو ناكل باللاذقية وطرطوس؟"):
        dishes = _dishes(_ask(service, question)["reply"])
        assert len(dishes) == 2 and "اللاذقية:" in dishes[0], dishes
    dishes = _dishes(_ask(service, "شو ناكل بحمص وحماة؟")["reply"])
    assert " — حمص: " in dishes[0] and " — حماة: " in dishes[1], dishes


def test_without_a_city_the_guide_asks_for_one(service: SyriaChatService) -> None:
    assert _ask(service, "جوعان شو آكل؟")["crag_verdict"] == "CLARIFICATION_NEEDED"


@pytest.mark.parametrize("question", [
    "وين آكل بحلب؟", "مطاعم بحلب", "شو أحسن مطعم آكل فيه بحلب؟", "where can I eat in Aleppo?", "what time do people eat dinner in Damascus?", "شو ناكل رخيص بحلب؟",
    # A list of dishes would read as "yes, eat this"
    "شو ما لازم آكل بحلب؟", "what food should I avoid in Aleppo?", "what not to eat in Damascus", "شو آكل بحلب وأنا حامل؟", "what can I eat in Aleppo if I have diabetes?",
    "شو آكل بحلب إذا عندي حساسية من الجوز؟", "what can I eat in Aleppo, I am allergic to nuts", "شو آكل إذا معي إسهال بالشام؟", "what can a vegan eat in Aleppo?", "شو آكل بالشام ومعي سكري؟",
])
def test_other_questions_get_no_dishes(service: SyriaChatService, question: str) -> None:
    assert not _dishes(_ask(service, question)["reply"])


def test_the_sources_name_the_dishes(service: SyriaChatService) -> None:
    out = _ask(service, "شو ناكل بحلب؟")
    assert "المطبخ الحلبي" in out["sources"][0]["name_ar"], out["sources"][0]
