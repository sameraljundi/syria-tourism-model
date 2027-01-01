"""Corrective RAG (CRAG) Evidence Gate (`core.crag_gate`).

Hard quality firewall between retrieval and generation (CS329Z Lecture 3 & 17):
- Drops any candidate that matched only by governorate when subject tokens exist.
- Prevents football stadiums/palaces from leaking into dining or coffee answers.
- Distinguishes CATEGORY_DISTRICT_FALLBACK vs UNKNOWN_NAMED_ENTITY cleanly.
- Forces the emergency override & non-clinical disclaimers.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Literal, Set, Tuple

from pydantic import BaseModel, Field

from core.nlu.lexicons import PLACE_KINDS
from core.nlu.schemas import QueryFrame
from core.retrieval.lexicon import BRACKETS_RE, split_words, unjoined_forms
from core.retrieval.sqlite_retriever import RetrievedCandidate, match_tokens

CRAGVerdict = Literal[
    "CORRECT",
    "CATEGORY_DISTRICT_FALLBACK",
    "UNKNOWN_NAMED_ENTITY",
    "CLARIFICATION_NEEDED",
    "SAFETY_OVERRIDE",
    "OUT_OF_SCOPE",
]

_GENERIC_DINING_TOKENS = frozenset({"مطعم", "مطاعم", "اكل", "ماكولات", "فطور", "غداء", "عشاء", "شاورما", "فلافل", "مقهى", "مقاهي", "كافيه"})

_VENUE_HEAD_NOUNS = frozenset({"مطعم", "مقهى", "مقهي", "كافيه", "قهوة", "قهوه", "فندق", "اوتيل", "نزل"})
_VENUE_NAME_WORDS = (*_VENUE_HEAD_NOUNS, "cafe", "coffee", "restaurant", "hotel", "inn")
_VENUE_TABLES = frozenset({"evening_zones", "evidence_rankings", "stays_guide", "stays_v2"})


def _is_venue_record(cand: RetrievedCandidate) -> bool:
    """True for places to eat, drink or sleep."""
    if cand.source_table in _VENUE_TABLES or any(k in cand.category.lower() for k in ("food", "cafe", "restaurant", "hotel")):
        return True
    return any(w in f"{cand.name_ar} {cand.name_en}".lower().split() for w in _VENUE_NAME_WORDS)


def _is_strong_match(cand: RetrievedCandidate, subject_tokens: List[str]) -> bool:
    """The question names the record, the record's name holds a word of the question, or its text holds at least two."""
    if cand.named_in_question:
        return True
    needed = min(2, len(subject_tokens))
    return len(cand.matched_subject_tokens) >= needed or bool(match_tokens(f"{cand.name_ar} {cand.name_en}", subject_tokens))


_PLACE_WORDS = frozenset(split_words(" ".join(PLACE_KINDS))) | {"ساحه", "حي", "شارع", "حاره", "square", "street", "quarter", "neighborhood", "neighbourhood"}


def is_kind_of_place(word: str) -> bool:
    """True for "market", "بسوق" and "الحي"."""
    return any(form.removeprefix("ال") in _PLACE_WORDS for form in (word, *unjoined_forms(word)))


def _bare_forms(words: Iterable[str]) -> Set[str]:
    return {form.removeprefix("ال") for word in words for form in unjoined_forms(word)}


def _named_after(question: str) -> Set[str]:
    """ "الجمعه" in "وين سوق الجمعة؟", "friday" in "Friday market", "cars" in "museum of the cars". Nothing in "قطايف بالسوق القديم"."""
    words = split_words(question)
    found: List[str] = []
    for i, word in enumerate(words):
        if not is_kind_of_place(word):
            continue
        after = next((w for w in words[i + 1:] if w not in ("of", "the")), "")
        if word.isascii():
            found += [after] if words[i + 1:i + 2] == ["of"] else words[max(i - 1, 0):i]
        elif after.startswith("ال") or any(form in _PLACE_WORDS for form in unjoined_forms(word)):
            found.append(after)
    return _bare_forms(filter(None, found))


