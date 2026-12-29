"""The road between two places: which two a question means, and what the records know about it.

Both ends come from `corridor_places`, so a new corridor with its places needs no change here. A road without a
corridor of its own is put together from the shortest chain of corridors, and the answer says so.
"""

from __future__ import annotations

import heapq
import json
import math
import re
import sqlite3
from functools import lru_cache
from typing import Dict, FrozenSet, Iterator, List, NamedTuple, Optional, Set, Tuple

from core.nlu.lexicons import NEIGHBOUR_COUNTRIES
from core.retrieval.lexicon import split_words
from core.safety import is_reference_only

Key = Tuple[str, ...]

MAX_ROADS_SHOWN = 4
# A chain of corridors much longer than the straight line is a detour, not the road that people take
_LONGEST_DETOUR = 1.5

_START_WORDS = {"من", "from"}
_END_WORDS = {"الي", "علي", "ع", "نحو", "باتجاه", "صوب", "لعند", "to", "towards", "toward", "and"}
_OR_WORDS = {"او", "ام", "ولا", "or"}  # "to Aleppo or Homs" is a choice, not the way from one to the other
_BETWEEN_WORDS = {"بين", "مابين", "between"}
_ARTICLES = {"al", "el", "the", "as", "ad", "ar"}
_JOINED = ("لل", "ل", "عال", "ع", "بال", "ب")  # "لحلب", "عطرطوس", "بحمص". The letter in front says which end it is

# Words about travelling, on normalized text
_TRAVEL_RE = re.compile(
    r"(?<!\w)(?:ال|لل|عال|بال|ل|ب|ع)?(?:مسافه|طريق|طرقات|درب|سفر|بولمان|بولمانات|باص|باصات|حافله|حافلات|سرفيس|سرافيس|ميكرو|تكسي|تاكسي|"
    r"سياره|قطار|مواصلات|كراج|كراجات|كيلو|كيلومتر)(?!\w)"
    r"|(?<!\w)(?:[ابينتم]{1,3})?(?:روح|سافر|وصل|وصول|انتقل|تنقل)(?:و|وا|ه)?(?!\w)"
    r"|(?<!\w)(?:بعيد|بعيده|بعد(?= (?:\S+ ){1,2}عن )|بتبعد|تبعد|يبعد|ساعه|ساعات|بياخد|بتاخد|تستغرق|"
    r"distance|far|road|route|drive|driving|get|go|going|travel|travelling|traveling|bus|buses|coach|pullman|train|taxi|car|"
    r"hours|km|kilometers|kilometres|miles|reach)(?!\w)"
)
# With only one end named, the question must be about the way itself: "بدي روح على حلب" is about Aleppo
_ASKS_THE_WAY_RE = re.compile(
    r"(?<!\w)(?:كيف|شلون|قديش|اديش|شقد|كم|طريق|الطريق|مسافه|المسافه|باص|باصات|بولمان|بولمانات|how|far|distance|road|route|bus|buses)(?!\w)"
)


_NOT_A_ROAD_RE = re.compile(r"طريق الحرير|silk road")


class Place(NamedTuple):
    id: str
    name_ar: str
    name_en: str
    governorate_id: str
    lat: float
    lon: float
    keys: FrozenSet[Key]

    def name(self, is_en: bool) -> str:
        return self.name_en if is_en else self.name_ar

    def straight_km(self, other: "Place") -> float:
        north = (other.lat - self.lat) * 111.2
        east = (other.lon - self.lon) * 111.2 * math.cos(math.radians((self.lat + other.lat) / 2))
        return math.hypot(north, east)


class Road(NamedTuple):
    """One corridor, as recorded. It can be driven both ways."""

    slug: str
    ends: Tuple[str, str]
    km: float
    minutes: int
    season: str


class RoadQuestion(NamedTuple):
    start: Optional[Place]
    end: Optional[Place]
    names_a_start: bool = False  # also when that place is not on any recorded road
    abroad: str = ""  # the country at the other end, one of the values of `NEIGHBOUR_COUNTRIES`


class _Network(NamedTuple):
    places: Dict[str, Place]
    roads: Tuple[Road, ...]

    @property
    def longest_key(self) -> int:
        return max(len(k) for p in self.places.values() for k in p.keys)


class _Mention(NamedTuple):
    place: Place
    role: str  # "start", "end" or ""


