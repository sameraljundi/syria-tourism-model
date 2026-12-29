"""Questions about the security of a place: "هل دمشق آمنة؟", "خطر روح عالرقة؟", "كيف الوضع بحمص؟", "Is Palmyra safe?".

The guide cannot see today's situation, so these questions get what it does not know, dated facts and where to check, and never
a list of sights, which would read as a yes. "السباحة آمنة هون؟", "في أمان الله" and "بدي فندق آمن" are about something else.
"""

from __future__ import annotations

import re
from typing import Collection, List, Literal

SafetyTopic = Literal["how_safe", "war_remnants", "woman_alone"]

_BEFORE = r"(?:و|ف)?(?:عال|بال|لل|كال|ال|ب|ل|ع|ك)?"


def _words(*patterns: str, before: str = _BEFORE) -> re.Pattern[str]:
    return re.compile(rf"(?<!\S){before}(?:" + "|".join(patterns) + r")(?!\S)")


# "الأمن" alone is the police, "أمن" and "الأمان" are safety
_SAFE = _words("[او]?امن(?:ه|ين|ات)?", "ا?امان", "بامان", "مامون(?:ه)?", "safe(?:ly|ty)?", "unsafe", "secure", "amn?eh", "aman", before="(?:و|ف|ب)?(?:ال(?!امن(?!\\S)))?")
_SAFEST = _words("(?:ا|اا)?امن (?:مكان|منطقه|مدينه|محافظه|حي|فندق|بلد)", "(?:اكتر|اكثر) \\S+ (?:امنه?|امانا?)", "safest")
_SECURITY = re.compile(
    r"(?<!\S)(?:\S*(?:وضع|اوضاع|حاله|احوال|ظروف|مشاكل|مخاطر|نواحي|ناحيه) \S*امني(?:ه)?|\S*(?:وضع|حاله) (?:ال)?امن|امنيا|"
    r"security (?:situation|conditions?|risks?|issues?|problems?)|travel (?:warnings?|advisor\w+|advice)|(?:ال)?امن و(?:ال)?امان|"
    r"(?:هل|انه|مو|مش|ليس) من ال?امن|من ال?امن (?:ان|انو|السفر|الذهاب|زياره|المجيء)|(?:ال)?امن (?:منيح|مستتب|مستقر|تمام|كويس|ممسوك)|(?:تحذير|تحذيرات|نصيحه|نصايح|نصائح) (?:ال)?سفر)(?!\S)"
)
_DANGER = _words("خطر(?:ه|ين)?", "خطير(?:ه|ين)?", "مخاطر", "خطوره", "dangerous", "danger", "risky?", "risks", "khatar", "khateer")
_FEAR = _words("[بن]?خاف", "خايف(?:ه|ين)?", "خوف", "[بي]خوف", "afraid", "scared", "worr(?:y|ied)", "bkhaf", before="و?")
# "هل عادي روح على حمص؟", "Is Homs ok to visit?"
_FINE = _words("عادي", "ok", "okay", "fine", "alright", before="")
_GO = _words(
    "[ابن]?روح", "[ان]?ذهب", "الذهاب", "ذهاب", "[ابن]?سافر", "السفر", "سفر", "[ابن]?زور", "زياره", "[ابن]?نزل", "[ابن]?جي", "[ابن]?طلع", "[ابن]?فوت", "[ابن]?ت?مشي", "[ابن]?تمشي", "[ابن]?تجول",
    "رحلتي", "رحلتنا", "طيارتي", "طيارتنا", "my flight", "our flight", "go(?:ing)?", "travel(?:ing|ling)?", "visit(?:ing)?", "trip", "walk(?:ing)?", "come", "coming", before="(?:و|ع|ب|ل)?",
)
_THERE_IS = r"(?:في|فيه|فيها|اكو|هل|صاير|عم يصير|بيصير|لسا|لسه|لساتو|بعد|مازال|ما زال|there(?: is| are)?|is there|are there|any|still)"
_WAR_REMNANTS = _words("mukhallafat harb", "الغام", "لغم", "(?:مخلفات|بقايا) (?:ال)?حرب", "(?:ذخائر|قذايف|قذائف|قنابل|اجسام) (?:غير|ما|مو) \\S+", "(?:land)?mines?", "uxo", "unexploded \\w+", "algham", "remnants of war", "war remnants")
_VIOLENCE = (
    r"(?:ال)?(?:قصف|تفجير(?:ات)?|انفجار(?:ات)?|خطف|حرب|معارك|معركه|قتال|قتل|داعش|ارهاب(?:يين)?|مسلحين|اشتباك(?:ات)?|توتر(?:ات)?|فلتان|غارات|"
    r"war|fighting|clash(?:es)?|bomb(?:s|ing|ings)?|attacks?|terroris[mt]s?|kidnapping|shelling|airstrikes?|isis|violence)"
)
_TROUBLE = re.compile(rf"(?<!\S){_THERE_IS} (?:\S+ )?(?:مشاكل|trouble|unrest)(?!\S)")
_VIOLENCE_NOW = re.compile(
    rf"(?<!\S){_THERE_IS} (?:\S+ )?{_VIOLENCE}(?!\S)|(?<!\S)(?:ال)?حرب (?:خلصت|انتهت|وقفت|لسا|لسه)(?!\S)|(?<!\S)(?:خلصت|انتهت|وقفت) (?:ال)?حرب(?!\S)|"
    r"(?<!\S)war (?:\S+ ){0,2}(?:over|ended|finished|going on)(?!\S)"
)
_SYRIA = _words("سوري(?:ا|ه)", "البلد", "syria")
# "كيف الوضع بحمص؟": the situation, when the message asks about nothing else
_SITUATION = _words("(?:ال)?(?:وضع|اوضاع|احوال)", "situation", before="(?:و|ب)?")
_WORDS_ABOUT_IT = _words("(?:ال)?(?:وضع|اوضاع|احوال|حاليا|حالي|هلا|هلء|الان|هالايام|الحالي|الحاليه|العام|عام|عموما|تمام|منيح|هادي|مستقر|طبيعي|امن|مطمن|[بي]خوف|اخبار|بلد)", "situation", "stable", "calm", "normal", "like", "right", "now", "today", "currently", "these", "days", "general", before="(?:و|ب)?(?:ال)?")
# "شو صار بالشام؟": the news, unless the traveler asks what to do there or about one place with a history of its own
_NEWS = re.compile(
    r"(?<!\S)(?:(?:شو|ايش|ماذا|شنو) (?:عم )?(?:صار|صاير|صايره|يصير|بيصير|حصل|يحصل|حدث|يحدث)|what (?:s |is |has )?(?:been )?(?:happening|going on|happened))(?!\S)"
)
_NEWS_WORDS = _words("صار", "صاير(?:ه)?", "[بي]{0,2}صير", "[يت]?حصل", "[يت]?حدث", "مبارح", "امبارح", "امس", "happen(?:ed|ing)", "going", "yesterday", before="")
_FREE_TIME = _words("weekend", "tonight", "evening", "events?", "festivals?", "الليله", "سهره", "فعاليات", "حفلات", "مهرجان", before="")
_WOMAN = _words(
    "بنت", "بنات", "مرا", "مره لحال\\S*", "امراه", "نسوان", "نساء", "صبيه", "صبايا", "wom[ae]n", "female", "girls?", "lady", "ladies", before="(?:و|ف)?(?:لل|ال|ك|ل)?"
)
# What else can be safe or dangerous, and the forces called "security"
_SOMETHING_ELSE = _words(
    "سباحه", "sibaha", "نار", "حرايق", "حرائق", "(?:camp)?fires?", "[بتني]?سبح", "سباحين", "مي", "ميه", "مياه", "مايه", "[بتني]?شرب", "حليب", "[بتني]?اكل", "طعام", "[بتني]?وصل", "swim\\w*", "water", "drink\\w*", "eat(?:ing)?", "food", "get to", "to get",
    "كهربا", "كهرباء", "غاز", "دوا", "دواء", "ادويه", "لقاح", "مرض", "حراره", "عمليه", "medicines?", "vaccines?", "افع(?:ي|ي)", "حيه", "عقرب", "كلاب", "snakes?", "dogs?",
    "نت", "انترنت", "واي ?فاي", "wi ?fi", "website", "تطبيق", "app", "دفع", "صندوق", "امانات", "box", "locker", "pay\\w*", "مصاعد", "مصعد", "غوص", "diving",
)
# Goodbyes and good wishes, the UNESCO list of sites in danger, the police, and what a word means
_OTHER_PHRASES = re.compile(
    r"(?<!\S)(?:(?:في|ب|مع)? ?ا?امان (?:الله|اله|allah)|(?:b|fi)? ?aman allah|safe (?:travels?|arrival|trip|journey|and sound)|"
    r"(?:arrived?|got \S+|came back) safely|danger list|heritage (?:sites? )?in danger|(?:قايمه|قائمه) الخطر|معرضه? للخطر|"
    r"\S*تراث\S* (?:\S+ ){0,2}في خطر|\S*امن (?:ال)?(?:دوله|عام|داخلي|جوي|سياسي|عسكري|جنائي)|\S*حزام (?:ال)?امان|seat ?belts?|يعني|معني|معناها?|mean(?:ing)?)(?!\S)"
)
# "بدي فندق آمن" looks for a hotel, "آمن نام بحمص؟" asks about Homs
_LOOKS_FOR_A_PLACE = re.compile(
    r"(?<!\S)و?(?:وين|فين|اين|بد(?:ي|نا)|دلني|دلوني|اقترح\S*|انصح\S*|رتبلي|نظملي|عطيني|خطه|برنامج|where|find|suggest\S*|recommend\S*|looking|plan|itinerary)(?!\S)"
)
_SAFE_ROOM = re.compile(r"(?<!\S)(?:فندق|اوتيل|نزل|غرفه|شقه|مكان للنوم) امنه?(?!\S)|(?<!\S)safe (?:\S+ )?(?:hotels?|hostels?|guest ?houses?|rooms?|accommodation|places? to stay)(?!\S)")
# Kinds of place that a word like "آمن" can describe. For food, a taxi or a doctor it is another question
_ABOUT_WHERE = ("general_syria", "heritage_places", "religious_heritage", "outdoor_activity", "stays", "trip_planning", "evening_culture", "cultural_music_events", "intercity_transit")


