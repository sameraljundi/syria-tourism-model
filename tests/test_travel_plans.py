""" "one week in Syria" listed a hotel and a recipe, and "برنامج أسبوع بسوريا" began with a cultural centre in As-Suwayda, where travel is not advised. 21 travel plans are on record."""

from __future__ import annotations

import json
import sqlite3
from typing import Iterator, List, Optional, Tuple

import pytest

from core.ingress import process_ingress
from core.nlu.router import parse_query_frame
from core.retrieval.plans import months_of, months_text, plans_for
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


@pytest.fixture(scope="module")
def conn() -> Iterator[sqlite3.Connection]:
    with sqlite3.connect(DEFAULT_DB_PATH) as db:
        yield db


def _reply(service: SyriaChatService, question: str, context: Optional[str] = None) -> str:
    return service.reply(question, dialect="en" if question.isascii() else "damascene", context_governorate=context)["reply"]


def _trip(question: str) -> Tuple[str, Optional[int], Tuple[int, ...]]:
    found = parse_query_frame(process_ingress(question)).hard_constraints.get("trip")
    return (found["kind"], found["days"], found["months"]) if found else ("", None, ())


@pytest.mark.parametrize("question, days, first", [
    ("one week in Syria", 7, "Classic Damascus–Homs–Hama–Aleppo Spine"), ("7 days in Syria itinerary", 7, "Classic Damascus–Homs–Hama–Aleppo Spine"), ("plan a trip to Syria for 10 days", 10, "Classic Damascus–Homs–Hama–Aleppo Spine"),
    ("I want to visit Syria for two weeks, can you suggest an itinerary?", 14, "Classic Damascus"), ("3 days in Damascus", 3, "Smoke-Free Family Slow Travel: Old Damascus"), ("make me a plan for Latakia", None, "Latakia Pine Ridge"),
    ("5 days in Damascus and Aleppo", 5, "Express Inland Spine"), ("trip to the coast for 3 days", 3, "Latakia Pine Ridge"), ("can you plan a 4 day trip for my family?", 4, "Gentle Family Pace"), ("how many days do I need in Syria?", None, "Classic Damascus"),
    ("برنامج أسبوع بسوريا", 7, "محور دمشق – حمص – حماة – حلب"), ("رحلة سياحية لمدة أسبوع بسوريا", 7, "محور دمشق – حمص – حماة – حلب"), ("خطة سفر لسوريا عشرة أيام", 10, "محور دمشق – حمص – حماة – حلب"), ("بدي برنامج رحلة ٣ أيام بالشام", 3, "إقامة عائلية هادئة"),
    ("ثلاث أيام بالساحل", 3, "غابات اللاذقية"), ("تلت تيام بحلب", 3, "حرف حلب اللامادية"), ("كم يوم بدي لشوف دمشق؟", None, "إقامة عائلية هادئة"), ("رتبلي رحلة", None, "محور دمشق – حمص – حماة – حلب"), ("عندي يومين بحمص", 2, "درب النكهات والقهوة"),
])
def test_a_question_about_a_trip_finds_the_plan_of_that_length(service: SyriaChatService, question: str, days: Optional[int], first: str) -> None:
    assert _trip(question)[:2] == ("plan", days)
    lines = [line for line in _reply(service, question).split("\n") if line.startswith("• ")]
    assert lines[0].startswith(f"• {first}"), lines


def test_the_answer_says_when_no_plan_has_this_length(service: SyriaChatService) -> None:
    assert "I have no plan for 10 days. These come nearest:" in _reply(service, "plan a trip to Syria for 10 days")
    assert "ليس عندي خطة ليومين في اللاذقية" in _reply(service, "رحلة يومين على اللاذقية")
    assert "no plan for" not in _reply(service, "3 days in Damascus")


def test_a_plan_for_one_city_comes_with_its_best_known_places(service: SyriaChatService) -> None:
    reply = _reply(service, "two days in Aleppo")
    assert "Aleppo (days 1 to 3)" in reply and "The best-known places in Aleppo:" in reply and "• Aleppo Citadel" in reply and "without prices, bookings or opening hours" in reply
    one_day = _reply(service, "شو بعمل بيوم واحد بحلب؟")
    assert "ليس عندي خطة ليوم واحد في حلب" in one_day and "• قلعة حلب" in one_day and "حرف حلب" not in one_day


