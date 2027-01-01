"""Questions about what is around: "وين أقرب جامع؟", "where is the toilet?". The app does not know where the traveler is, so it has to ask."""

from __future__ import annotations

import re
from typing import Collection, Dict, NamedTuple, Optional

_BEFORE = r"(?:و|ف)?(?:عال|بال|لل|هال|ال|ب|ل|ع)?"


def _words(*patterns: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\S){_BEFORE}(?:" + "|".join(patterns) + r")(?!\S)")


_NEAR = _words("[اق]?قرب", "اقرب", "قريب(?:ه|ين)?", "جنب(?:ي|نا)", "حد(?:ي|نا)", "حوالي(?:ي|نا)?", "حولي", "هون", "مني", "nearest", "closest", "(?:near(?:by)?|a?round|close to|next to)(?: me| us| here)?", "close by", "here")
_AROUND_ME = _words("حوالي(?:ي|نا)", "حولي", "جنب(?:ي|نا)", "حد(?:ي|نا)", "مني", "هون", "(?:near(?:by)?|a?round|close to|next to) (?:me|us)", "here")
_WHERE = _words("وين", "وينو", "وينه", "وينها", "فين", "اين", "where", "wheres")
_PRAY = _words("[ابن]?صلي", "بدي صلي", "مصلي", "pray", "prayer(?: room)?")
# One word for a kind of place. A name has another word: "وين الجامع الأموي؟"
_A_PLACE = _words(
    "جامع", "مسجد", "جوامع", "كنيسه", "كنايس", "دير", "متحف", "قلعه", "حديقه", "جنينه", "شاطي", "شاطئ", "بحر", "مرفا", "ميناء", "مينا", "مطار", "كراج", "كراجات", "محطه(?: (?:باص(?:ات)?|بولمان|قطار))?", "بولمان", "كافيه", "مقهي", "قهوه", "سوق", "حمام", "ساحه",
    "مركز(?: المدينه| البلد)?", "سينما", "مول", "mosque", "church", "monastery", "museum", "castle", "citadel", "park", "beach", "sea", "harbou?r", "port", "airport", "(?:bus|train) (?:station|stop)", "station", "cafe", "coffee(?: shop)?", "market", "souq", "souk",
    "hammam", "city cent(?:er|re)", "downtown", "center", "centre", "mall", "cinema", "square", "something", "anything", "شي",
)
_SAYS_NO_MORE = _words("في", "شو", "هل", "بدي", "بدنا", "لو سمحت(?:و|وا)?", "please", "is", "are", "the", "there", "to", "a", "any", "what", "can", "i", "we", "find", "الله يخليك", "ضروري", "كتير", "روح", "نروح")


class Service(NamedTuple):
    name_ar: str
    name_en: str
    asked: re.Pattern[str]
    also: re.Pattern[str] = _words("في")  # words that ask for the same: "رقم السفارة", "is the airport open?"


