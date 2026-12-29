"""Questions about how to dress and behave at a place: "شو البس بالجامع الأموي؟", "do I need a headscarf?", "فيني صور جوا الكنيسة؟".

The records of mosques, churches, synagogues, shrines and bathhouses hold these rules, and the travel warnings the one about photos of
bridges and checkpoints. "بدي اشتري تياب" is about shopping, "أحسن مكان
للتصوير" about a view and "photos of Aleppo" about pictures, so a question about clothes or photos also has to ask what is right.
"""

from __future__ import annotations

import re
from typing import List, Literal

VisitTopic = Literal["clothes", "shoes", "photos", "behaviour"]
PlaceToVisit = Literal["mosque", "church", "synagogue", "shrine", "hammam", "bridge"]  # "bridge" for checkpoints too, photos of both are forbidden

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
_BEHAVIOUR = _words(
    "ا[تد]اب", rf"{_ME}تصرف(?:ي|و|وا)?", "etiquette", "behav(?:e|iour|ior)", "manners", "respectful(?:ly)?", "house rules", "(?:visiting|visitor|dress) rules", "قواعد (?:ال)?زياره",
)
_ALLOWED_WORDS = (
    "لازم", "ضروري", "واجب", "مسموح", "مسموحه", "ممنوع", "يسمح", "بيسمحوا?", "يجوز", "بيجوز", "عادي", "ممكن", "فين[ايك]", "فيي", "بقدر", "منقدر", "بصير", "بيصير", "عيب", "مناسب", "مطلوب",
    "should", "must", "can (?:i|we|you|women|men|tourists|foreigners|visitors)", "could", "may (?:i|we)", "allowed", "permitted", "forbidden", "ok(?:ay)?", "fine", "need(?:ed)?", "have to", "required", "mandatory", "appropriate",
)
_WHAT_IS_RIGHT = _words(
    *_ALLOWED_WORDS, "شو", "كيف", "شلون", "ايش", "هل", "ماذا", "بدون", "بحاجه",
    "what", "how", "(?:is|are) (?:there )?(?:a )?(?:dress|head|photo)\\w*", "do (?:i|we|women|men|tourists|foreigners|visitors)", "without",
)
_ALLOWED = _words(*_ALLOWED_WORDS)
# "فيني وجع" and "راسي" say what somebody has, "فيني فوت" and "لازم غطي راسي" ask
_MAY_I_RE = re.compile(
    r"(?:لو سمحت )?(?:(?:فين[اي]|فيي) (?:[ان]ت?|بن?)?(?:صور|تصور|فوت|دخل|لبس|زور|روح|خلي|ضل)|(?:لازم|ضروري) (?:[ان]ت?|بن?)?(?:غطي|لبس|شلح|خلع|تحجب))(?!\S)"
)
_SAYS_IT_ALL = _words("dress code", "etiquette", "ا[تد]اب (?:ال)?زياره", "قواعد (?:ال)?زياره", "ا[تد]اب (?:ال)?دخول")
# Shopping, a hike, the weather, the camera that was lost, and pictures of a place
_ANOTHER_QUESTION = _words(
    rf"{_ME}(?:شتري|بيع|غسل|كوي|ضيع|سرق)(?:و|وا|ت)?", "محل(?:ات)?", "سوق", "اسواق", "خياط", "مصبغه", "غسيل", "كوي", "انسرق\\S*", "ضاع\\S*", "نسيت", "وين", "فين", "احسن", "افضل", "اجمل", "احلي",
    "buy\\w*", "shops?", "shopping", "stores?", "markets?", "laundry", "tailor", "lost", "stolen", "stole", "forgot", "where", "best", "nicest", "beautiful",
    "برد", "شتا", "شتاء", "شتويه", "صيف", "صيفيه", "مطر", "طقس", "تلج", "حر", "cold", "winter", "summer", "rain", "weather", "snow", "hot", "hik(?:e|ing)", "trek\\w*", "مسار", "هايكنغ", "(?:show|send) me", "ورجيني", "صور ل\\S+", "photos? of", "pictures? of",
)
_PLACES = {
    "mosque": _words("جامع", "جوامع", "مسجد", "مساجد", "mosques?", "masjids?"),
    "church": _words("كنيسه", "كنايس", "كنائس", "دير", "اديره", "كاتدرائيه", "قداس", "church(?:es)?", "monaster(?:y|ies)", "convents?", "cathedrals?", "mass"),
    "synagogue": _words("كنيس", "synagogues?"),
    "shrine": _words("مقام", "مقامات", "ضريح", "اضرحه", "مزار", "مزارات", "shrines?", "mausoleums?"),
    "hammam": _words("حمام(?:ات)? (?:ال)?(?:عام|عامه|تركي|تقليدي|قديم)", "حمامات", "hammams?", "bath ?houses?", "turkish baths?"),
}
_BRIDGES = _words("جسر", "جسور", "حاجز", "حواجز", "bridges?", "check ?points?")
_OTHER_PLACES = _words(
    "متحف", "متاحف", "قلعه", "قلاع", "قصر", "مسبح", "مسابح", "شاطي", "شواطي", "بحر", "مطعم", "مطاعم", "فندق", "فنادق", "اوتيل", "كافيه", "مقهي", "حدود", "مطار", "سفاره",
    "museums?", "castles?", "citadels?", "palaces?", "pools?", "beach(?:es)?", "sea", "swim\\w*", "restaurants?", "hotels?", "cafes?", "borders?", "airports?", "embass(?:y|ies)", "soldiers?", "army",
)


def _text(words: str) -> str:
    """Without the names in which a word means something else: دير الزور is no monastery, and حمام السوق no market."""
    text = words.replace("ة", "ه").strip()
    return re.sub(r"(?<!\S)(\S{0,3}حمام(?:ات)?) (?:ال)?سوق(?!\S)", r"\1 عام", re.sub(r"(?<!\S)\S{0,3}دير (?:ال)?زور(?!\S)", " ", text))


def visit_topics(words: str) -> List[VisitTopic]:
    """What the message asks about dress and behaviour, or nothing. `words` are normalized and without punctuation."""
    return [] if _is_elsewhere(words) else _topics(words)


def asks_for_unknown_rules(words: str) -> bool:
    """"مسموح التصوير بالمتحف؟", "can I wear a bikini at the beach?": no record holds the rules of these places."""
    return _is_elsewhere(words) and bool(_ALLOWED.search(_text(words)) and _topics(words))


def asks_may_i(words: str) -> bool:
    """True for a question that sounds like somebody tells what happened, when it has no question mark."""
    return bool(_MAY_I_RE.match(words))


def places_to_visit(words: str) -> List[PlaceToVisit]:
    """The kinds of places in the message for which there are rules."""
    text = _text(words)
    places: List[PlaceToVisit] = [place for place, pattern in _PLACES.items() if pattern.search(text)]  # type: ignore[misc]
    return [*places, "bridge"] if _BRIDGES.search(text) and _PHOTOS.search(text) else places


def _is_elsewhere(words: str) -> bool:
    text = _text(words)
    return bool(_OTHER_PLACES.search(text) or _BRIDGES.search(text)) and not places_to_visit(words)


def _topics(words: str) -> List[VisitTopic]:
    text = _text(words)
    if _ANOTHER_QUESTION.search(text) or not (_WHAT_IS_RIGHT.search(text) or _SAYS_IT_ALL.search(text)):
        return []
    topics = {"clothes": _CLOTHES, "shoes": _SHOES, "photos": _PHOTOS, "behaviour": _BEHAVIOUR}
    return [topic for topic, pattern in topics.items() if pattern.search(text)]  # type: ignore[misc]
