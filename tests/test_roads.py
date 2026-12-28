"""The road between two places: every recorded road is asked for, in both directions and in several wordings."""

from __future__ import annotations

import json
import re
import sqlite3
from itertools import permutations
from typing import List

import pytest

from core.retrieval.roads import distance_and_time, find_way, _load
from core.safety import is_reference_only
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService


def _rows(sql: str) -> List[sqlite3.Row]:
    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute(sql).fetchall()


ROADS = _rows(
    "SELECT c.*, a.name_ar AS from_ar, a.name_en AS from_en, a.governorate_id AS from_gov, "
    "b.name_ar AS to_ar, b.name_en AS to_en, b.governorate_id AS to_gov FROM inter_city_corridors c "
    "JOIN corridor_places a ON a.name = c.origin JOIN corridor_places b ON b.name = c.destination ORDER BY c.id;"
)
NOT_CHECKED = {"ar": "لا أعرف حالة الطريق الآن", "en": "I do not know the state of the road now"}


def _joined(letter: str, name: str) -> str:
    """The way people write it: "لحلب", "للرقة", "عطرطوس", "عالحسكة"."""
    if letter == "ل" and name.startswith("ال"):
        return "ل" + name[1:] if name.startswith("الل") else "لل" + name[2:]
    return letter + name


ARABIC = {
    "كيف بروح من {a} {lb}؟": lambda a, b: (a, _joined("ل", b)),
    "قديش المسافة بين {a} {lb}؟": lambda a, b: (a, _joined("و", b)),
    "كم ساعة من {a} {lb}": lambda a, b: (a, _joined("ع", b)),
    "في باص {lb} من {a}؟": lambda a, b: (a, f"على {b}"),
}
ENGLISH = ("How do I get from {a} to {b}?", "How far is {b} from {a}?", "distance between {a} and {b}")


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def test_every_road_has_places_with_names() -> None:
    assert len(ROADS) == _rows("SELECT COUNT(*) FROM inter_city_corridors;")[0][0] >= 64


@pytest.mark.parametrize("template", ARABIC)
def test_every_recorded_road_is_answered_in_arabic(service: SyriaChatService, template: str) -> None:
    wrong = []
    for road in ROADS:
        for a, b in permutations((road["from_ar"], road["to_ar"])):
            first, second = ARABIC[template](a, b)
            question = template.format(a=first, lb=second)
            reply = service.reply(question, dialect="damascene")["reply"]
            facts = distance_and_time(road["distance_km"], road["drive_min_typical"])
            if f"**من {a} إلى {b}:** {facts}" not in reply or NOT_CHECKED["ar"] not in reply or re.search("[a-z]{3}", reply):
                wrong.append((question, reply[:120]))
    assert wrong == []


@pytest.mark.parametrize("template", ENGLISH)
def test_every_recorded_road_is_answered_in_english(service: SyriaChatService, template: str) -> None:
    wrong = []
    for road in ROADS:
        for a, b in permutations((road["from_en"], road["to_en"])):
            question = template.format(a=a, b=b)
            reply = service.reply(question, dialect="en")["reply"]
            facts = distance_and_time(road["distance_km"], road["drive_min_typical"], is_en=True)
            if f"**{a} → {b}:** {facts}" not in reply or NOT_CHECKED["en"] not in reply:
                wrong.append((question, reply[:120]))
    assert wrong == []


def test_area_warnings_come_with_the_road_and_nobody_is_sent_to_a_reference_only_area(service: SyriaChatService) -> None:
    for road in ROADS:
        reply = service.reply(f"كيف بروح من {road['from_ar']} {_joined('ل', road['to_ar'])}؟", dialect="damascene")["reply"]
        governorates = {road["from_gov"], road["to_gov"]}
        if any(is_reference_only(g) for g in governorates):
            assert reply.startswith("⛔"), road["slug"]
            assert "🚌" not in reply, road["slug"]
        if governorates & {"deir_ez_zor", "raqqa"}:
            assert "تنقّل نهاراً فقط" in reply, road["slug"]


@pytest.mark.parametrize("name", [name for r in _rows("SELECT other_names_json FROM corridor_places;") for name in json.loads(r[0])])
def test_other_names_of_a_place_are_understood(service: SyriaChatService, name: str) -> None:
    start = "Hama" if name.isascii() else "حماة"
    if name in ("7ama", "hamah"):
        start = "Homs"
    question = f"how do I get from {start} to {name}?" if name.isascii() else f"كيف بروح من {start} {_joined('ل', name)}؟"
    out = service.reply(question, dialect="en" if name.isascii() else "damascene")
    assert out["sources"] and out["sources"][0]["source_table"] == "inter_city_corridors", out["reply"][:200]


def test_records_of_a_road_agree_with_each_other_and_with_the_map() -> None:
    """A road is never shorter than the straight line, and the text of a record says the same as its numbers."""
    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        network = _load(conn)
    for road in network.roads:
        a, b = (network.places[e] for e in road.ends)
        assert 0.98 <= road.km / a.straight_km(b) <= 1.8, road.slug
        assert 40 <= road.km / (road.minutes / 60) <= 100, road.slug
    for row in ROADS:
        assert distance_and_time(row["distance_km"], row["drive_min_typical"]) in row["contextual_header_ar"], row["slug"]
        assert distance_and_time(row["distance_km"], row["drive_min_typical"], is_en=True) in row["contextual_header_en"], row["slug"]


