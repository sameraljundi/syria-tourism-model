"""Where a hotel should be: the town, quarter or sight that a question names, and the places to stay nearest to it.

"فندق بتدمر" is about Palmyra, not about the city of Homs 143 km away, although both are in one governorate. The names
come from the records: towns on recorded roads, the areas that hotels give as their own, and every sight with a position.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from functools import lru_cache
from typing import Any, Dict, Iterable, Iterator, List, NamedTuple, Optional, Sequence, Set, Tuple

from core.governorates import GOVERNORATE_NAMES
from core.ingress.latin_letters import sounds_like
from core.nlu.lexicons import GOVERNORATE_NICKNAMES, NEIGHBORHOOD_MAP, PLACE_KINDS, PLACE_NOUNS, TOKEN_GOVERNORATE_ALIASES
from core.nlu.quarters import EVERYDAY_WORDS, Quarter, find_quarters
from core.retrieval.lexicon import BRACKETS_RE, GENERIC_WORDS, GOVERNORATE_KEYS, LexiconMatch, governorates_called, index_for, match_verified_places, split_words, unjoined_forms
from core.retrieval.names import Key, NamedRecord, find_shared_word, find_sights, said_governorates, stems, words_key
from core.safety import is_reference_only
from search_geo.arabic_normalizer import normalize_arabic

# A hotel farther away than this is not in the place, and the answer says so
IN_THE_PLACE_KM = 8.0
# The city of Homs is no answer to "in Palmyra", which has hotels of its own
_FARTHER_THAN_THE_NEAREST_KM = 25.0
_MAX_NAME_WORDS = 5
_MAX_OTHER_TOWNS = 2

_AREA_RE = (re.compile(r"محافظة [^(]*\((.*?)\) (?:مخصص|بسوريا|في سوريا)"), re.compile(r"Governorate \((.*?)\), Syria"))
# "قرب متحف تدمر" says what is beside the hotel, not where it is
_BESIDE_RE = re.compile(r"(?:قرب|مقابل|بجوار|حول|شرق|شمال|أطراف|near|next to|opposite|adjacent|east of|outskirts|valley below|northern|eastern|western)\b", re.I)
_ONLY_A_REGION_RE = re.compile(r"(?:محافظة|ريف|مرتفعات|جبال|ساحل) [^،/]*")
_WHOLE_CITY = set(split_words(
    "وسط مركز مدينة المدينة محافظة ريف ساحل الواجهة البحرية الشاطئ الجنوبي الطريق العام الشرقي جبال مرتفعات قرية الفرات ضفة "
    "central city center governorate countryside area coast seafront southern beach main road mountains mountain highlands village rural euphrates bank"
))
# Every old town has its old city, and every town on the coast its corniche
_IN_MANY_TOWNS = {words_key(split_words(n)) for n in ("Old City", "الكورنيش", "شارع الكورنيش", "الكورنيش البحري", "Corniche Street", "Maritime Corniche")}
_SQUARES = set(split_words("ساحة حي منطقة خليج دوار"))
_STREET, _QUARTER = split_words("شارع حي")
_KINDS_OF_PLACES = {w for kind in PLACE_KINDS - PLACE_NOUNS for w in split_words(kind)}
_BEFORE_A_PLACE = set(split_words("في قرب جنب بجانب مقابل حي منطقة شارع حوالي in at near around by")) | _KINDS_OF_PLACES
_KNOWN_NAMES = {split_words(name)[0]: name for name in TOKEN_GOVERNORATE_ALIASES if len(split_words(name)) == 1}
_NICKNAMES = {split_words(name)[0].removeprefix("ال") for name in GOVERNORATE_NICKNAMES}
_NICKNAMES |= {split_words(en)[-1] for _, en in GOVERNORATE_NAMES.values() if en.startswith(("Al-", "As-"))}  # "Hasakah"
# What stands before a place on the way: "hotel in Homs before I go to Palmyra", "فندق بحمص بعد زيارة تدمر"
_ANOTHER_STOP = set(split_words(
    "على الى ع من قبل بعد زيارة زور ازور نزور روح رايح رايحين to from before after visit visiting visited toward towards leaving"
))
_NEARNESS = set(split_words("قريب قريبة قراب اقرب قرب بعيد دقيقة دقائق كم متر next close near walk walking minutes km away far distance"))
_NEAR_WORDS = set(split_words("قريب قريبة قراب اقرب قرب جنب بجانب حد مقابل near close next beside opposite"))
_BESIDE_THE_NAME = set(split_words("من على ل to the of a is في"))
_NOT_A_PLACE = set(split_words("me us here by with for and in or that which under from please هون علي عليي علينا مني مننا و ورخيص رخيص"))
_IN_A_PLACE = set(split_words("في حي منطقة ضاحية بلدة مدينة قرية جنب قرب من in at near around district quarter town city of"))
_KINDS_OF_LAND = set(split_words("جبل وادي نهر بحيرة قلعة جامع كنيسة دير جامعة مطار جسر mount mountain jabal wadi river lake castle mosque church university airport bridge"))
_ARTICLES = ("al", "el", "the")
_FROM_THE_CENTER_KM = 15.0
_ALL_OF_IT = set(split_words("محافظة المحافظة ريف الريف قرى مناطق governorate province countryside region villages"))
# "القلعة" in a question about Aleppo is the citadel of Aleppo
_THE_ONE_IN_TOWN = set(split_words("القلعة النواعير citadel norias"))
_OLD = split_words("القديمة")[0]
_OLD_CITY = {("old", "city"), ("old", "town"), *((first, _OLD) for first in split_words("المدينة بالمدينة البلدة بالبلدة"))}
# Ordinary words that sound alike in both languages. "الغوطة" is a quarter of Homs too, but better known beside Damascus
_ORDINARY = set(split_words(
    "شيخ محطة بلد وسطى غربية فيلات روماني مسقوف قديم قديمة اوتوستراد بوليفارد غوطة sheikh roman autostrad boulevard ghouta mahatta balad gharbiyeh villat wusta masqouf qadim"
))
_NO_NAME = {w for kind in PLACE_KINDS for w in split_words(kind)} | GENERIC_WORDS | _ORDINARY


class Spot(NamedTuple):
    name_ar: str
    name_en: str
    governorate_id: str
    lat: float
    lon: float
    is_town: bool = False

    def km_to(self, lat: float, lon: float) -> float:
        """In a straight line."""
        east = (lon - self.lon) * math.cos(math.radians((self.lat + lat) / 2))
        return math.hypot(lat - self.lat, east) * 111.2


    def distance(self, km: float, *, is_en: bool) -> str:
        name = BRACKETS_RE.sub("", self.name_en if is_en else self.name_ar).strip()
        if is_en:
            return f"less than 1 km from {name}" if km < 1 else f"about {round(km)} km from {name}"
        return f"على بعد أقل من 1 كم من {name}" if km < 1 else f"على بعد نحو {round(km)} كم من {name}"


class SpotInQuestion(NamedTuple):
    spot: Spot
    name: List[str]  # as the traveler wrote it
    governorates: List[str]  # every one that has a place with this name, when the question does not say which


# --- names from the records -----------------------------------------------------------------------------------------


@lru_cache(maxsize=4)
def _towns_and_areas(db_file: str, _mtime: float) -> Dict[Key, List[Spot]]:
    """By name, one for each governorate. A town comes before the area of a hotel with its name."""
    index: Dict[Key, List[Spot]] = {}
    with sqlite3.connect(db_file) as conn:
        towns = conn.execute("SELECT place_id, name_ar, name_en, governorate_id, lat, lon, other_names_json FROM corridor_places;").fetchall()
        districts = conn.execute("SELECT name_ar, name_en, governorate_id, lat, lon FROM culinary_districts;").fetchall()
        hotels = conn.execute("SELECT contextual_header_ar, contextual_header_en, governorate_id, lat, lon FROM stays_v2 WHERE lat IS NOT NULL;").fetchall()
    for place, ar, en, governorate, lat, lon, others in towns:
        if place not in GOVERNORATE_NAMES:
            spot = Spot(ar.removeprefix("معبر "), en.removesuffix(" crossing"), governorate, lat, lon, is_town=True)
            _add(index, spot, [ar, en, *json.loads(others or "[]")])
    areas: Dict[Tuple[str, str, str], List[Tuple[float, float]]] = {}
    for header_ar, header_en, governorate, lat, lon in hotels:
        arabic, english = (_areas(header, pattern) for header, pattern in zip((header_ar, header_en), _AREA_RE))
        for ar, en in zip(arabic, english) if len(arabic) == len(english) else [*((a, a) for a in arabic), *((e, e) for e in english)]:
            areas.setdefault((governorate, ar, en), []).append((lat, lon))
    for (governorate, ar, en), found in areas.items():
        lat, lon = (sum(axis) / len(found) for axis in zip(*found))
        _add(index, Spot(ar, en, governorate, lat, lon), [])
    for ar, en, *where in districts:
        _add(index, Spot(ar, en, *where), [])
    for name, slug, governorate in NEIGHBORHOOD_MAP:  # "Mezzeh" for "Mazzeh"
        for spot in index.get(_key([_QUARTER, *split_words(name)]), ()):
            if spot.governorate_id == governorate:
                _add(index, spot, [slug.replace("_", " ")])
    return index


@lru_cache(maxsize=4)
def _words_of_districts(db_file: str, _mtime: float) -> Dict[Key, List[Spot]]:
    """"جرمانا" in "سوق جرمانا والروضة". A name sounds the same in both languages, "الجسر" and "bridge" do not.

    A word that districts of several governorates share is no name either.
    """
    index: Dict[Key, List[Spot]] = {}
    with sqlite3.connect(db_file) as conn:
        rows = conn.execute(
            "SELECT name_ar, name_en, governorate_id, lat, lon FROM culinary_districts UNION ALL "
            "SELECT name_ar, name_en, governorate_id, lat, lon FROM evening_zones;"
        ).fetchall()
    for ar, en, *where in rows:
        arabic = {form for w in split_words(ar) for form in (w, w.removeprefix("و"))}
        same = [(a, e) for a in arabic for e in split_words(en) if len(e) >= 4 and sounds_like(e, a)]
        for word in {w for pair in same for w in pair}:
            if len(word) >= 5 and not {word, word.removeprefix("ال")} & _NO_NAME and word not in EVERYDAY_WORDS and not _is_whole_city(word):
                index.setdefault((word,), []).append(Spot(word, word, *where))
    return {key: spots[:1] for key, spots in index.items() if len({s.governorate_id for s in spots}) == 1}


def _areas(header: Optional[str], pattern: re.Pattern[str]) -> List[str]:
    """ "القيمرية" in "فندق … في محافظة دمشق (القيمرية، دمشق القديمة) مخصص للإقامة"."""
    found = pattern.search(header or "")
    parts = [part.strip() for part in re.split(r"[،,/()]", found[1])] if found else []
    return [part for part in parts if part and not _BESIDE_RE.match(part) and not _is_whole_city(part)]


def _is_whole_city(area: str) -> bool:
    """Also for "الشام": in "بالشام" it is Damascus, not the last word of "بصرى الشام"."""
    rest = tuple(w for w in split_words(area) if w not in _WHOLE_CITY)
    return not rest or rest in GOVERNORATE_KEYS or (len(rest) == 1 and rest[0].removeprefix("ال") in _NICKNAMES)


def _add(index: Dict[Key, List[Spot]], spot: Spot, other_names: Iterable[str]) -> None:
    for key in {k for name in (spot.name_ar, spot.name_en, *other_names) for k in _spellings(name, spot.is_town)}:
        known = index.setdefault(key, [])
        same = next((i for i, s in enumerate(known) if s.governorate_id == spot.governorate_id), None)
        if same is None:
            known.append(spot)
        elif not known[same].is_town and len(spot.name_ar) < len(known[same].name_ar):
            known[same] = spot  # "بلودان", not "ساحة بلودان"


def _spellings(name: str, is_town: bool) -> Iterator[Key]:
    words = split_words(name)
    keys = [_key(words)]
    if words[0] in _SQUARES or (words[0] == _STREET and len(words) > 2):
        keys.append(_key(words[1:]))  # "ساحة المرجة" is also called "المرجة", but "أمين" is not "شارع الأمين"
    for key in keys:
        if not key or key in GOVERNORATE_KEYS or key in _IN_MANY_TOWNS:
            continue
        if len(key) == 1:
            yield words_key([_QUARTER, key[0]])
            if key[0] in _NO_NAME or key[0] in EVERYDAY_WORDS or len(key[0]) < (4 if key[0].isascii() else 3):  # "bab" alone is not the town of Al-Bab
                continue
            if is_town and key[0].startswith("ال") and len(key[0]) >= 6:
                yield (key[0][2:],)
        yield key


def _key(words: Sequence[str]) -> Key:
    """ "شارع الحمراء" and "شارع الحمرا" are one name."""
    return words_key([w.removesuffix("ء") if w.endswith("اء") else w for w in words])


# --- the question ---------------------------------------------------------------------------------------------------


def find_spots(
    conn: sqlite3.Connection, question: str, dictionary: Iterable[LexiconMatch], suggested: Sequence[str] = (),
    context_governorate: Optional[str] = None, quarters: Sequence[str] = (),
) -> List[SpotInQuestion]:
    """The place whose name covers most words of the question, and any other town: "فندق بكسب أو صلنفة".

    The dictionary knows other spellings of names. `suggested` are the governorates that the question seems to mean, and
    `quarters` those that the router found in it: "الجديدة" can be a quarter of Aleppo or the word "new".
    """
    words = split_words(question)
    readings = [_town_or_area(conn, words), _sight(conn, words), _the_one_in_town(conn, words, [*suggested, context_governorate])]
    dictionary = list(dictionary)
    for match in dictionary:
        # "أفاميا" for "Apamea": the name is as long as what the traveler wrote
        canonical = split_words(match.canonical_ar)
        spots = [s for find in (_town_or_area, _sight, _verified_place) for s in find(conn, canonical)[1]]
        readings.append((list(match.matched_words), spots))
    readings = [(name, spots) for name, spots in readings if spots and not is_governorate(name) and not _is_everyday_word(name)]
    asked_in = said_governorates(question, set())  # "فندق بحلب جنب القلعة" is about the citadel of Aleppo, whatever else has that name
    readings = [(name, spots) for name, spots in readings if any(s.governorate_id in asked_in for s in spots) or not any(_is_another_place(conn, words, match, name, spots) for match in dictionary)]
    if shared := find_shared_word(conn, question, ()):  # "Shahba" is a town, and a name for Aleppo
        spelled = [w for w in words if not {w.removeprefix("ال") for w in shared.words}.isdisjoint(stems(w))]
        readings.insert(0, (spelled[:1] or list(shared.words), _spots(conn, shared.records)))
    for quarter in find_quarters(normalize_arabic(question)):
        if quarter.slug in quarters:
            readings.append((split_words(" ".join(quarter.words)), _quarter(conn, quarter)))
    readings = [r for r in readings if r[1]] or [r for r in (_part_of_a_district(conn, words),) if r[1]]
    if not readings:
        return []
    # "رايح على صلنفة وبدي فندق بكسب": the one to sleep in, else the longest name
    name = max((name for name, _ in readings), key=lambda n: (not _is_another_stop(words, n), len(n)))
    by_governorate: Dict[str, Spot] = {}
    for spot in (s for reading, spots in readings if reading == name for s in spots):
        by_governorate.setdefault(spot.governorate_id, spot)
    found = list(by_governorate.values())
    said = said_governorates(question, {stem for word in name for stem in stems(word)})
    chosen = [s for s in found if s.governorate_id in said]
    is_another_stop, (cities, other_cities) = _is_another_stop(words, name), _cities(words)
    if said and not chosen and not is_another_stop and other_cities.issuperset(said):
        said = []  # "رايح على حلب وبدي فندق بتدمر"
    if said and not chosen:
        return []  # "فندق جنب قلعة حلب بحمص"
    if is_another_stop and chosen and cities and all(_from_the_center(conn, s) > _FROM_THE_CENTER_KM for s in chosen):
        return []  # "فندق بحمص قبل ما روح على تدمر", but not "فندق بالشام لزيارة الجامع الأموي"
    if not said:  # The dictionary has "الجامع الأموي بحلب" as one name
        in_the_name = said_governorates(" ".join(w for w in name if is_governorate([w])), set())
        chosen = [s for s in found if s.governorate_id in in_the_name]
    order = [context_governorate, *suggested]
    found.sort(key=lambda s: (
        order.index(s.governorate_id) if s.governorate_id in order else len(order),
        is_reference_only(s.governorate_id), not s.is_town, list(GOVERNORATE_NAMES).index(s.governorate_id),
    ))
    namesakes = [m.governorate_id for m in dictionary if m.is_place and list(m.matched_words) == name and m.governorate_id not in by_governorate and _is_the_place(words, m)]
    first = SpotInQuestion((chosen or found)[0], name, [] if chosen else [*(s.governorate_id for s in found), *namesakes])
    return [first, *_other_towns(conn, words, first)] if first.spot.is_town else [first]


def _is_another_place(conn: sqlite3.Connection, words: List[str], match: LexiconMatch, name: List[str], spots: Sequence[Spot]) -> bool:
    """True for "شهبا الجديدة", a quarter of Aleppo, beside "شهبا" in As-Suwayda, and for the town of Qatana beside the ancient Qatna in Homs."""
    if not match.is_place or match.governorate_id not in GOVERNORATE_NAMES or not governorates_called(conn, match).isdisjoint(s.governorate_id for s in spots):
        return False
    if not _is_the_place(words, match):
        return False
    longer = len(match.matched_words) - len(name)
    return (longer > 0 or longer == 0 and not any(s.is_town or _is_written_like(name, s) for s in spots)) and {s for w in name for s in stems(w)} <= {s for w in match.matched_words for s in stems(w)}


def _is_written_like(name: List[str], spot: Spot) -> bool:
    """True for "قطنا", which is also how the ancient Qatna is written, and not for "Qatana"."""
    own = {w for called in (spot.name_ar, spot.name_en) for w in split_words(called)}
    return all(w in _ARTICLES or not own.isdisjoint(_first_words(w)) for w in name)


def _is_the_place(words: List[str], match: LexiconMatch) -> bool:
    """True for "hotels in Al-Jubayla". Many quarters are called like something else: "the airport", "فندق للعمال", "مطعم الفرسان"."""
    name = list(match.matched_words)
    if all(any(first.removeprefix("ال") in _NO_NAME | _KINDS_OF_LAND | _IN_A_PLACE for first in _first_words(w)) for w in name if w not in _ARTICLES):
        return False
    start = next((i for i in range(len(words) - len(name) + 1) if all(part in _first_words(w) for part, w in zip(name, words[i:]))), 0)
    before = next((_first_words(w) for w in reversed(words[:start]) if w not in _ARTICLES), [])
    if not _KINDS_OF_LAND.isdisjoint(before):
        return False  # "جبل الأربعين" in Idlib is not the quarter Al-Arba'in of Hama
    if match.category != "neighborhood_nickname":
        return True  # a town
    is_joined = words[start].startswith("ب") and words[start] not in split_words(match.canonical_ar)
    return is_joined or _QUARTER in name or not _IN_A_PLACE.isdisjoint(before)


def town_of_the_dictionary(conn: sqlite3.Connection, question: str, dictionary: Iterable[LexiconMatch]) -> Optional[LexiconMatch]:
    """Al-Rastan for "hotels in Al-Rastan": no record says where the town is, but the dictionary knows that it is in Homs."""
    words = split_words(question)
    towns = [m for m in dictionary if m.is_place and m.governorate_id in GOVERNORATE_NAMES]
    for town in towns:
        name = list(town.matched_words)
        if is_governorate(name) or is_governorate(split_words(town.canonical_ar)) or _is_another_stop(words, name) or not _is_the_place(words, town):
            return None  # "رايح على الرستن وبدي فندق بحمص"
    said = said_governorates(question, {stem for m in towns for word in m.matched_words for stem in stems(word)})
    governorates = {g for m in towns for g in governorates_called(conn, m)}
    if len(governorates) != 1 or said and governorates.isdisjoint(said):
        return None  # "Al-Qusur" is a quarter of four cities
    return max(towns, key=lambda m: len(m.matched_words))


def names_a_town(conn: sqlite3.Connection, question: str) -> bool:
    """ "5 days in Damascus and Palmyra": Palmyra is no name for its governorate."""
    found = (_town_or_area(conn, [word]) for word in split_words(question))
    return any(spots and not is_governorate(name) and not _is_everyday_word(name) for name, spots in found)


def cities_beside_another_stop(conn: sqlite3.Connection, question: str) -> List[str]:
    """Damascus for "hotel in Damascus before I go to Bosra", nothing for a question without a place on the way."""
    words = split_words(question)
    cities, others = _cities(words)
    town, _ = _town_or_area(conn, words)
    names = [town, *([w] for w in words if said_governorates(w, set()))]
    return cities if others or any(name and _is_another_stop(words, name) for name in names) else []


def _cities(words: List[str]) -> Tuple[List[str], Set[str]]:
    """Governorates that a question says outright: those where the traveler wants to stay, and those of other stops."""
    here: List[str] = []
    others: Set[str] = set()
    start = 0
    while start < len(words):
        size = next((n for n in (3, 2, 1) if start + n <= len(words) and is_governorate(words[start : start + n])), 0)
        name = words[start : start + size]
        for governorate in said_governorates(" ".join(name), set()) if name else ():
            if _is_another_stop(words, name):
                others.add(governorate)
            elif governorate not in here:
                here.append(governorate)
        start += size or 1
    return here, others


def _is_another_stop(words: List[str], name: List[str]) -> bool:
    """True for Palmyra in "hotel in Homs on the way to Palmyra" and "بدي أوتيل بالشام قبل ما روح عتدمر"."""
    start = next((i for i in range(len(words)) if words[i : i + len(name)] == name), 0)
    before = [w for w in words[:start] if w != "the"][-4:]
    if not before or not _NEARNESS.isdisjoint(before):
        return False
    first = words[start]
    joined = first[0] in "عل" and unjoined_forms(first)[1] != first
    return before[-1] in _ANOTHER_STOP or joined


def _from_the_center(conn: sqlite3.Connection, spot: Spot) -> float:
    city = city_of(conn, spot.governorate_id)
    return spot.km_to(city.lat, city.lon) if city else 0.0


def is_outside_the_city(conn: sqlite3.Connection, spot: Spot) -> bool:
    """True for Palmyra, 143 km from the city of Homs, and for every town of Rif Dimashq."""
    return city_of(conn, spot.governorate_id) is None or _from_the_center(conn, spot) > _FROM_THE_CENTER_KM


def km_outside_the_city(conn: sqlite3.Connection, governorate: str, name_ar: str, lat: Optional[float], lon: Optional[float]) -> Optional[Tuple[str, float]]:
    """The city and the distance for Palmyra in the governorate of Homs, None for a sight in the city.

    The city for Rif Dimashq is Damascus. A record without a position is where the town in its name is: "برج صافيتا الأبيض".
    """
    center = governorate if city_of(conn, governorate) else "damascus"
    city = city_of(conn, center)
    if lat is None or lon is None:
        town = town_in_name(conn, name_ar, governorate)
        if town is None:
            return None
        lat, lon = town.lat, town.lon
    km = city.km_to(lat, lon) if city else 0.0
    return (center, km) if km > _FROM_THE_CENTER_KM else None


def town_in_name(conn: sqlite3.Connection, name_ar: str, governorate: str) -> Optional[Spot]:
    """Safita for "برج صافيتا الأبيض"."""
    _, towns = _town_or_area(conn, split_words(name_ar))
    return next((t for t in towns if t.is_town and t.governorate_id == governorate), None)


def is_called_after(spot: Spot, name_ar: str) -> bool:
    """True for "صيدنايا ومعلولا" and Maaloula: one record for two towns has the position of only one of them."""
    words = {form for w in split_words(name_ar) for form in (w, w.removeprefix("و"))}
    return words.issuperset(split_words(BRACKETS_RE.sub("", spot.name_ar)))


def city_of(conn: sqlite3.Connection, governorate: str) -> Optional[Spot]:
    """The city that a governorate is called after. Rif Dimashq has none."""
    row = conn.execute("SELECT lat, lon FROM corridor_places WHERE place_id = ?;", (governorate,)).fetchone()
    arabic, english = GOVERNORATE_NAMES[governorate]
    return Spot(f"مدينة {arabic}", f"the city of {english}", governorate, *row) if row else None


_DIRECTIONS = (
    ("شمال", "north"), ("شمال شرق", "northeast"), ("شرق", "east"), ("جنوب شرق", "southeast"), ("جنوب", "south"), ("جنوب غرب", "southwest"), ("غرب", "west"), ("شمال غرب", "northwest"),
)


def where_it_is(conn: sqlite3.Connection, town: Spot) -> Tuple[str, str]:
    """ "Azaz is in the governorate of Aleppo, about 43 km north of the city of Aleppo in a straight line.", in Arabic and in English."""
    governorate_ar, governorate_en = GOVERNORATE_NAMES[town.governorate_id]
    arabic, english = (BRACKETS_RE.sub("", name).strip() for name in (town.name_ar, town.name_en))
    said = f"{arabic} في محافظة {governorate_ar}", f"{english} is in the governorate of {governorate_en}"
    city = city_of(conn, town.governorate_id) or city_of(conn, "damascus")
    km = round(city.km_to(town.lat, town.lon)) if city else 0
    if not city or km < 2:
        return f"{said[0]}.", f"{said[1]}."
    east = (town.lon - city.lon) * math.cos(math.radians((town.lat + city.lat) / 2))
    direction_ar, direction_en = _DIRECTIONS[round(math.degrees(math.atan2(east, town.lat - city.lat)) / 45) % 8]
    return f"{said[0]}، نحو {km} كم {direction_ar} {city.name_ar} بخط مستقيم.", f"{said[1]}, about {km} km {direction_en} of {city.name_en} in a straight line."


def asks_for_something_near(question: str) -> bool:
    """True for "near the airport", also when the guide does not know the place. "Near the center of Homs" is any hotel in Homs."""
    words = [w for w in split_words(question) if w not in _BESIDE_THE_NAME]
    start = next((i for i, w in enumerate(words) if not _NEAR_WORDS.isdisjoint(_first_words(w))), len(words))
    after = words[start + 1 : start + 3]
    if len(after) == 2 and after[0].isascii() and is_governorate(after[:1]):  # "Damascus airport"
        after = after[1:]
    return bool(after) and after[0] not in _NOT_A_PLACE and not is_governorate(after[:1])


def names_without_position(question: str, quarters: Sequence[str]) -> List[str]:
    """Places that the guide knows by name only, as the traveler wrote them but without the letter in front: "عفرين" for "بعفرين"."""
    names = {name: slug for name, slug, _ in NEIGHBORHOOD_MAP}
    found = []
    for quarter in find_quarters(question):
        if quarter.slug in quarters:
            forms = [" ".join([first, *split_words(" ".join(quarter.words[1:]))]) for first in _first_words(quarter.words[0])]
            found.append(next((n for n in names if names[n] == quarter.slug and " ".join(split_words(n)) in forms), " ".join(quarter.words)))
    forms = (next((f for f in _first_words(w) if f in _KNOWN_NAMES), None) for w in split_words(question))
    return found or [_KNOWN_NAMES[f] for f in forms if f and not _is_whole_city(f)]


def _is_everyday_word(name: List[str]) -> bool:
    """ "الجديدة بحلب" in "الفنادق الجديدة بحلب", and "البلد" without a city: "درعا البلد" is a place."""
    if len(name) == 1 and any(first.removeprefix("ال") in _ORDINARY for first in _first_words(name[0])):
        return True
    rest = [w for w in name if not is_governorate([w])]
    return len(rest) == 1 and not EVERYDAY_WORDS.isdisjoint(_first_words(rest[0]))


def _quarter(conn: sqlite3.Connection, quarter: Quarter) -> List[Spot]:
    index = index_for(conn, _towns_and_areas)
    for name, slug, governorate in NEIGHBORHOOD_MAP:
        if slug == quarter.slug and (spots := [s for s in index.get(_key([_QUARTER, *split_words(name)]), ()) if s.governorate_id == governorate]):
            return spots
    words = index_for(conn, _words_of_districts)
    names = [split_words(name) for name, slug, governorate in NEIGHBORHOOD_MAP if slug == quarter.slug and governorate == quarter.governorate]
    return next((spots for name in names if len(name) == 1 and (spots := words.get((name[0],))) and spots[0].governorate_id == quarter.governorate), [])


def _part_of_a_district(conn: sqlite3.Connection, words: List[str]) -> Tuple[List[str], List[Spot]]:
    """A word that says where, "بجرمانا", "مطاعم جرمانا" or "in Jaramana", and that is part of the name of one district."""
    index = index_for(conn, _words_of_districts)
    for before, word, after in zip(["", *words], words, [*words[1:], ""]):
        says_where = (before and not _BEFORE_A_PLACE.isdisjoint(_first_words(before))) or (word.isascii() and after in _KINDS_OF_PLACES)  # "Jaramana restaurants"
        for form in _first_words(word):
            if (word.startswith("ب") and form != word or says_where) and (spots := index.get((form,))):
                name = [word] if not before or _SQUARES.isdisjoint(_first_words(before)) else [before, word]  # "بحي الفرقان"
                return name, [spots[0]._replace(name_ar=form, name_en=form.capitalize())]
    return [], []


def _the_one_in_town(conn: sqlite3.Connection, words: List[str], governorates: Sequence[Optional[str]]) -> Tuple[List[str], List[Spot]]:
    here = next(filter(None, governorates), None)
    for pair in zip(words, words[1:]):
        # "old Damascus", "الشام القديمة", but not "old hotel in Damascus"
        named = said_governorates(pair[1] if pair[0] == "old" else pair[0] if pair[1] == _OLD else "", set())
        if city := named[0] if len(named) == 1 else here if pair in _OLD_CITY else None:
            spots = _town_or_area(conn, [GOVERNORATE_NAMES[city][0], _OLD])[1]
            return list(pair), [s._replace(name_en=f"the old city of {GOVERNORATE_NAMES[city][1]}") for s in spots]
    for word in words:
        first = next((w for w in _first_words(word) if w in _THE_ONE_IN_TOWN), None)
        if first and here:
            _, spots = _sight(conn, [first.removeprefix("ال"), *split_words(GOVERNORATE_NAMES[here][0 if not first.isascii() else 1])])
            return [word], [s for s in spots if s.governorate_id == here]
    return [], []


def is_governorate(name: List[str]) -> bool:
    """ "بدير الزور" and "rural Damascus" are no places in a governorate."""
    return any(_is_whole_city(" ".join([first, *name[1:]])) for first in _first_words(name[0]))


def _other_towns(conn: sqlite3.Connection, words: List[str], first: SpotInQuestion) -> List[SpotInQuestion]:
    question, words = words, [w for w in words if w not in first.name]
    found: List[SpotInQuestion] = []
    while len(found) < _MAX_OTHER_TOWNS:
        name, spots = _town_or_area(conn, words)
        if not spots or not spots[0].is_town or spots[0].name_ar == first.spot.name_ar:
            break
        if not _is_another_stop(question, name):
            found.append(SpotInQuestion(spots[0], name, []))
        words = [w for w in words if w not in name]
    return found


def _town_or_area(conn: sqlite3.Connection, words: List[str]) -> Tuple[List[str], List[Spot]]:
    index = index_for(conn, _towns_and_areas)
    for size in range(min(len(words), _MAX_NAME_WORDS), 0, -1):
        for start in range(len(words) - size + 1):
            span = words[start : start + size]
            for first in _first_words(span[0]):
                if spots := index.get(_key([first, *span[1:]])):
                    return span, spots
    return [], []


def all_towns_and_areas(conn: sqlite3.Connection) -> List[Spot]:
    return list(dict.fromkeys(spot for spots in index_for(conn, _towns_and_areas).values() for spot in spots))


def is_place_name(conn: sqlite3.Connection, words: Sequence[str]) -> bool:
    """True for a town or a quarter: "مشتى الحلو", "Ras al-Bassit"."""
    return _key(words) in index_for(conn, _towns_and_areas)


def _first_words(word: str) -> List[str]:
    """Without what is joined to it: "بتدمر", "بالمزة", "للزبداني"."""
    forms = [word, *unjoined_forms(word)]
    if word.startswith("لل"):
        forms.append(f"ال{word[2:]}")
    return list(dict.fromkeys(forms))


def _sight(conn: sqlite3.Connection, words: List[str]) -> Tuple[List[str], List[Spot]]:
    found = find_sights(conn, words)
    return (words[found[0] : found[1]], _spots(conn, found[2])) if found else ([], [])


def _spots(conn: sqlite3.Connection, records: Dict[str, NamedRecord]) -> List[Spot]:
    rows = [
        conn.execute(
            "SELECT name_ar, name_en, governorate_id, lat, lon FROM catalog_index WHERE source_table = ? AND slug = ? AND lat IS NOT NULL;",
            (record.table, record.slug),
        ).fetchone()
        for record in records.values()
    ]
    return [Spot(*row) for row in rows if row]


def _verified_place(conn: sqlite3.Connection, words: List[str]) -> Tuple[List[str], List[Spot]]:
    """The record behind a name from the dictionary: "أرواد" is the island of Arwad."""
    slugs = match_verified_places(conn, " ".join(words))[:1]
    rows = [conn.execute("SELECT name_ar, name_en, governorate_id, lat, lon FROM places WHERE slug = ? AND lat IS NOT NULL;", (s,)).fetchone() for s in slugs]
    return words, [Spot(*row) for row in rows if row]


# --- the hotels -----------------------------------------------------------------------------------------------------


def nearest_first(rows: Iterable[Dict[str, Any]], spot: Spot) -> List[Tuple[float, Dict[str, Any]]]:
    """Places to stay with their distance, the nearest first. Those much farther away than the first are left out.

    An area that the guide only describes is no place to sleep for somebody who asked about another one.
    """
    by_distance = sorted(
        (
            (spot.km_to(r["lat"], r["lon"]), r)
            for r in rows
            if r["lat"] is not None and _says_where(r) and (r["governorate_id"] == spot.governorate_id or not is_reference_only(r["governorate_id"]))
        ),
        key=lambda d: d[0],
    )
    return [d for d in by_distance if d[0] <= by_distance[0][0] + _FARTHER_THAN_THE_NEAREST_KM]


def in_the_city_first(conn: sqlite3.Connection, question: str, rows: Iterable[Dict[str, Any]]) -> List[Tuple[Dict[str, Any], Tuple[str, str]]]:
    """Places to stay, and for those outside the city how far away they are, in Arabic and English.

    "فندق بالحسكة" is about the city, and Qamishli is 74 km away although it is in the same governorate. Who asks about the
    whole governorate gets the same order as in the records.
    """
    cities: Dict[str, Optional[Spot]] = {}
    found = []
    for row in rows:
        city = cities.setdefault(row["governorate_id"], city_of(conn, row["governorate_id"]))
        km = city.km_to(row["lat"], row["lon"]) if city and row["lat"] is not None else 0.0
        if city is None or km <= _FROM_THE_CENTER_KM:
            found.append((0.0, row, ("", "")))
        elif _says_where(row):
            found.append((km, row, (city.distance(km, is_en=False), city.distance(km, is_en=True))))
        else:
            found.append((km, row, (f"خارج {city.name_ar}", f"outside {city.name_en}")))
    if _ALL_OF_IT.isdisjoint(form for word in split_words(question) for form in _first_words(word)):
        found.sort(key=lambda f: f[0])
    return [(row, distance) for _, row, distance in found]


def _says_where(row: Dict[str, Any]) -> bool:
    """False for "محافظة إدلب" or "مرتفعات ريف اللاذقية": the position of such a record is a guess."""
    area = _AREA_RE[0].search(row["contextual_header_ar"] or "")
    return area is None or not _ONLY_A_REGION_RE.fullmatch(area[1])