EMBASSY, FLIGHT, AID, WATER, LANGUAGE = "embassy", "flight", "aid", "water", "language"
MAY_BE_IN_TROUBLE = frozenset({"pharmacy", EMBASSY, FLIGHT, AID, WATER, "electricity", "internet"})  # these answers keep the emergency numbers
IN_A_RESTAURANT = frozenset({"tips", "alcohol"})  # "do I need to tip in restaurants?" asks for no restaurant
_WHERE_WITH_WINE = _words("best", "good", "with", "وين", "where", "احسن", "افضل", "في[هو]ا?", "مع")
# What travelers ask for and no table has. A shop or a bus stop with a similar name is no answer
SERVICES: Dict[str, Service] = {
    "toilet": Service("للمراحيض العامة", "public toilets", _words("تواليت(?:ات)?", "توليت", "مرحاض", "مراحيض", "دور(?:ه|ات) (?:ال)?مياه", "حمام(?:ات)? (?:ال)?عام(?:ه)?", "(?:public )?(?:toilets?|restrooms?|bathrooms?|washrooms?)", "wc")),
    "fuel": Service("لمحطات الوقود", "petrol stations", _words("محط(?:ه|ات) (?:ال)?(?:بنزين|وقود|مازوت)", "كازي(?:ه|ات)", "بنزين", "مازوت", "(?:gas|petrol|fuel) stations?", "petrol", "fuel", "diesel")),
    "pharmacy": Service("للصيدليات", "pharmacies", _words("صيدلي(?:ه|ات)", "pharmac(?:y|ies)", "drug ?stores?")),
    "parking": Service("لمواقف السيارات", "car parks", _words("موقف (?:ال)?سيارات", "مواقف (?:ال)?سيارات", "موقف (?:ال)?سياره", "صف (?:ال)?سيار(?:ه|تي)", "parking(?: lot| space)?", "car parks?")),
    "supermarket": Service("للسوبرماركت", "supermarkets", _words("سوبر ?ماركت", "بقالي(?:ه|ات)", "supermarkets?", "grocer(?:y|ies)(?: stores?| shops?)?")),
    # "السفارة الألمانية", "قنصلية تركيا", "the US embassy": the word next to it is the country
    EMBASSY: Service(
        "للسفارات والقنصليات", "embassies and consulates",
        _words(r"(?:سفار(?:ه|ات|تي|تنا)|قنصلي(?:ه|ات))(?: (?!و)\S+)?", r"(?:\S+ )?(?:embass(?:y|ies)|consulates?)(?: of (?:the )?\S+)?"),
        _words("رقم", "ارقام", "تلفون", "هاتف", "عنوان", "موقع", "احتاج", "محتاج(?:ه)?", "my", "need", "phone", "number", "address", "contact", "call", "website"),
    ),
    FLIGHT: Service(
        "للمطارات والرحلات الجوية", "airports and flights",
        # "طيران فوق دمشق" and "طيارات على إدلب" are warplanes, so a plane alone is not enough
        _words(
            "مطار(?:ات)?", "رحل(?:ه|ات) (?:طيران|جويه)", "(?:تذكره|تذاكر|حجز|احجز|شرك(?:ه|ات)|خطوط) (?:ال)?(?:طيران|طياره|جويه)", r"(?:طيران|طياره) من \S+ (?:ل|الي |ع|علي )\S+", r"طيران ل\S+",
            "airports?", "flights?", "airlines?", "(?:air|plane) tickets?", r"fly (?:to|from) \S+",
        ),
        _words(
            r"(?:من|الي|علي|from|to) (?:the )?\S+", "دولي", "مفتوح(?:ه)?", "مسكر(?:ه)?", "مغلق(?:ه)?", "شغال(?:ه)?", "بيشتغل", "فاتح", "رقم", "تلفون", "هاتف", "phone", "number", "contact", "تذكره", "تذاكر", "حجز", "احجز", "شركات?", "بعيد", "ابعد", "بيبعد", "يبعد", "كم", "عن", "سوريا", "سوريه", "international", "open", "closed", "working", "operating",
            "tickets?", "book", "direct", "far", "how", "which", "do", "does", "syria",
        ),
    ),
    AID: Service(
        "للهلال الأحمر ومنظمات الإغاثة", "the Red Crescent and relief organisations",
        _words("هلال (?:ال)?احمر", "صليب (?:ال)?احمر", "خوذ (?:ال)?بيض(?:اء|ا)?", "red (?:crescent|cross)", "white helmets"),
        _words("رقم", "ارقام", "تلفون", "هاتف", "عنوان", "مركز", "مقر", "السوري", "phone", "number", "address", "contact", "call", "office", "syrian?"),
    ),
    "laundry": Service("للمغاسل", "laundries", _words("(?:مغسل(?:ه)?|مغاسل)(?: (?:ثياب|تياب|ملابس|غسيل))?", "laundr(?:y|ies|omat)")),
    "internet": Service(
        "لشرائح الهاتف والإنترنت", "SIM cards and internet access",
        _words(
            "(?:شريح(?:ه|ات)|خط) (?:موبايل|هاتف|تلفون|انترنت|جوال|سوري(?:ه)?)", "شريح(?:ه|ات)", "انترنت", "(?:واي|وي) ?فاي", "باق(?:ه|ات) (?:ال)?(?:انترنت|نت)", "(?:e ?|local |prepaid |syrian |tourist )*sim(?: ?cards?)?",
            "(?:mobile |roaming )?(?:internet|wi ?fi|data plan)(?: access)?", "roaming", "mobile (?:data|network)",
        ),
        _words(
            "اشتري", "بشتري", "شراء", "جيب", "اخد", "شغال", "موجود", "سريع", "سعر", "كم", "سياح", "مطار", "محل", "لاقي", "بلاقي", "buy", "get", "works?", "working", "good", "fast", "free", "tourists?", "foreigners?", "available", "cost", "much", "airport",
            "need", "my", "phone", "use", "shops?", "cheap",
        ),
    ),
    "electricity": Service(
        "للكهرباء والمقابس", "electricity and sockets",
        _words(
            "(?:نوع |فولت |جهد |شكل )?(?:ال)?(?:كهربا(?:ء)?|فيش|قابس|مقابس|بريز(?:ه|ات)?)(?: (?:ال)?كهربا(?:ء)?)?", "محول (?:ال)?كهربا(?:ء|ئي)?", "ادا?بتر", "(?:power |travel |plug |electric(?:al|ity)? |universal )*(?:adapt[eo]rs?|plugs?|sockets?|outlets?|voltage)",
            "electricity", "power cuts?",
        ),
        _words("نوع", "شكل", "موجود", "متوفر(?:ه)?", "محتاج", "بحتاج", "لازمني", "كم", "ساعه", "types?", "kinds?", "need", "use", "used", "work", "bring", "buy", "many", "hours", "day", "often", "cuts?", "which"),
    ),
    WATER: Service(
        "لمياه الشرب", "drinking water",
        _words(
            "(?:مي|ميه|مياه|ماء|ماي) (?:ال)?(?:حنفي(?:ه|ات)|صنبور|شرب)", "(?:[ابن]?شرب) (?:(?:من )?(?:ال)?(?:حنفي(?:ه|ات)|مي|ميه|مياه|ماء))(?: (?:ال)?حنفيه)?", "(?:drink (?:the )?)?(?:tap|faucet) water(?: to drink)?", "drinking water", "drink (?:the )?water",
        ),
        _words("صالح(?:ه)?", "نظيف(?:ه)?", "امن(?:ه)?", "safe", "clean", "ok(?:ay)?", "bottled?", "drinkable", "possible"),
    ),
    LANGUAGE: Service(
        "للغات التي يتكلمها الناس", "the languages that people speak",
        _words(
            "لغ(?:ه|ات)", "(?:[بيتم]{0,2}(?:حكو|حكوا|تكلمو|تكلموا|يحكو|يتكلمو)) (?:انكليزي|انجليزي|فرنسي|تركي|عربي|روسي|الماني)", "languages?", "(?:speaks?|spoken|understand) (?:english|french|german|russian|turkish|arabic|kurdish)", "(?:english|french) (?:spoken|speakers?)",
        ),
        _words("ناس", "سوري(?:ين|ون)", "رسمي(?:ه)?", "بيحكو", "بيتكلمو", "people", "syrians?", "locals?", "official", "speaks?", "spoken", "used?", "they", "know", "need", "main", "do", "does", "most", "many"),
    ),
    "tips": Service(
        "للبقشيش", "tipping", _words("بقشيش", "اكراميه", "tipping", "(?:leave|give|pay) (?:a )?tips?", "to tip(?: (?:the )?(?:waiters?|drivers?|guides?|in restaurants))?"),
        _words("كم", "قديش", "اعطي", "بعطي", "نعطي", "بترك", "ادفع", "بدفع", "لازم", "عاد(?:ه|ي)", "مطعم", "مطاعم", "سواق", "how", "much", "restaurants?", "drivers?", "guides?", "customary", "need", "expected", "culture", "normal", "should", "do"),
    ),
    "calendar": Service(
        "للعطل الرسمية والتوقيت المحلي", "public holidays, weekend days and the local time",
        _words(
            # "where to go on the weekend?" asks for something else
            "(?:ايمتي|امتي|متي|شو|اي|كم)(?: (?:يوم|ايام))? (?:ال)?عطل(?:ه|ات)?(?: (?:ال)?(?:اسبوع|رسميه))?", "(?:ال)?عطل(?:ه|ات)? (?:ال)?رسميه", "ايام (?:ال)?عطل(?:ه)?", "توقيت", "فرق (?:ال)?(?:توقيت|ساعات|وقت)",
            "(?:when|which days?|what(?: days?)?) (?:is|are) (?:the )?(?:syrian )?weekend", "weekend days", "(?:public |national |official |bank )holidays?", "time (?:zone|difference)", "what time is it(?: now)?", "local time",
        ),
        _words("ايمتي", "امتي", "متي", "اي", "ايام", "يوم", "رسمي(?:ه)?", "هلق", "when", "which", "what", "days?", "now", "list", "official", "current", "between", "and"),
    ),
    "alcohol": Service(
        "لقواعد الكحول وأماكن بيعه", "the rules on alcohol and where it is sold",
        _words("كحول", "مشروب(?:ات)? (?:كحولي(?:ه)?|روحي(?:ه)?)", "خم(?:ر|ور)", "بير[اه]", "نبيد", "نبيذ", "alcohol(?:ic)?(?: drinks?| beverages?)?", "beers?", "wines?", "liquor", "bars?", "pubs?"),
        _words("مسموح(?:ه)?", "ممنوع(?:ه)?", "موجود", "بيع", "اشتري", "بشتري", "اشرب", "بشرب", "مطعم", "مطاعم", "قانوني", "allowed", "legal", "illegal", "buy", "drink", "drinks?", "serve", "sold", "restaurants?", "hotels?", "available", "get", "do", "they", "tourists?"),
    ),
}
_CAN_BE_CUT_OFF = frozenset({WATER, "internet", "electricity"})
_IS_MISSING = _words("ما (?:في|عنا|عندي|معي|معنا)", "ماعنا", "مافي", "بدون", "بلا", "مقطوع(?:ه)?", "انقطع(?:ت)?", "خلص(?:ت)?", "no", "without", "not", "ran out", "out of", "cut off", "down")
# "وين الحمام؟" without a city is not about a historic bathhouse
_THE_BATHROOM = re.compile(r"(?:وين|فين|اين|بدي|بدي فوت|بدي روح|محتاج(?:ه)?|لازمني) (?:عال|لل|ال|ع)?حمام(?: ضروري| بسرعه| هون| لو سمحت(?:و|وا)?)?")


