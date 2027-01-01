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
from typing import Dict, FrozenSet, Iterable, Iterator, List, NamedTuple, Optional, Set, Tuple

from core.nlu.lexicons import NEIGHBOUR_COUNTRIES
from core.nlu.only_asks import words_left
from core.nlu.regions import find_regions, governorates_of
from core.retrieval.lexicon import split_words
from core.safety import is_reference_only

Key = Tuple[str, ...]

MAX_ROADS_SHOWN = 4
# A chain of corridors much longer than the straight line is a detour, not the road that people take
_LONGEST_DETOUR = 1.5

START_WORDS = {"من", "from"}
END_WORDS = {"الي", "علي", "ع", "نحو", "باتجاه", "صوب", "لعند", "to", "towards", "toward", "and"}
_OR_WORDS = {"او", "ام", "ولا", "or"}  # "to Aleppo or Homs" is a choice, not the way from one to the other
_BETWEEN_WORDS = {"بين", "مابين", "between"}
_ARTICLES = {"al", "el", "the", "as", "ad", "ar"}
_JOINED = ("لل", "ل", "عال", "ع", "بال", "ب")  # "لحلب", "عطرطوس", "بحمص". The letter in front says which end it is

# Words about travelling, on normalized text
TRAVEL_RE = re.compile(
    r"(?<!\w)(?:ال|لل|عال|بال|ل|ب|ع)?(?:مسافه|طريق|طرقات|درب|سفر|بولمان|بولمانات|باص|باصات|حافله|حافلات|سرفيس|سرافيس|ميكرو|ميكروباص|ميكروباصات|تكسي|تاكسي|"
    r"سياره|قطار|مواصلات|كراج|كراجات|كيلو|كيلومتر)(?!\w)"
    r"|(?<!\w)مده (?:ال)?(?:رحله|طريق|سفر\w*)(?!\w)|(?<!\w)how long (?:is|does|will|would)(?!\w).*(?<!\w)(?:trip|journey|ride|way|take)(?!\w)"
    r"|(?<!\w)(?:[ابينتم]{1,3})?(?:روح|سافر|وصل|وصول|انتقل|تنقل)(?:و|وا|ه)?(?!\w)"
    r"|(?<!\w)(?:بعيد|بعيده|بعد(?= (?:\S+ ){1,2}عن )|بتبعد|تبعد|يبعد|ساعه|ساعات|بياخد|بتاخد|تستغرق|"
    r"distance|far|road|route|drive|driving|get|go|going|travel|travelling|traveling|bus|buses|microbus|minibus|servis|coach|pullman|train|taxi|car|roads|"
    r"hours|km|kilometers|kilometres|miles|reach)(?!\w)"
)
# With only one end named, the question must be about the way itself: "بدي روح على حلب" is about Aleppo
ASKS_THE_WAY_RE = re.compile(
    r"(?<!\w)(?:كيف|شلون|قديش|اديش|شقد|كم|مده|طريق|الطريق|مسافه|المسافه|باص|باصات|بولمان|بولمانات|how|far|distance|road|route|bus|buses)(?!\w)"
)
# These do too when the message says nothing else: "سرفيس عحمص", but not "السرفيس عحمص عمل حادث"
_A_RIDE_RE = re.compile(
    r"(?<!\w)(?:ال|لل|عال|بال|ب|ل|و)?(?:باص|باصات|بولمان|بولمانات|سرفيس|سرافيس|ميكرو|ميكروباص|ميكروباصات|حافله|حافلات|تكسي|تاكسي|مواصلات)(?!\w)"
    r"|(?<!\w)(?:bus|buses|microbus|minibus|servis|coach|pullman|taxi|transport|drive)(?!\w)"  # "should I travel to Aleppo?" asks whether to go
)
_TOWNS_NEAR_RE = re.compile(
    r"(?<!\w)(?:cit(?:y|ies)|towns?)(?!\w).*(?<!\w)(?:near|nearby|nearest|close|closest|around|next)(?!\w)|(?<!\w)(?:near|nearby|nearest|closest)(?!\w).*(?<!\w)(?:cit(?:y|ies)|towns?)(?: to| from)?(?!\w)"
    r"|(?<!\w)(?:ال)?(?:مدينه|مدن|بلده|بلدات)(?!\w).*(?<!\w)(?:قريب|قريبه|قرب|جنب|حوالي|حوالين|حول|اقرب)(?!\w)|(?<!\w)(?:اقرب|قريب|قريبه)(?!\w).*(?<!\w)(?:مدينه|مدن|بلده|بلدات)(?!\w)"
)
# "how do I get to Bloudan", "كيف بوصل لبلودان"
_ASKS_THE_WAY_TO_RE = re.compile(
    r"^(?:how (?:(?:do|can|could|should|would) (?:i|we|you|one) |to )(?:best )?(?:(?:get|go|travel|drive|come) to|reach)|(?:(?:what|which) is |whats )?(?:the )?(?:best |easiest |fastest )?way (?:to (?:get|go) )?to|directions to)(?!\w)"
    r"|^(?:كيف|شلون) (?:(?:فيني|فينا|بقدر|منقدر|ممكن|لازم) )?[ابنم]{0,2}(?:روح|وصل|سافر|طلع)(?!\w)|^(?:كيف |شو |وين )?(?:ال)?طريق (?=ال[ىي] |ل)"
)
_ROADS_RE = re.compile(r"(?<!\w)(?:ال|لل|عال|بال|ب|ل|و)?(?:طريق|طرق|طرقات)(?!\w)|(?<!\w)roads?(?!\w)")
_SAYS_NO_MORE = """باص باصات بولمان بولمانات سرفيس سرافيس ميكرو ميكروباص ميكروباصات حافلة حافلات تكسي تاكسي سيارة قطار مواصلات كراج كراجات محطة طريق طرق طرقات درب سفر سفرة مسافة كيلو كيلومتر ساعة ساعات
    اسافر بسافر نسافر منسافر سافر وصل وصول يوصلني بيوصلني بيوصل بتوصل يوصل بيروح بتروح يروح رايح رايحة رايحين اطلع بطلع نطلع طالع بعيد بعيدة بعد بتبعد تبعد يبعد بياخد بتاخد بيطول تستغرق وقت مدة بالسيارة انتقل تنقل
    مدن بلدات بلدة وضع حالة مفتوح مفتوحة سالك سالكة مسكر مسكرة بين لعند صوب نحو باتجاه يومي اليوم بكرا هلق اجرة حجز احجز تذكرة بكم لازم اركب بركب نركب اخد باخد ناخد
    cities towns bus buses microbus minibus servis coach coaches pullman taxi car train transport transportation road roads route routes way drive driving travel travelling traveling trip journey ride distance far long hours hour km kilometers
    kilometres miles take takes get getting reach leave leaves run runs going go from between towards toward than it is if i we my me can does do have need want would state condition conditions open closed today tomorrow now ticket tickets
    book fare cost cheap cheapest fastest quickest fast quick direct daily public by via station garage much many time best"""


