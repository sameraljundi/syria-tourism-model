"""Which bus or microbus goes there: "سرفيس ع صحنايا", "is there a bus from Bab Touma to Mezzeh?", "bus lines in Aleppo".

The lines come from public lists that nobody checked on the spot. A line whose name does not say where it goes ("خط الذهاب") has
no stops here and is never shown.
"""

from __future__ import annotations

import json
import re
import sqlite3
from difflib import SequenceMatcher
from functools import lru_cache
from itertools import zip_longest
from typing import Callable, Collection, FrozenSet, Iterable, List, NamedTuple, Optional, Sequence, Set, Tuple

from core.governorates import GOVERNORATE_NAMES
from core.ingress.common_words import is_plain_english
from core.ingress.latin_letters import SOUNDS_LIKE, sound_distance
from core.nlu.lexicons import GOVERNORATE_NICKNAMES, TOKEN_GOVERNORATE_ALIASES
from core.nlu.only_asks import only_asks, words_left
from core.retrieval.lexicon import BRACKETS_RE, GOVERNORATE_KEYS, split_words, unjoined_forms
from core.safety import is_reference_only


def _bare(words: Iterable[str]) -> Set[str]:
    return {word.removeprefix("ال") for word in words}


class Stop(NamedTuple):
    name_ar: str
    name_en: str


_MODES = {
    "microbus": ("خط سرفيس", "Microbus line"),
    "public_bus": ("خط باص", "Bus line"),
    "ride_hail_zone": ("مكان لطلب التكسي", "Place to call a taxi"),
}


class Line(NamedTuple):
    slug: str
    governorate_id: str
    name_ar: str
    name_en: str
    mode: str  # microbus, public_bus or ride_hail_zone
    stops: Tuple[Stop, ...]

    @property
    def ends(self) -> Tuple[Stop, ...]:
        """Where its name says that it goes: "Al-Jabiri Square -> Aleppo Citadel / Bab al-Hadid"."""
        arabic, english = (_ENDS.split(name) for name in (self.name_ar, self.name_en))
        if len(arabic) != len(english):
            return ()
        ends = [Stop(BRACKETS_RE.sub("", ar).strip(), BRACKETS_RE.sub("", en).strip()) for ar, en in zip(arabic, english)]
        in_brackets = [Stop(part.strip("()"), end.name_en) for end, ar in zip(ends, arabic) for part in BRACKETS_RE.findall(ar)]
        return (*ends, *(stop for stop in in_brackets if _without_governorates(split_words(stop.name_ar))))  # "ساحة الرئيس (جرمانا)"

    def summary(self, *, is_en: bool) -> str:
        kind, stops = _MODES[self.mode][is_en], [stop[is_en] for stop in self.stops]
        if len(stops) < 3:  # the name says it all
            return f"{kind}."
        return f"{kind}. Stops on record: {', '.join(stops)}." if is_en else f"{kind}. المواقف المسجّلة: {'، '.join(stops)}."


class LinesFound(NamedTuple):
    lines: List[Line]
    asked_for: List[Stop]  # the stops that the question names
    is_direct: bool  # every line stops at each of them
    names_another_place: bool = False  # where no line on record stops: "سرفيس على صيدنايا"


