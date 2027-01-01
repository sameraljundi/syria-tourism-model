"""Deterministic Syrian tourism lexicons for intent, entity, food, faith, and slot extraction."""

from __future__ import annotations

import re
from typing import Dict, List, Set, Tuple

# 1. Canonical 14 governorate multi-word & single-token aliases (normalized Alef/Ya)
MULTIWORD_GOVERNORATE_ALIASES: List[Tuple[str, str]] = [
    ("بصري الشام", "daraa"),
    ("ريف دمشق", "rif_dimashq"),
    ("دير الزور", "deir_ez_zor"),
    ("عدير الزور", "deir_ez_zor"),
    ("جبل العرب", "as_suwayda"),
    ("جبل حوران", "as_suwayda"),
    ("سهل حوران", "daraa"),
    ("القرى الاثرية", "idlib"),
    ("المدن المنسية", "idlib"),
    ("وادي النصاري", "homs"),
    ("وادي النضارة", "homs"),
    ("وادي النضاري", "homs"),  # a common mix of the two names
    ("مشتي الحلو", "tartus"),
    ("قلعة الحصن", "homs"),
    ("قلعة صلاح الدين", "latakia"),
    ("الجامع الاموي", "damascus"),
    ("جامع الاموي", "damascus"),
    ("المسجد الاموي", "damascus"),
    ("سوق الحميدية", "damascus"),
    ("قصر العظم", "damascus"),
    ("بوظة بكداش", "damascus"),
    ("دير مار موسي", "rif_dimashq"),
    ("معرة صيدنايا", "rif_dimashq"),
    ("جديدة عرطوز", "rif_dimashq"),
    ("جديدة الوادي", "rif_dimashq"),
    ("جديدة يابوس", "rif_dimashq"),
    ("حلبية وزلبية", "deir_ez_zor"),
    ("قلعة حلب", "aleppo"),
    ("قلعة سمعان", "aleppo"),
    ("نواعير حماة", "hama"),
    ("نواعير حماه", "hama"),
    ("جزيرة ارواد", "tartus"),
    ("قلعة المرقب", "tartus"),
    ("دورا اوروبوس", "deir_ez_zor"),
    ("تل موزان", "al_hasakah"),
    ("تل حلف", "al_hasakah"),
    ("rif dimashq", "rif_dimashq"),
    ("rural damascus", "rif_dimashq"),
    ("damascus countryside", "rif_dimashq"),
    ("deir ez-zor", "deir_ez_zor"),
    ("deir ezzor", "deir_ez_zor"),
    ("der ezzor", "deir_ez_zor"),
    ("dayr az zawr", "deir_ez_zor"),
    ("as-suwayda", "as_suwayda"),
    ("al-hasakah", "al_hasakah"),
    ("krak des chevaliers", "homs"),
    ("umayyad mosque", "damascus"),
]

