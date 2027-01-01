"""A question that says where the hotel should be gets the nearest hotels first, with their distance.

"hotel in Jableh" used to list hotels in Damascus, 209 km away, and "فندق بتدمر" hotels in Homs, 143 km away, although
the guide knows three places to stay in Palmyra. Distances are worked out here again, from the positions in the records.
"""

from __future__ import annotations

import math
import re
import sqlite3
from typing import Dict, List, Tuple

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.nlu.lexicons import GOVERNORATE_NICKNAMES, TOKEN_GOVERNORATE_ALIASES
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

IN_THE_PLACE_KM = 8
NO_HOTEL_THERE = ("لا أعرف مكان إقامة قرب", "I know no place to stay near")
WHERE = ("لم أعرف من سؤالك أين تريد الإقامة", "I could not tell where you want to stay")
HOW_FAR = ("لا أعرف كم تبعد هذه الأماكن عن", "I do not know how far these are from")
DISTANCE_RE = re.compile(r"على بعد (?:نحو (\d+)|أقل من 1) كم|(?:about (\d+)|less than 1) km from")


def _rows(sql: str) -> List[sqlite3.Row]:
    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute(sql).fetchall()


def _km(a: sqlite3.Row, b: sqlite3.Row) -> float:
    """On a sphere, so that a mistake in the app's own formula shows."""
    lat_a, lon_a, lat_b, lon_b = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((lat_b - lat_a) / 2) ** 2 + math.cos(lat_a) * math.cos(lat_b) * math.sin((lon_b - lon_a) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


TOWNS = [t for t in {r["place_id"]: r for r in _rows("SELECT * FROM corridor_places")}.values() if t["place_id"] not in GOVERNORATE_NAMES]
HOTELS: Dict[str, sqlite3.Row] = {r["slug"]: r for r in _rows("SELECT * FROM stays_v2")}
# These records say only "Idlib Governorate" or "the heights of Latakia", so nobody knows how near they are
WITHOUT_A_PLACE = {s for s, r in HOTELS.items() if re.search(r"محافظة [^(]*\((?:محافظة|ريف|مرتفعات|ساحل) [^،/)]*\)", r["contextual_header_ar"])}


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str, **more: str) -> Tuple[str, List[str]]:
    result = service.reply(question, dialect="en" if question.isascii() else "damascene", **more)
    return result["reply"], [s["slug"] for s in result["sources"]]


def _hotels(service: SyriaChatService, question: str) -> List[str]:
    reply, found = _ask(service, question)
    assert found and set(found) <= set(HOTELS), reply
    return found


@pytest.mark.parametrize("english", [False, True], ids=["ar", "en"])
@pytest.mark.parametrize("town", TOWNS, ids=lambda t: t["place_id"])
def test_a_town_gets_the_hotels_nearest_to_it(service: SyriaChatService, town: sqlite3.Row, english: bool) -> None:
    question = f"hotel in {town['name_en'].removesuffix(' crossing')}" if english else f"فندق ب{town['name_ar'].removeprefix('معبر ')}"
    reply, found = _ask(service, question)
    may_be_shown = [r for s, r in HOTELS.items() if s not in WITHOUT_A_PLACE and r["governorate_id"] in {town["governorate_id"], *GOVERNORATE_NAMES} - (
        {"as_suwayda", "quneitra"} - {town["governorate_id"]}
    )]
    nearest = sorted(_km(town, r) for r in may_be_shown)
    shown = [_km(town, HOTELS[s]) for s in found]
    assert shown == pytest.approx(nearest[: len(shown)], abs=0.5)
    assert len(shown) == min(4, sum(km <= nearest[0] + 25 for km in nearest))
    said = [int(a or b or 0) for a, b in DISTANCE_RE.findall(reply)]
    assert said == pytest.approx(shown, abs=1.1)
    assert (NO_HOTEL_THERE[english] in reply) == (nearest[0] > IN_THE_PLACE_KM)


