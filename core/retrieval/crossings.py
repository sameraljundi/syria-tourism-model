"""Coming to Syria and leaving it: "كيف فوت على سوريا من لبنان؟", "is the border with Jordan open?", "معبر المصنع"."""

from __future__ import annotations

import json
import re
import sqlite3
from typing import FrozenSet, List, NamedTuple, Optional, Tuple

from core.ingress.common_words import is_plain_english
from core.ingress.latin_letters import sounds_like
from core.nlu.lexicons import FAR_COUNTRIES, NEIGHBOUR_COUNTRIES
from core.retrieval.lexicon import split_words
from core.retrieval.roads import ASKS_THE_WAY_RE, END_WORDS, START_WORDS, TRAVEL_RE, Place, country_abroad, ends_of_the_way, without_joined_letters
from search_geo.query_engine import haversine_km

BORDER_CROSSING = "border_crossing"  # the category of a crossing in the answer

_BORDER_RE = re.compile(r"(?:و|ف)?(?:(?:ال|لل|عال|بال|ل|ب|ع)?(?:حدود|معبر|معابر)|crossings?|borders?)")
# These need a country: "بدي اطلع" can be about a mountain
_COMES_IN_RE = re.compile(r"(?:ال|لل|عال|بال|ل|ب)?(?:دخول|عبور)|[ابينتم]{0,3}(?:فوت|دخل|عبر|طلع)(?:و|وا)?|enter(?:ing)?|cross|leav(?:e|ing)")
_LEAVES_RE = re.compile(r"[ابينتم]{0,3}طلع(?:و|وا)?|leav(?:e|ing)|out")
_SYRIA = {"سوريا", "سوريه", "syria"}
_OF_A_COUNTRY = {
    "لبنانيه": "lebanon", "لبناني": "lebanon", "lebanese": "lebanon", "اردنيه": "jordan", "اردني": "jordan", "jordanian": "jordan",
    "تركيه": "turkey", "تركي": "turkey", "turkish": "turkey", "عراقيه": "iraq", "عراقي": "iraq", "iraqi": "iraq",
}
_IN_A_RECORD = {"lebanon": "لبنان", "jordan": "اردن", "iraq": "عراق", "turkey": "ترك"}
_TO = ("ل", "لل", "ع", "عال")
# Any other word can mean that somebody is in trouble there: "they detained me at the border with Jordan"
_ABOUT_THE_WAY_IN = frozenset(split_words(
    "كيف شلون وين اي شو هل في فيني بقدر ممكن بدي بدنا لازم من الي على ع عن مع بين و او هي هو كل مفتوحه مفتوح مفتوحين مسكره مسكر مغلقه مغلق شغاله شغال فاتحه فاتح بيسكر بيفتح هلق هلا اليوم حاليا الان "
    "بري بريه البري البريه برا حدوديه الحدوديه الحدودي حدودي عدد كم دوام وقت اوقات متي رسوم رسم سوريه السوريه السوري طريق الطريق "
    "how can i we do does to from into the a an is are there any which what where when with between at of by via and or out open closed close closes hours time fee fees now today currently land overland way ways best syrian point points "
    "post it possible many number nearest closest near opening pay cost easy hard difficult entry tell me about "
    "اقرب قريب قريبه ادفع بدفع سهل صعب دخوليه احكيلي"
))
# What stands beside "crossing" is its name: "معبر جرابلس", "the Jussiyeh crossing"
_ITS_NAME = re.compile(r"(?<!\S)(?:و|ف)?(?:ال|لل|عال|بال|ل|ب|ع)?معبر (?P<after>.+)|(?P<before>.+) crossing(?!\S)(?! (?:the|a|into|from|to)(?!\S))|(?<!\S)crossing (?:of|at) (?P<of>.+)")
_SAYS_WHAT_KIND = frozenset(split_words("رسمي شرعي غير قانوني انساني عسكري تجاري مدني داخلي خارجي دولي امن امان خطر خطير جديد قديم بديل تاني اخر مزدحم زحمه فاضي سريع مشاه سيارات انقصف انضرب احترق"))
_NEAREST_RE = re.compile(r"(?<!\S)(?:\S{0,3}(?:اقرب|قريب|قريبه|قرب)|nearest|closest|near|close|nearby)(?!\S)")
_FAR = frozenset(w for name in FAR_COUNTRIES for w in split_words(name))