_A_BUS = re.compile(
    r"(?<!\S)(?:[وبل]?(?:ال)?|عال)(?:باص(?:ات)?|سرفيس(?:ات)?|سرافيس|م[ي]?كرو(?:باص(?:ات)?)?|نقل داخلي|مواصلات(?: عامه)?)(?!\S)"
    r"|\b(?:bus(?:es)?|mini ?bus(?:es)?|micro ?bus(?:es)?|servi[sc]e? taxis?|servis|(?:public|local) transport(?:ation)?|get(?:ting)? around)\b"
)
_A_TAXI = re.compile(r"(?<!\S)(?:taxi|cab|(?:ب?ال|ب)?تا?كسي)(?!\S)")  # the lines go there too
_BUS_OF_A_STATION = re.compile(r"\b(?:mini ?|micro ?)?bus (?=(?:garage|station|terminal)\b)")  # "Raqqa bus garage" is a place
_ALL_OF_THEM = re.compile(r"(?<!\S)(?:\S*(?:خطوط|باصات|سرافيس|مواصلات)|lines|routes|buses|transport(?:ation)?)(?!\S)")
_THE_FARE = re.compile(r"(?<!\S)(?:[وبل]?(?:ال)?(?:اجر[هة]|اجرته|سعر|تعرف[هة])|بكم|ب?قديش(?! (?:بياخد|بدو|بعيد|وقت|مد[هة]))|fares?|costs?|prices?|how much)(?!\S)")
_WHAT_TIME = re.compile(r"(?<!\S)(?:ال)?ساعه (?:كم|قديش)(?!\S)|(?<!\S)(?:كم|قديش|اي) (?:ال)?ساعه(?!\S)")  # no Clock Square
_THE_TIMES = re.compile(r"(?<!\S)(?:الساعه (?:كم|قديش)|ايمتي|امتي|متي|ساعه|اخر|اول|مواعيد|what time|times?|when|last|first|schedules?|timetables?)(?!\S)")
_THE_WAY = re.compile(
    r"(?<!\S)(?:how (?:do|can|could|would) (?:i|we|you)|كيف|taxi|cab|(?:ب?ال|ب)?تا?كسي)(?!\S).*(?:(?<!\S)from .+ to |(?<!\S)من .+)"
    r"|(?<!\S)(?:how (?:do|can|could|would) (?:i|we|you)|كيف)(?!\S).*(?<!\S)(?:airport|\S{0,3}مطار)(?!\S)"  # only the airport of Damascus and that of Qamishli have a line
)
_ALSO_ASKS = """وسط لوسط بوسط downtown 3al 3a 3ala bil bi la lal min mn line lines route routes stop stops take takes catch ride riding goes going run runs from to between which do does i we get around can use work works city local public transport transportation
خط خطوط نقل داخلي مواصلات عامة بروح بتروح بيروح يروح منروح بروحو بيروحو بتوصل بيوصل يوصل يوصلني بيوصلني اركب بركب نركب باخد اخد ناخد بيمر بتمر يمر موقف مواقف اللي يلي بين لعند لحد عند على شغال شغالة اجرة اجرته سعر بكم بقديش قديش كم لوصل لاوصل لروح ايمتى امتى متى ساعة اخر اول مواعيد بيطلع بيبلش بيوقف want need like by leave leaves depart departs start starts time times last first when schedule timetable daily fare fares cost costs price much""".split()
_ALSO_ASKED = frozenset(split_words(" ".join(_ALSO_ASKS)))
# Parts of a name that are often left out: "برزة" for "برزة البلد", "Sahnaya garage"
_MOSQUE, _STREET, _SQUARE, _FACULTY = (frozenset(_bare(split_words(words))) for words in (
    "جامع مسجد mosque", "شارع طريق اوتوستراد street road highway", "ساحة دوار square roundabout", "كلية faculty",
))
_KINDS = _MOSQUE | _STREET | _SQUARE | _FACULTY | _bare(split_words("حي كراج كراجات ضاحية مساكن موقف مرفأ البلد جبل فيلات garage quarter suburb harbour port ferry stand"))
# These name a stop only when they stand alone: "the market", not "Hamidiyah market"
_NOUNS = _KINDS | _bare(split_words("سوق جسر مركز قلعة جامعة مدينة كورنيش souq market bridge centre center town citadel university city corniche"))
_THE_CENTRE = frozenset("مركز مدينة مدينه وسط بلد city town centre center".split())
_OTHER_RIDES = frozenset(_bare(split_words("تكسي تاكسي تكاسي سيارة محطة بولمان قطار مطار taxi taxis cab station terminal pullman coach train airport")))
_WHICH_ONE = frozenset(_bare(split_words("شرقي شرقية غربي غربية شمالي شمالية جنوبي جنوبية north south east west northern southern eastern western")))
# "الساعة كم" is no Clock Square, "new" alone is not the new garage, and "الباب" is a town and not "باب شرقي"
_NEW_OR_OLD = frozenset(_bare(split_words("جديد جديدة قديم قديمة new old")))
_NAMES_NOTHING_ALONE = _NEW_OR_OLD | _bare(split_words("باب ساعة كرة رئيس رئيسي عام clock ball main public president"))
_SMALL_WORDS = frozenset("al the of and".split())
_ENDS = re.compile(r"\s(?:->|←|–|/)\s")
_A_HOSPITAL = re.compile(r"(?<!\S)(?:[وبلع]?(?:ال)?|عال)(?:مشف[ىي]|مستشف[ىي]|عياد[هة]|دكتور|طبيب|اسعاف|صيدلي[هة])(?!\S)|\b(?:hospital|clinic|doctor|ambulance|pharmacy)\b")


