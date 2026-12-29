"""Requests for a place to sleep that never say "hotel": "وين نام بحلب؟", "بدنا نبات ليلة", "I need a room".

Two kinds of words must meet anywhere in the message: one about a bed (to sleep, a room, a flat, a price for a night)
and one that looks for something ("وين", "بدي", "في", "any"). "ما عم بنام من الوجع" and "وين غرفة العرش؟" ask for no bed.
"""

from __future__ import annotations

import re
from typing import Tuple

from core.nlu.stay_wishes import find_wishes


def _words(*patterns: str) -> re.Pattern[str]:
    """Whole words, also after "و" ("وبدي")."""
    return re.compile(r"(?<!\S)و?(?:" + "|".join(patterns) + r")(?!\S)")


_NIGHTS = r"(?:(?:هال|ال|ل)?ليل(?:ه|تين)?|ليالي|ل?يومين|(?:كم|ل?ثلاث|ل?تلت|ل?اربع|ل?خمس|ل?اسبوع|شي) (?:يوم|ليله|ليالي|ايام))"
_AFTER_A_VERB = r"(?=$| (?:ب|ع|في |ف|قريب|رخيص|نضيف|مع |انا |نحنا |اذا |لما |وقت |بس |لحد |كم |شي |اليوم|هون|(?:هال|ال)?ليل))"

_LOOKS_FOR = _words(
    "وين", "فين", "لوين", "اين", "كيف",
    "بد(?:ي|نا|ها|و|هن|هم)", "ا?ريد", "نريد", "ابي", "نبي", "عا[وي]ز(?:ين|ه)?", "حاب(?:ب|ه|بين)", "ناوي(?:ين)?", "محتاج(?:ه|ين)?", "لازم(?:ني|نا)?",
    "ابحث", "(?:ب|م|من|ن|ا)?(?:دور|لاقي|حجز)", "احجزلي", "حجوزات", "استاجر", "نستاجر", "(?:دبر|لاقي)(?:لي|لنا)", "ب?ت?عرف(?:لي|لنا)", "ب?تنصح\\S*", "(?:ي|ت)?دل(?:ني|نا|وني|ونا)",
    "في", "شي", "هل", "عند(?:ك|كن|كم|كون)", "مكان", "محل", "مطرح", "منطقه", "اماكن", "محلات", "افضل", "احسن", "ارخص",
    "where", "which", "places?", "somewhere", "spots?", "areas?", "needs?", "wants?", "find", "looking", "any", "cheap", "book", "rent", "options?", "is there",
    "suggest\\w*", "recommend\\w*", "we+i?n", "wi+n", "wayn", "fe+n", "b[ae]?dd?(?:i|e|na)", "fi", "mkan", "ma7al", "ou", "nerede",
)
_BED = _words(
    # "وين نام صلاح الدين؟" is about him, so a verb of sleeping needs a place, a time or the end behind it
    rf"(?:ب|م|من|ن|ا|ي|بي|ت|بت)?نام(?:و|وا)?{_AFTER_A_VERB}",
    rf"(?:ب|من|ن|ا|ي|بي)?بات(?:و|وا)?{_AFTER_A_VERB}",
    rf"(?:ا|ن|من)بيت{_AFTER_A_VERB}",
    r"(?:لل)?نوم", r"(?:لل|ال)?(?:مبيت|منامه)", r"النوم(?= (?:ب|في )\S+)",
    r"(?:لل|ال)?سكن(?! (?:\S+ )?(?:فيه|فيها))",
    # "غرفة العرش" and "سرير المريض" are a room and a bed of something else
    r"ال(?:غرف|اوض)(?= (?:نضيف|النضيف|رخيص|الرخيص|فاضي|الفاضي|متوفر|المتوفر|متاح|المتاح))",
    r"(?:غرف(?:ه|تين)?|(?:ا|ق)وض(?:ه|تين)?|سرير|تخت|شق(?:ه|ق)|ستوديو|استديو)(?! ال| عمليات| طوارئ)",
    r"(?:هوتيل(?:ات)?|هوستي?ل|موتيل|بنسيون|شاليهات|نزل شبابي|بيوت? شباب)",
    r"sleep(?:ing)?", r"overnight", r"(?:stay|spend) the night", r"crash", r"rooms?", r"beds?", r"apartments?", r"studio", r"(?:spend|for) (?:the|a|one|two|\d) nights?",
    r"hostels?", r"motels?", r"guest ?houses?", r"lodgings?", r"bnb", r"b b", r"dormir", r"loger", r"chambre", r"kal\w+", r"pansiyon",
    r"(?:b|m|mn|bn|n|a|nn|mnn)?nam", r"ghorfe", r"ghurfe", r"ou?da",
)
# These need no other word
_PLAINLY: Tuple[re.Pattern[str], ...] = (
    re.compile(r"(?:^|(?<!\S)(?:في|شي|بدي|بدنا|اي) )نزل(?= (?:ب|في |رخيص|شبابي)|$)"),
    _words(r"(?:نزل شبابي|هوتيل(?:ات)?|هوستي?ل|بنسيون|hostels?|motels?|guest ?houses?|lodgings?|hebergement|auberge|konaklama)"),
    _words(r"(?:كم|قديش|اديش|بكم|سعر|اسعار|بتكلف|تكلفه)(?: \S+){0,2} ال?(?:ليله|غرفه|غرف|اوضه|مبيت|منامه)", r"ال?(?:غرفه|اوضه)(?: \S+)? (?:كم|قديش|اديش|بكم)"),
    _words(r"(?:بيت|بيوت|شقه|شقق|فيلا|غرفه|غرف|مزرعه|استراحه)(?: \S+){0,2} (?:لل|ال|ل)?(?:ا?يجار|اجار)", r"(?:ا|ن)?ستاجر (?:شي )?(?:بيت|شقه|فيلا|غرفه|اوضه|استراحه)"),
    _words(r"(?:بد(?:ي|نا|ها|و|هن)|حاب\S*|ناوي\S*) (?:\S+ )?(?:ا|ن|ي)(?:سكن|قيم)(?: \S+)?"),
    # To come down, to live and to sit are about a bed only right after "where", or for some nights
    re.compile(rf"(?<!\S)و?(?:وين|فين|لوين|اين) (?:\S+ ){{0,3}}?(?:(?:ب|من|ن|ا|بت)?(?:نزل|سكن)|منزل|ببيت|(?:من|ن|ا)قيم){_AFTER_A_VERB}"),
    re.compile(rf"(?<!\S)(?:ب|من|ن|ا)?(?:قعد|ضل|قضي|نزل|سكن|رتاح|مكث|بقي) (?:\S+ )?{_NIGHTS}(?!\S)(?=.*(?<!\S)(?:وين|فين|مكان|محل|مطرح)(?!\S))"),
    re.compile(rf"(?<!\S)(?:وين|فين|مكان|محل|مطرح) (?:\S+ ){{0,3}}?(?:ب|من|ن|ا)?(?:قعد|ضل|قضي|رتاح|مكث|بقي) (?:فيه )?(?:{_NIGHTS}|لبكرا|لبكره|للصبح)(?!\S)"),
)
_NO_BED = _words(
    r"(?:ما|مو|مش|مافي|مافيني|بلا|بدون) (?:(?:عم|رح|عاد|فيني|فينا|\S?قدر\S*|قادر\S*) ){0,3}(?:ب|م|من|ن|ا|ي|بي|ت)?نام\S*",
    r"مين (?:\S+ )?(?:سكن|نام|بات)",
    r"(?:cant|can t|cannot|not|never|didnt|did) (?:\S+ )?sleep",
    r"(?:room|bed) (?:with|for (?:the|our|a|my)(?! (?:night|week|couple|family)))",
    r"(?:ال|بال|من ال)?(?:سرفيس|باص|بولمان|ميكرو|موقف)",  # "وين انزل من السرفيس؟"
    r"crashed|car crash",
    r"(?:غرف\S*|سرير)(?: \S+)? (?:ب|بال|في |في ال)(?:قلعه|قصر|متحف|مشفي|مستشفي)",
)
# A bed is one wish of a whole trip ("خطة يومين مع المبيت"), unless the message asks where to sleep
_TRIP = _words(r"(?:ل|ب|ال|بال|لل)?(?:رحل\S*|خطه|برنامج)", r"مخطط\S*", r"trip", r"itinerary", r"plan", r"day")
_WHERE_TO_SLEEP = re.compile(rf"(?<!\S)(?:و?(?:وين|فين|اين) (?:\S+ ){{0,3}}?(?:ب|م|من|ن|ا)?(?:نام|بات){_AFTER_A_VERB}|where (?:\S+ ){{0,3}}?sleep(?!\S))")