# Names of a whole governorate or its city. The other words of the table below are towns, quarters and sights
GOVERNORATE_NICKNAMES = frozenset({
    "شام", "شهباء", "damas", "damaskus", "damasco", "damaszek", "damaszku", "alepo", "lattaquie", "şam", "dimashq", "alep", "halep", "halab", "7alab", "7oms", "humus", "7ama", "حماه", "لاذقيه", "lazkiye",
    "tartous", "sweida", "deir",
})
TOKEN_GOVERNORATE_ALIASES: Dict[str, str] = {
    # Damascus
    "دمشق": "damascus", "الشام": "damascus", "شام": "damascus", "damascus": "damascus",
    "damas": "damascus", "damaskus": "damascus", "damasco": "damascus", "damaszek": "damascus", "damaszku": "damascus", "şam": "damascus", "قاسيون": "damascus", "الميدان": "damascus",
    "الحميدية": "damascus", "حميدية": "damascus",
    # Rif Dimashq
    "معلولا": "rif_dimashq", "معلوله": "rif_dimashq", "maaloula": "rif_dimashq",
    "صيدنايا": "rif_dimashq", "saidnaya": "rif_dimashq", "بلودان": "rif_dimashq",
    "bloudan": "rif_dimashq", "الزبداني": "rif_dimashq", "زبداني": "rif_dimashq",
    "النبك": "rif_dimashq", "قلمون": "rif_dimashq", "القلمون": "rif_dimashq",
    "يبرود": "rif_dimashq",
    # Aleppo
    "حلب": "aleppo", "الشهباء": "aleppo", "الشهبا": "aleppo", "شهباء": "aleppo",
    "حلبية": "aleppo", "حلبي": "aleppo",
    "aleppo": "aleppo", "alep": "aleppo", "alepo": "aleppo", "halep": "aleppo", "عفرين": "aleppo",
    "7alab": "aleppo", "halab": "aleppo", "3afrin": "aleppo",
    "ma3lula": "rif_dimashq", "7oms": "homs", "7ama": "hama", "dimashq": "damascus",
    # Homs
    "حمص": "homs", "homs": "homs", "humus": "homs", "تدمر": "homs", "palmyra": "homs",
    "palmyre": "homs", "palmira": "homs", "الحصن": "homs", "مرمريتا": "homs",
    # Hama
    "حماة": "hama", "حماه": "hama", "hama": "hama", "افاميا": "hama", "apamea": "hama",
    "مصياف": "hama", "masyaf": "hama", "شيزر": "hama", "السلمية": "hama", "سلمية": "hama",
    "النواعير": "hama", "نواعير": "hama",
    # Latakia
    "اللاذقية": "latakia", "لاذقية": "latakia", "لاذقيه": "latakia", "latakia": "latakia", "lattakia": "latakia",
    "lazkiye": "latakia", "lattaquie": "latakia", "ladhiqiyah": "latakia", "ladhiqiya": "latakia", "اوغاريت": "latakia", "ugarit": "latakia", "كسب": "latakia",
    "kassab": "latakia", "صلنفة": "latakia", "صلنفه": "latakia", "slenfeh": "latakia",
    "مشقيتا": "latakia", "جبلة": "latakia", "الحفة": "latakia",
    # Tartus
    "طرطوس": "tartus", "tartus": "tartus", "tartous": "tartus", "ارواد": "tartus",
    "arwad": "tartus", "arouad": "tartus", "عمريت": "tartus", "amrit": "tartus",
    "بانياس": "tartus", "صافيتا": "tartus", "safita": "tartus", "دريكيش": "tartus",
    "المرقب": "tartus", "الكفرون": "tartus", "كفرون": "tartus",
    # Idlib
    "ادلب": "idlib", "idlib": "idlib", "edlib": "idlib", "ايبلا": "idlib", "ebla": "idlib",
    "سرجيلا": "idlib", "البارة": "idlib", "معرة": "idlib",
    # Daraa
    "درعا": "daraa", "daraa": "daraa", "بصري": "daraa", "bosra": "daraa",
    "حوران": "daraa", "شهاب": "daraa",
    # As-Suwayda
    "السويداء": "as_suwayda", "سويداء": "as_suwayda", "suwayda": "as_suwayda",
    "sweida": "as_suwayda", "soueida": "as_suwayda", "soueidah": "as_suwayda", "souaida": "as_suwayda", "swayda": "as_suwayda", "شهبا": "as_suwayda", "قنوات": "as_suwayda",
    "صلخد": "as_suwayda", "salkhad": "as_suwayda",
    # Quneitra
    "القنيطرة": "quneitra", "قنيطرة": "quneitra", "quneitra": "quneitra",
    "kuneitra": "quneitra", "kuneitrah": "quneitra", "kunaitra": "quneitra", "qunaytirah": "quneitra", "qunaytra": "quneitra",
    "الجولان": "quneitra", "جولان": "quneitra", "golan": "quneitra",
    # Deir ez-Zor
    "دير الزور": "deir_ez_zor", "ماري": "deir_ez_zor", "البوكمال": "deir_ez_zor",
    "deir": "deir_ez_zor",
    # Raqqa
    "الرقة": "raqqa", "رقة": "raqqa", "raqqa": "raqqa", "raqqah": "raqqa", "rakka": "raqqa", "rakkah": "raqqa", "الرافقة": "raqqa",
    "جعبر": "raqqa", "الرصافة": "raqqa", "الطبقة": "raqqa",
    # Al-Hasakah
    "الحسكة": "al_hasakah", "حسكة": "al_hasakah", "hasakah": "al_hasakah",
    "hassakeh": "al_hasakah", "hassake": "al_hasakah", "hassaka": "al_hasakah", "hassakah": "al_hasakah", "hasake": "al_hasakah",
    "القامشلي": "al_hasakah", "قامشلي": "al_hasakah", "qamishli": "al_hasakah",
    "اوركيش": "al_hasakah",
}