class CrossingQuestion(NamedTuple):
    start: Optional[Place] = None
    end: Optional[Place] = None
    country: str = ""  # one of the values of `NEIGHBOUR_COUNTRIES`, or "" for all of them
    called: Tuple[str, ...] = ()  # the crossings called by name, as `slug`
    may_come_by_air: bool = False  # "how to get to Syria"
    leaves_syria: bool = False
    is_unknown: bool = False  # it calls a crossing by a name that is not on record


class Crossing(NamedTuple):
    slug: str
    governorate_id: str
    country: str
    names: Tuple[FrozenSet[str], ...]  # the words that people call it by
    lat: float
    lon: float
    place: Optional[Tuple[str, str, str, str]] = None  # Arabic and English name and text, for a crossing without a border station on record
    is_restricted: bool = False


def find_crossing_question(conn: sqlite3.Connection, text: str) -> Optional[CrossingQuestion]:
    """None when the message is about something else, or says anything else."""
    words = split_words(text)
    start, end = ends_of_the_way(conn, text)
    if start and end:
        return None
    country = country_abroad(words) or next((c for w in words if (c := _OF_A_COUNTRY.get(w.removeprefix("ال")))), "")
    joined = " ".join(words)
    comes_in = any(_COMES_IN_RE.fullmatch(w) for w in words)
    at_the_border = any(_BORDER_RE.fullmatch(w) for w in words)
    to_syria = not (start or end) and _is_an_end(words, _SYRIA, comes_in=comes_in) and bool(ASKS_THE_WAY_RE.search(joined) and (TRAVEL_RE.search(joined) or comes_in))
    from_and_to = not START_WORDS.isdisjoint(words) and not END_WORDS.isdisjoint(words)
    if not (at_the_border or to_syria or country and (from_and_to or comes_in)):
        return None
    called = [c for c in _all_crossings(conn) if any(name <= set(words) or _sounds_like_it(name, words) for name in c.names)] if at_the_border else []
    if not (called or country or not (start or end) or _NEAREST_RE.search(joined)):
        return None
    known = _ABOUT_THE_WAY_IN | _SYRIA | NEIGHBOUR_COUNTRIES.keys() | _OF_A_COUNTRY.keys() | {w for c in called for name in c.names for w in (*name, *_spelled_like(name, words))}
    known |= {w for place in (start, end) if place for key in place.keys for w in key}
    if to_syria:
        known |= _FAR

    def is_known(word: str) -> bool:
        forms = (word, word.removeprefix("ال"), *(rest for _, rest in without_joined_letters(word)))
        return any(pattern.fullmatch(word) for pattern in (_BORDER_RE, _COMES_IN_RE, TRAVEL_RE)) or not known.isdisjoint(forms)

    unknown = [w for w in words if not is_known(w)]
    if unknown and (called or country or not _is_the_name_of_one(unknown, joined)):
        return None
    return CrossingQuestion(
        start, end, country, tuple(c.slug for c in called), may_come_by_air=not country and not at_the_border, leaves_syria=_leaves(words, comes_in=comes_in),
        is_unknown=bool(unknown),
    )


def _spelled_like(name: FrozenSet[str], words: List[str]) -> List[str]:
    """ "Jussiyeh" for "جوسيه", which the records write "Jousieh"."""
    plain = _ABOUT_THE_WAY_IN | _SYRIA
    return [w for w in words if w.isascii() and len(w) > 4 and w not in plain and any(not part.isascii() and sounds_like(w, part) for part in name)]


def _sounds_like_it(name: FrozenSet[str], words: List[str]) -> bool:
    return len(name) == 1 and bool(_spelled_like(name, words))


