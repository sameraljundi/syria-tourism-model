"""Questions about a whole trip: "one week in Syria", "برنامج ٣ أيام بالشام", "best time to visit Aleppo", "كيف الطقس بالساحل؟"."""

from __future__ import annotations

import re
from typing import Collection, List, NamedTuple, Optional, Tuple

from search_geo.arabic_normalizer import strip_proclitic_token

PLAN, SEASON, WEATHER = "plan", "season", "weather"
_BEFORE = r"(?:و|ف)?(?:عال|بال|لل|هال|ال|ب|ل|ع)?"


def _words(*patterns: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\S){_BEFORE}(?:" + "|".join(patterns) + r")(?!\S)")


_NUMBERS = {
    "واحد": 1, "وحده": 1, "تنين": 2, "تلت": 3, "تلات": 3, "ثلاث": 3, "تلاته": 3, "ثلاثه": 3, "اربع": 4, "اربعه": 4, "خمس": 5, "خمسه": 5, "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7,
    "تمن": 8, "تمان": 8, "تمانيه": 8, "ثماني": 8, "ثمانيه": 8, "تسع": 9, "تسعه": 9, "عشر": 10, "عشره": 10,
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12, "fourteen": 14, "couple of": 2, "a couple of": 2,
}
_LENGTHS = {
    "يوم": 1, "يومين": 2, "يومان": 2, "ايام": 1, "تيام": 1, "ليله": 1, "ليلتين": 2, "ليالي": 1, "اسبوع": 7, "اسبوعين": 14, "اسابيع": 7,
    "day": 1, "days": 1, "night": 1, "nights": 1, "week": 7, "weeks": 7, "weekend": 2, "ويك اند": 2, "ويكند": 2, "fortnight": 14,
}
_SAYS_ITSELF = {"يوم", "يومين", "يومان", "ليله", "ليلتين", "اسبوع", "اسبوعين", "week", "weekend", "ويك اند", "ويكند", "fortnight"}  # needs no number
# "الليلة", "هاليومين" and "هالأسبوع" are about now
_DURATION = re.compile(
    r"(?<!\S)(?:و|ف)?(?:ب|ل|ع)?(?:(\d{1,2}|" + "|".join(sorted(_NUMBERS, key=len, reverse=True)) + r") )?(" + "|".join(sorted(_LENGTHS, key=len, reverse=True)) + r")(?: (?:واحد|وحده))?(?!\S)"
)
_A_PLAN = _words(
    "برنامج(?:ي|نا)?", "برامج", "خط(?:ه|ط)", "جدول", "رحل(?:ه|تي|تنا)", "رحل(?:ه|ات) سياحيه", "itinerar(?:y|ies)", "plan(?:s|ning)?", "trip", "holidays?", "vacation", "schedule", "program(?:me)?",
)
_EACH_DAY = _words(
    "يوم بيوم", "كل يوم(?: بيومه)?", "بالتفصيل", "مفصل(?:ه)?", "تفصيلي(?:ه)?", "(?:on )?(?:each|every) day", "day by day", "day to day", "per day", "daily", "detailed", "in (?:more |full )?detail",
)
_ASKS_FOR_IT = _words(
    "رتب(?:لي|لنا|يلي|ولي|ولنا)", "نظم(?:لي|لنا)", "خطط(?:لي|لنا)?", "عمل(?:لي|لنا|يلي|ولي)", "اعمل(?:لي|لنا|يلي|ولي)", "[بنا]?عمل", "اقترح(?:لي|ي|وا)?", "[اع]?عطيني", "ساعدني (?:ب|ع|اعمل|خطط)", "في", "شو", "هل",
    "بدي", "بدنا", "حابب(?:ه|ين)?", "حابين", "عندي", "عنا", "معي", "معنا", "[ابن]?شوف", "[ابن]?زور", "[ابن]?قضي", "[ابن]?مضي", "[ابن]?روح", "[ابن]?سافر", "بقدر", "فيني", "فينا", "لازم", "بدها", "بده",
    "[بت]?ي?كفي", "كافي(?:ه)?", "كيف", "وين (?:[ابن]?روح|[ابن]?زور|[ابن]?سافر)", "علي", "الي", "مع", "او", "لو سمحت(?:و|وا)?", "سياحي(?:ه)?", "زيار(?:ه|تي|تنا)", "سفر(?:ه|تي|تنا)?", "اجاز(?:ه|تي)", "عطل(?:ه|تي)", "حلو(?:ه)?", "منيح(?:ه)?",
    "كامل(?:ه)?", "قصير(?:ه)?", "طويل(?:ه)?", "سريع(?:ه)?", "مناسب(?:ه)?", "اول مره", "عيل(?:ه|تي|تنا)", "عائل(?:ه|تي|يه)", "ولاد(?:ي|نا)?", "اولاد(?:ي|نا)?", "اطفال", "صغار", "مده", "مدينه", "محافظه", "قلب",
    "help (?:me|us) (?:to )?plan", "i", "we", "you", "me", "us", "my", "our", "a", "an", "the", "in", "on the", "to", "for", "of", "with", "and", "or", "at", "around", "do", "does", "can", "could", "should", "would", "will", "like", "want", "need", "have", "ve", "got",
    "is", "are", "it", "be", "there", "what", "which", "how", "short", "give", "make", "create", "build", "prepare", "organi[sz]e", "suggest", "recommend", "please", "good", "nice", "best", "perfect", "full", "whole", "quick", "first time",
    "see", "visit", "spend", "stay", "go", "going", "travel(?:l?ing|l?er)?", "explore", "enough", "days", "time", "only", "just", "kids?", "children", "family", "couple", "solo", "tourist", "tourism", "sightseeing", "city", "governorate", "any", "some", "about", "ideas?", "say",
)
_ASKS_TO_HEAR_OF_IT = _words("show", "tell", "describe", "explain", "details?", "[اح]*كي(?:لي|لنا)", "خبرني", "اشرح(?:لي|لنا)?", "[وف]?رجيني", "تفاصيل", "شو")
_HOW_LONG = _words("كم (?:يوم|ليله)", "[اق]ديش (?:لازم|بدي|بدها|ضل|ابقي)", "how (?:long|many (?:days|nights|weeks))")
# "how long is the trip to Aleppo?" asks for the road, and "how long can I stay?" for the visa
_ON_THE_WAY = _words("go(?:ing)?", "travel(?:l?ing)?", "trip", "get", "can", "بقدر", "فيني", "سفر", "رحله", "[ابن]?روح", "[ابن]?سافر")
_STAYS = _words("stay")
_IS_MINE = _words("عندي", "عنا", "معي", "معنا", "have", "ve", "got")

