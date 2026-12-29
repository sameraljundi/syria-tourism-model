"""A question about food names a town or a quarter, and the answer is about that place: "مطعم بتدمر" listed the city of Homs."""

from __future__ import annotations

import math
import re
import sqlite3
from contextlib import closing
from typing import Any, Dict, List, Tuple

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.safety import is_reference_only
from search_geo.sqlite_builder import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

Position = Tuple[float, float]
EATING = re.compile(r"مقاه|مقهى|قهوة|مطعم|مطاعم|حلويات|caf[eé]|coffee|restaurant", re.I)


def _rows(sql: str) -> List[Tuple[Any, ...]]:
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        return conn.execute(sql).fetchall()


TOWNS = {
    name_en: (name_ar, governorate, (lat, lon))
    for place, name_ar, name_en, governorate, lat, lon in _rows("SELECT place_id, name_ar, name_en, governorate_id, lat, lon FROM corridor_places;")
    if place not in GOVERNORATE_NAMES and "crossing" not in name_en and name_en != "Krak des Chevaliers"
}
PLACES: Dict[str, Tuple[str, str, Position]] = {
    slug: (governorate, name, (lat, lon))
    for slug, governorate, name, text, lat, lon in _rows(
        "SELECT slug, governorate_id, name_ar || name_en, '', lat, lon FROM culinary_districts UNION ALL "
        "SELECT slug, governorate_id, name_ar || name_en, name_ar || name_en || summary_ar, lat, lon FROM evening_zones UNION ALL "
        "SELECT slug, governorate_id, name_ar || name_en, '', lat, lon FROM places WHERE category = 'food';"
    )
    if not text or EATING.search(text)
}


def _km(a: Position, b: Position) -> float:
    return math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(math.radians((a[0] + b[0]) / 2))) * 111.2


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str, **more: Any) -> Tuple[str, List[str]]:
    result = service.reply(question, dialect="en" if question.isascii() else "damascene", **more)
    return result["reply"], [s["slug"] for s in result["sources"]]


@pytest.mark.parametrize("town", TOWNS)
@pytest.mark.parametrize("question", ["مطعم ب{ar}", "وين باكل ب{ar}؟", "restaurant in {en}", "where to eat in {en}?"])
def test_a_town_gets_what_is_there_or_an_honest_no(service: SyriaChatService, town: str, question: str) -> None:
    name_ar, governorate, here = TOWNS[town]
    reply, slugs = _ask(service, question.format(ar=name_ar, en=town))
    there = {slug for slug, (_, name, where) in PLACES.items() if _km(here, where) <= 8 or name_ar in name}
    assert slugs and slugs[0] in PLACES
    if there:
        assert set(slugs) <= there
    else:
        assert "لا أعرف مكاناً للأكل" in reply or "I know no place to eat" in reply
        nearest = min(_km(here, where) for g, _, where in PLACES.values() if g == governorate)
        assert _km(here, PLACES[slugs[0]][2]) <= nearest + 0.1
        lines = [line for line in reply.splitlines() if line.startswith("• ")]
        assert lines and all("كم من" in line or "km from" in line for line in lines)


def test_every_town_is_tried() -> None:
    assert len(TOWNS) >= 25 and len(PLACES) >= 100


def test_no_town_is_sent_to_a_place_that_is_only_described(service: SyriaChatService) -> None:
    for town, (name_ar, governorate, _) in TOWNS.items():
        slugs = _ask(service, f"مطعم ب{name_ar}")[1]
        assert [s for s in slugs if is_reference_only(PLACES[s][0]) and PLACES[s][0] != governorate] == [], town


@pytest.mark.parametrize("question, slug", [
    ("مطعم بباب توما", "dam_bab_touma"), ("restaurant in Bab Sharqi", "dam_bab_sharqi"), ("مطعم بالشعلان", "dam_al_shaalan"),
    ("restaurant in Malki", "dam_al_malki"), ("مطعم بأبو رمانة", "dam_abu_rummaneh"), ("مطعم بالمزة", "dam_mezzeh_autostrad"),
    ("قهوة بالمزة", "dam_mezzeh_autostrad"), ("مطعم بالميدان بدمشق", "dam_al_midan"), ("restaurant near Aleppo citadel", "ALP-EC-004"),
    ("مطعم بالجميلية بحلب", "alp_al_jamiliyah"), ("مطعم بأرواد", "TAR-EC-002"), ("مطعم جنب الجامع الأموي بدمشق", "DAM-EC-003"),
    ("where to eat in old Damascus?", "dam_bab_touma"), ("مطعم بالشام القديمة", "dam_bab_touma"), ("مطعم جنب قلعة الحصن", "HOM-EC-004"),
])
def test_a_quarter_or_a_sight_gets_what_is_beside_it(service: SyriaChatService, question: str, slug: str) -> None:
    assert _ask(service, question)[1][0] == slug


@pytest.mark.parametrize("question, restaurant", [
    ("مطعم بباب توما", "فلافل الصوفانية"), ("restaurant in Shaalan", "Bouz al-Jedi"), ("مطعم بالصليبة باللاذقية", "جمال أبو سويس"), ("مطعم بالجميلية بحلب", "الجميلية"),
])
def test_ranked_restaurants_of_the_quarter_are_named(service: SyriaChatService, question: str, restaurant: str) -> None:
    assert restaurant in _ask(service, question)[0]


