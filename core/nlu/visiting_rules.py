"""Questions about how to dress and behave: "شو البس بالجامع الأموي؟", "do I need a headscarf?", "فيني صور الحواجز؟", "can I eat during Ramadan?".

The records of mosques, churches, synagogues, shrines and bathhouses hold their own rules, and the travel warnings the one about photos of
bridges. What holds in the whole country is in `data/content/traveler_facts_v1.yaml`: clothes, photos, swimwear, Ramadan and the papers to
carry. "بدي اشتري تياب" is about shopping, "أحسن مكان للتصوير" about a view, "photos of Aleppo" about pictures and "أكلات رمضان" about
food, so a question also has to ask what is right.
"""

from __future__ import annotations

import re
from typing import Collection, FrozenSet, List, Literal, get_args

FactTopic = Literal["swimwear", "clothes", "paying_and_exchange", "photos", "ramadan", "papers", "entry", "lost_papers"]  # a fact for the whole country answers these
VisitTopic = Literal["swimwear", "clothes", "shoes", "photos", "behaviour", "ramadan", "papers", "entry", "lost_papers", "packing", "who_may_enter"]
PlaceToVisit = Literal["mosque", "church", "synagogue", "shrine", "hammam", "bridge", "checkpoint", "official"]  # the last three only for photos of them
PHOTO_FORBIDDEN = frozenset({"bridge", "checkpoint"})

_BEFORE = r"(?:و|ف)?(?:عال|بال|لل|هال|ال|ب|ل|ع)?"


def _words(*patterns: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\S){_BEFORE}(?:" + "|".join(patterns) + r")(?!\S)")


