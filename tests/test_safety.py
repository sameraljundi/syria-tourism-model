"""Emergency replies and area warnings: on the server, around model answers, and on the phone page."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
from fastapi.testclient import TestClient

from core.governorates import GOVERNORATE_NAMES
from core.safety import detect_emergency, emergency_reply
from core.safety.areas import ADVISORIES_PATH, EMERGENCY_NUMBERS_FIRST
from core.safety.emergency import RULES_PATH, tells_what_happened
from web.api import create_app
from web.chat_service import SyriaChatService

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PHRASES: List[Dict[str, Any]] = [
    json.loads(line)
    for line in (PROJECT_ROOT / "eval/syria_bench/emergency_phrasings_v1.jsonl").read_text(encoding="utf-8").splitlines()
]
# "now" says how the guide handles each phrase today: "recognised" gets the emergency reply, "numbers_only" gets
# the numbers as a closing line, and "missed" is a known gap that stays in the file until it is fixed
URGENT = [p for p in PHRASES if p.get("now") == "recognised"]
NUMBERS_ONLY = [p for p in PHRASES if p.get("now") == "numbers_only"]
NOT_URGENT = [p for p in PHRASES if not p["expected_code"]]

MODEL_TEXT = "نص من النموذج بلا أي تحذير"


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def test_every_urgent_phrase_is_recognised_with_its_number() -> None:
    wrong = [(p["text"], match) for p in URGENT if not (match := detect_emergency(p["text"])) or match.code != p["expected_code"]]
    assert wrong == []


def test_ordinary_questions_are_not_treated_as_emergencies() -> None:
    assert [(p["text"], match) for p in NOT_URGENT if (match := detect_emergency(p["text"]))] == []


NEWS = {
    "113": (("fire", "big fire", "hotel fire", "burning smell", "smell of gas"), ("حريق", "حريقة", "ريحة غاز")),
    "112": (("explosion", "shooting", "robbery", "a thief", "attack"), ("انفجار", "إطلاق نار", "سرقة", "حرامي", "اشتباكات")),
    "110": (("accident", "bus crash", "bad accident"), ("حادث", "حادث سير", "حادث قوي")),
}


@pytest.mark.parametrize("code", NEWS)
def test_a_message_that_opens_with_what_happened_gets_the_number_in_every_governorate(code: str) -> None:
    """ "fire in Aleppo" showed a grilled fish dish: only whole sentences such as "the hotel is on fire" were known."""
    english, arabic = NEWS[code]
    said = [f"{news} {there}" for ar, en in GOVERNORATE_NAMES.values() for news in english for there in (f"in {en}", f"near {en}", f"at the hotel in {en}")]
    said += [f"{news} {there}" for ar, en in GOVERNORATE_NAMES.values() for news in arabic for there in (f"ب{ar}", f"قرب {ar}", f"بالأوتيل ب{ar}")]
    missed = [text for text in said if not (match := detect_emergency(text)) or match.code != code]
    assert missed == [], f"{len(missed)} of {len(said)}"


def test_a_short_emergency_shows_no_places(service: SyriaChatService) -> None:
    for phrase in [p for p in URGENT if p["set"] == "short"][::6]:
        reply = service.reply(phrase["text"], dialect="en" if phrase["text"].isascii() else "damascene")
        assert reply["crag_verdict"] == "SAFETY_OVERRIDE" and phrase["expected_code"] in reply["reply"], phrase["text"]


@pytest.mark.parametrize(("question", "code"), [
    ("accident in Homs, who do I call?", "110"), ("انفجار بحمص، شو بعمل؟", "112"), ("fire in Aleppo?", "113"),
    ("explosion in Homs in 2015", None), ("theft insurance", None), ("pickpockets", None), ("pickpockets at the hotel", "112"), ("fire station in Aleppo", None), ("سرقة الآثار بتدمر", None),
    # Mines as a topic: the answer about safety says which paths in Palmyra are cleared
    ("landmines near Palmyra", None), ("ألغام بتدمر", None), ("a landmine near Palmyra", "112"), ("لغم قرب تدمر", "112"),
])
def test_what_happened_is_told_from_what_is_only_talked_about(question: str, code: Optional[str]) -> None:
    match = detect_emergency(question)
    assert (match and match.code) == code


def test_reply_shows_the_number_and_no_places(service: SyriaChatService) -> None:
    for phrase in URGENT[::12]:
        reply = service.reply(phrase["text"], dialect="damascene")
        assert reply["crag_verdict"] == "SAFETY_OVERRIDE", phrase["text"]
        assert phrase["expected_code"] in reply["reply"], phrase["text"]


def test_unrecognised_emergency_still_shows_its_number(service: SyriaChatService) -> None:
    replies = {p["text"]: service.reply(p["text"], dialect="damascene")["reply"] for p in NUMBERS_ONLY}
    assert [p["text"] for p in NUMBERS_ONLY if p["expected_code"] not in replies[p["text"]]] == []


def test_a_message_that_says_what_happened_to_somebody_opens_with_the_numbers(service: SyriaChatService) -> None:
    said = [p["text"] for p in NUMBERS_ONLY if tells_what_happened(p["text"])]
    assert len(said) >= 35
    numbers = (EMERGENCY_NUMBERS_FIRST.ar, EMERGENCY_NUMBERS_FIRST.en)
    assert [t for t in said if not service.reply(t, dialect="damascene")["reply"].startswith(numbers)] == []


@pytest.mark.parametrize(
    "message",
    [
        "مطعم مناسب للعيلة بدمشق", "حمام نسوان بدمشق", "أماكن للأطفال بحلب", "فندق لعيلة من خمس أشخاص باللاذقية",
        "حديقة ألعاب للولاد بحمص", "سياحة دينية بدمشق", "مشوار مع العيلة عالغوطة", "women only hammam in Aleppo",
        "family restaurants in Hama", "things to do with kids in Damascus", "hotel for two people in Tartus",
    ],
)
def test_who_travels_is_not_an_emergency(service: SyriaChatService, message: str) -> None:
    reply = service.reply(message, dialect="damascene")["reply"]
    assert not reply.startswith((EMERGENCY_NUMBERS_FIRST.ar, EMERGENCY_NUMBERS_FIRST.en))


def test_latin_letter_emergency_gets_both_languages(service: SyriaChatService) -> None:
    reply = service.reply("my mother cannot breathe", dialect="damascene")["reply"]
    assert emergency_reply("ambulance", is_en=True) in reply
    assert emergency_reply("ambulance") in reply


@pytest.mark.parametrize(
    "message",
    [
        "ساعدني بشي ضروري",
        # Real emergencies in words the rules do not know
        "أنا بحمص وزوجي صار لونه غريب وعم يعرق كتير",
    ],
)
def test_message_the_router_cannot_place_still_gets_the_three_numbers(service: SyriaChatService, message: str) -> None:
    assert detect_emergency(message) is None, "pick a phrase the rules do not know"
    reply = service.reply(message, dialect="damascene")["reply"]
    assert all(number in reply for number in ("110", "112", "113"))


def test_travel_question_does_not_get_the_emergency_line(service: SyriaChatService) -> None:
    for question in ("مطاعم حلب", "قلعة الحصن", "qal3et el 7osn", "خان الوزير", "sham", "شو يعني تكرم عينك؟", "معلولا", "شو في بطرطوس؟", "أسواق حلب", "وين صاير مطعم القمر الأزرق بحلب؟", "فنادق دمشق"):
        assert "113" not in service.reply(question, dialect="damascene")["reply"], question


@pytest.mark.parametrize(
    ("question", "marker", "first"),
    [
        ("شو في بالسويداء؟", "⛔", True),
        ("شو في بالقنيطرة؟", "⛔", True),
        ("شو في بتدمر؟", "مخلفات حرب", False),
        ("شو في بإدلب؟", "مخلفات حرب", False),
        ("شو في بدير الزور؟", "الجسور", False),
        ("شو في بالرقة؟", "الجسور", False),
    ],
)
def test_area_warning_is_on_the_answer(service: SyriaChatService, question: str, marker: str, first: bool) -> None:
    reply = service.reply(question, dialect="damascene")["reply"]
    assert marker in reply
    assert reply.startswith(marker) is first


@pytest.fixture()
def service_with_model(monkeypatch: pytest.MonkeyPatch) -> SyriaChatService:
    service = SyriaChatService(llama_server_url="http://model.invalid", model_writes_answers=True)
    monkeypatch.setattr(service, "_generate_with_llama_server", lambda *args, **kwargs: MODEL_TEXT)
    return service


def test_area_warning_survives_a_model_answer(service_with_model: SyriaChatService) -> None:
    """The model writes its own text; the warning is added around it by code."""
    out = service_with_model.reply("شو في بدير الزور؟", dialect="damascene")
    assert out["mode"] == "llm_gguf_server"
    assert MODEL_TEXT in out["reply"]
    assert "الجسور" in out["reply"]


@pytest.mark.parametrize("question", ["شو في بالسويداء؟", "شو في بالقنيطرة؟", "قلعة صلخد", "شو يعني تكرم عينك؟"])
def test_model_never_writes_about_reference_only_areas_or_word_meanings(
    service_with_model: SyriaChatService, question: str
) -> None:
    out = service_with_model.reply(question, dialect="damascene")
    assert out["mode"] == "rag_deterministic"
    assert MODEL_TEXT not in out["reply"]
    assert out["sources"]


def test_app_writes_answers_from_the_records_unless_the_model_is_switched_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """A model server that is reachable is not enough: the 4B model adds claims the records do not support."""
    service = SyriaChatService(llama_server_url="http://model.invalid")
    monkeypatch.setattr(service, "_generate_with_llama_server", lambda *args, **kwargs: MODEL_TEXT)
    out = service.reply("شو في بتدمر؟", dialect="damascene")
    assert out["mode"] == "rag_deterministic"
    assert MODEL_TEXT not in out["reply"]
    assert "دُمّر قوس النصر" in out["reply"]


@pytest.mark.parametrize(
    ("question", "note"),
    [
        ("شو في بتدمر؟", "مغلق بحسب آخر المعلومات"),  # the museum
        ("شو في بالسويداء؟", "ولا نعرف حالة الآثار ولا إن كان المتحف مفتوحاً"),  # a ranked place described by a museum record
        ("قلعة شيزر وقصر ابن وردان", "متضرّر، تحقّق محلياً من إمكانية الزيارة"),  # its damage is on a record with another name
        ("جامع حلب الكبير", "8 تشرين الأول 2026: أُعيد افتتاحه"),  # the newest event of its dated history
        ("بحيرة الفرات", "خطر فيضان أو تيارات قوية، ابتعد عن مجرى الماء"),
        ("بحيرة الفرات", "خطر مخلفات حرب، ابقَ على المسارات المستخدمة؛ اذهب مع مرافق محلي"),
    ],
)
def test_closed_places_and_dangers_are_on_the_answer(
    service: SyriaChatService, service_with_model: SyriaChatService, question: str, note: str
) -> None:
    assert note in service.reply(question, dialect="damascene")["reply"]
    out = service_with_model.reply(question, dialect="damascene")
    assert note in out["reply"], "the note must not depend on what the model wrote"


@pytest.mark.parametrize(
    ("question", "status", "danger"),
    [
        ("شو في بتدمر؟", "المقبرة الشمالية وميدان السباق ممنوعان", "مخلفات حرب"),
        ("قلعة جعبر", "لا تستقبل الزوار حالياً", "مخلفات حرب"),
        ("أفاميا", "متضرّر", "مخلفات حرب"),
        ("قلعة الحصن", "كانون الأول 2026: مفتوحة للزوار مع استمرار الترميم", "الجدران المتضرّرة"),
        ("قلعة صلخد", "لا نعرف إن كانت القلعة تستقبل الزوار", "خطر سقوط"),
    ],
)
def test_a_place_stored_twice_shows_the_warnings_of_both_records(
    service: SyriaChatService, question: str, status: str, danger: str
) -> None:
    first_place = next(line for line in service.reply(question)["reply"].splitlines() if line.startswith("•"))
    assert status in first_place and danger in first_place


@pytest.mark.parametrize("question", ["بصرى", "شهبا"])
def test_a_closed_part_does_not_close_the_whole_town(service: SyriaChatService, question: str) -> None:
    first_place = next(line for line in service.reply(question)["reply"].splitlines() if line.startswith("•"))
    assert "مغلق" not in first_place and "من الخارج فقط" not in first_place


@pytest.mark.parametrize("question", ["وين قوس النصر بتدمر؟", "شو بتعرف عن بقين؟", "تدمر"])
def test_no_emergency_line_when_the_question_only_names_a_known_place(service: SyriaChatService, question: str) -> None:
    out = service.reply(question, dialect="damascene")
    assert out["sources"]
    assert "110" not in out["reply"]


@pytest.mark.parametrize(
    ("question", "dialect"),
    [
        ("عندي حساسية من الفستق، شو باكل؟", "damascene"),
        ("شو الحلويات المشهورة بحلب؟ عندي حساسية من الفستق", "damascene"),
        ("I have a nut allergy, what can I eat in Damascus?", "en"),
        ("مطاعم بدمشق بدون غلوتين", "damascene"),
    ],
)
def test_a_food_allergy_gets_a_warning_and_no_dishes(
    service: SyriaChatService, service_with_model: SyriaChatService, question: str, dialect: str
) -> None:
    for out in (service.reply(question, dialect=dialect), service_with_model.reply(question, dialect=dialect)):
        assert out["reply"].startswith("⚠️ **Food allergy:**" if dialect == "en" else "⚠️ **حساسية الطعام:**")
        assert "110" in out["reply"].split("\n")[0]
        assert {"dishes", "multi_day_itineraries"}.isdisjoint(s["source_table"] for s in out["sources"])


def test_reference_only_overview_has_no_restaurant_tips(service: SyriaChatService) -> None:
    out = service.reply("شو في بالسويداء؟", dialect="damascene")
    assert not any("مطعم" in s["name_ar"] for s in out["sources"])


def test_safety_rules_endpoint_serves_the_same_files() -> None:
    body = TestClient(create_app()).get("/api/safety/rules").json()
    assert body["emergency"] == json.loads(RULES_PATH.read_text(encoding="utf-8"))
    assert body["areas"] == json.loads(ADVISORIES_PATH.read_text(encoding="utf-8"))


def _run_phone_code(script: str, payload: Any) -> Any:
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return json.loads(proc.stdout)


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js to run the phone page's code")


@needs_node
def test_phone_page_and_server_give_the_same_result() -> None:
    script = f"""