def test_a_café_question_gets_cafés_and_a_walk_is_no_restaurant(service: SyriaChatService) -> None:
    reply, slugs = _ask(service, "قهوة بصافيتا")
    assert slugs == ["trt_mashta_safita"] and "مقاهي" in reply
    assert "LAT-EC-004" not in _ask(service, "مطعم بجبلة")[1]  # a seafront where no record speaks of food
    assert _ask(service, "سهرة بجبلة")[1] == ["LAT-EC-004"]


def test_the_streets_of_a_far_city_are_not_the_answer(service: SyriaChatService) -> None:
    assert "أبرز مناطق الطعام في حمص" not in _ask(service, "مطعم بتدمر")[0]
    assert "أبرز مناطق الطعام في حمص" in _ask(service, "مطعم بحمص")[0]
    assert "أبرز مناطق الطعام في حمص" in _ask(service, "رايح على تدمر، وين باكل بحمص؟")[0]


def test_the_way_from_kassab_to_the_next_governorate_crosses_a_border(service: SyriaChatService) -> None:
    assert {PLACES[s][0] for s in _ask(service, "مطعم بكسب")[1]} == {"latakia"}


@pytest.mark.parametrize("question", ["restaurant in Palmyra", "مطعم بتدمر"])
def test_the_question_counts_more_than_the_conversation(service: SyriaChatService, question: str) -> None:
    assert _ask(service, question, context_governorate="aleppo") == _ask(service, question)


def test_a_restaurant_near_a_hotel(service: SyriaChatService) -> None:
    reply, slugs = _ask(service, "مطعم جنب فندق بولمان الشهباء", context_governorate="damascus")
    assert "alp_al_shahba_faruq" in slugs and "فندق بولمان الشهباء" in reply.splitlines()[0]


def test_a_restaurant_called_by_its_name_stays_that_one(service: SyriaChatService) -> None:
    assert _ask(service, "مطعم الروشة")[1] == ["sz_mishwar_97"]
    assert _ask(service, "قهوة النوفرة")[1] == ["DAM-EC-003"]
    assert _ask(service, "مطعم القمر الأزرق بتدمر")[1] == []
    assert _ask(service, "بوظة بكداش بالحميدية")[1][0] == "bakdash_booza_hamidiyah"


@pytest.mark.parametrize("name, slug", [
    ("كباب خشخاش", "aleppine_cuisine_heritage"), ("البطرش الحموي", "batrash_hamawi_cuisine"), ("كبة حلبية", "aleppine_cuisine_heritage"),
    ("Mashta al-Helu", "mashta_al_helu_safita_kafroun"), ("مشتى حلو", "mashta_al_helu_safita_kafroun"),
])
def test_the_name_of_a_dish_or_a_town_alone_asks_for_nothing_near_it(service: SyriaChatService, name: str, slug: str) -> None:
    """ "كبة حلبية" showed Halabiye, a ruin on the Euphrates."""
    assert _ask(service, name)[1][0] == slug


@pytest.mark.parametrize("question", ["hotel in old Damascus", "فندق بالشام القديمة"])
def test_old_damascus_is_a_place_for_hotels_too(service: SyriaChatService, question: str) -> None:
    lines = [line for line in _ask(service, question)[0].splitlines() if line.startswith("• ")]
    assert lines and all("old city of Damascus" in line or "دمشق القديمة" in line for line in lines)


@pytest.mark.parametrize("question, first", [
    ("restaurants near Bosra theatre", {"dra_bosra_al_sham", "DAR-EC-001"}), ("cafe near the opera house in Damascus", {"dam_abu_rummaneh", "sz_mishwar_34"}),
    ("coffee near Umayyad Mosque", {"DAM-EC-003"}), ("cafe near Saidnaya monastery", {"rdm_saydnaya_maaloula", "RFD-EC-004"}),
])
def test_what_stands_beside_the_restaurant_is_not_the_question(service: SyriaChatService, question: str, first: set) -> None:
    """ "Restaurants near Bosra theatre" listed the festivals, and a café near a monastery listed monasteries."""
    assert _ask(service, question)[1][0] in first


@pytest.mark.parametrize("question", ["في جامع قريب من المطعم؟", "كنيسة قريبة من مقهى النوفرة"])
def test_a_mosque_beside_the_restaurant_stays_a_question_about_a_mosque(service: SyriaChatService, question: str) -> None:
    assert all(s["source_table"] not in ("evening_zones", "culinary_districts") for s in service.reply(question, dialect="damascene")["sources"])


@pytest.mark.parametrize("question", ["مطاعم جرمانا", "Jaramana restaurants", "restaurants in Jaramana", "بجرمانا في مطاعم؟"])
def test_a_town_known_only_from_a_list_of_places_to_eat(service: SyriaChatService, question: str) -> None:
    """ "مطاعم جرمانا" asked for the governorate."""
    assert _ask(service, question)[1][:2] == ["rdm_jaramana", "RFD-EC-005"]


@pytest.mark.parametrize("question, governorate", [
    ("وين نسهر بباب شرقي", "Damascus"), ("وين منسهر بحمص", "Homs"), ("بدنا نسهر الليلة باللاذقية", "Latakia"), ("وين السهر بحلب", "Aleppo"),
    ("where can I get coffee in Aleppo", "Aleppo"), ("Marmarita cafes", "Homs"), ("Shaalan cafes", "Damascus"),
])
def test_an_evening_out_and_a_coffee_show_cafes(service: SyriaChatService, question: str, governorate: str) -> None:
    """They showed sights, camps and hotels."""
    found = service.reply(question, dialect="en" if question.isascii() else "damascene")["sources"]
    assert found[0]["source_table"] in ("evening_zones", "culinary_districts") and found[0]["governorate"] == governorate