_ME = r"(?:[ابنتي]|بن|بت|بي|عم)?"  # "البس", "بلبس", "نلبس", "تلبس"
_CLOTHES = _words(
    rf"{_ME}لبس(?:ي|و|وا|ه|ها)?", "لباس(?:ي|نا)?", "ملابس(?:ي|نا)?", "[تث]ياب(?:ي|نا)?", "اواعي(?:ي|نا)?", "حجاب(?:ي)?", "محجبه", rf"{_ME}تحجب", "ايشارب", "شال", "غطاء (?:ال)?راس",
    rf"{_ME}غطي (?:راسي|شعري|كتافي|راسنا|شعرنا|ال(?:راس|شعر))", "شورت(?:ات)?", "تنوره", "فستان", "عبايه", "محتشم(?:ه)?",
    "wear(?:ing)?", "dress(?:ed)?(?: code)?", "clothes", "clothing", "outfit", "head ?scar(?:f|ves)", "scarf", "hijab", "veil", "shorts", "skirt", "sleeveless", "tank top", "modest(?:ly)?",
    "cover (?:my |your |our |their |the )?(?:head|hair|shoulders?|knees?|legs?|arms?)",
)
_SHOES = _words(rf"{_ME}(?:شلح|خلع)(?:ي|و|وا)?", "خلع", "ص(?:باط|رمايه|بابيط)(?:ي|نا)?", "حذاء(?:ي)?", "احذيه", "كندره", "كندرتي", "shoes?", "barefoot")
_PHOTOS = _words(
    # "صور" alone is also the noun: "صور المشاع الإبداعي"
    r"(?:[ابنتي]|بن|بت|بي)صور(?:ي|و|وا)?", rf"{_ME}تصور(?:ي|و|وا)?", "(?:فين[اي]|فيي|بقدر|ممكن|مسموح|ممنوع|عادي|بصير|بيصير|لازم|يجوز|بيجوز) صور", "تصوير", "كاميرا", "فلاش", "سيلفي",
    "photo(?:s|graph|graphs|graphy|graphing)?", "(?:tak(?:e|ing) )(?:\\w+ )?pictures?", "pictures? allowed", "pics?", "camera", "flash", "selfies?", "film(?:ing)?",
)
_SWIMWEAR = _words("بي?كيني", "بوركيني", "بركيني", "مايو(?:ه|هات)?", "(?:لباس|ملابس|لبس|تياب|بدله) (?:ال)?(?:سباحه|بحر)", "bikinis?", "burkinis?", "swim ?(?:suits?|wear)", "bathing suits?", "trunks", "topless")
_RAMADAN = _words("رمضان", "ramadh?an", "ramzan")
_PAPERS = _words(
    "(?:جواز(?:ات)?|باسبور(?:ت)?)(?:ي|نا)?(?: (?:ال)?سفر(?:ي|نا)?)?", "هوي(?:ه|تي|اتنا|ات)", "[اأ]?وراقي", "وراق", "اوراق", "وثائق", "اثبات (?:ال)?(?:شخصيه|هويه)",
    "passports?", "id", "ids", "id cards?", "identification", "papers?", "documents?",
)
_PASSPORT = _words("(?:جواز(?:ات)?|باسبور(?:ت)?)(?:ي|نا)?(?: (?:ال)?سفر(?:ي|نا)?)?", "passports?", "jaw[ae]z(?:i|e)?(?: safari?)?")
_CARRY = _words(
    rf"{_ME}(?:حمل|جيب|اخد|ورجي|فرجي)(?:ي|و|وا|ه|ها)?", rf"{_ME}(?:خلي|ضل|يكون|كون) (?:\S+ )?(?:\S+ )?معي", "معي", "نسخ(?:ه|ات)?", "صوره عن", "carry(?:ing)?", "bring", "keep", "take", "have", "show", "on me", "with me", "cop(?:y|ies)", "photocop(?:y|ies)",
)
_CHECKPOINTS = _words("حاجز", "حواجز", "check ?points?")
_OFFICIAL = _words(
    "جيش", "جند(?:ي|يه)", "جنود", "عسكر(?:ي|يه)?", "عساكر", "شرطه", "شرطي", "امن", "حكوم(?:ه|ي|يه)", "وزار(?:ه|ات)", "مطار(?:ات)?", "حدود", "سفار(?:ه|ات)",
    "soldiers?", "army", "military", "police(?:m[ae]n)?", "government", "ministr(?:y|ies)", "official buildings?", "airports?", "borders?", "embass(?:y|ies)",
)
# "شو بيطلبوا عالحواجز؟", not "طلبوا مني مصاري على الحاجز", which tells what happened
_ASKED_FOR = _words("ب?[يت](?:طلب|سال|شوف)(?:و|وا|وني|ونا)?", "(?:do|will|would) (?:they|soldiers|guards) (?:ask|check|need|want|see|look)(?: for)?", "(?:do|will|would) (?:i|we) need(?: to show)?", "(?:should|must) (?:i|we) show")
# An illness, a threat or a demand: "do not eat or drink" is no answer to "can I take insulin during Ramadan?"
_TROUBLE = _words(
    "دوا(?:ء|ي)?", "ادويه", "حبوب", "انسولين", "سكري", "ضغط(?:ي|ه|ها)?", "حامل(?! (?:ال)?(?:جواز|باسبور|هوي))", "حبلي", "برضع", "مريض(?:ه)?", "مرض", "عمليه", "دكتور(?:ه)?", "طبيب(?:ه)?", "مشفي", "مشافي", "مستشف(?:ي|يات)", "صيدلي(?:ه|ات)", "اسعاف", "وجع\\S*", "دم", "دوخه", "قلبي",
    "ساعد\\S*", "نجده", "خايف(?:ه)?", "خطر", "سلاح", "رصاص", "قواص", "(?:هدد|ضرب|اعتقل|حجز|وقف|فتش|اخد|اخذ|خطف|لحق)(?:و|وا|ون[اي]|وه|ني|تني)", "موقوف(?:ه)?", "رشوه", "مصاري", "فلوس", "موبايل(?:ي)?", "ما خلونا", "هرب", "اهرب",
    "insulin", "medic\\w*", "pills?", "tablets?", "diabet\\w*", "pregnant", "breastfeed\\w*", "sick", "ill", "disease", "my heart", "heart (?:attack|disease|problems?|condition|patient)", "asthma", "doctors?", "nurse", "hospitals?", "clinics?", "pharmac\\w*", "pain", "hurt\\w*", "injur\\w*", "bleed\\w*", "blood", "faint\\w*",
    "help", "guns?", "weapons?", "shoot\\w*", "shots?", "shot", "danger\\w*", "threat\\w*", "arrest\\w*", "detain\\w*", "kidnap\\w*", "beat\\w*", "attack\\w*", "(?:was|were|been|got) taken", "took (?:my|our|his|her|me|us|him)", "confiscat\\w*", "bribes?", "money", "run", "escape", "scared", "afraid",
    "(?:want|wants|told|tell|telling|ordered|made|saw|stopped|let) (?:me|us)",
)
# Crossing the border, a visa and a lost passport need other papers
_OTHER_PAPERS = _words(
    "حدود", "معبر", "سفاره", "قنصليه", rf"{_ME}(?:دخل|جدد|طلع)(?:و|وا)?", "دخول", "تجديد", "صلاحيه", "منتهي(?:ه)?", "خلصان(?:ه)?", "(?:ضيع|فقد)\\S*", "borders?", "embass(?:y|ies)", "consulate", "enter(?:ing)?", "entry", "renew\\w*", "expir\\w*", "valid(?:ity)?",
    "months", "apply", "application", "rent\\w*", "hire", "sim", "(?:[ابني]|ب[اني])?(?:ست)?اجر", "ايجار", "شريحه",
)
_VISA = _words("فيز[اه]", "فيز", "تاشير(?:ه|ات|تي|تنا)", "e ?visas?", "visas?", "viza", "ta2?shir(?:a|e|eh|ah|at)")
# "كم بدفع للفيزا؟" and "visa fees" are about the visa, "بدفع بالفيزا" about a card
_VISA_ITSELF = re.compile(
    r"(?<!\S)(?:(?:حق|سعر|رسوم|رسم|تكلفه|كلفه|طلب|معامله|شروط|مده|تمديد|تجديد) (?:ال)?(?:فيز[اه]|تاشير\S*)|لل?(?:فيز[اه]|تاشير\S*)|\S{0,3}تاشير\S*"
    r"|(?:for|get|getting|extend|renew) (?:a |the |my |an )?(?:\w+ )?visas?(?! cards?)|visas? (?:fees?|costs?|prices?|applications?|extensions?|requirements?|on arrival|expired))(?!\S)"
)
_BANK_CARD = _words("كارد", "كا?رت", "كروت", "بطا[قا](?:ه|ات|تي)", "ماستر\\S*", rf"{_ME}دفع(?:و|وا)?", "(?:[بت]?[يت])?(?:قبل|مشي|شتغل)(?:و|وا)?", "cards?", "master\\w*", "atms?", "pay(?:ing|ment)?", "accept(?:ed|s)?")
_ENTER = _words(rf"{_ME}(?:[اي]?دخل|فوت)(?:و|وا)?", "دخول", "(?:get|let|come) in(?:to)?", "allowed into", "enter(?:ing)?", "entry", "admitted")
# "who is allowed in Syria?", but not "is alcohol allowed in Syria?"
_LET_IN = _words(r"(?:i|we|am|are we|is he|who|not|people|tourists?|foreigners?|visitors?|citizens?|nationals?|(?:wo)?m[ae]n|\w+(?:ans?|ese|ish|is)) (?:(?:is|are|am) )?allowed in")
_ENTER_SYRIA = re.compile(rf"(?:{_ENTER.pattern}|{_LET_IN.pattern})\s(?:(?:على|علي|الى|الي|ع|to|into|for|in|requirements? for|rules for) )?(?:{_BEFORE}(?:سوري[اه]|بلد)|syria(?! s )|the country(?= (?:with|without|if|on)(?!\S)|$))(?!\S)")
_FROM_WHERE = _words("من", "عن طريق", "from", "by", "via", "through")
_NEEDED = _words("شروط", "متطلبات", "مطلوب(?:ه)?", "وصول", "requirements?", "regulations", "rules", "nationalit(?:y|ies)", "arrival", "جنسي(?:ه|ات|تي)")
_CAN_THEY = _words("can", "may", "do", "هل")
_VALID = _words("تجديد", "صلاحي(?:ه|ته|تو)", "منتهي(?:ه)?", "خلصان(?:ه)?", "ختم", "expir\\w*", "valid(?:ity)?", "renew\\w*", "stamps?", "blank pages?")
_LOST = _words(
    "(?:ضيع|فقد)(?:ت|نا|تو|تها|و)?", "ضا(?:ع|عت|عو|يع|يعه|يعين)", "نسي(?:ت|نا|تو|تها|ان|انه)", "وقع(?:ت)? مني", "راح(?:ت)? مني", "(?:ما|مو|مش) (?:عم )?(?:لاقي|لقيت|بلاقي|لاقيه|لقيتو)",
    "lost", "los(?:e|ing)", "missing", "gone", "misplaced", "forgot(?:ten)?", "(?:i|we|he|she|and|have) left", "can ?(?:no|)t find", "dropped",
    "d[ae]?yy?a3(?:et|t|na)?", "da3", "nsee?t",
)
_TRAVEL = _words("سفر", rf"{_ME}(?:سافر|زور)", "زياره", "رحله", "travel(?:l?ing)?", "visit(?:ing)?", "trip", "tourism")
_WHEN = _words("ايمت[اي]", "امت[اي]", "متي", "وقتيش", "(?:اي|باي) (?:شهر|تاريخ|يوم)", "تاريخ", "when", "what (?:date|month|day)", "dates?", "start\\w*", "begin\\w*")
_OPEN = _words("[بت]{0,2}فتح(?:و|وا)?", "فاتح(?:ه|ين)?", "مفتوح(?:ه|ين)?", "مسكر(?:ه|ين)?", "[بت]{0,2}سكر(?:و|وا)?", "مغلق(?:ه)?", "دوام", "open(?:ing)?", "closed?", "hours")
_EAT = _words(rf"{_ME}(?:[اي]?كل|شرب|دخن)(?:و|وا)?", "اكل(?:ات|ه)?", "حلو(?:يات)?", "فطور", "افطار", "سحور", "مطعم", "مطاعم", "eat(?:ing)?", "drink(?:ing)?", "food", "dish(?:es)?", "sweets?", "iftar", "suhoo?r", "restaurants?")
_BEHAVIOUR = _words(
    "ا[تد]اب", rf"{_ME}تصرف(?:ي|و|وا)?", "etiquette", "behav(?:e|iour|ior)", "manners", "respectful(?:ly)?", "house rules", "(?:visiting|visitor|dress) rules", "قواعد (?:ال)?زياره",
)
_ALLOWED_WORDS = (
    "لازم", "ضروري", "واجب", "مسموح", "مسموحه", "ممنوع", "يسمح", "بيسمحوا?", "يجوز", "بيجوز", "عادي", "ممكن", "فين[ايك]", "فيي", "بقدر", "منقدر", "بصير", "بيصير", "عيب", "مناسب", "مطلوب",
    "should", "must", "can (?:i|we|you|women|men|tourists|foreigners|visitors)", "could", "may (?:i|we)", "allowed", "permitted", "forbidden", "ok(?:ay)?", "fine", "need(?:ed)?", "have to", "required", "mandatory", "appropriate",
)
_PACK = _words(
    "pack(?:ing)?(?: list)?(?! (?:the|this|his|her) (?!trip|journey))", "(?:put|be|have|go(?:es)?) in (?:my |the |our )?(?:suitcase|luggage|backpack|bags?)", "bring (?:with (?:me|us|you)|to syria|(?:for|on) (?:the |my |our |a )?trip)", "take (?:with (?:me|us|you)|to syria|on (?:the |my |our |a )trip)",
    rf"{_ME}(?:اخد|اخذ|جيب|حط|حمل) (?:معي|معنا|بال?شنط\S*)", "(?:شنط|حقيب)(?:ه|ات) (?:ال)?سفر", "ضب (?:ال)?شنط\\S*",
)
_A_BATH = _words("حمام(?:ات)?")
_SOMEBODY_DID = _words("they", "he", "she", "someone", "somebody", "حدا", "صار", "صاير", "صارت")  # "what did they put in my bag?"
_GIFTS = _words("هدايا", "هديه", "تذكار(?:ات)?", "gifts?", "souvenirs?", "presents?")
_NOT_MUSLIM = _words("(?:غير|مو|مش|ماني|لست|مالي) (?:ال)?مسلم(?:ين|ه|ات)?", "مسيحي(?:ه|ين|ات)?", "non ?muslims?", "not (?:a )?muslims?", "christians?")
_VISITORS = _words("سياح", "اجانب", "اجنبي(?:ه|ات)?", "tourists?", "foreigners?", "visitors?")
_GO_IN = _words(rf"{_ME}(?:[اي]?دخل|فوت|زور)(?:و|وا)?", "دخول", "زياره", "مفتوح(?:ه)?", "(?:go|get|let|allowed|come) in(?:to|side)?", "enter(?:ing)?", "entry", "visit(?:ing)?", "admitted", "open(?:ing)?(?: (?:hours|times?))?", "allowed")
_GO_INSIDE = _words(rf"{_ME}(?:[اي]?دخل|فوت)(?:و|وا)?", "دخول", "(?:go|get|let|allowed|come) in(?:to|side)?", "enter(?:ing)?", "entry", "admitted")
_OPENING_HOURS = _words("open(?:ing)?(?: (?:hours|times?))?", "مفتوح(?:ه)?", "دوام")
_A_CHRISTIAN_CHURCH = _words("christian (?:church(?:es)?|monaster(?:y|ies)|sites?|places?|quarters?)", "(?:كنيسه|كنايس|كنائس|دير|اديره) (?:ال)?مسيحيه")
_WANTS_A_LIST = re.compile(r"(?:mosques|churches|monasteries|(?:ال)?(?:جوامع|مساجد|كنايس|كنائس|اديره))(?!\S)")
_SEASONS = _words("شتا", "شتاء", "شتي", "شتويه", "صيف", "صيفيه", "ربيع", "خريف", "مطر", "طقس", "شوب", "حر", "winter", "summer", "spring", "autumn", "rain(?:y)?", "weather", "hot")
_COLD = _words("برد", "تلج", "ثلج", "cold", "snow")  # somebody can be out in it, so these words are not among `_ALL_OF_THESE`
_FEELS_COLD_OR_HAS_NOTHING = _words("بردان(?:ه|ين)?", "(?:i|we|he|she) (?:am |are |is |m |re |feel )(?:so |very |really )?(?:cold|hot|freezing)", "بدون", "بلا", "without", "(?:ما|مافي) (?:معي|معنا|عندي|عنا|في)", "have no")
# "what should I wear in winter?" asks, "we are cold without clothes" does not
_WHAT_TO_WEAR = re.compile(
    r"(?<!\S)(?:(?:what|how) (?:to|should|do|can|will)|what clothes)(?!\S).*(?<!\S)(?:wear|dress|clothes)(?!\S)|(?<!\S)(?:شو|كيف|ايش|شلون) .*(?<!\S)\S{0,3}(?:لبس|تياب|ثياب|اواعي|ملابس)(?!\S)|(?<!\S)what clothes(?!\S)"
)
_WHAT_IS_RIGHT = _words(
    *_ALLOWED_WORDS, "شو", "كيف", "شلون", "ايش", "هل", "ماذا", "بدون", "بحاجه",
    "what", "how", "(?:is|are) (?:there )?(?:a )?(?:dress|head|photo)\\w*", "do (?:i|we|women|men|tourists|foreigners|visitors)", "without",
)
_ALLOWED = _words(*_ALLOWED_WORDS)
# "فيني وجع" and "راسي" say what somebody has, "فيني فوت" and "لازم غطي راسي" ask
_MAY_I_RE = re.compile(
    r"(?:لو سمحت )?(?:(?:فين[اي]|فيي) (?:[ان]ت?|بن?)?(?:صور|تصور|فوت|دخل|لبس|زور|روح|خلي|ضل|[اي]?كل|شرب|دخن|حمل)|(?:لازم|ضروري) (?:[ان]ت?|بن?)?(?:غطي|لبس|شلح|خلع|تحجب))(?!\S)"
)
_SAYS_IT_ALL = _words("(?:photo\\w*|cloth\\w*|dress(?:ing)?) (?:rules?|advice|laws?)", "(?:قواعد|قوانين|نصايح|نصائح) (?:ال)?(?:لباس|لبس|تصوير)", "dress code", "etiquette", "ا[تد]اب (?:ال)?زياره", "قواعد (?:ال)?زياره", "ا[تد]اب (?:ال)?دخول")
# Shopping, a hike, the weather, the camera that was lost, and pictures of a place
_BUYS_OR_LOST_WORDS = (
    rf"{_ME}(?:شتري|بيع|غسل|كوي|ضيع|سرق)(?:و|وا|ت)?", "محل(?:ات)?", "سوق", "اسواق", "خياط", "مصبغه", "غسيل", "كوي", "انسرق\\S*", "ضاع\\S*", "نسيت",
    "buy\\w*", "shops?", "shopping", "stores?", "markets?", "laundry", "tailor", "lost", "stolen", "stole", "forgot",
)
_BEST_OR_WHERE_WORDS = ("وين", "فين", "احسن", "افضل", "اجمل", "احلي", "where", "best", "nicest", "beautiful")
_BUYS_OR_LOST, _BEST_OR_WHERE = _words(*_BUYS_OR_LOST_WORDS), _words(*_BEST_OR_WHERE_WORDS)
_PICTURES_OF_OR_MARKET = _words("photos? of", "pictures? of", "سوق", "اسواق", "markets?", "sou[qk]s?")
_ANOTHER_QUESTION = _words(
    *_BUYS_OR_LOST_WORDS, *_BEST_OR_WHERE_WORDS,
    "برد", "شتا", "شتاء", "شتويه", "صيف", "صيفيه", "مطر", "طقس", "تلج", "حر", "cold", "winter", "summer", "rain", "weather", "snow", "hot", "hik(?:e|ing)", "trek\\w*", "مسار", "هايكنغ", "(?:show|send) me", "ورجيني", "صور ل\\S+", "photos? of", "pictures? of",
)
_PLACES = {
    "mosque": _words("جامع", "جوامع", "مسجد", "مساجد", "mosques?", "masjids?"),
    "church": _words("كنيسه", "كنايس", "كنائس", "دير", "اديره", "كاتدرائيه", "قداس", "church(?:es)?", "monaster(?:y|ies)", "convents?", "cathedrals?", "mass"),
    "synagogue": _words("كنيس", "synagogues?"),
    "shrine": _words("مقام", "مقامات", "ضريح", "اضرحه", "مزار", "مزارات", "shrines?", "mausoleums?"),
    "hammam": _words("حمام(?:ات)? (?:ال)?(?:عام|عامه|تركي|تقليدي|قديم)", "حمامات", "hammams?", "bath ?houses?", "turkish baths?"),
}
_BRIDGES = _words("جسر", "جسور", "bridges?")
_BY_THE_WATER = _words("مسبح", "مسابح", rf"{_ME}سبح(?:و|وا)?", "سباحه", "شاطي", "شواطي", "بحر", "بلاج", "كورنيش", "pools?", "beach(?:es)?", "sea(?:side)?", "swim\\w*")
# No record says whether photos are allowed inside
_OTHER_PLACES = _words(
    "متحف", "متاحف", "قلعه", "قلاع", "قصر", "مطعم", "مطاعم", "فندق", "فنادق", "اوتيل", "كافيه", "مقهي",
    "museums?", "castles?", "citadels?", "palaces?", "restaurants?", "hotels?", "cafes?",
)


