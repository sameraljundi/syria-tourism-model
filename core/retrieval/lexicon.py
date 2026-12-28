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
from typing import Dict, List, NamedTuple, Optional, Tuple

from core.governorates import GOVERNORATE_NAMES
from core.nlu.lexicons import GENERIC_SUBJECT_STOPWORDS, NAMED_VENUE_HEADS
from search_geo.arabic_normalizer import ARABIC_STOPWORDS, normalize_arabic, strip_proclitic_token

_NAME_CATEGORIES = (
    "arabizi", "stt_orthographic", "neighborhood_nickname", "homonym_trap", "food_dish", "activity_craft",
)
_MAX_VARIANT_WORDS = 6
_LANGUAGE_TAG_RE = re.compile(r"\s*\((?:fr|tr|en|de|es)\)\s*$")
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


class WordMeaning(NamedTuple):
    """A dictionary or slang entry explained for the traveler."""

    source_table: str
    slug: str
    canonical_ar: str
    meaning_en: str
    note_ar: str


# One of these words alone never names a place ("حمام", "كراج", "شارع")
_GENERIC_WORDS = {
    normalize_arabic(w, unify_teh_marbuta=True)
    for w in (GENERIC_SUBJECT_STOPWORDS | ARABIC_STOPWORDS | set(NAMED_VENUE_HEADS))
}


def _words(text: str) -> List[str]:
    norm = normalize_arabic(text, unify_teh_marbuta=True)
    return [w for w in _WORD_SPLIT_RE.split(norm) if w]


def _variant_key(variant: str) -> Tuple[str, ...]:
    return tuple(_words(_LANGUAGE_TAG_RE.sub("", variant.lower())))


# "Aleppo" on its own is the governorate, never the dish or souq that lists it as a variant
_GOVERNORATE_KEYS = {_variant_key(name) for names in GOVERNORATE_NAMES.values() for name in names}


@lru_cache(maxsize=4)
def _name_index(db_file: str, _mtime: float) -> Dict[Tuple[str, ...], List[LexiconMatch]]:
    index: Dict[Tuple[str, ...], List[LexiconMatch]] = {}
    ph = ", ".join("?" for _ in _NAME_CATEGORIES)
    with sqlite3.connect(db_file) as conn:
        rows = conn.execute(
            f"SELECT canonical_ar, canonical_en, governorate_id, category, variants_json FROM syrian_lexicon WHERE category IN ({ph}) ORDER BY id;",
            _NAME_CATEGORIES,
        ).fetchall()
    for canonical_ar, canonical_en, gov, category, variants_json in rows:
        if normalize_arabic(canonical_ar, unify_teh_marbuta=True) in _GENERIC_WORDS:
            continue
        for key in {_variant_key(v) for v in [canonical_ar, *json.loads(variants_json or "[]")]}:
            if not key or len(key) > _MAX_VARIANT_WORDS:
                continue
            if len(key) == 1 and (len(key[0]) < 4 or key[0] in _GENERIC_WORDS):
                continue
            if key in _GOVERNORATE_KEYS and _variant_key(canonical_ar) not in _GOVERNORATE_KEYS:
                continue
            index.setdefault(key, []).append(LexiconMatch(canonical_ar, canonical_en, gov, category, key))
    return index


def _index_for(conn: sqlite3.Connection) -> Dict[Tuple[str, ...], List[LexiconMatch]]:
    from pathlib import Path

    db_file = str(conn.execute("PRAGMA database_list;").fetchone()[2])
    try:
        return _name_index(db_file, Path(db_file).stat().st_mtime)
    except (OSError, sqlite3.OperationalError):
        return {}


def match_place_and_dish_names(conn: sqlite3.Connection, text: str) -> List[LexiconMatch]:
    """Return the longest dictionary names in `text`, one canonical name per matched stretch of words."""
    index = _index_for(conn)
    words = _words(text)
    bare = [normalize_arabic(strip_proclitic_token(w), unify_teh_marbuta=True) for w in words]
    used = [False] * len(words)
    out: List[LexiconMatch] = []
    for size in range(min(_MAX_VARIANT_WORDS, len(words)), 0, -1):
        for start in range(len(words) - size + 1):
            if any(used[start : start + size]):
                continue
            span = tuple(words[start : start + size])
            entries = index.get(span) or index.get((bare[start], *span[1:]))
            if not entries:
                continue
            used[start : start + size] = [True] * size
            if len({e.canonical_ar for e in entries}) > 1 and size == 1:
                entries = [e for e in entries if _variant_key(e.canonical_ar) == e.matched_words] or entries[:1]
            seen = {m.canonical_ar for m in out}
            out.extend({e.canonical_ar: e for e in reversed(entries[:2]) if e.canonical_ar not in seen}.values())
    return out


def explain_word(conn: sqlite3.Connection, text: str, limit: int = 2) -> Optional[List[WordMeaning]]:
    """Answer "what does X mean". Returns None when the question is not about a word's meaning."""
    padded = f" {' '.join(_words(text))} "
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