# 2. Known neighborhoods / districts mapped to (canonical_neighborhood_id, governorate_id)
NEIGHBORHOOD_MAP: List[Tuple[str, str, str]] = [
    ("البرامكة", "baramkeh", "damascus"),
    ("برامكة", "baramkeh", "damascus"),
    ("المزة", "mezzeh", "damascus"),
    ("مزة فيلات", "mezzeh", "damascus"),
    ("مزة جبل", "mezzeh", "damascus"),
    ("مزة اوتوستراد", "mezzeh", "damascus"),
    ("باب توما", "bab_touma", "damascus"),
    ("باب شرقي", "bab_sharqi", "damascus"),
    ("القيمرية", "qaymariyah", "damascus"),
    ("ساروجة", "sarouja", "damascus"),
    ("الشعلان", "shaalan", "damascus"),
    ("شعلان", "shaalan", "damascus"),
    ("ابو رمانة", "abu_rummaneh", "damascus"),
    ("المالكي", "malki", "damascus"),
    ("الجزماتية", "jazmatiyeh", "damascus"),
    ("الربوة", "rabweh", "damascus"),
    ("جوبر", "jobar", "damascus"),
    ("العزيزية", "aziziyah", "aleppo"),
    ("الموكامبو", "mokambo", "aleppo"),
    ("موكامبو", "mokambo", "aleppo"),
    ("شارع الاكسبريس", "express_street", "aleppo"),
    ("الجميلية", "jamilieh", "aleppo"),
    ("جميلية", "jamilieh", "aleppo"),
    ("الجديدة", "al_jdeideh", "aleppo"),
    ("الحمدانية", "hamdaniyah", "aleppo"),
    ("السبيل", "sabil", "aleppo"),
    ("السوق الطويل", "long_souq_hama", "hama"),
    ("الحاضر", "al_hader_hama", "hama"),
    ("باب السباع", "bab_al_sibaa", "homs"),
    ("شارع الحمرا", "hamra_homs", "homs"),
    ("الكورنيش الغربي", "west_corniche_latakia", "latakia"),
    ("مشروع صليبة", "sulaibeh_latakia", "latakia"),
    ("الزراعة", "ziraa_latakia", "latakia"),
]

# 3. Canonical Syrian food & cuisine lexicon (maps keyword -> food_category)
FOOD_CATEGORY_MAP: Dict[str, str] = {
    "شاورما": "shawarma",
    "shawarma": "shawarma",
    "فلافل": "falafel",
    "falafel": "falafel",
    "كبة": "kibbeh",
    "كبه": "kibbeh",
    "kibbeh": "kibbeh",
    "كباب": "kebab",
    "kebab": "kebab",
    "مشاوي": "grilled_meat",
    "مشويات": "grilled_meat",
    "سمك": "seafood",
    "بحريات": "seafood",
    "بحرية": "seafood",
    "seafood": "seafood",
    "صيادية": "seafood",
    "فتة": "fatteh_hummus",
    "فته": "fatteh_hummus",
    "فول": "fatteh_hummus",
    "حمص": "fatteh_hummus",  # matched carefully via dining context
    "مسبحة": "fatteh_hummus",
    "فطور": "breakfast",
    "breakfast": "breakfast",
    "مامونية": "breakfast",
    "بروستد": "broasted",
    "broasted": "broasted",
    "ساندويش": "sandwiches",
    "سندويش": "sandwiches",
    "بيتزا": "pizza",
    "pizza": "pizza",
    "حلويات": "sweets",
    "حلو": "sweets",
    "بقلاوة": "sweets",
    "شعيبيات": "sweets",
    "حلاوة الجبن": "sweets",
    "sweets": "sweets",
    "بوظة": "ice_cream",
    "بوظه": "ice_cream",
    "بكداش": "ice_cream",
    "بطرش": "traditional_syrian",
    "باطرش": "traditional_syrian",
    "محمرة": "traditional_syrian",
    "شاكرية": "traditional_syrian",
    "حراق": "traditional_syrian",
    "يبرق": "traditional_syrian",
    "منسف": "traditional_syrian",
    "مليحي": "traditional_syrian",
    "ثريد": "traditional_syrian",
    "عصير": "juices",
    "عصائر": "juices",
}