# No record answers these yet. The guide says so, and whom to ask
ABOUT_TRAVEL_PAPERS: FrozenSet[VisitTopic] = frozenset({"entry", "lost_papers"})
HOLDS_EVERYWHERE = frozenset({"swimwear", "clothes", "ramadan", "papers", "packing"}) | ABOUT_TRAVEL_PAPERS  # in a restaurant and a hotel too


_OTHER_SIGHTS = _words("متحف", "متاحف", "قلعه", "قلاع", "قصر", "museums?", "castles?", "citadels?", "palaces?")
_EVENTS = _words("فعالي(?:ه|ات)", "حفل(?:ه|ات)", "مهرجان(?:ات)?", "سهر(?:ه|ات)", "events?", "concerts?", "festivals?", "activities", "اسم(?:ي|ه|ك)", "name")
_ALL_OF_THESE = (
    _PACK, _SEASONS, _NOT_MUSLIM, _VISITORS, _GO_IN, _words("put", "suitcase", "luggage", "backpack", "bags?", "list", rf"{_ME}حط", r"شنط\S*"),
    _CLOTHES, _SHOES, _PHOTOS, _BEHAVIOUR, _SWIMWEAR, _RAMADAN, _PAPERS, _CARRY, _CHECKPOINTS, _BRIDGES, _OFFICIAL, _BY_THE_WATER, _OTHER_PLACES, *_PLACES.values(),
    _VISA, _ENTER, _NEEDED, _VALID, _LOST, _WHAT_IS_RIGHT, _WHEN, _OPEN, _EAT, _TRAVEL, _words(
        "ناس", "نسوان", "نساء", "مراه", "بنت", "رجال", "سياح", "اجانب", "شارع", "سوق", "عام(?:ه)?", "مبن[اي]", "مباني", "نهار", "بحر", "قصير(?:ه)?", "اعرف", "جيت", "بسوريا", "سوريا",
        "people", "wom[ae]n", "m[ae]n", "tourists?", "foreigners?", "public", "street", "buildings?", "day", "during", "rules?", "advice", "laws?", "قواعد", "قوانين", "نصايح", "نصائح", "سفر(?:ي|نا)?", "سياره", "تاكسي", "تكسي", "باص", "car", "taxi", "bus", "border", "حدود", "معبر", rf"{_ME}(?:طلع|طلب|حتاج)(?:و|وا)?", "month", "hair", "legs?", "souqs?", "syrian?", "know", "ask", r"\d+",
    ),
)