def lines_on_record(conn: sqlite3.Connection, governorates: Collection[str] = ()) -> List[Line]:
    """All that say where they go, or those of `governorates`. The buses of the big garages come first."""
    rows = conn.execute("SELECT route_id, governorate_id, name_ar, name_en, mode, stops_json FROM city_transit_routes WHERE stops_json <> '[]' ORDER BY mode <> 'public_bus', source <> 'syrian.zone/p1', route_id;")
    lines = (Line(*row[:5], tuple(Stop(*stop) for stop in json.loads(row[5]))) for row in rows)
    return _each_once(line for line in lines if not governorates or line.governorate_id in governorates)


def _each_once(lines: Iterable[Line]) -> List[Line]:
    """There and back is one line."""
    once: dict[FrozenSet[str], Line] = {}
    for line in lines:
        once.setdefault(frozenset({area_of_the_lines(line.governorate_id), line.mode, *(stop.name_ar for stop in line.stops)}), line)
    return list(once.values())


def area_of_the_lines(governorate: str) -> str:
    """Damascus and its countryside share their lines."""
    return "damascus" if governorate == "rif_dimashq" else governorate


def find_lines(conn: sqlite3.Connection, question: str, governorates: Sequence[str], context: Optional[str] = None) -> Optional[LinesFound]:
    """None when the message does not ask for a bus or says something else too: "نسيت شنطتي بالباص".

    `governorates` are those of the places in the question, `context` is where the conversation was before.
    """
    text = _text(question)
    said = text.split()
    a_bus = _A_BUS.search(text)
    if not a_bus and not _THE_WAY.search(text) or _A_HOSPITAL.search(text):  # a hospital comes with the number of the ambulance
        return None
    buses = _buses(conn)
    words, stops, used, unread = _read(text if a_bus else _A_TAXI.sub(" ", text), said, buses)
    if unread:
        return None
    places = _without_governorates(words)
    elsewhere = any(w not in used and not only_asks(w) and not (used and _noun(w) in _NOUNS) for w in places)
    names_its_governorate = len(places) < len(words)
    if not stops:
        if not a_bus or len(governorates) != 1:
            return None
        return LinesFound([line for line in buses if line.governorate_id in governorates], [], False, elsewhere)
    if not a_bus and len(stops) + names_its_governorate < 2:
        return None

    by_stop = [[line for line in buses if same.intersection((*line.stops, *line.ends))] for same in stops]
    areas = frozenset.intersection(*(frozenset(area_of_the_lines(line.governorate_id) for line in some) for some in by_stop))  # every town has its market
    implied = frozenset(area_of_the_lines(g) for g in governorates)
    if names_its_governorate:
        if not implied <= areas:
            return None  # "from Hama to Qamishli" is a road
        areas = implied
    elif context and area_of_the_lines(context) in areas:
        areas = frozenset({area_of_the_lines(context)})
    if areas:
        by_stop = [[line for line in some if area_of_the_lines(line.governorate_id) in areas] for some in by_stop]
    direct = [line for line in by_stop[0] if all(line in some for some in by_stop)]
    lines = direct or list(dict.fromkeys(line for some in zip_longest(*by_stop) for line in some if line))
    if direct and len(areas) > 1:  # one of each city first, and the city that the name makes one think of before the others
        in_turn = {line: sum(other.governorate_id == line.governorate_id for other in direct[:i]) for i, line in enumerate(direct)}
        lines = sorted(direct, key=lambda line: (in_turn[line], area_of_the_lines(line.governorate_id) not in implied))
    return LinesFound(lines, [_shortest_name(same, some) for same, some in zip(stops, by_stop)], bool(direct) and not elsewhere, elsewhere)


def _text(question: str) -> str:
    return _WHAT_TIME.sub(" ", _BUS_OF_A_STATION.sub("", " ".join(split_words(question))))


def _buses(conn: sqlite3.Connection) -> List[Line]:
    return [line for line in lines_on_record(conn) if line.mode != "ride_hail_zone" and not is_reference_only(line.governorate_id)]


