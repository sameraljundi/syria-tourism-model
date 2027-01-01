"""What the records add to the reading of a message: whether it is in English at all, and which of its words are misspelled."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from typing import Any, FrozenSet, List, Tuple

from core.ingress.english_spelling import correct_spelling
from core.ingress.other_languages import TRAVEL_WORDS, is_answered_in_english, is_in_english, is_in_other_language, plain_words
from core.ingress.schemas import NormalizedTurn
from core.nlu.only_asks import words_left
from core.nlu.router import analyze_message
from core.nlu.schemas import QueryFrame
from core.retrieval.lexicon import GOVERNORATE_KEYS
from core.retrieval.other_spellings import with_recorded_names

_WITH_DIGIT_RE = re.compile(r"[^\W\d]*\d\w*")
_FOREIGN_RE = re.compile(r"\((?:FR|TR)\)$")


@lru_cache(maxsize=4)
def _dictionary(db_path: str) -> Tuple[FrozenSet[str], FrozenSet[str], FrozenSet[str]]:
    """All spellings in the dictionaries ("mont qassioun"), and the words of the Arabic and English ones ("rummaneh", "maydan").

    The search index does not have them. Spellings marked "(FR)" or "(TR)" are French and Turkish, and pieces of "mana2ish" are no words.
    The last set has the spellings without the French and Turkish ones, which the search does not know.
    """
    with closing(sqlite3.connect(db_path)) as conn:
        rows = conn.execute(
            "SELECT canonical_en, variants_json FROM syrian_lexicon UNION ALL SELECT '', variants_json FROM syrian_street_slang;"
        ).fetchall()
    spellings = [text for name, variants in rows for text in [name or "", *json.loads(variants)]]
    known = " ".join(text for text in spellings if not _FOREIGN_RE.search(text))
    return (
        frozenset(" ".join(plain_words(_FOREIGN_RE.sub("", text))) for text in spellings),
        frozenset(plain_words(_WITH_DIGIT_RE.sub(" ", known))),
        frozenset(" ".join(plain_words(text)) for text in spellings if not _FOREIGN_RE.search(text)),
    )


@lru_cache(maxsize=4)
def _index_words(db_path: str) -> FrozenSet[str]:
    """Every word of the search index."""
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("CREATE VIRTUAL TABLE temp.index_words USING fts5vocab(main, catalog_fts, 'row');")
        return frozenset(term for (term,) in conn.execute("SELECT term FROM temp.index_words;"))


@lru_cache(maxsize=4)
def _names_of_towns(db_path: str) -> FrozenSet[str]:
    """The words of their English names. "Hadar", a village in Quneitra, is no mistake for "Hader", a quarter of Hama."""
    with closing(sqlite3.connect(db_path)) as conn:
        names = conn.execute("SELECT canonical_en FROM syrian_lexicon WHERE target_table = 'places' AND category IN ('neighborhood_nickname', 'stt_orthographic');")
        return frozenset(word for (name,) in names for word in plain_words(name or ""))


@lru_cache(maxsize=4)
def words_in_records(db_path: str) -> FrozenSet[str]:
    return _index_words(db_path) | _dictionary(db_path)[1]


def mark_language(turn: NormalizedTurn, frame: QueryFrame, *, db_path: Path | str) -> None:
    """Fill `in_other_language`, `has_english_words` and `answer_in_english`. A message that says "Berlin" or "112" in any language is understood."""
    if turn.latin_text or not Path(db_path).exists():
        return
    is_bare_name = " ".join(plain_words(turn.clean_text)) in _dictionary(str(db_path))[0]
    understood = is_bare_name or frame.primary_intent in ("out_of_scope", "official_contacts")
    in_records = words_in_records(str(db_path))
    frame.in_other_language = not understood and is_in_other_language(turn.clean_text, in_records)
    has_arabic_letters = any("\u0600" <= ch <= "\u06ff" for ch in turn.clean_text)
    frame.has_english_words = is_in_english(turn.clean_text) or frame.in_other_language and not has_arabic_letters
    says_a_name = is_bare_name and not says_only_what_and_where(turn.clean_text)
    frame.answer_in_english = frame.has_english_words or not says_a_name and is_answered_in_english(turn.clean_text, in_records)


def says_only_what_and_where(text: str) -> bool:
    """True for "ambulance" and "hotel Aleppo", which are no names, although a record is called "Shahba Aleppo Hotel"."""
    rest = tuple(w for w in plain_words(text) if w not in TRAVEL_WORDS)
    return not rest or rest in GOVERNORATE_KEYS


def _long_names(words: List[str], spellings: FrozenSet[str]) -> FrozenSet[str]:
    """The words of names such as "shish tawook", which the dictionaries have as typed. "shish" alone may be "shisha"."""
    starts = range(len(words))
    names = [words[i:end] for i in starts for end in range(i + 2, min(i + 6, len(words) + 1)) if " ".join(words[i:end]) in spellings]
    return frozenset(word for name in names for word in name)


def read_message(message: str, *, db_path: Path | str, **hints: Any) -> Tuple[NormalizedTurn, QueryFrame]:
    """`analyze_message`, and once more with the words that were meant when an English message has typing mistakes."""
    turn, frame = analyze_message(message, **hints)
    if turn.latin_text or not Path(db_path).exists():
        return turn, frame
    as_typed, dictionary = turn.clean_text, _dictionary(str(db_path))[1]
    index = _index_words(str(db_path)) | _names_of_towns(str(db_path)) | _long_names(plain_words(as_typed), _dictionary(str(db_path))[0])
    best = turn, frame
    text, name = with_recorded_names(as_typed, _dictionary(str(db_path))[2], db_path=str(db_path))
    if text != as_typed:
        best = analyze_message(text, **hints)
    if corrected := correct_spelling(text, index | dictionary):
        best = analyze_message(corrected, **hints)
    # The dictionaries have spellings such as "shwarma", which the rules do not know. They count as mistakes when no topic or no place was understood
    if not (best[1].topic_recognised and best[1].governorate_ids) and (corrected := correct_spelling(text, index, dictionary)):
        best = analyze_message(corrected, **hints)
    if best[0] is turn or frame.primary_intent in ("official_contacts", "out_of_scope") and best[1].primary_intent != "official_contacts":
        return turn, frame  # an emergency is never corrected away
    if text != as_typed and not frame.topic_recognised and words_left(text, [name]):
        # "men with guns in Hamidiyeh souk" and "I am stuck in Krak de Chevalier" keep the emergency numbers
        best[1].topic_recognised = False
        best[1].hard_constraints["says_more_than_a_name"] = True
    return best[0].model_copy(update={"raw_text": turn.raw_text, "misspelled_text": as_typed}), best[1]