def _is_the_name_of_one(unknown: List[str], text: str) -> bool:
    """Not "the official crossing" or "معبر انساني"."""
    found = _ITS_NAME.search(text)
    if not found or len(unknown) > 3 or any(is_plain_english(w) or w.removeprefix("ال") in _SAYS_WHAT_KIND for w in unknown):
        return False
    if found["before"]:
        return found["before"].split()[-len(unknown) :] == unknown
    return (found["after"] or found["of"]).split()[: len(unknown)] == unknown


def _is_an_end(words: List[str], names: set[str], *, comes_in: bool) -> bool:
    """ "to Syria", "leave Syria". "كيف بتنقل بسوريا؟" is about the roads there."""
    for before, word in zip(["", *words], words):
        if word in names and (comes_in or before in START_WORDS | END_WORDS or before == "of" and "out" in words):
            return True
        if any(rest in names and letters in _TO for letters, rest in without_joined_letters(word)):
            return True
    return False


def _leaves(words: List[str], *, comes_in: bool) -> bool:
    """ "كيف اطلع من سوريا؟", "بدي فوت على لبنان": somebody may have to."""
    if any(_LEAVES_RE.fullmatch(w) for w in words):
        return True
    for before, word in zip(["", *words], words):
        if comes_in and word in _SYRIA and before in START_WORDS:
            return True
        if comes_in and word in NEIGHBOUR_COUNTRIES and (before in END_WORDS - {"and"} or _COMES_IN_RE.fullmatch(before)):
            return True
        if comes_in and any(rest in NEIGHBOUR_COUNTRIES and letters in _TO for letters, rest in without_joined_letters(word)):
            return True
    return False


def crossings_for(conn: sqlite3.Connection, question: CrossingQuestion, here: Optional[Place] = None) -> List[Crossing]:
    """Those called by name, or those of the country, nearest to the town of the question, or to `here`, first. A restricted one only by its name."""
    every = _all_crossings(conn)
    if question.called:
        return [c for c in every if c.slug in question.called]
    found = [c for c in every if not c.is_restricted and question.country in ("", c.country)]
    if town := question.start or question.end or here:
        found.sort(key=lambda c: haversine_km(town.lat, town.lon, c.lat, c.lon))
    return found


def _all_crossings(conn: sqlite3.Connection) -> List[Crossing]:
    """The border stations, then the crossings that are only on record as a place."""
    found: List[Crossing] = []
    for slug, gid, name, others, text, hours, lat, lon in conn.execute(
        "SELECT slug, governorate_id, name_ar, dialect_aliases_json, contextual_header_ar, operating_window, lat, lon FROM pullman_terminals WHERE terminal_type = 'border_transit_hub' ORDER BY id;"
    ):
        names = [_what_it_is_called(n) for n in (re.sub(r"\(.*?\)|/.*", "", name), *json.loads(others or "[]"))]
        found.append(Crossing(slug, gid, _country_in(text), tuple(n for n in names if n and NEIGHBOUR_COUNTRIES.keys().isdisjoint(n)), lat, lon, is_restricted=hours.startswith("Restricted")))
    for slug, gid, name, name_en, text, text_en, lat, lon in conn.execute("SELECT slug, governorate_id, name_ar, name_en, summary_ar, summary_en, lat, lon FROM places WHERE name_ar LIKE 'معبر %' ORDER BY id;"):
        called, country = _what_it_is_called(name), _country_in(text)
        if country and called and not any(called in c.names for c in found):
            names = (called, _what_it_is_called(name_en))
            found.append(Crossing(slug, gid, country, names, lat, lon, place=(name, name_en, text, text_en)))
    return found


def _what_it_is_called(name: str) -> FrozenSet[str]:
    """ "المصنع" is what people call the crossing of Jdeidet Yabous."""
    return frozenset(w for w in split_words(name) if not _BORDER_RE.fullmatch(w) and w not in ("مركز", "الحدودي", "محطه"))


def _country_in(text: str) -> str:
    words = " ".join(split_words(text))
    return next((country for country, name in _IN_A_RECORD.items() if name in words), "")
