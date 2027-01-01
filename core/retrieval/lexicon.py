"""Dictionary lookup over `syrian_lexicon` and `syrian_street_slang`.

The dictionary helps in two ways, and its rows are never shown as places:
- `match_place_and_dish_names` turns a spelling variant ("qal3et el 7osn", "بني اميه")
  into the canonical name that the place and dish tables use.
- `explain_word` answers questions about the meaning of a word ("شو يعني تكرم عينك؟").
"""

from __future__ import annotations

import json
import re
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, NamedTuple, Optional, Set, Tuple

from core.governorates import GOVERNORATE_NAMES
from core.nlu.lexicons import GENERIC_SUBJECT_STOPWORDS, NAMED_VENUE_HEADS
from core.nlu.quarters import is_a_name_here
from search_geo.arabic_normalizer import ARABIC_STOPWORDS, normalize_arabic, strip_proclitic_token

_NAME_CATEGORIES = (
    "arabizi", "stt_orthographic", "neighborhood_nickname", "homonym_trap", "food_dish", "activity_craft",
)
_CATEGORIES_OF_PLACES = ("arabizi", "stt_orthographic", "neighborhood_nickname")
_MAX_VARIANT_WORDS = 6
_SHORT = 4  # "كسب" is a town and also "he won"
_JOINED_LETTERS = "بعلو"
VERIFIED_TRUST_TIER = "T1_OFFICIAL_VERIFIED"  # Only here does `places.aliases_ar` list other names of the place
# Bulk imports: short entries that say nothing about UNESCO status or war damage
IMPORTED_TRUST_TIERS = frozenset({"SOURCE_SYRIAN_ZONE", "SOURCE_PLEIADES"})
_LANGUAGE_TAG_RE = re.compile(r"\s*\((?:(?:fr|tr|en|de|es)(?:/(?:fr|tr|en|de|es))*|hist\.)\)\s*$")
BRACKETS_RE = re.compile(r"\([^)]*\)")
_WORD_SPLIT_RE = re.compile(r"[^0-9a-z\u00c0-\u024f\u0621-\u064a]+")
_MEANING_QUESTION_RE = re.compile(
    r"(?:^| )(?:شو|ايش|وش|اش|ما|ماذا) (?:يعني|بيعني|بتعني|تعني|معني|معنا|معنات|قصدهم)(?: ب| كلمه| عباره)?(?= )"
    r"|(?:^| )(?:معني|معنا) (?:كلمه|عباره)(?= )"
    r"|what does (?P<en>.+?) mean|(?:the )?meaning of"
)


class LexiconMatch(NamedTuple):
    """A dictionary entry whose spelling variant appears in the question."""

    canonical_ar: str
    canonical_en: str
    governorate_id: str
    category: str
    matched_words: Tuple[str, ...]
    is_place: bool = False  # a town, quarter or sight


class WordMeaning(NamedTuple):
    """A dictionary or slang entry explained for the traveler."""

    source_table: str
    slug: str
    canonical_ar: str
    meaning_en: str
    note_ar: str


# One of these words alone never names a place ("حمام", "كراج", "شارع")
GENERIC_WORDS = {
    normalize_arabic(w, unify_teh_marbuta=True)
    for w in (GENERIC_SUBJECT_STOPWORDS | ARABIC_STOPWORDS | set(NAMED_VENUE_HEADS))
}


# They say what kind of place a name stands for, not which one
SITE_WORDS = {
    normalize_arabic(w, unify_teh_marbuta=True)
    for w in ("في", "موقع", "الموقع", "مدينة", "مملكة", "آثار", "الأثري", "الأثرية", "القديم", "القديمة",
              "archaeological", "site", "ancient", "city", "town", "kingdom")
}


def split_words(text: str) -> List[str]:
    norm = normalize_arabic(text, unify_teh_marbuta=True)
    return [w for w in _WORD_SPLIT_RE.split(norm) if w]


