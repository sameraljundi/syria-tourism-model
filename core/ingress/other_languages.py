"""Finds the messages that are neither in English nor in Arabic, so that the answer can say so.

No word of any other language is listed here. A message is in another language when most of its words are none that a
traveler would write in English, and none that the records of the guide have. The answer to such a message opens with the
emergency numbers, because "Mein Hotel brennt" and "Мой сын не дышит" look the same to the guide as any other question.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import Collection, FrozenSet, List

from core.ingress.common_words import COMMON_WORDS
from core.ingress.english_words import ENGLISH_WORDS, is_english_word
from core.ingress.latin_letters import MIXED_WORD_RE

# Short words that English shares with German, French, Spanish, Italian, Dutch, Polish and others. They tell nothing
TRAVEL_WORDS = frozenset("""
hotel hotels restaurant restaurants bar taxi bus museum museums park route tour tourist police ambulance hospital doctor internet wifi visa passport
euro dollar
""".split())
SHARED_WORDS = TRAVEL_WORDS | frozenset("""
a i in is am an as at on me my no so do to we her hat man men die was war will all her not but son main pain ten bin arm hand fast gift land rest brand den had ate van on or per par pour sur si es en el al la le il un una de des du der das dem di da do lo los las e o y et ou te se que am us it be he hen mine dog fin bar rat tag wit wen mal
""".split())
# Those of them that hold an English question together, and that nobody writes for an Arabic word: "men", "so" and "la" can be "من", "شو" and "لا"
_ENGLISH_GLUE = frozenset("a i am in at to on as is it be or not no was will all her his but us my do we and of for".split())
# Arabic took over these words, so one of them alone tells nothing
_ARTICLE_RE = re.compile(r"\b(?:a[a-z]|ash|e[lz])-", re.IGNORECASE)  # "As-Suwayda" and "At-Tall" have no English word in front
_LOAN_WORDS = frozenset("hotel bar taxi bus doctor internet wifi visa euro dollar".split())
_WORD_RE = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
_SCRIPT_RE = re.compile(r"^(LATIN|ARABIC|MODIFIER|COMBINING|FULLWIDTH LATIN)")
# Letters of Persian, Urdu and Kurdish that no Arabic keyboard has
_NOT_ARABIC_RE = re.compile(r"[پچژگڤکیےۓںٹڈڑێۆڵڕەھۀۇۋ]")


@lru_cache(maxsize=1)
def lexicon_words() -> FrozenSet[str]:
    """Latin words that the lexicons have: names of places, dishes and the topics of the guide."""
    from core.nlu import lexicons

    found: List[str] = []

    def add(value: object) -> None:
        if isinstance(value, str):
            found.extend(_plain(w) for w in _WORD_RE.findall(value) if w.isascii())
        elif isinstance(value, dict):
            for key, item in value.items():
                add(key), add(item)
        elif isinstance(value, (list, tuple, set, frozenset)):
            for item in value:
                add(item)

    for name in vars(lexicons):
        if name.isupper():
            add(getattr(lexicons, name))
    return frozenset(found)


@lru_cache(maxsize=1)
def _names() -> FrozenSet[str]:
    return lexicon_words() - ENGLISH_WORDS


def _plain(word: str) -> str:
    """The word in small letters, without accents and apostrophes."""
    decomposed = unicodedata.normalize("NFKD", word.lower())
    return "".join(ch for ch in decomposed if ch.isalpha() and not unicodedata.combining(ch))


def plain_words(text: str) -> List[str]:
    return [_plain(w) for w in _WORD_RE.findall(text)]


def is_in_other_script(text: str) -> bool:
    """True when most letters are neither Latin nor Arabic: Russian, Greek, Armenian, Chinese."""
    letters = [ch for ch in text if ch.isalpha()]
    other = sum(not _SCRIPT_RE.match(unicodedata.name(ch, "")) for ch in letters)
    return other * 2 > len(letters)


def is_in_other_language(text: str, in_records: Collection[str]) -> bool:
    """True for a message that is neither in English nor in Arabic. `in_records` has the words of the guide's records."""
    if is_in_other_script(text):
        return True
    words = _WORD_RE.findall(text)
    if any("\u0600" <= ch <= "\u06ff" for ch in text):
        return bool(_NOT_ARABIC_RE.search(text)) and _mostly_unknown_arabic(words, in_records)
    if any(MIXED_WORD_RE.fullmatch(w) for w in re.split(r"[\s-]+", text.lower())):
        return False  # "qal3et 7alab": digits inside words are Arabic in Latin letters
    typed = plain_words(text)
    telling = [w for w in typed if w and w not in SHARED_WORDS and w not in _names()]
    telling = [w for w in telling if len(w) > 3 or is_english_word(w) or w not in in_records]  # "abo" and "hay" of names tell nothing
    unknown = [w for w in telling if not is_english_word(w) and w not in COMMON_WORDS and w not in in_records]
    known = len(telling) - len(unknown)
    return len(unknown) > known and (len(unknown) > 1 or not known and len(typed) > 1)


def is_answered_in_english(text: str, in_records: Collection[str]) -> bool:
    """Also true for "hotel in Homs" and "bus to Aleppo", whose words are not only English.

    A German reads English better than Arabic. False for "hotel b homs" and for a name alone. Do not use it to tell that a
    message is no emergency: "Hotel in Brand" is a hotel on fire.
    """
    if is_in_english(text):
        return True
    words = plain_words(_ARTICLE_RE.sub("", text))
    if not words or any("\u0600" <= ch <= "\u06ff" for ch in text) or set(words) <= _LOAN_WORDS:
        return False
    telling = [w in _ENGLISH_GLUE or w in TRAVEL_WORDS for w in words]
    return any(telling) and all(tells or len(w) > 2 and (w in _names() or w in in_records) for tells, w in zip(telling, words))


def is_in_english(text: str) -> bool:
    """True for "best hotels in Aleppo", and not for a bare name that travelers write in both languages ("Bab Touma")."""
    if any("\u0600" <= ch <= "\u06ff" for ch in text):
        return False
    words = plain_words(text)
    return any(is_english_word(w) and w not in SHARED_WORDS for w in words)


def _mostly_unknown_arabic(words: List[str], in_records: Collection[str]) -> bool:
    """Arabic typed on a Persian keyboard has the same words as any Arabic, Persian and Urdu have others."""
    spelled = [w.replace("ک", "ك").replace("ی", "ي").replace("ھ", "ه") for w in words]
    return sum(bool(_NOT_ARABIC_RE.search(w)) or w not in in_records for w in spelled) * 2 > len(spelled)
