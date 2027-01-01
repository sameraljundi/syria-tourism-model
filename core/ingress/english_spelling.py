"""Typing mistakes in English: "there is a fier in my hotel" becomes "there is a fire in my hotel", so that every rule reads it.

No mistake is listed here. A word that no list and no record has is compared, letter by letter, with the words that the rules look for.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Collection, Dict, FrozenSet, List, Optional, Tuple

from core.ingress.common_words import COMMON_WORDS
from core.ingress.english_words import ENGLISH_WORDS, is_english_word, is_listed
from core.ingress.other_languages import SHARED_WORDS, TRAVEL_WORDS, lexicon_words, plain_words
from core.nlu.lexicons import TOKEN_GOVERNORATE_ALIASES
from core.safety.emergency import english_rule_words

_WORD_RE = re.compile(r"[A-Za-z]+(?:'[a-z]+)?")
_CAPITAL_RE = re.compile(r"(?<=[a-z,] )[A-Z][a-z]+(?:'[a-z]+)?")
_HAS_OTHER_LETTERS_RE = re.compile(r"[^\W\dA-Za-z_]|\d[A-Za-z]|[A-Za-z]\d")
_VOWELS = frozenset("aeiouy")
# What a mistake costs: a letter that is doubled or not, two letters in the wrong order, a missing "gh", another vowel or a letter that
# sounds alike, any other letter
_DOUBLED, _SWAPPED, _SILENT, _ALIKE, _OTHER = 0.4, 0.5, 0.5, 0.6, 1.0
_SOUND_ALIKE = frozenset({*"ck kc cs sc sz zs".split(), *(a + b for a in "aeiouy" for b in "aeiouy")})


@lru_cache(maxsize=1)
def _topics() -> FrozenSet[str]:
    """English words that the rules look for, and the place and dish names of the lexicons."""
    from core.nlu import going_there, money_questions, plans, safety_questions, stay_questions

    modules = (going_there, money_questions, plans, safety_questions, stay_questions)
    patterns = [p.pattern for module in modules for p in vars(module).values() if isinstance(p, re.Pattern)]
    stems = {*english_rule_words(), *re.findall(r"(?<![a-z\\])[a-z]{4,}", " ".join(patterns))}
    listed = ENGLISH_WORDS | {s for s in stems if is_english_word(s)}
    looked_for = {w for w in listed if w in stems or any(w[:end] in stems for end in range(4, len(w)))}
    return frozenset(w for w in looked_for | lexicon_words() | TRAVEL_WORDS if len(w) > 2)


@lru_cache(maxsize=1)
def _by_first_letter() -> Dict[str, List[str]]:
    index: Dict[str, List[str]] = {}
    for word in sorted(ENGLISH_WORDS | _topics()):
        if len(word) > 2:
            index.setdefault(word[0], []).append(word)
    return index


def _cost(typed: str, word: str) -> float:
    """How many mistakes lie between two words, the usual ones for less."""
    before: List[float] = []
    row = [float(j) for j in range(len(word) + 1)]
    for i, a in enumerate(typed, 1):
        after = [float(i)]
        for j, b in enumerate(word, 1):
            extra = _DOUBLED if typed[i - 2 : i] in (a + a, "ck") and i > 1 or typed[i - 1 : i + 1] == "ck" else _ALIKE if a in _VOWELS else _OTHER
            missing = _DOUBLED if j > 1 and word[j - 2] == b else _ALIKE if b in _VOWELS else _SILENT if b in "gh" else _OTHER
            best = min(row[j - 1] + (0 if a == b else _ALIKE if a + b in _SOUND_ALIKE else _OTHER), row[j] + extra, after[j - 1] + missing)
            if i > 1 and j > 1 and a != b and a == word[j - 2] and typed[i - 2] == b:
                best = min(best, before[j - 2] + _SWAPPED)
            after.append(best)
        before, row = row, after
    return row[-1]


@lru_cache(maxsize=2048)
def nearest_word(typed: str) -> Tuple[str, float]:
    """The word that was meant, and how far it is. ("", 9) when none is near."""
    limit = 0.6 if len(typed) < 6 else 1.0 if len(typed) < 8 else 1.6
    found = (limit + 0.01, "")
    for word in _by_first_letter().get(typed[0], ()):
        if abs(len(word) - len(typed)) <= 2:
            found = min(found, (_cost(typed, word) - (0.1 if word in _topics() else 0), word))
    return (found[1], found[0]) if found[1] else ("", 9.0)


def _two_words(typed: str) -> Optional[Tuple[str, float]]:
    """"credit card" for "creditcard"."""
    for end in range(3, len(typed) - 2):
        if {typed[:end], typed[end:]} <= _topics() and typed not in ENGLISH_WORDS:
            return f"{typed[:end]} {typed[end:]}", _SWAPPED
    return None


def _name_in_records(typed: str, in_records: Collection[str]) -> Optional[Tuple[str, float]]:
    """ "palmyra" for "palmira", which the rules place in Homs, but which no record says."""
    if typed in in_records or typed not in TOKEN_GOVERNORATE_ALIASES:
        return None
    same_place = [w for w, g in TOKEN_GOVERNORATE_ALIASES.items() if g == TOKEN_GOVERNORATE_ALIASES[typed] and w[0] == typed[0] and w in in_records]
    cost, name = min(((_cost(typed, w), w) for w in same_place), default=(9.0, ""))
    return (name, cost) if cost <= _ALIKE else None


def is_known(word: str) -> bool:
    return word in SHARED_WORDS or word in _topics() or is_listed(word) or word in COMMON_WORDS or word + "s" in ENGLISH_WORDS


def correct_spelling(text: str, in_records: Collection[str], doubtful: Collection[str] = ()) -> Optional[str]:
    """The message with the words that were meant, or None when nothing is misspelled or the message is hardly English.

    "Tem fogo no quarto" is near "fog" and "quart", so a message needs an English word that is spelled right, or nothing but words that the
    rules look for: "cheep hotell in damascos". A `doubtful` word may be right, and only becomes the name of a place or a dish. So does "Mike", with its
    capital letter.
    """
    if _HAS_OTHER_LETTERS_RE.search(text):
        return None
    fixes: Dict[str, str] = {}
    english = lost = 0
    only_topics = True
    names = {w.lower() for w in _CAPITAL_RE.findall(text)} if not text.istitle() else ()
    for typed in {w.lower() for w in _WORD_RE.findall(text)}:
        word = plain_words(typed.removesuffix("'s"))[0]
        other_name = _name_in_records(word, in_records)
        if len(word) < 4 or word in in_records or is_known(word) and not other_name:
            english += is_listed(word) and word not in SHARED_WORDS
            only_topics = only_topics and (is_listed(word) or word in _topics())
            continue
        near, cost = other_name or _two_words(word) or nearest_word(word)
        may_be_right = word in doubtful and cost > _ALIKE
        if may_be_right or (word in doubtful or typed in names) and near not in lexicon_words():
            english += is_listed(word)
            continue
        if near and (cost <= 0.6 or not is_english_word(word)):  # "bleding" ends like an English word, and so does "diving"
            fixes[typed] = near
            only_topics = only_topics and (len(near) > 5 or near in _topics())
        elif not is_english_word(word):
            lost += 1
            only_topics = False
    if not fixes or not only_topics and lost >= english:
        return None
    return _WORD_RE.sub(lambda m: fixes.get(m.group(0).lower(), m.group(0)), text)
