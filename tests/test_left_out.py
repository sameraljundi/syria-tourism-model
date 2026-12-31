"""What a traveler does not want to see.

"ما بيحب المتاحف، شو في غيرها؟" listed museums, and "شو في بحلب غير القلعة؟" began with the citadel: the word that was excluded was the only one searched for.
"""

from __future__ import annotations

from typing import Any, Dict, List

import pytest

from core.governorates import GOVERNORATE_NAMES, governorate_name
from core.nlu.exclusions import split_off_the_unwanted
from web.chat_service import SyriaChatService


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str, **context: Any) -> Dict[str, Any]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene", **context)


def _names(out: Dict[str, Any]) -> List[str]:
    return [line[2:].split(" — ")[0] for line in out["reply"].split("\n") if line.startswith("• ")]


@pytest.mark.parametrize("governorate", list(GOVERNORATE_NAMES))
@pytest.mark.parametrize("question, word", [("ما بحب المتاحف، شو في ب{}؟", "متحف"), ("what is there in {} other than museums?", "Museum")])
def test_no_museums_for_who_does_not_like_them(service: SyriaChatService, governorate: str, question: str, word: str) -> None:
    out = _ask(service, question.format(governorate_name(governorate, is_en=question.isascii())), context_governorate="damascus")
    names = _names(out)
    assert names and not [n for n in names if word in n] and out["active_governorate"] == governorate, out["reply"]


@pytest.mark.parametrize("question, governorate, unwanted", [
    ("شو في بحلب غير القلعة؟", "aleppo", "قلعة"), ("زرت القلعة، شو في غيرها بحلب؟", "aleppo", "قلعة"), ("what to see in Aleppo besides the citadel?", "aleppo", "Citadel"),
    ("I already saw the citadel in Aleppo, what else?", "aleppo", "Citadel"), ("شو بشوف بحمص غير الكنايس؟", "homs", "كنيسة"), ("what can I do in Homs except churches?", "homs", "Church"),
    ("anything other than mosques in Damascus?", "damascus", "Mosque"), ("مو جامع، شي تاني بالشام", "damascus", "جامع"), ("no museums please, what to see in Damascus", "damascus", "Museum"),
    ("شو في غير تدمر بحمص؟", "homs", "تدمر"), ("I don't want to go to Palmyra, what else is in Homs?", "homs", "Palmyra"), ("شو في بطرطوس غير أرواد", "tartus", "أرواد"),
    ("شو في بحماة غير النواعير؟", "hama", "نواعير"), ("what is in Hama besides the norias?", "hama", "Noria"), ("شو في غير برج صافيتا بطرطوس؟", "tartus", "برج صافيتا"),
    ("زرنا الجامع الأموي بدمشق، شو في كمان؟", "damascus", "الأموي"), ("متاحف دمشق غير المتحف الوطني", "damascus", "المتحف الوطني"), ("قلاع بحمص غير قلعة الحصن", "homs", "الحصن"),
    ("ابني ما بيحب المتاحف، وين روح بحلب؟", "aleppo", "متحف"), ("my wife hates museums. what can we see in Aleppo?", "aleppo", "Museum"), ("شو في بدرعا غير بصرى؟", "daraa", "بصرى"),
])
def test_what_is_excluded_stays_out(service: SyriaChatService, question: str, governorate: str, unwanted: str) -> None:
    out = _ask(service, question)
    names = _names(out)
    assert out["crag_verdict"] == "CORRECT" and names and out["active_governorate"] == governorate, out["reply"]
    assert not [n for n in names if unwanted.lower() in n.lower()], names
    assert out["reply"].split("\n")[0].startswith(("هذا ما عندي، من دون «", "Here is what I have, without “")), out["reply"]


def test_a_place_stays_out_under_its_other_names_too(service: SyriaChatService) -> None:
    """ "Krak des Chevaliers" is "Crac des Chevaliers" in another table, and the question is about the whole country."""
    out = _ask(service, "castles in Syria other than Krak des Chevaliers")
    assert len(_names(out)) >= 3 and "Chevaliers" not in "".join(_names(out)), out["reply"]
    assert "تدمر" not in "".join(_names(_ask(service, "مواقع اليونسكو غير تدمر")))


def test_the_answer_names_only_what_it_leaves_out(service: SyriaChatService) -> None:
    assert _ask(service, "شو في غير تدمر بحمص؟")["reply"].startswith("هذا ما عندي، من دون «تدمر»:")


def test_the_souq_is_every_souq(service: SyriaChatService) -> None:
    names = _names(_ask(service, "what to see in Aleppo without the souq"))
    assert names and not [n for n in names if "souq" in n.lower()], names


def test_two_kinds_at_once(service: SyriaChatService) -> None:
    names = _names(_ask(service, "what to see in Damascus, not mosques or churches"))
    assert names and not [n for n in names if "Mosque" in n or "Church" in n], names


def test_the_kind_that_is_asked_for_stays(service: SyriaChatService) -> None:
    assert _names(_ask(service, "متاحف دمشق غير المتحف الوطني"))[0].startswith("قصر العظم (متحف")
    assert _names(_ask(service, "قلاع بحمص غير قلعة الحصن")) == ["قلعة حمص"]


@pytest.mark.parametrize("question", ["ما بيحب المتاحف، شو في غيرها؟", "وين روح غير الشام؟", "بدنا نروح على مكان غير دمشق وحلب"])
def test_without_a_city_the_guide_asks_for_one(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert out["crag_verdict"] == "CLARIFICATION_NEEDED" and "110" not in out["reply"], out["reply"]


def test_the_city_can_come_from_the_question_before(service: SyriaChatService) -> None:
    out = _ask(service, "ما بيحب المتاحف، شو في غيرها؟", context_governorate="aleppo")
    assert out["active_governorate"] == "aleppo" and not [n for n in _names(out) if "متحف" in n], out["reply"]


@pytest.mark.parametrize("question", [
    "ليش ما في متاحف بحمص؟", "هل المتحف مو مفتوح؟", "ما زرت القلعة لسا، كيف بروح؟", "I visited the citadel in Aleppo, how old is it?", "I have never seen the citadel of Aleppo", "كيف روح من الشام لحلب بدون سيارة",
    "ما بقدر أمشي كتير، شو بشوف بدمشق؟", "بدي شي بحلب مو قديم", "are there no museums in Homs?", "why is the National Museum not open?", "قلعة حلب بدون زحمة", "is the citadel worth it without a guide?",
    "ابني بدون نفس بالمتحف", "ما في مي بالجامع", "I can't find the museum", "ما بدي موت بالقلعة", "the museum was not good",
])
def test_other_messages_are_read_as_before(service: SyriaChatService, question: str) -> None:
    assert "من دون «" not in (reply := _ask(service, question)["reply"]) and "without “" not in reply, reply


@pytest.mark.parametrize("question", ["ما بدي روح على القلعة، ابني عم ينزف", "I don't want to see the museum, my friend is not breathing"])
def test_an_emergency_stays_one(service: SyriaChatService, question: str) -> None:
    assert _ask(service, question)["crag_verdict"] == "SAFETY_OVERRIDE"


def test_the_message_is_split() -> None:
    assert split_off_the_unwanted("ابني ما بيحب المتاحف، وين روح بحلب؟") == (["المتاحف"], "وين روح بحلب ؟")
    assert split_off_the_unwanted("شو في بحلب غير القلعة والمتحف؟") == (["القلعة والمتحف"], "شو في بحلب ؟")
    assert split_off_the_unwanted("شو في بحلب؟") == ([], "شو في بحلب ؟")
