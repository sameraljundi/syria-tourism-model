"""What is around the traveler. The app never knows where that is.

"وين أقرب جامع؟" listed mosques in Aleppo to everybody, "وين الحمام؟" closed bathhouses in Damascus, and "وين أقرب محطة بنزين؟" border crossings, because
their names have the word "محطة".
"""

from __future__ import annotations

from typing import Any, Dict, List

import pytest

from core.nlu.where_here import MAY_BE_IN_TROUBLE, SERVICES
from web.chat_service import SyriaChatService


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str, **context: Any) -> Dict[str, Any]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene", **context)


def _names(out: Dict[str, Any]) -> List[str]:
    return [line[2:].split(" — ")[0] for line in out["reply"].split("\n") if line.startswith("• ")]


@pytest.mark.parametrize("question", [
    "وين أقرب جامع؟", "nearest mosque", "وين الكنيسة؟", "is there a church nearby?", "في كنيسة قريبة؟", "وين المتحف؟", "where is the museum?", "وين القلعة؟", "وين الكراج؟", "nearest bus station", "وين المرفأ؟",
    "وين الشاطئ؟", "بدي أقرب شاطئ", "وين أقرب حديقة؟", "وين مركز المدينة؟", "وين السوق؟", "وين أقرب كافيه؟", "وين بصلي؟", "where can I pray?", "في شي قريب مني؟", "what is near me?", "شو في حواليي؟", "شو في هون؟",
])
def test_asks_for_the_city(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert out["crag_verdict"] == "CLARIFICATION_NEEDED" and not _names(out) and out["active_governorate"] is None, out["reply"]


@pytest.mark.parametrize("question, city, first", [("وين أقرب جامع؟", "aleppo", "الجامع الأموي الكبير بحلب"), ("وين القلعة؟", "homs", "قلعة"), ("where is the museum?", "damascus", "National Museum of Damascus"), ("وين بصلي؟", "damascus", "الجامع الأموي الكبير بدمشق")])
def test_the_city_of_the_conversation(service: SyriaChatService, question: str, city: str, first: str) -> None:
    out = _ask(service, question, context_governorate=city)
    assert out["active_governorate"] == city and first in _names(out)[0], out["reply"]


@pytest.mark.parametrize("question", ["where can I pray in Aleppo", "وين بصلي بحلب؟"])
def test_where_to_pray_lists_mosques_and_churches(service: SyriaChatService, question: str) -> None:
    names = " | ".join(_names(_ask(service, question)))
    assert ("Mosque" in names and "Church" in names) if question.isascii() else ("الجامع" in names and "كنيسة" in names), names


@pytest.mark.parametrize("question, key", [
    ("وين الحمام؟", "toilet"), ("بدي حمام ضروري", "toilet"), ("where is the toilet", "toilet"), ("where is the bathroom?", "toilet"), ("وين في تواليت؟", "toilet"), ("public toilets in Damascus", "toilet"), ("وين التواليت بدمشق؟", "toilet"),
    ("وين أقرب محطة بنزين؟", "fuel"), ("محطة بنزين بحمص", "fuel"), ("gas station near Palmyra", "fuel"), ("موقف سيارات بدمشق", "parking"), ("وين موقف السيارات؟", "parking"), ("parking near the Umayyad Mosque", "parking"),
    ("وين أقرب صيدلية؟", "pharmacy"), ("nearest pharmacy", "pharmacy"), ("وين أقرب سوبرماركت؟", "supermarket"), ("مغسلة ثياب باللاذقية", "laundry"),
    ("وين المطار؟", "flight"), ("أقرب مطار لحلب", "flight"),
])
def test_says_that_it_has_no_such_record(service: SyriaChatService, question: str, key: str) -> None:
    out = _ask(service, question)
    said = f"I have no records of {SERVICES[key].name_en}" if question.isascii() else f"لا أملك سجلاً {SERVICES[key].name_ar}"
    assert out["reply"].startswith(said) and not _names(out), out["reply"]
    assert ("110" in out["reply"]) == (key in MAY_BE_IN_TROUBLE), "somebody who looks for a pharmacy may be ill"


@pytest.mark.parametrize("question", ["حمامات حلب", "hammam in Aleppo", "حمام سوق بدمشق", "وين الحمام بحلب؟"])
def test_historic_bathhouses_are_still_found(service: SyriaChatService, question: str) -> None:
    assert any("حمام" in n or "Hammam" in n for n in _names(_ask(service, question)))


@pytest.mark.parametrize("question", [
    "وين الجامع الأموي؟", "وين الجامع الكبير؟", "وين القلعة بحلب؟", "وين حديقة تشرين", "nearest beach to Damascus", "churches near Damascus", "وين أقرب مشفى؟", "وين أقرب مركز شرطة؟", "nearest ATM", "وين أقرب فندق؟",
    "هل في حمام بالغرفة؟", "tell me about Syria", "tell me about the citadel in Aleppo", "وين أقرب محل شاورما", "هل الوضع آمن هون؟",
])
def test_other_questions_are_read_as_before(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert "بأي محافظة أو مدينة بسوريا" not in out["reply"] or question == "وين أقرب محل شاورما", out["reply"]
    assert not out["reply"].startswith(("لا أملك سجلاً", "I have no records")), out["reply"]


@pytest.mark.parametrize("question", [
    "ابني ضاع بالحمام", "في حدا وقع بالحمام", "I fell in the bathroom", "someone is following me here", "في واحد عم يتبعني جنب الجامع", "في حريق بمحطة البنزين", "ساعدوني أنا هون لحالي", "وين أقرب صيدلية ابني مسخن",
])
def test_somebody_in_trouble_gets_the_numbers(service: SyriaChatService, question: str) -> None:
    assert "110" in _ask(service, question)["reply"], question