def _read(text: str, said: Sequence[str], buses: Sequence[Line]) -> Tuple[List[str], List[FrozenSet[Stop]], FrozenSet[str], List[str]]:
    """The words beside the question itself, as the records write them, the stops that they name, the words that name these, and those that say something else."""
    asked = [w for w in split_words(_A_BUS.sub(" ", text)) if w not in _ALSO_ASKED]
    words = _as_recorded(asked, buses)
    stops, used = _stops_named(words, buses, {w for w in asked if _noun(w) in _NOUNS and not _stands_alone(w, said)})
    rest = " ".join(w for w, read in zip(asked, words) if read not in used and not (used and _noun(w) in _NOUNS))
    return words, stops, used, words_left(rest, _ALSO_ASKS, asks_only_where=True)


def says_something_else(conn: sqlite3.Connection, question: str) -> bool:
    """True when a message about a bus or taxi says more than where it goes: "ضعت شو السرفيس اللي بيروح عالمزة"."""
    text = _text(question)
    return not _NOUNS.union(_OTHER_RIDES).issuperset(map(_noun, _read(text, text.split(), _buses(conn))[3]))


def _shortest_name(same: FrozenSet[Stop], lines: Sequence[Line]) -> Stop:
    return min((stop for line in lines for stop in (*line.stops, *line.ends) if stop in same), key=lambda stop: len(stop.name_ar) + len(stop.name_en))


# "Hasakah", "Lattakia"
_SPELLINGS = {(name,) for name, g in TOKEN_GOVERNORATE_ALIASES.items() if name.isascii() and SequenceMatcher(None, name, GOVERNORATE_NAMES[g][1].lower()).ratio() > 0.7}
_GOVERNORATES = sorted(GOVERNORATE_KEYS | _SPELLINGS | {(article + name,) for name in GOVERNORATE_NICKNAMES for article in ("", "ال")}, key=len, reverse=True)
_ONE_WORD_GOVERNORATES = tuple(key[0] for key in _GOVERNORATES if len(key) == 1 and not key[0].isascii())


def _without_governorates(words: Sequence[str]) -> List[str]:
    """"Hama" is not the stop "Al-Hamah", and "بدير الزور" is no stop either."""
    left = list(words)
    forms = {word: (word, *unjoined_forms(word)) for word in words}
    for key in _GOVERNORATES:
        for i in range(len(left) - len(key), -1, -1):
            if tuple(left[i + 1:i + len(key)]) == key[1:] and key[0] in forms[left[i]]:
                del left[i:i + len(key)]
    return left


def _as_recorded(words: Sequence[str], lines: Sequence[Line]) -> List[str]:
    """"Jermana" as "جرمانا": the nearest word of the records by its sound, unless it is written like one of them or is plain English."""
    stops = list(dict.fromkeys(stop for line in lines for stop in (*line.stops, *line.ends)))
    english = {w for stop in stops for w in split_words(stop.name_en)} | {w for key in _GOVERNORATES for w in key}
    arabic = tuple(dict.fromkeys(w for stop in stops for w in split_words(stop.name_ar))) + _ONE_WORD_GOVERNORATES
    return [_nearest(w, arabic) if w.isascii() and len(w) > 2 and w not in english and not is_plain_english(w) else w for w in words]


@lru_cache(maxsize=256)
def _nearest(word: str, names: Tuple[str, ...]) -> str:
    distance, name = min((sound_distance(word, name), name) for name in names)
    return name if distance < SOUNDS_LIKE else word


def _noun(word: str) -> str:
    """"السوق" and "عالسوق" are "سوق"."""
    return next((form for form in (f.removeprefix("ال") for f in (word, *unjoined_forms(word))) if form in _NOUNS), word)


def _stands_alone(word: str, said: Sequence[str]) -> bool:
    """True for "the market" and "السوق", False for "Hamidiyah market" and "سوق الحميدية"."""
    def says_no_name(other: Sequence[str]) -> bool:
        return not other or other[0] in _ALSO_ASKED or other[0] not in ("al", "el") and only_asks(other[0]) or not _without_governorates(other)

    i = said.index(word) if word in said else 0
    after = says_no_name(said[i + 1:i + 2])
    if word.isascii():
        return after and says_no_name(said[max(i - 1, 0):i])
    return after or bool(re.match("[وفبك]?ال|عال|لل", word))


