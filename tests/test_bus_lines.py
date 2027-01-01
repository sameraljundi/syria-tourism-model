"""Which bus or microbus goes there.

"Is there a bus from Bab Touma to Mezzeh?" showed any four lines, called "Outbound line" or with no stop at all, and "bus lines in
Hama" said "not found". The list on record had the stops only inside Arabic names, and a name like "خط الذهاب" says no place.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Dict, List

import pytest
import yaml

from core.governorates import GOVERNORATE_NAMES
from core.safety import is_reference_only
from web.chat_service import SyriaChatService

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "data" / "offline_pack" / "syria_tourism_offline.sqlite"
NAMES = yaml.safe_load((ROOT / "data" / "content" / "bus_lines_v1.yaml").read_text(encoding="utf-8")) if (ROOT / "data" / "content" / "bus_lines_v1.yaml").exists() else {}
RECORDED = json.loads((ROOT / "data" / "registry" / "syrian_zone_city_transit.json").read_text(encoding="utf-8"))["routes"]
ARABIC, LATIN = re.compile("[\u0600-\u06ff]"), re.compile("[A-Za-z]")


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


@pytest.fixture(scope="module")
def lines() -> List[sqlite3.Row]:
    with sqlite3.connect(PACK) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute("SELECT * FROM city_transit_routes;").fetchall()


def _ask(service: SyriaChatService, question: str) -> Dict[str, object]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene")


def _head(reply: str) -> str:
    return reply.split("\n• ")[0]


def _items(reply: str) -> List[str]:
    return [line[2:] for line in reply.splitlines() if line.startswith("• ")]


# --- the records


def test_every_recorded_line_has_its_stops_or_is_known_to_say_no_place() -> None:
    from search_geo.bus_lines import line_key

    names = {line_key(line["name_ar"]) for line in RECORDED}
    assert not names - set(NAMES["lines"]) - set(NAMES["say_no_place"]), "a new line: write down its stops"
    assert not (set(NAMES["lines"]) | set(NAMES["say_no_place"])) - names, "no such line on record"


def test_every_stop_is_named_in_both_languages() -> None:
    used = {stop for stops in NAMES["lines"].values() for stop in stops}
    assert not used - set(NAMES["stops"])
    assert not [ar for ar, en in NAMES["stops"].items() if not ARABIC.search(ar) or ARABIC.search(en) or not LATIN.search(en)]


def test_the_stops_of_a_line_are_those_that_its_name_says() -> None:
    """Nothing is added to the record: each stop shares a word with the recorded name."""
    from core.retrieval.lexicon import split_words

    def words(text: str) -> set[str]:
        return {w.removeprefix("ال").removeprefix("وال")[:4] for w in split_words(text)}

    assert not [
        (name, stop) for name, stops in NAMES["lines"].items() for stop in stops
        if not words(stop) & words(name) and stop.replace(" ", "") not in name  # "ديرالزور"
    ]


def test_a_line_in_the_data_has_stops_in_both_languages_or_is_not_searched(lines: List[sqlite3.Row]) -> None:
    with sqlite3.connect(PACK) as conn:
        searched = {slug for (slug,) in conn.execute("SELECT slug FROM catalog_index WHERE source_table = 'city_transit_routes';")}
    for line in lines:
        stops = json.loads(line["stops_json"])
        assert (line["route_id"] in searched) == bool(stops), line["name_ar"]
        for arabic, english in stops:
            assert ARABIC.search(arabic) and english and not ARABIC.search(english), line["name_ar"]
    assert len(searched) >= 170


def test_no_line_is_listed_twice_under_two_cities(lines: List[sqlite3.Row]) -> None:
    assert not [line["name_ar"] for line in lines if line["governorate_id"] == "damascus" and "بابا عمرو" in line["name_ar"]]


# --- the answers


@pytest.mark.parametrize("question, stops", [
    ("is there a bus from Abbasiyyin to Baramkeh?", ["Abbasiyyin", "Baramkeh"]),
    ("minibus to Jaramana", ["Jaramana"]),
    ("how do I get from Jaramana to Bab Touma?", ["Jaramana", "Bab Touma"]),
    ("servis to Sayyidah Zaynab", ["Sayyidah Zaynab"]),
    ("microbus Damascus Mezzeh", ["Mezzeh"]),
    ("سرفيس باب توما", ["باب توما"]),
    ("أي سرفيس بروح على المزة؟", ["المزة"]),
    ("سرفيس ع صحنايا", ["صحنايا"]),
    ("شو السرافيس اللي بتروح ع السيدة زينب؟", ["السيدة زينب"]),
    ("كيف بروح من جرمانا لباب توما؟", ["جرمانا", "باب توما"]),
    ("سرفيس الوعر بحمص", ["الوعر"]),
    ("how do I get from the airport to Damascus?", ["Airport"]),
    ("how do I get from the airport to Umayyad Square?", ["Umayyad Square"]),
    ("كيف بروح من المطار عالشام", ["مطار"]),
    ("how do I get from Damascus airport to the city center", ["airport"]),
    ("كيف بوصل من مطار دمشق لمركز المدينة؟", ["مطار"]),
    ("bus from Douma to Damascus", ["Douma"]),
    ("which buses leave from Harasta bus garage?", ["Harasta"]),
    ("سرفيس من جرمانا للشام", ["جرمانا"]),
    ("bus to Bab al-Hadid in Aleppo", ["Bab al-Hadid"]),
    ("bus to New Aleppo", ["New Aleppo"]),
    ("bus from Jaramana to Bab Sharqi", ["Bab Sharqi"]),  # "ساحة الرئيس (جرمانا) ← ساحة العباسيين / باب شرقي"
    ("سرفيس من جرمانا لباب شرقي", ["باب شرقي"]),
    ("bus to Al-Kiswah", ["Al-Kiswah"]),  # and not Kazo, which sounds like it
    ("bus to Al-Dumayr", ["Al-Dumayr"]),
    ("bus to Dummar", ["Dummar"]),
    ("bus to Izra", ["Izra"]),
    ("bus to Jermana", ["Jaramana"]),
    ("bus to Al-Nashwa in Hasakah", ["Al-Nashwa"]),
    ("bus to Arwad", ["Arwad"]),
    ("سرفيس عالباب", ["الباب"]),  # the town, and not "باب شرقي"
    ("bus to Bab Sharqi", ["Bab Sharqi"]),
    ("سرفيس ع درعا البلد", ["درعا البلد"]),
    ("servis 3al mazzeh", ["Mezzeh"]),
    ("باص على قدسيا", ["قدسيا"]),
])
def test_the_lines_that_stop_there(service: SyriaChatService, question: str, stops: List[str]) -> None:
    reply = str(_ask(service, question)["reply"])
    assert re.search("^Lines on record in .* that stop at|^خطوط مسجّلة في .* تمر عند", _head(reply)), reply
    assert all(stop.lower() in _head(reply).lower() for stop in stops)
    assert _items(reply) and all(stop in item for item in _items(reply) for stop in stops), reply
    assert re.search("not checked on site|لم نتحقّق منها في المكان", reply)


@pytest.mark.parametrize("question", [
    "is there a bus from Bab Touma to Mezzeh?", "how do I get from Bab Touma to Mezzeh?", "كيف بروح من باب توما للمزة؟", "سرفيس من البرامكة لجرمانا", "بدي سرفيس من العباسيين ع المهاجرين",
    "bus from Bab Jnein to Bab Touma", "سرفيس من باب جنين لباب توما", "how do I get from the airport to Mezzeh?", "bus from Barza to Bab Toma",
])
def test_says_when_no_line_goes_all_the_way(service: SyriaChatService, question: str) -> None:
    reply = str(_ask(service, question)["reply"])
    assert re.search("^I know no line that stops at both|^لا أعرف خطاً يمر عند .* معاً", _head(reply)), reply
    assert _items(reply)


def test_both_places_are_named_also_when_they_lie_in_two_cities(service: SyriaChatService) -> None:
    head = _head(str(_ask(service, "سرفيس من الوعر لباب توما")["reply"]))
    assert "الوعر" in head and "باب توما" in head


@pytest.mark.parametrize("question", ["bus to the National Hospital", "I need a bus to the National Hospital", "bus to Al-Kindi Hospital in Homs", "باص عالمشفى الوطني", "وين الباص اللي بيروح ع مشفى تشرين"])
def test_the_way_to_a_hospital_keeps_the_number_of_the_ambulance(service: SyriaChatService, question: str) -> None:
    assert "110" in str(_ask(service, question)["reply"])


@pytest.mark.parametrize("question", ["الساعة كم الباص بحمص", "الساعة كم في سرفيس بادلب"])
def test_what_time_is_it_is_no_clock_square(service: SyriaChatService, question: str) -> None:
    assert str(_ask(service, question)["reply"]).startswith("لا أعرف المواعيد. خطوط الباص")


@pytest.mark.parametrize("question", ["سرفيس على صيدنايا", "سرفيس من جرمانا لصيدنايا", "bus from Jaramana to Saidnaya"])
def test_says_when_no_line_goes_to_a_place(service: SyriaChatService, question: str) -> None:
    assert re.search("^I know no line|^لا أعرف خطاً", str(_ask(service, question)["reply"]))


CITIES = [g for g in GOVERNORATE_NAMES if not is_reference_only(g)]


@pytest.mark.parametrize("city", CITIES)
@pytest.mark.parametrize("question", ["bus lines in {}", "city buses in {}", "public transport in {}", "خطوط السرفيس في {}", "باصات {}"])
def test_the_lines_of_a_city(service: SyriaChatService, lines: List[sqlite3.Row], question: str, city: str) -> None:
    answer = _ask(service, question.format(GOVERNORATE_NAMES[city][question.isascii()]))
    reply = str(answer["reply"])
    assert re.search("(?m)^Bus and microbus lines on record in|^خطوط الباص والسرفيس المسجّلة في", reply), reply
    assert {source["source_table"] for source in answer["sources"]} == {"city_transit_routes"}
    assert all(GOVERNORATE_NAMES[city][question.isascii()] in item for item in _items(reply)), reply


@pytest.mark.parametrize("question", ["كم أجرة السرفيس بدمشق؟", "كم أجرة سرفيس المزة؟", "how much is the microbus in Damascus?", "bus fare in Aleppo"])
def test_a_question_about_the_fare_begins_with_what_is_not_known(service: SyriaChatService, question: str) -> None:
    assert re.match("I do not know the current fare|لا أعرف الأجرة الحالية", str(_ask(service, question)["reply"]))


@pytest.mark.parametrize("question", ["last bus to Jaramana", "when is the first bus from Jaramana?", "what time does the last bus leave Damascus?", "ايمتى آخر سرفيس لجرمانا"])
def test_a_question_about_the_times_begins_with_what_is_not_known(service: SyriaChatService, question: str) -> None:
    assert re.match("I do not know when the buses run|لا أعرف المواعيد", str(_ask(service, question)["reply"]))


@pytest.mark.parametrize("question", ["bus to the souq", "سرفيس السوق", "سرفيس ساحة الساعة", "سرفيس ع جوبر", "سرفيس عالميدان", "bus to Al-Hamidiyah Souq", "سرفيس ع سوق الحميدية"])
def test_asks_for_the_city_when_several_have_such_a_stop(service: SyriaChatService, question: str) -> None:
    reply = str(_ask(service, question)["reply"])
    assert re.match("Which city are you in|في أي مدينة أنت", reply), reply
    assert len({item.split(" — ")[1].split(":")[0] for item in _items(reply)}) > 1


@pytest.mark.parametrize("word", ["help", "tour", "last", "blood", "bread", "cheap", "south", "sleep", "share", "fruit", "spell", "guided"])
def test_a_plain_english_word_is_not_the_name_of_a_stop(word: str) -> None:
    """"Help" sounds like "حلب", and "last" like "الست"."""
    from core.retrieval.bus_lines import find_lines

    with sqlite3.connect(PACK) as conn:
        found = find_lines(conn, f"bus {word} damascus", ["damascus"])
    assert found is None or not found.asked_for


@pytest.mark.parametrize("name", ["Rif Dimashq", "Rural Damascus", "ريف دمشق"])
def test_the_countryside_of_damascus_is_not_damascus(name: str) -> None:
    from core.nlu.router import extract_locations

    text = name.lower()
    assert extract_locations(text, text)[0] == ["rif_dimashq"]
    assert set(extract_locations(f"damascus {text}", f"damascus {text}")[0]) == {"damascus", "rif_dimashq"}


def test_no_answer_shows_a_line_that_says_no_place(service: SyriaChatService) -> None:
    unclear = re.compile(r"• (?:خط )?(?:ال)?(?:ذهاب|إياب|اياب|دوار) —|Outbound|Inbound|• Line \d")
    for city in CITIES:
        for question in (f"سرفيس {GOVERNORATE_NAMES[city][0]}", f"microbus in {GOVERNORATE_NAMES[city][1]}", f"taxi in {GOVERNORATE_NAMES[city][1]}"):
            assert not unclear.search(str(_ask(service, question)["reply"])), question


@pytest.mark.parametrize("name", ["Jableh New Bus Garage", "Palmyra (Tadmur) Bus Garage", "Raqqa Pullman Bus Garage", "Harasta bus garage", "Safita Regional Bus Garage", "Daraa Panorama Main Bus Garage"])
def test_a_bus_garage_is_a_place_and_no_bus(service: SyriaChatService, name: str) -> None:
    result = service.reply(name, dialect="en")
    assert result["sources"][0]["slug"].startswith("term_")
    assert "Lines on record" not in result["reply"] and "I know no line" not in result["reply"]


@pytest.mark.parametrize("name, governorate", [("Hasakah", "Al-Hasakah"), ("Hasaka", "Al-Hasakah"), ("Lattakia", "Latakia"), ("Tartous", "Tartus")])
def test_another_spelling_of_a_governorate_is_no_unknown_place(service: SyriaChatService, name: str, governorate: str) -> None:
    assert str(_ask(service, f"bus lines in {name}")["reply"]).startswith(f"Bus and microbus lines on record in {governorate}:")


# --- what is not a question about a line


@pytest.mark.parametrize("question", ["bus to the Umayyad Mosque", "كيف الطقس من المزة للميدان", "هل المتحف مو مفتوح؟", "university", "bridge", "norias", "dam", "nature in Deir ez-Zor", "one day in Bab Touma", "is Nasib open?", "سوار الست", "tell me about Sheikh Daher Square"])
def test_a_line_to_a_place_does_not_push_the_place_aside(service: SyriaChatService, question: str) -> None:
    """The stops made a record of a line read like one of the museum where it stops."""
    tables = [source["source_table"] for source in _ask(service, question)["sources"]]
    first_line = tables.index("city_transit_routes") if "city_transit_routes" in tables else len(tables)
    assert first_line and set(tables[first_line:]) <= {"city_transit_routes"}, tables


@pytest.mark.parametrize("question", [
    "the bus crashed", "my son is on the bus", "I lost my son on the bus", "I am stuck at the bus station", "the bus left without me", "somebody follows me on the bus", "I need help on the bus to Mezzeh", "we are on a bus in Aleppo", "my bag is on the bus in Homs",
    "نسيت ابني بالباص", "حادث باص", "باص الشام انقلب", "سرقوني بالباص", "السرفيس خبط فينا", "ضاع ابني بسرفيس المزة", "في واحد بالسرفيس عم يلاحقني", "السرفيس وقف فينا بالليل", "انا بالباص بحلب",
    "السرفيس عالمزة عمل حادث", "فاتني اخر سرفيس عالمزة وانا لحالي وخايفة", "علقنا بالسرفيس عالمزة الباب ما عم يفتح", "ضعت شو السرفيس اللي بيروح عالمزة", "taxi accident at Umayyad Square",
    "the microbus driver will not let me get out at Barzeh", "I am lost in Jobar which microbus goes back", "حادث تكسي بساحة الامويين",
])
def test_somebody_in_trouble_on_a_bus_gets_the_numbers(service: SyriaChatService, question: str) -> None:
    assert re.search(r"\b11[0-3]\b", str(_ask(service, question)["reply"]))


@pytest.mark.parametrize("question", ["the bus crashed", "ضاع ابني بسرفيس المزة", "نسيت شنطتي بالسرفيس بدمشق", "في واحد بالسرفيس عم يلاحقني", "my son is on the bus to Mezzeh"])
def test_a_message_with_something_else_in_it_gets_no_list_of_lines(service: SyriaChatService, question: str) -> None:
    assert not re.search("[Ll]ines on record|خطوط مسجّلة|خطوط الباص والسرفيس المسجّلة", _head(str(_ask(service, question)["reply"])))


@pytest.mark.parametrize("question, road", [
    ("bus from Damascus to Aleppo", "Damascus → Aleppo"), ("باص من حلب للشام", "من حلب إلى دمشق"), ("how do I get from Homs to Tartus?", "Homs → Tartus"), ("bus to Palmyra", "Palmyra"), ("bus to Maaloula", "Maaloula"), ("how do I get from Jaramana to Homs?", "Damascus → Homs"), ("how do I get from Hama to Qamishli?", "Al-Qamishli"),
    ("how do I get from Bab Touma to Maaloula", "Damascus → Maaloula"), ("bus from Mezzeh to Aleppo Citadel", "Damascus → Aleppo"),
])
def test_the_road_between_two_cities_stays_one(service: SyriaChatService, question: str, road: str) -> None:
    answer = _ask(service, question)
    assert answer["intent"] == "intercity_transit" and road in str(answer["reply"])


@pytest.mark.parametrize("question", ["باصات السويداء", "سرفيس عالقنيطرة", "bus lines in As-Suwayda", "buses in Quneitra"])
def test_no_line_leads_to_an_area_where_travel_is_not_advised(service: SyriaChatService, question: str) -> None:
    reply = str(_ask(service, question)["reply"])
    assert reply.startswith("⛔") and not re.search("[Ll]ines on record|خطوط مسجّلة", reply)