def service_not_on_record(words: str, subject_tokens: Collection[str], *, says_where: bool, asks_for_nothing_known: bool = False) -> Optional[str]:
    """A key of `SERVICES`, when the message asks for that and nothing else. `words` are normalized."""
    text = words.replace("ة", "ه").strip()
    if not says_where and _THE_BATHROOM.fullmatch(text):
        return "toilet"
    if asks_for_nothing_known and SERVICES[EMBASSY].asked.search(text):
        return EMBASSY  # "they arrested my friend, where is the embassy?"
    known = {key: service for key, service in SERVICES.items() if key not in _CAN_BE_CUT_OFF} if _IS_MISSING.search(text) else SERVICES  # "ما في كهربا من يومين" tells
    return next((key for key, service in known.items() if service.asked.search(text) and not _is_left_over(service.also.sub(" ", service.asked.sub(" ", text)), subject_tokens)), None)


def asks_for_a_restaurant(words: str) -> bool:
    """ "best restaurants with wine" wants the restaurants, "is beer sold in restaurants?" does not."""
    return bool(_WHERE_WITH_WINE.search(words.replace("ة", "ه")))


def asks_what_is_near(words: str, subject_tokens: Collection[str]) -> bool:
    text = words.replace("ة", "ه")
    return bool(_WHERE.search(text) or _NEAR.search(text)) and bool(_A_PLACE.search(text) or _PRAY.search(text) or _AROUND_ME.search(text)) and not _is_left_over(_PRAY.sub(" ", _A_PLACE.sub(" ", text)), subject_tokens)


def asks_where_to_pray(words: str, subject_tokens: Collection[str]) -> bool:
    text = words.replace("ة", "ه")
    return bool(_PRAY.search(text)) and not _is_left_over(_PRAY.sub(" ", text), subject_tokens)


def _is_left_over(rest: str, subject_tokens: Collection[str]) -> bool:
    for known in (_WHERE, _NEAR, _SAYS_NO_MORE):
        rest = known.sub(" ", rest)
    tokens = {t.replace("ة", "ه").removeprefix("ال") for t in subject_tokens}
    return any(word.endswith(token) for token in tokens for word in rest.split())
