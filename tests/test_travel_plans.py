""" "one week in Syria" listed a hotel and a recipe, and "برنامج أسبوع بسوريا" began with a cultural centre in As-Suwayda, where travel is not advised. 21 travel plans are on record."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Iterator, List, Optional, Tuple

import pytest
import yaml

from core.governorates import GOVERNORATE_NAMES
from core.ingress import process_ingress
from core.nlu.router import parse_query_frame
from core.retrieval.around_a_city import DangersAround
from core.retrieval.kinds_of_sights import KINDS, sights_of
from core.retrieval.lexicon import split_words
from core.retrieval.plans import months_of, months_text, plan_called, plans_for
from core.retrieval.sqlite_retriever import RetrievedCandidate
from core.safety import is_reference_only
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
    assert "Aleppo (days 1 to 3)" in reply and "Citadel of Aleppo" in reply and "Other well-known places in Aleppo:" in reply and "without prices, bookings or opening hours" in reply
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


# What to do on each day: "one week in Syria" named the city of each day and no place to see there

_PART_OF_THE_TEXT = {"morning": "morning_anchor", "afternoon": "afternoon_anchor", "evening": "evening_anchor", "food": "dining_district_hint"}
# What the English text of the plans calls a record with another name
_CALLED_IN_THE_TEXT = {
    "al_nouri_mosque_homs": "nouri|mosques", "hms_souq_al_masqouf": "souq|market lanes", "great_mosque_of_aleppo": "great mosque|umayyad mosque", "al_madina_souq_aleppo": "souq|market", "fh-ham-002": "nuriya mosque",
    "sulaymaniyah_takiyya": "tekkiye", "trt_corniche": "waterfront|corniche", "al_haffah_latakia": "haffeh", "tartus_historic_city_and_cathedral": "crusader|croisés|citadel lanes", "ltk_western_corniche": "portside|corniche|waterfront|promenade",
    "dez_al_souq_al_muqabbi": "central souq", "great_mosque_of_raqqa": "great mosque", "rqq_old_souq_quarter": "central markets", "hsk_al_hasakah_central_souq": "markets", "mce-dam-017": "luthiers", "mce-alp-011": "instrument makers",
    "HAM-EC-001": "orontes|riverside|corniche al-asi", "RFD-EC-003": "terrace", "ALP-EC-004": "citadel",
}


def _days(conn: sqlite3.Connection) -> Iterator[Tuple[str, List[str], dict]]:
    for slug, names, days in conn.execute("SELECT slug, governorates_json, days_json FROM multi_day_itineraries;"):
        for day in json.loads(days):
            yield slug, json.loads(names), day


def test_every_day_of_a_plan_that_we_show_has_recorded_places(conn: sqlite3.Connection) -> None:
    shown = {plan.slug for plan in plans_for(conn, [])}
    in_the_file = yaml.safe_load((Path(__file__).parents[1] / "data" / "content" / "plan_days_v1.yaml").read_text(encoding="utf-8"))["plan_days"]
    assert set(in_the_file) == shown
    for slug, names, day in _days(conn):
        assert bool(day["places"]) == (slug in shown), (slug, day["day_number"])
        assert set(day["places"]) <= set(_PART_OF_THE_TEXT)
        for place in (place for places in day["places"].values() for place in places):
            found = conn.execute("SELECT governorate_id, name_ar, name_en FROM catalog_index WHERE slug = ?;", (place,)).fetchall()
            assert len(found) == 1, place
            governorate, name_ar, name_en = found[0]
            assert GOVERNORATE_NAMES[governorate][1] in names, (slug, day["day_number"], place)
            assert name_ar and name_en and not is_reference_only(governorate)


def test_a_day_names_no_place_that_the_text_of_the_plan_does_not_name(conn: sqlite3.Connection) -> None:
    def begins_alike(a: str, b: str) -> bool:
        return len(a) > 3 and (a == b or a[:5] == b[:5])

    cities = {word for _, english in GOVERNORATE_NAMES.values() for word in split_words(english)} | set("syria historic great ancient city site heritage traditional museum mosque castle quarter market souq evening zone family".split())
    for slug, _, day in _days(conn):
        for part, places in day["places"].items():
            text = day[_PART_OF_THE_TEXT[part]]
            for place in places:
                (name,) = conn.execute("SELECT name_en FROM catalog_index WHERE slug = ?;", (place,)).fetchone()
                named = any(begins_alike(a, b) for a in split_words(name) if a not in cities for b in split_words(text))
                assert named or re.search(_CALLED_IN_THE_TEXT.get(place, "(?!)"), text.lower()), (slug, day["day_number"], part, name, text)


def _each_day(reply: str, is_en: bool) -> List[str]:
    return [line for line in reply.split("\n") if line.startswith("• **Day " if is_en else "• **اليوم ")]


@pytest.mark.parametrize("question, days, place", [
    ("one week in Syria", 7, "Umayyad Mosque of Damascus"), ("3 days in Aleppo", 3, "Citadel of Aleppo"), ("plan a trip to Syria for 10 days", 7, "Crac des Chevaliers (about 38 km from Homs city)"), ("make me a plan for Latakia", 3, "Kassab"),
    ("what do we do on each day of a week in Syria", 7, "Norias of Hama"), ("a detailed plan for Damascus", 3, "Azm Palace"), ("day by day itinerary for 3 days in Aleppo", 3, "Al-Madina Souq"), ("a week on the coast", 5, "Arwad Island"),
    ("برنامج أسبوع بسوريا", 7, "الجامع الأموي الكبير بدمشق"), ("تلت تيام بحلب", 3, "قلعة حلب"), ("يومين بدرعا", 2, "المسجد العمري في بصرى"), ("برنامج ٣ أيام بحلب يوم بيوم", 3, "سوق المدينة في حلب"), ("خطة مفصلة للاذقية", 3, "قلعة صلاح الدين"),
])
def test_the_answer_names_the_places_of_each_day(service: SyriaChatService, question: str, days: int, place: str) -> None:
    lines = _each_day(_reply(service, question), question.isascii())
    assert len(lines) == days and any(place in line for line in lines), lines


@pytest.mark.parametrize("question", ["how many days do I need in Syria?", "كم يوم بدي لشوف دمشق؟", "خطة لسوريا", "best time to visit Aleppo", "one day in Aleppo", "one day in Syria"])
def test_no_days_when_nobody_asked_for_them(service: SyriaChatService, question: str) -> None:
    assert not _each_day(_reply(service, question), question.isascii())


def test_a_list_of_plans_says_how_to_get_the_days(service: SyriaChatService) -> None:
    reply = _reply(service, "خطة لسوريا")
    name = re.search("ولأماكن كل يوم اكتب: «([^»]+)»", reply)
    assert name and len(_each_day(_reply(service, name[1]), False)) == 7


@pytest.mark.parametrize("is_en", [True, False])
def test_every_plan_is_found_by_its_name_and_warns_of_its_places(service: SyriaChatService, conn: sqlite3.Connection, is_en: bool) -> None:
    dangers = 0
    for plan in plans_for(conn, []):
        name = plan.name_en if is_en else plan.name_ar
        for asked in (name, name.split(" (")[0]):
            lines = service.reply(asked, dialect="en" if is_en else "damascene")["reply"].split("\n")
            assert lines[1].startswith(f"• {name}:"), (asked, lines[:3])
            assert len(_each_day("\n".join(lines), is_en)) == plan.days, asked
        for day in plan.each_day:
            for slug in {slug for places in day.parts.values() for slug in places}:
                shown = conn.execute("SELECT name_en, name_ar FROM catalog_index WHERE slug = ?;", (slug,)).fetchone()[0 if is_en else 1]
                assert any(shown in line for line in lines), (name, shown)
                alone = service.reply(shown, dialect="en" if is_en else "damascene")["reply"]
                own = next((line for line in alone.split("\n") if line.startswith(f"• {shown} —")), "")
                if warning := re.search(r"⚠️ [^.]+\.", own):
                    dangers += 1
                    assert any(line.startswith(f"  - {shown}: ") and warning[0] in line for line in lines), (name, shown)
    assert dangers > 20


@pytest.mark.parametrize("question, said", [
    ("Full Coastal Escarpment & Castle Ridge Trek", "Closed to visitors because of dangerous cracks"), ("Express Inland Spine", "National Museum of Aleppo: **23 November 2026: Closed for restoration"), ("رحلة المحور السريع", "متحف حلب الوطني: **23 تشرين الثاني 2026: مغلق"),
    ("The Six Inscribed UNESCO World Heritage Sites Survey", "Site of Palmyra (about 144 km from Homs city). Travel back in daylight."), ("جولة مواقع التراث العالمي الستة المدرجة", "ارجع في ضوء النهار."), ("Northern Syria Heritage: Inscribed vs. Tentative List", "⚠️ Danger from remnants of war, stay on used paths; check security"),
])
def test_the_days_say_what_is_closed_or_dangerous(service: SyriaChatService, question: str, said: str) -> None:
    assert said in _reply(service, question)


def test_a_place_of_the_plan_is_not_described_again_below(service: SyriaChatService) -> None:
    reply = _reply(service, "3 days in Aleppo")
    assert reply.count("27 September 2025") == 1 and "Other well-known places in Aleppo:" in reply and "Saint Simeon" in reply
    assert "without prices, bookings or opening hours" in reply


@pytest.mark.parametrize("words", [
    "old damascus", "Arwad Island", "Arwad island and Wadi al-Nasara", "Bosra and Daraa", "Damascus and Homs", "Damascus Homs Hama Aleppo", "family", "my family is lost in old Damascus", "Latakia coast", "UNESCO", "3 days", "", "coffee in Damascus",
    "غابات اللاذقية", "دمشق وحمص", "رحلة عائلية", "صابون الغار", "المحور", "حلب", "وادي النصارى", "رحلة", "الساحل",
])
def test_the_name_of_a_place_is_no_plan(conn: sqlite3.Connection, words: str) -> None:
    assert plan_called(conn, words) is None


@pytest.mark.parametrize("message", ["I go to Damascus every day", "I need my daily medicine in Aleppo", "كل يوم في قصف بحلب", "كل يوم بروح عالشام", "we have no water for each day in Homs", "3 days without food in Aleppo"])
def test_every_day_alone_asks_for_no_plan(message: str) -> None:
    assert _trip(message)[0] == ""


@pytest.mark.parametrize("words", [
    "six inscribed UNESCO world heritage sites", "حجر البازلت", "التراث الثقافي اللامادي", "heritage of northern Syria", "basalt heritage in Daraa", "slow travel", "my car broke down on the express inland spine",
])
def test_an_ordinary_topic_is_no_plan(conn: sqlite3.Connection, words: str) -> None:
    assert plan_called(conn, words) is None


@pytest.mark.parametrize("words", [
    "show me the express inland spine", "express inland spine plan please", "tell me about the Express Inland Spine", "what is the Express Inland Spine?", "I want the express inland spine, day by day",
    "شو في برحلة المحور السريع؟", "بدي خطة المحور السريع", "احكيلي عن رحلة المحور السريع", "تفاصيل رحلة المحور السريع لو سمحت",
])
def test_a_plan_is_found_by_its_name_inside_a_sentence(service: SyriaChatService, words: str) -> None:
    assert len(_each_day(_reply(service, words), words.isascii())) == 5


def test_no_day_is_without_the_dangers_around_its_places(service: SyriaChatService, conn: sqlite3.Connection) -> None:
    """Kassab and Bloudan are at a border, which the walks there say and the records of the places do not."""
    conn.row_factory = sqlite3.Row
    sights = {s for kind in KINDS.values() for s in sights_of(conn, kind, list(GOVERNORATE_NAMES))}
    around, seen = DangersAround(conn, sights), 0
    for plan in plans_for(conn, []):
        lines = service.reply(plan.name_en, dialect="en")["reply"].split("\n")
        for slug in {slug for day in plan.each_day for places in day.parts.values() for slug in places}:
            place = conn.execute("SELECT source_table, slug, name_ar, name_en, lat, lon FROM catalog_index WHERE slug = ?;", (slug,)).fetchone()
            record = RetrievedCandidate(**{key: place[key] for key in ("source_table", "slug", "name_ar", "name_en")})
            if place["lat"] is None or not around.add_to(record, place["lat"], place["lon"]):
                continue
            line = next((line for line in lines if line.startswith(f"  - {place['name_en']}: ")), "")
            words = {"border": "border", "remnants of war": "remnants of war|unexploded|mine", "security": "security|border"}
            assert all(re.search(words[danger], line, re.IGNORECASE) for danger in record.site_advisory.split(". ")), (slug, record.site_advisory, line)
            seen += 1
    assert seen > 15


@pytest.mark.parametrize("question, said", [
    ("Latakia Pine Ridge plan", "Slenfeh Mountain Resort & Cedar-Fir Reserve: ⚠️ STRICT WILDFIRE BAN in dry summer/autumn months; entry closed on high fire-risk days."),
    ("Latakia Pine Ridge plan", "Kassab, Al-Furluq Pine Forests & Al-Samra Coast: ⚠️ BORDER ADVISORY: Near Turkish border; carry ID"), ("Latakia Pine Ridge plan", "Ras al-Bassit Beaches: ⚠️ Rip currents"),
    ("3 days in Damascus with kids", "Bloudan: ⚠️ Border-proximity zone (Lebanon)"), ("Reverse Spine", "Mount Qasioun: ⚠️ Urban-edge hillside; stay on paved/rocky paths, watch loose limestone, avoid restricted military/telecom zones"),
    ("يومين بدرعا", "المسجد العمري في بصرى: ⚠️ منطقة حدودية"),
])
def test_the_days_say_what_the_walks_there_warn_of(service: SyriaChatService, question: str, said: str) -> None:
    assert said in _reply(service, question)


@pytest.mark.parametrize("question, said", [
    ("The Six Inscribed UNESCO World Heritage Sites Survey", "Evening: Western Corniche & Port Promenade (Latakia, about 123 km from Homs city)."),
    ("The Six Inscribed UNESCO World Heritage Sites Survey", "Morning: Ancient City of Bosra & Basalt Roman Theatre (Daraa, about 112 km from Damascus city)."),
    ("جولة مواقع التراث العالمي الستة المدرجة", "(درعا، نحو 112 كم من مدينة دمشق)"),
])
def test_a_place_in_another_governorate_than_the_day_says_so(service: SyriaChatService, question: str, said: str) -> None:
    assert said in _reply(service, question)


def test_the_plan_for_syria_after_a_question_about_aleppo(service: SyriaChatService) -> None:
    first = [service.reply(question, dialect="damascene", context_governorate="aleppo")["reply"] for question in ("خطة لسوريا", "خطة لسورية", "خطة")]
    assert "المسار الكلاسيكي" in first[0] or "دمشق" in first[0].split("\n")[1]
    assert first[0] == first[1] != first[2]


def test_going_on_is_no_wish_for_a_plan(service: SyriaChatService) -> None:
    assert _trip("I can only go on for one day in Homs")[0] == ""
    assert "**Ambulance 110**" in _reply(service, "I can only go on for one day in Homs")
    assert _trip("3 days on the coast")[0] == "plan"
