""" "How do I get from Homs to Jaramana?" listed bus lines in Homs, and "nearest border" or "sim card at the airport" the roads from Homs to Palmyra and from Aleppo to Raqqa."""

from __future__ import annotations

import re
import sqlite3
from typing import Iterator, List, Optional, Tuple

import pytest

from core.ingress import process_ingress
from core.nlu.only_asks import words_left
from core.retrieval.crossings import find_crossing_question
from core.retrieval.roads import find_road_question, places_with_a_road, roads_from, town_beside, towns_near
from core.safety import is_reference_only
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

NUMBERS = ("**Ambulance 110**", "**الإسعاف 110**")


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


@pytest.fixture(scope="module")
def conn() -> Iterator[sqlite3.Connection]:
    with sqlite3.connect(DEFAULT_DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        yield connection


def _reply(service: SyriaChatService, question: str, context: Optional[str] = None) -> str:
    return service.reply(question, dialect="en" if question.isascii() else "damascene", context_governorate=context)["reply"]


def _has_the_numbers(reply: str) -> bool:
    return any(numbers in reply for numbers in NUMBERS)


def _ends(conn: sqlite3.Connection, question: str) -> Optional[Tuple[str, str]]:
    found = find_road_question(conn, process_ingress(question).clean_text)
    return (found.start.id if found.start else "", found.end.id if found.end else ",".join(p.id for p in found.region)) if found else None


@pytest.mark.parametrize("question, ends", [
    ("سرفيس عحمص", ("", "homs")), ("رحلة بالباص لحمص", ("", "homs")), ("microbus to Homs", ("", "homs")), ("taxi to Aleppo", ("", "aleppo")), ("bus from Homs", ("homs", "")), ("باص من حلب", ("aleppo", "")),
    ("taxi from Latakia", ("latakia", "")), ("bus from Palmyra", ("palmyra", "")), ("roads in Homs", ("homs", "")), ("شو وضع الطرقات بحلب", ("aleppo", "")), ("كيف روح من الشام عالساحل؟", ("damascus", "latakia,tartus")), ("من الشام عالساحل", ("damascus", "latakia,tartus")),
    ("how do I get to the coast?", ("", "latakia,tartus")),
])
def test_a_ride_to_or_from_a_whole_city_is_a_road(conn: sqlite3.Connection, question: str, ends: Tuple[str, str]) -> None:
    assert _ends(conn, question) == ends


@pytest.mark.parametrize("message", [
    "buses in Homs", "باصات بحمص", "السرفيس عحمص عمل حادث", "the microbus to Homs crashed", "the bus from Homs was attacked", "I need to escape from Homs by bus", "road accident in Homs", "bus from Aleppo Citadel to Bab al-Hadid",
    "هل في باص من حمص لعند صيدنايا", "my husband hits me, bus from Homs", "انخطف أخي بطريق حمص",
    "stranded on the road to the coast", "باص الساحل ضربوه", "is the road to the coast safe", "how do I get from the coast to southern Syria", "I fled from Lebanon to Homs", "رحلوني من تركيا لحلب", "send money from Turkey to Aleppo",
    "اخدوه من حمص لسجن تدمر",
])
def test_a_message_that_says_more_asks_for_no_list_of_roads(conn: sqlite3.Connection, message: str) -> None:
    assert _ends(conn, message) is None


@pytest.mark.parametrize("question, first, road", [
    ("bus from Homs", "Where do you want to go? These are some of the roads I have from there:", "• Homs → Damascus: about 162 km"), ("سرفيس عحمص", "من أين تنطلق؟ هذه الطرق المسجّلة عندي:", "• من دمشق إلى حمص: نحو 162 كم"),
    ("كيف روح من الشام عالساحل؟", "هذه الطرق المسجّلة عندي:", "• من دمشق إلى طرطوس: نحو 260 كم"), ("bus from the coast to Damascus", "These are the roads I have:", "• Latakia → Damascus: about 345 km"),
    ("what city is near Homs?", "These are the nearest cities and towns in my records:", "• Homs → Hama: about 47 km"), ("which towns are close to Latakia?", "These are the nearest", "• Latakia → Jableh: about 28 km"),
    ("شو في مدن قريبة من حماة؟", "هذه أقرب المدن والبلدات في سجلاتي:", "• من حماة إلى السلمية: نحو 32 كم"),
])
def test_the_roads_of_a_city(service: SyriaChatService, question: str, first: str, road: str) -> None:
    lines = _reply(service, question).split("\n")
    assert lines[0].startswith(first) and any(line.startswith(road) for line in lines), lines


@pytest.mark.parametrize("question, said", [
    ("how do I get from Homs to Jaramana", ["no record of a road to Jaramana. It lies about 6 km from Damascus in a straight line", "**Homs → Damascus:** about 162 km"]),
    ("كيف بروح من جرمانا لحلب", ["لا أملك سجلاً لطريق من جرمانا. يبعد المكان نحو 6 كم بخط مستقيم عن دمشق", "**من دمشق إلى حلب:**"]),
    ("from Latakia to Amrit", ["no record of a road to Amrit", "km from Tartus in a straight line", "**Latakia → Tartus:**"]), ("كيف بروح من حمص على بلودان", ["إلى بلودان", "عن دمشق", "**من حمص إلى دمشق:**"]),
    ("هل في باص من حمص لعند صيدنايا", ["صيدنايا", "عن دمشق", "**من حمص إلى دمشق:**"]),
    ("how do I get from Damascus to Serjilla", ["no record of a road to Serjilla", "Ancient Villages of Northern Syria", "⚠️ Danger from remnants of war"]), ("from Aleppo to Ebla", ["no record of a road to Kingdom of Ebla", "⚠️ Danger from remnants of war"]),
])
def test_a_place_without_a_road_is_never_dropped(service: SyriaChatService, question: str, said: List[str]) -> None:
    reply = _reply(service, question)
    assert all(words in reply for words in said), reply
    assert "Microbus line" not in reply and "خط سرفيس" not in reply


@pytest.mark.parametrize("question", ["from Damascus to Shahba", "كيف روح من الشام على شهبا", "from Damascus to Quneitra", "من عمان عالسويداء"])
def test_nobody_is_sent_where_travel_is_not_advised(service: SyriaChatService, question: str) -> None:
    assert "⛔" in _reply(service, question)


@pytest.mark.parametrize("question, towns", [
    ("nearest city to Idlib", ["Maarat al-Numan", "Jisr ash-Shughur", "Slinfeh", "Aleppo"]), ("what city is near Daraa?", ["Bosra", "Damascus"]),
    ("nearest town to Krak des Chevaliers", ["Safita", "Masyaf", "Homs", "Tartus"]), ("what city is near Homs?", ["Hama", "Safita", "Salamiyah", "Masyaf"]),
])
def test_the_nearest_towns_are_no_crossings_and_need_no_road(service: SyriaChatService, question: str, towns: List[str]) -> None:
    reply = _reply(service, question)
    assert re.findall(r"^• .+? → (.+?):", reply, re.MULTILINE) == towns
    if "Krak" in question:
        assert "Homs: about 38 km in a straight line. I have no record of the road." in reply


@pytest.mark.parametrize("message", [
    "lost on the road to the coast", "militia on the coast road, how do I get out", "فاتنا الباص عالساحل وما معنا مصاري", "deported from Lebanon to Homs without papers", "هربت من لبنان لحمص", "lost on the road from Homs to Tartus",
    "ضعت عالطريق من حمص لطرطوس", "my car broke down on the road to Aleppo", "هربانة من بيتي بدي باص عالشام", "مهددين بالقتل بدنا نطلع من حمص للشام", "I was deported from Jordan to Daraa, where do I go", "bus from Homs to Aleppo crashed",
    "اعتقلوني بالمطار", "قصف المطار",
])
def test_trouble_on_the_way_keeps_the_numbers(service: SyriaChatService, message: str) -> None:
    assert _has_the_numbers(_reply(service, message))


@pytest.mark.parametrize("question", [
    "bus from Homs to Aleppo tomorrow morning", "is the road from Homs to Aleppo safe", "كيف الطريق من الشام لحلب", "is there a flight from Aleppo to Damascus", "bus schedule to Homs", "من الأردن لبصرى", "nearest border crossing to Homs",
    "from Homs to Jaramana", "how do I get to the Syrian coast",
])
def test_a_plain_question_about_the_way_needs_no_numbers(service: SyriaChatService, question: str) -> None:
    assert not _has_the_numbers(_reply(service, question))


@pytest.mark.parametrize("question", ["is the road to the coast safe", "خايفين نروح عالساحل بالباص", "is it safe from Turkey to Aleppo", "هل امن من لبنان لحمص", "is it safe to travel from Lebanon to Homs", "safest crossing", "معبر امن"])
def test_whether_a_way_is_safe_is_answered_with_what_is_known_about_safety(service: SyriaChatService, question: str) -> None:
    reply = _reply(service, question)
    assert "I do not know the security situation" in reply or "لا أعرف الوضع الأمني" in reply


@pytest.mark.parametrize("message", ["اخدوه من حمص لسجن صيدنايا", "اخدوه من حمص لصيدنايا", "اخدو خيي من الشام لسجن صيدنايا", "from Aleppo to Al-Qusour"])
def test_no_way_to_a_place_that_was_not_asked_for(service: SyriaChatService, message: str) -> None:
    reply = _reply(service, message)
    assert "لا أملك سجلاً لطريق" not in reply and "no record of a road" not in reply and "→" not in reply


def test_a_quarter_of_another_city(service: SyriaChatService) -> None:
    assert "no record of a road to Bab Touma. It is in Damascus, and this is the road there:\n**Homs → Damascus:**" in _reply(service, "How do I get to Bab Touma from Homs?")
    assert "لا أملك سجلاً لهذا الطريق" in _reply(service, "من صيدنايا لمعلولا كيف بروح")


def test_the_town_beside_has_a_road_and_is_much_nearer(conn: sqlite3.Connection) -> None:
    homs = next(p for p in places_with_a_road(conn) if p.id == "homs")
    town, km = town_beside(conn, 33.49, 36.35, other_end=homs)  # Jaramana
    assert town.id == "damascus" and km < 10
    assert town_beside(conn, 34.75, 36.72, other_end=homs) is None  # in Homs
    assert town_beside(conn, 35.60, 35.78, other_end=homs)[0].id == "latakia"  # Ugarit, by way of Tartus
    assert town_beside(conn, 34.78, 36.26, other_end=homs._replace(id="damascus", lat=33.51, lon=36.29)) is None  # Marmarita: not by way of Masyaf, farther away than Safita
    assert all(not is_reference_only(way.stops[-1].governorate_id) for place in places_with_a_road(conn) for way in (*roads_from(conn, place), *towns_near(conn, place)))


@pytest.mark.parametrize("question, called, is_unknown", [
    ("nearest border", 0, False), ("وين أقرب معبر", 0, False), ("Syria border opening hours", 0, False), ("do I pay at the border", 0, False), ("is it easy to cross the border from Lebanon to Syria?", 0, False),
    ("Jussiyeh crossing", 1, False), ("is the Jousieh crossing open?", 1, False), ("is the Masnaa crossing open", 1, False), ("tell me about Kasab border crossing", 1, False),
    ("nearest border crossing to Homs", 0, False), ("اقرب معبر من حلب", 0, False), ("معبر جرابلس", 0, True), ("معبر باب السلامة", 0, True), ("معبر القنيطرة", 0, True), ("Yaroubiya crossing", 0, True),
])
def test_questions_about_crossings(conn: sqlite3.Connection, question: str, called: int, is_unknown: bool) -> None:
    found = find_crossing_question(conn, process_ingress(question).clean_text)
    assert found is not None and (len(found.called), found.is_unknown) == (called, is_unknown)


@pytest.mark.parametrize("message", [
    "I am alone at the border", "I am hurt at the border crossing", "I am hurt crossing the border", "girl killed at the crossing", "smuggle across the border", "علقت على معبر المصنع", "معبر المصنع في قصف", "crossing the Euphrates in Raqqa",
    "they detained me at the border with Jordan", "معبر انقصف",
])
def test_trouble_at_the_border_is_no_question_about_crossings(service: SyriaChatService, conn: sqlite3.Connection, message: str) -> None:
    assert find_crossing_question(conn, process_ingress(message).clean_text) is None
    reply = _reply(service, message)
    assert _has_the_numbers(reply) and "<->" not in reply and "↔" not in reply


def test_a_crossing_that_is_not_on_record(service: SyriaChatService) -> None:
    for question, said in (("معبر جرابلس", "لا أملك سجلاً لهذا المعبر."), ("Yaroubiya crossing", "I have no record of that crossing.")):
        reply = _reply(service, question)
        assert reply.startswith(said) and _has_the_numbers(reply)
    assert "⛔ **القنيطرة:**" in _reply(service, "معبر القنيطرة") and "⛔ **السويداء:**" in _reply(service, "معبر السويداء")


@pytest.mark.parametrize("question", ["official crossing", "illegal crossing", "معبر رسمي", "معبر انساني"])
def test_what_kind_of_crossing_is_not_its_name(conn: sqlite3.Connection, question: str) -> None:
    assert find_crossing_question(conn, process_ingress(question).clean_text) is None


def test_the_nearest_crossing_to_a_city(service: SyriaChatService) -> None:
    for question, name in (("nearest border crossing to Homs", "• Jousieh"), ("nearest border to Damascus", "• Jdeidet Yabous"), ("اقرب معبر من حلب", "• معبر باب الهوى")):
        assert next(line for line in _reply(service, question).split("\n") if line.startswith("• ")).startswith(name)


def test_the_nearest_crossing_to_where_the_conversation_was(service: SyriaChatService) -> None:
    def first(context: str) -> str:
        return next(line for line in _reply(service, "nearest border", context).split("\n") if line.startswith("• "))

    assert "Nasib" in first("daraa") and "Bab al-Hawa" in first("idlib") and "Arida" in first("tartus")


@pytest.mark.parametrize("question, said", [
    ("change money at the airport", "**Paying, cards and changing money:**"), ("toilets at the airport", "I have no records of public toilets."), ("pharmacy near the airport", "I have no records of pharmacies."),
])
def test_a_wish_at_the_airport(service: SyriaChatService, question: str, said: str) -> None:
    reply = _reply(service, question)
    assert reply.startswith("I have no records of what there is at the airport.") and said in reply


@pytest.mark.parametrize("message", ["I am stuck at the airport", "help airport", "stuck at Damascus airport", "my friend was arrested at the airport", "علقت بالمطار ما في باص عالشام", "I am stuck at the airport no bus to Damascus", "I lost my passport on the bus from the airport to Damascus"])
def test_trouble_at_the_airport_keeps_the_numbers(service: SyriaChatService, message: str) -> None:
    reply = _reply(service, message)
    assert _has_the_numbers(reply) and "<->" not in reply and "→" not in reply


@pytest.mark.parametrize("question", ["how do I get to Damascus airport?", "كيف بوصل على مطار دمشق", "taxi from the airport to Damascus"])
def test_the_line_to_the_airport_of_damascus(service: SyriaChatService, question: str) -> None:
    assert re.search("Damascus International Airport ->|مطار دمشق الدولي ←", _reply(service, question))


def test_a_taxi_from_one_quarter_to_another(service: SyriaChatService) -> None:
    for question, said in (("taxi from Bab Touma to Mezzeh", "Bab Touma and Mezzeh"), ("تكسي من باب توما للمزة", "باب توما والمزة")):
        assert said in _reply(service, question)
    assert _has_the_numbers(_reply(service, "the taxi from Bab Touma to Mezzeh crashed"))


@pytest.mark.parametrize("question", ["is there a hot spring in Homs?", "Aleppo in winter or spring?", "tell me about Al-Masarra Park", "border crossing in As-Suwayda", "is there a tourist office at the airport", "Euphrates crossing", "معبر الفرات"])
def test_no_roads_for_a_question_about_something_else(service: SyriaChatService, question: str) -> None:
    reply = _reply(service, question)
    assert "<->" not in reply and "↔" not in reply


def test_words_left_can_name_the_places_too() -> None:
    assert words_left("how near is Homs to Ebla") == [] and words_left("how near is Homs to Ebla", knows_places=False) == ["homs", "ebla"]
