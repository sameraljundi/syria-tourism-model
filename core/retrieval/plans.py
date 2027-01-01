"""The travel plans on record (`multi_day_itineraries`), chosen by length and governorate, and the months that they are for."""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from itertools import groupby
from typing import List, NamedTuple, Optional, Sequence, Tuple

from core.governorates import GOVERNORATE_NAMES
from core.retrieval.history import MONTHS_AR, MONTHS_EN
from core.safety import is_reference_only

_BY_NAME = {english: gid for gid, (_, english) in GOVERNORATE_NAMES.items()}


class TravelPlan(NamedTuple):
    slug: str
    name_ar: str
    name_en: str
    days: int
    governorates: Tuple[str, ...]
    months: Tuple[int, ...]
    travelers: Tuple[str, ...]
    stages: Tuple[Tuple[str, int, int], ...]  # governorate, first day, last day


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
        nights = [(_BY_NAME[day["base_city"]], day["day_number"]) for day in json.loads(days)]
        grouped = [(gid, [number for _, number in part]) for gid, part in groupby(nights, key=lambda night: night[0])]
        if not any(map(is_reference_only, through)):
            found.append(TravelPlan(slug, name_ar, name_en, length, through, tuple(json.loads(months)), tuple(json.loads(travelers)), tuple((gid, n[0], n[-1]) for gid, n in grouped)))
    return found