_HOW_LONG_THERE_RE = re.compile(r"(?<!\w)مده (?:ال)?(?:رحله|طريق|سفر\w*)(?! (?:ال)?طيار)(?!\w)")  # "مدة رحلة اللاذقية"
# Words about a road that the answer has a note for, or that change nothing
_STATE_OF_THE_ROAD = """امن امنة امان خطر خطير خطيرة حواجز حاجز زحمة تلج ثلج ليل بالليل safe safety danger dangerous risky checkpoint checkpoints traffic snow snowy night paved good bad
    الصبح صباحا المسا مساء الضهر العصر الليلة بعدين باكر morning evening afternoon noon tonight early late without بدون بلا schedule timetable times جدول مواعيد رحلات رحلة طيارة طيران flight flights plane fly airport مطار""".split()
_NOT_A_ROAD_RE = re.compile(r"طريق الحرير|silk road|(?<!\w)(?:\w{0,3}(?:سجن|معتقل)|prison|jail)(?!\w)")  # nobody asks for the way to "سجن صيدنايا" as a traveler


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
    """With only a start it asks where one can go from there."""

    start: Optional[Place]
    end: Optional[Place]
    names_a_start: bool = False  # also when that place is not on any recorded road
    abroad: str = ""  # the country at the other end, one of the values of `NEIGHBOUR_COUNTRIES`
    region: Tuple[Place, ...] = ()  # the cities of "the coast", when that is the other end
    asks_for_towns: bool = False  # "which city is near Homs?"
    may_be_a_line: bool = False  # "سرفيس عالباب" can be the town or a stop in Aleppo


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
    travels = bool(TRAVEL_RE.search(joined))
    network = _load(conn)
    if not network.places:
        return None
    mentions = _mentions(words, network)
    start, end = _ends(mentions)
    if len(mentions) == 1 and START_WORDS.isdisjoint(words) and re.search(r"(?<!\w)مده(?!\w)", joined) and (says_more_than_the_way(text, [mentions[0].place], ("مدة",)) or not _HOW_LONG_THERE_RE.search(joined)):
        return None  # "قديش مدة الرحلة المناسبة لحلب؟" asks how long to stay, and a flight takes another time
    if not (start or end) and len(mentions) == 1 and _HOW_LONG_THERE_RE.search(joined):
        end = mentions[0].place
    if start and end:
        says_both = {m.role for m in mentions} >= {"start", "end"} and "between" not in joined and "بين" not in words
        return RoadQuestion(start, end) if travels or says_both else None
    if len(mentions) == 1 and _TOWNS_NEAR_RE.search(joined) and not says_more_than_the_way(text, [mentions[0].place]):
        return RoadQuestion(mentions[0].place, None, asks_for_towns=True)
    if abroad := country_abroad(words):
        says_both = end and not START_WORDS.isdisjoint(words) and not says_more_than_the_way(text, [end], NEIGHBOUR_COUNTRIES)  # "من الأردن لبصرى"
        return RoadQuestion(start, end, abroad=abroad) if travels or says_both else None
    if len(mentions) < 2 and (region := _region_at_the_other_end(text, words, network, mentions)):
        return region
    if not travels:
        return None
    if re.search(r"(?<!\S)(?:airport|\S{0,3}مطار)(?!\S)", joined):
        return None  # the airport of Damascus is not the city
    if end and ASKS_THE_WAY_RE.search(joined):
        return RoadQuestion(None, end, names_a_start=not START_WORDS.isdisjoint(words))
    if len(mentions) != 1 or says_more_than_the_way(text, [mentions[0].place]):
        return None
    if end and _A_RIDE_RE.search(joined):
        return RoadQuestion(None, end, may_be_a_line=True)
    if start and _A_RIDE_RE.search(joined) or not end and _ROADS_RE.search(joined):  # "bus from Homs", "roads in Homs"
        return RoadQuestion(mentions[0].place, None, may_be_a_line=bool(start))
    return None


