"""Finds the sight that an English message names in another spelling: "Souk al-Hamidiyeh" is "Al-Hamidiyah Souq" in the records.

Arabic names have no fixed English spelling, and no list can hold every one. Two spellings are one name when they have the same
consonants and nearly the same vowels, and when both say what kind of place it is. The message is then read with the recorded name.
"""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from difflib import SequenceMatcher, get_close_matches
from functools import lru_cache
from itertools import combinations
from typing import Collection, Dict, FrozenSet, Iterable, Iterator, List, NamedTuple, Optional, Tuple

from core.governorates import GOVERNORATE_NAMES
from core.ingress.english_spelling import is_known
from core.nlu.lexicons import TOKEN_GOVERNORATE_ALIASES
from core.retrieval.lexicon import BRACKETS_RE, IMPORTED_TRUST_TIERS, VERIFIED_TRUST_TIER
from core.retrieval.names import ENGLISH_KINDS, SIGHT_TABLES

_KINDS = {
    spelling: kind
    for kind, spellings in {
        "souq": "souq souk souks souqs suq sooq market markets bazaar bazar",
        "citadel": "citadel castle fortress fort qalat qalaat qala qalaa qalet kalaat kalat kala kalaa",
        "mosque": "mosque masjid jami jamea",
        "church": "church chapel cathedral basilica kanisat",
        "monastery": "monastery convent deir",
        "tomb": "tomb mausoleum shrine grave maqam",
        "mount": "mount mountain mt jabal jebel djebel",
        "station": "station railway",
        "khan": "khan caravanserai",
        "hammam": "hammam hamam hamman bath baths bathhouse",
        "palace": "palace qasr kasr",
        "house": "house beit bayt",
        "gate": "gate bab",
        "museum": "museum",
        "temple": "temple",
        "complex": "complex",
    }.items()
    for spelling in spellings.split()
}
_FILLERS = frozenset("al el il ul an as ash ar at ad ed ez az es the of in at and de des du la le s".split())
_LETTERS = (("kh", "x"), ("gh", "g"), ("sh", "$"), ("ch", "$"), ("dj", "j"), ("th", "t"), ("dh", "d"), ("ph", "f"), ("q", "k"), ("c", "k"), ("p", "b"))
_WORD_RE = re.compile(r"[a-z]+")
_TOKEN_RE = re.compile(r"(?<!\w)[A-Za-z][A-Za-z'’‘`]*(?!\w)")  # not in "sou2"
_SALADIN_RE = re.compile(r"\bsalah(?: |-)?(?:al|el|ed|ad|eddin|uddin)?(?: |-)?d+[ie]+n\b", re.I)
_SAINT_RE = re.compile(r"\b(?:st|mar)\b\.?", re.I)
_ST_RE = re.compile(r"\bst\.? +(?=([a-z]+))", re.I)
_PARTS_RE = re.compile(r"\s[-—–]\s|\s?&\s?|\s/\s")
_CITIES = frozenset(word for names in GOVERNORATE_NAMES.values() for word in _WORD_RE.findall(names[1].lower()))
_CITY_OF = {re.sub(r"(\w)\1+", r"\1", names[1].lower()): names[1] for names in GOVERNORATE_NAMES.values()}
# "Dar'a" and "Hamah". "Dara" can be Ain Dara, and Al-Hamah is a town near Damascus
_CITY_RE = re.compile(r"(?<!\w)(?<!\bal[ -])(?<!\bel[ -])(?:[A-Za-z]+['’‘`][A-Za-z]+|[A-Za-z]+a(?=h))h?(?!\w)", re.I)
_OF_A_CITY_RE = re.compile(rf",?\s+(?:(?:of|in)\s+)?(?:{'|'.join(sorted(_CITIES - {'al', 'as', 'ez'}))})$", re.I)
_MOST_WORDS = 8
_FEWEST_CONSONANTS = 3
_ALIKE = 0.7
_ONE_WORD_ALIKE = 0.93
_WORD_ALIKE = 0.8

Key = Tuple[str, ...]


class _Name(NamedTuple):
    text: str
    words: str  # without the kind of place, for comparing the vowels
    rank: int


def _plain(word: str) -> str:
    return re.sub(r"(\w)\1+", r"\1", re.sub(r"['’‘`]", "", word.lower()))


def _sounds(word: str) -> str:
    for letters, sound in _LETTERS:
        word = word.replace(letters, sound)
    return re.sub(r"(\w)\1+", r"\1", word)