# 4. Intent trigger lexicons (normalized forms)
DINING_TERMS: Set[str] = {
    "مطعم", "مطاعم", "اكل", "ماكولات", "غداء", "غدا", "عشاء", "عشا", "فطور", "افطار", "سحور", "iftar", "suhoor", "suhur",
    "شاورما", "فلافل", "مشاوي", "مشويات", "كباب", "كبة", "بروستد", "سمك",
    "بحريات", "ساندويش", "سندويش", "حلويات", "بوظة", "بوظه", "فتة", "فول",
    "مسبحة", "restaurant", "restaurants", "dining", "eat", "food", "shawarma",
    "falafel", "kebab", "restoran",
    "باكل", "آكل", "ناكل", "بناكل", "مناكل", "نتغدى", "اتغدى", "نتعشى", "اتعشى",
}

# Eating in any person and tense ("بتغدى", "منتعشى", "بياكلو"), and the nouns behind a preposition ("بمطعم", "للغدا")
EATING_RE = re.compile(
    r"(?<!\S)(?:"
    r"(?:ب|من?|عم|رح|ح|ل)?[اتني]?(?:اكل|تغد[يا]?|تعش[يا]?)(?:و|وا|ي)?"
    r"|(?:ب|من?|عم|رح|ح|ل)?[اتني](?:فطر|تروق|تسحر)(?:و|وا|ي)?|ب(?:فطر|تروق)"
    r"|(?:ب|ل|ع|لل|بال|عال)(?:مطعم|مطاعم|اكل|غدا|غداء|عشا|فطور|سحور|ترويقه?)"
    r"|جوعان(?:ه|ة|ين)?|جعنا|lunch|dinner|breakfast|brunch|supper|meals?|hungry"
    r")(?!\S)"
)

SPECIALTY_COFFEE_TERMS: Tuple[str, ...] = (
    "قهوة مختصة", "مختصة", "مختصه", "محمصة", "محمصه", "محامص", "اسبريسو",
    "إسبريسو", "فلات وايت", "في 60", "v60", "pour over", "specialty coffee",
    "roastery", "roasteries", "third wave", "barista", "مقطرة", "مقاهي هادئة",
    "للعمل", "لابتوب", "مقهى عمل",
)

EVENING_CAFE_TERMS: Tuple[str, ...] = (
    "مقهى", "مقاهي", "كافيه", "كافيهات", "قهوة", "قهوه", "قعدة مسائية", "قعدة", "سهر", "سهرة",
    "مسائية", "مسائي", "ارجيلة", "أرجيلة", "نرجيلة", "اركيلة", "حكواتي",
    "طاولة", "كورنيش", "night", "nightlife", "evening", "cafe", "cafes", "coffee", "shisha",
    "hookah", "hakawati", "sunset", "غروب",
)

# "وين منسهر بحمص؟"
NIGHT_OUT_RE = re.compile(r"(?<!\S)(?:(?:ب|من?|عم|رح|ح|ل)?[اتني]سهر(?:و|وا|ي)?|ال?سهر)(?!\S)")

COMPLAINT_TERMS: Tuple[str, ...] = (
    "شكوى", "شكوي", "شكاوي", "لبيك", "labbaik", "011137", "119", "فاتورة",
    "غلاء", "مبالغ", "استغلال", "مخالفة", "مصاري زيادة", "زاد عليي", "ما طلبت",
    "لم اطلب", "overcharg", "complaint", "bill audit", "receipt", "şikayet",
)

OFFICIAL_CONTACT_TERMS: Tuple[str, ...] = (
    "طوارئ", "شرطة", "نجدة", "النجدة", "اسعاف", "اطفاء", "مرور", "امن الطرق", "112",
    "110", "113", "115", "هوتلاين", "ارقام رسمية", "emergency",
    "police", "ambulance", "fire brigade", "hotline",
)