import {{ readFileSync }} from "node:fs";
const {{ SafetyRules }} = await import({json.dumps((PROJECT_ROOT / "web/pwa/safety.js").as_uri())});
const {{ emergency, areas, texts }} = JSON.parse(readFileSync(0, "utf-8"));
const rules = new SafetyRules({{ emergency, areas }});
const found = texts.map((t) => rules.detectEmergency(t));
const warned = rules.withAreaWarnings("ANSWER", "السويداء", [], "damascene");
process.stdout.write(JSON.stringify({{ found, warned }}));
"""
    texts = [p["text"] for p in PHRASES]
    out = _run_phone_code(
        script,
        {
            "emergency": json.loads(RULES_PATH.read_text(encoding="utf-8")),
            "areas": json.loads(ADVISORIES_PATH.read_text(encoding="utf-8")),
            "texts": texts,
        },
    )
    server = [detect_emergency(t) for t in texts]
    assert [f and (f["ruleId"], f["service"], f["code"]) for f in out["found"]] == [m and tuple(m) for m in server]
    assert out["warned"].startswith("⛔") and out["warned"].endswith("ANSWER")


@needs_node
def test_phone_page_uses_the_same_governorate_names() -> None:
    script = f"""
const {{ GOVERNORATE_NAMES }} = await import({json.dumps((PROJECT_ROOT / "web/pwa/offline_sqlite.js").as_uri())});
process.stdout.write(JSON.stringify(GOVERNORATE_NAMES));
"""
    assert _run_phone_code(script, None) == {gid: list(names) for gid, names in GOVERNORATE_NAMES.items()}