def _consonants(word: str) -> str:
    """ "hmd" for "Hamidiyeh" and "Hamidieh". A vowel at the start counts, whichever it is: "Omayyad"."""
    word = _sounds(word)
    rest = re.sub(r"[aeiouy]|w(?![aeiouy])|h$", "", word[1:])
    return ("a" if word[0] in "aeiou" else word[0]) + (rest.removesuffix("s") if len(word) >= 8 else rest)  # "Chevalier"


def _kind(word: str) -> Optional[str]:
    return _KINDS.get(re.sub(r"['’‘`]", "", word.lower()))


def _split(text: str) -> List[str]:
    return [w for w in _TOKEN_RE.findall(_SAINT_RE.sub("Saint", _SALADIN_RE.sub("Saladin", text))) if w.lower() not in _FILLERS]


def _key(words: List[str], kinds: Iterable[str]) -> Key:
    return tuple(sorted([*(f"<{kind}>" for kind in kinds), *(_consonants(_plain(w)) for w in words if not _kind(w))]))


def _kinds(words: List[str]) -> FrozenSet[str]:
    return frozenset(kind for w in words if (kind := _kind(w)))


def _keys(words: List[str]) -> Iterator[Key]:
    """A recorded name also without what kind of place it is, where two other words are left. A mountain and a place with a bare name need only one."""
    kinds = sorted(_kinds(words))
    for size in range(len(kinds) + 1):
        for some in combinations(kinds, size):
            if some or len(words) - len(kinds) >= 2 or kinds in ([], ["mount"]):
                yield _key(words, some)


def _letters(words: List[str]) -> str:
    return " ".join(sorted((_sounds(_plain(w)) for w in words if not _kind(w)), key=_consonants))


@lru_cache(maxsize=4)
def _index(db_path: str) -> Dict[Key, List[_Name]]:
    marks = ", ".join("?" for _ in SIGHT_TABLES)
    with closing(sqlite3.connect(db_path)) as conn:
        rows = conn.execute(
            "SELECT c.name_en, p.trust_tier FROM catalog_index c LEFT JOIN places p ON c.source_table = 'places' AND p.slug = c.slug "
            f"WHERE c.category != 'governorate_hub' AND c.source_table IN ({marks}) ORDER BY c.id;",
            SIGHT_TABLES,
        ).fetchall()
        towns = conn.execute(f"SELECT canonical_en, variants_json FROM syrian_lexicon WHERE target_table = 'places' AND category IN ('neighborhood_nickname', 'stt_orthographic');").fetchall()
    index: Dict[Key, List[_Name]] = {}
    for name, variants in towns:
        for text in dict.fromkeys([_OF_A_CITY_RE.sub("", BRACKETS_RE.sub(" ", name or "").strip()), *(v for v in json.loads(variants) if re.fullmatch(r"[A-Za-z' -]+", v))]):
            words = _split(text)
            if words and not _kinds(words) and _CITIES.isdisjoint(w.lower() for w in words):
                index.setdefault(_key(words, ()), []).append(_Name(text, _letters(words), -1))
    for name, tier in rows:
        rank = 0 if tier == VERIFIED_TRUST_TIER else 2 if tier in IMPORTED_TRUST_TIERS else 1
        for part in (BRACKETS_RE.sub(" ", name or ""), *(b.strip("()") for b in BRACKETS_RE.findall(name or ""))):
            for text in dict.fromkeys([part, *_PARTS_RE.split(part)]):
                text = " ".join(text.split())
                for text in dict.fromkeys([text, _OF_A_CITY_RE.sub("", text)]):  # "Citadel of Tartus" and "Umayyad Mosque"
                    words = _split(text)
                    if words and not (len(words) == 1 and (_kind(words[0]) or words[0].lower() in _CITIES)):
                        for key in _keys(words):
                            if key[0][0] != "<" and not _CITIES.isdisjoint(w.lower() for w in words):
                                continue  # "naar Hama" is Dutch and not "Nuri, Hama"
                            index.setdefault(key, []).append(_Name(text, _letters(words), rank))
    return index


@lru_cache(maxsize=4)
def _words_of_names(db_path: str) -> List[FrozenSet[str]]:
    with closing(sqlite3.connect(db_path)) as conn:
        return [frozenset(w.lower() for w in _split(name or "")) for (name,) in conn.execute("SELECT name_en FROM catalog_index;")]


@lru_cache(maxsize=4)
def _words_of(spellings: FrozenSet[str]) -> FrozenSet[str]:
    return frozenset(word for spelling in spellings for word in spelling.split())