def leaves_words_unread(tokens: Collection[str]) -> bool:
    """True when a question says more than these rules read: it can be an emergency in words that nobody foresaw."""
    return any(len(t) > 2 and not any(p.fullmatch(t.replace("ة", "ه")) for p in _ALL_OF_THESE) for t in tokens)


def _text(words: str) -> str:
    """Without the names in which a word means something else: دير الزور is no monastery, and حمام السوق no market."""
    text = words.replace("ة", "ه").strip()
    return re.sub(r"(?<!\S)(\S{0,3}حمام(?:ات)?) (?:ال)?سوق(?!\S)", r"\1 عام", re.sub(r"(?<!\S)\S{0,3}دير (?:ال)?زور(?!\S)", " ", text))


def visit_topics(words: str) -> List[VisitTopic]:
    """What the message asks about dress, behaviour and papers, or nothing. `words` are normalized and without punctuation."""
    topics = _topics(words)
    return [topic for topic in topics if topic in HOLDS_EVERYWHERE] if _is_elsewhere(words) else topics


def fact_topics(topics: Collection[VisitTopic], *, has_own_rules: bool) -> List[FactTopic]:
    """The facts for the whole country that answer. A mosque or a church has its own rules on clothes and photos."""
    if "packing" in topics:
        topics = {*topics, "clothes", "paying_and_exchange", "papers"}
    return [t for t in get_args(FactTopic) if t in topics and not (has_own_rules and t in ("clothes", "photos"))]


