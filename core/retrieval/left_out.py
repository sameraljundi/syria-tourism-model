"""What the traveler wants to leave out of the answer: a kind of sight, a place by its name, or a governorate."""

from __future__ import annotations

import sqlite3
from functools import lru_cache
from typing import Collection, Dict, FrozenSet, List, NamedTuple, Optional, Tuple

from core.governorates import GOVERNORATE_NAMES
from core.nlu.lexicons import GOVERNORATE_NICKNAMES, PLACE_KINDS, TOKEN_GOVERNORATE_ALIASES
from core.retrieval.kinds_of_sights import Kind, is_called, kinds_asked_about, names_of_sights, one_asked_about, says_what_it_is_like, without_kinds
from core.retrieval.lexicon import index_for, split_words, unjoined_forms
from core.retrieval.names import Key, NameMatch, words_key

# "تدمر" and "معلولا" stand for their governorate elsewhere. Here they are places of their own
_GOVERNORATES: Dict[Tuple[str, ...], str] = {
    **{tuple(split_words(name)): TOKEN_GOVERNORATE_ALIASES[name] for name in GOVERNORATE_NICKNAMES if name in TOKEN_GOVERNORATE_ALIASES},
    **{tuple(split_words(name)): g for g, names in GOVERNORATE_NAMES.items() for name in (*names, names[1].split("-")[-1])},
}
_KINDS_OF_PLACES = {word.removeprefix("ال") for kind in PLACE_KINDS for word in words_key(split_words(kind))}
_ARTICLES = {"the", "a", "an"}
_AND = {"و", "او", "and", "or"}


class LeftOut(NamedTuple):
    kinds: List[Kind]
    names: List[Key]  # of one place: "قلعة الحصن" and "Crac des Chevaliers"
    governorates: List[str]

    def is_about(self, name_ar: str, name_en: str, governorate_id: str, kinds_wanted: Collection[Kind]) -> bool:
        if any(_bare(own) <= _bare(words_key(split_words(name))) for own in self.names for name in (name_ar, name_en) if name):
            return True
        return governorate_id in self.governorates or any(is_called(kind, f"{name_ar} {name_en}") for kind in self.kinds if kind not in kinds_wanted)


def is_one_word(phrase: str) -> bool:
    return len([w for w in split_words(phrase) if w not in _ARTICLES]) == 1


def governorates_named_in(phrase: str) -> List[str]:
    """Homs in "تدمر بحمص", but not in "تدمر", although Palmyra lies there."""
    return list(dict.fromkeys(g for word in split_words(phrase) for form in unjoined_forms(word) if (g := _GOVERNORATES.get((form.removeprefix("ال"),)) or _GOVERNORATES.get((form,)))))


def kind_or_governorate(phrase: str, subject_tokens: List[str]) -> Optional[LeftOut]:
    """For "المتاحف", "the citadel", "دمشق وحلب". Not for "المتحف الوطني", which is one place."""
    if governorates := _governorates_called(phrase):
        return LeftOut([], [], governorates)
    kinds = kinds_asked_about(phrase) or one_asked_about(subject_tokens)
    return LeftOut([kind for kind, _ in kinds], [], []) if kinds and not without_kinds(subject_tokens) else None


def place(conn: sqlite3.Connection, phrase: str, match: Optional[NameMatch]) -> Optional[LeftOut]:
    """For "قلعة الحصن", and for "أرواد" and "النواعير", which are only part of a name."""
    if match and match.is_exact:
        return LeftOut([], [match.words, *(name for r in match.records.values() if r.is_exact for name in r.names if len(name) > 1)], [])
    words = _bare(words_key([w for w in split_words(phrase) if w not in _ARTICLES]))
    says_which = [w for w in words if not (says_what_it_is_like(w) or w in _KINDS_OF_PLACES)]
    return LeftOut([], [tuple(words)], []) if says_which and any(words <= name for name in index_for(conn, _names_of_sights)) else None


@lru_cache(maxsize=4)
def _names_of_sights(db_file: str, _mtime: float) -> List[FrozenSet[str]]:
    with sqlite3.connect(db_file) as conn:
        return [_bare(words_key(split_words(name))) for names in names_of_sights(conn) for name in names if name]


def _bare(words: Key) -> FrozenSet[str]:
    """ "النواعير" is in "نواعير حماة"."""
    return frozenset(w.removeprefix("ال") for w in words)


def _governorates_called(phrase: str) -> List[str]:
    """Empty if any word is not the name of a governorate."""
    words, found, i = split_words(phrase), [], 0
    while i < len(words):
        for length in (3, 2, 1):
            name = words[i : i + length]
            first = {name[0], name[0].removeprefix("و"), name[0].removeprefix("و").removeprefix("ال")}
            governorate = next((g for word in first if (g := _GOVERNORATES.get((word, *name[1:])))), None)
            if governorate:
                break
        if not governorate and words[i] not in _AND:
            return []
        found += [governorate] if governorate else []
        i += length if governorate else 1
    return list(dict.fromkeys(found))
