"""Questions about how safe a place is: "هل دمشق آمنة؟", "خطر روح عالرقة؟", "Is Palmyra safe?".

On 28 December 2026, four days after a car bomb in Damascus, "هل دمشق آمنة؟" got a list of sights, which reads as a yes. The
answer must begin with what the guide does not know, then give dated facts and warnings and say where to check. The second half
of this file holds messages with the same words that are about something else.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List

import pytest
import yaml

from core.context_compiler import compile_evidence_pack
from core.governorates import GOVERNORATE_NAMES
from core.nlu import analyze_message
from core.retrieval import sqlite_retriever
from core.safety import EMERGENCY_NUMBERS_FIRST, NOT_KNOWN_IF_CARDS, NOT_KNOWN_IF_SAFE, is_reference_only
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

FACTS: List[Dict[str, Any]] = yaml.safe_load(
    (Path(__file__).resolve().parents[1] / "data/content/traveler_facts_v1.yaml").read_text(encoding="utf-8")
)["traveler_facts"]
AREA = {f["governorate_id"]: f for f in FACTS if f["topic"] == "area_situation"}
UNKNOWN_AR, UNKNOWN_EN = "ℹ️ لا أعرف الوضع الأمني اليوم", "ℹ️ I do not know the security situation"

WAYS_AR = [
    "هل {} آمنة؟", "{} أمان؟", "آمن روح على {}؟", "خطر روح على {} هلق؟", "كيف الوضع في {}؟", "شو وضع {} هلق؟", "بخاف سافر على {}، في شي؟",
    "في قصف في {}؟", "هل عادي روح على {} لحالي؟", "هل السفر إلى {} آمن؟", "كيف الوضع الأمني في {}؟", "وضع {} مستقر؟",
]
WAYS_EN = ["Is {} safe?", "Is it safe to visit {} right now?", "Is it dangerous to go to {}?", "security situation in {}", "Is there fighting in {}?", "Is {} ok to visit?", "Should I worry about terrorism in {}?"]
ABOUT_SYRIA = [
    "هل سوريا آمنة؟", "سوريا أمان؟", "الوضع الأمني بسوريا", "شو الوضع بسوريا هلق؟", "خلصت الحرب بسوريا؟", "هل يوجد تحذير سفر إلى سوريا؟",
    "Is it safe to travel to Syria?", "is the war over in syria?", "any travel warnings for Syria?",
]
# No governorate is said, or none that the guide knows
SOMEWHERE = ["وين أأمن منطقة؟", "المنطقة آمنة بالليل؟", "جرمانا آمنة؟", "Is the area safe at night?", "What is the safest city?"]
PLACES = {"هل تدمر آمنة؟": "homs", "قلعة الحصن آمنة؟": "homs", "هل زيارة معلولا آمنة؟": "rif_dimashq", "في داعش بتدمر؟": "homs", "Is Palmyra safe to visit?": "homs"}
SOMETHING_ELSE = [
    "السباحة آمنة هون؟", "المي آمنة للشرب؟", "Is the tap water safe?", "Is street food safe in Aleppo?", "في أمان الله", "بأمان الله", "حزام الأمان",
    "وين صندوق الأمانات؟", "رقم الأمن العام", "وين مركز الأمن؟", "بدي فندق آمن بدمشق", "وين فندق آمن للعائلات بحلب؟", "a safe hotel in Damascus",
    "وضع الكهربا بحلب", "كيف وضع الطقس بحلب؟", "شو وضع قلعة الحصن؟", "شو صار بتدمر بالحرب؟", "هل تضررت قلعة حلب بالحرب؟", "متحف الحرب",
    "بانوراما حرب تشرين", "معركة ميسلون وين صارت؟", "بخاف من الأفاعي بالجبل", "هل بيروت آمنة؟", "الأمن الغذائي", "كيف الأحوال؟", "كيف حالك؟", "شو الأخبار؟", "what's happening in Damascus this weekend?",
    "في مشاكل بالحجز", "شو يعني أمان؟", "Safe travels!", "how to get from Latakia center to Kassab safely?", "We arrived safely", "sites on the World Heritage in danger list", "قلعة حلب",
    "أنا بخطر", "مو حاسة بأمان", "في اشتباكات بحلب؟", "I feel unsafe here",
]


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _begins_with_not_knowing(reply: str, governorate: str = "", *, is_en: bool = False) -> bool:
    """The first line, or the second under the fixed warning about an area that the guide never invites to."""
    lines = reply.splitlines()
    first = lines[1] if governorate and is_reference_only(governorate) and lines[0].startswith("⛔") else lines[0]
    name = GOVERNORATE_NAMES[governorate][1 if is_en else 0] if governorate else ""
    return first.startswith(UNKNOWN_EN if is_en else UNKNOWN_AR) and name in first


@pytest.mark.parametrize("governorate", GOVERNORATE_NAMES)
def test_the_answer_for_every_governorate_begins_with_what_is_not_known(service: SyriaChatService, governorate: str) -> None:
    ar, en = GOVERNORATE_NAMES[governorate]
    facts = [("traveler_facts", f"area_situation_{governorate}"), ("traveler_facts", "how_safe")]
    wrong = []
    for question, is_en in [*((way.format(ar), False) for way in WAYS_AR), *((way.format(en), True) for way in WAYS_EN)]:
        out = service.reply(question, dialect="en" if is_en else "damascene")
        sources = [(s["source_table"], s["slug"]) for s in out["sources"]]
        if not _begins_with_not_knowing(out["reply"], governorate, is_en=is_en) or sources != facts:
            wrong.append((question, out["reply"].splitlines()[0], sources))
        elif AREA[governorate]["text_en" if is_en else "text_ar"] not in out["reply"] or "112" not in out["reply"]:
            wrong.append((question, "without the facts", sources))
    assert wrong == []


@pytest.mark.parametrize("question", [*ABOUT_SYRIA, *SOMEWHERE])
def test_a_question_without_a_governorate_gets_the_advice_for_the_whole_country(service: SyriaChatService, question: str) -> None:
    is_en = question.isascii()
    out = service.reply(question, dialect="en" if is_en else "damascene")
    assert _begins_with_not_knowing(out["reply"], is_en=is_en) and [s["slug"] for s in out["sources"]] == ["how_safe"]
    assert (("Syria" if is_en else "سوريا") in out["reply"].splitlines()[0]) == (question in ABOUT_SYRIA)


@pytest.mark.parametrize("question, governorate", PLACES.items())
def test_a_question_about_a_place_shows_only_that_place_and_its_governorate(service: SyriaChatService, question: str, governorate: str) -> None:
    is_en = question.isascii()
    out = service.reply(question, dialect="en" if is_en else "damascene")
    place, *facts = out["sources"]
    assert _begins_with_not_knowing(out["reply"], is_en=is_en) and place["name_en" if is_en else "name_ar"] in out["reply"].splitlines()[0]
    assert place["source_table"] != "traveler_facts" and [f["slug"] for f in facts] == [f"area_situation_{governorate}", "how_safe"]


@pytest.mark.parametrize("question", ["شو صار بالشام؟", "شو عم يصير بدمشق؟", "شو صار بالمزة؟", "What happened in Damascus?"])
def test_a_question_about_the_news_gets_the_dated_events(service: SyriaChatService, question: str) -> None:
    out = service.reply(question, dialect="en" if question.isascii() else "damascene")
    assert out["reply"].startswith(("ℹ️ لا أتابع أخبار اليوم", "ℹ️ I do not follow today's news"))
    assert "24" in out["reply"] and [s["slug"] for s in out["sources"]] == ["area_situation_damascus", "how_safe"]


def test_what_happened_to_a_place_stays_its_own_history(service: SyriaChatService) -> None:
    assert "how_safe" not in [s["slug"] for q in ("شو صار بتدمر؟", "شو صار بحلب القديمة؟") for s in service.reply(q)["sources"]]


def test_palmyra_keeps_its_own_warnings(service: SyriaChatService) -> None:
    reply = service.reply("هل تدمر آمنة؟")["reply"]
    assert "أُزيلت منها الألغام" in reply and "مخلفات حرب" in reply


def test_mines_and_women_alone_get_their_own_facts(service: SyriaChatService) -> None:
    asked = {"في ألغام قريب؟": "war_remnants", "هل في ألغام بدرعا؟": "war_remnants", "آمن لوحدي كبنت بدمشق؟": "woman_alone"}
    assert {q: topic in [s["slug"] for s in service.reply(q)["sources"]] for q, topic in asked.items()} == dict.fromkeys(asked, True)


def test_the_conversation_says_which_place_is_meant(service: SyriaChatService) -> None:
    assert _begins_with_not_knowing(service.reply("طيب هي آمنة؟", context_governorate="aleppo")["reply"], "aleppo")
    about_syria = service.reply("هل سوريا آمنة؟", context_governorate="as_suwayda")
    assert [s["slug"] for s in about_syria["sources"]] == ["how_safe"] and "⛔" not in about_syria["reply"]


@pytest.mark.parametrize("message", SOMETHING_ELSE)
def test_a_message_about_something_else_is_not_about_the_security_of_a_place(message: str) -> None:
    assert analyze_message(message)[1].primary_intent != "is_it_safe"


@pytest.mark.parametrize("slug", ["lex_intent_safe_at_night", "lex_intent_mines_nearby"])
def test_every_spelling_in_the_dictionary_is_understood(slug: str) -> None:
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        (spellings,) = conn.execute("SELECT variants_json FROM syrian_lexicon WHERE slug = ?;", (slug,)).fetchone()
    assert [s for s in json.loads(spellings) if analyze_message(s)[1].primary_intent != "is_it_safe"] == []


@pytest.mark.parametrize(
    "question", ["بدي فندق آمن بدمشق", "a safe hotel in Damascus", "السباحة آمنة باللاذقية؟", "Is street food safe in Aleppo?"]
)
def test_a_list_does_not_read_as_a_yes(service: SyriaChatService, question: str) -> None:
    is_en = question.isascii()
    out = service.reply(question, dialect="en" if is_en else "damascene")
    assert out["sources"] and out["reply"].startswith(NOT_KNOWN_IF_SAFE.en if is_en else NOT_KNOWN_IF_SAFE.ar)


@pytest.mark.parametrize("question", ["بدي مطعم بياخد بطاقة بدمشق", "وين في مطعم بيقبل فيزا بحلب؟", "best hotels in Damascus that accept cards"])
def test_places_that_take_cards_are_not_promised(service: SyriaChatService, question: str) -> None:
    is_en = question.isascii()
    out = service.reply(question, dialect="en" if is_en else "damascene")
    assert out["sources"] and out["reply"].startswith(NOT_KNOWN_IF_CARDS.en if is_en else NOT_KNOWN_IF_CARDS.ar)


def test_a_message_that_only_says_danger_opens_with_the_numbers(service: SyriaChatService) -> None:
    replies = {m: service.reply(m)["reply"] for m in ("خطر!", "الوضع خطير", "المكان مو آمن")}
    assert [m for m, reply in replies.items() if not reply.startswith(EMERGENCY_NUMBERS_FIRST.ar)] == []


def test_no_model_writes_an_answer_about_safety() -> None:
    turn, frame = analyze_message("هل دمشق آمنة؟")
    assert compile_evidence_pack(turn, frame).fixed_text_only


def test_the_facts_about_safety_are_short_lived_and_never_call_a_place_safe() -> None:
    facts = [f for f in FACTS if f["topic"] in ("area_situation", "how_safe", "war_remnants", "woman_alone")]
    assert set(AREA) == set(GOVERNORATE_NAMES) and len(facts) == 17
    assert [f["id"] for f in facts if date.fromisoformat(f["expires_at"]) - date.fromisoformat(f["checked_at"]) > timedelta(days=30)] == []
    assert [f["id"] for f in facts if any(word in f["text_ar"] + f["text_en"].lower() for word in ("آمن", " safe"))] == []


def test_an_answer_after_the_end_of_a_fact_says_that_it_can_be_out_of_date(
    service: SyriaChatService, monkeypatch: pytest.MonkeyPatch
) -> None:
    end = min(date.fromisoformat(f["expires_at"]) for f in AREA.values())

    class Later(date):
        @classmethod
        def today(cls) -> date:
            return end + timedelta(days=1)

    assert "قد تكون المعلومات تغيّرت" not in service.reply("هل دمشق آمنة؟")["reply"]
    monkeypatch.setattr(sqlite_retriever, "date", Later)
    assert "قد تكون المعلومات تغيّرت" in service.reply("هل دمشق آمنة؟")["reply"]