def _variant_key(variant: str) -> Tuple[str, ...]:
    return tuple(split_words(_LANGUAGE_TAG_RE.sub("", variant.lower())))


# "Aleppo" on its own is the governorate, never the dish or souq that lists it as a variant
GOVERNORATE_KEYS = {_variant_key(name) for names in GOVERNORATE_NAMES.values() for name in names}


@lru_cache(maxsize=4)
def _name_index(db_file: str, _mtime: float) -> Dict[Tuple[str, ...], List[LexiconMatch]]:
    index: Dict[Tuple[str, ...], List[LexiconMatch]] = {}
    ph = ", ".join("?" for _ in _NAME_CATEGORIES)
    with sqlite3.connect(db_file) as conn:
        rows = conn.execute(
            f"SELECT canonical_ar, canonical_en, governorate_id, category, variants_json, target_table FROM syrian_lexicon WHERE category IN ({ph}) ORDER BY id;",
            _NAME_CATEGORIES,
        ).fetchall()
    for canonical_ar, canonical_en, gov, category, variants_json, table in rows:
        is_place = table == "places" and category in _CATEGORIES_OF_PLACES
        if normalize_arabic(canonical_ar, unify_teh_marbuta=True) in GENERIC_WORDS:
            continue
        for key in {_variant_key(v) for v in [canonical_ar, *json.loads(variants_json or "[]")]}:
            if not key or len(key) > _MAX_VARIANT_WORDS:
                continue
            if len(key) == 1 and key[0] in GENERIC_WORDS:
                continue
            # Of the short variants, many are fragments ("رود" for "يبرود"). `_longest_names` limits the real names
            if len(key) == 1 and len(key[0]) < _SHORT and (key != _variant_key(canonical_ar) or key in GOVERNORATE_KEYS):
                continue
            if key in GOVERNORATE_KEYS and _variant_key(canonical_ar) not in GOVERNORATE_KEYS:
                continue
            index.setdefault(key, []).append(LexiconMatch(canonical_ar, canonical_en, gov, category, key, is_place))
    return index


def index_for(conn: sqlite3.Connection, build: Callable[[str, float], Dict[Tuple[str, ...], List[Any]]]) -> Dict[Tuple[str, ...], List[Any]]:
    """The name index that `build` makes, kept in memory until the database file changes."""
    db_file = str(conn.execute("PRAGMA database_list;").fetchone()[2])
    try:
        return build(db_file, Path(db_file).stat().st_mtime)
    except (OSError, sqlite3.OperationalError):
        return {}


def unjoined_forms(word: str) -> Tuple[str, ...]:
    """The word as written, and without a preposition or "and" joined to it ("بسويدا", "عالرقة")."""
    word = normalize_arabic(word, unify_teh_marbuta=True)
    bare = normalize_arabic(strip_proclitic_token(word), unify_teh_marbuta=True)
    return word, bare, word[1:] if word[0] in _JOINED_LETTERS and len(word) > 2 else word


def _longest_names(index: Dict[Tuple[str, ...], List[Any]], text: str) -> Iterator[List[Any]]:
    """Entries of the names in `text`, longest names first; each word of the text belongs to one name only.

    A name of less than four letters counts only when the text is about nothing else ("وين كسب؟").
    """
    words = split_words(text)
    forms = [unjoined_forms(w) for w in words]
    alone = sum(w not in GENERIC_WORDS for w in words) == 1
    used = [False] * len(words)
    longest = max(map(len, index), default=0)
    for size in range(min(longest, len(words)), 0, -1):
        for start in range(len(words) - size + 1):
            if any(used[start : start + size]):
                continue
            rest = tuple(words[start + 1 : start + size])
            key = next((k for w in forms[start] if (k := (w, *rest)) in index), None)
            if key and (alone or size > 1 or len(key[0]) >= _SHORT) and (size > 1 or is_a_name_here(words, start)):
                used[start : start + size] = [True] * size
                yield index[key]