@pytest.mark.parametrize("question, area", [
    ("فندق بباب توما", "باب توما"), ("hotel in Bab Touma", "باب توما"), ("فندق بالمزة", "المزة"), ("hotel in Mezzeh", "المزة"),
    ("فندق جنب ساحة المرجة", "ساحة المرجة"), ("hotel in Marjeh", "ساحة المرجة"), ("وين نام بباب شرقي؟", "باب شرقي"), ("فندق بالقيمرية", "القيمرية"),
    ("فندق بدمشق القديمة", "دمشق القديمة"), ("فندق بالعزيزية بحلب", "العزيزية"), ("فندق بحلب القديمة", "حلب القديمة"),
    ("hostel in the old city of Aleppo", "حلب القديمة"), ("فندق بالمدينة القديمة بحلب", "حلب القديمة"), ("hotel in the old town of Damascus", "دمشق القديمة"),
    ("hotel in Mashta al-Helou", "مشتى الحلو"), ("فندق بوادي النصارى", "وادي النصارى"), ("فندق ببلودان", "بلودان"), ("hotel in Marmarita", "مرمريتا"),
])
def test_a_quarter_gets_the_hotels_in_it(service: SyriaChatService, question: str, area: str) -> None:
    first = HOTELS[_hotels(service, question)[0]]
    assert area in first["contextual_header_ar"]


@pytest.mark.parametrize("question, sight, most_km", [
    ("فندق جنب سوق الحميدية", "al_hamidiyah_souq", 1), ("فندق قريب من الجامع الأموي بالشام", "umayyad_mosque_damascus", 1),
    ("بدي أوتيل بالشام قريب من الجامع الأموي ورخيص", "umayyad_mosque_damascus", 1), ("hotel near Aleppo Citadel", "citadel_of_aleppo", 1),
    ("فندق رخيص بحلب جنب القلعة", "citadel_of_aleppo", 1), ("hotel near the citadel in Aleppo", "citadel_of_aleppo", 1),
    ("فندق جنب قلعة الحصن", "crac_des_chevaliers", 3), ("hotel near Krak des Chevaliers", "crac_des_chevaliers", 3),
    ("فندق بحماة قريب من النواعير", "norias_of_hama", 1), ("hotel near the norias of Hama", "norias_of_hama", 1),
    ("فندق بأرواد", "arwad_island", 4), ("hotel in Arwad", "arwad_island", 4),
])
def test_a_sight_gets_the_hotels_beside_it(service: SyriaChatService, question: str, sight: str, most_km: float) -> None:
    place = _rows(f"SELECT lat, lon FROM places WHERE slug = '{sight}'")[0]
    reply, found = _ask(service, question)
    assert _km(place, HOTELS[found[0]]) <= most_km
    assert DISTANCE_RE.search(reply)


@pytest.mark.parametrize("question, governorate, others", [
    ("hotel near the Umayyad Mosque", "Damascus", {"aleppo", "idlib"}), ("فندق جنب الجامع الأموي بحلب", "Aleppo", set()),
    ("hotel in Shahba", "Aleppo", {"as_suwayda"}), ("فندق بالميدان", "Damascus", {"homs"}), ("فندق بالميدان بحمص", "Homs", set()),
    ("hotel in Qanawat", "As-Suwayda", {"damascus"}), ("فندق قريب من قصر العظم", "Damascus", {"hama"}), ("فندق قريب من قصر العظم بحماة", "Hama", set()),
])
def test_a_name_in_several_cities_is_never_settled_silently(service: SyriaChatService, question: str, governorate: str, others: set) -> None:
    result = service.reply(question, dialect="en" if question.isascii() else "damascene")
    assert {s["governorate"] for s in result["sources"]} == {governorate}
    assert {c["id"] for c in result["same_name_choices"]} == others


def test_an_english_answer_has_an_english_name(service: SyriaChatService) -> None:
    assert "km from the old city of Aleppo" in _ask(service, "hostel in the old city of Aleppo")[0]


def test_two_towns_get_hotels_of_both(service: SyriaChatService) -> None:
    reply, _ = _ask(service, "فنادق بكسب أو صلنفة")
    assert "كم من كسب" in reply and "كم من صلنفة" in reply


@pytest.mark.parametrize("question, first", [
    ("فندق المرجة", "stay_v2_dam_034"), ("فندق قصر الشهبندر", "stay_v2_dam_001"), ("Al-Tabqa Hotel", "stay_v2_raq_003"), ("فندق الأموي", "stay_v2_dam_037"),
    ("فندق باب توما التاريخي", "stay_v2_dam_015"),
])
def test_the_name_of_a_hotel_is_still_a_name(service: SyriaChatService, question: str, first: str) -> None:
    assert _ask(service, question)[1][0] == first


def test_an_unknown_hotel_in_a_known_town_is_still_unknown(service: SyriaChatService) -> None:
    reply, found = _ask(service, "فندق النجمة بتدمر")
    assert found == [] and "النجمة" in reply