def _region_at_the_other_end(text: str, words: List[str], network: _Network, mentions: List["_Mention"]) -> Optional[RoadQuestion]:
    """ "من الشام عالساحل": the roads to Latakia and to Tartus. "Stranded on the road to the coast" asks for no road."""
    joined = " ".join(words)
    regions, named = find_regions(joined)
    if len(regions) != 1 or says_more_than_the_way(text, [m.place for m in mentions], named):
        return None
    if not (ASKS_THE_WAY_RE.search(joined) or _A_RIDE_RE.search(joined) or mentions and not START_WORDS.isdisjoint(words)):
        return None
    cities = tuple(network.places[g] for g in governorates_of(regions) if not is_reference_only(g) and all(m.place.id != g for m in mentions))
    at = min(words.index(w) for w in named)
    is_start = at > 0 and (words[at - 1] in START_WORDS or words[at - 1] in _ARTICLES and words[at - 2 : at - 1] and words[at - 2] in START_WORDS)
    place = mentions[0].place if mentions else None
    return RoadQuestion(None, place, region=cities) if is_start else RoadQuestion(place, None, region=cities)


def governorates_of_the_towns(conn: sqlite3.Connection, text: str) -> List[str]:
    """As-Suwayda for "شو البس عالسويدا"."""
    network = _load(conn)
    return [m.place.governorate_id for m in _mentions(split_words(text), network)] if network.places else []


