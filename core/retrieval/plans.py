"""The travel plans on record (`multi_day_itineraries`), chosen by length and governorate, and the months that they are for."""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter
from itertools import groupby
from typing import Dict, FrozenSet, List, NamedTuple, Optional, Sequence, Tuple

from core.governorates import GOVERNORATE_NAMES
from core.nlu.only_asks import only_asks
from core.nlu.plans import only_asks_for_a_plan, without_plan_words
from core.retrieval.history import MONTHS_AR, MONTHS_EN
from core.retrieval.lexicon import split_words
from core.safety import is_reference_only

_BY_NAME = {english: gid for gid, (_, english) in GOVERNORATE_NAMES.items()}
_SMALL_WORDS = frozenset("the of and to via vs a in al من الى عبر".split())
# "Express Inland Spine" can only be a plan, "Basalt Heritage" can be a question about basalt
_A_ROUTE = frozenset(split_words("spine trail trek survey discovery محور المحور جولة درب مسار عبور اكتشاف"))
_CITIES = frozenset(word for names in GOVERNORATE_NAMES.values() for name in names for word in split_words(name))
_BEFORE_DARK = re.compile(r"before (?:dusk|dark|nightfall|evening)|daylight", re.IGNORECASE)


class PlanDay(NamedTuple):
    number: int
    governorate: str
    parts: Dict[str, List[str]]  # the records to see in the "morning", "afternoon" and "evening", and for "food"
    back_in_daylight: bool  # "Return west to Homs base before nightfall"


class TravelPlan(NamedTuple):
    slug: str
    name_ar: str
    name_en: str
    days: int
    governorates: Tuple[str, ...]
    months: Tuple[int, ...]
    travelers: Tuple[str, ...]
    stages: Tuple[Tuple[str, int, int], ...]  # governorate, first day, last day
    each_day: Tuple[PlanDay, ...]


def plans_for(conn: sqlite3.Connection, governorates: Sequence[str], *, of_a_region: bool = False, days: Optional[int] = None, with_children: bool = False) -> List[TravelPlan]:
    """Those that go to all of `governorates`, or to a part of the region, the nearest first. None leads to where travel is not advised."""
    wanted = set(governorates)
    found = [p for p in _all_plans(conn) if (not wanted.isdisjoint(p.governorates) if of_a_region else wanted <= set(p.governorates))]

    def order(plan: TravelPlan) -> Tuple[int, ...]:
        for_them = with_children and "family_kids" not in plan.travelers
        first_time = not governorates and "first_time_visitor" not in plan.travelers
        # "one week in Latakia" is not about a tour of the country with one day there
        elsewhere = sum(last - first + 1 for gid, first, last in plan.stages if gid not in wanted) if wanted else 0
        no_day_there = bool(wanted) and elsewhere == plan.days
        width = len(plan.governorates) if wanted else -len(plan.governorates)
        return for_them, no_day_there, (abs(plan.days - days) if days else 0) + elsewhere, first_time, width, plan.days

    return sorted(found, key=order)


_WITH_ITS_NAME_KM = 8.0  # "Bloudan and Zabadani" is 3 km from Zabadani


class StopsInTown(NamedTuple):
    plan: TravelPlan
    days: Tuple[int, ...]  # those with a place in the town


def plans_through(conn: sqlite3.Connection, name_ar: str, lat: float, lon: float, *, within_km: float, days: Optional[int] = None) -> List[StopsInTown]:
    """The plans with a stop in a town, such as Palmyra on the third day. Those with most of their days there come first."""
    near = ((slug, name, _km_between(lat, lon, *there)) for slug, name, *there in conn.execute("SELECT slug, name_ar, lat, lon FROM catalog_index WHERE lat IS NOT NULL AND lon IS NOT NULL;"))
    here = {slug for slug, name, km in near if km <= within_km or km <= _WITH_ITS_NAME_KM and name_ar.removeprefix("ال") in name}
    found = [StopsInTown(plan, tuple(day.number for day in plan.each_day if not here.isdisjoint(slug for places in day.parts.values() for slug in places))) for plan in _all_plans(conn)]
    return sorted((f for f in found if f.days), key=lambda f: (f.plan.days - len(f.days), abs(f.plan.days - days) if days else 0))


