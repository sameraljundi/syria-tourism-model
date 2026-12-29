"""Arabic & Syrian Levantine dialect normalizer, safe proclitic stripper, and synonym expander.

Handles:
1. Tashkeel (diacritics) and tatweel removal.
2. Orthographic unification: Alef variants (أ/إ/آ/ٱ -> ا), Alef Maqsura (ى -> ي),
   and Eastern/Extended Arabic-Indic digits (٠-٩ / ۰-۹ -> 0-9).
3. Safe Syrian Levantine proclitic stripping (عالـ, عـ, بالـ, بـ, للـ, والـ, وعـ, وبـ)
   without corrupting canonical Syrian roots that natively begin with ع/ب/ل
   (such as عمريت, بصرى, بانياس, بلودان, عفرين, بطرش, بوظة, لبيك).
4. Syrian dialect & code-switching query expansion across all 6 Syrian dialect clusters.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Set

# Diacritics (tashkeel, Quranic marks) + tatweel (kashida)
_TASHKEEL_TATWEEL_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")

# Digit translation: Eastern Arabic-Indic (٠-٩) & Extended Persian/Urdu digits (۰-۹) -> ASCII 0-9
_DIGIT_TRANS = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "01234567890123456789",
)

# Alef & Ya orthographic translation
_ALEF_YA_TRANS = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
    }
)

# Punctuation cleanup (preserves Arabic letters, Latin letters/accents, digits, + for +963; strips ، ؛ ؟)
_TOKEN_SPLIT_RE = re.compile(r"[^\w\u0621-\u064A\u0660-\u0669\u0671-\u06D3\+]+", flags=re.UNICODE)
_WHITESPACE_RE = re.compile(r"\s+")
# "Qal'at" and "Qalat" are one word. "what's" and the French "l'eau" keep their apostrophe
_NAME_APOSTROPHE_RE = re.compile(r"(?<=[a-z]{2})['’‘`ʿʾ](?=[a-z])(?!(?:s|t|m|d|re|ve|ll)\b)")

# Words starting with ع, ب, ل, و (in normalized Alef/Ya form) that MUST NEVER lose their first letter
PROTECTED_INITIAL_WORDS: Set[str] = {
    # Syrian cities, towns, landmarks & rivers starting with ب
    "باب", "بانياس", "بصري", "بصرى", "بصرة", "بلودان", "بقين", "براد", "بارة",
    "بوكمال", "بزورية", "بيمارستان", "بغداد", "بحيرا", "براك", "بردي", "بردى",
    "بسيط", "بادية", "بتراء", "باريس", "برلين", "بانكوك", "بالي", "بيروت",
    # Food, hospitality, architecture & common tourism words starting with ب
    "بطرش", "بوظة", "بوظه", "بروكار", "بقلاوة", "باميا", "بيت", "بيوت", "برج",
    "بحر", "بحرية", "بحيرة", "بحيرات", "بازلت", "بازلتي", "بازلتية", "بركان",
    "بيزنطي", "بيزنطية", "بولمان", "بوكينغ", "بوتيك", "بوتيكية", "بلد", "بلدة",
    "بلدات", "بلدي", "بساتين", "بستان", "براد", "برنامج", "بلا", "بعد", "بين",
    "بعض", "بسبب", "بدون", "برا", "بدو", "بدي", "بدك", "بدنا", "بقدر", "بتقدر",
    "بيحكوا", "بيشتغل", "بيعمل", "بيفتح", "بيجي", "بيميز", "بتقع", "بتنصح",
    "بنصحك", "بتلاقي", "بتشوف", "بنروح", "بتاخد", "بالتاكيد", "بالضبط", "بشكل",
    "بطاقة", "بطاقات", "بنكية", "بريد", "بوابة",
    # Syrian cities, landmarks & words starting with ع
    "عمريت", "عفرين", "عتيل", "عاصي", "عظم", "عطية", "عمري", "عزيزية", "عطارين",
    "عرب", "عربي", "عربية", "عائلي", "عائلية", "عائلات", "عيلتي", "عام", "عالم",
    "عالمي", "عالمية", "عراق", "عبارة", "عباسي", "عباسية", "عثماني", "عثمانية",
    "عريق", "عريقة", "عروس", "عمود", "عمودي", "عاصفة", "عاصمة", "عالي", "عالية",
    "عيون", "عنب", "عسل", "عصير", "عريض", "عبر", "على", "علي", "عن", "عند",
    "عم", "عطيني", "عندي", "عبارة", "عنوان", "عنوانها",
    # Words starting with عال / بال / وال / فال / كال that are roots, not proclitics
    "عالم", "عالمي", "عالمية", "عالية", "عالي", "بالغ", "بالي", "والد", "والدة",
    "فلافل", "قال", "خالد", "مالكي", "صالحية",
    # Words starting with ل
    "لبيك", "لاذقية", "لاذقيه", "لبن", "لبنة", "لبنية", "لحم", "لحمة", "لؤلؤة",
    "لوزة", "لوفر", "لندن", "ليرة", "ليلان", "ليلة", "ليلي", "ليلية", "لطيف",
    "لغة", "لقز", "لوح", "لائحة", "لازم", "لسا", "ليش", "لوين", "لكن", "لحالك",
    "لدي", "لوكيشن",
    # A sheet of paper or a banknote, not "و" + الرقة
    "ورقة", "ورقه",
}

# Known Syrian gazetteer & tourism stems (normalized) where attached عـ / بـ / لـ is always a proclitic
KNOWN_PROCLITIC_TARGETS: Set[str] = {
    # Governorates & major cities/regions
    "سوريا", "سوريه", "دمشق", "شام", "ريف", "حلب", "شهبا", "شهباء", "حمص",
    "حماة", "حماه", "لاذقية", "لاذقيه", "طرطوس", "ادلب", "درعا", "حوران",
    "سويداء", "قنيطرة", "جولان", "دير", "رقة", "رقه", "رافقة", "حسكة", "حسكه",
    "قامشلي", "جزيرة", "جزيره", "ساحل", "جبل", "جنوب", "شمال", "شرق", "غرب",
    "وسط", "بادية",
    # Sub-areas & landmarks
    "ارواد", "بصري", "بصرة", "تدمر", "افاميا", "اوغاريت", "ايبلا", "معلولا",
    "صيدنايا", "بلودان", "زبداني", "نبك", "قلمون", "يبرود", "مشقيتا", "صلنفة",
    "صلنفه", "كسب", "فرلق", "جبلة", "جبله", "حفة", "حفه", "بانياس", "مرقب",
    "عمريت", "صافيتا", "مشتي", "كفرون", "دريكيش", "قدموس", "مصياف", "شيزر",
    "سلمية", "وادي", "نصاري", "نضاري", "نضارة", "مرمريتا", "حواش", "مشتاية", "قلعة", "قلعه",
    "قاسيون", "حميدية", "ميدان", "قيمرية", "شاغور", "ساروجة", "مزة", "ربوة",
    "جديدة", "عفرين", "سرجيلا", "بارة", "معرة", "شهبا", "قنوات", "صلخد",
    "ماري", "دورا", "طبقة", "رصافة", "راس", "تل", "معلوله", "نواعير", "حصن",
    "جعبر", "اوركيش", "بوكمال",
    # Common tourism & facility nouns used with عـ / بـ / لـ (e.g. عمطعم, عأوتيل, بفندق, لسوق)
    "مطعم", "مطاعم", "فندق", "فنادق", "اوتيل", "سوق", "اسواق", "متحف", "متاحف",
    "محل", "مقهي", "كافيه", "مخيم", "اسطبل", "مسار", "رحلة", "كراج", "مرفا",
    "شاطئ", "غابات", "غابة", "قرية", "مدينة", "حي", "حارة", "منطقة", "باب",
    "قهوة", "قهوه", "شاليه", "منتجع", "بنسيون", "مزرعة", "مول", "حديقة", "حديقه", "حمام", "قصر", "خان", "كنيسة", "كنيسه", "جامع", "مسجد",
    "معبد", "مسرح", "سينما", "ضريح", "تكية", "برج", "نهر", "شلال", "محمية", "بيمارستان",
    "مقام", "كاتدرائية", "بازيليكا", "كنيس", "صرح", "مدرسة", "مقبرة", "نصب", "تمثال", "قوس", "اسوار", "مدرج", "اثار", "موقع", "مملكة",
    "دار", "بيت", "فيلا", "مركز", "مجمع", "قاعة", "صالة", "مكتب", "نادي", "ملعب", "استاد", "مسبح", "جمعية", "مشفي", "مستشفي", "صيدلية", "مصرف",
    "شارع", "جسر", "دوار", "تقاطع", "كوع", "درج", "موقف", "محطة", "كراجات", "معبر", "مطار", "ميناء", "ضاحية", "مخبز", "مخبزة",
    "ممشي", "ممر", "كورنيش", "درب", "شرفة", "مطل", "مرصد", "منتزه", "مصيف", "ناعورة", "بحيرة", "سد", "نبع", "صخرة", "جروف", "سبخة", "مغارة", "كهف",
    # Their plurals: "شو في بجوامع حلب؟"
    "ابراج", "اديرة", "اضرحة", "انهار", "اوتيلات", "بحيرات", "بيمارستانات", "تكايا", "جبال", "جوامع", "حدائق", "حدايق", "حمامات", "خانات", "شاليهات",
    "شلالات", "شواطئ", "قصور", "قلاع", "كافيهات", "كنائس", "كنايس", "محميات", "مخيمات", "مساجد", "مسارات", "مسارح", "مسابح", "معابد", "مقاهي",
    "منتجعات", "منتزهات", "مولات", "ملاعب", "نواعير", "ينابيع", "مصايف", "شوارع", "كاتدرائيات", "مقامات", "اوبرا",
}
_KNOWN_WITH_HA = {w.replace("ة", "ه") for w in KNOWN_PROCLITIC_TARGETS}  # "ببحيره" is "ببحيرة"

# Multi-word & token-level Syrian dialect / nickname / code-switching expansions.
# Ordered longest-phrase first so multi-word idioms trigger cleanly.
SYRIAN_PHRASE_EXPANSIONS: List[tuple[str, str]] = [
    ("عأرواد", "جزيرة أرواد طرطوس"),
    ("عارواد", "جزيرة أرواد طرطوس"),
    ("ع أرواد", "جزيرة أرواد طرطوس"),
    ("عجزيرة أرواد", "جزيرة أرواد طرطوس"),
    ("عجزيرة ارواد", "جزيرة أرواد طرطوس"),
    ("عالشام", "دمشق"),
    ("بالشام", "دمشق"),
    ("البلد القديم", "دمشق القديمة"),
    ("الشام القديمة", "دمشق القديمة"),
    ("المسجد الاموي", "الجامع الاموي الكبير بدمشق"),
    ("المسجد الأموي", "الجامع الاموي الكبير بدمشق"),
    ("مسجد اموي", "الجامع الاموي الكبير بدمشق"),
    ("الاموي بالشام", "الجامع الاموي الكبير بدمشق"),
    ("عالشهباء", "حلب"),
    ("عالشهبا", "حلب"),
    ("حلب الشهباء", "حلب"),
    ("حلب الشهبا", "حلب"),
    ("المدن المنسية", "القرى الأثرية في شمال سوريا إدلب حلب"),
    ("القرى المنسية", "القرى الأثرية في شمال سوريا إدلب حلب"),
    ("جبل العرب", "السويداء"),
    ("جبل حوران", "السويداء"),
    ("سهل حوران", "درعا"),
    ("عروس الساحل", "اللاذقية"),
    ("مدينة النواعير", "حماة نواعير"),
    ("الجزيرة السورية", "الحسكة القامشلي"),
    ("بيت عربي", "إقامة فندق بيت عربي"),
    ("بيوت عربية", "إقامة فندق بيوت عربية"),
    ("boutique hotel", "إقامة فندق بيت عربي"),
    ("guest house", "إقامة فندق بيت ضيافة"),
    ("guesthouse", "إقامة فندق بيت ضيافة"),
    ("pay on arrival", "الدفع عند الوصول"),
    ("credit card", "بطاقة ائتمان الدفع عند الوصول"),
    ("فيزا كارد", "بطاقة ائتمان الدفع عند الوصول"),
    ("ماستر كارد", "بطاقة ائتمان الدفع عند الوصول"),
    ("بوظة عربية", "بوظة بكداش سوق الحميدية"),
    ("للبيك", "لبيك شكاوى السياحة 011137"),
]

# Single-token dialect synonyms (matched on normalized token after optional proclitic stripping)
SYRIAN_TOKEN_EXPANSIONS: Dict[str, str] = {
    "الشام": "دمشق",
    "شام": "دمشق",
    "الشهباء": "حلب",
    "الشهبا": "حلب",
    "شهباء": "حلب",
    "اوتيل": "إقامة فندق",
    "أوتيل": "إقامة فندق",
    "الاوتيل": "إقامة فندق",
    "اوتيلات": "إقامة فندق",
    "hotel": "إقامة فندق",
    "hotels": "إقامة فندق",
    "booking": "حجز إقامة فندق",
    "بوكينغ": "حجز إقامة فندق",
    "سرفيس": "مواصلات نقل سرافيس",
    "سرافيس": "مواصلات نقل",
    "السرفيس": "مواصلات نقل سرافيس",
    "السرافيس": "مواصلات نقل",
    "ميكروباص": "مواصلات نقل سرافيس",
    "بولمان": "مواصلات نقل بولمان",
    "كراج": "محطة بولمان كراج",
    "كراجات": "محطة بولمان كراج",
    "قهوة": "مقهى كافيه",
    "قهوه": "مقهى كافيه",
    "مقاهي": "مقهى كافيه",
    "كافيهات": "مقهى كافيه",
    "حمام": "حمام تراثي",
    "حمامات": "حمام تراثي",
    "خان": "سوق خان",
    "خانات": "سوق خان",
    "الباطرش": "البطرش",
    "باطرش": "بطرش",
    "شاورمه": "شاورما",
    "هايكنغ": "مشي جبلي",
    "هايكنج": "مشي جبلي",
    "الهايكنغ": "مشي جبلي",
    "hiking": "مشي جبلي",
    "trekking": "مشي جبلي",
    "camping": "تخييم",
    "لبيك": "شكاوى السياحة 011137",
    "labbaik": "شكاوى السياحة 011137",
    "لوكيشن": "خرائط موقع",
}

# Stopwords excluded from FTS token matching so BM25 focuses on content entities
ARABIC_STOPWORDS: Set[str] = {
    "في", "من", "الي", "إلى", "علي", "على", "عن", "مع", "هل", "ما", "ماذا",
    "اين", "أين", "متي", "متى", "كيف", "كم", "اي", "أي", "شو", "وين", "لوين",
    "ليش", "شقد", "ايشو", "إيشو", "قديش", "اديش", "ايمتي", "إيمتى", "امتي", "بدي",
    "بدنا", "بدك", "عم", "رح", "هلق", "هنيك", "هون", "هاد", "هاي", "هدول",
    "هيك", "كتير", "جدا", "بس", "او", "أو", "ام", "أم", "ولا", "لو", "اذا",
    "إذا", "انو", "إنو", "ان", "أن", "التي", "الذي", "اللي", "تبع", "كل",
    "بعض", "غير", "فوق", "تحت", "قبل", "بعد", "خلال", "حول", "بين", "عند",
    "ضمن", "نحو", "مثل", "متل", "حتي", "حتى", "يا", "هلا", "مرحبا", "اخي",
    "أخي", "خيو", "انا", "أنا", "نحنا", "نحن", "انت", "هي", "هيي", "هو",
    "هوي", "هم", "فيها", "فيه", "منها", "منه", "اليها", "الها", "إلها",
    "عليه", "عليها", "بها", "به", "لي", "لنا", "لك", "لازم", "ممكن", "فيني",
    "احسن", "أحسن", "احلي", "أحلى", "اكتر", "أكتر", "أكثر", "اهم", "أهم",
    "ابرز", "أبرز", "افضل", "أفضل", "مشهور", "مشهورة", "معروف", "معروفة",
    "تقع", "يقع", "موجود", "موجودة", "تشتهر", "يشتهر", "تاريخيا", "تحديدا",
    "بماذا", "اذكر", "حدثني", "خطط", "اعمل", "اعملي", "اريد", "أريد",
    "واحد", "واحدة", "يوم", "يومين", "ايام", "أيام", "اول", "أول", "مرة",
    "سوريا", "السورية", "سوري", "سورية", "بسوريا",
    # Common EN/FR/TR query stopwords
    "the", "is", "are", "in", "of", "to", "and", "or", "for", "on", "at",
    "with", "from", "by", "what", "where", "when", "which", "why", "how",
    "many", "can", "do", "does", "list", "all", "two", "give", "me", "syria",
    "syrian", "est", "sont", "dans", "de", "du", "des", "la", "le", "les",
    "et", "ou", "où", "quelle", "quel", "en", "syrie", "sur", "suriye",
    "hangi", "nedir", "kaç", "ve", "bir", "için",
}


_ARABIZI_TOKEN_MAP = str.maketrans(
    {
        "2": "a",
        "3": "a",
        "5": "k",
        "6": "t",
        "7": "h",
        "8": "g",
        "9": "s",
    }
)
_ARABIZI_DIGRAPH_RE = re.compile(r"(?:2|3|5|6|7|8|9)")
_VOWEL_RUN_RE = re.compile(r"([aeiou])\1+")

_ARABIZI_KNOWN_EXPAND: Dict[str, str] = {
    "nawfara": "النوفرة",
    "nofara": "النوفرة",
    "nufara": "النوفرة",
    "2ahwet": "قهوة مقهى",
    "qahwet": "قهوة مقهى",
    "ahwet": "قهوة مقهى",
    "7alab": "حلب",
    "halab": "حلب",
    "ma3lula": "معلولا",
    "maaloula": "معلولا",
    "3afrin": "عفرين",
    "7osn": "الحصن",
    "hosn": "الحصن",
    "7oms": "حمص",
    "7ama": "حماة",
    "qal3et": "قلعة",
    "qalaet": "قلعة",
    "sala7": "صلاح",
    "din": "الدين",
    "sham": "دمشق الشام",
    "dimashq": "دمشق",
}


def normalize_arabizi_token(token: str) -> str:
    """Normalize Latinized Arabizi token (2/3/5/6/7/8/9 + doubled vowels) into clean stem."""
    t = token.lower().strip()
    if not t or not any(ch.isalpha() for ch in t):
        return t
    if t in _ARABIZI_KNOWN_EXPAND:
        return _ARABIZI_KNOWN_EXPAND[t]
    if _ARABIZI_DIGRAPH_RE.search(t):
        t = t.replace("5", "kh").replace("8", "gh").translate(_ARABIZI_TOKEN_MAP)
        t = _VOWEL_RUN_RE.sub(r"\1", t)
    return _ARABIZI_KNOWN_EXPAND.get(t, t)


def normalize_arabic(text: str, unify_teh_marbuta: bool = False) -> str:
    """Normalize Arabic diacritics, tatweel, Alef/Ya variants, Eastern digits, and apostrophes inside a Latin name."""
    if not text:
        return ""
    out = text.lower()
    out = _TASHKEEL_TATWEEL_RE.sub("", out)
    out = out.translate(_ALEF_YA_TRANS)
    out = out.translate(_DIGIT_TRANS)
    out = _NAME_APOSTROPHE_RE.sub("", out)
    if unify_teh_marbuta:
        out = out.replace("ة", "ه")
    out = _WHITESPACE_RE.sub(" ", out).strip()
    return out


def strip_proclitic_token(token: str) -> str:
    """Safely strip attached Syrian Levantine proclitics from a single token.

    Handles:
      - وعالـ / وبالـ / عالـ / بالـ / فالـ / كالـ / والـ -> ال...
      - للـ -> ال... (or ل... when stem itself starts with ل, e.g. للبيك -> لبيك)
      - عـ / بـ / لـ -> stem (only when not in PROTECTED_INITIAL_WORDS)
      - وـ before any of these, or before a known name (e.g. وعحلب, ولحلب, وللرقة, حمص وحماة)
    """
    if not token:
        return token

    norm = normalize_arabic(token)
    if len(norm) < 4 or norm in PROTECTED_INITIAL_WORDS:
        return norm

    # Special case: عأرواد / عارواد -> ارواد
    if norm == "عارواد":
        return "ارواد"

    # 1. Conjunction + compound definite proclitics: وعالـ / وبالـ
    for prefix in ("وعال", "وبال"):
        if norm.startswith(prefix) and len(norm) - len(prefix) >= 2:
            stem = norm[len(prefix) :]
            return "ال" + stem

    # 2. Compound definite proclitics: عالـ / بالـ / فالـ / كالـ / والـ
    for prefix in ("عال", "بال", "فال", "كال", "وال"):
        if norm.startswith(prefix) and len(norm) - len(prefix) >= 2:
            stem = norm[len(prefix) :]
            # Guard e.g. فلافل / خالد / مالكي / صالحية (already in PROTECTED_INITIAL_WORDS, double check)
            if norm in PROTECTED_INITIAL_WORDS:
                return norm
            return "ال" + stem

    # 3. للـ proclitic (e.g. للبيك -> لبيك, للاذقية -> اللاذقية, للسياح -> السياح, للقرى -> القرى)
    if norm.startswith("لل") and len(norm) >= 5:
        with_single_lam = norm[1:]  # e.g. لبيك, لاذقية
        if with_single_lam in PROTECTED_INITIAL_WORDS or with_single_lam in KNOWN_PROCLITIC_TARGETS:
            if with_single_lam in ("لاذقية", "لاذقيه"):
                return "اللاذقية"
            return with_single_lam
        return "ال" + norm[2:]

    # 4. Conjunction before a known name or before another proclitic (e.g. وحماة, وعمشقيتا, وبحلب, ولدمشق, وللرقة)
    if norm[0] == "و" and norm not in KNOWN_PROCLITIC_TARGETS:
        rem = norm[1:]
        if rem.replace("ة", "ه") in _KNOWN_WITH_HA:
            return rem
        stem = strip_proclitic_token(rem)
        if rem.startswith("لل") or (stem != rem and stem.removeprefix("ال") in KNOWN_PROCLITIC_TARGETS):
            return stem

    # 5. Single-letter Syrian Levantine proclitics: عـ ("to/on", e.g. عحلب, عبصرى, عتدمر, عجزيرة),
    #    بـ ("in/at", e.g. بدمشق, بحلب, بباب, ببلودان, بمشقيتا) and لـ ("to/for", e.g. لحلب, لتدمر)
    if norm[0] in ("ع", "ب", "ل") and len(norm) >= 4:
        rem = norm[1:]
        if rem.removeprefix("ال").replace("ة", "ه") in _KNOWN_WITH_HA:
            return rem
        # Also handle ع + ال... or ب + ال... already caught above, or ع + مدينة/قرية/قلعة compounds
        for known_prefix in ("جزير", "قلع", "مدين", "قري", "بلد", "محافظ", "منطق", "ساح", "جامع", "مسجد", "متحف", "فندق", "مطعم"):
            if rem.startswith(known_prefix) and len(rem) >= 4:
                return rem

    return norm


def strip_levantine_proclitics(text: str) -> str:
    """Apply safe Syrian Levantine proclitic stripping across all tokens in text."""
    if not text:
        return ""
    raw_tokens = [tok for tok in _TOKEN_SPLIT_RE.split(text) if tok]
    stripped = [strip_proclitic_token(tok) for tok in raw_tokens]
    return " ".join(stripped)


def expand_syrian_dialect(text: str, normalize_output: bool = False) -> str:
    """Expand Syrian regional dialect nicknames, proclitics, and tourism code-switching.

    Examples:
      - 'الشام' / 'عالشام' -> includes 'دمشق'
      - 'الشهباء' / 'عالشهبا' -> includes 'حلب'
      - 'عأرواد' -> includes 'جزيرة أرواد طرطوس'
      - 'بيت عربي' / 'أوتيل' -> includes 'إقامة فندق'
      - 'سرفيس' / 'سرافيس' -> includes 'مواصلات نقل'
      - 'هايكنغ' -> includes 'مشي جبلي'
      - 'لبيك' / 'للبيك' -> includes 'شكاوى السياحة 011137'
    """
    if not text:
        return ""

    # Clean diacritics & digits while preserving readable Arabic letters first
    cleaned = _TASHKEEL_TATWEEL_RE.sub("", text).translate(_DIGIT_TRANS)
    cleaned_norm = normalize_arabic(cleaned)

    additions: List[str] = []

    # 1. Phrase-level expansions
    for phrase, expansion in SYRIAN_PHRASE_EXPANSIONS:
        phrase_norm = normalize_arabic(phrase)
        if re.search(r"(?:^|\W)" + re.escape(phrase_norm) + r"(?:$|\W)", cleaned_norm):
            additions.append(expansion)

    # 2. Token-level proclitic stripping + token synonym expansion
    raw_tokens = [tok for tok in _TOKEN_SPLIT_RE.split(cleaned) if tok]
    stripped_tokens: List[str] = []
    for tok in raw_tokens:
        norm_tok = normalize_arabic(tok)
        # Arabizi 5-layer recall expansion (e.g. 2ahwet el nawfara -> قهوة مقهى النوفرة)
        if any(c.isascii() and c.isalpha() for c in norm_tok):
            az = normalize_arabizi_token(norm_tok)
            if az != norm_tok:
                additions.append(az)
        # Check raw normalized token first (e.g. عارواد)
        if norm_tok == "عارواد":
            stripped_tokens.append("ارواد")
            additions.append("جزيرة أرواد طرطوس")
            continue

        st = strip_proclitic_token(norm_tok)
        stripped_tokens.append(st)

        # Look up both original normalized token and proclitic-stripped token
        for candidate in (norm_tok, st):
            if candidate in SYRIAN_TOKEN_EXPANSIONS:
                additions.append(SYRIAN_TOKEN_EXPANSIONS[candidate])
            elif candidate.startswith("ال") and candidate[2:] in SYRIAN_TOKEN_EXPANSIONS:
                additions.append(SYRIAN_TOKEN_EXPANSIONS[candidate[2:]])

    combined_parts = [cleaned.strip()]
    stripped_joined = " ".join(stripped_tokens)
    if stripped_joined and stripped_joined != cleaned_norm:
        combined_parts.append(stripped_joined)
    for add in additions:
        if add not in combined_parts:
            combined_parts.append(add)

    result = _WHITESPACE_RE.sub(" ", " ".join(combined_parts)).strip()
    if normalize_output:
        return normalize_arabic(result)
    return result


def normalize_for_fts(text: str, expand_dialect: bool = True) -> str:
    """Produce canonical FTS5 text with normalized orthography, proclitic stems, and soft ة/ه variants."""
    if not text:
        return ""
    base = expand_syrian_dialect(text, normalize_output=True) if expand_dialect else normalize_arabic(text)
    tokens = [tok for tok in _TOKEN_SPLIT_RE.split(base) if tok]
    out_tokens: List[str] = []
    seen: Set[str] = set()
    for tok in tokens:
        st = strip_proclitic_token(tok)
        variants = [tok, st]
        # Add definite-article-stripped stem for flexible matching (e.g. البطرش <-> بطرش, النواعير <-> نواعير)
        for v in list(variants):
            if v.startswith("ال") and len(v) >= 4:
                variants.append(v[2:])
            # Emit Teh Marbuta -> Heh soft variant so حماه matches حماة and بوظه matches بوظة
            if "ة" in v:
                variants.append(v.replace("ة", "ه"))
        for v in variants:
            if v and v not in seen:
                seen.add(v)
                out_tokens.append(v)
    return " ".join(out_tokens)


def normalize_query(query: str) -> Dict[str, Any]:
    """Full structured normalization pipeline for a user search query."""
    raw = query or ""
    normalized = normalize_arabic(raw)
    proclitic_stripped = strip_levantine_proclitics(normalized)
    expanded = expand_syrian_dialect(raw, normalize_output=False)
    expanded_norm = normalize_arabic(expanded)

    raw_fts_tokens = [tok for tok in _TOKEN_SPLIT_RE.split(expanded_norm) if tok]
    content_tokens: List[str] = []
    seen: Set[str] = set()
    for tok in raw_fts_tokens:
        st = strip_proclitic_token(tok)
        for candidate in (st, tok):
            bare = candidate[2:] if (candidate.startswith("ال") and len(candidate) >= 5) else candidate
            if (
                len(candidate) >= 2
                and candidate not in ARABIC_STOPWORDS
                and bare not in ARABIC_STOPWORDS
                and candidate not in seen
            ):
                seen.add(candidate)
                content_tokens.append(candidate)

    return {
        "raw": raw,
        "normalized": normalized,
        "proclitic_stripped": proclitic_stripped,
        "expanded": expanded,
        "expanded_normalized": expanded_norm,
        "fts_tokens": content_tokens,
    }