def match_place_and_dish_names(conn: sqlite3.Connection, text: str) -> List[LexiconMatch]:
    """Return the longest dictionary names in `text`, one canonical name per matched stretch of words."""
    out: List[LexiconMatch] = []
    for entries in _longest_names(index_for(conn, _name_index), text):
        if len({e.canonical_ar for e in entries}) > 1 and len(entries[0].matched_words) == 1:
            entries = [e for e in entries if _variant_key(e.canonical_ar) == e.matched_words] or entries[:1]
        seen = {m.canonical_ar for m in out}
        out.extend({e.canonical_ar: e for e in reversed(entries[:2]) if e.canonical_ar not in seen}.values())
    return out


def governorates_called(conn: sqlite3.Connection, match: LexiconMatch, *, with_what_it_is_not: bool = True) -> Set[str]:
    """Every governorate with a place of this name: "القصور" is a quarter of Hama, Idlib and Deir ez-Zor.

    Without what it is not, Arwad Island is only in Tartus. The entry for the Jazira region, which is no island, has that name too.
    """
    index = index_for(conn, _name_index)
    same = [e for name in (match.canonical_ar, match.canonical_en) for e in index.get(_variant_key(name), ())]
    return {match.governorate_id, *(e.governorate_id for e in same if e.is_place or with_what_it_is_not and e.category == "homonym_trap")}


def _loose_spelling(word: str) -> str:
    """Travelers write "الشهباء" (Aleppo) and "شهبا" (a town in As-Suwayda) the same way."""
    return word.removeprefix("ال").removesuffix("ء")


@lru_cache(maxsize=4)
def _shared_word_index(db_file: str, mtime: float) -> Dict[Tuple[str, ...], List[LexiconMatch]]:
    """Dictionary entries by one loosely spelled word, only for words that name places in several governorates."""
    index: Dict[Tuple[str, ...], List[LexiconMatch]] = {}
    for key, entries in _name_index(db_file, mtime).items():
        if len(key) == 1:
            places = [e for e in entries if e.category != "food_dish" and e.governorate_id in GOVERNORATE_NAMES]
            index.setdefault((_loose_spelling(key[0]),), []).extend(places)
    return {key: entries for key, entries in index.items() if len({e.governorate_id for e in entries}) > 1}


def match_shared_words(conn: sqlite3.Connection, text: str) -> Iterator[Tuple[str, List[LexiconMatch], List[LexiconMatch]]]:
    """Words of `text` that name places in several governorates: the word, its entries as spelled, all its entries."""
    shared = index_for(conn, _shared_word_index)
    for spelled in _longest_names(index_for(conn, _name_index), text):
        word = spelled[0].matched_words
        if len(word) == 1 and (similar := shared.get((_loose_spelling(word[0]),))):
            yield word[0], [e for e in spelled if e in similar], similar


@lru_cache(maxsize=4)
def _verified_place_index(db_file: str, _mtime: float) -> Dict[Tuple[str, ...], List[str]]:
    index: Dict[Tuple[str, ...], List[str]] = {}
    with sqlite3.connect(db_file) as conn:
        rows = conn.execute(
            "SELECT slug, name_ar, aliases_ar FROM places WHERE trust_tier = ? AND category != 'governorate_hub' ORDER BY id;",
            (VERIFIED_TRUST_TIER,),
        ).fetchall()
    names = [(slug, *found) for slug, name_ar, aliases_ar in rows for found in record_names(name_ar, (aliases_ar or "").split("|"))]
    # A record that owns the name comes before one that only lists it ("قصر الحير الغربي")
    for slug, key, _ in sorted(names, key=lambda n: not n[2]):
        if slug not in index.setdefault(key, []):
            index[key].append(slug)
    return index


def match_verified_places(conn: sqlite3.Connection, text: str) -> List[str]:
    """Slugs of the verified `places` records that `text` calls by their name or one of their listed aliases."""
    found = (entries[0] for entries in _longest_names(index_for(conn, _verified_place_index), text))
    return list(dict.fromkeys(found))


