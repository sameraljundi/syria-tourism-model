"""Questions about what people cook in a place: "شو أشهر أكلات حلب؟", "what food is Homs famous for?".

They ask for dishes, and "وين باكل أكلات شعبية؟" asks for a place to eat.
"""

from __future__ import annotations

import re
from typing import Collection, Dict, List, Tuple

_BEFORE = r"(?:و|ف)?(?:عال|بال|لل|هال|ال|ب|ل|ع)?"


def _words(*patterns: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\S){_BEFORE}(?:" + "|".join(patterns) + r")(?!\S)")


_DISHES = _words("اكلات", "اكله", "اكلاتها", "اكلاتهم", "اطباق", "طبق", "طبخات", "طبخه", "ماكولات", "مطبخ", "dish(?:es)?", "cuisines?", "specialit(?:y|ies)", "specialt(?:y|ies)", "delicac(?:y|ies)")
_FOOD = _words("اكل", "طعام", "طبخ", "foods?", "meals?")
_KNOWN_FOR = _words(
    "مشهور(?:ه|ين)?", "اشهر", "شهير(?:ه)?", "[بت]{0,2}(?:ي)?(?:شتهر|تميز)(?:و|وا)?", "معروف(?:ه)?", "تقليدي(?:ه)?", "شعبي(?:ه)?", "تراثي(?:ه)?", "محلي(?:ه)?", "سوري(?:ه)?",
    "famous", "known", "traditional(?:ly)?", "typical", "local", "popular", "national", "regional", "syrian", "specialt(?:y|ies)",
)
# A place to eat, a recipe, or what somebody may or can eat
_ANOTHER_QUESTION = _words(
    "وين", "فين", "اين", "مطعم", "مطاعم", "محل(?:ات)?", "سوق", "شارع", "كافيه", "مقهي", "قريب(?:ه)?", "جنب", "حد", "وصفه", "وصفات", "طريقه", "مقادير", "[بتين]{0,2}(?:عمل|حضر|طبخ)(?:و|وا)?",
    "نباتي(?:ه|ين)?", "حساسيه", "سكري", "ريجيم", "حلال", "سعر", "اسعار", "بكم", "قديش", "رخيص(?:ه)?", "ممنوع", "مسموح", r"(?:فيني|بقدر)(?! (?:ا?جرب|[ا]?دوق))", "توصيل",
    "where", "restaurants?", "places?", "shops?", "near(?:by)?", "street", "markets?", "recipes?", "cook(?:ing)?", "make", "vegetarian", "vegan", "allerg\\w*", "gluten", "diabet\\w*", "halal", "price", "cheap", "can i", "allowed", "deliver\\w*", "class(?:es)?",
)
_LEAVES_OPEN = _words(
    "احسن", "افضل", "اطيب", "اشهي", "الذ", "طيب(?:ه|ين)?", "لازم", "ضروري", "اللي", "يلي", "فيني", "بقدر", "انواع", "اسم(?:اء)?", "بدي", "[ابن]?جرب(?:ها|ه|و|هن|هم)?", "[ابن]?[ذد]وق(?:ها|ه|و|هن|هم)?", "ناكل", "اكل", "باكل", "فيها", "هي", "هنيك", "عندكن", "عندكم", "عندهم", "عندها", "المدينه", "مدينه", "محافظه", "اهل", "سوريا", "سوريه", "syria",
    "best", "tast(?:e|y|iest)", "try", "eat", "should", "must", "good", "kinds?", "names?", "people", "city", "town", "area", "from", "there", "tell", "about", "list", "some", "most", "what", "which", "are", "the", "for", "want", "know", "its",
    "غدا(?:ء)?", "عشا(?:ء)?", "بكرا", "الليله", "lunch", "dinner", "tonight", "tomorrow", "today",
)


# "الأكلات الحموية", "Damascene food"
_COOKED_BY: Dict[str, Tuple[str, ...]] = {
    "شامي(?:ه)?|دمشقي(?:ه)?|damascene": ("damascus",), "حلبي(?:ه)?|aleppine|halabi": ("aleppo",), "حمصي(?:ه)?|homsi": ("homs",), "حموي(?:ه)?|hamawi": ("hama",),
    "ادلبي(?:ه)?|idlibi": ("idlib",), "لاذقاني(?:ه)?": ("latakia",), "طرطوسي(?:ه)?": ("tartus",), "ساحلي(?:ه)?|coastal": ("latakia", "tartus"),
    "حوراني(?:ه)?|درعاوي(?:ه)?|ha[wu]rani": ("daraa",), "ديري(?:ه)?|deiri": ("deir_ez_zor",), "رقاوي(?:ه)?|raqqawi": ("raqqa",), "جزراوي(?:ه)?|حسكاوي(?:ه)?|جزيره|jazira": ("al_hasakah",),
}
_BY_WHOM = _words(*_COOKED_BY)


_OCCASIONS = _words("رمضان", "عيد", "اعياد", "عرس", "اعراس", "شتا(?:ء)?", "شتوي(?:ه)?", "صيف", "صيفي(?:ه)?", "ramadan", "eid", "weddings?", "christmas", "easter", "winter", "summer")


def only_an_occasion(tokens: Collection[str]) -> bool:
    return all(_OCCASIONS.fullmatch(t.replace("ة", "ه")) for t in tokens)


def whose_dishes(words: str) -> List[str]:
    text = words.replace("ة", "ه")
    return [g for names, governorates in _COOKED_BY.items() if _words(names).search(text) for g in governorates]


def asks_for_dishes(words: str) -> bool:
    """`words` are normalized and without punctuation."""
    text = words.replace("ة", "ه")
    if _ANOTHER_QUESTION.search(text):
        return False
    return bool(_DISHES.search(text) or _FOOD.search(text) and (_KNOWN_FOR.search(text) or _BY_WHOM.search(text)))


# "شو ناكل؟", "what food is there?"
_WHAT = _words("شو", "ايش", "شنو", "شنهو", "اش", "وش", "ماذا", "what")
_EATING = _words("[بتني]{0,2}اكل(?:و|وا)?", "eat", "food")
_NOT_WHAT_TO_EAT = _words("ما", "لا", "مو", "مش", "بدون", "بلا", "غير", "الا", "امتي", "not", "don t", "dont", "never", "avoid", "without", "except", "time", "when")
_WHERE_AND_CAN_I = _words("وين", "فين", "اين", "فيني", "بقدر", "where", "can i")


def asks_what_to_eat(words: str, subject_tokens: Collection[str]) -> bool:
    """ "شو ناكل بحلب؟" leaves open whether it means dishes or restaurants. "شو آكل وأنا حامل؟" has a word more, and is about something else."""
    text = words.replace("ة", "ه")
    return bool(
        _WHAT.search(text) and _EATING.search(text) and not _NOT_WHAT_TO_EAT.search(text)
        and not _ANOTHER_QUESTION.search(_WHERE_AND_CAN_I.sub(" ", text))
        and not [t for t in which_dishes(subject_tokens) if not _WHAT.fullmatch(t)]
    )


def which_dishes(tokens: Collection[str]) -> List[str]:
    """The words that say which dishes: "رمضان" in "أكلات رمضان"."""
    return [t for t in tokens if not any(p.fullmatch(t.replace("ة", "ه")) for p in (_DISHES, _FOOD, _KNOWN_FOR, _LEAVES_OPEN, _BY_WHOM))]