def safety_topics(words: str, *, other_topic: str, left_words: Collection[str], place_words: Collection[str]) -> List[SafetyTopic]:
    """What the message asks about the security of a place, or nothing. `words` are normalized and without punctuation.

    `left_words` are the words that the router could not explain, `place_words` those of the governorates it found.
    """
    text = words.replace("ة", "ه").strip()

    def says(*patterns: re.Pattern[str]) -> bool:
        return any(p.search(text) for p in patterns)

    if says(_OTHER_PHRASES):
        return []
    goes, remnants = says(_GO), says(_WAR_REMNANTS)
    known = {w.replace("ة", "ه") for w in place_words}
    somewhere = bool(place_words) or says(_SYRIA)
    only_the_situation = (says(_SITUATION) or asks_for_news(text)) and somewhere and all(
        (w := left.replace("ة", "ه")) in known or w.removeprefix("ب") in known or _WORDS_ABOUT_IT.search(w) or _NEWS_WORDS.search(w)
        for left in left_words
    )
    about_security = (
        says(_SECURITY, _SAFEST, _VIOLENCE_NOW)
        or (says(_FEAR) and goes)
        or (somewhere and (says(_TROUBLE) or (says(_FINE) and goes) or (says(_FEAR) and re.search(_VIOLENCE, text) is not None)))
        or only_the_situation
    )
    if not about_security and not remnants:
        if other_topic not in _ABOUT_WHERE or says(_SOMETHING_ELSE) or not says(_SAFE, _DANGER):
            return []
        if other_topic != "general_syria" and says(_LOOKS_FOR_A_PLACE, _SAFE_ROOM):
            return []
    return topics_for_a_traveler(text)


def topics_for_a_traveler(words: str) -> List[SafetyTopic]:
    """The facts for a message that is about security. The advice for the whole country stands last: it ends with where to check."""
    text = words.replace("ة", "ه").strip()
    return [*(["war_remnants"] if _WAR_REMNANTS.search(text) else []), *(["woman_alone"] if _WOMAN.search(text) else []), "how_safe"]


def asks_for_news(words: str) -> bool:
    """True for "شو صار بالشام؟" and "What is happening in Aleppo?"."""
    text = words.replace("ة", "ه").strip()
    return bool(_NEWS.search(text)) and not _FREE_TIME.search(text)


def says_safe(words: str) -> bool:
    """True when a question about something else also asks whether it is safe: "السباحة آمنة هون؟", "بدي فندق آمن"."""
    text = words.replace("ة", "ه").strip()
    return bool(_SAFE.search(text) or _DANGER.search(text)) and not _OTHER_PHRASES.search(text)
