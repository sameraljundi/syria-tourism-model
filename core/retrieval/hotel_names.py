"""Hotels that a question calls by name, also by a shorter one: "أوتيل بولمان الشهباء", "Razzouk hotel in Latakia".

A hotel is called "فندق ومنتجع لاميرا" in its record and "أوتيل لاميرا" by a traveler. What counts are its own words, without
the kind of house, the city and the town, right beside a word for a hotel. "فندق بحلب" and "city hotel" name nothing.
"""

from __future__ import annotations

import sqlite3
from functools import lru_cache
from typing import Dict, FrozenSet, Iterator, List, NamedTuple, Sequence, Set, Tuple

from core.ingress.common_words import COMMON_WORDS
from core.ingress.english_words import is_english_word
from core.ingress.other_languages import lexicon_words
from core.nlu.lexicons import PLACE_KINDS
from core.nlu.quarters import EVERYDAY_WORDS
from core.nlu.stay_wishes import find_wishes
from core.retrieval.lexicon import BRACKETS_RE, GENERIC_WORDS, GOVERNORATE_KEYS, SITE_WORDS, index_for, match_place_and_dish_names, split_words
from core.retrieval.names import said_governorates, stems
from core.retrieval.nearness import is_place_name

Key = Tuple[str, ...]

# A house where people stay. Right beside one of these stands its name
_HOUSES = frozenset(split_words(
    "فندق أوتيل هوتيل منتجع نزل شاليه شاليهات فيلا مخيم هوستيل موتيل hotel hotels resort lodge guesthouse hostel motel villa chalet camp"
))
# What else a record adds to the kind of house: "Tourist Complex", "ومطعم ومسبح"
_MORE_OF_THE_KIND = frozenset(split_words(
    "مجمع سياحي السياحي الدولي بوتيكي البوتيكي سبا وسبا مطعم ومطعم مسبح ومسبح ومنتجع وفندق ومزرعة "
    "tourist tourism complex international boutique spa restaurant pool country club كانتري كلوب آند"
))
_FILLERS = frozenset("al el the of and at in a an".split())
_ASKED_ABOUT_A_HOTEL = frozenset(split_words(
    "سعر أسعار رقم تلفون هاتف عنوان موقع حجز price prices cost rate rates phone number telephone address location website book booking reservation open closed photos"
))
_BEFORE_A_PLACE = frozenset("in at of and a an في".split())
_MAX_WORDS = 5
_NO_NAME = GENERIC_WORDS | SITE_WORDS | EVERYDAY_WORDS | {w for kind in PLACE_KINDS for w in split_words(kind)} | {"qasr", "beit", "dar", "khan"}
_NEVER_A_NAME = frozenset("city new old good best nice hotel المدينة".split())  # "a city hotel"


class Hotel(NamedTuple):
    table: str
    slug: str
    governorate_id: str
    words: FrozenSet[str]  # all words of its names, without articles
    spelled: FrozenSet[str]  # and with them


def _is_house(word: str) -> bool:
    return word in _HOUSES or word.removeprefix("ال") in _HOUSES or not stems(word).isdisjoint(_HOUSES)  # "بفندق", "عفندق", "وللفندق"


def _bare(words: Sequence[str]) -> Key:
    """Without articles, so that "أوتيل الشهباء" is "فندق شهباء"."""
    return tuple(w[2:] if w.startswith("ال") and len(w) >= 5 else w for w in words if w not in _FILLERS)


def _own_words(name: str) -> List[str]:
    return [w for w in split_words(BRACKETS_RE.sub(" ", name)) if w not in _MORE_OF_THE_KIND and not _is_house(w)]


def _names_of(conn: sqlite3.Connection, name: str) -> Iterator[Key]:
    """ "Horizon Resort Ras al-Bassit" is ("horizon", "ras", "bassit") and ("horizon",)."""
    words = _own_words(name)
    for end in range(len(words), 0, -1):
        behind = words[end:]
        if behind and not (tuple(behind) in GOVERNORATE_KEYS or is_place_name(conn, behind)):
            continue
        key = _bare(words[:end])
        if key and _is_a_name(conn, words[:end], key):
            yield key