MEDICAL_WELLNESS_TERMS: Tuple[str, ...] = (
    "سياحة علاجية", "علاجية", "زراعة اسنان", "تبييض اسنان", "اسنان", "تقويم",
    "ليزك", "عيون", "تجميل", "فحص شامل", "مشفى", "مستشفى", "عيادة", "طبيب",
    "دكتور", "استشفاء", "ينابيع كبريتية", "حمامات معدنية", "مياه معدنية",
    "حمامات شعبية", "سبا", "حمام تركي",
    "علاج", "medical tourism", "dental", "ophthalmology", "lasik", "clinic",
    "hospital", "thermal", "wellness", "spa",
)

STAY_TERMS: Tuple[str, ...] = (
    "فندق", "فنادق", "اوتيل", "اوتيلات", "بيت عربي", "بيوت عربية", "بيت ضيافة",
    "اقامة", "حجز", "مبيت", "منتجع", "resort", "شاليه", "بنسيون", "مزرعة", "بوكينغ", "اهلين",
    "ahleen", "syriabooking", "halasyria", "hotel", "hotels", "guesthouse",
    "stay", "accommodation", "boutique", "airbnb", "otel",
)

CITY_COMMUTE_TERMS: Tuple[str, ...] = (
    "سرفيس", "سرافيس", "ميكروباص", "ميكرو", "باص داخلي", "نقل داخلي",
    "كراج", "موقف", "تكسي", "تاكسي", "يلا غو", "yallago", "zakinn",
    "مواصلات", "commute", "taxi", "microbus", "servis", "bus line", "how do i get from",
)

INTERCITY_TRANSIT_TERMS: Tuple[str, ...] = (
    "بولمان", "حافلات", "سفر بين المحافظات", "معبر", "معابر", "مطار",
    "مطارات", "حدود", "pullman", "border", "crossing", "airport", "intercity",
)

TRIP_PLANNING_TERMS: Tuple[str, ...] = (
    "برنامج", "خطة رحلة", "خطط", "جدول رحلة", "يومين", "تلات ايام", "ثلاث ايام",
    "اربع ايام", "خمس ايام", "اسبوع", "itinerary", "trip plan", "plan a",
    "plan my", "days in", "day trip",
)

OUTDOOR_TERMS: Tuple[str, ...] = (
    "هايكنغ", "هايكنج", "مشي جبلي", "مسير", "مسار", "مسارات", "تخييم",
    "مخيم", "كامبنغ", "نجوم", "خيل", "فروسية", "اسطبل", "محمية", "غابات",
    "شلال", "شلالات", "نهر", "بحيرة", "جبل", "شاطئ", "مبادرة", "تطوع بيئي",
    "جري", "ركض", "ماراثون", "رياضة", "سباحة", "دراجات", "رصد نجوم",
    "hiking", "trekking", "camping", "stargazing", "horseback", "beach",
    "mountain", "trail", "eco", "running", "cycling", "sports",
)

CULTURAL_EVENT_TERMS: Tuple[str, ...] = (
    "حفلة موسيقية", "موسيقى", "موسيقي", "قدود", "موشحات", "طرب", "عود",
    "دار الاوبرا", "اوبرا", "أوبرا", "مسرح", "مسرحية", "سينما", "فيلم",
    "معرض فن", "معرض كتاب", "مهرجان", "ندوة", "صالون ادبي", "امسية موسيقية",
    "concert", "opera", "music", "theater", "theatre", "cinema", "festival",
    "gallery", "art exhibition", "book fair", "qudud", "oud",
)

# Pluralistic religious & faith heritage lexicons
FAITH_TERMS: Dict[str, Tuple[str, ...]] = {
    "islamic": (
        "جامع", "مسجد", "جوامع", "مساجد", "مقام", "ضريح", "تكية", "تكيه",
        "صوفي", "صوفية", "اسلامي", "إسلامي", "اسلامية", "mosque", "islamic", "sufi",
    ),
    "christian": (
        "كنيسة", "كنيسه", "كنائس", "دير", "اديرة", "أديرة", "مسيحي", "مسيحية",
        "مسيحيين", "حج مسيحي", "ارامي", "آرامي", "مار تقلا", "مار موسي", "صيدنايا",
        "معلولا", "church", "monastery", "christian", "pilgrimage", "aramaic",
    ),
    "jewish": (
        "كنيس", "كنس", "يهودي", "يهودية", "يهود", "حارة اليهود", "مقبرة يهودية",
        " synag", "synagogue", "jewish", "judaism", "جوبر",
    ),
    "druze_other": (
        "درزي", "درزية", "الموحدين", "سرياني", "اشوري", "ارمني", "ايزيدي",
        "تنوع ديني", "تراث ديني", "druze", "syriac", "armenian", "yazidi", "assyrian",
    ),
}