# "فندق جنب كراج البولمان" and "hotel with parking" are about the hotel, "الباص جنب الفندق" is about the bus
_HOTEL = r"(?:فندق|فنادق|اوتيل|اوتيلات|منتجع|شقه|hotels?|resorts?)"
_HOTEL_NEAR = re.compile(rf"(?<!\S)\S?{_HOTEL} (?:\S+ ){{0,3}}?(?:قريب|قريبه|قرب|جنب|حد|مقابل|near|close to|next to) ")
_HOTEL_WITH_PARKING = re.compile(rf"(?<!\S)\S{{0,2}}{_HOTEL}(?!\S)")


def is_about_a_hotel(words: str) -> bool:
    """True if a bus station or a parking lot in the question only says where the hotel should be or what it should have."""
    text = words.replace("ة", "ه").lower()
    return bool(_HOTEL_NEAR.search(text)) or ("parking" in find_wishes(text) and bool(_HOTEL_WITH_PARKING.search(text)))


def asks_for_a_bed(words: str) -> bool:
    """`words` are normalized and without punctuation."""
    text = words.replace("ة", "ه")
    if _NO_BED.search(text):
        return False
    if _TRIP.search(text):
        return bool(_WHERE_TO_SLEEP.search(text))
    # "شقة مع مطبخ" says what the flat should have
    return any(p.search(text) for p in _PLAINLY) or bool(_BED.search(text) and (_LOOKS_FOR.search(text) or find_wishes(text)))
