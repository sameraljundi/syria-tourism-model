"""A question about a city lists sights of the whole governorate, so the answer says how far each one is from the city.

"شو بشوف بحمص بيوم؟" began with Krak des Chevaliers and Palmyra, 38 and 144 km away, and did not say so.
"""

from __future__ import annotations

import math
import re
import sqlite3
from contextlib import closing
from typing import Dict, List, Optional, Tuple

import pytest

from core.governorates import GOVERNORATE_NAMES
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

FAR_KM = 15.0
MARGIN_KM = 5.0  # this test takes the middle of a city from another table than the answers do
SAID = re.compile(r"، نحو (\d+) كم من مدينة|, about (\d+) km from [\w' -]+ city")

with closing(sqlite3.connect(DEFAULT_DB_PATH)) as _conn:
    CITIES: Dict[str, Tuple[float, float]] = {g: (lat, lon) for g, lat, lon in _conn.execute("SELECT id, lat, lon FROM governorates")}
CITIES["rif_dimashq"] = CITIES["damascus"]
Shown = List[Tuple[dict, str]]


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str) -> Tuple[str, Shown]:
    """The reply, and each record in it with its line."""
    result = service.reply(question, dialect="en" if question.isascii() else "damascene")
    return result["reply"], list(zip(result["sources"], [line for line in result["reply"].splitlines() if line.startswith("•")]))


def _km(source: dict, governorate: str) -> Optional[float]:
    """From the middle of the city, on the sphere."""
    if source["lat"] is None:
        return None
    (lat, lon), (to_lat, to_lon) = map(math.radians, CITIES[governorate]), map(math.radians, (source["lat"], source["lon"]))
    return 6371 * math.acos(min(1.0, math.sin(lat) * math.sin(to_lat) + math.cos(lat) * math.cos(to_lat) * math.cos(lon - to_lon)))


def _said_km(line: str) -> Optional[int]:
    found = SAID.search(line)
    return int(found[1] or found[2]) if found else None


@pytest.mark.parametrize("governorate", list(GOVERNORATE_NAMES))
@pytest.mark.parametrize("question", ["شو بشوف ب{ar}؟", "معالم {ar}", "things to do in {en}", "castles in {en}", "كنائس {ar}", "museums in {en}", "وين منسهر ب{ar}؟", "hiking in {en}"])
def test_what_is_outside_the_city_says_how_far(service: SyriaChatService, governorate: str, question: str) -> None:
    arabic, english = GOVERNORATE_NAMES[governorate]
    reply, shown = _ask(service, question.format(ar=arabic, en=english))
    for source, line in shown:
        km, said = _km(source, governorate), _said_km(line)
        if source["governorate"] != english or km is None:
            continue
        assert said is not None or km < FAR_KM + MARGIN_KM, line
        assert said is None or (km > FAR_KM - MARGIN_KM and abs(said - km) <= MARGIN_KM), line
    assert ("بخط مستقيم" in reply or "straight line" in reply) == any(_said_km(line) for _, line in shown)


@pytest.mark.parametrize("question", [
    "شو بشوف بحمص بيوم؟", "what can I see in Homs in one day?", "شو بشوف بحمص بنص يوم", "عندي 3 ساعات بحمص، شو بشوف؟", "I have a few hours in Homs, what should I see?",
    "معالم حماة بيوم واحد", "sights in Hama in a day",
])
def test_with_only_one_day_the_city_comes_first(service: SyriaChatService, question: str) -> None:
    _, shown = _ask(service, question)
    is_far = [_said_km(line) is not None for _, line in shown]
    assert shown and not is_far[0] and is_far == sorted(is_far)


@pytest.mark.parametrize("question", ["شو بشوف بحمص؟", "things to do in Homs"])
def test_without_a_limit_the_best_known_sights_stay_first(service: SyriaChatService, question: str) -> None:
    _, shown = _ask(service, question)
    assert [_said_km(line) for _, line in shown][:2] == [38, 144]


@pytest.mark.parametrize("question", ["تدمر", "متحف تدمر", "what to see around Palmyra", "قلعة الحصن", "شو في بمعلولا؟"])
def test_a_question_about_one_place_is_not_about_the_city(service: SyriaChatService, question: str) -> None:
    reply, shown = _ask(service, question)
    assert shown and not SAID.search(reply)


@pytest.mark.parametrize("question", ["شو بشوف بدرعا؟", "things to do in Daraa"])
def test_bosra_is_one_sight_and_not_three(service: SyriaChatService, question: str) -> None:
    """The theatre, the citadel and the old town of Bosra took three of the four lines."""
    _, shown = _ask(service, question)
    assert len(shown) == 4 and sum(bool(re.search("بصرى|Bosra", line.split(":")[0])) for _, line in shown) == 1


def test_a_sight_without_a_position_is_where_its_town_is(service: SyriaChatService) -> None:
    """The record of the market of Qamishli has no position, but the town in its name has one."""
    _, shown = _ask(service, "شو بشوف بالحسكة؟")
    assert [_said_km(line) for _, line in shown if "سوق القامشلي" in line] == [75]


@pytest.mark.parametrize("question", ["بدي اتمشى بطرطوس ساعتين", "What makes Homs special?"])
def test_the_list_shown_when_nothing_matches_says_it_too(service: SyriaChatService, question: str) -> None:
    reply, shown = _ask(service, question)
    assert "لم أجد سجلاً" in reply or "I found no record" in reply
    assert any(_said_km(line) for _, line in shown) and ("بخط مستقيم" in reply or "straight line" in reply)