# Foreign out-of-scope destinations (only triggers when NO Syrian anchor exists)
FOREIGN_OUT_OF_SCOPE: Set[str] = {
    "باريس", "فرنسا", "لوفر", "ايفل", "اسطنبول", "انقرة", "انطاليا", "طرابزون",
    "تركيا", "طوكيو", "اليابان", "روما", "ايطاليا", "دبي", "ابوظبي", "الامارات",
    "لندن", "بريطانيا", "برلين", "المانيا", "مدريد", "برشلونة", "اسبانيا",
    "بانكوك", "تايلاند", "بالي", "نيويورك", "بيروت", "عمان الاردن",
    "paris", "france", "eiffel", "louvre", "istanbul", "ankara", "antalya",
    "turkey", "tokyo", "japan", "rome", "italy", "dubai", "london", "berlin",
    "madrid", "barcelona", "bangkok", "bali", "new york",
}

# Countries and cities on the other side of Syria's land borders, for questions about the way there
NEIGHBOUR_COUNTRIES: Dict[str, str] = {
    "لبنان": "lebanon", "بيروت": "lebanon", "طرابلس": "lebanon", "lebanon": "lebanon", "beirut": "lebanon", "tripoli": "lebanon",
    "الاردن": "jordan", "اردن": "jordan", "عمان": "jordan", "اربد": "jordan", "jordan": "jordan", "amman": "jordan", "irbid": "jordan",
    "العراق": "iraq", "عراق": "iraq", "بغداد": "iraq", "اربيل": "iraq", "iraq": "iraq", "baghdad": "iraq", "erbil": "iraq",
    "تركيا": "turkey", "اسطنبول": "turkey", "انطاكيا": "turkey", "عنتاب": "turkey",
    "turkey": "turkey", "turkiye": "turkey", "istanbul": "turkey", "antakya": "turkey", "gaziantep": "turkey",
}

# Where many travelers set out from. Only for "how to get to Syria from Germany"
FAR_COUNTRIES: Set[str] = FOREIGN_OUT_OF_SCOPE | {
    "السعودية", "الرياض", "جدة", "الكويت", "قطر", "الدوحة", "البحرين", "مصر", "القاهرة", "ايران", "طهران", "اوروبا", "هولندا", "السويد", "النمسا", "فيينا", "سويسرا", "بلجيكا", "الدنمارك", "النرويج", "اليونان",
    "قبرص", "روسيا", "موسكو", "كندا", "امريكا", "اميركا", "استراليا", "الجزائر", "تونس", "المغرب", "ليبيا",
    "saudi arabia", "riyadh", "jeddah", "kuwait", "qatar", "doha", "bahrain", "uae", "abu dhabi", "emirates", "egypt", "cairo", "iran", "tehran", "europe", "germany", "uk", "england", "britain", "ireland", "spain", "netherlands",
    "holland", "amsterdam", "sweden", "stockholm", "austria", "vienna", "switzerland", "belgium", "brussels", "denmark", "norway", "greece", "cyprus", "russia", "moscow", "canada", "usa", "america", "australia", "india",
}

# Persona trait cues detected implicitly from a single message
PERSONA_CUES: Dict[str, Tuple[str, ...]] = {
    "family_kids": ("عائلة", "عائلي", "عائلية", "عائلتي", "العيلة", "اطفال", "أطفال", "اولاد", "أولاد",
                    "الولاد", "ولادي", "ولادنا", "family", "kids", "children"),
    "smoke_free_required": ("بدون ارجيلة", "بلا ارجيلة", "بدون تدخين", "بلا تدخين", "غير مدخنين", "smoke free", "smoke-free", "no shisha"),
    "accessible": ("كبار السن", "كرسي متحرك", "ذوي الاحتياجات", "مسنين", "accessible", "wheelchair", "senior"),
    "vegetarian_friendly": ("نباتي", "نباتية", "بدون لحم", "vegetarian", "vegan"),
    "solar_24h": ("طاقة شمسية", "كهرباء 24", "كهربا 24", "solar", "24h power"),
    "cash_on_arrival": ("دفع عند الوصول", "نقدا", "كاش", "pay on arrival", "cash"),
}