@pytest.mark.parametrize("governorate", list(GOVERNORATE_NAMES))
def test_a_governorate_alone_is_no_place_to_measure_from(service: SyriaChatService, governorate: str) -> None:
    arabic, english = GOVERNORATE_NAMES[governorate]
    for question in (f"فندق ب{arabic}", f"hotel in {english}"):
        reply, found = _ask(service, question)
        assert {HOTELS[s]["governorate_id"] for s in found} == {governorate}
        # Only the city itself, for the hotels outside it: tests/test_hotel_in_the_city.py checks that distance
        assert all(reply[m.end() :].startswith((" من مدينة", " the city of")) for m in DISTANCE_RE.finditer(reply))
        assert not any(text in reply for text in (*WHERE, *HOW_FAR, *NO_HOTEL_THERE))


@pytest.mark.parametrize("name", sorted(n for n in GOVERNORATE_NICKNAMES | {"الشام", "الشهباء"} if n != "şam"))
def test_other_names_of_a_governorate_are_no_place_either(service: SyriaChatService, name: str) -> None:
    """"أوتيل بالشام" is a hotel in Damascus. The last word of "بصرى الشام" says nothing about it."""
    first = HOTELS[_hotels(service, f"hotel in {name}" if name.isascii() else f"أوتيل ب{name}")[0]]
    assert first["governorate_id"] == TOKEN_GOVERNORATE_ALIASES[name]


@pytest.mark.parametrize("question", [
    "أوتيل بالشام", "فندق رخيص بالشام", "وين نام بالشام؟", "بدي أوتيل بالشام قبل ما روح عبصرى", "فندق قريب من مركز الشام", "فندق بالشام القديمة",
])
def test_al_sham_is_damascus(service: SyriaChatService, question: str) -> None:
    assert {HOTELS[s]["governorate_id"] for s in _hotels(service, question)} == {"damascus"}


def test_rural_damascus_is_not_the_city(service: SyriaChatService) -> None:
    assert {HOTELS[s]["governorate_id"] for s in _hotels(service, "hotel in rural Damascus")} == {"rif_dimashq"}


@pytest.mark.parametrize("question", ["بدي فندق", "I need a hotel", "فندق رخيص", "hotel in Blahtown please"])
def test_a_question_without_a_place_says_which_city_it_shows(service: SyriaChatService, question: str) -> None:
    reply, found = _ask(service, question)
    assert any(text in reply for text in WHERE) and {HOTELS[s]["governorate_id"] for s in found} == {"damascus"}


def test_the_city_of_the_conversation_counts(service: SyriaChatService) -> None:
    reply, found = _ask(service, "بدي فندق", context_governorate="aleppo")
    assert {HOTELS[s]["governorate_id"] for s in found} == {"aleppo"} and not any(text in reply for text in WHERE)


@pytest.mark.parametrize("question, first, areas", [
    ("hotel in Homs on the way to Palmyra", "homs", "حمص"), ("فندق بحمص قبل ما روح على تدمر", "homs", "حمص"), ("hotel in Damascus before I go to Bosra", "damascus", ""),
    ("بدي أوتيل بالشام قبل ما روح عبصرى", "damascus", ""), ("فندق بحلب بعد زيارة تدمر", "aleppo", ""), ("hotel in Hama, coming from Aleppo", "hama", ""),
    ("فندق بحمص وأنا جاي من الشام", "homs", ""), ("رايح على حلب وبدي فندق بتدمر", "homs", "تدمر"), ("I go to Aleppo tomorrow and want a hotel in Palmyra", "homs", "تدمر"),
    ("رايح على صلنفة وبدي فندق بكسب", "latakia", "كسب"), ("رايح عتدمر وين نام؟", "homs", "تدمر"), ("بدي روح على حلب وبدي فندق", "aleppo", ""),
])
def test_another_stop_of_the_trip_is_not_the_place_to_sleep(service: SyriaChatService, question: str, first: str, areas: str) -> None:
    found = _hotels(service, question)
    assert {HOTELS[s]["governorate_id"] for s in found} == {first}
    assert areas in HOTELS[found[0]]["name_ar"] + HOTELS[found[0]]["contextual_header_ar"]
    assert "من صلنفة" not in _ask(service, question)[0]
    assert areas == "تدمر" or not any("تدمر" in HOTELS[s]["contextual_header_ar"] for s in found)


def test_a_sight_to_visit_in_the_same_city_counts(service: SyriaChatService) -> None:
    assert "كم من الجامع الأموي" in _ask(service, "فندق بالشام لزيارة الجامع الأموي")[0]


