""" "What to see in Jaramana?" listed the bus line "As-Suwayda – Jaramana" as a place, with the warning about As-Suwayda above it, and "where is Azaz?" found nothing."""

from __future__ import annotations

import sqlite3

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.retrieval.nearness import Spot, where_it_is
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

LINES, GARAGE = ("The lines come from public lists", "خطوط الباص والسرفيس من قوائم عامة"), ("Garage", "Bus Station", "كراج")


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _reply(service: SyriaChatService, question: str) -> str:
    return service.reply(question, dialect="en" if question.isascii() else "damascene")["reply"]


@pytest.mark.parametrize("question, place", [
    ("what to see in Jaramana", "Jaramana Main Market"), ("where is Jaramana", "Jaramana Main Market"), ("شو في بجرمانا", "سوق جرمانا"), ("what to see in Mezzeh", "Mezzeh Early-Morning Cycling Corridor"),
    ("things to do in Qardaha", "Mahalibeh Castle — Latakia, about 6 km from Qardaha"), ("what to see in Jableh", "Roman Theatre of Jableh"), ("tell me about Tadmur", "Palmyra Archaeological Museum"), ("خبرني عن بانياس", "قلعة المرقب"),
    ("what to see in Yabroud", "Yabroud Plateau"),
])
def test_a_line_or_a_garage_is_no_place_to_see(service: SyriaChatService, question: str, place: str) -> None:
    reply = _reply(service, question)
    assert place in reply and not any(word in reply for word in (*LINES, *GARAGE, "As-Suwayda", "السويداء")), reply


@pytest.mark.parametrize("question", ["what to see in Kafr Sousa", "what to see in Barzeh", "what to see in Sahnaya", "شو في بصحنايا"])
def test_a_place_of_which_only_the_line_is_known(service: SyriaChatService, question: str) -> None:
    reply = _reply(service, question)
    assert ("I could not find" in reply or "لم أجد" in reply) and ("**Ambulance 110**" in reply or "**الإسعاف 110**" in reply), reply


@pytest.mark.parametrize("question, line", [
    ("where is Sahnaya", "Sahnaya — Rif Dimashq"), ("bus to Jaramana", "Jaramana"), ("the bus from Mezzeh", "Mezzeh"), ("garage in Manbij", "Manbij Regional Microbus Garage"), ("tell me about the garage in Manbij", "Manbij Regional Microbus Garage"),
    ("احكيلي عن كراج منبج", "كراج منبج"), ("where is the bus station in Baniyas", "Baniyas Bus Station"), ("شو في جنب الحدود التركية", "معبر باب الهوى الحدودي"), ("نصيب", "مركز نصيب الحدودي"), ("tell me about Nasib", "Nasib Border Transit Hub"), ("احكيلي عن نصيب", "مركز نصيب الحدودي"),
])
def test_who_asks_for_a_line_a_garage_or_a_crossing_gets_it(service: SyriaChatService, question: str, line: str) -> None:
    assert line in _reply(service, question)


@pytest.mark.parametrize("question", ["Manbij", "tell me about Manbij", "what to do in Manbij", "where should I go in Manbij", "what should I see in Manbij"])
def test_manbij_is_more_than_its_garage(service: SyriaChatService, question: str) -> None:
    reply = _reply(service, question)
    assert "Hierapolis" in reply and "Qal'at Najm — Aleppo, about 28 km from Manbij" in reply and "Garage" not in reply


@pytest.mark.parametrize("question", ["منبج", "احكيلي عن منبج", "وين نروح بمنبج", "شو فيني شوف بمنبج"])
def test_the_same_in_arabic(service: SyriaChatService, question: str) -> None:
    reply = _reply(service, question)
    assert "Hierapolis" in reply and "قلعة نجم — حلب، نحو 28 كم من منبج" in reply and "كراج" not in reply


@pytest.mark.parametrize("question, said", [
    ("where is Azaz", "Azaz is in the governorate of Aleppo, about 43 km north of the city of Aleppo in a straight line.\nI have no places to visit on record in Azaz."), ("where is Masyaf", "Masyaf is in the governorate of Hama, about 38 km west of the city of Hama"),
    ("in which governorate is Bosra", "Bosra is in the governorate of Daraa, about 37 km east"), ("what governorate is Palmyra in", "Palmyra is in the governorate of Homs, about 144 km east"), ("Where's Maaloula?", "Maaloula is in the governorate of Rif Dimashq, about 44 km northeast of the city of Damascus"),
    ("where in Syria is Kassab", "Kassab is in the governorate of Latakia, about 47 km north"), ("where is the city of Manbij", "Manbij is in the governorate of Aleppo, about 82 km northeast"),
    ("وين أعزاز", "أعزاز في محافظة حلب، نحو 43 كم شمال مدينة حلب بخط مستقيم."), ("وين بتقع مصياف", "مصياف في محافظة حماة، نحو 38 كم غرب مدينة حماة"), ("تدمر بأي محافظة", "تدمر في محافظة حمص، نحو 144 كم شرق مدينة حمص"),
])
def test_where_a_town_is(service: SyriaChatService, question: str, said: str) -> None:
    assert _reply(service, question).startswith(said)


