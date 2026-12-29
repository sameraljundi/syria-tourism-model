"""A question about a city lists the hotels of the city first, and says how far away the others are.

"فندق بالحسكة" used to show hotels in Qamishli, 74 km away, and "hotel in Daraa" began with one in Bosra. Both are in the
governorate, but nobody was told that they are not in the city.
"""

from __future__ import annotations

import math
import re
import sqlite3
from typing import Dict, List, Tuple

import pytest

from core.governorates import GOVERNORATE_NAMES
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

FAR_KM = 15.0
MARGIN_KM = 5.0  # this test takes the middle of a city from another table than the answers do

with sqlite3.connect(DEFAULT_DB_PATH) as _conn:
    _conn.row_factory = sqlite3.Row
    HOTELS: Dict[str, sqlite3.Row] = {r["slug"]: r for r in _conn.execute("SELECT * FROM stays_v2")}
    CITIES: Dict[str, Tuple[float, float]] = {r["id"]: (r["lat"], r["lon"]) for r in _conn.execute("SELECT id, lat, lon FROM governorates")}
del CITIES["rif_dimashq"]  # it has no city of its own


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _km(slug: str) -> float:
    """From the middle of the city, on the sphere."""
    hotel = HOTELS[slug]
    (lat, lon), (to_lat, to_lon) = map(math.radians, CITIES[hotel["governorate_id"]]), map(math.radians, (hotel["lat"], hotel["lon"]))
    return 6371 * math.acos(min(1.0, math.sin(lat) * math.sin(to_lat) + math.cos(lat) * math.cos(to_lat) * math.cos(lon - to_lon)))


def _lines(service: SyriaChatService, question: str) -> Tuple[str, List[Tuple[str, str]]]:
    """The reply, and each hotel in it with its line."""
    result = service.reply(question, dialect="en" if question.isascii() else "damascene")
    bullets = [line for line in result["reply"].splitlines() if line.startswith("•")]
    return result["reply"], list(zip([s["slug"] for s in result["sources"]], bullets))


@pytest.mark.parametrize("governorate", list(CITIES))
@pytest.mark.parametrize("question", ["فندق ب{ar}", "وين نام ب{ar}؟", "أوتيل رخيص ب{ar}", "hotel in {en}", "a hotel with breakfast in {en}"])
def test_the_city_comes_first_and_the_distance_of_the_others_is_said(service: SyriaChatService, governorate: str, question: str) -> None:
    arabic, english = GOVERNORATE_NAMES[governorate]
    reply, shown = _lines(service, question.format(ar=arabic, en=english))
    assert shown
    is_far = [_km(slug) > FAR_KM for slug, _ in shown]
    assert is_far == sorted(is_far), "a hotel in the city stands behind one outside"
    if "رخيص" not in question and any(is_far):
        in_the_city = {s for s, h in HOTELS.items() if h["governorate_id"] == governorate and _km(s) < FAR_KM - MARGIN_KM}
        assert in_the_city <= {slug for slug, _ in shown}, "a hotel in the city is missing"
    for (slug, line), far in zip(shown, is_far):
        said = re.search(r"نحو (\d+) كم من مدينة|about (\d+) km from the city of", line)
        assert bool(said) == far, line
        if said:
            assert abs(int(said[1] or said[2]) - _km(slug)) <= MARGIN_KM
    assert ("بخط مستقيم" in reply or "straight line" in reply) == any(is_far)


@pytest.mark.parametrize("question, first", [("فنادق محافظة الحسكة", "stay_v2_hsk_001"), ("فنادق بريف حماة", "stay_v2_hma_001"), ("hotels in Daraa governorate", "stay_v2_dar_001")])
def test_the_whole_governorate_keeps_its_order_but_says_the_distance(service: SyriaChatService, question: str, first: str) -> None:
    _, shown = _lines(service, question)
    assert shown[0][0] == first
    assert all(bool(re.search(r"نحو \d+ كم من مدينة|about \d+ km from the city of", line)) == (_km(slug) > FAR_KM) for slug, line in shown)


@pytest.mark.parametrize("question", ["فنادق بريف دمشق", "hotels in Rif Dimashq"])
def test_rif_dimashq_has_no_city_to_measure_from(service: SyriaChatService, question: str) -> None:
    reply, shown = _lines(service, question)
    assert shown and "كم من" not in reply and "km from" not in reply


@pytest.mark.parametrize("question", ["فندق باللاذقية فخم", "luxury hotel in Latakia"])
def test_a_hotel_whose_place_is_a_guess_gets_no_number(service: SyriaChatService, question: str) -> None:
    line = dict(_lines(service, question)[1])["stay_v3_ltk_002"]
    assert ("خارج مدينة اللاذقية" in line or "outside the city of Latakia" in line) and not re.search(r"\d+ (?:كم|km)", line)


@pytest.mark.parametrize("question, says", [
    ("فندق فخم بحمص", "ليس بين هذه الأماكن ما هو من الفئة الفاخرة في سجلاتي"), ("luxury hotel in Homs", "None of these is in the luxury price class in my records"),
])
def test_no_luxury_hotel_is_something_that_the_records_know(service: SyriaChatService, question: str, says: str) -> None:
    reply, shown = _lines(service, question)
    assert says in reply and {HOTELS[slug]["budget_tier"] for slug, _ in shown}.isdisjoint({"boutique_luxury"})