def _stops_named(words: Sequence[str], lines: Sequence[Line], not_alone: Collection[str]) -> Tuple[List[FrozenSet[Stop]], FrozenSet[str]]:
    """The stops that the question names, those of one name together ("المزة جبل" and "المزة أوتوستراد"), and the words that name them."""
    places = _without_governorates(words)
    found: dict[FrozenSet[str], List[Stop]] = {}
    for stop in dict.fromkeys(stop for line in lines for stop in (*line.stops, *line.ends)):
        said = _said(stop, words)
        if said.isdisjoint(places) or len(said) == 1 and only_asks(*said) or said <= set(not_alone) or _is_of_another_kind(stop, said, words):
            continue
        found.setdefault(said, []).append(stop)
    # "باب توما" is not another place beside "باب"
    named = {said: same for said, same in found.items() if not any(said < other for other in found)}
    used = frozenset(w for said in named for w in said)
    if len(named) > 1:  # "from the airport to the city centre" is a way into any city
        named = {said: same for said, same in named.items() if not _THE_CENTRE.issuperset(map(_noun, said))}
    return [frozenset(same) for _, same in sorted(named.items(), key=lambda p: min(words.index(w) for w in p[0]))], used


def _is_of_another_kind(stop: Stop, said: Collection[str], words: Sequence[str]) -> bool:
    """The Umayyad Mosque is not at Umayyad Square."""
    beside = {_noun(words[i + step]) for i, w in enumerate(words) if w in said for step in (-1, 0, 1) if 0 <= i + step < len(words)}
    its_own = {w.removeprefix("ال") for name in stop for w in split_words(name)}
    kinds = (_MOSQUE, _STREET, _SQUARE, _FACULTY)
    return any(kind & its_own for kind in kinds) and any(kind & beside and not kind & its_own for kind in kinds)


def _said(stop: Stop, words: Sequence[str]) -> FrozenSet[str]:
    """The words of the question that are the name of the stop, or none."""
    english = split_words(stop.name_en)

    def is_in_arabic(word: str, part: str) -> bool:  # "Bab" and "Toma" are "باب توما"
        return sound_distance(word, part) < SOUNDS_LIKE if word in english else _is(word, part)

    return _named(stop.name_ar, words, is_in_arabic) | _named(stop.name_en, words, str.__eq__)


def _named(name: str, words: Sequence[str], is_part: Callable[[str, str], bool]) -> FrozenSet[str]:
    needed, parts = _parts(name)
    if not all(any(is_part(w, part) for w in words) for part in needed):
        return frozenset()
    return frozenset(w for w in words if any(is_part(w, part) for part in parts))


@lru_cache(maxsize=1024)
def _parts(name: str) -> Tuple[Tuple[str, ...], Tuple[str, ...]]:
    """The words that must be said to name the stop, and those that may be."""
    words = [w for w in split_words(name) if w not in _SMALL_WORDS]

    def without(parts: Collection[str]) -> List[str]:
        return [w for w in words if w.removeprefix("ال") not in parts]

    if place := _without_governorates(without(_KINDS | _WHICH_ONE | _NAMES_NOTHING_ALONE)):
        return tuple(place), tuple(_without_governorates(words))
    shorter = (without(_WHICH_ONE | _NEW_OR_OLD), without(_WHICH_ONE))  # "Clock Square" for the old one, but "the new garage" and "New Aleppo"
    return tuple(next((some for some in shorter if len(some) > 1), words)), tuple(words)


@lru_cache(maxsize=8192)
def _is(word: str, part: str) -> bool:
    bare = part.removeprefix("ال")
    return any(form.removeprefix("ال") == bare for form in (word, *unjoined_forms(word)))


def names_a_bus(question: str) -> bool:
    return bool(_A_BUS.search(" ".join(split_words(question))))


def asks_for_all(question: str) -> bool:
    return bool(_ALL_OF_THEM.search(" ".join(split_words(question))))


def asks_the_fare(question: str) -> bool:
    return bool(_THE_FARE.search(" ".join(split_words(question))))


def asks_the_times(question: str) -> bool:
    return bool(_THE_TIMES.search(" ".join(split_words(question))))
