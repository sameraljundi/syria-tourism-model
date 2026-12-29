"""Questions about money: which pounds are valid, whether cards and dollars work, where to change money.

All of these found no record on 28 December 2026, five months after the old notes stopped being valid. The other half of
this file holds messages that only mention money: lunch, a hotel, a visa, a stolen wallet.
"""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, get_args

import pytest
import yaml

from core.governorates import GOVERNORATE_NAMES
from core.nlu import analyze_message
from core.nlu.money_questions import MoneyTopic
from core.nlu.safety_questions import SafetyTopic
from core.nlu.visiting_rules import ABOUT_TRAVEL_PAPERS, FactTopic
from core.retrieval import sqlite_retriever
from core.safety import advisories_for
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

PATH = Path(__file__).resolve().parents[1] / "data/content/traveler_facts_v1.yaml"
FACTS: List[Dict[str, Any]] = yaml.safe_load(PATH.read_text(encoding="utf-8"))["traveler_facts"]

OLD_AND_NEW = [
    "شو الفرق بين الليرة القديمة والجديدة؟", "بدفع بالقديمة ولا بالجديدة؟", "شو العملة بسوريا؟", "كم صفر حذفوا من الليرة؟",
    "معي ليرات قديمة شو بعمل فيها؟", "معي أوراق قديمة من 5000، شو بعمل؟", "الليرة القديمة بتمشي؟", "لسا بتمشي العملة القديمة؟", "شو فئات الليرة الجديدة؟",
    "ورقة 500 جديدة كم قديمة؟", "5000 ليرة قديمة كم جديدة؟", "هل ما زالت العملة القديمة صالحة", "حذف صفرين من الليرة السورية",
    "التكسي بيقبل الليرة القديمة؟", "المطاعم بتاخد الليرة القديمة؟", "What is the new Syrian pound?", "What currency is used in Syria?",
    "old vs new Syrian pounds", "Can I still use old Syrian banknotes?",
]
PAYING = [
    "وين بصرف دولار؟", "وين فيني صرّف دولار بدمشق؟", "بيقبلوا دولار بسوريا؟", "فيني ادفع بالبطاقة؟", "بتشتغل الفيزا بسوريا؟",
    "في صراف آلي بدمشق؟", "قديش الدولار اليوم؟", "سعر الصرف", "كيف بدفع بسوريا؟", "كم لازم جيب مصاري معي؟", "لازم كاش؟",
    "الفنادق بتاخد دولار؟", "المطاعم بيقبلوا بطاقات؟", "شو سعر الليرة مقابل الدولار؟", "Can I pay with dollars?",
    "وين أقرب صرافة؟", "معي 100$ وين بصرفهن؟", "كم سعر السوق السوداء؟", "ما اشتغلت بطاقتي بالمحل", "Do credit cards work in Syria?", "Are there ATMs in Damascus?", "Where can I exchange money in Aleppo?", "How much cash should I bring?",
    "exchange rate", "Can I pay by card in Damascus hotels?", "do restaurants in Aleppo take cards?",
]
ONLY_MENTIONS_MONEY = [
    "معي ألف ليرة جديدة، وين بتغدى بحمص؟", "بدي مطعم بياخد بطاقة بدمشق", "بدي فندق رخيص بدفع كاش", "best hotels that accept cards",
    "معي كاش بس وين بفطر بحماة؟", "قديش بدفع بمطعم بالجديدة؟", "قديش بدفع لفوت عالقلعة؟", "كم الفيزا لسوريا؟", "كيف بطلع فيزا؟",
    "How do I get a visa for Syria?", "معي 300 دولار بتكفيني يومين بحلب؟", "ميزانيتي 500 دولار لأسبوع", "انسرقت مصاريي",
    "ضاع جزداني وفيه مصاري وبطاقات", "سرقوا مني الفلوس", "بنتي بلعت ليرة", "دخيلك عم انزف وما معي مصاري", "المدينة القديمة بدمشق",
    "القلعة القديمة والجديدة", "شو في جديد بحلب؟", "SIM card for tourists", "بطاقة صعود الطائرة", "What should I bring to Palmyra?",
    "Can you change the language?", "بدل ما روح عحلب بروح عحمص؟", "كيف اتصرف اذا ضعت؟", "مطعم الجديدة", "قديش التكسي بالليرة؟", "قديش ليرة الذهب؟",
]


# Entries of the project's dictionary about money, with the fact that answers them, or none
DICTIONARY = {
    "lex_log_lira_old": "old_and_new_pound", "lex_log_lira_new": "old_and_new_pound", "lex_log_delete_two_zeros": "old_and_new_pound",
    "lex_social_lira_jdideh_hazf_sifrein": "old_and_new_pound", "lex_social_lira_adimeh_bil_jeb": "old_and_new_pound",
    "lex_intent_card_or_cash_shop": "paying_and_exchange", "lex_intent_cash_on_arrival": "paying_and_exchange", "lex_log_cash": "paying_and_exchange",
    "lex_log_sarafa": "paying_and_exchange", "lex_log_exchange_rate": "paying_and_exchange", "lex_log_bank_card": "paying_and_exchange",
    "lex_log_card_not_working": "paying_and_exchange", "lex_log_atm": "paying_and_exchange", "lex_log_dollar": "paying_and_exchange",
    "lex_social_souk_mowazi_dollar": "paying_and_exchange",
    "lex_log_gold_lira": "", "lex_log_hawala": "", "lex_social_hawalat_bil_lira": "", "lex_log_visa_on_arrival": "", "lex_log_sim_card": "",
    "lex_intent_exchange_if_not_fit": "",
}
# These spellings leave out the word for money, so on their own they say nothing about it
WITHOUT_THE_WORD = {
    "بالقديم", "عالقديم", "بالقديم لو سمحت", "قديمة", "bil 2adeem", "بالجديد", "عالجديد", "بالجديد لو سمحت", "جديدة", "bil jdeed", "صفرين",
    "عشرة ملايين قديمة", "ما بتشتغل", "bita2a ma btishtighil", "بنكية", "آلي", "US dollar",
}


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