_MONTHS: Tuple[Tuple[int, str], ...] = (
    (12, "كانون الاول"), (1, "كانون (?:الثاني|التاني)"), (2, "شباط"), (3, "اذار"), (4, "نيسان"), (5, "ايار"), (6, "حزيران"), (7, "تموز"), (8, "شهر اب"), (9, "ايلول"), (10, "تشرين الاول"), (11, "تشرين (?:الثاني|التاني)"),
    (1, "يناير"), (2, "فبراير"), (3, "مارس"), (4, "ابريل"), (5, "مايو"), (6, "يونيو"), (7, "يوليو"), (8, "اغسطس"), (9, "سبتمبر"), (10, "اكتوبر"), (11, "نوفمبر"), (12, "ديسمبر"),
    # "may i" is no month, and "march" can be one of soldiers
    (1, "january|jan"), (2, "february|feb"), (3, "(?:in|during|of) march"), (4, "april"), (5, "(?:in|during|of) may"), (6, "june"), (7, "july"), (8, "august"), (9, "september"), (10, "october"), (11, "november"), (12, "december"),
)
_SEASONS: Tuple[Tuple[Tuple[int, ...], str], ...] = (
    ((3, 4, 5), "ربيع|springtime|(?:in|during) (?:the )?spring"), ((6, 7, 8), "صيف(?:يه)?|summer(?:time)?"), ((9, 10, 11), "خريف|autumn|(?:in|during) (?:the )?fall"), ((12, 1, 2), "شتا|شتاء|شتي|شتويه|winter(?:time)?"),
    ((12, 1), "كانون"), ((10, 11), "تشرين"),
)
_MONTH_NUMBER = re.compile(rf"(?<!\S){_BEFORE}شهر (1[0-2]|[1-9])(?!\S)")
_BEST_TIME = _words(
    "(?:احسن|افضل|انسب|احلي) (?:وقت|اوقات|شهر|شهور|اشهر|فصل|موسم|توقيت|فتره)", "(?:باي|اي|ايا|شو) (?:شهر|وقت|فصل|موسم)",
    "(?:best|good|right|ideal|nicest|perfect) (?:time|times|month|months|season|period)(?: of (?:the )?year)?", "(?:which|what) (?:months?|season|time of (?:the )?year)",
)
_WHEN = _words("متي", "امتي", "امتا", "ايمت", "ايمتي", "ايمتا", "when")
_TO_GO = _words("[ابن]?زور", "زيار(?:ه|تي)", "[ابن]?روح", "[ابن]?سافر", "سفر", "سياحه", "[ابن]?جي", "انزل", "visit(?:ing)?", "go(?:ing)?", "come", "travel(?:l?ing)?", "trip", "tourism", "see")
_SAYS_NO_MORE_OF_TIME = _words(
    "هو", "هي", "هل", "في", "علي", "الي", "شو", "بدي", "بدنا", "لازم", "بنصح", "بتنصحني", "بيكون", "(?:من |ب)?(?:ال)?سنه", "منيح(?:ه)?", "مناسب(?:ه)?", "حلو(?:ه)?", "الواحد", "كيف", "بصير", "is", "it", "the", "a", "to", "in", "for", "of", "i", "we", "should", "would", "do", "does", "can",
    "you", "recommend", "suggest", "what", "that", "there", "be", "good", "ok", "okay", "worth", "nice", "like", "how", "about", "during", "year", "time", "or", "and", "if",
)
# "what to do in Aleppo in July" asks for sights
_WHAT_IS_THERE = _words("شو", "وين", "what (?:to|can|should|could|is there|are)", "where")
_WEATHER = _words("طقس", "جو", "مناخ", "weather", "climate", "forecast", "(?:شو|[اق]ديش|كم) (?:ال)?درج(?:ه|ات) (?:ال)?حراره", "(?:what|how)(?: \\w+){0,3} temperatures?")  # without the question it can be fever
_WARM_OR_COLD = _words("بارد(?:ه)?", "برد", "شوب", "حار(?:ه)?", "حر", "دافي", "دافئ", "مطر", "امطار", "[بت]*تمطر", "[تث]لج", "[تث]لوج", "[بت]*تلج", "cold", "hot", "warm", "rain(?:y|s|ing)?", "snow(?:y|s|ing)?", "sunny", "humid")
_NOW = _words("هلق", "هلا", "اليوم", "بكرا", "بكره", "بالليل", "ليل", "كتير", "هالايام", "هاليومين", "now", "today", "tonight", "tomorrow", "currently", "very", "too", "really", "these days", "this week", "at night", "get", "will", "are")


