"""What lies around a city: "what is near Homs?", "شو في حوالين دمشق؟", "day trips from Aleppo".

"Near" and the name of a city say nothing about a record, so a search for these words found a hotel. The distance does.
"""

from __future__ import annotations

import re
import sqlite3
from typing import TYPE_CHECKING, Callable, Collection, Iterable, List, Sequence, Tuple

from core.governorates import GOVERNORATE_NAMES
from core.nlu.only_asks import beside_places, words_left
from core.retrieval.kinds_of_sights import KINDS, NATURE, Sight, is_near_the_ceasefire_line, risk_at, sights_of
from core.retrieval.lexicon import split_words
from core.retrieval.nearness import Spot, is_governorate, names_a_town
from core.safety import is_reference_only

if TYPE_CHECKING:
    from core.retrieval.sqlite_retriever import RetrievedCandidate

_OUT_OF_THE_CITY_KM, _A_DAY_TRIP_KM, _THE_SAME_TOWN_KM, _BESIDE_IT_KM = 5.0, 60.0, 3.0, 3.5

_OUTSIDE = r"(?:[وفبل]?(?:ال)?)?(?:خارج|برا|بره|ضواحي)|outside"
_BESIDE = rf"{_OUTSIDE}|(?:[وفبل]?(?:ال)?)?(?:قريب(?:ه|ين)?|قراب|قرب|جنب|بجانب|حوالين|حوالي|محيط)|near(?:by)?|around|close to|not far"
# "حول" is also "about": "خبرني حول دمشق"
_NEAR = re.compile(
    rf"(?<!\S)(?:{_BESIDE}|(?:في|فيه|يوجد|توجد|موجود(?:ه)?|اماكن|معالم|مناطق|مواقع|سياحيه) حول"
    r"|(?:day |short )?(?:trips?|excursions?|getaways?|tours?) (?:from|out)|(?:مشوار|مشاوير|رحل(?:ه|ات) (?:يوم|يوميه|قصيره)|سيران) من)(?!\S)"
)
_SAYS_OUTSIDE, _SAYS_BESIDE = (re.compile(rf"(?<!\S)(?:{words})(?!\S)") for words in (_OUTSIDE, _BESIDE))
_GOES = re.compile(r"(?<!\S)(?:go|[ابن]?روح)(?!\S)")
# "How do we get out of Homs?" asks for a way, and somebody may have to leave
_ASKS_FOR_THE_WAY = re.compile(r"(?<!\S)(?:كيف|قديش|كم|[بتن]?[اون]?وصل|منوصل|how|when|get|reach|know|about|اعرف|نعرف|خبرني|احكيلي)(?!\S)")
_ALSO_ASKS = (
    "trip trips excursion excursions getaway getaways tour tours day days short one 1 from out of not far outside surroundings thing things interesting attractions sights nearby like do would worth there something anything else",
    "مشوار مشاوير رحلة رحلات سيران يوم يومية يوميه قصيرة واحد خارج برا بره ضواحي محيط حول حوالين قراب من مدينة شغلة شغلات بيستاهل يستاهل زيارتها شوفها",
)
_BETWEEN = frozenset(split_words("من على ل ع of from to the city town centre center مدينة"))
# What a record of an archaeological site says about the ground around it too, and not only about its walls
_DANGERS_OF_THE_GROUND = (
    (re.compile(r"(?<!no active )(?<!low )\buxo\b|ordnance|remnants of war", re.I), "remnants of war", 2),
    (re.compile(r"\bborder(?:land)?\b|disengagement", re.I), "border", 1),
    (re.compile(r"\bsecurity\b|checkpoint|military", re.I), "security", 0),
)


def add_dangers_around(conn: sqlite3.Connection, records: Iterable["RetrievedCandidate"]) -> None:
    """What the walks and sites at each place say, when its own record does not: the border at Kassab, the fire ban at Slenfeh."""
    sights = {s for kind in KINDS.values() for s in sights_of(conn, kind, list(GOVERNORATE_NAMES))}
    around, known = DangersAround(conn, sights), {(s.table, s.slug): s.danger for s in sights if s.danger}
    for record in records:
        if record.lat is not None and record.lon is not None:
            around.add_to(record, record.lat, record.lon)
        record.safety_advisory = known.get((record.source_table, record.slug)) or record.safety_advisory