def _is_a_name(conn: sqlite3.Connection, words: List[str], key: Key) -> bool:
    if tuple(words) in GOVERNORATE_KEYS or key in GOVERNORATE_KEYS or is_place_name(conn, words):
        return False  # "فندق تدمر" is any hotel in Palmyra
    if find_wishes(" ".join(words)):
        return False  # "sea view hotel in Latakia" is any hotel with a sea view
    return len(key) > 1 or len(key[0]) >= 3 and key[0] not in _NEVER_A_NAME


@lru_cache(maxsize=4)
def _hotel_index(db_file: str, _mtime: float) -> Dict[Key, List[Hotel]]:
    index: Dict[Key, List[Hotel]] = {}
    with sqlite3.connect(db_file) as conn:
        rows = [
            (table, *row)
            for table in ("stays_v2", "stays_guide")
            for row in conn.execute(f"SELECT slug, governorate_id, name_ar, name_en FROM {table} WHERE governorate_id != 'nationwide';")
            if not row[0].startswith(("platform_", "profile_"))
        ]
        for table, slug, governorate, name_ar, name_en in rows:
            spelled = frozenset(split_words(f"{name_ar} {name_en}"))
            for key in {key for name in (name_ar, name_en) for key in _names_of(conn, name or "")}:
                known = index.setdefault(key, [])
                # "Apamea" of Damascus and of Latakia are two hotels, but one hotel can have a record in both tables
                if not any(h.governorate_id == governorate and h.table != table for h in known):
                    known.append(Hotel(table, slug, governorate, frozenset(_bare(list(spelled))), spelled))
    return index


def find_hotels(conn: sqlite3.Connection, question: str, subject_words: Sequence[str]) -> Tuple[List[str], List[Hotel]]:
    """The words of the question that are the name, and the hotels with this name, in every governorate that the question allows.

    `subject_words` are those that say what the question is about. One of them beside the name makes it another name:
    "فندق نور الدين" is not "فندق النور".
    """
    index = index_for(conn, _hotel_index)
    words = split_words(question)
    subject = {w for word in subject_words for w in _bare(split_words(word))}
    in_names = {w for hotels in index.values() for h in hotels for w in h.words} - {"near"}  # "Sky Near Hotel"
    best: Tuple[List[str], List[Hotel]] = ([], [])
    best_fit = (0, 0)
    for start, end in _spans(words):
        span = words[start:end]
        if span[0] in _BEFORE_A_PLACE or span[-1] in _FILLERS:
            continue  # "hotel in Shahba" is not "Shahba hotel"
        beside = [w for w in _bare([*words[max(0, start - 1) : start], *words[end : end + 1]]) if w in subject and not _is_filling(w)]
        # "near" and "price" are no part of a name, "royal" and "golden" are in names of the records
        beside = [w for w in beside if not (_is_a_town(conn, w) or find_wishes(w) or is_english_word(w) and w not in in_names)]
        hotels = [h for h in index.get(_bare(span), []) if h.words.issuperset(beside) and (len(span) > 1 or _is_spelled(span[0], h))]
        if len(span) == 1 and not _NO_NAME.isdisjoint((span[0], *_bare(span))) and not _is_all(conn, subject, words, span):
            continue  # "وين القصر؟" and "a palace hotel with a view"
        if not hotels:
            continue
        said = said_governorates(question, {stem for word in span for stem in stems(word)})
        if said:
            hotels = [h for h in hotels if h.governorate_id in said]
        # "Francis Hotel Wadi al-Nasara" is not "Al-Wadi Hotel"
        fit = (len(span), max((len(h.words.intersection(_bare(words))) for h in hotels), default=0))
        if hotels and fit > best_fit:
            best, best_fit = (span, hotels), fit
    return best if best[0] else _find_by_a_part(conn, question, subject, in_names)