def _load(conn: sqlite3.Connection) -> _Network:
    path = str(conn.execute("PRAGMA database_list;").fetchone()[2])
    version = conn.execute("PRAGMA schema_version;").fetchone()[0]
    return _load_once(path, version)


@lru_cache(maxsize=4)
def _load_once(path: str, _version: int) -> _Network:
    conn = sqlite3.connect(path)
    try:
        ids: Dict[str, str] = {}
        places: Dict[str, Place] = {}
        for name, pid, ar, en, gid, lat, lon, others in conn.execute(
            "SELECT name, place_id, name_ar, name_en, governorate_id, lat, lon, other_names_json FROM corridor_places;"
        ):
            ids[name] = pid
            keys = frozenset(k for n in (ar, en, *json.loads(others or "[]")) for k in _keys(n))
            places[pid] = Place(pid, ar, en, gid, lat, lon, keys)
        roads = tuple(
            Road(slug, (ids[a], ids[b]), float(km), int(minutes), season or "")
            for slug, a, b, km, minutes, season in conn.execute(
                "SELECT slug, origin, destination, distance_km, drive_min_typical, road_seasonality FROM inter_city_corridors;"
            )
        )
    except sqlite3.OperationalError:  # a pack from before the places had their names
        return _Network({}, ())
    finally:
        conn.close()
    return _Network(places, roads)


def _keys(name: str) -> List[Key]:
    """The words of a name, with and without "al". A short rest is no name: "bab" alone is not the town of Al-Bab."""
    words = split_words(name)
    bare = tuple(w for w in words if w not in _ARTICLES)
    return [tuple(words), bare] if len(bare) > 1 or len(bare[0]) > 3 else [tuple(words)]


# --- the question ---------------------------------------------------------------------------------------------------


def find_road_question(conn: sqlite3.Connection, text: str) -> Optional[RoadQuestion]:
    """The two ends of the road that the traveler asks about, or None when the message is about something else."""
    words = split_words(text)
    joined = " ".join(words)
    if _NOT_A_ROAD_RE.search(joined):
        return None
    travels = bool(_TRAVEL_RE.search(joined))
    network = _load(conn)
    if not network.places:
        return None
    mentions = _mentions(words, network)
    start, end = _ends(mentions)
    if start and end:
        says_both = {m.role for m in mentions} >= {"start", "end"} and "between" not in joined and "بين" not in words
        return RoadQuestion(start, end) if travels or says_both else None
    if not travels:
        return None
    only = start or end
    abroad = _country_abroad(words)
    if abroad:
        return RoadQuestion(only, None, abroad=abroad)
    if end and _ASKS_THE_WAY_RE.search(joined):
        return RoadQuestion(None, end, names_a_start=not _START_WORDS.isdisjoint(words))
    return None


def _mentions(words: List[str], network: _Network) -> List[_Mention]:
    """Each place in the text, with the end of the road that the word or letter in front of it says."""
    found: List[_Mention] = []
    by_key = {key: p for p in network.places.values() for key in p.keys}
    is_between = False
    before = ""
    i = 0
    while i < len(words):
        word = words[i]
        is_between = is_between or word in _BETWEEN_WORDS
        hit = _place_at(words, i, by_key, network.longest_key)
        if hit is None:
            before = before if word in _ARTICLES else word
            i += 1
            continue
        place, letters, size = hit
        role = ""
        if before in _OR_WORDS:
            role = "or"
        elif before in _START_WORDS:
            role = "start"
        elif letters in ("ل", "لل", "ع", "عال") or before in _END_WORDS:
            role = "end"
        elif letters in ("ب", "بال"):
            role = "inside"
        if is_between and not role:
            role = "end" if found else "start"
        if all(m.place.id != place.id for m in found):
            found.append(_Mention(place, role))
        before = ""
        i += size
    return found


def _place_at(words: List[str], i: int, by_key: Dict[Key, Place], longest: int) -> Optional[Tuple[Place, str, int]]:
    """The place that begins at word `i`, the letters joined to it, and how many words it takes."""
    for size in range(min(longest, len(words) - i), 0, -1):
        span = tuple(words[i : i + size])
        if span in by_key:
            return by_key[span], "", size
        for letters, first in _splits(span[0]):
            if (key := (first, *span[1:])) in by_key:
                return by_key[key], letters, size
    return None