def test_a_chain_of_roads_says_so_and_never_crosses_a_reference_only_area() -> None:
    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        places = list(_load(conn).places.values())
        chains = [way for a, b in permutations(places, 2) if (way := find_way(conn, a, b)) and len(way.roads) > 1]
    assert chains
    for way in chains:
        assert "قد يوجد طريق أقصر" in way.text(is_en=False)
        assert not any(is_reference_only(p.governorate_id) for p in way.stops[1:-1])
        assert way.km <= 1.5 * way.stops[0].straight_km(way.stops[-1])


@pytest.mark.parametrize(
    ("question", "says"),
    [
        ("كيف بروح على حلب؟", "من أين تنطلق؟"),
        ("كيف بروح عقلعة الحصن من حمص", "لا أملك سجلاً لهذا الطريق"),  # the recorded roads make a long detour
        ("من صيدنايا لمعلولا كيف بروح", "لا أملك سجلاً لهذا الطريق"),  # Saidnaya is on no recorded road
        ("كيف بروح من دمشق لبيروت؟", "معبر جديدة يابوس"),
        ("كيف بروح من عمان للشام؟", "نصيب"),
        ("في قطار من حلب للاذقية؟", "لا أملك معلومات عن القطارات"),
        ("كيف بروح على تدمر وأنا بحمص؟", "من حمص إلى تدمر"),
        ("الطريق من حمص لحماة مفتوح؟", "لا أعرف حالة الطريق الآن"),
    ],
)
def test_what_is_not_known_about_a_road_is_said(service: SyriaChatService, question: str, says: str) -> None:
    assert says in service.reply(question, dialect="damascene")["reply"]


@pytest.mark.parametrize(
    "question",
    [
        "مطاعم على الطريق بين دمشق وحمص", "شو الفرق بين حلب ودمشق", "تاريخ طريق الحرير بين حلب وتدمر", "كيف بوصل على قلعة حلب",
        "كيف بروح على سوق الحميدية بدمشق", "كيف بروح من البرامكة للمزة", "بدي روح على حلب", "وين بروح بحلب؟", "شو في بحمص وحماة؟",
        "رحلة من دمشق لحلب بثلاث أيام", "فندق قريب من الكراج بحلب",
        "How do I get to Bab Touma from Homs?", "Which is better, Homs or Hama?", "museums in Aleppo and Homs",
    ],
)
def test_a_question_about_something_else_is_not_about_a_road(service: SyriaChatService, question: str) -> None:
    reply = service.reply(question, dialect="en" if question.isascii() else "damascene")["reply"]
    assert not any(text in reply for text in NOT_CHECKED.values())


def test_a_model_never_writes_the_distance(monkeypatch: pytest.MonkeyPatch) -> None:
    service = SyriaChatService(llama_server_url="http://model.invalid", model_writes_answers=True)
    monkeypatch.setattr(service, "_generate_with_llama_server", lambda *args, **kwargs: "نحو 100 كم")
    out = service.reply("كيف بروح من دمشق لحلب؟", dialect="damascene")
    assert out["mode"] == "rag_deterministic"
    assert "355" in out["reply"]


@pytest.mark.parametrize(
    ("question", "dialect", "unknown", "note"),
    [
        ("is the road to Palmyra open?", "en", "I do not know the state of the road now", "The northern cemetery and the hippodrome are off limits"),
        ("هل الطريق من حمص لتدمر آمن؟", "damascene", "لا أعرف حالة الطريق الآن", "المقبرة الشمالية وميدان السباق ممنوعان"),
        ("الطريق على قلعة الحصن مفتوحة؟", "damascene", "لا أعرف حالة الطريق الآن", "متضرّر"),
    ],
)
def test_a_question_about_the_state_of_the_road_opens_with_what_is_unknown(
    service: SyriaChatService, question: str, dialect: str, unknown: str, note: str
) -> None:
    first, second = service.reply(question, dialect=dialect)["reply"].splitlines()[:2]
    assert unknown in first
    assert note in second


def test_the_way_to_a_place_says_when_the_place_is_closed_or_damaged(service: SyriaChatService) -> None:
    for question in ("كيف بروح من حمص لتدمر؟", "كيف بروح على تدمر؟"):
        assert "المقبرة الشمالية وميدان السباق ممنوعان" in service.reply(question, dialect="damascene")["reply"], question


def test_no_answer_in_arabic_shows_a_road_with_its_english_names(service: SyriaChatService) -> None:
    for question in ("نسيت جواز سفري بالفندق، شو بعمل؟", "بولمانات من حمص", "سفريات من اللاذقية"):
        roads = [s["name_ar"] for s in service.reply(question, dialect="damascene")["sources"] if s["source_table"] == "inter_city_corridors"]
        assert not re.search("[A-Za-z]", " ".join(roads)), question