class TripQuestion(NamedTuple):
    kind: str
    days: Optional[int] = None
    months: Tuple[int, ...] = ()  # those of "in December" or "in winter"
    day_by_day: bool = False
    how_long: bool = False  # "how many days do I need?"


_HOW_LONG_IS_THE_WAY = re.compile(r"(?<!\S)(?:مده (?:ال)?(?:رحله|طريق|سفر\S*) (?:(?:ل|ع|الي |علي )\S+|ال\S+$)|how long (?:is|does|will|would) (?:the |a |my |our )?(?:trip|journey|ride|drive|bus|way)(?!\S))")


def asks_about_a_trip(words: str, place_words: Collection[str], *, says_where: bool) -> Optional[TripQuestion]:
    """None when the message says anything else: "3 days without water" is not about a plan. `words` are normalized, and `says_where` is true for a governorate, a region or Syria."""
    text = words.replace("ة", "ه").strip()
    if _HOW_LONG_IS_THE_WAY.search(text):
        return None
    places = {w.replace("ة", "ه") for w in place_words} | {"سوريا", "سوريه", "syria", "الساحل", "ساحل"}

    def says_no_more(rest: str) -> bool:
        return all(not places.isdisjoint(_forms(word)) for word in rest.split())

    if _WEATHER.search(text) or _WARM_OR_COLD.search(text):
        rest, months = _without_months(text)
        known = bool(_WEATHER.search(text)) or not _WHAT_IS_THERE.search(text) and "what is" not in text and (says_where or bool(months))
        return TripQuestion(WEATHER, months=months) if known and says_no_more(_without(rest, _WEATHER, _WARM_OR_COLD, _NOW, _SAYS_NO_MORE_OF_TIME)) else None
    rest, months = _without_months(text)
    asks_when = _WHEN.search(text) and _TO_GO.search(text) or months and not _WHAT_IS_THERE.search(text)
    if _BEST_TIME.search(text) or says_where and asks_when:
        if says_no_more(_without(rest, _BEST_TIME, _WHEN, _TO_GO, _SAYS_NO_MORE_OF_TIME)):
            return TripQuestion(SEASON, months=months)
    day_by_day = bool(_EACH_DAY.search(text))
    text, rest = _EACH_DAY.sub(" ", text), _EACH_DAY.sub(" ", rest)
    how_long, a_plan = bool(_HOW_LONG.search(text)), bool(_A_PLAN.search(text))
    days = None if how_long else max((_days_in(found) or 0 for found in _DURATION.finditer(text)), default=0) or None  # "3 days and 2 nights"
    if not (a_plan or how_long or days) or _STAYS.search(text) and not how_long:
        return None  # "stay 3 nights in Damascus" asks for a hotel
    if how_long and (_ON_THE_WAY.search(text) or _DURATION.search(_HOW_LONG.sub(" ", text))):
        return None  # "قديش بدي ل٣ أيام بالشام؟" is about the price
    if not says_where and (how_long or _IS_MINE.search(text) and not (a_plan and days)) or not a_plan and not says_where and not _only_says_how_long(text):
        return None  # "how long do I have?", "I have one day only"
    if any(before in ("من", "from") and not places.isdisjoint(_forms(word)) for before, word in zip(text.split(), text.split()[1:])):
        return None  # "رحلة من الشام لحلب" asks for the road
    return TripQuestion(PLAN, days=days, months=months, day_by_day=day_by_day, how_long=how_long) if says_no_more(_without(rest, _HOW_LONG, _DURATION, _A_PLAN, _ASKS_FOR_IT)) else None