def test_an_unknown_hotel_stays_unknown_beside_another_stop(service: SyriaChatService) -> None:
    reply, found = _ask(service, "فندق النجمة بحلب بعد زيارة تدمر")
    assert found == [] and "النجمة" in reply


@pytest.mark.parametrize("question, quarter", [
    ("فندق بعفرين", "عفرين في محافظة حلب"), ("فندق بالبرامكة", "البرامكة في دمشق"), ("فندق بباب السباع", "باب السباع في محافظة حمص"), ("فندق بساروجة", "ساروجة في دمشق"),
])
def test_a_quarter_without_a_position_is_said_to_be_unknown(service: SyriaChatService, question: str, quarter: str) -> None:
    reply, _ = _ask(service, question)
    assert f"{HOW_FAR[0]} {quarter}:" in reply


@pytest.mark.parametrize("question, says", [
    ("hotel near Damascus airport", f"{HOW_FAR[1]} the place that you named:"), ("فندق قريب من سوق الزرب بحلب", f"{HOW_FAR[0]} المكان الذي ذكرته:"),
])
def test_a_place_that_the_guide_does_not_know_is_not_passed_over(service: SyriaChatService, question: str, says: str) -> None:
    assert says in _ask(service, question)[0]


@pytest.mark.parametrize("question", ["فندق قريب من مركز حلب", "فندق قريب بحمص", "nearby hotels in Tartus", "hotel close to the center of Homs", "hotel near Damascus with a pool", "hotel near me"])
def test_the_city_itself_is_no_unknown_place(service: SyriaChatService, question: str) -> None:
    assert not any(text in _ask(service, question)[0] for text in HOW_FAR)


@pytest.mark.parametrize("question, says", [
    ("cheap hotel in summer", WHERE[1]), ("hotel in summer in Latakia", "Latakia"), ("فندق بالبلد", "«فندق بالبلد»"), ("فندق قرب الجسر", WHERE[0]), ("فندق بدرعا البلد", "كم من درعا البلد"),
    ("فندق بجرمانا", "كم من جرمانا"), ("hotel in Jaramana", "km from Jaramana"), ("فندق بالفرقان بحلب", "كم من الفرقان"), ("فندق بحي الفرقان", "كم من الفرقان"),
    ("فندق بالموكامبو", "كم من موكامبو"),
])
def test_ordinary_words_in_the_name_of_a_district_are_no_place(service: SyriaChatService, question: str, says: str) -> None:
    """"Summer" is a word of "Zabadani and Bloudan Summer Terraces"."""
    reply, _ = _ask(service, question)
    assert says in reply and "Summer" not in reply


def test_new_hotels_are_not_the_quarter_called_new(service: SyriaChatService) -> None:
    assert "كم من" not in _ask(service, "شو الفنادق الجديدة بحلب؟")[0]
    assert "كم من حي الجديدة" in _ask(service, "فندق بالجديدة بحلب")[0]


def test_an_area_nobody_should_visit_is_no_answer_to_a_question_about_another(service: SyriaChatService) -> None:
    town = next(t for t in TOWNS if t["place_id"] == "bosra")
    beyond_the_border = [r for r in HOTELS.values() if r["governorate_id"] == "as_suwayda" and _km(town, r) < 25]
    assert beyond_the_border  # As-Suwayda has hotels that are nearer than Daraa
    assert {HOTELS[s]["governorate_id"] for s in _hotels(service, "فندق ببصرى الشام")} == {"daraa"}


def test_hotels_whose_place_is_unknown_are_never_called_near(service: SyriaChatService) -> None:
    assert len(WITHOUT_A_PLACE) >= 4
    assert not WITHOUT_A_PLACE & set(_hotels(service, "فندق قريب من قلعة صلاح الدين"))


def test_hotels_stand_where_their_record_says() -> None:
    """A hotel "in Kassab" with a position in the city would make every distance wrong."""
    wrong = []
    for slug, hotel in HOTELS.items():
        area = re.search(r"محافظة [^(]*\((.*?)\) مخصص", hotel["contextual_header_ar"])
        names = [n.strip() for n in re.split(r"[،/()]", area[1])] if area else []
        wrong += [(slug, t["name_ar"]) for t in TOWNS if t["name_ar"] in names and t["governorate_id"] == hotel["governorate_id"] and _km(t, hotel) > IN_THE_PLACE_KM]
    assert wrong == []