@pytest.mark.parametrize("question", ["one week in Syria", "برنامج أسبوع بسوريا", "برنامج سياحي", "best time to visit Syria", "5 days in Damascus and Aleppo", "itinerary"])
def test_no_plan_leads_to_where_travel_is_not_advised(service: SyriaChatService, question: str) -> None:
    reply = _reply(service, question)
    assert "السويداء" not in reply and "Suwayda" not in reply and "القنيطرة" not in reply and "Quneitra" not in reply


@pytest.mark.parametrize("question, place", [("3 days in As-Suwayda", "Suwayda"), ("رحلة على السويداء", "السويداء"), ("trip to Quneitra", "Quneitra")])
def test_a_trip_there_keeps_the_warning(service: SyriaChatService, question: str, place: str) -> None:
    reply = _reply(service, question)
    assert f"⛔ **{place}" in reply or f"⛔ **As-{place}" in reply, reply


@pytest.mark.parametrize("question, warning, head", [
    ("one week in Damascus and Sweida", "As-Suwayda:", "I have no plan for 7 days in Damascus."), ("الشام والسويداء ٣ أيام", "السويداء:", "خطط الرحلات في سجلاتي التي تمرّ في دمشق:"), ("3 days in Damascus and Quneitra", "Quneitra:", "The travel plans in my records with Damascus:"),
])
def test_the_heading_names_only_places_that_the_plans_go_to(service: SyriaChatService, question: str, warning: str, head: str) -> None:
    reply = _reply(service, question)
    assert reply.startswith(f"⛔ **{warning}") and head in reply


@pytest.mark.parametrize("question, head, plans", [
    ("4 days in Raqqa and Deir ez-Zor", "I have no plan that goes to Deir ez-Zor and Raqqa together. These go to one of them:", ("Eastern Euphrates Discovery", "Jazira Horizons")),
    ("أسبوع بحلب ودير الزور", "ليس عندي خطة تجمع دير الزور وحلب. هذه تمرّ في واحدة منها:", ("اكتشاف الفرات الشرقي", "حرف حلب اللامادية")),
])
def test_the_answer_says_when_no_plan_goes_to_both(service: SyriaChatService, question: str, head: str, plans: Tuple[str, str]) -> None:
    reply = _reply(service, question)
    assert head in reply and all(f"• {name}" in reply for name in plans)


def test_a_week_in_one_city_is_not_a_tour_of_the_country(service: SyriaChatService) -> None:
    lines = [line for line in _reply(service, "one week in Latakia").split("\n") if line.startswith("• ")]
    assert "Latakia Pine Ridge" in lines[0] and "Full Coastal" in lines[1]
    assert _trip("2 nights and 3 days in Aleppo")[:2] == ("plan", 3)


def test_a_plan_through_idlib_keeps_the_warning_about_war_remnants(service: SyriaChatService) -> None:
    assert "Unexploded ordnance" in _reply(service, "one week in Syria") and "مخلفات حرب" in _reply(service, "برنامج أسبوع بسوريا")


@pytest.mark.parametrize("question, said", [
    ("best time to visit Syria", "March to May and September to November"), ("when should I visit Syria?", "March to May and September to November"), ("when is the best time to go to Aleppo?", "with Aleppo are for March to May and October to November"),
    ("Syria in December", "They do not include December"), ("is October a good time to visit Syria?", "That includes October"), ("should I go to Aleppo in winter?", "They do not include December to February"),
    ("شو أحسن وقت لزيارة سوريا؟", "آذار إلى أيار، وأيلول إلى تشرين الثاني"), ("أيمت أحسن وقت زور الساحل؟", "نيسان إلى حزيران، وأيلول إلى تشرين الأول"), ("بدي روح على حمص بكانون", "وليس منها كانون الأول إلى كانون الثاني"),
])
def test_the_best_time_comes_from_the_months_of_the_plans(service: SyriaChatService, question: str, said: str) -> None:
    reply = _reply(service, question)
    assert said in reply and ("no weather records" in reply or "لا أملك سجلات عن الطقس" in reply)


@pytest.mark.parametrize("question", ["what is the weather in Damascus in January?", "is it cold in winter?", "does it snow in Syria?", "what is the wether in aleppo", "كيف الطقس بالشام بكانون؟", "الجو بارد بحلب هلق؟", "في تلج بسوريا؟", "شو درجة الحرارة بالشام؟"])
def test_the_app_says_that_it_does_not_know_the_weather(service: SyriaChatService, question: str) -> None:
    reply = _reply(service, question)
    assert reply.startswith(("I have no weather records", "لا أملك سجلات عن الطقس")) and "• " not in reply
    assert "110" in reply  # somebody can be out in the cold