@pytest.mark.parametrize("question, warning", [("where is Hader", "⛔ **Quneitra:**"), ("what to see in Hader", "⛔ **Quneitra:**"), ("Hader", "⛔ **Quneitra:**"), ("شو في بحضر", "⛔ **القنيطرة:**"), ("what to see in As-Suwayda", "⛔ **As-Suwayda:**")])
def test_a_place_known_only_from_a_line_in_a_dangerous_area(service: SyriaChatService, question: str, warning: str) -> None:
    assert _reply(service, question).startswith(warning)


@pytest.mark.parametrize("question, crossing", [("where is Bab al-Hawa", "Bab al-Hawa Border Transit Hub"), ("وين باب الهوى", "معبر باب الهوى")])
def test_a_crossing_in_the_north_has_no_warning_about_the_south(service: SyriaChatService, question: str, crossing: str) -> None:
    reply = _reply(service, question)
    assert crossing in reply and "As-Suwayda:" not in reply and "السويداء:" not in reply, reply


@pytest.mark.parametrize("question, known", [("كفرسوسة", "كفرسوسة – اللوان"), ("وين قدسيا", "ضاحية قدسيا"), ("وين داريا", "داريا – الفحامة"), ("احكيلي عن صحنايا", "صحنايا — ريف دمشق"), ("where is Sarmada", "Sarmada Regional Bus Garage"), ("where is Jisr ash-Shughur", "km from Jisr ash-Shughur"), ("tell me about Jisr ash-Shughur", "km from Jisr ash-Shughur")])
def test_the_little_that_is_known_is_said(service: SyriaChatService, question: str, known: str) -> None:
    assert known in _reply(service, question)


@pytest.mark.parametrize("question, numbers", [("what should I do in Azaz", True), ("what should we do in Al-Sukhnah", True), ("what to do in Azaz", False), ("what should we see in Azaz", False)])
def test_what_should_i_do_can_be_a_cry_for_help(service: SyriaChatService, question: str, numbers: bool) -> None:
    assert ("**Ambulance 110**" in _reply(service, question)) is numbers


@pytest.mark.parametrize("question", ["what to see in Sarmada", "what to see in Mezzeh", "what to see in Al-Bukamal"])
def test_a_hotel_is_no_place_to_see(service: SyriaChatService, question: str) -> None:
    assert "Hotel" not in _reply(service, question)


def test_a_town_in_a_dangerous_area_keeps_the_warning(service: SyriaChatService) -> None:
    for question, warning, said in (("where is Salkhad", "⛔ **As-Suwayda:**", "Salkhad is in the governorate of As-Suwayda"), ("وين صلخد", "⛔ **السويداء:**", "صلخد في محافظة السويداء"), ("where is Al-Sukhnah", "**Unexploded ordnance:**", "Al-Sukhnah is in the governorate of Homs")):
        reply = _reply(service, question)
        assert warning in reply and said in reply, reply


@pytest.mark.parametrize("message", [
    "where is my wife in Azaz", "where is my brother, he was in Manbij", "where is the shelling in Azaz", "where is the nearest hospital in Masyaf", "where is the bus to Azaz", "where is Masyaf castle", "where should I go in Azaz", "وين القصف باعزاز", "وين أقرب مشفى بمنبج",
    "where is Homs", "where is Shahba", "where am I", "وين ولادي", "وين نروح بمنبج",
])
def test_a_question_about_something_else(service: SyriaChatService, message: str) -> None:
    reply = _reply(service, message)
    assert "is in the governorate of" not in reply and "في محافظة حلب، نحو" not in reply


@pytest.mark.parametrize("north, east, arabic, english", [
    (0.3, 0.0, "شمال", "north"), (0.3, 0.36, "شمال شرق", "northeast"), (0.0, 0.3, "شرق", "east"), (-0.3, 0.36, "جنوب شرق", "southeast"), (-0.3, 0.0, "جنوب", "south"), (-0.3, -0.36, "جنوب غرب", "southwest"), (0.0, -0.3, "غرب", "west"), (0.3, -0.36, "شمال غرب", "northwest"),
])
def test_the_direction_from_the_city(north: float, east: float, arabic: str, english: str) -> None:
    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        lat, lon = conn.execute("SELECT lat, lon FROM corridor_places WHERE place_id = 'hama';").fetchone()
        said = where_it_is(conn, Spot("بلدة", "A town", "hama", lat + north, lon + east, is_town=True))
        beside = where_it_is(conn, Spot("بلدة", "A town", "hama", lat + 0.001, lon, is_town=True))
    assert f" كم {arabic} مدينة حماة بخط مستقيم." in said[0] and f" km {english} of the city of Hama in a straight line." in said[1]
    assert beside == ("بلدة في محافظة حماة.", "A town is in the governorate of Hama.")


def test_every_town_on_record_has_an_answer(service: SyriaChatService) -> None:
    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        towns = [(ar.removeprefix("معبر "), en.removesuffix(" crossing"), g) for place, ar, en, g in conn.execute("SELECT place_id, name_ar, name_en, governorate_id FROM corridor_places;") if place not in GOVERNORATE_NAMES]
    assert len(towns) >= 30
    for arabic, english, governorate in towns:
        assert f"is in the governorate of {GOVERNORATE_NAMES[governorate][1]}" in _reply(service, f"where is {english}"), english
        assert f" في محافظة {GOVERNORATE_NAMES[governorate][0]}" in _reply(service, f"وين {arabic}"), arabic