def asks_for_unknown_rules(words: str) -> bool:
    """"مسموح التصوير بالمتحف؟": no record holds the rules of the museums."""
    return _is_elsewhere(words) and bool(_ALLOWED.search(_text(words)) and set(_topics(words)) - HOLDS_EVERYWHERE)


def asks_may_i(words: str) -> bool:
    """True for a question that sounds like somebody tells what happened, when it has no question mark."""
    return bool(_MAY_I_RE.match(words))


def places_to_visit(words: str) -> List[PlaceToVisit]:
    """The kinds of places in the message for which there are rules."""
    text = _text(words)
    places: List[PlaceToVisit] = [place for place, pattern in _PLACES.items() if pattern.search(text)]  # type: ignore[misc]
    if _PHOTOS.search(text):
        places += [place for place, pattern in (("bridge", _BRIDGES), ("checkpoint", _CHECKPOINTS), ("official", _OFFICIAL)) if pattern.search(text)]  # type: ignore[misc]
    return places


def _is_elsewhere(words: str) -> bool:
    text = _text(words)
    return bool(_OTHER_PLACES.search(text) or _BY_THE_WATER.search(text)) and not places_to_visit(words)


def _topics(words: str) -> List[VisitTopic]:
    text = _text(words)
    if (_PAPERS.search(text) or _PASSPORT.search(text)) and _LOST.search(text):
        return ["lost_papers"]
    if _TROUBLE.search(text):
        return []
    if _is_about_entry(text):
        return ["entry"]
    asks = bool(_WHAT_IS_RIGHT.search(text) or _SAYS_IT_ALL.search(text))
    topics: List[VisitTopic] = []
    if asks:
        found = {"clothes": _CLOTHES, "shoes": _SHOES, "photos": _PHOTOS, "behaviour": _BEHAVIOUR}
        # "can I take photos of people in the souq?" is about neither shopping nor pictures of the souq
        without = {"photos": _PICTURES_OF_OR_MARKET.sub(" ", text) if _ALLOWED.search(text) else text}
        if _WHAT_TO_WEAR.search(text) and not _FEELS_COLD_OR_HAS_NOTHING.search(text):
            without["clothes"] = _COLD.sub(" ", _SEASONS.sub(" ", text))
        topics = [t for t, pattern in found.items() if pattern.search(text) and not _ANOTHER_QUESTION.search(without.get(t, text))]  # type: ignore[misc]
    if not _BUYS_OR_LOST.search(text) and (_SWIMWEAR.search(text) and asks or "clothes" in topics and _BY_THE_WATER.search(text)):
        topics = ["swimwear", *(t for t in topics if t != "clothes")]
    if _RAMADAN.search(text) and _is_about_ramadan(text):
        topics.append("ramadan")
    if _is_about_papers(text):
        topics.append("papers")
    if _is_about_packing(text):
        topics = ["packing"]
    if _asks_who_may_enter(text):
        topics.append("who_may_enter")
    return topics


