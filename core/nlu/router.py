"""Deterministic Intent Router, Entity-Type Classifier & Slot Extractor (`core.nlu`).

Core invariant:
- Locations (`governorate_ids`, `neighborhoods`) are extracted as HARD spatial filters
  and excluded from `subject_tokens`.
- Category / cuisine / activity queries (`مطاعم شاورما في حلب`) are tagged
  `CATEGORY_QUERY` with `named_entity_candidate=None` — NEVER treated as a venue name.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Dict, List, Optional, Set, Tuple

from core.governorates import GOVERNORATE_NAMES
from core.ingress.pipeline import process_ingress
from core.ingress.schemas import NormalizedTurn
from core.safety import detect_emergency, is_reference_only, mentions_food_allergy, tells_what_happened
from core.nlu.hours_and_prices import asks_what_is_not_on_record
from core.nlu.lexicons import (
    BUDGET_CUES,
    CITY_COMMUTE_TERMS,
    COMPLAINT_TERMS,
    CULTURAL_EVENT_TERMS,
    DINING_TERMS,
    EATING_RE,
    EVENING_CAFE_TERMS,
    FAITH_TERMS,
    FILLER_VERB_RE,
    FOOD_CATEGORY_MAP,
    FOREIGN_OUT_OF_SCOPE,
    GENERIC_SUBJECT_STOPWORDS,
    INTERCITY_TRANSIT_TERMS,
    MEDICAL_WELLNESS_TERMS,
    MULTIWORD_GOVERNORATE_ALIASES,
    NAMED_VENUE_HEADS,
    NIGHT_OUT_RE,
    OFFICIAL_CONTACT_TERMS,
    OUTDOOR_TERMS,
    PERSONA_CUES,
    PLACE_ADJECTIVES,
    PLACE_NOUNS,
    SETTING_CUES,
    SPECIALTY_COFFEE_TERMS,
    STAY_TERMS,
    GOVERNORATE_NICKNAMES,
    TOKEN_GOVERNORATE_ALIASES,
    TRIP_PLANNING_TERMS,
)
from core.nlu.money_questions import asks_for_cards, money_topics
from core.nlu.quarters import find_quarters, said_elsewhere
from core.nlu.plans import asks_about_a_trip
from core.nlu.official_numbers import offices_asked_for
from core.nlu.where_here import EMBASSY, FLIGHT, IN_A_RESTAURANT, asks_for_a_restaurant, asks_what_is_near, asks_where_to_pray, service_not_on_record
from core.nlu.whole_country import asks_for_world_heritage, asks_what_to_see_in_syria, is_first_visit, names_no_place, without_first_visit
from core.nlu.dishes import asks_for_dishes, asks_what_to_eat, whose_dishes
from core.nlu.regions import find_regions, governorates_of
from core.nlu.shopping import what_to_buy
from core.nlu.schemas import EntityResolutionType, FaithTradition, QueryFrame, QueryIntent
from core.nlu.going_there import asks_whether_to_go
from core.nlu.safety_questions import asks_for_news, safety_topics, says_safe, topics_for_a_traveler
from core.nlu.stay_questions import asks_for_a_bed, is_about_a_hotel
from core.nlu.stay_wishes import begins_with_a_wish, find_wishes, without_wishes
from core.nlu.visiting_rules import ABOUT_TRAVEL_PAPERS, HOLDS_EVERYWHERE, asks_about_a_visa, asks_for_unknown_rules, asks_may_i, names_sights, places_to_visit, visit_topics
from search_geo.arabic_normalizer import ARABIC_STOPWORDS, normalize_arabic, strip_proclitic_token

_TOKEN_RE = re.compile(r"[^\w\u0621-\u064A\u0660-\u0669\u0671-\u06D3]+", flags=re.UNICODE)
_FOOD_WORDS_SET: Set[str] = set(FOOD_CATEGORY_MAP.keys()) | {
    "شعبي", "شعبية", "تقليدي", "تقليدية", "محلي", "محلية", "رخيص", "رخيصة",
    "عائلي", "عائلية", "فاخر", "فاخرة", "سريع", "سريعة", "حلال", "نباتي",
    "نباتية", "مفتوح", "قريب", "حولي", "عربي", "عربية", "تركي", "تركية", "ايطالي",
    "فرنسي", "فرنسية", "مختص", "مختصة", "مختصه", "مقطر", "مقطرة", "تراثي", "تراثية",
    "قديم", "قديمة", "مسائي", "مسائية", "تاريخي", "تاريخية", "سوقي", "سوقية",
    "مطاعم", "مطعم", "محل", "محلات", "مقاهي", "مقهى", "مقهي", "كافيه", "كافيهات",
    "قهوة", "قهوه", "اسمه", "باسم", "شبابي", "شباب",
}
_THE_COUNTRYSIDE = re.compile("|".join(name for name, governorate in MULTIWORD_GOVERNORATE_ALIASES if governorate == "rif_dimashq" and re.search("دمشق|dimashq|damascus", name)))
_TWO_WORD_GOVERNORATES = {name for name, _ in MULTIWORD_GOVERNORATE_ALIASES}
# "فندق جنب سوق الحميدية": what follows says where, it is not the name of the hotel
_NEARNESS = {"قريب", "قريبة", "قريبه", "قريبين", "قرب", "بقرب", "جنب", "بجنب", "بجانب", "جانب", "مقابل", "قبال", "حوالي", "حوالين", "حول", "قدام"}
_BESIDE = _NEARNESS | {"حد", "اقرب", "near", "nearest", "closest", "beside", "opposite", "next"}
_SERVICE_TERMS = (DINING_TERMS, SPECIALTY_COFFEE_TERMS, EVENING_CAFE_TERMS, STAY_TERMS)
_SERVICES = ("dining_discovery", "specialty_coffee", "evening_culture", "stays")

# Their answers say what is known of prices and hours, or begin with a phone number
_SAY_IT_THEMSELVES = ("money_and_payment", "visiting_rules", "is_it_safe", "medical_wellness", "complaints_audit", "official_contacts", "out_of_scope")

# "فندق فيه مسبح", "مطعم مناسب للأطفال"
_WHAT_IT_HAS = ("فيه", "فيها", "فيو", "بيه", "بيها", "عنده", "عندو", "عندهم", "مناسب", "مناسبة", "صالح", "مطل", "مطلة", "مجهز", "مجهزة")
# "تكسي من الفندق للمطار", "bus from my hotel to the citadel": the traveler has a hotel already
_MY_HOTEL_RE = re.compile(r"(?<!\S)(?:من|الي|علي|ل|ع) (?:ال)?(?:فندق|اوتيل)(?:ي|نا)?(?!\S)(?! (?:ب|في|قريب|جنب|رخيص))|(?<!\S)(?:ال)?(?:فندقي|فندقنا|اوتيلي|اوتيلنا)(?!\S)|\b(?:from|to|at|back to) (?:the|my|our) hotel\b"
    # "مطعم جنب فندق تاليسمان", "restaurant near Talisman hotel"
    r"|(?<!\S)(?:قرب|جنب|حد|بجانب|مقابل|قريب[ةه]? من) (?:ال)?(?:فندق|اوتيل)(?:ي|نا)?(?!\S)"
    r"|\b(?:near|beside|next to|close to|around|opposite) (?:the |my |our )?(?:\S+ ){0,3}?hotel\b"
)
_FOR_WHOM_RE = re.compile(r"لل\S+|ل(?:شخص\S*|عيل\S*|عائل\S*|(?:ثلاث|تلات|تلت|اربع|خمس|ست|سبع|تمان|عشر)[ةه]?|\d+)")
_WHAT_IT_DOES_RE = re.compile(r"(?:ب?[يت]|ب)(?:اخد|اخذ|قبل|فتح|سكر|قدم|عمل|وصل|سمح|ناسب|طل|شتغل|دفع|حكي)(?:و|وا)?")
_NAMED_VENUE_EN_RE = re.compile(
    r"\b(?:named|called)\s+([A-Z][A-Za-z0-9'&\-\s]{1,35})\b"
)
_EN_VENUE_SUFFIX_RE = re.compile(
    r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3}\s+(?:Bistro|Inn|Restaurant|Cafe|Coffee|Hotel|Lounge|Bakery|Diner|Eatery|Grill|Pizzeria|Suites|Resort))\b"
)
# A word may join what stands before the kind of place ("بالقلعة", "عهالمطعم"), but "تل" is no hill in "كتل", nor "دير" a monastery in "مدير"
_AR_NAMED_VENUE_RE = re.compile(
    r"(?<![\u0621-\u064A])(?:[وفبلعه]{0,2}(?:ال|ل)?)(?=[\u0621-\u064A])"
    r"(?P<name>(?:(?:مطعم|مقهى|مقهي|كافيه|قهوة|قهوه|فندق|اوتيل|(?<![\u0621-\u064A])نزل|بيتزا|قلعة|قلعه|قصر|جامع|مسجد|دير|كنيسة|كنيسه|كنيس|متحف|شلال|شلالات|جزيرة|جزيره|معبد|مسرح|ضريح|حمام|خان|سوق|كراج|تكية|تكيه|بيمارستان|برج|نبع|تل)\s+)"
    r"(?P<tail>(?:[\u0621-\u064A\u0671-\u06D3]+(?:\s+[\u0621-\u064A\u0671-\u06D3]+){0,2})))"
)


@lru_cache(maxsize=4096)
def _words_only(text: str) -> str:
    """Normalized words without punctuation, so that "بدي مطعم؟" asks the same as "بدي مطعم"."""
    return " ".join(filter(None, _TOKEN_RE.split(normalize_arabic(text))))


def _contains_any_phrase(norm_text: str, phrases: Tuple[str, ...] | Set[str]) -> bool:
    padded = f" {norm_text} "
    for p in phrases:
        np = _words_only(p)
        if not np:
            continue
        if " " in np:
            if np in norm_text:
                return True
        elif f" {np} " in padded or (len(np) >= 5 and np in norm_text):
            return True
    return False


# Named landmark aliases that imply a governorate WITHOUT being location-only overviews
_LANDMARK_PHRASE_HEADS: Set[str] = {
    "قلعة", "قصر", "جامع", "مسجد", "دير", "كنيسة", "كنيس", "سوق", "نواعير", "بوظة", "جزيرة", "تل",
}


# "كبة حلبية بدمشق" and "humus in Damascus" are dishes: they say where only when nothing else does
_WEAK_NAMES = {"حلبي", "حلبية", "حلبيه", "humus"} & set(TOKEN_GOVERNORATE_ALIASES)
# Inside a city: "بتنصحني روح عالميدان؟" is about an evening out, not about a trip
_PARTS_OF_A_CITY = {p + w for w in ("ميدان", "حميدية", "قاسيون") for p in ("", "ال", "عال", "بال", "لل", "ع", "ب", "ل")}
_SIGHTS_OR_NOTHING = frozenset({"heritage_places", "religious_heritage", "cultural_music_events", "general_syria"})
# "بقدر اكل بالشارع برمضان؟" asks for no restaurant, and "what should I wear in a restaurant?" neither
_BEHIND_A_RULE_OF_THE_COUNTRY = _SIGHTS_OR_NOTHING | {
    "dining_discovery", "specialty_coffee", "evening_culture", "stays", "intercity_transit", "city_commute", "outdoor_activity",
}
_ROADS_OR_NOTHING = frozenset({"general_syria", "intercity_transit", "city_commute"})
_WHOLE_GOVERNORATES = GOVERNORATE_NICKNAMES | {_words_only(ar).removeprefix("ال") for ar, _ in GOVERNORATE_NAMES.values()}
# "فلافل وحمص بدمشق" are two dishes, "كباب بحلب وحمص" is about two cities
_DISH_AND_HUMMUS_RE = re.compile(r"(?<!\S)(?:فلافل|فول|فتة|مسبحة|متبل|غنوج|تبولة|فتوش|خبز|شاورما|كباب|لحمة|مخلل|سلطة|بطاطا) وحمص(?!\S)")
# Other cities have a الميدان and a الحميدية too, and "معرة صيدنايا" is not معرة النعمان
_NAMES_OF_MANY_PLACES = {"الميدان", "الحميدية", "حميدية", "معرة"}
# These mean the one in Damascus only when the message names no other city: "الجامع الأموي بحلب"
_IN_SEVERAL_CITIES = {"الجامع الاموي", "جامع الاموي", "المسجد الاموي", "قصر العظم", "umayyad mosque"}
# "Deir" alone is Deir ez-Zor; "Deir Mar Musa" is a monastery and "Deir Atiyah" a town, both in Rif Dimashq
_OTHER_DEIR_RE = re.compile(r"\bdeir[ -](?=mar\b|att?iy?[ae]h)")


def extract_locations(norm_text: str, stripped_text: str) -> Tuple[List[str], List[str], Set[str]]:
    """Extract canonical governorate IDs, neighborhood IDs, and matched location tokens."""
    govs: List[str] = []
    neighborhoods: List[str] = []
    loc_tokens: Set[str] = set()
    if _DISH_AND_HUMMUS_RE.search(norm_text):
        norm_text = norm_text.replace(" وحمص", " ", 1)
        stripped_text = stripped_text.replace(" حمص", " ", 1)
    masked = norm_text
    # "ريف دمشق" is not Damascus, "دمشق وريف دمشق" is both
    stripped_text = _THE_COUNTRYSIDE.sub(" ", stripped_text)
    weak = usual_city = ""

    # 1. Multi-word governorate/landmark aliases first (prevents Bosra->Damascus or Deir ez-Zor mis-parses)
    for phrase, gid in MULTIWORD_GOVERNORATE_ALIASES:
        np = _words_only(phrase)
        if np in masked:
            if np in _IN_SEVERAL_CITIES:
                usual_city = gid
            elif gid not in govs:
                govs.append(gid)
            first_word = np.split()[0]
            first_bare = first_word[2:] if first_word.startswith("ال") and len(first_word) >= 4 else first_word
            # Keep landmark phrases (e.g. المسجد الاموي, قلعة الحصن) out of loc_tokens so they stay NAMED_ENTITY
            if first_bare not in _LANDMARK_PHRASE_HEADS or phrase.endswith("دير الزور"):
                loc_tokens.update(np.split())
            masked = masked.replace(np, " ")

    # 2. Neighborhoods (also imply their parent governorate)
    for quarter in find_quarters(norm_text):
        if quarter.slug not in neighborhoods:
            neighborhoods.append(quarter.slug)
        if quarter.governorate not in govs:
            govs.append(quarter.governorate)
        for word in quarter.words:
            stem = strip_proclitic_token(word)
            loc_tokens.update((word, stem, stem.removeprefix("ال")))

    # 3. Single-token governorate aliases over both normalized and proclitic-stripped text
    words = norm_text.split()
    named = ((i, strip_proclitic_token(w)) for i, w in enumerate(words))
    elsewhere = {w for i, w in named if w in _NAMES_OF_MANY_PLACES and said_elsewhere(words, i + 1, TOKEN_GOVERNORATE_ALIASES[w])}
    for text_src in (masked, stripped_text):
        for raw_tok in filter(None, _TOKEN_RE.split(_OTHER_DEIR_RE.sub("", text_src))):
            st = strip_proclitic_token(raw_tok)
            for cand in (raw_tok, st):
                if cand in _WEAK_NAMES:
                    weak = weak or raw_tok
                    break
                if cand in TOKEN_GOVERNORATE_ALIASES:
                    # Skip "الشام" when it is part of "بصرى الشام"
                    if cand == "الشام" and "بصري" in norm_text:
                        continue
                    # Disambiguate "حمص" (Homs city vs hummus dish in food context); "بحمص" is always the city
                    if raw_tok == "حمص" and _contains_any_phrase(norm_text, ("فتة", "فول", "مسبحة", "فطور", "مطعم")):
                        continue
                    gid = TOKEN_GOVERNORATE_ALIASES[cand]
                    if cand in elsewhere:
                        continue
                    if gid not in govs:
                        govs.append(gid)
                    loc_tokens.add(raw_tok)
                    loc_tokens.add(st)
                    break

    if usual_city and not govs:
        govs.append(usual_city)
    if weak and not govs:
        govs.append(TOKEN_GOVERNORATE_ALIASES[weak if weak in TOKEN_GOVERNORATE_ALIASES else strip_proclitic_token(weak)])
        loc_tokens.update((weak, strip_proclitic_token(weak)))

    # Arwad Island is strictly in Tartus Governorate (never Latakia)
    if "ارواد" in norm_text or "arwad" in norm_text or "arouad" in norm_text:
        govs = ["tartus"]
    return govs, neighborhoods, loc_tokens


def _extract_food_categories(norm_text: str, govs: List[str]) -> List[str]:
    cats: List[str] = []
    padded = f" {norm_text} "
    for kw, cat in FOOD_CATEGORY_MAP.items():
        nkw = _words_only(kw)
        # Skip plain "حمص" as food unless explicit dish cue is present
        if nkw == "حمص" and not _contains_any_phrase(norm_text, ("فتة", "فول", "مسبحة", "فطور", "متبل", "بطحينة")):
            continue
        if (" " in nkw and nkw in norm_text) or (f" {nkw} " in padded) or (
            nkw.startswith("ال") is False and f" ال{nkw} " in padded
        ):
            if cat not in cats:
                cats.append(cat)
    return cats


def _extract_faith_traditions(norm_text: str) -> List[FaithTradition]:
    found: List[FaithTradition] = []
    for tradition, keywords in FAITH_TERMS.items():
        if _contains_any_phrase(norm_text, keywords):
            found.append(tradition)  # type: ignore[arg-type]
    return found


def _extract_persona_deltas(norm_text: str) -> Dict[str, Any]:
    deltas: Dict[str, Any] = {}
    for key, cues in PERSONA_CUES.items():
        if _contains_any_phrase(norm_text, cues):
            deltas[key] = True
    for tier, cues in BUDGET_CUES.items():
        if _contains_any_phrase(norm_text, cues):
            deltas["budget_tier"] = tier
            break
    settings = [s for s, cues in SETTING_CUES.items() if _contains_any_phrase(norm_text, cues)]
    if settings:
        deltas["setting_types"] = settings
    if _contains_any_phrase(norm_text, ("مساء", "مسائية", "سهر", "سهرة", "بالليل", "ليل", "evening", "night")):
        deltas["time_of_day"] = "evening_night"
    return deltas


_NOT_A_SUBJECT = GENERIC_SUBJECT_STOPWORDS | {normalize_arabic(w) for w in ARABIC_STOPWORDS}
_PLACE_NOUNS = {normalize_arabic(w) for w in PLACE_NOUNS}
_FAMILY_WORDS = {normalize_arabic(w) for w in PERSONA_CUES["family_kids"]}


_MONEY_RE = re.compile(
    r"(?<!\S)(?:(?:[وبل]|بال|وال|لل|ال|عال)?(?:ليرة|ليره|ليرات|عملة|عمله|مصاري|فلوس|ورقة|دولار|صرف|تصريف|[بناي]?دفع)"
    r"|pounds?|liras?|currency|money|cash|banknotes?|dollars?)(?!\S)"
)
_OLD_OR_NEW_RE = re.compile(r"(?<!\S)(?:(?:و|ب|ع|بال|وال|لل|ال|عال)?(?:قديم|جديد)[ةه]?|old|new)(?!\S)")


def _extract_subject_tokens(norm_text: str, stripped_text: str, loc_tokens: Set[str]) -> List[str]:
    tokens: List[str] = []
    seen: Set[str] = set()
    for raw in _TOKEN_RE.split(stripped_text):
        if len(raw) < 2:
            continue
        st = strip_proclitic_token(raw)
        bare = st[2:] if st.startswith("ال") and len(st) >= 5 else st
        # "بيوم" and "ونص" are the filler words "يوم" and "نص" with a preposition or "and"
        unprefixed = raw[1:] if raw[0] in "بول" else raw
        if not {raw, st, bare}.isdisjoint(loc_tokens) or not {raw, st, bare, unprefixed}.isdisjoint(_NOT_A_SUBJECT):
            continue
        # Who travels is a condition of the search (`family_kids`), not its subject
        if FILLER_VERB_RE.fullmatch(raw) or EATING_RE.fullmatch(raw) or not {raw, st, bare}.isdisjoint(_FAMILY_WORDS):
            continue
        if st not in seen:
            seen.add(st)
            tokens.append(st)
    if not _PLACE_NOUNS.isdisjoint(tokens):
        return [t for t in tokens if t not in PLACE_ADJECTIVES]  # "فندق منيح"
    return tokens


def _extract_named_entity_candidate(
    turn: NormalizedTurn,
    primary_intent: QueryIntent,
    food_categories: List[str],
    loc_tokens: Set[str],
) -> Optional[str]:
    """Return a proper venue/landmark name ONLY when the phrase is NOT a category/cuisine query."""
    # Explicit English named venue cue or Title-Case venue suffix (e.g. "Blue Crescent Bistro", "Golden Cedar Inn")
    en_match = _NAMED_VENUE_EN_RE.search(turn.clean_text)
    if en_match:
        return en_match.group(1).strip()
    en_suffix_match = _EN_VENUE_SUFFIX_RE.search(turn.clean_text)
    if en_suffix_match:
        return en_suffix_match.group(1).strip()

    # Check if user explicitly mentions a named-entity head noun + non-category proper words
    norm = _MY_HOTEL_RE.sub(" ", turn.normalized_ar)
    plural_category_signals = ("مطاعم", "مقاهي", "كافيهات", "فنادق", "اوتيلات", "محلات", "افضل", "احسن", "اقرب")
    has_explicit_name_marker = any(m in norm for m in ("اسمه", "اسمها", "باسم", "وين صاير", "وين موقع"))

    if not has_explicit_name_marker and any(f" {p} " in f" {norm} " for p in plural_category_signals):
        return None

    m = _AR_NAMED_VENUE_RE.search(norm)
    if not m or (primary_intent in _SERVICES and not _NEARNESS.isdisjoint(norm[: m.start()].split())):
        return None

    head_and_tail = m.group("name").strip()
    # Never misparse the governorate name "دير الزور" as a monastery/venue named "الزور"!
    if head_and_tail.startswith(("دير الزور", "دير زور")):
        return None
    tail_raw = m.group("tail").strip()
    tail_tokens: List[str] = []
    tail_words = tail_raw.split()
    for tok in tail_words:
        st = strip_proclitic_token(tok)
        bare = st[2:] if st.startswith("ال") and len(st) >= 4 else st
        if len(tail_tokens) + 1 < len(tail_words) and tok != st and f"{st} {tail_words[len(tail_tokens) + 1]}" in _TWO_WORD_GOVERNORATES:
            break  # "بدير الزور"
        # Stop at location tokens, prepositions, or question boundaries
        if (
            tok in GENERIC_SUBJECT_STOPWORDS
            or st in GENERIC_SUBJECT_STOPWORDS
            or tok in _NEARNESS
            or (tail_tokens and tok in _WHAT_IT_HAS)  # "فندق المرجة فيه واي فاي؟"
            or (tok in loc_tokens and tok not in ("الشام", "دمشق", "حلب", "حماة", "حمص", "اللاذقية", "طرطوس"))
            or (tok.startswith("ب") and len(tok) >= 4 and st in TOKEN_GOVERNORATE_ALIASES)
            or (tok.startswith("ع") and len(tok) >= 4 and st in TOKEN_GOVERNORATE_ALIASES)
        ):
            break
        tail_tokens.append(tok)

    if not tail_tokens or tail_tokens[0] in PLACE_ADJECTIVES:
        return None  # "في سوق منيح للهدايا؟"

    # Critical anti-naive rule: if the tail consists only of food categories/adjectives, it is a CATEGORY_QUERY!
    non_food_tail = []
    for tok in tail_tokens:
        bare = tok[2:] if tok.startswith("ال") and len(tok) >= 4 else tok
        if (
            tok in _FOOD_WORDS_SET
            or bare in _FOOD_WORDS_SET
            or tok in GENERIC_SUBJECT_STOPWORDS
            or bare in GENERIC_SUBJECT_STOPWORDS
        ):
            continue
        non_food_tail.append(tok)

    if primary_intent in ("dining_discovery", "specialty_coffee", "evening_culture", "stays") and not non_food_tail:
        return None
    if primary_intent == "dining_discovery" and food_categories and not has_explicit_name_marker:
        # e.g. "مطعم شاورما بحلب" -> CATEGORY_QUERY, never "restaurant named Shawarma"
        # EXCEPT when head word itself is a cuisine/type followed by distinctive proper name (e.g. "بيتزا بركان الجبل")
        if all(
            (t in _FOOD_WORDS_SET or (t[2:] if t.startswith("ال") else t) in _FOOD_WORDS_SET)
            for t in tail_tokens
        ):
            return None

    # Guard: "مطعم هادي" / "مطعم شعبي" / "مقهى قديم" / "قهوة مختصة" / "سوق شعبي" are category adjectives, not venue names
    _FOOD_WORDS_EXTRA = {
        "هادي", "هادئ", "هادية", "هادئة", "نظيف", "مرتب", "حلو", "لطيف",
        "قديم", "قديمة", "جديد", "جديدة", "مفتوح", "للمشي", "مسقوف", "مغطى",
        "مرخص", "مرخصة", "معدني", "معدنية", "كبريتي", "كبريتية", "بولمان",
        "سرافيس", "سرفيس", "للعمل", "لابتوب", "السوق", "سوق", "المدينة",
        "سوريا", "للشباب", "للعائلات", "بنات", "شباب", "سيدات", "رجال", "خاص", "خاصة",
    }
    if primary_intent in ("dining_discovery", "specialty_coffee", "evening_culture", "stays", "general_syria", "heritage_places") and all(
        (t in _FOOD_WORDS_SET or t in _FOOD_WORDS_EXTRA or (t[2:] if t.startswith("ال") else t) in (_FOOD_WORDS_SET | _FOOD_WORDS_EXTRA))
        for t in tail_tokens
    ):
        return None
    # Guard: "قهوة على الفحم" / "كراج البولمان" (generic descriptors) remain category/route queries
    function_words = ("على", "في", "من", "الى", "مع", "بدون", "بلا", "عند", "قرب", "وسط", "حول", "لما", "قبل", "بعد", "وقت", "اذا", "لو", "بس", *_WHAT_IT_HAS)
    if tail_tokens[0] in function_words or tail_tokens[0].removeprefix("ب") in function_words:  # "فندق بوسط حمص"
        return None
    if _FOR_WHOM_RE.fullmatch(tail_tokens[0]) or (primary_intent == "stays" and begins_with_a_wish(" ".join(tail_tokens))):  # "فندق للعيلة", "فندق بمسبح"
        return None
    # Guard: "مطعم بياخد بطاقة" says what the restaurant does, not what its name is
    if _WHAT_IT_DOES_RE.fullmatch(tail_tokens[0]):
        return None

    head_word = head_and_tail.split()[0]
    return f"{head_word} {' '.join(tail_tokens)}".strip()


def _with_bare_place_nouns(norm_text: str) -> str:
    """ "انصحني فندق" for "انصحني بفندق", so that every topic is found also behind "at", "for" and "and"."""
    return " ".join(bare if (bare := strip_proclitic_token(word)) in _PLACE_NOUNS else word for word in norm_text.split())


def _without_what_is_beside(text: str) -> str:
    """ "restaurants" of "restaurants near Bosra theatre", which does not ask what is on at the theatre."""
    words = text.split()
    near = next((i for i, w in enumerate(words) if w in _BESIDE), None)
    service = next((i for i, w in enumerate(words) if any(_contains_any_phrase(w, terms) for terms in _SERVICE_TERMS) or EATING_RE.search(w)), None)
    return text if near is None or service is None else " ".join(words[: max(near, service + 1)])


def _is_foreign_out_of_scope(norm_text: str, govs: List[str]) -> bool:
    if govs:
        return False
    if _contains_any_phrase(norm_text, ("سوريا", "السورية", "سوري", "syria", "syrian", "syrie", "suriye")):
        return False
    return _contains_any_phrase(norm_text, FOREIGN_OUT_OF_SCOPE)


_SYRIA = ("سوريا", "سورية", "syria")
_MAY_BE_A_TRIP = ("trip_planning", "general_syria", "stays", "outdoor_activity")
_MAY_BE_WHAT_IS_NEAR = ("general_syria", "heritage_places", "religious_heritage", "evening_culture", "specialty_coffee", "outdoor_activity", "city_commute")
# An emergency, an illness and a hotel "with a bathroom" are decided before
_NOT_ABOUT_WHAT_IS_NEAR = ("medical_wellness", "official_contacts", "stays", "is_it_safe", "out_of_scope", "complaints_audit", "dining_discovery")


def parse_query_frame(turn: NormalizedTurn, *, may_ask_for_dishes: bool = True) -> QueryFrame:
    """Convert a `NormalizedTurn` into a deterministic, typed `QueryFrame`."""
    norm = _words_only(turn.normalized_ar)
    stripped = turn.proclitic_stripped
    govs, neighborhoods, loc_tokens = extract_locations(norm, stripped)
    regions, region_words = ([], set()) if _contains_any_phrase(norm, FOREIGN_OUT_OF_SCOPE) else find_regions(norm)
    if regions and not govs:
        govs = governorates_of(regions)
        loc_tokens |= region_words | {bare for word in region_words for bare in (strip_proclitic_token(word), strip_proclitic_token(word).removeprefix("ال"))}
    all_words = _words_only(turn.normalized_ar.replace("$", " دولار "))
    if _MONEY_RE.search(norm):
        # "الليرة القديمة والجديدة" are not an old town and a new clock square
        norm, stripped = (_OLD_OR_NEW_RE.sub(" ", text) for text in (norm, stripped))
    topics = _with_bare_place_nouns(norm)
    food_categories = _extract_food_categories(norm, govs)
    faith_traditions = _extract_faith_traditions(topics.replace("دير الزور", " "))  # the city is not a monastery
    persona_deltas = _extract_persona_deltas(norm)
    first_visit = is_first_visit(norm, loc_tokens)
    said = (without_first_visit(norm), without_first_visit(stripped)) if first_visit else (norm, stripped)
    subject_tokens = _extract_subject_tokens(*said, loc_tokens)

    # 1. Emergencies beat every other rule, including the Syria-only check
    emergency = detect_emergency(turn.clean_text) or (detect_emergency(turn.latin_text) if turn.latin_text else None)
    if emergency is not None:
        return QueryFrame(
            primary_intent="official_contacts",
            entity_resolution_type="ACTION_OR_SAFETY",
            governorate_ids=govs,
            neighborhoods=neighborhoods,
            subject_tokens=subject_tokens,
            hard_constraints={
                "emergency_service": emergency.service,
                "emergency_code": emergency.code,
                "medical_emergency": emergency.service in ("ambulance", "medical_help", "self_harm"),
            },
            confidence=0.98,
            route_reason=f"emergency:{emergency.rule_id}",
        )

    # 2. Hard out-of-scope check
    asks_for_an_embassy = service_not_on_record(all_words, subject_tokens, says_where=bool(govs)) == EMBASSY  # "سفارة بريطانيا"
    if _is_foreign_out_of_scope(norm, govs) and not asks_for_an_embassy:
        return QueryFrame(
            primary_intent="out_of_scope",
            entity_resolution_type="ACTION_OR_SAFETY",
            governorate_ids=[],
            subject_tokens=subject_tokens,
            confidence=0.95,
            route_reason="foreign_destination_without_syria_anchor",
        )

    # 3. Intent scoring / ordered precedence
    intents: List[Tuple[QueryIntent, float, str]] = []

    if _contains_any_phrase(norm, COMPLAINT_TERMS):
        intents.append(("complaints_audit", 0.96, "complaint_or_receipt_audit_terms"))
    offices, asks_for_a_number = offices_asked_for(all_words, loc_tokens)
    if offices or _contains_any_phrase(norm, OFFICIAL_CONTACT_TERMS):
        intents.append(("official_contacts", 0.94, "emergency_or_official_hotline_terms"))
    if _contains_any_phrase(norm, MEDICAL_WELLNESS_TERMS):
        intents.append(("medical_wellness", 0.92, "medical_or_thermal_wellness_terms"))
    if _contains_any_phrase(norm, TRIP_PLANNING_TERMS):
        intents.append(("trip_planning", 0.91, "multi_day_itinerary_terms"))
    asked = _without_what_is_beside(topics)
    if _contains_any_phrase(norm, CITY_COMMUTE_TERMS):
        intents.append(("city_commute", 0.90, "intra_city_commute_servis_terms"))
    if _contains_any_phrase(norm, INTERCITY_TRANSIT_TERMS):
        intents.append(("intercity_transit", 0.89, "intercity_border_airport_terms"))
    if _contains_any_phrase(norm, SPECIALTY_COFFEE_TERMS):
        intents.append(("specialty_coffee", 0.92, "specialty_coffee_roastery_terms"))
    if _contains_any_phrase(_MY_HOTEL_RE.sub(" ", topics), STAY_TERMS):
        intents.append(("stays", 0.90, "accommodation_stay_terms"))
    if asks_for_a_bed(norm) or is_about_a_hotel(norm):
        intents.append(("stays", 0.93, "asks_for_a_place_to_sleep"))
    norm_for_outdoor = asked.replace("جبل العرب", " ").replace("جبل حوران", " ")
    if _contains_any_phrase(norm_for_outdoor, OUTDOOR_TERMS):
        intents.append(("outdoor_activity", 0.87, "outdoor_hiking_camping_nature_terms"))
    if _contains_any_phrase(asked, CULTURAL_EVENT_TERMS):
        intents.append(("cultural_music_events", 0.90, "music_theater_festival_terms"))
    if faith_traditions and _extract_faith_traditions(asked) and not _contains_any_phrase(norm, ("يونسكو", "unesco", "القائمة الدائمة", "قائمة اليونسكو")):
        intents.append(("religious_heritage", 0.89, f"faith_traditions={faith_traditions}"))
    elif _contains_any_phrase(norm, ("يونسكو", "unesco", "القائمة الدائمة", "قائمة اليونسكو")):
        intents.append(("heritage_places", 0.91, "unesco_heritage_verification_terms"))
    if (_contains_any_phrase(topics, EVENING_CAFE_TERMS) or NIGHT_OUT_RE.search(norm)) and not _contains_any_phrase(norm, SPECIALTY_COFFEE_TERMS):
        intents.append(("evening_culture", 0.85, "evening_cafe_social_terms"))
    about_dishes = may_ask_for_dishes and not food_categories and not mentions_food_allergy(norm) and asks_for_dishes(all_words)
    if about_dishes:
        govs = govs or whose_dishes(all_words)
    what_to_eat = not food_categories and not about_dishes and not mentions_food_allergy(norm) and asks_what_to_eat(all_words, subject_tokens)
    if food_categories or about_dishes or what_to_eat or _contains_any_phrase(norm, DINING_TERMS) or EATING_RE.search(norm):
        intents.append(("dining_discovery", 0.90, f"dining_or_food_categories={food_categories}"))

    if not intents:
        # Check for canonical heritage landmark keywords or location overview
        if _contains_any_phrase(
            topics,
            (
                "قلعة", "قصر", "متحف", "سوق", "معبد", "مسرح", "مدرج", "آثار", "اثار",
                "قلاع", "قصور", "متاحف", "اسواق", "خانات", "معابد", "مسارح",
                "يونسكو", "unesco", "تاريخي", "تراث", "قديمة", "معلم", "معالم",
                "citadel", "palace", "museum", "souq", "ancient", "ruins",
            ),
        ):
            intents.append(("heritage_places", 0.86, "heritage_landmark_terms"))
        elif govs or neighborhoods:
            intents.append(("general_syria", 0.72, "location_only_overview"))
        else:
            intents.append(("general_syria", 0.55, "fallback_general_syria"))
    # A message that says what happened to somebody ("ابني بلع ليرة") is not about money
    about_money = [] if tells_what_happened(turn.clean_text) or asks_about_a_visa(all_words) else money_topics(all_words, other_topic=intents[0][0] != "general_syria")
    if about_money:
        intents.append(("money_and_payment", 0.935, f"money_topics={about_money}"))
    # Neither is "ابني بخطر" a question about how safe a place is
    about_safety = [] if tells_what_happened(turn.clean_text) else safety_topics(
        norm,
        other_topic=max(intents, key=lambda i: i[1])[0],
        left_words=subject_tokens,
        place_words={w for g in govs for name in GOVERNORATE_NAMES[g] for w in _words_only(name).split()},
    )
    # "بتنصحني سافر لدمشق هالأيام؟": sights would read as "yes, go"
    whole = {w for g in govs for name in GOVERNORATE_NAMES[g] for w in _words_only(name).split()} | _WHOLE_GOVERNORATES
    unknown_places = None if about_safety or tells_what_happened(turn.clean_text) else asks_whether_to_go(
        norm,
        governorate_words={w for w in norm.split() if not whole.isdisjoint((w, bare := strip_proclitic_token(w), bare.removeprefix("ال")))} if govs else (),
        town_words=loc_tokens - _PARTS_OF_A_CITY,
        quarter_words={w for quarter in find_quarters(norm) for w in quarter.words},
    )
    if unknown_places == []:
        about_safety = topics_for_a_traveler(norm)
    if about_safety:
        intents.append(("is_it_safe", 0.936, f"safety_topics={about_safety}"))

    # "شو البس بالجامع الأموي؟" asks for the rules there, not for its history
    about_a_visit = visit_topics(all_words)
    if tells_what_happened(turn.clean_text) and not asks_may_i(all_words):
        about_a_visit = [t for t in about_a_visit if t in ABOUT_TRAVEL_PAPERS]  # "ضيعت جواز سفري"
    may_be_about_rules = _SIGHTS_OR_NOTHING if HOLDS_EVERYWHERE.isdisjoint(about_a_visit) else _BEHIND_A_RULE_OF_THE_COUNTRY
    if about_a_visit == ["entry"]:
        # "شو أحسن فندق بالشام وهل بحتاج فيزا؟" also wants the hotels
        may_be_about_rules = frozenset() if names_sights(all_words) else _ROADS_OR_NOTHING
    if about_a_visit and max(intents, key=lambda i: i[1])[0] in may_be_about_rules:
        intents.append(("visiting_rules", 0.934, f"visit_topics={about_a_visit}"))

    intents.sort(key=lambda x: -x[1])
    primary_intent, confidence, route_reason = intents[0]
    secondary_intents = [i[0] for i in intents[1:] if i[0] != primary_intent][:3]

    # 4. Determine EntityResolutionType
    named_entity: Optional[str] = None
    if primary_intent in ("complaints_audit", "official_contacts", "out_of_scope"):
        entity_type: EntityResolutionType = "ACTION_OR_SAFETY"
    elif primary_intent in ("money_and_payment", "is_it_safe", "visiting_rules") or primary_intent == "dining_discovery" and about_dishes:
        entity_type = "CATEGORY_QUERY"
    elif primary_intent == "city_commute" and _contains_any_phrase(norm, ("كراج", "محطة", "موقف")):
        named_entity = _extract_named_entity_candidate(turn, primary_intent, food_categories, loc_tokens)
        entity_type = "NAMED_ENTITY" if named_entity else "ROUTE_OR_PLAN"
    elif primary_intent in ("city_commute", "intercity_transit", "trip_planning"):
        entity_type = "ROUTE_OR_PLAN"
    elif primary_intent == "general_syria" and (govs or neighborhoods) and not subject_tokens:
        entity_type = "LOCATION_OVERVIEW"
    else:
        named_entity = _extract_named_entity_candidate(turn, primary_intent, food_categories, loc_tokens)
        if named_entity:
            entity_type = "NAMED_ENTITY"
        elif primary_intent in ("dining_discovery", "specialty_coffee", "evening_culture", "stays", "outdoor_activity", "medical_wellness", "religious_heritage"):
            entity_type = "CATEGORY_QUERY"
        elif govs and not subject_tokens:
            entity_type = "LOCATION_OVERVIEW"
        else:
            entity_type = "CATEGORY_QUERY"

    # A bare place name is clear; any other words left without a travel topic are not understood
    topic_recognised = primary_intent != "general_syria" or entity_type == "LOCATION_OVERVIEW"

    # 5. Missing required slot check (prevents Laban et al. +112% underspecified multi-turn drift!)
    missing_slots: List[str] = []
    if primary_intent == "city_commute" and entity_type != "NAMED_ENTITY" and not govs and not neighborhoods:
        missing_slots.append("city_or_governorate")
    if primary_intent == "dining_discovery" and not about_dishes and entity_type == "CATEGORY_QUERY" and not govs and not neighborhoods and turn.lat is None:
        # Specific named traditional dishes (e.g. الباطرش, الكبة الحلبية, المامونية) can be answered directly without forcing a city!
        if not food_categories or _contains_any_phrase(norm, ("مطعم", "مطاعم", "محل", "محلات", "وين اكل", "restaurant", "restaurants")):
            missing_slots.append("city_or_governorate")

    # 6. Build hard constraints dict (kept separate from soft persona deltas)
    hard_constraints: Dict[str, Any] = {}
    if offices and primary_intent == "official_contacts":
        hard_constraints["offices"] = offices
        topic_recognised = asks_for_a_number or offices[0] in ("consumer_protection", "ministry_portal")  # all the numbers stay below "الشرطة!"
    says_where = bool(govs or neighborhoods or regions)
    if primary_intent in _MAY_BE_A_TRIP and not neighborhoods and (trip := asks_about_a_trip(all_words, loc_tokens, says_where=says_where or _contains_any_phrase(norm, _SYRIA))):
        hard_constraints["trip"] = trip._asdict()
    if mentions_food_allergy(norm):
        hard_constraints["food_allergy"] = True
    if primary_intent == "dining_discovery" and about_dishes:
        hard_constraints["asks_for_dishes"] = True
    if primary_intent in ("general_syria", "heritage_places") and not says_where and "trip" not in hard_constraints:
        if asks_for_world_heritage(all_words, subject_tokens):
            hard_constraints["sights_of_syria"] = "world_heritage"
        elif (asks_what_to_see_in_syria(all_words, subject_tokens) or first_visit and not names_no_place(all_words)) and not persona_deltas.get("family_kids"):
            hard_constraints["sights_of_syria"] = "where_to_go"
            hard_constraints["names_no_place"] = names_no_place(all_words)
    service = service_not_on_record(all_words, subject_tokens, says_where=says_where, asks_for_nothing_known=primary_intent == "general_syria")
    if service and (primary_intent not in _NOT_ABOUT_WHAT_IS_NEAR or primary_intent == "dining_discovery" and service in IN_A_RESTAURANT and not asks_for_a_restaurant(all_words)) and not (
        service == FLIGHT and primary_intent == "city_commute"  # the city buses go to the airport of Damascus
    ):
        hard_constraints["service_not_on_record"] = service
    elif primary_intent in ("general_syria", "heritage_places", "religious_heritage") and asks_where_to_pray(all_words, subject_tokens):
        hard_constraints["asks_where_to_pray"] = True
    elif primary_intent in _MAY_BE_WHAT_IS_NEAR and not says_where and asks_what_is_near(all_words, subject_tokens):
        hard_constraints["asks_what_is_near"] = True
    if primary_intent in ("general_syria", "heritage_places", "dining_discovery") and (goods := what_to_buy(all_words, subject_tokens)) is not None:
        hard_constraints["goods"] = goods
    if primary_intent == "dining_discovery" and what_to_eat:
        hard_constraints["asks_what_to_eat"] = True
    if primary_intent == "is_it_safe":
        # "هل دمشق والمنطقة الشرقية آمنين؟" is about all of them
        govs = list(dict.fromkeys([*govs, *governorates_of(regions)]))
    if govs:
        hard_constraints["governorate_ids"] = govs
    if regions and set(governorates_of(regions)) <= set(govs):
        hard_constraints["regions"], hard_constraints["region_words"] = regions, sorted(region_words)
        if primary_intent != "is_it_safe":
            # As for the whole country: where travel is not advised, the answer has the warning and no sights
            govs = hard_constraints["governorate_ids"] = [g for g in govs if not is_reference_only(g)]
    if neighborhoods:
        hard_constraints["neighborhoods"] = neighborhoods
    if primary_intent == "money_and_payment":
        hard_constraints["money_topics"] = about_money
    if primary_intent == "visiting_rules":
        hard_constraints["visit_topics"], hard_constraints["places_to_visit"] = about_a_visit, places_to_visit(all_words)
    elif about_a_visit == ["entry"]:
        hard_constraints["asks_about_entry"] = True
    elif asks_for_unknown_rules(all_words):
        hard_constraints["asks_for_unknown_rules"] = True
    if primary_intent != "is_it_safe" and says_safe(norm):
        hard_constraints["asks_if_safe"] = True
    if unknown_places:
        # Search decides whether these words are the name of a place
        hard_constraints["asks_whether_to_go_to"] = unknown_places
        hard_constraints["safety_topics"] = topics_for_a_traveler(norm)
    if primary_intent not in _SAY_IT_THEMSELVES and (not_on_record := asks_what_is_not_on_record(all_words)):
        hard_constraints["asks_what_is_not_on_record"] = not_on_record
    if primary_intent in _SERVICES and asks_for_cards(norm):
        hard_constraints["asks_for_cards"] = True
    if primary_intent == "is_it_safe":
        hard_constraints["safety_topics"] = about_safety
        hard_constraints["asks_for_news"] = asks_for_news(norm)
        hard_constraints["asks_whether_to_go"] = unknown_places is not None
        hard_constraints["whole_country"] = not govs and _contains_any_phrase(norm, _SYRIA)
    if food_categories:
        hard_constraints["food_categories"] = food_categories
    if faith_traditions:
        hard_constraints["faith_traditions"] = faith_traditions
    for k in ("family_kids", "smoke_free_required", "accessible", "solar_24h", "vegetarian_friendly"):
        if persona_deltas.get(k):
            hard_constraints[k] = True
    if primary_intent == "medical_wellness":
        hard_constraints["require_license_verified"] = True
        hard_constraints["disclaimer_required"] = True

    stay_wishes = find_wishes(norm) if primary_intent == "stays" else []
    if stay_wishes:
        # A pool is a condition of the search, not its subject: "فندق بولمان الشهباء فيه مسبح؟" is about that hotel
        subject_tokens = _extract_subject_tokens(without_wishes(norm), without_wishes(stripped), loc_tokens)

    return QueryFrame(
        primary_intent=primary_intent,
        secondary_intents=secondary_intents,
        entity_resolution_type=entity_type,
        governorate_ids=govs,
        neighborhoods=neighborhoods,
        subject_tokens=subject_tokens,
        food_categories=food_categories,
        faith_traditions=faith_traditions,
        named_entity_candidate=named_entity,
        inferred_persona_deltas=persona_deltas,
        hard_constraints=hard_constraints,
        missing_required_slots=missing_slots,
        needs_clarification=bool(missing_slots),
        confidence=confidence,
        topic_recognised=topic_recognised,
        stay_wishes=stay_wishes,
        route_reason=route_reason,
    )


def analyze_message(
    raw_text: str,
    *,
    dialect_hint: Optional[str] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
) -> Tuple[NormalizedTurn, QueryFrame]:
    """Convenience end-to-end Phase A call: `raw_text -> (NormalizedTurn, QueryFrame)`."""
    turn = process_ingress(raw_text, dialect_hint=dialect_hint, lat=lat, lon=lon)
    frame = parse_query_frame(turn)
    return turn, frame