def may_ask_for_a_plan(words: str) -> bool:
    """A quick look: "2 days", "plan", "رحلة"."""
    text = words.replace("ة", "ه")
    return bool(_DURATION.search(text) or _A_PLAN.search(text) or _HOW_LONG.search(text))


def without_plan_words(words: str) -> str:
    """ "classic damascus spine" of "the classic damascus spine plan, day by day"."""
    return _without(words.replace("ة", "ه"), _EACH_DAY, _DURATION, _A_PLAN)


def only_asks_for_a_plan(word: str) -> bool:
    """ "please", or "show" of "show me the express inland spine"."""
    return not _without(word, _ASKS_FOR_IT, _ASKS_TO_HEAR_OF_IT).split()


def _only_says_how_long(text: str) -> bool:
    """ "3 days", after a question about Aleppo."""
    return not _DURATION.sub(" ", text).replace("for", " ").split()


def _days_in(found: re.Match[str]) -> Optional[int]:
    if not found[1] and found[2] not in _SAYS_ITSELF:
        return None  # "a few days"
    number = _NUMBERS.get(found[1] or "", 0) or int(found[1] or 1)
    return number * _LENGTHS[found[2]]


def _without_months(text: str) -> Tuple[str, Tuple[int, ...]]:
    months: List[int] = []
    for found in _MONTH_NUMBER.finditer(text):
        months.append(int(found[1]))
    rest = _MONTH_NUMBER.sub(" ", text)
    for these, name in (*(((number,), name) for number, name in _MONTHS), *_SEASONS):
        pattern = _words(f"(?:{name})")
        if pattern.search(rest):
            rest, months = pattern.sub(" ", rest), [*months, *these]
    return rest, tuple(dict.fromkeys(months))


def _without(text: str, *patterns: re.Pattern[str]) -> str:
    for pattern in patterns:
        text = pattern.sub(" ", text)
    return text


def _forms(word: str) -> set[str]:
    bare = strip_proclitic_token(word)
    return {word, bare, bare.removeprefix("ال"), word.removeprefix("ال")}