@pytest.mark.parametrize("message", [
    "I have been lost for 3 days in Damascus", "my son is missing for 2 days in Homs", "we are stuck in the snow in Syria", "we have been in Aleppo for 2 days without food", "plan to leave Syria in 2 days", "when can we leave Syria", "my plan is to end it",
    "محتاج من ٣ أيام بحلب", "صغار ولحالي من ليلتين بحمص", "وين ولادي من يومين؟", "وين عيلتي من أسبوع بدير الزور؟", "ولادي من يومين لحالي بحلب", "I have a temperature", "we have a temperature, what should we do?", "درجة حرارة كتير بالليل", "How long do I have?",
    "I have one day only", "عندي خطة وبدي روح", "امتى لازم سافر من سوريا؟", "وين روح الليلة لحالي بحمص؟", "عندي حرارة من يومين", "ابني درجة حرارته ٤٠", "جسمو بارد ومو عم يرد", "انقطعت المي من ٣ أيام بحلب", "خطة إخلاء", "عندي يومين بس وبدي أدوية بحلب", "زلزال بحلب اليوم",
])
def test_people_in_trouble_are_not_read_as_planning_a_trip(message: str) -> None:
    assert _trip(message) == ("", None, ())


@pytest.mark.parametrize("question", [
    "where to stay for 3 nights in Damascus", "رحلة من الشام لحلب", "bus trip to Aleppo", "what to do in Aleppo in July", "festivals in May in Syria", "2 months pregnant in Aleppo", "شو البرنامج اليوم؟", "برنامج مهرجان بصرى", "how much does a week in Syria cost",
    "وين نقضي الليلة بحلب؟", "شو في هاليومين بحلب؟", "شو بعمل هالأسبوع بالشام؟", "how long to travel to Aleppo?", "how long is the trip to Aleppo?", "كم يوم السفر لحلب؟", "how long can I stay in Syria?", "كم يوم بقدر ضل بسوريا؟", "how much is a trip to Aleppo?",
    "قديش بدي ل٣ أيام بالشام؟", "is there a hot spring in Homs?", "شو في حار بحلب؟", "what is hot in Damascus?",
    "can I drink the water, may I?", "march in Damascus today", "شو في بباب توما؟", "best time for the citadel of Aleppo", "hot food in Aleppo", "10 days in Syria and Lebanon",
])
def test_other_questions_are_read_as_before(question: str) -> None:
    assert _trip(question) == ("", None, ())


@pytest.mark.parametrize("question, place", [("2 days in Palmyra", "Palmyra"), ("5 days in Damascus and Palmyra", "Palmyra"), ("ليلة وحدة بتدمر", "تدمر"), ("one day in Maaloula", "Maaloula")])
def test_a_town_is_not_answered_with_its_whole_governorate(service: SyriaChatService, question: str, place: str) -> None:
    lines = [line for line in _reply(service, question).split("\n") if line.startswith("• ")]
    assert place in lines[0] and "travel plan" not in _reply(service, question)


def test_a_trip_without_a_place_means_the_city_of_the_conversation(service: SyriaChatService) -> None:
    assert "Aleppo" in _reply(service, "3 days", "aleppo").split("\n")[0]
    assert "محور دمشق" in _reply(service, "برنامج أسبوع بسوريا", "aleppo")


def test_every_plan_is_read_from_the_records(conn: sqlite3.Connection) -> None:
    plans = plans_for(conn, [])
    recorded: List[Tuple[str, int, str]] = conn.execute("SELECT slug, duration_days, governorates_json FROM multi_day_itineraries;").fetchall()
    safe = {slug for slug, _, names in recorded if not {"As-Suwayda", "Quneitra"} & set(json.loads(names))}
    assert {p.slug for p in plans} == safe and len(safe) == 19
    for plan in plans:
        covered = [day for _, first, last in plan.stages for day in range(first, last + 1)]
        assert covered == list(range(1, plan.days + 1)) and f"({plan.days} " in plan.name_en, plan
    assert months_of(plans) == (3, 4, 5, 9, 10, 11)


def test_months_are_said_as_ranges() -> None:
    assert months_text((12, 1, 2), is_en=True) == "December to February" and months_text((4,), is_en=True) == "April"
    assert months_text((3, 4, 5, 9), is_en=False) == "آذار إلى أيار، وأيلول"
