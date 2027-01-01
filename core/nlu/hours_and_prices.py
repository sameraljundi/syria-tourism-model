"""Recognises questions about opening hours and prices. No record has them, so the answer says so before it describes the place."""

from __future__ import annotations

import re
from typing import List, Literal

from search_geo.arabic_normalizer import normalize_arabic

NotOnRecord = Literal["opening_hours", "prices"]

_DAY = (
    r"(?:(?:يوم |ايام |كل يوم |ليله )?(?:ال)?(?:سبت|احد|اثنين|تنين|ثلاثاء|تلاتا|اربعاء|اربعا|خميس|جمعه|عطله|عيد|اعياد)|اليوم|هلا|هلق|هلئ|الان|بكرا|بكره|الليله|ب(?:ال)?ليل|بعد الضهر|الصبح|الضهر|المسا|24 ساعه|"
    r"(?:on |every |all |till |until |at |the )*(?:mon|tues|wednes|thurs|fri|satur|sun)days?|today|now|right now|tonight|tomorrow|late|early|daily|every day|all (?:day|night|week)|(?:on |at )?weekends?|(?:at|by) night|24 hours|"
    r"(?:on |during )?(?:public |bank )?holidays?|(?:on |during )?(?:eid|ramadan|christmas|easter)|in the (?:morning|afternoon|evening)|after (?:sunset|dark))"
)
_IS_OPEN = r"(?:[بت]?[يت]?(?:فتح|سكر|غلق|قفل)(?:و|وا)?|(?:فاتح|مفتوح|مسكر|مغلق|مقفول|سكران)(?:ه|ين)?)"
_WHEN = r"(?:(?:ل|ل?اي |من |ل)?(?:ايمت[اي]|امت[اي]|متي|وقتيش|اي ساعه|اي وقت|الساعه كم|كم الساعه|اديش الساعه|قديش الساعه|اي (?:يوم|ايام)|شو (?:ايام|وقت)))"
_HOURS = [
    r"(?:(?:شو |كم )?(?:ساعات|اوقات|وقت|مواعيد|موعد|ايام) )?(?:ال)?دوام(?:ه|ها|هن|هم|ات)?",
    r"(?:شو )?(?:ساعات|اوقات|وقت|مواعيد|موعد|ايام) (?:ال)?(?:عمل|زياره|زيارات|افتتاح|فتح|تسكير|اغلاق)",
    rf"{_WHEN} (?:\S+ ){{0,4}}?{_IS_OPEN}", rf"{_IS_OPEN} (?:\S+ ){{0,4}}?{_WHEN}", rf"{_IS_OPEN} (?:\S+ ){{0,1}}?{_DAY}",
    r"(?:the )?(?:opening|closing|open|visiting|visitor|working|business) (?:hours?|times?|days?)", r"(?:the )?hours of(?: operation)?", r"(?:museum|mosque|shop|market|souq|souk|visitor) hours",
    r"(?:what|which|at what|until what|till what) (?:time|hour|day|days)s? (?:\S+ ){0,7}?(?:opens?|opened|closes?|closed)", r"(?:when|until when|till when) (?:do|does|is|are|will) (?:\S+ ){1,7}?(?:opens?|closes?|closed)",
    rf"(?:open|opens|close|closes|closed) {_DAY}", r"how (?:late|early) (?:\S+ ){1,6}?(?:open|close)",
]
_ASKS_HOW_MUCH = r"(?:[بل]?(?:قديش|اديش|ايديش|شقد|كم)|بكم)"
_PRICES = [
    r"(?:ال)?(?:تذكره|تذاكر|تكت)(?:ه|ها)?", r"(?:ال)?(?:رسم|رسوم|بطاقه|سعر|كلفه|تكلفه|حق) (?:ال)?(?:دخول|دخوليه|زياره)", r"(?:ال)?دخوليه",
    rf"{_ASKS_HOW_MUCH} (?:بي?|بت)?(?:حق|سعر|اسعار|كلفه|تكلفه|اجره|اجار|رسم|كلف|يكلف|تكلف|دفع|ندفع|يدفع|بدفع|مصاري|ليره|دولار)(?:ه|ها|و)?", r"(?:شو )?(?:ال)?(?:سعر|اسعار|اجره|اجور|تكلفه|كلفه)(?:ه|ها|هن)?",
    rf"{_ASKS_HOW_MUCH} (?:فوته|دخله|دخول)",
    # "قديش التكسي" asks for the fare, "قديش المسافة" does not
    r"(?:[اق]ديش|شقد) ال(?!ساعه|مسافه|وقت|مده|بعد|طول|ارتفاع|مساحه|عمر|عدد|حراره|درجه|يوم)\S+", r"(?:بكم|ب[اق]ديش)",
    r"(?:ال)?(?:دخول|زياره|فوته|دخله) (?:\S+ ){0,4}?(?:ببلاش|بلاش|مجاني|مجانا|مجانيه|بمصاري|مدفوع)", r"(?:ببلاش|مجاني|مجانا|مجانيه)",
    r"(?:the )?(?:ticket|tickets|entry|entrance|admission)(?: (?:fees?|prices?|costs?|tickets?|charges?))", r"(?:the )?(?:tickets?|admission)", r"(?:the )?(?:prices?|costs?|fares?|rates?|fees?)(?: of| for)?",
    r"how (?:much|expensive) (?:is|are|does|do|would|will|should|for|to)", r"what (?:does|do|is|are|would) (?:\S+ ){1,6}?cost", r"(?:is|are) (?:\S+ ){0,6}?(?:free(?= (?:in|at|for|to|on|today|of charge)(?!\S)|$)|expensive|cheap)", r"(?:free|paid) (?:entry|entrance|admission)", r"for free", r"free of charge",
]
_TICKET_IS_GONE_RE = re.compile(r"(?<!\S)(?:lost|lose|losing|stole|stolen|forgot|\w{0,2}(?:ضاع|ضيع|ضاي|سرق|نسي|فقد)\w*)(?!\S)")
_HOURS_RE, _PRICES_RE = (re.compile(rf"(?<!\S)(?:{'|'.join(patterns)})(?!\S)") for patterns in (_HOURS, _PRICES))


def asks_what_is_not_on_record(words: str) -> List[NotOnRecord]:
    """What "when does the museum open and how much is a ticket?" asks. `words` have no punctuation."""
    words = normalize_arabic(words, unify_teh_marbuta=True)
    if _TICKET_IS_GONE_RE.search(words):
        return []
    return [name for name, pattern in (("opening_hours", _HOURS_RE), ("prices", _PRICES_RE)) if pattern.search(words)]  # type: ignore[misc]