def says_more_than_the_way(text: str, places: Iterable[Place] = (), also_known: Iterable[str] = ()) -> bool:
    """True for "the bus to Homs crashed", which must not read like an answered question."""
    return bool(words_left(text, [_SAYS_NO_MORE, *also_known, *(w for place in places for key in place.keys for w in key)], asks_only_where=True, knows_places=False))


def asks_for_towns_near(conn: sqlite3.Connection, text: str) -> bool:
    """ "What city is near Homs?" asks for no sights."""
    question = find_road_question(conn, text)
    return question is not None and question.asks_for_towns


def says_something_else_too(conn: sqlite3.Connection, text: str, also_known: Iterable[str] = ()) -> bool:
    """ "Lost on the road from Homs to Tartus": the emergency numbers go with the road."""
    words = split_words(text)
    places = [m.place for m in _mentions(words, _load(conn))]
    return says_more_than_the_way(text, places, (*also_known, *_STATE_OF_THE_ROAD, *NEIGHBOUR_COUNTRIES, *find_regions(" ".join(words))[1]))


def ends_of_the_way(conn: sqlite3.Connection, text: str) -> Tuple[Optional[Place], Optional[Place]]:
    network = _load(conn)
    return _ends(_mentions(split_words(text), network)) if network.places else (None, None)


def one_end_of_the_way(conn: sqlite3.Connection, text: str) -> Optional["_Mention"]:
    """Homs in "from Homs to Jaramana", when the other end is on no road."""
    words, network = split_words(text), _load(conn)
    found = [m for m in _mentions(words, network) if m.role in ("start", "end")] if network.places else []
    both = not START_WORDS.isdisjoint(words) and (not END_WORDS.isdisjoint(words) or any(letters in ("ل", "لل", "ع", "عال") for w in words for letters, _ in without_joined_letters(w)))
    return found[0] if len(found) == 1 and both else None


def name_of_the_other_end(text: str, place: Place) -> List[str]:
    """ "jaramana" of "how do I get from Homs to Jaramana", with `place` for Homs."""
    return words_left(text, [_SAYS_NO_MORE, *(w for key in place.keys for w in key)], asks_only_where=True, knows_places=False)


def name_of_the_goal(text: str) -> List[str]:
    """ "bloudan" of "how do I get to Bloudan?". Nothing when the question also says where the way begins."""
    message = " ".join(split_words(text))
    asks = _ASKS_THE_WAY_TO_RE.search(message)
    if asks is None or not START_WORDS.isdisjoint(message.split()):
        return []
    return words_left(message[asks.end() :], [_SAYS_NO_MORE], asks_only_where=True, knows_places=False)


def towns_near(conn: sqlite3.Connection, place: Place) -> List["RoadAnswer"]:
    """The nearest ones in a straight line, each with its road, or without one when none is on record."""
    others = [p for p in places_with_a_road(conn) if p.id not in (place.id, *_NOT_A_TOWN) and not is_reference_only(p.governorate_id)]
    nearest = [t for i, t in enumerate(sorted(others, key=place.straight_km)[:MAX_ROADS_SHOWN]) if i < 2 or place.straight_km(t) <= _NEAR_KM]
    return sorted((find_way(conn, place, town) or RoadAnswer([place, town], []) for town in nearest), key=lambda w: w.km or place.straight_km(w.stops[-1]))