def _is_no_dish_question(cand: RetrievedCandidate, subject_tokens: List[str], question: str) -> bool:
    """True for a recipe in answer to "سوق الجمعة بدمشق" (a cake for Friday mornings) or "I lost my gold ring" (ring cookies)."""
    if cand.source_table != "dishes" or cand.named_in_question:
        return False
    asked = _bare_forms(split_words(question))
    of_places = _named_after(question)
    matched = {word.removeprefix("ال") for token in cand.matched_subject_tokens for word in split_words(token)}
    says_more = [t for t in subject_tokens if t.removeprefix("ال") in asked - of_places and not is_kind_of_place(t)]
    if of_places and matched & asked <= of_places and not (says_more and matched - asked):  # the dictionary adds "قطايف" to "katayef"
        # "قيمق جبل العرب" has the mountain in its own name
        return not any(is_kind_of_place(word) and word.removeprefix("ال") in asked for word in split_words(cand.name_ar))
    return len(subject_tokens) > 1 and len(matched) == 1 and not match_tokens(BRACKETS_RE.sub(" ", f"{cand.name_ar} {cand.name_en}"), subject_tokens)


def _is_house_of_another_kind(cand: RetrievedCandidate, kind: str) -> bool:
    """True for "فندق المرجة" in answer to "جامع المرجة". A street or a quarter with this name stays: it says where to look."""
    is_house = cand.source_table in ("stays_guide", "stays_v2") or not set(_VENUE_NAME_WORDS).isdisjoint((cand.name_ar or cand.name_en).lower().split())
    return is_house and not cand.named_in_question and not match_tokens(f"{cand.name_ar} {cand.name_en}", [kind])


# Known stable culinary/dining neighborhoods (fallback before full culinary_districts_v1.yaml lands)
_CURATED_DINING_DISTRICTS: Dict[str, Tuple[str, str]] = {
    "aleppo": (
        "أبرز مناطق المطاعم والشاورما في حلب: **العزيزية والموكامبو (شارع الإكسبريس) والجميلية** للشاورما والساندويش والمقاهي الحديثة، و**حي الجديدة ومحيط القلعة** للمطبخ الحلبي التراثي (كباب بالكرز، كبة، محمرة).",
        "Top Aleppo dining zones: **Al-Aziziyah, Al-Mokambo (Express Street), and Al-Jamilieh** for shawarma & cafes, and **Al-Jdeideh / Citadel area** for traditional Aleppine cuisine.",
    ),
    "damascus": (
        "أبرز مناطق المطاعم والأكل الشعبي في دمشق: **الميدان والجزماتية** (شاورما، مشاوي، حلويات)، **سوق الحميدية ودمشق القديمة/القيمرية/باب توما** (تراثي، بوظة بكداش، مقاهي)، و**الشعلان وأبو رمانة** (مطاعم عصرية ومقاهي).",
        "Top Damascus dining zones: **Al-Midan & Jazmatiyeh** (shawarma, grills, sweets), **Old Damascus / Al-Hamidiyah / Qaymariyah / Bab Touma**, and **Shaalan / Abu Rummaneh**.",
    ),
    "hama": (
        "أبرز مناطق الطعام في حماة: **ضفاف العاصي ومحيط النواعير** و**السوق الطويل والحاضر** (البطرش الحموي، المشاوي، حلاوة الجبن).",
        "Top Hama dining zones: **Orontes riverfront around the Norias** and **Long Souq / Al-Hader** (Batrash, grills, Halawat al-Jibn).",
    ),
    "homs": (
        "أبرز مناطق الطعام في حمص: **شارع الحمرا ومحيط السوق القديم** (مطاعم ومقاهي وحلاوة الجبن الحمصية).",
        "Top Homs dining zones: **Al-Hamra Street and Old Souq area** (local dining, cafes, Halawat al-Jibn).",
    ),
    "latakia": (
        "أبرز مناطق الطعام في اللاذقية: **الكورنيش الغربي/البحر** (المأكولات البحرية والسمك المشوي) و**الزراعة والأميركان** للمقاهي والمطاعم العصرية.",
        "Top Latakia dining zones: **West Corniche / Seafront** (seafood) and **Al-Ziraa / American St** for modern dining and cafes.",
    ),
    "tartus": (
        "أبرز مناطق الطعام في طرطوس: **الكورنيش البحري ومرفأ أرواد** (السمك والمأكولات البحرية) و**البلدة القديمة**.",
        "Top Tartus dining zones: **Corniche & Arwad port area** (seafood) and the **Old Quarter**.",
    ),
}