def _splits(word: str) -> Iterator[Tuple[str, str]]:
    """The word without the letters that can be joined to its front: "وبانياس" is "و" and "بانياس", or "وب" and "انياس"."""
    for whole in (word, word[1:]) if word.startswith("و") else (word,):
        if whole != word:
            yield "", whole
        for letters in _JOINED:
            if whole.startswith(letters) and len(whole) - len(letters) >= 2:
                rest = whole[len(letters) :]
                yield letters, f"ال{rest}" if len(letters) > 1 else rest


def _ends(mentions: List[_Mention]) -> Tuple[Optional[Place], Optional[Place]]:
    start = next((m.place for m in mentions if m.role == "start"), None)
    end = next((m.place for m in mentions if m.role == "end" and m.place != start), None)
    unsaid = [m.place for m in mentions if not m.role]
    if start is None and end is not None:
        # "كيف بروح على تدمر وأنا بحمص"
        start = next((m.place for m in mentions if m.role not in ("end", "or") and m.place != end), None)
    elif end is None and start is not None and unsaid:
        end = unsaid[0]
    elif start is None and end is None and len(unsaid) >= 2:
        start, end = unsaid[:2]
    return start, end


def _country_abroad(words: List[str]) -> str:
    for word in words:
        for form in (word, *(rest for _, rest in _splits(word))):
            if form in NEIGHBOUR_COUNTRIES:
                return NEIGHBOUR_COUNTRIES[form]
    return ""


# --- what the records know ------------------------------------------------------------------------------------------


class RoadAnswer(NamedTuple):
    """The way from one place to another: one corridor, or several one after the other."""

    stops: List[Place]
    roads: List[Road]

    @property
    def km(self) -> float:
        return sum(r.km for r in self.roads)

    @property
    def minutes(self) -> int:
        return sum(r.minutes for r in self.roads)

    @property
    def governorates(self) -> List[str]:
        return list(dict.fromkeys(p.governorate_id for p in self.stops))

    def name(self, is_en: bool) -> str:
        first, last = self.stops[0].name(is_en), self.stops[-1].name(is_en)
        return f"{first} → {last}" if is_en else f"من {first} إلى {last}"

    def text(self, is_en: bool) -> str:
        parts = [distance_and_time(self.km, self.minutes, is_en=is_en)]
        if len(self.roads) > 1:
            legs = [
                f"{a.name(is_en)} {'to' if is_en else 'إلى'} {b.name(is_en)} {round(r.km)} {'km' if is_en else 'كم'}"
                for a, b, r in zip(self.stops, self.stops[1:], self.roads)
            ]
            if is_en:
                parts.append(f"I have no record of a direct road, so I added up: {', '.join(legs)}. A shorter road may exist.")
            else:
                parts.append(f"لا أملك سجلاً لطريق مباشر، فجمعت: {'، '.join(legs)}. قد يوجد طريق أقصر.")
        seasons = {r.season for r in self.roads}
        parts += [(en if is_en else ar) for season, (ar, en) in _SEASON_NOTES.items() if season in seasons]
        return " ".join(parts)


_SEASON_NOTES = {
    "winter_snow_risk": ("قد يتأثر الطريق بالثلج شتاءً.", "Snow can affect this road in winter."),
    "desert_heat_risk": ("قد يكون الحرّ شديداً صيفاً، فخذ معك ماءً كافياً.", "Summer heat can be severe, so carry enough water."),
}


def distance_and_time(km: float, minutes: int, *, is_en: bool = False) -> str:
    if is_en:
        return f"about {round(km)} km, about {_duration_en(minutes)} by car."
    return f"نحو {round(km)} كم، ونحو {_duration_ar(minutes)} بالسيارة."


def _duration_en(minutes: int) -> str:
    hours, rest = divmod(round(minutes / 5) * 5, 60)
    return " ".join(filter(None, (f"{hours} h" if hours else "", f"{rest} min" if rest else "")))


def _duration_ar(minutes: int) -> str:
    hours, rest = divmod(round(minutes / 5) * 5, 60)
    in_hours = {0: "", 1: "ساعة", 2: "ساعتين"}.get(hours) if hours < 3 else f"{hours} {'ساعات' if hours <= 10 else 'ساعة'}"
    in_minutes = f"{rest} {'دقائق' if rest <= 10 else 'دقيقة'}" if rest else ""
    return " و".join(filter(None, (in_hours, in_minutes)))