@lru_cache(maxsize=4)
def _saints(db_path: str) -> Tuple[FrozenSet[str], List[str]]:
    """Who is called "Saint" in a name of the records, and the names that have "St." themselves."""
    with closing(sqlite3.connect(db_path)) as conn:
        names = [(name or "").lower() for (name,) in conn.execute("SELECT name_en FROM catalog_index;")]
    return frozenset(re.findall(r"\bsaints? ([a-z]+)", " ".join(names))), [name for name in names if _ST_RE.search(name)]


def with_recorded_names(text: str, in_dictionary: FrozenSet[str], *, db_path: str) -> Tuple[str, str]:
    """`text` with the recorded spelling of the sight that it names, and that name. `text` itself when it names none or already has that spelling.

    `in_dictionary` are the spellings that the search knows. Without a word for the kind of place they can be a town: "Sayyida Zaynab".
    """
    tokens = list(_TOKEN_RE.finditer(text))
    index = _index(db_path)
    for size in range(min(_MOST_WORDS, len(tokens)), 0, -1):
        for start in range(len(tokens) - size + 1):
            span = tokens[start : start + size]
            if span[0][0].lower() in _FILLERS - {"al", "el"} or span[-1][0].lower() in _FILLERS:
                continue
            typed = text[span[0].start() : span[-1].end()]
            if re.search(r"[^\w\s'’‘`-]", typed):
                continue  # two parts of a sentence
            words = _split(typed)
            if not _kinds(words) and " ".join(w.lower() for w in _WORD_RE.findall(typed.lower())) in in_dictionary:
                continue
            if name := _recorded(words, index, _words_of(in_dictionary)):
                said = {w.lower() for w in words}
                if any(said <= other for other in _words_of_names(db_path)):
                    return text, ""  # "Ain Diwar" is not "Ain Dara"
                return f"{text[: span[0].start()]}{name}{text[span[-1].end() :]}", name
    text_with_cities = _CITY_RE.sub(lambda word: _CITY_OF.get(_plain(word[0]).removesuffix("h"), word[0]), text)
    saints, with_st = _saints(db_path)
    with_saints = _ST_RE.sub(lambda st: "Saint " if st[1].lower() in saints else st[0], text_with_cities)  # not "Baghdad St near"
    return text_with_cities if any(name in text.lower() for name in with_st) else with_saints, ""


def _recorded(words: List[str], index: Dict[Key, List[_Name]], in_dictionary: Collection[str]) -> Optional[str]:
    others = [w.lower() for w in words if not _kind(w)]
    names = [w for w in others if not is_known(w) or w in TOKEN_GOVERNORATE_ALIASES]
    if not others or len(words) == 1 and others[0] in in_dictionary:
        return None  # "a museum in the castle", and "kibbeh halabiyyeh", which is from Aleppo and not from Halabiye
    asked = _letters(words)
    same_consonants = [name for name in index.get(_key(words, _kinds(words)), ()) if len(words) > 1 or name.rank < 2]
    if not same_consonants or any(_says_the_same(words, name.text) for name in same_consonants):
        return None
    said = " ".join(words).lower()
    found = [(SequenceMatcher(None, asked, name.words).ratio(), SequenceMatcher(None, said, name.text.lower()).ratio(), -name.rank, name) for name in same_consonants]
    alike, _, _, best = max(found, key=lambda f: f[:3])
    recorded: FrozenSet[str] = frozenset(w.lower() for w in _split(best.text))
    other_words = [w for w in others if w not in recorded]
    if not other_words and ENGLISH_KINDS.issuperset(w.lower() for w in [*words, *_split(best.text)] if _kind(w)):
        return None  # the search knows that a castle is a citadel
    if other_words and sum(len(_consonants(_plain(w))) for w in names) < _FEWEST_CONSONANTS:
        return None  # "old market"
    if any(w not in names and not get_close_matches(w, recorded, 1, _WORD_ALIKE) for w in other_words):
        return None  # "price" is an English word and not "Park", "chevalier" is nearly the recorded word
    if not _kinds(words) and other_words and all(w in in_dictionary for w in other_words):
        return None  # "hay al raml" is not "hay al rumayla"
    is_it = not other_words or alike >= (_ALIKE if len(words) > 1 else _ONE_WORD_ALIKE) and any(w in names for w in other_words)
    if not is_it:
        return None
    return best.text if _kinds(words) else _without_kind(best.text)


def _without_kind(name: str) -> str:
    """ "Sayyidah Zaynab" of "Sayyidah Zaynab Mosque and Shrine"."""
    tokens = [t for t in _TOKEN_RE.finditer(name) if t[0].lower() not in _FILLERS and not _kind(t[0])]
    return name[tokens[0].start() : tokens[-1].end()]


def _says_the_same(words: List[str], name: str) -> bool:
    return {w.lower() for w in words} <= {w.lower() for w in _split(name)}
