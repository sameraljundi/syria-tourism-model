"""Questions for an official number: "رقم الشرطة", "وين أقرب مخفر؟", "civil defence phone number".

Only when the message asks for nothing else. "الشرطة أخدت جوازي" tells what happened and is read as before.
"""

from __future__ import annotations

import re
from typing import Collection, List, NamedTuple, Tuple

from core.nlu.only_asks import beside_places, words_left

_BEFORE = r"(?:و|ف)?(?:عال|بال|لل|هال|ال|ب|ل|ع)?"


def _words(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\S){_BEFORE}(?:{pattern})(?!\S)")


# The topics of `verified_contacts`, the best one first
_OFFICES: Tuple[Tuple[re.Pattern[str], Tuple[str, ...]], ...] = (
    (_words("شرطه (?:ال)?(?:مرور|سير)|(?:ال)?مرور|امن (?:ال)?طرق(?: (?:ال)?عامه)?|traffic police|highway police"), ("traffic_highway", "police")),
    (_words("(?:(?:مركز|مراكز|قسم|نقطه|مخفر) (?:ال)?)?(?:شرطه|بوليس|نجده)|مخفر|مخافر|(?:مركز |قسم )?(?:ال)?امن (?:ال)?(?:عام|داخلي)|(?:مركز|قسم) (?:ال)?امن|police(?: stations?| officers?)?|cops?|general security|internal security"), ("police",)),
    (_words("(?:فوج |رجال )?(?:ال)?اطفاء|اطفائيه|دفاع (?:ال)?مدني|civil defen[cs]e|fire (?:brigade|department|station|service)s?|fire ?fighters|firemen"), ("fire",)),
    (_words("تموين|حمايه (?:ال)?مستهلك|consumer protection"), ("consumer_protection",)),
    (_words("وزاره (?:ال)?سياحه|(?:ministry of tourism|tourism ministry)"), ("ministry_portal",)),
)
_NUMBER = _words("رقم|ارقام|نمره|تلفون|تليفون|هاتف|موبايل|numbers?|phone|telephone|hotline|contact")
_CALLS = _words("اتصل|بتصل|نتصل|اتصال|تواصل|بتواصل|احكي|بحكي|دق|بدق|call|dial|ring|reach|speak to|talk to")
_ASKS_WHERE = _words("وين|اين|اقرب|عنوان|where|nearest|closest|address")
_KIND = _words("سياح[هي]|سياحيه|سياحي|سوريا|سوريه|طوارئ|tourist|tourism|syrian?|emergency")
# Only beside one of the first two: "محتاج رقم الشرطة", but not "حدا من الشرطة" or "cops have me"
_BESIDE_A_NUMBER = _words("ضروري|لازم|محتاج(?:ه)?|بحاجه|مع|شي|i (?:need|want)|need|want|get|find|do you have|do i|do|number for")
_BARELY = _words("بدي|بدنا|في|فيها|the|an?|in|of|at|near|قرب")


class OfficesAskedFor(NamedTuple):
    topics: List[str]  # of `verified_contacts`, none when the message is about something else
    for_the_number: bool  # "الشرطة!" and "where is the police?" can come from somebody who needs help, "رقم الشرطة" asks


def offices_asked_for(words: str, names_of_places: Collection[str]) -> OfficesAskedFor:
    """`words` are normalized."""
    text = words.replace("ة", "ه").strip()
    topics = list(dict.fromkeys(topic for asked, topics in _OFFICES if asked.search(text) for topic in topics))
    for_the_number = bool(_NUMBER.search(text))
    for office, _ in _OFFICES:
        text = office.sub(" ", text)
    if for_the_number or _CALLS.search(text):
        rest = words_left(_without(text, _NUMBER, _CALLS, _ASKS_WHERE, _KIND, _BESIDE_A_NUMBER), names_of_places, asks_only_where=True)
    elif _ASKS_WHERE.search(text):
        rest = words_left(_without(text, _ASKS_WHERE, _KIND), names_of_places, asks_only_where=True)
    else:  # "general security in Homs", but not "how is general security in Homs?"
        rest = beside_places(_without(text, _KIND, _BARELY), names_of_places)
    return OfficesAskedFor([] if rest else topics, for_the_number and not rest)


def _without(text: str, *patterns: re.Pattern[str]) -> str:
    for pattern in patterns:
        text = pattern.sub(" ", text)
    return text