def _km_between(lat: float, lon: float, other_lat: float, other_lon: float) -> float:
    return math.hypot(other_lat - lat, (other_lon - lon) * math.cos(math.radians((lat + other_lat) / 2))) * 111.2


def plan_called(conn: sqlite3.Connection, words: str) -> Optional[TravelPlan]:
    """The plan of "Express Inland Spine" or "محور دمشق حمص حماة حلب الكلاسيكي". None when the message says more, or when it could be about a place."""
    message = " ".join(split_words(words))
    said, says_plan = _naming_words(message), without_plan_words(message).split() != message.split()
    for plan in _all_plans(conn):
        for name in (plan.name_ar, plan.name_en):
            whole, short, first = (_naming_words(text) for text in (name, name.split("(")[0], name.split(":")[0].split("(")[0]))
            named = said & whole
            if named <= _CITIES or not all(only_asks(w) or only_asks_for_a_plan(w) for w in said - whole):
                continue
            if says_plan and len(named & first) >= 0.8 * len(first) or named in (whole, short) or first <= named and not _A_ROUTE.isdisjoint(first):
                return plan
    return None


def _naming_words(name: str) -> FrozenSet[str]:
    return frozenset(without_plan_words(" ".join(split_words(name))).split()) - _SMALL_WORDS


def months_of(plans: Sequence[TravelPlan]) -> Tuple[int, ...]:
    """The months that at least half of the plans are for."""
    count = Counter(month for plan in plans for month in plan.months)
    return tuple(sorted(month for month, number in count.items() if number * 2 >= len(plans)))


def months_text(months: Sequence[int], *, is_en: bool) -> str:
    """ "March to May and September to November". The winter begins in December."""
    parts: List[List[int]] = []
    for month in sorted(months):
        if parts and month == parts[-1][-1] + 1:
            parts[-1].append(month)
        else:
            parts.append([month])
    if len(parts) > 1 and parts[0][0] == 1 and parts[-1][-1] == 12:
        parts[0] = parts.pop() + parts[0]
    names = MONTHS_EN if is_en else MONTHS_AR
    said = [names[p[0] - 1] if len(p) == 1 else f"{names[p[0] - 1]} {'to' if is_en else 'إلى'} {names[p[-1] - 1]}" for p in parts]
    return (", ".join([*said[:-2], " and ".join(said[-2:])])) if is_en else "، و".join(said)


def stages_text(plan: TravelPlan, *, is_en: bool) -> str:
    """ "Damascus (days 1 to 2), Homs (day 3)"."""
    parts: List[str] = []
    for gid, first, last in plan.stages:
        arabic, english = GOVERNORATE_NAMES[gid]
        if is_en:
            parts.append(f"{english} (day {first})" if first == last else f"{english} (days {first} to {last})")
        else:
            parts.append(f"{arabic} (اليوم {first})" if first == last else f"{arabic} (الأيام {first} إلى {last})")
    return ", ".join(parts) if is_en else "، ".join(parts)


def _all_plans(conn: sqlite3.Connection) -> List[TravelPlan]:
    found: List[TravelPlan] = []
    for slug, name_ar, name_en, length, governorates, months, travelers, days in conn.execute(
        "SELECT slug, title_ar, title_en, duration_days, governorates_json, best_season_months_json, persona_tags_json, days_json FROM multi_day_itineraries ORDER BY id;"
    ):
        through = tuple(_BY_NAME[name] for name in json.loads(governorates))
        each_day = tuple(PlanDay(day["day_number"], _BY_NAME[day["base_city"]], day.get("places", {}), bool(_BEFORE_DARK.search(day["evening_anchor"]))) for day in json.loads(days))
        nights = [(day.governorate, day.number) for day in each_day]
        grouped = [(gid, [number for _, number in part]) for gid, part in groupby(nights, key=lambda night: night[0])]
        if not any(map(is_reference_only, through)):
            found.append(TravelPlan(slug, name_ar, name_en, length, through, tuple(json.loads(months)), tuple(json.loads(travelers)), tuple((gid, n[0], n[-1]) for gid, n in grouped), each_day))
    return found
