"""What a traveler wants a hotel to have, "فندق فيه مسبح", and whether its record says that it has it.

Few records say anything about a pool, breakfast or an elevator. A wish that no record speaks about must not turn into a
hotel called "فيه مسبح", and must not be passed over either: the answer says that it does not know.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Tuple


class Wish(NamedTuple):
    pattern: re.Pattern[str]
    name_ar: str  # behind "فيه"
    name_en: str  # behind "has"
    is_met: Optional[Callable[[Mapping[str, Any]], bool]] = None  # None if no record speaks about it
    label: Tuple[str, str] = ("", "")  # beside a hotel that has it, if the record says it in other words than its name


def _said(*patterns: str) -> re.Pattern[str]:
    """Whole words, also behind the letters for "and", "with", "for" and "the". Without the dots of "ة"."""
    return re.compile(r"(?<!\S)(?:و?(?:بال|ب|لل|ل|ال)?(?:" + "|".join(patterns) + r"))(?!\S)")


def _text(row: Mapping[str, Any]) -> str:
    return f"{row.get('name_ar') or ''} {row.get('contextual_header_ar') or ''}"


def _is_by_the_sea(row: Mapping[str, Any]) -> bool:
    return row.get("stay_type") == "coastal_chalet" or bool(re.search(r"\([^)]*(?:البحري|شاطئ|الشاطئ)[^)]*\)", _text(row)))


def _has_stars(number_ar: str) -> Callable[[Mapping[str, Any]], bool]:
    return lambda row: bool(re.search(rf"مصنّف(?:ة)? {number_ar}", _text(row)))


WISHES: Dict[str, Wish] = {
    "power": Wish(
        _said("كهرب\\S*", "مولد\\S*", "طاقه شمسيه", "solar", "electricity", "generators?", "power"), "كهرباء دائمة", "power around the clock",
        lambda row: row.get("power_24h_solar") == 1,
    ),
    "hot_water": Wish(
        _said("(?:مي|ميه|مياه|ماي|ماء|مويه|مويا) (?:ال)?(?:سخن|ساخن|دافي|دافئ|حار)\\S*", "hot (?:water|showers?)"), "ماء ساخن دائماً", "hot water around the clock",
        lambda row: row.get("hot_water_24h") == 1, ("ماء ساخن: نعم", "Hot water: yes"),
    ),
    "pool": Wish(_said("مسبح", "مسابح", "بيسين", "بسين", "(?:swimming )?pools?", "swimming"), "مسبح", "a pool", lambda row: "مسبح" in _text(row)),
    "sea": Wish(
        _said(
            "(?:مطل\\S*|(?:ب|ت)طل|اطلال\\S*|شرف\\S*|قدام|مقابل|جنب) (?:ع|على|علي)? ?(?:ال|عال)?بحر\\S*", "(?:عال|على ال|علي ال)بحر", "شاطئ خاص", "عالشط", "(?:على|علي) الشط",
            "sea ?(?:views?|side|front)", "beach ?front", "(?:by|on|near) the (?:sea|beach)", "private beach",
            "views? (?:of|over|on) the (?:sea|beach|mediterranean)", "overlooking the (?:sea|beach|mediterranean)",
        ), "إطلالة على البحر", "a sea view", _is_by_the_sea, ("على البحر", "By the sea"),
    ),
    "spa": Wish(_said("سبا", "ساونا", "جاكوزي", "spa", "sauna", "jacuzzi", "hot tub"), "سبا", "a spa", lambda row: " وسبا" in _text(row)),
    "restaurant": Wish(
        re.compile(r"(?<!\S)(?:في[هو]ا?|مع|with(?: an?| its own)?) (?:مطعم|restaurant)(?!\S)"), "مطعم", "a restaurant", lambda row: "ومطعم" in str(row.get("name_ar") or ""),
    ),
    "stars_5": Wish(_said("(?:خمس|خمسه|5) نجوم", "(?:five|5) ?stars?"), "تصنيف من خمس نجوم", "a five-star rating", _has_stars("خمس نجوم"), ("خمس نجوم", "Five stars")),
    "stars_4": Wish(_said("(?:اربع|اربعه|4) نجوم", "(?:four|4) ?stars?"), "تصنيف من أربع نجوم", "a four-star rating", _has_stars("أربع نجوم"), ("أربع نجوم", "Four stars")),
    "stars_3": Wish(_said("(?:ثلاث|تلات|تلت|ثلاثه|3) نجوم", "(?:three|3) ?stars?"), "تصنيف من ثلاث نجوم", "a three-star rating", _has_stars("ثلاث نجوم"), ("ثلاث نجوم", "Three stars")),
    "wheelchair": Wish(
        _said("(?:كرسي|كراسي) (?:ال)?متحرك\\S*", "ذوي (?:ال)?(?:احتياجات|اعاق\\S*)(?: الخاصه)?", "معاق\\S*", "معوق\\S*", "كبار (?:ال)?سن", "wheel ?chairs?", "accessible", "disabled", "disabilit\\S*"),
        "تجهيز للكراسي المتحركة", "wheelchair access",
    ),
    "internet": Wish(_said("ا?نترنت", "(?<!ب)نت", "واي ?فاي", "wi ?fi", "internet"), "إنترنت", "internet"),
    "breakfast": Wish(_said("فطور", "ترويقه", "افطار", "breakfast"), "فطور", "breakfast"),
    "elevator": Wish(_said("مصعد", "ا[سص]ا?نسير\\S*", "elevators?", "lifts?"), "مصعد", "an elevator"),
    "parking": Wish(
        _said("مصف", "باركينغ?", "(?:موقف|مواقف|كراج|كراجات|صف|مرآب|مراب)(?: \\S*سيار\\S*)", "صف السياره", "car park", "parking", "garage"), "موقف سيارات", "parking",
    ),
    "air_conditioning": Wish(_said("تكييف", "مكيف\\S*", "كونديشن", "air ?con\\S*", "a ?c", "aircon"), "تكييف", "air conditioning"),
    "heating": Wish(_said("تدفئه", "شوفاج\\S*", "صوبيا\\S*", "مدفا\\S*", "مدافئ", "heat(?:ing|ed|ers?)"), "تدفئة", "heating"),
    "bathroom": Wish(_said("حمام (?:خاص|داخلي|جوا|لحالي|لحالنا)", "(?:private |attached |own )?bath ?rooms?", "private bath", "en ?suite"), "حمام خاص في الغرفة", "a private bathroom"),
    "kitchen": Wish(_said("مطبخ", "kitchen\\S*"), "مطبخ", "a kitchen"),
    "gym": Wish(_said("جيم", "نادي رياضي", "gym", "fitness"), "نادٍ رياضي", "a gym"),
    "pets": Wish(_said("حيوان\\S*(?: \\S*ليف\\S*)?", "كلب(?:ي|ه|تي|نا)?", "كلاب(?:ي|نا)?", "قط(?:ه|تي|تنا|ط)", "pets?", "dogs?", "cats?"), "مكان للحيوانات الأليفة", "room for pets"),
    "no_smoking": Wish(
        _said("(?:بدون|بلا|من دون) (?:تدخين|دخان)", "غير (?:ال)?مدخنين", "(?:non|no) ?smok(?:ing|ers?)", "smoke ?free"), "غرف لغير المدخنين", "non-smoking rooms",
    ),
    # The price class is a judgement of the lists, so the answer adds that the price of today is not known
    "cheap": Wish(
        _said("ا?رخيص\\S*", "ارخص", "اقتصادي\\S*", "بلاش", "(?:ما|مو|مش|منو|مانو) (?:ب?يكون |كتير |ب?تكون )?غالي\\S*", "ميزاني\\S* محدود\\S*", "cheap\\S*", "budget", "affordable", "inexpensive", "low cost", "not (?:too |very |so |that )?expensive"),
        "سعر اقتصادي", "a budget price", lambda row: row.get("budget_tier") in ("budget", "shoestring"), ("فئة السعر: اقتصادي", "Price class: budget"),
    ),
    "luxury": Wish(
        _said("فخم\\S*", "فاخر\\S*", "راقي\\S*", "luxur\\S*", "upscale", "high end"), "مستوى فاخر", "a luxury class", lambda row: row.get("budget_tier") == "boutique_luxury",
        ("فئة السعر: فاخر", "Price class: luxury"),
    ),
}
PRICE_CLASSES = ("cheap", "luxury")


# "فندق فيه جنينة": a wish that nobody thought of is still one, and is called what the traveler calls it
_SOMETHING_ELSE = "other:"
_HAS_SOMETHING_ELSE_RE = re.compile(r"(?<!\S)(?:(?:في[هو]|فيها) (?!شي|اي |كل |كتير)([^\W\d]{3,})|(?:has|have|having) an? ([^\W\d]{3,})(?=$| (?:and|or|with|in|at|on|near|for)(?!\S)))")


def wish_called(name: str) -> Wish:
    if name.startswith(_SOMETHING_ELSE):
        word = name.removeprefix(_SOMETHING_ELSE)
        return Wish(re.compile(re.escape(word)), word, f"a {word}")
    return WISHES[name]


def find_wishes(words: str) -> List[str]:
    """`words` are normalized and without punctuation."""
    text = words.replace("ة", "ه").lower()
    found = [name for name, wish in WISHES.items() if wish.pattern.search(text)]
    if found:
        return found
    other = _HAS_SOMETHING_ELSE_RE.search(words)
    return [f"{_SOMETHING_ELSE}{other[1] or other[2]}"] if other else []


def without_wishes(words: str) -> str:
    """The rest of a question, which can hold the name of a hotel: "فندق المرجة" of "فندق المرجة فيه واي فاي"."""
    found = [m for name in find_wishes(words) if (m := wish_called(name).pattern.search(words.replace("ة", "ه").lower()))]
    kept = "".join(" " if any(m.start() <= i < m.end() for m in found) else letter for i, letter in enumerate(words))
    return re.sub(r"(?<!\S)(?:في[هو]|فيها)(?!\S)", " ", kept)


def begins_with_a_wish(words: str) -> bool:
    """True for what stands behind "فندق" in "فندق بمسبح", which is no name."""
    text = words.replace("ة", "ه")
    return any((found := wish.pattern.search(text)) and found.start() == 0 for wish in WISHES.values())


def meet(rows: List[Dict[str, Any]], wishes: List[str]) -> List[Dict[str, Any]]:
    """The hotels whose records say that they have what is wished. A wish that none of them has as far as we know rules out nobody."""
    for name in wishes:
        is_met = wish_called(name).is_met
        rows = ([r for r in rows if is_met(r)] if is_met else []) or rows
    return rows
