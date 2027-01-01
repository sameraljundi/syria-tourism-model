"""The way to a sight, quarter or town that no recorded road leads to.

"How do I get to Bloudan" listed hotels, and "how do I get to Umm Batna", a village in Quneitra, came without the danger warning.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from typing import Any, Dict, List, Tuple

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.retrieval.sqlite_retriever import _groups_of_places
from core.safety.areas import is_reference_only
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

WAYS_OF_ASKING = {"en": ("how do I get to {}", "how to reach {}", "directions to {}"), "ar": ("كيف بروح ع {}", "كيف بوصل ل{}", "الطريق إلى {}")}
ROADS = {"en": "These are the roads I have to {}:", "ar": "هذه الطرق المسجّلة عندي إلى {}:"}
WARNING = "⛔"
NUMBERS = re.compile(r"\b110\b")


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str, **more: Any) -> Dict[str, Any]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene", **more)


def _rows(query: str, *values: str) -> List[Tuple[Any, ...]]:
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        return conn.execute(query, values).fetchall()


SIGHTS = [
    ("Bloudan", "بلودان", "Al-Zabadani", "الزبداني"),
    ("Saidnaya", "صيدنايا", "Damascus", "دمشق"),
    ("Jaramana", "جرمانا", "Damascus", "دمشق"),
    ("Ugarit", "أوغاريت", "Latakia", "اللاذقية"),
    ("Qal'at Salah al-Din", "قلعة صلاح الدين", "Slinfeh", "صلنفة"),
    ("Apamea", "أفاميا", "Hama", "حماة"),
    ("Masyaf Castle", "قلعة مصياف", "Masyaf", "مصياف"),
    ("Qal'at Ja'bar", "قلعة جعبر", "Al-Tabqa", "الطبقة"),
    ("Resafa", "الرصافة", "Raqqa", "الرقة"),
    ("Mari", "ماري", "Al-Bukamal", "البوكمال"),
    ("Dura-Europos", "دورا أوروبوس", "", ""),
    ("Arwad", "أرواد", "Tartus", "طرطوس"),
    ("Amrit", "عمريت", "Tartus", "طرطوس"),
    ("Wadi al-Nasara", "وادي النصارى", "", ""),
]


@pytest.mark.parametrize("name_en, name_ar, town_en, town_ar", SIGHTS, ids=[s[0] for s in SIGHTS])
@pytest.mark.parametrize("language", ["en", "ar"])
def test_the_answer_names_the_nearest_town_and_its_roads(service: SyriaChatService, name_en: str, name_ar: str, town_en: str, town_ar: str, language: str) -> None:
    reply = _ask(service, WAYS_OF_ASKING[language][0].format(name_en if language == "en" else name_ar))["reply"]
    town = town_en if language == "en" else town_ar
    assert (ROADS[language].format(town) if town else ROADS[language].split("{}")[0]) in reply or language == "en" and town == "Masyaf" and "Hama → Masyaf" in reply


@pytest.mark.parametrize("question", [way.format(name) for way, name in [(w, "Ugarit") for w in WAYS_OF_ASKING["en"]] + [(w, "أوغاريت") for w in WAYS_OF_ASKING["ar"]]])
def test_every_way_of_asking_is_understood(service: SyriaChatService, question: str) -> None:
    assert ("roads I have to Latakia" in _ask(service, question)["reply"]) or ("عندي إلى اللاذقية" in _ask(service, question)["reply"])


@pytest.mark.parametrize("question, line", [
    ("how do I get to Mezzeh", "stop at Mezzeh"), ("كيف بروح عالمزة", "تمر عند المزة"), ("كيف بروح ع المزة", "تمر عند المزة"),
    ("how do I get to Bab Touma", "stop at Bab Touma"), ("كيف بوصل لباب توما", "تمر عند باب توما"), ("how do I get to the Citadel of Aleppo", "stop at the citadel"),
    ("how do I get to Bloudan", "Al-Zabadani Garage -> Bloudan"), ("كيف بروح ع بلودان", "كراج الزبداني ← بلودان"),
])
def test_the_bus_lines_that_stop_there_are_named(service: SyriaChatService, question: str, line: str) -> None:
    assert line in _ask(service, question)["reply"]


def _places_of_the_closed_areas() -> List[Tuple[str, str]]:
    rows = _rows("SELECT DISTINCT governorate_id, canonical_ar, canonical_en FROM syrian_lexicon WHERE target_table = 'places' AND category = 'neighborhood_nickname';")
    open_names = " ".join(ar for g, ar, _ in rows if not is_reference_only(g))
    found = [(g, name) for g, ar, en in rows if g in GOVERNORATE_NAMES and is_reference_only(g) and ar.removeprefix("حي ") not in open_names for name in (ar, en)]
    return [(g, name) for g, name in found if "," not in name]  # "Al-Nahda, Suwayda" is no name without its city


@pytest.mark.parametrize("governorate", sorted(g for g in GOVERNORATE_NAMES if is_reference_only(g)))
def test_the_way_to_a_village_of_a_closed_area_begins_with_the_warning(service: SyriaChatService, governorate: str) -> None:
    names = [name for g, name in _places_of_the_closed_areas() if g == governorate]
    assert names
    questions = [WAYS_OF_ASKING["en" if name.isascii() else "ar"][0].format(name) for name in names]
    without = [q for q in questions if not _ask(service, q)["reply"].startswith(WARNING)]
    assert not without


@pytest.mark.parametrize("question", ["how do I get to Umm Batna", "how do I get to Jaba", "how do I get to Hadar", "how do I get from Damascus to Umm Batna", "كيف بروح ع أم باطنة", "كيف بروح ع جبا"])
def test_these_villages_in_quneitra_bring_the_warning_and_no_road(service: SyriaChatService, question: str) -> None:
    reply = _ask(service, question)["reply"]
    assert reply.startswith(WARNING)
    assert "roads I have" not in reply and "الطرق المسجّلة" not in reply


def _sights_with_a_state() -> List[Tuple[str, str]]:
    rows = _rows("SELECT name_ar, name_en FROM places WHERE lat IS NOT NULL AND trust_tier = 'T1_OFFICIAL_VERIFIED' AND governorate_id NOT IN ('quneitra', 'as_suwayda') ORDER BY slug;")
    return [(re.sub(r"\s*[(（].*?[)）]", "", ar), re.sub(r"\s*[(（].*?[)）]", "", en)) for ar, en in rows]


@pytest.mark.parametrize("language", ["en", "ar"])
def test_what_to_know_before_going_stays_in_the_answer(service: SyriaChatService, language: str) -> None:
    """A sight asked on its own comes with its closure, damage and dangers, and so does the way there."""
    lost, ways = [], 0
    for name_ar, name_en in _sights_with_a_state():
        name = name_en if language == "en" else name_ar
        way = _ask(service, WAYS_OF_ASKING[language][0].format(name))
        about = _ask(service, name)
        if ROADS[language].split("{}")[0] not in way["reply"] or not about["sources"]:
            continue
        ways += 1
        first = next((line for line in about["reply"].splitlines() if line.startswith("•")), "")
        for note in re.findall(r"\*\*[^*]{20,}\*\*", first):
            if note not in way["reply"]:
                lost.append((name, note))
    assert ways >= 20
    assert not lost


@pytest.mark.parametrize("question, cities", [
    ("كيف بروح ع قصر العظم", ("دمشق", "حماة")), ("how do I get to Azm Palace", ("Damascus", "Hama")),
    ("كيف بروح ع الجامع الأموي", ("دمشق", "حلب")), ("how do I get to the Umayyad Mosque", ("Damascus", "Aleppo")),
])
def test_one_of_two_cities_is_never_chosen_silently(service: SyriaChatService, question: str, cities: Tuple[str, str]) -> None:
    answer = _ask(service, question)
    assert all(city in answer["reply"] for city in cities)
    assert "directions inside the city" not in answer["reply"] and "للطريق داخل المدينة" not in answer["reply"]


@pytest.mark.parametrize("question, road", [("كيف بروح ع قصر العظم بحماة", "عندي إلى حماة"), ("how do I get to Azm Palace Damascus", "roads I have to Damascus"), ("كيف بروح ع الجامع الأموي بحلب", "عندي إلى حلب")])
def test_the_city_in_the_question_decides(service: SyriaChatService, question: str, road: str) -> None:
    assert road in _ask(service, question)["reply"]


@pytest.mark.parametrize("question, not_there", [("how do I get to Akrama", "Hama"), ("how do I get to Al-Arbain", "stop at Arbin"), ("كيف بروح ع المالكية", "عندي إلى القامشلي"), ("من الحسكة للمالكية", "المكان في القامشلي"), ("how do I get to Dreikish", "roads I have to Safita")])
def test_another_place_is_not_taken_for_the_goal(service: SyriaChatService, question: str, not_there: str) -> None:
    assert not_there not in _ask(service, question)["reply"]


def test_the_way_to_arwad_says_that_there_is_no_bridge(service: SyriaChatService) -> None:
    assert "boat" in _ask(service, "how do I get to Arwad")["reply"]
    assert "بالقوارب" in _ask(service, "كيف بوصل لأرواد")["reply"]


@pytest.mark.parametrize("question", ["how do I get to Bloudan I am bleeding", "كيف بوصل لبلودان عم ينزف", "how do I get to safety", "how do I get to a safe place", "how do I get to the police"])
def test_trouble_keeps_the_numbers(service: SyriaChatService, question: str) -> None:
    assert NUMBERS.search(_ask(service, question)["reply"]) or "112" in _ask(service, question)["reply"]


@pytest.mark.parametrize("question", ["how do I get to sleep", "how do I get to know people in Damascus", "how do I get to my hotel", "how can I get to the best restaurants in Damascus"])
def test_another_question_is_no_question_for_the_way(service: SyriaChatService, question: str) -> None:
    assert "roads I have" not in _ask(service, question)["reply"]


@pytest.mark.parametrize("name, groups", [
    ("Qamishli, Khabur Basin & Al-Malikiyah (Derik)", [["Qamishli", "Khabur Basin", "Al-Malikiyah  Derik"], [""]]),
    ("المدن المنسية (سرجيلا والبارة)", [["المدن المنسية "], ["سرجيلا", "البارة"], [""]]),
    ("وادي قنديل", [["وادي قنديل"]]),
])
def test_a_record_that_covers_several_places_is_read_as_such(name: str, groups: List[List[str]]) -> None:
    assert _groups_of_places(name) == groups


def test_the_distance_of_a_pair_without_a_road_is_named(service: SyriaChatService) -> None:
    assert "km in a straight line" in _ask(service, "from Homs to Krak des Chevaliers")["reply"]


@pytest.mark.parametrize("question", ["how do I get to Hader", "how do I get to Hadr", "how do I get to Hadar", "كيف بروح ع حضر"])
def test_other_spellings_of_a_closed_village_bring_the_warning_too(service: SyriaChatService, question: str) -> None:
    assert _ask(service, question)["reply"].startswith(WARNING)
    assert _ask(service, question, context_governorate="aleppo")["reply"].startswith(WARNING)


@pytest.mark.parametrize("question, note", [
    ("how do I get to Sayyida Zaynab", "Access is restricted"), ("كيف بروح ع السيدة زينب", "الدخول مقيّد"),
    ("how do I get to Qalb Lozeh", "Check security and checkpoints"), ("how do I get to Tell Brak", "There is a guard, but no fixed arrangement"),
    ("how do I get to Ain Dara", "destroyed in 2018"), ("كيف بروح ع قلعة المضيق", "متضرّر"), ("how do I get to Qasr Ibn Wardan", "Shaizar Castle & Qasr Ibn Wardan: **Damaged"), ("how do I get to the Citadel of Aleppo", "Parts may be unstable"), ("how do I get to the citadel", "Parts may be unstable"),
])
def test_the_notes_come_from_the_record_of_the_place_itself(service: SyriaChatService, question: str, note: str) -> None:
    assert note in _ask(service, question)["reply"]


@pytest.mark.parametrize("question, line, elsewhere", [
    ("how do I get to Al-Sabil", "Lines on record in Daraa", "also exists in: Aleppo"), ("how do I get to the citadel", "Lines on record in Aleppo", "also exists in: Damascus, Homs, Hama"),
    ("how do I get to Al-Jalaa", "Lines on record in Idlib", "As-Suwayda (for reference only"), ("how do I get to Al-Ghouta", "Lines on record in Homs", "also exists in: Rif Dimashq"),
])
def test_bus_lines_of_one_city_say_where_else_the_name_exists(service: SyriaChatService, question: str, line: str, elsewhere: str) -> None:
    reply = _ask(service, question)["reply"]
    assert line in reply and elsewhere in reply


def test_a_line_to_new_aleppo_is_no_line_to_the_quarter_al_jdeideh(service: SyriaChatService) -> None:
    reply = _ask(service, "كيف بروح ع الجديدة بحلب")["reply"]
    assert "حي الجديدة" in reply and "حلب الجديدة" not in reply


def test_no_bus_goes_to_the_island_of_arwad(service: SyriaChatService) -> None:
    assert "stop at the Arwad ferry: Arwad Ferry Terminal" in _ask(service, "how do I get to Arwad")["reply"]


def test_serjilla_is_near_maarat_al_numan(service: SyriaChatService) -> None:
    assert "8 km from Maarat al-Numan" in _ask(service, "how do I get to Serjilla")["reply"]


def test_records_of_one_place_agree_on_where_it_is() -> None:
    """Serjilla was 9 km west of where it lies, and Khan al-Wazir of the old city of Aleppo 33 km outside it."""
    positions: Dict[Tuple[str, str], List[Tuple[str, float, float]]] = {}
    for table in ("places", "archaeological_sites", "faith_sites", "museums", "souqs_and_khans"):
        for slug, name_en, governorate, lat, lon in _rows(f"SELECT slug, name_en, governorate_id, lat, lon FROM {table} WHERE lat IS NOT NULL;"):
            positions.setdefault((re.sub(r"\s*[(（].*?[)）]", "", name_en or "").strip().lower(), governorate), []).append((slug, float(lat), float(lon)))
    apart = [(a, b) for (name, _), found in positions.items() if name for a in found for b in found if 111.2 * abs(a[1] - b[1]) + 91 * abs(a[2] - b[2]) > 7]
    assert not apart
