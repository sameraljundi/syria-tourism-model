"""Where to buy something.

"وين بشتري دهب بحمص؟", "where to buy spices in Damascus" and "shopping in Latakia" found nothing, "gold market damascus" showed a crafts market that is closed,
and "سوق الذهب بدمشق" a bus line called "خط الذهب", although the pack says what each market is known for.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from typing import Any, Dict, List

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.nlu.shopping import GOODS
from core.retrieval.sqlite_retriever import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str, **context: Any) -> Dict[str, Any]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene", **context)


def _names(out: Dict[str, Any]) -> List[str]:
    return [line[2:].split(" — ")[0] for line in out["reply"].split("\n") if line.startswith("• ")]


def _says_there_are_no_prices(out: Dict[str, Any]) -> bool:
    return "لا أملك محلات أو أسعاراً موثّقة" in out["reply"] or "no verified shops or prices" in out["reply"]


@pytest.mark.parametrize("question, first", [
    ("وين بشتري دهب بحمص؟", "سوق الصاغة بحمص"), ("سوق الصاغة بحمص", "سوق الصاغة بحمص"), ("وين فيني اشتري ذهب بحماة؟", "سوق الصاغة بحماة"), ("سوق الذهب باللاذقية", "سوق الصاغة باللاذقية"),
    ("محل مجوهرات باللاذقية", "سوق الصاغة باللاذقية"), ("وين بشتري دهب بالقامشلي؟", "السوق القديم (القامشلي)"), ("gold market in Homs", "Souq al-Sagha Homs"), ("where can I buy jewellery in Latakia?", "Souq al-Sagha Latakia"),
    ("where to buy spices in Damascus", "Al-Buzuriyah Souq"), ("سوق البهارات بدمشق", "سوق البزورية"), ("وين بشتري هدايا من الشام؟", "سوق الحميدية"), ("souvenirs in Damascus", "Al-Hamidiyah Souq"),
    ("هدية لأمي من دمشق", "سوق الحميدية"), ("وين بشتري هدايا بحلب؟", "سوق المدينة (حلب)"), ("وين بشتري تياب بحمص؟", "السوق المسقوف (حمص)"), ("olive oil shop in Tartus", "Safita Old Hillside Market"),
    ("سوق النحاسين بحمص", "سوق النحاسين بحمص"), ("سوق العطارين باللاذقية", "السوق القديم (اللاذقية)"), ("سعر الصابون بحلب", "سوق المدينة (حلب)"),
    ("وين فيني لاقي بهارات منيحة بالشام", "سوق البزورية"), ("بدي اشتري شي هدية لرفيقتي من حلب", "سوق المدينة (حلب)"), ("where can I buy a gift for my wife in Damascus", "Al-Hamidiyah Souq"), ("any gold shops near Homs?", "Souq al-Sagha Homs"),
    ("where can I get good cheap spices in Aleppo", "Souq al-Saqatiyah"), ("وين في محلات ذهب باللاذقية لو سمحت", "سوق الصاغة باللاذقية"), ("I'm looking for handmade soap in Latakia", "Latakia Old Souq & Bazaar Quarter"),
 ("where can I buy leather shoes in Aleppo", "Souq al-Saqatiyah"),
])
def test_the_market_that_is_known_for_it(service: SyriaChatService, question: str, first: str) -> None:
    out = _ask(service, question)
    assert out["crag_verdict"] == "CORRECT" and _names(out)[:1] == [first] and _says_there_are_no_prices(out), out["reply"]


def _markets() -> List[sqlite3.Row]:
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute("SELECT * FROM souqs_and_khans").fetchall()


@pytest.mark.parametrize("goods, word", [("spices", "بهارات"), ("clothes", "تياب"), ("gifts", "هدايا"), ("fabric", "قماش"), ("copper", "نحاسيات"), ("nuts", "مكسرات"), ("soap", "صابون"), ("olive_oil", "زيت زيتون")])
@pytest.mark.parametrize("governorate", sorted(set(GOVERNORATE_NAMES) - {"quneitra", "as_suwayda"}))
def test_only_markets_that_are_known_for_it(service: SyriaChatService, governorate: str, goods: str, word: str) -> None:
    out = _ask(service, f"وين بشتري {word} بمحافظة {GOVERNORATE_NAMES[governorate][0]}؟")
    if "أسواق تُعرف في سجلاتي" not in out["reply"]:
        assert "لا أملك هنا سوقاً مسجّلاً" in out["reply"] or governorate == "idlib", out["reply"]  # Idlib has only old khans on record
        return
    sold = {r["name_ar"]: json.loads(r["traditional_goods_json"]) for r in _markets() if r["governorate_id"] == governorate}
    for name in _names(out):
        assert any(GOODS[goods].sold.search(s) for s in sold[name]) if name in sold else GOODS[goods].market.search(name.replace("ة", "ه")), name


@pytest.mark.parametrize("question", ["سوق الذهب بحلب", "gold souq in Aleppo", "وين بشتري دهب بدمشق؟", "gold market damascus", "محلات فضة بدمشق"])
def test_says_so_when_no_market_is_known_for_it(service: SyriaChatService, question: str) -> None:
    """Souq al-Sagha in Damascus is in the pack for reference only, so it is not named."""
    out = _ask(service, question)
    assert out["reply"].startswith(("لا أملك هنا سوقاً مسجّلاً", "I have no recorded market for")) and len(_names(out)) >= 2, out["reply"]
    assert not [n for n in _names(out) if "الصاغة" in n or "Sagha" in n or "خط" in n], out["reply"]


@pytest.mark.parametrize("question", ["shopping in Latakia", "وين بتسوق باللاذقية؟", "shops in Latakia"])
def test_shopping_of_any_kind(service: SyriaChatService, question: str) -> None:
    names = _names(_ask(service, question))
    assert len(names) == 2 and any("Jableh" in n or "جبلة" in n for n in names), names


def test_damaged_markets_come_last_and_say_so(service: SyriaChatService) -> None:
    lines = [line for line in _ask(service, "وين بشتري بهارات بحلب؟")["reply"].split("\n") if line.startswith("• ")]
    assert "سوق العطارين" in lines[-1] and "متضرّر" in lines[-1] and "متضرّر" not in lines[0], lines


@pytest.mark.parametrize("governorate", ["quneitra", "as_suwayda"])
def test_no_shopping_where_travelers_are_not_sent(service: SyriaChatService, governorate: str) -> None:
    out = _ask(service, f"وين بشتري هدايا ب{GOVERNORATE_NAMES[governorate][0]}؟")
    assert out["reply"].startswith("⛔") and not [n for n in _names(out) if "سوق" in n], out["reply"]


@pytest.mark.parametrize("question", ["وين بشتري دهب بسوريا؟", "سعر الذهب اليوم بسوريا", "how much is gold in Syria"])
def test_the_whole_country(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question, context_governorate="tartus")
    assert len(_names(out)) == 4 and out["active_governorate"] is None and _says_there_are_no_prices(out), out["reply"]


@pytest.mark.parametrize("question", ["وين بشتري دهب؟", "سوق الصاغة", "بدي اشتري تياب"])
def test_asks_for_the_city(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert out["crag_verdict"] == "CLARIFICATION_NEEDED" and "110" not in out["reply"], out["reply"]
    assert _names(_ask(service, question, context_governorate="homs")), "the city of the conversation"


def test_not_the_market_that_is_excluded(service: SyriaChatService) -> None:
    out = _ask(service, "وين بشتري هدايا بدمشق غير الحميدية؟")
    assert out["reply"].startswith("هذا ما عندي، من دون «الحميدية»") and _names(out) and not [n for n in _names(out) if "الحميدية" in n], out["reply"]


def test_somebody_in_trouble_keeps_the_emergency_numbers(service: SyriaChatService) -> None:
    for question in ("راحت شنطتي بمحل الهدايا بدمشق", "the gold shop in Aleppo cheated me what do I do", "where to find a doctor in the spice market Damascus"):
        assert "110" in _ask(service, question)["reply"], question


@pytest.mark.parametrize("question", [
    "سوق الحرير بحمص", "سوق العطارين بحلب", "سوق الحميدية", "أسواق اللاذقية", "وين بشتري حلويات بدمشق؟", "وين بشتري دوا بدمشق؟", "وين بشتري شريحة موبايل بدمشق؟", "I can't find my shoes", "انسرق الدهب تبعي بالفندق",
    "راحت شنطتي بمحل الهدايا بدمشق", "the gold shop in Aleppo cheated me what do I do", "I got burned by hot olive oil in Aleppo where to buy cream", "where to find a doctor in the spice market Damascus",
    "أعشاب للسعال وين بشتري بدمشق", "someone snatched a gold necklace at the souk in Damascus", "عندي تحسس من الفستق وين بلاقي اكل بحلب", "is it legal to buy antiques in Damascus", "كم غرام دهب فيني طالع معي من سوريا",
    "وين بلاقي رز بالخضار", "وين بلاقي كباب بالفستق بحلب", "where can I find ice cream with pistachio in Damascus", "where can I find the copper statue in Damascus museum", "where can I find the gold treasure of Mari",
    "وين بصرف مصاري بسوق الصاغة بحمص", "how much gold can I take out of Syria?", "هل بقدر اشتري بالدولار؟", "في سجاد بالجامع الأموي؟", "قلعة حلب", "محل اكل بسوق الحميدية", "where to buy alcohol in Damascus", "بدي اشتري سلاح", "عندي حساسية من المكسرات",
])
def test_other_questions_are_read_as_before(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert not _says_there_are_no_prices(out) and "سوقاً مسجّلاً" not in out["reply"], out["reply"]