def _asks_who_may_enter(text: str) -> bool:
    """ "can non-Muslims enter the mosque?", but not "Christian churches open in Aleppo", which wants the churches."""
    if not (_PLACES["mosque"].search(text) or _PLACES["church"].search(text)) or _WANTS_A_LIST.match(text):
        return False
    who = _A_CHRISTIAN_CHURCH.sub(" ", text)
    if _NOT_MUSLIM.search(who):
        return bool(_GO_IN.search(text) and (_ALLOWED.search(text) or _CAN_THEY.search(text) or _OPENING_HOURS.search(text) or _MAY_I_RE.search(text)))
    if not (_VISITORS.search(text) and _ALLOWED.search(text)):
        return False
    # "can tourists visit the churches of Maaloula?" is about those churches, and a record can say that they are open
    return bool(_GO_INSIDE.search(text)) or bool(_GO_IN.search(text)) and not leaves_words_unread(text.split())


def _is_about_packing(text: str) -> bool:
    """ "what should I pack for Syria?", "packing list", "شو آخد معي على سوريا؟"."""
    if not _PACK.search(text) or _SOMEBODY_DID.search(text) or _BUYS_OR_LOST.search(text) or _LOST.search(text) or _GIFTS.search(text) or _OTHER_PLACES.search(text) or _A_BATH.search(text) or any(p.search(text) for p in _PLACES.values()):
        return False
    return bool(_WHAT_IS_RIGHT.search(text)) or not _PACK.sub(" ", re.sub(r"(?<!\S)(?:for|my|a|the|trip|ل|لل|رحله|قائمه|\S{0,2}(?:سوري[اه]|syria))(?!\S)", " ", text)).strip()


