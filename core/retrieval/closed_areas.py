"""Places that are only in an area where travel is not advised, by any of the names a question may use.

An answer warns of the areas of the records it shows. "Is Umm Batna safe?" and "a hotel in Hadar" find no record there, so they came
without a word about Quneitra. The name in the question is enough to know the area.
"""

from __future__ import annotations

import re
import sqlite3
from functools import lru_cache
from typing import Any, Dict, Iterable, Iterator, List, NamedTuple, Optional, Set, Tuple

from core.ingress.common_words import is_plain_english
from core.nlu.lexicons import LATIN_ARTICLES, TOKEN_GOVERNORATE_ALIASES
from core.nlu.only_asks import words_left
from core.retrieval.lexicon import LexiconMatch, governorates_called, index_for, match_place_and_dish_names, match_shared_words, split_words, unjoined_forms
from core.retrieval.whole_name import consonants, names_a_kind_of_place
from core.safety.areas import is_reference_only

_ENDS_A_NAME_RE = re.compile(r"[()/–*?]|\s-\s|[,،]")  # "Sakkaia/Maximianopolis", "مدينة السلام (البعث)"
_QUARTER = frozenset({"حي", "quarter", "neighborhood", "neighbourhood", "district", "hay"})
_VILLAGE = frozenset({"بلده", "قريه", "ضيعه", "مدينه", "village", "town"})
_PLACES = ("places", "archaeological_sites", "faith_sites", "museums", "souqs_and_khans")
# A quarter of Idlib is called "الجامعة", "البلد" is short for the old town of Daraa, and "البعث" is a university, a lake, a dam and a town.
# Of the names of sights these words mean number, occupied, Roman, deaf and city
_EVERYDAY_WORDS = frozenset({"بلد", "بعث", "جامعه", "جسر", "كورنيش", "محطه", "ناعوره", "ثكنه", "نمره", "محتل", "رومانيان", "اطرش", "madinat"})
_ASKS_ALSO = frozenset({"امان", "امن", "امنه", "امين", "باص", "طريق", "الطريق", "طقس", "الطقس", "للعائلات", "كيلو", "بين", "يوم", "يومين", "مشوار"})  # besides the words of `words_left`
_BEFORE_A_VERB = frozenset({"شو", "ايش", "كيف", "وين", "ايمتي", "متي", "لازم", "ليش", "مين", "مصاري", "رح"})  # "كيف بحضر للرحلة": how do I prepare
_BEFORE_ITS_CITY = frozenset({"في", "in", "the", "old", "city", "of", "street", *_QUARTER}) | LATIN_ARTICLES
_MIN_LETTERS = 4


class ClosedAreas(NamedTuple):
    named: Dict[str, Tuple[str, ...]]  # by governorate, the words of a place that is nowhere else
    also_in: Set[str]  # where a place has the same name as the one asked about


def closed_areas_called(conn: sqlite3.Connection, text: str, *, says_where: bool = False) -> ClosedAreas:
    """Quneitra for "hotels in Umm Batna". As-Suwayda is only mentioned for "a hike near Shahba", which is also a name of Aleppo.

    With `says_where`, the question has a governorate too: "the market of Shahba in Aleppo".
    """
    words = split_words(text)
    found = [(name, {home}) for home, name in _homes_of_recorded_names(index_for(conn, _names_only_in_closed_areas), words)]
    known = [match for match in match_place_and_dish_names(conn, text) if not _is_a_short_word(match) and is_called_by_its_name(match, words)]
    found += [(match.matched_words, _homes(conn, match)) for match in (*known, *short_name_asked_about(conn, words))]
    found += [(name, {home}) for home, name in _homes_of_names_spelled_like(index_for(conn, _english_names_by_their_consonants), words)]
    only_there = [(name, homes) for name, homes in found if homes and all(is_reference_only(g) for g in homes)]
    elsewhere = {home for name, homes in only_there if _is_put_in_another_city(name, words) for home in homes}  # "Qanawat in Damascus"
    shared = [] if says_where else [{e.governorate_id for e in similar if is_called_by_its_name(e, words)} for _, _, similar in match_shared_words(conn, text)]
    also_in = {home for homes in shared if not all(is_reference_only(g) for g in homes) for home in homes if is_reference_only(home)}
    return ClosedAreas({home: name for name, homes in only_there for home in homes if home not in elsewhere}, also_in | elsewhere)


def short_name_asked_about(conn: sqlite3.Connection, words: List[str]) -> List[LexiconMatch]:
    """Jaba for "باص على جبا" and Hadar for "حضر أمان؟" and "قرية حضر".

    The dictionary takes so short a word for a name only on its own: "حضر حالك" means get ready.
    """
    rest = [w for w in words_left(" ".join(words)) if w not in _ASKS_ALSO and w not in _VILLAGE]
    places = [b for a, b in zip(words, words[1:]) if not _VILLAGE.isdisjoint(unjoined_forms(a))]
    if len(rest) == 1 and not _is_a_verb(rest[0], words):
        places += rest
    alone = {match.matched_words: match for word in places for form in unjoined_forms(word) for match in match_place_and_dish_names(conn, form)}
    return [match for match in alone.values() if _is_a_short_word(match)]


def _is_a_short_word(match: LexiconMatch) -> bool:
    return not match.matched_words[0].isascii() and len(match.canonical_ar) < _MIN_LETTERS


def _is_a_verb(word: str, words: List[str]) -> bool:
    before = words[words.index(word) - 1] if word in words[1:] else ""
    return before in _BEFORE_A_VERB and (word.startswith("ب") or before != "وين")


def _homes(conn: sqlite3.Connection, match: LexiconMatch) -> Set[str]:
    return governorates_called(conn, match, with_what_it_is_not=False) if match.is_place else set()


