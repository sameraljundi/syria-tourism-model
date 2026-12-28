"""Finds the quarters of cities that a question names, and leaves everyday words that sound the same alone.

"الجديدة" is a quarter of Aleppo, and the word "new" in "الليرة الجديدة". Whole words count, so that "حمزة" is not "مزة"
and "المالكية" is not "المالكي".
"""

from __future__ import annotations

from functools import lru_cache
from typing import Dict, FrozenSet, Iterator, List, NamedTuple, Optional, Set, Tuple

from core.nlu.lexicons import MULTIWORD_GOVERNORATE_ALIASES, NEIGHBORHOOD_MAP, TOKEN_GOVERNORATE_ALIASES
from search_geo.arabic_normalizer import normalize_arabic, strip_proclitic_token


def _key(word: str) -> str:
    return normalize_arabic(word, unify_teh_marbuta=True)


def _keys(words: str) -> Set[str]:
    return {_key(w) for w in words.split()}


# New, way, farming, present, the Maliki school, hill, appetizer
_EVERYDAY_WORDS = _keys("الجديدة السبيل الزراعة الحاضر المالكي الربوة المزة")
EVERYDAY_WORDS = _EVERYDAY_WORDS | {w.removeprefix("ال") for w in _EVERYDAY_WORDS}
# "مطاعم الجديدة" are in the quarter, "المطاعم الجديدة" and "ليرة جديدة" are new
_BEFORE_A_QUARTER = _keys(
    "حي احياء حارة حارات حواري منطقة شارع شوارع ساحة ساحات دوار موقف مشروع سوق اسواق محلات بيوت قصور "
    "مطعم مطاعم فندق فنادق اوتيل اوتيلات كافيه كافيهات مقهى مقاهي قهوة كنيسة كنائس كنايس جامع جوامع مسجد مساجد صيدلية صيدليات "
    "في من الى على عند عن بين وين اين قريب قريبة قرب بقرب جنب بجنب بجانب حوالي حوالين حول مقابل قبال"
)
_QUARTER = _keys("حي حارة")
_ATTACHED_PREPOSITIONS = ("بال", "عال", "لل")
_OLD = _keys("قديم قديمة القديم القديمة")  # "بدفع بالقديمة ولا بالجديدة؟"
_NEW = _key("الجديدة")
_TWO_WORD_PLACES = dict(MULTIWORD_GOVERNORATE_ALIASES)


class Quarter(NamedTuple):
    slug: str
    governorate: str
    words: Tuple[str, ...]  # as the traveler wrote them


@lru_cache(maxsize=1)
def _names() -> Dict[str, List[Tuple[Tuple[str, ...], str, str]]]:
    """Names of quarters by their first word, the longest first, also without the article unless that is an everyday word."""
    names = []
    for name, slug, governorate in NEIGHBORHOOD_MAP:
        words = tuple(_key(w) for w in name.split())
        names.append((words, slug, governorate))
        if len(words) == 1 and words[0].startswith("ال") and len(words[0]) >= 6 and words[0] not in EVERYDAY_WORDS:
            names.append(((words[0][2:],), slug, governorate))
    by_first: Dict[str, List[Tuple[Tuple[str, ...], str, str]]] = {}
    for name in sorted(names, key=lambda n: -len(n[0])):
        by_first.setdefault(name[0][0], []).append(name)
    return by_first


@lru_cache(maxsize=4096)
def _forms(word: str) -> FrozenSet[str]:
    """The word, and the word without what is joined to it: "بالمزة", "لباب"."""
    key = _key(word)
    return frozenset({key, _key(strip_proclitic_token(word)), *((key[1:],) if len(key) >= 4 and key[0] in "بعلو" else ())})


def said_elsewhere(words: List[str], end: int, governorate: str) -> bool:
    """True when the words after a name put it in another governorate: "شارع الحمرا بدمشق", "الميدان في حمص"."""
    rest = words[end:]
    if rest[:1] == ["في"]:
        rest = rest[1:]
    if not rest or rest[0].startswith("ع"):  # "من المزة عحمص" is a way from one to the other
        return False
    city = strip_proclitic_token(rest[0])
    known = _TWO_WORD_PLACES.get(" ".join([city, *rest[1:2]])) or TOKEN_GOVERNORATE_ALIASES.get(city)
    return known is not None and known != governorate


def is_a_name_here(words: List[str], start: int, previous: Optional[Quarter] = None) -> bool:
    """False for an everyday word that this question does not use as the name of a quarter."""
    word = _key(words[start])
    forms = _forms(word)
    if len(words) == 1 or forms.isdisjoint(EVERYDAY_WORDS):
        return True
    if forms.isdisjoint(_EVERYDAY_WORDS):
        return start > 0 and _key(words[start - 1]) in _QUARTER  # "ليرة جديدة", but "حي جديدة"
    if _NEW in forms and any(not _OLD.isdisjoint(_forms(w)) for w in words[:start]):
        return False
    if start == 0 or _key(words[start - 1]) in _BEFORE_A_QUARTER:
        return True
    if word.startswith(("وال", "و")) and previous is not None:
        return _key(words[start - 1]) in {_key(w) for w in previous.words}  # "العزيزية والجديدة"
    return word.startswith(_ATTACHED_PREPOSITIONS)


def find_quarters(text: str) -> Iterator[Quarter]:
    """The quarters named in normalized `text`, from its first word to its last."""
    words = text.split()
    start, previous = 0, None
    while start < len(words):
        found = None
        names = [n for form in _forms(words[start]) for n in _names().get(form, ())]
        for name, slug, governorate in sorted(names, key=lambda n: (-len(n[0]), n[1])):
            here = words[start : start + len(name)]
            if name[1:] == tuple(_key(w) for w in here[1:]):
                if len(name) == 1 and not is_a_name_here(words, start, previous):
                    continue
                if not said_elsewhere(words, start + len(name), governorate):
                    found = Quarter(slug, governorate, tuple(here))
                break
        if found:
            yield found
            previous = found
        start += len(found.words) if found else 1
