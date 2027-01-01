"""Which places to eat, drink coffee or spend the evening are near a town, quarter, sight or hotel: "مطعم بتدمر".

Districts and evening places have a position of their own. A ranked restaurant has only the name of its quarter. It counts
as standing in the middle of that quarter, and the answer names the quarter instead of a distance.
"""

from __future__ import annotations

import re
import sqlite3
from functools import lru_cache
from typing import TYPE_CHECKING, Dict, List, Optional, Sequence, Tuple

from core.ingress.latin_letters import sounds_like
from core.retrieval.lexicon import index_for, split_words
from core.retrieval.nearness import IN_THE_PLACE_KM, Spot, all_towns_and_areas, is_called_after, is_outside_the_city
from core.safety import is_reference_only

if TYPE_CHECKING:
    from core.retrieval.sqlite_retriever import RetrievedCandidate

IN_THE_QUARTER_KM = 1.2
# Farther than this, the next governorate is no help: from Kassab to Salqin the straight line crosses Turkey
_NEXT_GOVERNORATE_KM = 25.0
_CAFE_RE = re.compile(r"مقاه|مقه[ىي]|قهوة|\bcaf[eé]|coffee", re.I)
_FOOD_RE = re.compile(rf"{_CAFE_RE.pattern}|مطعم|مطاعم|حلويات|restaurant", re.I)
_NOT_THE_NAME = set(split_words("al street st ave avenue square sahat شارع ساحة حي"))


_FOOD_RECORDS = (
    "SELECT name_ar, 'places' AS source, slug FROM places WHERE category LIKE '%food%' UNION ALL SELECT name_ar, 'evening_zones', slug FROM evening_zones"
)


def is_food_record(conn: sqlite3.Connection, table: str, slug: str) -> bool:
    """True for a restaurant, a cuisine and a café street, not for a quarter where one can eat."""
    return conn.execute(f"SELECT 1 FROM ({_FOOD_RECORDS}) WHERE source = ? AND slug = ?;", (table, slug)).fetchone() is not None


def is_name_of_food(conn: sqlite3.Connection, name_ar: str) -> bool:
    return conn.execute(f"SELECT 1 FROM ({_FOOD_RECORDS}) WHERE name_ar = ?;", (name_ar,)).fetchone() is not None


def for_this(intent: str, evening: List[RetrievedCandidate], food: List[RetrievedCandidate]) -> List[RetrievedCandidate]:
    """A walk by the sea is no place to eat, unless its record speaks of cafés. An evening out can begin in any café."""
    if intent == "dining_discovery":
        return [*food, *_that_speak_of(_FOOD_RE, evening)]
    return [*(evening if intent == "evening_culture" else _that_speak_of(_CAFE_RE, evening)), *_that_speak_of(_CAFE_RE, food)]


def _that_speak_of(what: re.Pattern[str], records: List[RetrievedCandidate]) -> List[RetrievedCandidate]:
    return [r for r in records if what.search(f"{r.name_ar} {r.summary_ar} {r.name_en}")]


def nearest_places(
    conn: sqlite3.Connection, spot: Spot, records: List[RetrievedCandidate], food_categories: Sequence[str]
) -> List[Tuple[float, RetrievedCandidate]]:
    """Those in the town or quarter, or else the nearest ones to a town. None for a quarter without one: its city is around it."""
    found = []
    for record in records:
        if record.governorate_id != spot.governorate_id and is_reference_only(record.governorate_id):
            continue
        if record.governorate_id == spot.governorate_id and is_called_after(spot, record.name_ar):  # many towns have a "السوق القديم"
            found.append((0.0, record))
        elif record.lat is not None and record.lon is not None:
            km = spot.km_to(record.lat, record.lon)
            if record.governorate_id == spot.governorate_id or km <= _NEXT_GOVERNORATE_KM:
                found.append((km, record))
    is_town = is_outside_the_city(conn, spot)
    there = [f for f in found if f[0] <= (IN_THE_PLACE_KM if is_town else IN_THE_QUARTER_KM)]
    there.sort(key=lambda f: (-len(set(f[1].matched_subject_tokens) & set(food_categories)), f[0]))
    if there or not is_town or not found:
        return there
    found.sort(key=lambda f: f[0])
    return [f for f in found if f[0] <= found[0][0] + IN_THE_PLACE_KM]


def quarter_of(conn: sqlite3.Connection, governorate: str, neighborhood: Optional[str]) -> Optional[Spot]:
    """The middle of "Al-Shaalan / Al-Salhiya", the way the lists write where a restaurant is."""
    return next(iter(index_for(conn, _quarters_in_the_lists).get((governorate, neighborhood or ""), ())), None)


@lru_cache(maxsize=4)
def _quarters_in_the_lists(db_file: str, _mtime: float) -> Dict[Tuple[str, ...], List[Spot]]:
    with sqlite3.connect(db_file) as conn:
        written = conn.execute("SELECT DISTINCT governorate_id, neighborhood FROM evidence_rankings WHERE category_derived = 'food_taste';").fetchall()
        known = all_towns_and_areas(conn)
    quarters = [(spot, [w for w in split_words(spot.name_ar) if w not in _NOT_THE_NAME]) for spot in known]
    found: Dict[Tuple[str, ...], List[Spot]] = {}
    for governorate, neighborhood in written:
        for part in re.split(r"[/,(+]", neighborhood or ""):
            words = [w for w in split_words(part) if w not in _NOT_THE_NAME]
            same = [s for s, name in quarters if s.governorate_id == governorate and _sound_the_same(words, name)]
            if same:
                found[(governorate, neighborhood)] = same[:1]
                break
    return found


def _sound_the_same(latin: List[str], arabic: List[str]) -> bool:
    """ "Al-Jamiliya" and "الجميلية", but not "opposite Arwad port" and "أرواد"."""
    return bool(latin) and len(latin) == len(arabic) and all(sounds_like(a, b) for a, b in zip(latin, arabic))