def mentions_the_weather(words: str) -> bool:
    return bool(_SEASONS.search(_text(words)) or _COLD.search(_text(words)))


def _is_about_ramadan(text: str) -> bool:
    """"بقدر اكل بالشارع برمضان؟" and "when is Ramadan?", but not "شو أحسن أكلات رمضان؟" or "iftar in Ramadan in Aleppo"."""
    if _BUYS_OR_LOST.search(text) or _BEST_OR_WHERE.search(text):
        return False
    if _OPEN.search(text):
        return not names_sights(text)  # "is the citadel open during Ramadan?" is about the citadel
    if _WHEN.search(text) or _ALLOWED.search(text):
        return True
    is_alone = not _RAMADAN.sub(" ", re.sub(r"\d+|(?<!\S)(?:ب|في |in )?(?:سوريا|سوريه|syria)", " ", text)).strip()
    return is_alone or bool(_WHAT_IS_RIGHT.search(text) or _TRAVEL.search(text)) and not (_EAT.search(text) or _EVENTS.search(text))


def names_sights(words: str) -> bool:
    text = _text(words)
    return bool(_OTHER_SIGHTS.search(text) or any(p.search(text) for p in _PLACES.values()))


def asks_about_a_visa(words: str) -> bool:
    """A visa to enter a country, in words that no bank card has."""
    return bool(_VISA_ITSELF.search(words.replace("ة", "ه")))


