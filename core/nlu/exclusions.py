"""What a traveler does not want to see: "شو في بحلب غير القلعة؟", "I don't like museums, what else is there in Damascus?".

This only splits the message. The records decide whether the phrase is a sight or a kind of sight, see `sqlite_retriever`.
"""

from __future__ import annotations

import re
from typing import List, NamedTuple, Tuple

from search_geo.arabic_normalizer import normalize_arabic

_TOKEN_RE = re.compile(r"[^\s،,.;؛!?؟:]+|[،,.;؛!?؟:]")
_PUNCTUATION = set("،,.;؛!?؟:")
_GO_OR_SEE = r"(?:(?:[ناتي]?(?:روح|شوف|زور|فوت|حضر)(?:و|وا)?)(?: (?:علي|ع|لعند|ل))? )?"
# After one of these, the clause up to the phrase says nothing else: "ابني ما بيحب المتاحف", "we already saw the citadel"
_DISLIKES = (
    r"ما ?[بمنتي]{0,2}(?:حب|فضل|هوي)(?:و|وا|ش|وش)? " + _GO_OR_SEE, r"ما ?(?:بدي|بدنا|بدو|بدها|بدهم|بدهن|بدك|بدكن) " + _GO_OR_SEE, r"[بمن]{0,2}كره(?:و|وا)? ",
    r"(?:زهقت|زهقنا|مليت|ملينا|شبعت|شبعنا) (?:من )?",
    r"(?:do not|don't|dont|does not|doesn't|doesnt|did not|didn't|not|never) (?:really |much )?(?:like|love|enjoy|care for|want(?: to (?:see|visit|go to|go see))?|interested in|into|a fan of) ",
    r"(?:hates?|dislikes?|tired of|bored of|bored with|sick of|had enough of) ",
)
_HAS_SEEN = (
    r"(?<!ما )(?<!لسا )(?:زرت|زرنا|شفت|شفنا|حضرت) ", r"(?<!ما )(?:رحت|رحنا|كنت|كنا) (?:علي|ع|ب) ?",
    r"(?<!not )(?<!n't )(?<!never )(?:saw|seen|visited|been to|went to|did|done) ",
)
_EXCEPT = (
    r"(?:ب|من )?(?:غير|دون|عدا|ما عدا|ماعدا|باستثناء|استثناء|بدون|بلا|الا|مو|مش)(?: عن)? ",
    r"(?:besides|except(?: for)?|excluding|other than|apart from|aside from|instead of|without|rather than|but not|not) ", r"(?:(?<=^)|(?<=[,.;!] ))no (?:more )?",
)
_ELSE = re.compile(r"(?<!\S)(?:[وب]?غير(?:ها|ه|هم|هن|هيك)|غير هيك|(?:ال)?تاني(?:ه)?|كمان|else|other|others|another|more|instead)(?!\S)")
_ENDS_THE_PHRASE = re.compile(
    r"(?:و|ف)?(?:شو|ايش|شنو|وين|فين|كيف|متي|قديش|هل|في|فيه|بس|لكن|لان|اذا|عندي|عندك|بدي|بدنا|قلي|دلني|كمان|تاني|هون|هناك|غيرها|غيره|كان|كانت|انا|نحنا)"
    r"|what|where|which|in|at|is|are|was|there|please|but|so|how|because|i|we|can|near|around|for|today|tomorrow|show|tell|any|anything|something"
)
_MAX_WORDS = 5


class Unwanted(NamedTuple):
    phrases: List[str]  # as the traveler wrote them
    rest: str  # the message without them


def split_off_the_unwanted(text: str) -> Unwanted:
    """`phrases` is empty when the message excludes nothing."""
    tokens = _TOKEN_RE.findall(text.replace("’", "'"))
    words = [t if t in _PUNCTUATION else (normalize_arabic(t).lower().replace("ة", "ه").replace(" ", "") or t) for t in tokens]
    says_else = bool(_ELSE.search(" ".join(words)))
    phrases, dropped = [], set()
    i = 0
    while i < len(words):
        kind, length = _marker_at(words, i, says_else)
        end = i + length
        if not length or (end := _end_of_phrase(words, end)) == i + length:
            i += 1
            continue
        phrases.append(" ".join(tokens[i + length : end]))
        start = i
        while kind == "clause" and start and words[start - 1] not in _PUNCTUATION:
            start -= 1
        dropped |= set(range(start, end))
        i = end
    kept = [i for i in range(len(tokens)) if i not in dropped]
    rest = _ELSE.sub(" ", " ".join(words[i] if _ELSE.fullmatch(words[i]) else tokens[i] for i in kept)).strip(" ،,.;؛!:")
    return Unwanted(phrases, " ".join(rest.split()))


def _marker_at(words: List[str], i: int, says_else: bool) -> Tuple[str, int]:
    """The marker that starts at word `i`: whether its whole clause goes, and its length in words."""
    ahead = " ".join(words[i:]) + " "
    before = " ".join(words[:i]) + " " if i else ""
    for kind, patterns in (("clause", _DISLIKES), ("clause", _HAS_SEEN if says_else else ()), ("phrase", _EXCEPT)):
        for pattern in patterns:
            if found := re.compile(pattern).match(before + ahead, len(before)):
                return kind, len(found.group().split())
    return "", 0


def _end_of_phrase(words: List[str], start: int) -> int:
    end = start
    while end < min(len(words), start + _MAX_WORDS) and words[end] not in _PUNCTUATION and not _ENDS_THE_PHRASE.fullmatch(words[end]):
        end += 1
    return end