@pytest.mark.parametrize(
    "question, topic", [*((q, "old_and_new_pound") for q in OLD_AND_NEW), *((q, "paying_and_exchange") for q in PAYING)]
)
def test_a_question_about_money_gets_the_fact(service: SyriaChatService, question: str, topic: str) -> None:
    out = service.reply(question)
    assert [(s["source_table"], s["slug"]) for s in out["sources"]] == [("traveler_facts", topic)]
    checked = "28 December 2026" if question.isascii() else "28 كانون الأول 2026"
    assert checked in out["reply"] and "113" not in out["reply"] and "⛔" not in out["reply"]


@pytest.mark.parametrize("message", ONLY_MENTIONS_MONEY)
def test_a_message_that_only_mentions_money_is_not_about_it(message: str) -> None:
    assert analyze_message(message)[1].primary_intent != "money_and_payment"


@pytest.mark.parametrize("slug, topic", DICTIONARY.items())
def test_every_spelling_in_the_dictionary_is_understood(slug: str, topic: str) -> None:
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        (spellings,) = conn.execute("SELECT variants_json FROM syrian_lexicon WHERE slug = ?;", (slug,)).fetchone()
    understood = {s: analyze_message(s)[1].hard_constraints.get("money_topics", []) for s in json.loads(spellings) if s not in WITHOUT_THE_WORD}
    assert understood and {s: found for s, found in understood.items() if found != ([topic] if topic else [])} == {}


def test_every_topic_has_a_fact_in_the_pack() -> None:
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        in_pack = {(t, g): (ar, en) for t, g, ar, en in conn.execute("SELECT topic, governorate_id, text_ar, text_en FROM traveler_facts;")}
    assert in_pack == {(f["topic"], f.get("governorate_id", "nationwide")): (f["text_ar"], f["text_en"]) for f in FACTS}
    assert {topic for topic, governorate in in_pack if governorate == "nationwide"} == {*get_args(MoneyTopic), *get_args(SafetyTopic), *get_args(FactTopic)} - ABOUT_TRAVEL_PAPERS  # see `test_travel_papers.py`
    assert {governorate for topic, governorate in in_pack if topic == "area_situation"} == set(GOVERNORATE_NAMES)


@pytest.mark.parametrize("fact", FACTS, ids=lambda f: f["id"])
def test_a_fact_has_sources_an_end_and_the_same_numbers_in_both_languages(fact: Dict[str, Any]) -> None:
    # One source is enough for what the travel advice of a government itself says
    assert len(fact["source_urls"]) >= (1 if fact["id"] == "woman_alone" else 2) and all(u.startswith("https://") for u in fact["source_urls"])
    assert timedelta(0) < date.fromisoformat(fact["expires_at"]) - date.fromisoformat(fact["checked_at"]) <= timedelta(days=90)
    numbers = [sorted(re.findall(r"\d+", fact[text].replace(",", ""))) for text in ("text_ar", "text_en")]
    # "50 جديدة" and "ليرة جديدة واحدة": the one new pound is a word in Arabic
    assert [n for n in numbers[1] if n != "1"] == [n for n in numbers[0] if n != "1"]


def test_an_answer_after_the_end_of_a_fact_says_that_it_can_be_out_of_date(
    service: SyriaChatService, monkeypatch: pytest.MonkeyPatch
) -> None:
    fresh = service.reply("شو العملة بسوريا؟")["reply"]
    end = max(date.fromisoformat(f["expires_at"]) for f in FACTS)

    class Later(date):
        @classmethod
        def today(cls) -> date:
            return end + timedelta(days=1)

    monkeypatch.setattr(sqlite_retriever, "date", Later)
    assert "قد تكون المعلومات تغيّرت" not in fresh
    assert "قد تكون المعلومات تغيّرت" in service.reply("شو العملة بسوريا؟")["reply"]
    assert "can have changed" in service.reply("What currency is used in Syria?", dialect="en")["reply"]


@pytest.mark.parametrize("gid", [g for g in GOVERNORATE_NAMES if advisories_for([g])])
def test_the_warning_comes_with_the_governorate_in_the_question(service: SyriaChatService, gid: str) -> None:
    """Not with the one that the conversation was about before: which notes are valid is the same everywhere."""
    asked = service.reply(f"بيقبلوا دولار ب{GOVERNORATE_NAMES[gid][0]}؟", context_governorate=gid)
    before = service.reply("بيقبلوا دولار؟", context_governorate=gid)
    for advisory in advisories_for([gid]):
        assert advisory.ar in asked["reply"] and advisory.ar not in before["reply"]
    assert before["active_governorate"] == gid