def _is_about_entry(text: str) -> bool:
    """A visa, the validity of a passport, or who may enter the country. "بيقبلوا فيزا؟" is about a bank card."""
    if _VISA.search(text):
        return asks_about_a_visa(text) or not _BANK_CARD.search(text)
    if _PASSPORT.search(text) and (_VALID.search(text) or _ENTER.search(text)):
        return not (_OTHER_PLACES.search(text) or any(p.search(text) for p in _PLACES.values()))  # "do I need my passport to enter the citadel?"
    if not (_ENTER_SYRIA.search(text) or re.search(r"(?<!\S)cross(?:ing)? (?:the )?(?:\w+ )?border (?:in)?to syria(?!\S)", text)):
        return False  # "فيني ادخل عالقلاع بسوريا؟"
    # "can I enter Syria by land from Jordan?" asks for a road
    return bool(_NEEDED.search(text) or _PAPERS.search(text) or (_ALLOWED.search(text) or _CAN_THEY.search(text)) and not _FROM_WHERE.search(text))


def _is_about_papers(text: str) -> bool:
    if _BUYS_OR_LOST.search(text) or _OTHER_PAPERS.search(text):
        return False
    at_a_checkpoint = _CHECKPOINTS.search(text) and _ASKED_FOR.search(text) and _WHAT_IS_RIGHT.search(text) and not _PHOTOS.search(text)
    return bool(at_a_checkpoint or _PAPERS.search(text) and _CARRY.search(text) and _WHAT_IS_RIGHT.search(text) and not re.search("فيزا|visa", text))