BUDGET_CUES: Dict[str, Tuple[str, ...]] = {
    "shoestring": ("ارخص شي", "بلاش", "مجاني", "مجانية", "shoestring", "cheapest", "free"),
    "budget": ("رخيص", "رخيصة", "اقتصادي", "اقتصادية", "ميزانية محدودة", "شعبي", "budget", "cheap", "affordable"),
    "boutique_luxury": ("فاخر", "فخم", "بوتيك", "5 نجوم", "luxury", "boutique", "5-star"),
}

SETTING_CUES: Dict[str, Tuple[str, ...]] = {
    "coastal_islands": ("ساحل", "بحر", "شاطئ", "جزيرة", "ارواد", "طرطوس", "اللاذقية", "coast", "coastal", "beach", "island"),
    "mountains_highlands": ("جبل", "جبال", "مصيف", "مصايف", "صلنفة", "بلودان", "الزبداني", "كسب", "مشتى الحلو", "الكفرون", "صافيتا", "مشقيتا", "mountain", "highland"),
    "countryside_villages": ("ريف", "قرية", "قرى", "ضيعة", "countryside", "village", "rural"),
    "desert_badia": ("بادية", "صحراء", "تدمر", "desert", "badia"),
    "cities_urban": ("مدينة", "مركز المدينة", "اسواق", "city", "urban"),
}

# Named-venue extraction triggers (Arabic)
NAMED_VENUE_HEADS: Tuple[str, ...] = (
    "مطعم", "مقهى", "كافيه", "قهوة", "قهوه", "فندق", "اوتيل", "نزل", "بيتزا",
    "قلعة", "قصر", "جامع", "مسجد", "دير", "كنيسة", "كنيس", "متحف", "شلال",
    "شلالات", "جزيرة", "معبد", "مسرح", "ضريح", "حمام", "خان", "سوق", "كراج",
    "تكية", "بيمارستان", "برج", "نبع", "تل",
)

# Kinds of places that a traveler asks for behind "at", "for" or "and": "انصحني بفندق", "دلني عقلعة"
PLACE_NOUNS: Set[str] = {
    *NAMED_VENUE_HEADS, "شاليه", "منتجع", "بنسيون", "مزرعة", "مول", "حديقة", "بحيرة", "نهر", "جبل", "شاطئ", "محمية", "مسار", "مخيم", "سينما", "اوبرا",
}

# "شو أحسن متاحف حلب؟" asks for a kind of place, "المتحف الحربي" for one of them
PLACE_KINDS: Set[str] = PLACE_NOUNS | set(
    """فنادق اوتيلات شاليهات منتجعات مطاعم مقاهي كافيهات متاحف حمامات كنائس كنايس جوامع مساجد اديرة قلاع قصور خانات اسواق مسارح حدائق حدايق معابد
    اضرحة ابراج شواطئ بحيرات انهار جبال محميات مسارات مخيمات مولات بيمارستانات تكايا hotel hotels resort resorts restaurant restaurants cafe cafes
    museum museums hammam hammams church churches mosque mosques monastery monasteries castle castles citadel citadels palace palaces khan khans
    souq souqs market markets theater theaters theatre theatres park parks temple temples beach beaches""".split()
)

# What a place is like, which is no part of its name: "في فندق منيح بحلب؟"
_LIKE_WHAT = "منيح كويس رخيص غالي فخم مريح بسيط نضيف نظيف راقي مرتب هادي هادئ مضمون معتبر رايق واسع تاني قريب حلو لطيف محترم عائلي اقتصادي عصري حديث مودرن فاخر"
PLACE_ADJECTIVES: Set[str] = {word + end for word in _LIKE_WHAT.split() for end in ("", "ة", "ه")}

# Generic / superlative / question words excluded from `subject_tokens`
# What a traveler asks about a place: "قلعة نجم مفتوحة؟"
OPEN_OR_CLOSED: Set[str] = {
    f"{state}{end}" for state in ("مفتوح", "مغلق", "مسكر", "مقفل", "فاتح", "شغال", "امن") for end in ("", "ة", "ه", "ين")
}