def asks_what_is_around(conn: sqlite3.Connection, question: str, governorates: Sequence[str]) -> bool:
    """True when a message asks for what is near one city and says nothing else. "Nearby in Homs" is about the city itself, and Palmyra is a town of its own."""
    words = split_words(question)
    text = " ".join(words)
    near = _NEAR.search(text)
    if len(governorates) != 1 or not near or _ASKS_FOR_THE_WAY.search(text) or words_left(question, [w for line in _ALSO_ASKS for w in split_words(line)], asks_only_where=True):
        return False
    after = text[near.end():].split()
    start = next((i for i, word in enumerate(after) if word not in _BETWEEN), len(after))
    name = after[start : start + 3]
    if any(not beside_places(word) and not is_governorate([word]) for word in after):
        return False  # "day trip from Hama to Apamea"
    return bool(name) and name[0][0] != "ب" and any(is_governorate(name[:size]) for size in range(1, len(name) + 1)) and not names_a_town(conn, question)


def may_not_be_a_question(question: str) -> bool:
    """ "Near Homs" can say where somebody is, and "where should we go outside Homs?" can come from somebody who has to leave."""
    text = " ".join(split_words(question))
    return bool(_SAYS_OUTSIDE.search(text) and _GOES.search(text)) or not beside_places(_SAYS_BESIDE.sub(" ", text), _BETWEEN)


_AT_ITS_EDGE_KM = 5.0


def is_a_day_trip(km: float) -> bool:
    return _OUT_OF_THE_CITY_KM <= km <= _A_DAY_TRIP_KM


def is_in_one_of(towns: Iterable[Tuple[float, float]], lat: float, lon: float, *, within_km: float = _THE_SAME_TOWN_KM) -> bool:
    return any(Spot("", "", "", *town).km_to(lat, lon) <= within_km for town in towns)


def sights_around(conn: sqlite3.Connection, city: Spot, governorates: Collection[str]) -> List[Sight]:
    """The best-known first: those in `governorates`, then those of the others. None near the ceasefire line."""
    return _sights(conn, city, governorates, is_a_day_trip)


def sights_in_town(conn: sqlite3.Connection, town: Spot) -> List[Sight]:
    """ "2 days in Palmyra": what is in the town or at its edge."""
    return _sights(conn, town, [town.governorate_id], lambda km: km <= _AT_ITS_EDGE_KM)


def _sights(conn: sqlite3.Connection, city: Spot, governorates: Collection[str], fits: Callable[[float], bool]) -> List[Sight]:
    found = {
        s: (kind.name in NATURE, km)
        for kind in KINDS.values() for s in sights_of(conn, kind, [g for g in GOVERNORATE_NAMES if not is_reference_only(g)])
        if s.lat is not None and s.lon is not None and not is_near_the_ceasefire_line(s.governorate_id, s.lon) and fits(km := city.km_to(s.lat, s.lon))
    }
    return sorted(found, key=lambda s: (s.governorate_id not in governorates, risk_at(s), s.is_imported, found[s][0], () if found[s][0] else s.order[2:], found[s][1]))


class DangersAround:
    """What the walks and the archaeological sites beside a place say of war remnants and borders. The rankings and markets say nothing of them."""

    def __init__(self, conn: sqlite3.Connection, sights: Iterable[Sight]) -> None:
        self._walks = [(s, risk_at(s)) for s in sights if risk_at(s)]
        self._ground = [
            (lat, lon, words, risk)
            for table in ("archaeological_sites", "nature_trails", "activities")
            for lat, lon, said in conn.execute(f"SELECT lat, lon, safety_advisory FROM {table} WHERE lat IS NOT NULL AND lon IS NOT NULL;")
            for asked, words, risk in _DANGERS_OF_THE_GROUND if asked.search(said or "") and (risk or table == "archaeological_sites")
        ]

    def add_to(self, record: "RetrievedCandidate", lat: float, lon: float) -> int:
        """Write them on the record. 2 for war remnants, 1 for a border or a permit, 0 for none."""
        ground = {words: risk for *spot, words, risk in self._ground if is_in_one_of([(spot[0], spot[1])], lat, lon, within_km=_BESIDE_IT_KM)}
        record.site_advisory = ". ".join(words for _, words, _ in _DANGERS_OF_THE_GROUND if words in ground)
        risk = max(ground.values(), default=0)
        danger, of_walks = max(((s.danger, r) for s, r in self._walks if is_in_one_of([(s.lat or 0.0, s.lon or 0.0)], lat, lon)), key=lambda walk: walk[1], default=("", 0))
        if of_walks >= max(risk, 1) and not record.safety_advisory:
            record.safety_advisory = danger
        return max(risk, of_walks)