def find_way(conn: sqlite3.Connection, start: Place, end: Place) -> Optional[RoadAnswer]:
    """The recorded corridor between the two, or else the quickest chain of corridors. None if that is a detour.

    A chain never crosses an area that the guide does not send anyone to, unless the question names that area.
    """
    network = _load(conn)
    direct = next((r for r in network.roads if set(r.ends) == {start.id, end.id}), None)
    if direct:
        return RoadAnswer([start, end], [direct])
    queue: List[Tuple[int, str, Tuple[str, ...], Tuple[Road, ...]]] = [(0, start.id, (start.id,), ())]
    done: Set[str] = set()
    while queue:
        minutes, here, stops, roads = heapq.heappop(queue)
        if here == end.id:
            way = RoadAnswer([network.places[s] for s in stops], list(roads))
            return way if way.km <= _LONGEST_DETOUR * start.straight_km(end) else None
        if here in done:
            continue
        done.add(here)
        for road in network.roads:
            if here not in road.ends:
                continue
            there = road.ends[1] if road.ends[0] == here else road.ends[0]
            if there in done or (there != end.id and is_reference_only(network.places[there].governorate_id)):
                continue
            heapq.heappush(queue, (minutes + road.minutes, there, (*stops, there), (*roads, road)))
    return None


def roads_to(conn: sqlite3.Connection, end: Place) -> List[RoadAnswer]:
    """The recorded roads that lead to a place, those from Damascus and the big cities first."""
    network = _load(conn)
    ways = []
    for road in network.roads:
        if end.id in road.ends:
            other = network.places[road.ends[1] if road.ends[0] == end.id else road.ends[0]]
            if not is_reference_only(other.governorate_id):
                ways.append(RoadAnswer([other, end], [road]))
    ways.sort(key=lambda w: (w.stops[0].id != "damascus", w.stops[0].id != w.stops[0].governorate_id, w.minutes))
    return ways[:MAX_ROADS_SHOWN]


# --- where the coaches leave from -----------------------------------------------------------------------------------


def departure_terminals(conn: sqlite3.Connection, way: RoadAnswer) -> List[Dict[str, str]]:
    """Bus stations at the start that serve the first corridor, best known first. None for areas nobody is sent to."""
    if any(is_reference_only(g) for g in way.governorates):
        return []
    start, network = way.stops[0], _load(conn)
    rows = conn.execute(
        "SELECT slug, governorate_id, name_ar, name_en, terminal_type, corridors_served_json FROM pullman_terminals "
        "WHERE governorate_id = ? AND terminal_type != 'border_transit_hub' ORDER BY terminal_type != 'pullman_intercity', id;",
        (start.governorate_id,),
    ).fetchall()
    here = [
        dict(r) for r in rows
        if way.roads[0].slug in json.loads(r["corridors_served_json"] or "[]") and _town_of(r["name_ar"], start.governorate_id, network) == start.id
    ]
    coaches = [r for r in here if r["terminal_type"] == "pullman_intercity"]
    # "كراج درعا والسويداء" in Damascus is the one to know for Daraa
    named_for_it = [r for r in here if r not in coaches and way.stops[1].name_ar in r["name_ar"]]
    return ([*coaches, *named_for_it] or here)[:2]


def _town_of(terminal_ar: str, governorate_id: str, network: _Network) -> str:
    """The town a station belongs to: the one in its name if that lies in the same governorate, or else the capital."""
    name = re.sub(r"\(.*?\)", " ", terminal_ar)
    towns = [m.place for m in _mentions(split_words(name), network)]
    return next((t.id for t in towns if t.governorate_id == governorate_id), governorate_id)


def border_terminals(conn: sqlite3.Connection, country: str) -> List[Dict[str, str]]:
    """The recorded crossings on the way to a country."""
    word = {"lebanon": "لبنان", "jordan": "الأردن", "iraq": "العراق", "turkey": "تركيا"}[country]
    rows = conn.execute(
        "SELECT slug, governorate_id, name_ar, name_en, terminal_type, contextual_header_ar FROM pullman_terminals "
        "WHERE terminal_type = 'border_transit_hub' ORDER BY id;"
    ).fetchall()
    return [dict(r) for r in rows if word in r["contextual_header_ar"]]