# "Al-Kiswah" is no reason to show the stadium of Al-Hasakah
LATIN_ARTICLES = frozenset({"al", "el", "ash", "ad", "ar", "az", "ez"})

GENERIC_SUBJECT_STOPWORDS: Set[str] = {
    *OPEN_OR_CLOSED, *LATIN_ARTICLES,
    "في", "من", "الي", "علي", "عن", "مع", "هل", "ما", "ماذا", "اين", "متي", "كيف",
    "كم", "اي", "شو", "وين", "لوين", "ليش", "قديش", "اديش", "كيفو", "كيفها", "بدي", "بدنا", "بدك", "اريد",
    "عطيني", "اعطني", "انطيني", "احسن", "افضل", "احلي", "اهم", "ابرز", "اشهر",
    "مشهور", "مشهورة", "قريب", "قريبة", "جيد", "ممتاز", "خمس", "ثلاث", "تلات",
    "اربع", "عشر", "واحد", "واحدة", "شي", "مكان", "اماكن", "صاير", "موجود", "موجودة",
    "حي", "حارة", "حاره", "شارع", "منطقة", "منطقه", "تقع", "يقع", "بمحافظة", "محافظة", "مدينة", "ريف", "سوريا", "السورية", "بسوريا",
    "السوري", "سوري", "سورية", "روح", "اروح", "اطلع", "بتنصح", "تنصحني", "تخبرني",
    "اسم", "اسماء", "معالم", "سياحة", "سياحي", "سياحية", "زيارة",
    "معلومات", "معلومه", "معلومة", "نبذة", "نبذه", "تفاصيل", "اخبرني", "أخبرني", "حدثني", "احكيلي", "بتعرف", "تعرف", "بتعرفو",
    # Filler verbs, time words and adjectives that never name what the traveler is looking for
    "اعمل", "نعمل", "بقدر", "اقدر", "فيني", "فينا", "عندي", "عندنا", "معي", "معنا", "اذا", "لازم",
    "ازور", "بزور", "نزور", "شوف", "اشوف", "بشوف", "نشوف", "هلق", "اليوم", "بكرا", "بكره",
    "نهار", "يوم", "يومين", "ايام", "نص", "ساعتين", "ساعات", "خلال", "اسبوع", "اسبوعين",
    "تلاتة", "تلاته", "ثلاثة", "ثلاثه", "اربعة", "اربعه", "خمسة", "خمسه",
    "حلو", "حلوة", "حلوه", "حلوين", "جميل", "جميلة", "جميله",
    "the", "is", "are", "in", "of", "to", "for", "and", "or", "a", "an", "best",
    "top", "good", "where", "what", "how", "find", "me", "give", "syria", "syrian",
    "i", "we", "my", "our", "should", "can", "could", "do", "does", "there", "see", "visit",
    "go", "want", "tell", "show", "one", "two", "three", "four", "five", "half",
    "day", "days", "hour", "hours", "week", "weekend", "time", "first", "spend", "things", "thing", "something", "place", "places",
    "attraction", "attractions", "sight", "sights", "sightseeing", "highlights", "worth", "seeing", "visiting", "going", "exploring",
    "explore", "discover", "recommend", "recommended", "suggest", "suggestions", "must", "nice", "interesting", "beautiful", "famous",
    "popular", "main", "most", "tourist", "tourists", "tourism", "traveler", "about", "know", "would", "like", "love", "have", "am",
    "be", "you", "your", "us", "if", "any", "some", "this", "that", "im", "ill", "whats", "which", "why", "when", "will",
    "today", "now", "open", "closed", "still", "currently", "it", "at", "on", "with", "from",
}

# What travelers say they want to do, in any person and tense: "بنروح", "منشوف", "بتنصحوني", "تزوروا". Never a subject.
FILLER_VERB_RE = re.compile(
    r"(?:ب?[انتي]?|من|عم[انتي]?)(?:روح|شوف|زور|عمل|قدر|نصح|قترح|كفي|عرف|قضي|تفرج|دل|دور|لاقي)(?:و|وا|ي|ني|وني|ولي|لي|نا|ونا|ك|كن|كم|ه|ها)?"
)