def is_called_by_its_name(match: LexiconMatch, words: List[str]) -> bool:
    """ "البلد" is the country, "الجسر" a bridge and "المطار" the airport. They are also short for "درعا البلد", "جسر الرئيس" and "حي المطار"."""
    name = [w.removeprefix("ال") for w in match.matched_words if w not in LATIN_ARTICLES]
    is_whole = "حي" not in split_words(match.canonical_ar) or is_said_to_be_a_quarter(match, words)
    return is_whole and not names_a_kind_of_place(name) and not _EVERYDAY_WORDS.issuperset(name)


def is_said_to_be_a_quarter(match: LexiconMatch, words: List[str]) -> bool:
    """ "القبو" is any cellar and "الشهداء" a square in Damascus. Only "حي القبو" is the quarter."""
    if "حي" in match.matched_words:
        return True
    start = _start_of(match.matched_words, words)
    if start is None:
        return False
    before = [w for w in words[:start] if w not in LATIN_ARTICLES][-1:]
    return any(not _QUARTER.isdisjoint(unjoined_forms(w)) for w in (*before, *words[start + len(match.matched_words):][:1]))


def _is_put_in_another_city(name: Tuple[str, ...], words: List[str]) -> bool:
    start = _start_of(name, words)
    rest = [w for w in words[start + len(name):] if w not in _BEFORE_ITS_CITY] if start is not None else []
    city = next((TOKEN_GOVERNORATE_ALIASES[form] for w in rest[:1] if w[0] not in "عل" for form in unjoined_forms(w) if form in TOKEN_GOVERNORATE_ALIASES), "")
    return bool(city) and not is_reference_only(city)


def _start_of(name: Tuple[str, ...], words: List[str]) -> Optional[int]:
    return next((i for i, word in enumerate(words) if name[0] in (*unjoined_forms(word), word.removeprefix("لل")) and tuple(words[i + 1:i + len(name)]) == name[1:]), None)


def _homes_of_recorded_names(names: Dict[Tuple[str, ...], List[str]], words: List[str]) -> Iterator[Tuple[str, Tuple[str, ...]]]:
    longest = max(map(len, names), default=0)
    for start, first in enumerate(words):
        for end in range(start + 1, min(len(words), start + longest) + 1):
            for form in {*unjoined_forms(first), first.removeprefix("لل")}:
                name = (form, *words[start + 1:end])
                yield from ((home, name) for home in names.get(name, ()))


def _homes_of_names_spelled_like(names: Dict[Tuple[str, ...], str], words: List[str]) -> Iterator[Tuple[str, Tuple[str, ...]]]:
    """Quneitra for "Um Batneh", but not for "I am beaten"."""
    for name in zip(words, words[1:]):
        if (home := names.get(tuple(map(consonants, name)))) and not all(map(is_plain_english, name)):
            yield home, name


@lru_cache(maxsize=4)
def _english_names_by_their_consonants(db_file: str, _mtime: float) -> Dict[Tuple[str, ...], str]:
    """Of the towns whose names have two words: one word without its vowels could be anything."""
    with sqlite3.connect(db_file) as conn:
        towns = conn.execute("SELECT canonical_en, governorate_id FROM syrian_lexicon WHERE target_table = 'places' AND category = 'neighborhood_nickname';").fetchall()
    keys = [(tuple(consonants(w) for w in split_words(name) if w not in LATIN_ARTICLES), home) for name, home in towns]
    elsewhere = {key for key, home in keys if not is_reference_only(home)}
    return {key: home for key, home in keys if is_reference_only(home) and len(key) == 2 and key not in elsewhere and len("".join(key)) >= _MIN_LETTERS}


@lru_cache(maxsize=4)
def _names_only_in_closed_areas(db_file: str, _mtime: float) -> Dict[Tuple[str, ...], List[str]]:
    """The names of sights with a word that is said of no other place, and that word alone: "معبد المشنف الروماني" and "المشنف"."""
    with sqlite3.connect(db_file) as conn:
        records = conn.execute("SELECT governorate_id, source_table, name_ar, name_en, summary_ar, summary_en FROM catalog_index;").fetchall()
        in_dictionary = conn.execute("SELECT governorate_id, target_table, canonical_ar, canonical_en, variants_json FROM syrian_lexicon;").fetchall()
    used_elsewhere = {_bare(word) for home, _, *texts in (*records, *in_dictionary) if not is_reference_only(home) for text in texts for word in split_words(text or "")}
    index: Dict[Tuple[str, ...], List[str]] = {}
    for home, table, name_ar, name_en, *_ in records:
        for name in _parts((name_ar, name_en)) if is_reference_only(home) and table in _PLACES else ():
            # "الخان العثماني" can be anywhere. Of "سد رويحينة" one word is said of no other place
            own = [word for word in name if _is_a_name(word) and _bare(word) not in used_elsewhere]
            alone = [(form,) for word in own if word[0] != "و" and _bare(word) not in _EVERYDAY_WORDS for form in (word, _bare(word))]
            for key in dict.fromkeys([*([name] if own else []), *alone]):
                if home not in index.setdefault(key, []):
                    index[key].append(home)
    return index


def _parts(names: Iterable[Any]) -> Iterator[Tuple[str, ...]]:
    return (part for name in names for text in _ENDS_A_NAME_RE.split(name or "") if (part := tuple(split_words(text))))


def _is_a_name(word: str) -> bool:
    return len(word) >= _MIN_LETTERS and (not is_plain_english(word) if word.isascii() else bool(words_left(word)))


def _bare(word: str) -> str:
    return word.removeprefix("ال")