def record_names(name_ar: str, aliases: Iterable[str] = ()) -> List[Tuple[Tuple[str, ...], bool]]:
    """The word sequences that name a record, and whether each is the record's own name.

    Own names are `name_ar`, with and without the part in brackets, and aliases made of its words ("تدمر" for
    "موقع تدمر الأثري"). Other aliases can be places of their own ("سوق البزورية" on the record of a khan there).
    A single short or generic word ("آثار", "الجامع") is not a name on its own.
    """
    keys = {_variant_key(name_ar): True, _variant_key(BRACKETS_RE.sub(" ", name_ar)): True}
    own_words = {w.removeprefix("ال") for w in split_words(name_ar)}
    for alias in aliases:
        key = _variant_key(alias)
        keys.setdefault(key, {w.removeprefix("ال") for w in key} <= own_words)
    return [
        (k, is_own) for k, is_own in keys.items()
        if k and k not in GOVERNORATE_KEYS
        and not (len(k) == 1 and (len(k[0]) < 4 or k[0] in GENERIC_WORDS))
    ]


def site_names(name_ar: str, aliases: Iterable[str] = ()) -> Dict[Tuple[str, ...], bool]:
    """`record_names`, also for the part in brackets and without words like "site" or "ancient city".

    Two records of one place agree on one of these: "الموقع الأثري في تدمر" and "موقع تدمر الأثري (عروس البادية)".
    """
    names = dict(record_names(name_ar, aliases))
    for part in BRACKETS_RE.findall(name_ar):
        names.update((key, True) for key, _ in record_names(part.strip("()")) if key not in names)
    for key, is_own in list(names.items()):
        bare = tuple(w for w in key if w not in SITE_WORDS)
        if bare and bare != key:
            names.update((k, is_own) for k, _ in record_names(" ".join(bare)) if k not in names)
    return names


def find_name(key: Tuple[str, ...], text: str) -> bool:
    """True when `text` contains the words of `key` in order. The first may carry a prefix ("بتدمر")."""
    words = split_words(text)
    for start in range(len(words) - len(key) + 1):
        if tuple(words[start + 1 : start + len(key)]) != key[1:]:
            continue
        first = words[start]
        if key[0] in (first, normalize_arabic(strip_proclitic_token(first), unify_teh_marbuta=True)):
            return True
    return False


def explain_word(conn: sqlite3.Connection, text: str, limit: int = 2) -> Optional[List[WordMeaning]]:
    """Answer "what does X mean". Returns None when the question is not about a word's meaning."""
    padded = f" {' '.join(split_words(text))} "
    if not _MEANING_QUESTION_RE.search(padded):
        return None
    # Look up the word asked about, not the words that ask ("يعني" is a dictionary entry too)
    padded = f" {_MEANING_QUESTION_RE.sub(lambda m: ' ' + (m.group('en') or '') + ' ', padded).strip()} "
    hits: List[Tuple[int, WordMeaning]] = []
    try:
        slang = conn.execute(
            "SELECT slug, canonical_ar, idiomatic_gloss_en, example_utterance_ar, variants_json FROM syrian_street_slang ORDER BY id;"
        ).fetchall()
        lexicon = conn.execute(
            "SELECT slug, canonical_ar, canonical_en, notes_ar, variants_json FROM syrian_lexicon WHERE category != 'intent_phrase' ORDER BY id;"
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    for table, rows in (("syrian_street_slang", slang), ("syrian_lexicon", lexicon)):
        for slug, canonical_ar, meaning_en, note_ar, variants_json in rows:
            keys = {_variant_key(v) for v in [canonical_ar, *json.loads(variants_json or "[]")]}
            best = max((len(k) * 100 + sum(map(len, k)) for k in keys if k and f" {' '.join(k)} " in padded), default=0)
            if best:
                hits.append((best, WordMeaning(table, str(slug), canonical_ar, str(meaning_en or ""), str(note_ar or ""))))
    hits.sort(key=lambda h: -h[0])
    return [h for score, h in hits if score == hits[0][0]][:limit]