class CRAGDecision(BaseModel):
    """Output of the deterministic CRAG Evidence Gate."""

    verdict: CRAGVerdict
    accepted_candidates: List[RetrievedCandidate] = Field(default_factory=list)
    policy_directives: List[str] = Field(default_factory=list)
    disclosures: List[str] = Field(default_factory=list)
    live_handoff_links: List[Dict[str, str]] = Field(default_factory=list)
    reason: str = ""


def evaluate_evidence(
    frame: QueryFrame,
    candidates: List[RetrievedCandidate],
    question: str = "",
) -> CRAGDecision:
    """Apply strict Subject-Match, safety, and fallback rules before generation."""
    intent = frame.primary_intent

    # 1. Emergency override
    if frame.hard_constraints.get("emergency_service"):
        return CRAGDecision(
            verdict="SAFETY_OVERRIDE",
            accepted_candidates=candidates[:3],
            policy_directives=[
                f"EMERGENCY OVERRIDE: Show the fixed {frame.hard_constraints['emergency_code']} text immediately.",
                "Do NOT attempt diagnosis or treatment advice.",
            ],
            reason=frame.route_reason,
        )

    # 2. Hard out-of-scope
    if intent == "out_of_scope":
        return CRAGDecision(
            verdict="OUT_OF_SCOPE",
            policy_directives=["Refuse foreign trip planning politely; state scope is Syria only."],
            reason="out_of_scope_destination",
        )

    # 3. "What does X mean" questions are answered from the dictionary
    if candidates and all(c.category == "word_meaning" for c in candidates):
        return CRAGDecision(verdict="CORRECT", accepted_candidates=candidates, reason="dictionary_meaning")

    # The facts about a governorate answer "is it safe?" for each place in it
    if intent == "is_it_safe" and not frame.road and any(c.source_table == "traveler_facts" for c in candidates):
        return CRAGDecision(verdict="CORRECT", accepted_candidates=candidates, reason="dated_safety_facts")

    if intent == "visiting_rules":  # without a record when it is about photos of bridges, the travel warning answers that
        return CRAGDecision(verdict="CORRECT", accepted_candidates=candidates, reason="recorded_visiting_rules")

    if "service_not_on_record" in frame.hard_constraints:
        return CRAGDecision(verdict="UNKNOWN_NAMED_ENTITY", reason="service_not_on_record")

    if "sights_of_syria" in frame.hard_constraints and candidates:
        return CRAGDecision(verdict="CORRECT", accepted_candidates=candidates, reason="world_heritage_of_syria")

    if "where" in frame.hard_constraints.get("trip", {}) and candidates:
        return CRAGDecision(verdict="CORRECT", accepted_candidates=candidates, reason="recorded_travel_plans")

    if frame.road == "abroad" and candidates:
        return CRAGDecision(verdict="CORRECT", accepted_candidates=candidates, reason="recorded_border_crossings")

    if frame.hard_constraints.get("lists_markets") and candidates:
        return CRAGDecision(verdict="CORRECT", accepted_candidates=candidates, reason="recorded_markets")

    if frame.hard_constraints.get("asks_for_dishes") and candidates:
        return CRAGDecision(verdict="CORRECT", accepted_candidates=candidates, reason="recorded_dishes")

    # 4. Underspecified turn -> ask clarifying question instead of guessing
    if frame.needs_clarification:
        return CRAGDecision(
            verdict="CLARIFICATION_NEEDED",
            policy_directives=[
                f"Ask one concise clarifying question for missing slots: {frame.missing_required_slots}.",
                "Do NOT dump unrelated landmarks.",
            ],
            reason=f"missing_slots:{','.join(frame.missing_required_slots)}",
        )

    # 5. Medical / wellness tourism (strict non-clinical logistical safety gate)
    if intent == "medical_wellness":
        return CRAGDecision(
            verdict="CATEGORY_DISTRICT_FALLBACK",
            accepted_candidates=[],
            policy_directives=[
                "Provide ONLY logistical travel guidance (stays, recovery planning, documents checklist).",
                "NEVER recommend unverified clinics or invent phone numbers/prices.",
                "ALWAYS include a clear non-clinical disclaimer.",
            ],
            disclosures=[
                "لا يقدّم هذا الدليل تشخيصاً أو استشارة طبية، ولا يعرض حالياً عيادات غير متحقّق من ترخيصها رسمياً.",
            ],
            reason="medical_wellness_licensing_gate",
        )

    # 6. Dining / Specialty Coffee / Evening category discovery
    if intent in ("dining_discovery", "specialty_coffee", "evening_culture") and frame.entity_resolution_type == "CATEGORY_QUERY":
        food_or_dish = [
            c for c in candidates
            if c.source_table in ("evidence_rankings", "culinary_districts", "evening_zones", "dishes")
            or any(k in c.category.lower() for k in ("food", "sweet", "coffee", "cafe", "dining", "evening"))
        ]
        directives = [
            "Treat food/drink terms (e.g. shawarma, falafel, specialty coffee) as a CATEGORY, NEVER as a restaurant name.",
            "NEVER output 'مطعم اسمه «...»' for a food category.",
        ]
        if frame.food_categories:
            directives.append(f"Requested cuisine categories: {', '.join(frame.food_categories)}.")
        disclosures = [
            "لا تتوفر حالياً قائمة تجارية حيّة وموثّقة لأفضل 5 مطاعم أو الأسعار دون إنترنت (لتجنب اقتراح معلومات غير متحقّق منها).",
        ]
        return CRAGDecision(
            verdict="CATEGORY_DISTRICT_FALLBACK",
            accepted_candidates=food_or_dish[:4],
            policy_directives=directives,
            disclosures=disclosures,
            live_handoff_links=[
                {"label": "مشوار — المساحة السورية (syrian.zone/mishwar)", "url": "https://syrian.zone/mishwar"},
            ],
            reason="category_query_no_live_commercial_ranking",
        )

    # 7. Named entity verification gate (e.g. "وين صاير مطعم القمر الأزرق بحلب؟", "قهوه النوفره")
    if frame.entity_resolution_type == "NAMED_ENTITY" and frame.named_entity_candidate:
        # Distinctive tokens from the named entity itself (excluding head noun like مطعم/فندق/مقهى/قهوه/حمام/خان/سوق/كراج)
        entity_words = [
            w for w in frame.named_entity_candidate.split()
            if w not in _GENERIC_DINING_TOKENS and len(w) >= 3
        ]
        _HEAD_NOUNS = {
            "مطعم", "مقهى", "مقهي", "كافيه", "قهوة", "قهوه", "فندق", "اوتيل", "نزل",
            "قلعة", "قلعه", "قصر", "جامع", "مسجد", "دير", "كنيسة", "كنيسه", "كنيس",
            "متحف", "حمام", "خان", "سوق", "كراج", "تكية", "تكيه", "بيمارستان", "برج",
            "نبع", "تل", "معبد", "مسرح", "ضريح", "جزيرة", "جزيره", "شلال", "شلالات",
        }
        distinctive = [w for w in entity_words if w not in _HEAD_NOUNS] or entity_words
        needed = 1 if len(distinctive) <= 1 else min(2, len(distinctive))

        from search_geo.arabic_normalizer import normalize_arabic

        asks_for_venue = frame.named_entity_candidate.split()[0] in _VENUE_HEAD_NOUNS
        names_a_sight = not asks_for_venue and frame.named_entity_candidate.split()[0] in _HEAD_NOUNS
        # Dictionary names of two words or more that stand behind the spelling the traveler used
        canonical = [name for name in frame.canonical_names if len(name.split()) >= 2]
        verified: List[RetrievedCandidate] = []
        for c in candidates:
            # A dish recipe (e.g. قمر الدين) NEVER proves a named restaurant (e.g. مطعم القمر الأزرق) exists!
            if intent in ("dining_discovery", "specialty_coffee", "evening_culture", "stays") and c.source_table == "dishes":
                continue
            # A mosque or a market never proves that a café or restaurant with the same name exists
            if asks_for_venue and not _is_venue_record(c):
                continue
            # Nor does a recipe, a hotel or a restaurant prove that there is a market or a mosque with this name
            if names_a_sight and (_is_no_dish_question(c, frame.subject_tokens, question or frame.named_entity_candidate) or _is_house_of_another_kind(c, frame.named_entity_candidate.split()[0])):
                continue
            name_blob = normalize_arabic(f"{c.name_ar} {c.name_en}", unify_teh_marbuta=True)
            hits = 0
            for w in distinctive:
                nw = normalize_arabic(w, unify_teh_marbuta=True)
                nb = nw[2:] if nw.startswith("ال") and len(nw) >= 4 else nw
                if nw in name_blob or (len(nb) >= 3 and nb in name_blob):
                    hits += 1
            if hits >= needed or c.named_in_question or any(
                all(nw in name_blob for nw in normalize_arabic(name, unify_teh_marbuta=True).split())
                for name in canonical
            ):
                verified.append(c)
        if not verified:
            return CRAGDecision(
                verdict="UNKNOWN_NAMED_ENTITY",
                accepted_candidates=[],
                policy_directives=[
                    f"No verified record exists for named entity '{frame.named_entity_candidate}'.",
                    "Abstain cleanly; do NOT invent address/hours/phones or show unrelated landmarks.",
                ],
                reason=f"unknown_named_entity:{frame.named_entity_candidate}",
            )
        return CRAGDecision(
            verdict="CORRECT",
            accepted_candidates=verified[:4],
            reason="verified_named_entity_match",
        )

    # 8. General Subject-Match Gate (drop city-only irrelevant hits & governorate hubs when subject tokens exist)
    if frame.subject_tokens and intent in ("heritage_places", "religious_heritage", "outdoor_activity", "general_syria", "cultural_music_events"):
        require_head = frame.subject_tokens[0] if any(t in ("حمامات", "حمام", "الحمامات", "الحمام") for t in frame.subject_tokens) else None
        gated = [
            c for c in candidates
            if c.category != "governorate_hub"
            and not _is_no_dish_question(c, frame.subject_tokens, question or " ".join(frame.subject_tokens))
            and (
                c.named_in_question
                or (require_head is not None and require_head in c.matched_subject_tokens)
                or (
                    require_head is None
                    and c.matched_subject_tokens
                    # Everyday sentences share single words with any description, so ask for more than that
                    and (intent != "general_syria" or _is_strong_match(c, frame.subject_tokens))
                )
            )
        ]
        if gated:
            return CRAGDecision(
                verdict="CORRECT",
                accepted_candidates=gated[:4],
                reason="subject_match_gate_passed",
            )
        # Do NOT fall through and dump Damascus governorate hub / Umayyad Mosque / Qasioun!
        return CRAGDecision(
            verdict="UNKNOWN_NAMED_ENTITY",
            accepted_candidates=[],
            policy_directives=[
                f"No verified offline record matched subject tokens: {frame.subject_tokens}.",
                "Abstain honestly; do NOT dump unrelated landmarks from the same city.",
            ],
            reason=f"subject_match_gate_rejected_city_only_hits:{','.join(frame.subject_tokens[:4])}",
        )

    if candidates:
        return CRAGDecision(
            verdict="CORRECT",
            accepted_candidates=candidates[:4],
            reason="domain_table_verified_match",
        )

    return CRAGDecision(
        verdict="UNKNOWN_NAMED_ENTITY",
        accepted_candidates=[],
        policy_directives=["No verified offline record found; abstain honestly without hallucinating."],
        reason="zero_candidates_after_retrieval",
    )


def get_curated_dining_district_note(governorate_ids: List[str], *, is_en: bool = False) -> str:
    notes = [_CURATED_DINING_DISTRICTS[gid] for gid in governorate_ids if gid in _CURATED_DINING_DISTRICTS]
    return "\n".join(note[1] if is_en else note[0] for note in notes[:2])
