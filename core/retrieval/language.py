"""Whether a message is in English, or in a language that the guide does not speak. The records know most travel words."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from typing import FrozenSet, Tuple

from core.ingress.other_languages import is_in_english, is_in_other_language, plain_words
from core.ingress.schemas import NormalizedTurn
from core.nlu.schemas import QueryFrame

_WITH_DIGIT_RE = re.compile(r"[^\W\d]*\d\w*")
_FOREIGN_RE = re.compile(r"\((?:FR|TR)\)$")


@lru_cache(maxsize=4)
def _dictionary(db_path: str) -> Tuple[FrozenSet[str], FrozenSet[str]]:
    """All spellings in the dictionaries ("mont qassioun"), and the words of the Arabic and English ones ("rummaneh", "maydan").

    The search index does not have them. Spellings marked "(FR)" or "(TR)" are French and Turkish, and pieces of "mana2ish" are no words.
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
    )


def mark_language(turn: NormalizedTurn, frame: QueryFrame, *, db_path: Path | str) -> None:
    """Fill `in_other_language` and `answer_in_english`. A message that says "Berlin" or "112" in any language is understood."""
    if turn.latin_text or not Path(db_path).exists():
        return
    spellings, dictionary = _dictionary(str(db_path))
    is_bare_name = " ".join(plain_words(turn.clean_text)) in spellings
    with closing(sqlite3.connect(db_path)) as conn:

        def in_records(word: str) -> bool:
            return word in dictionary or conn.execute("SELECT 1 FROM catalog_fts WHERE catalog_fts MATCH ? LIMIT 1;", (f'"{word}"',)).fetchone() is not None

        understood = is_bare_name or frame.primary_intent in ("out_of_scope", "official_contacts")
        frame.in_other_language = not understood and is_in_other_language(
            turn.clean_text, in_records
        )
    has_arabic_letters = any("\u0600" <= ch <= "\u06ff" for ch in turn.clean_text)
    frame.answer_in_english = is_in_english(turn.clean_text) or frame.in_other_language and not has_arabic_letters