def places_with_a_road(conn: sqlite3.Connection) -> List[Place]:
    return list(_load(conn).places.values())


def names_two_towns(conn: sqlite3.Connection, text: str) -> bool:
    return all(ends_of_the_way(conn, text))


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
        elif before in START_WORDS:
            role = "start"
        elif letters in ("ل", "لل", "ع", "عال") or before in END_WORDS:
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
        for letters, first in without_joined_letters(span[0]):
            if (key := (first, *span[1:])) in by_key:
                return by_key[key], letters, size
    return None


def without_joined_letters(word: str) -> Iterator[Tuple[str, str]]:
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


def country_abroad(words: List[str]) -> str:
    for word in words:
        for form in (word, *(rest for _, rest in without_joined_letters(word))):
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
        if not self.roads:
            km = round(self.stops[0].straight_km(self.stops[-1]))
            return f"about {km} km in a straight line. I have no record of the road." if is_en else f"نحو {km} كم بخط مستقيم. لا أملك سجلاً للطريق."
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


_BESIDE_KM = 35.0
_NEAR_KM = 80.0
_NOT_A_TOWN = ("krak_des_chevaliers", "bab_al_hawa", "nasib_border")  # the ids of a castle and two crossings


def town_beside(conn: sqlite3.Connection, lat: float, lon: float, *, other_end: Place) -> Optional[Tuple[Place, float]]:
    """Damascus for Jaramana, which has no road on record, and how far it is: the nearest place, or the nearest city when that one has no way to `other_end`. None when it is not much nearer than that."""
    here = other_end._replace(lat=lat, lon=lon)
    farthest = min(_BESIDE_KM, here.straight_km(other_end) / 3)
    near = [p for p in places_with_a_road(conn) if p.id != other_end.id and p.id not in _NOT_A_TOWN and not is_reference_only(p.governorate_id) and here.straight_km(p) <= farthest]
    near.sort(key=here.straight_km)
    nearest = next((p for p in near if (p is near[0] or p.id == p.governorate_id) and find_way(conn, p, other_end)), None)
    return (nearest, here.straight_km(nearest)) if nearest else None


def town_nearest_to(conn: sqlite3.Connection, lat: float, lon: float, governorate_id: str) -> Optional[Tuple[Place, float]]:
    """Al-Zabadani for Bloudan: where the recorded roads lead that end near a place of this governorate, its city if that is not much farther.

    Slinfeh is nearer to Apamea than Hama is, but lies behind the mountains.
    """
    here = ("damascus", "rif_dimashq") if governorate_id == "rif_dimashq" else (governorate_id,)
    near = [(p.straight_km(p._replace(lat=lat, lon=lon)), p) for p in places_with_a_road(conn) if p.governorate_id in here and p.id not in _NOT_A_TOWN]
    near = sorted(((km, p) for km, p in near if km < _NEAR_KM), key=lambda t: t[0])
    km, town = next(((km, p) for km, p in near if p.id == here[0] and km < 2 * near[0][0]), near[0] if near else (0.0, None))
    return (town, km) if town else None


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
    ways = sorted(_ways_to(conn, end), key=lambda w: (w.stops[0].id != "damascus", w.stops[0].id != w.stops[0].governorate_id, w.minutes))
    return ways[:MAX_ROADS_SHOWN]


def _ways_to(conn: sqlite3.Connection, end: Place) -> List[RoadAnswer]:
    network = _load(conn)
    ways = []
    for road in network.roads:
        if end.id in road.ends:
            other = network.places[road.ends[1] if road.ends[0] == end.id else road.ends[0]]
            if not is_reference_only(other.governorate_id):
                ways.append(RoadAnswer([other, end], [road]))
    return ways


# --- where the coaches leave from -----------------------------------------------------------------------------------


def roads_from(conn: sqlite3.Connection, start: Place) -> List[RoadAnswer]:
    return [RoadAnswer(way.stops[::-1], way.roads) for way in roads_to(conn, start)]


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