def _find_by_a_part(conn: sqlite3.Connection, question: str, subject: Set[str], in_names: Set[str]) -> Tuple[List[str], List[Hotel]]:
    """ "Shahbandar hotel" for "Al Shahbandar Palace Hotel": a word that only one hotel has, in letters that no English word has."""
    words = split_words(question)
    beside = [words[n] for i, w in enumerate(words) if w == "hotel" for n in (i - 1, i + 1) if 0 <= n < len(words)]
    telling = [w for w in beside if w in subject & in_names and w.isascii() and not is_english_word(w) and not _is_filling(w) and not _is_a_town(conn, w)]
    telling = [w for w in telling if w not in _NO_NAME and not match_place_and_dish_names(conn, w)]
    if not telling:
        return [], []
    said = said_governorates(question, set(telling))
    all_hotels = {(h.table, h.slug): h for hotels in index_for(conn, _hotel_index).values() for h in hotels if not said or h.governorate_id in said}
    found = [h for h in all_hotels.values() if h.words.issuperset(telling)]
    return (telling, found) if len(found) == 1 else ([], [])


def find_unknown_hotel(conn: sqlite3.Connection, question: str, subject_words: Sequence[str]) -> str:
    """ "hilton" in "Hilton hotel in Aleppo", for a question in English. "Romantic hotel" and "Tadmor hotel" name none.

    The guide knows a Hilton in the governorate of Idlib only.
    """
    words = split_words(question)
    said = said_governorates(question, set())
    here = {w for hotels in index_for(conn, _hotel_index).values() for h in hotels if not said or h.governorate_id in said for w in h.words}
    subject = {w for word in subject_words for w in split_words(word)} - here
    for before, house in zip(words, words[1:]):
        if house == "hotel" and before in subject and len(before) > 3 and before.isascii() and before.isalpha():
            is_known = before in ("damascene", "aleppine") or is_english_word(before) or before in COMMON_WORDS or before in lexicon_words() or _is_a_town(conn, before) or _is_filling(before)
            if not is_known and not match_place_and_dish_names(conn, before):
                return before
    return ""


def _is_spelled(word: str, hotel: Hotel) -> bool:
    """ "فندق الشاهين" is "فندق شاهين", but "فندق صالح للعائلات" is a suitable hotel and not "فندق الصالح"."""
    return word in hotel.spelled or word.startswith("ال") and word[2:] in hotel.spelled


def _is_a_town(conn: sqlite3.Connection, word: str) -> bool:
    return any((form,) in GOVERNORATE_KEYS or is_place_name(conn, [form]) for form in (word, f"ال{word}", *stems(word)))


def _is_all(conn: sqlite3.Connection, subject: Set[str], words: List[str], span: List[str]) -> bool:
    """True when the question holds nothing but the name, the word for a hotel and a place."""
    return all(w in _bare(span) or w in _ASKED_ABOUT_A_HOTEL or _is_filling(w) or _is_a_town(conn, w) for w in _bare(words) if w in subject)


def _spans(words: List[str]) -> Iterator[Tuple[int, int]]:
    """Start and end of what can be a name, the longest first on each side of a word for a hotel."""
    houses = [i for i, w in enumerate(words) if _is_house(w)]
    for i in houses:
        start = next((n for n in range(i + 1, len(words)) if not _is_filling(words[n])), len(words))
        for end in range(min(len(words), start + _MAX_WORDS), start, -1):
            yield start, end
        if words[i].isascii():
            end = next((n for n in range(i, 0, -1) if not _is_filling(words[n - 1])), 0)
            for start in range(max(0, end - _MAX_WORDS), end):
                yield start, end
    # "does Khan Al-Tahhan have a pool?", "price of Beit Wakil"
    if not houses and (find_wishes(" ".join(words)) or not _ASKED_ABOUT_A_HOTEL.isdisjoint(words)):
        for size in range(_MAX_WORDS, 1, -1):
            for start in range(len(words) - size + 1):
                if len(_bare(words[start : start + size])) > 1:
                    yield start, start + size


def _is_filling(word: str) -> bool:
    return word in _MORE_OF_THE_KIND or word in ("the", "and") or _is_house(word)
