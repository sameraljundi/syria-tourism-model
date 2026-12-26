"""On-device Traveler GUM engine: observe/audit/revise, alignment scoring, GUMBO & PrivacyLens."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from core.nlu.schemas import QueryFrame
from core.persona.schemas import GUMBOUtilityResult, GUMProposition, TravelerProfile

MAX_PROPOSITIONS = 20
_DIFFICULTY_RANK = {"easy": 1, "moderate": 2, "challenging": 3}
_BUDGET_RANK = {"shoestring": 1, "budget": 2, "mid_range": 3, "boutique_luxury": 4}
_SENSITIVE_DIMENSIONS = frozenset({"faith", "medical"})


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create_default_profile(dialect: str = "damascene") -> TravelerProfile:
    """Create a neutral, privacy-clean on-device TravelerProfile."""
    return TravelerProfile(dialect=dialect)


def _upsert_proposition(
    profile: TravelerProfile,
    *,
    dimension: str,
    key: str,
    value: Any,
    statement_ar: str,
    statement_en: str,
    source: str = "implicit_turn",
    base_confidence: float = 0.72,
    sensitive_opt_in: bool = False,
) -> bool:
    """Retrieve-and-revise a GUM proposition (merge confidence on repeat, cap list size)."""
    if dimension in _SENSITIVE_DIMENSIONS and not sensitive_opt_in:
        return False

    prop_id = f"{dimension}:{key}"
    now = _now_iso()
    for prop in profile.propositions:
        if prop.prop_id == prop_id:
            if source == "explicit":
                prop.value = value
                prop.statement_ar = statement_ar
                prop.statement_en = statement_en
                prop.confidence = 1.0
                prop.source = "explicit"
                prop.evidence_count += 1
            else:
                prop.value = value
                prop.evidence_count += 1
                # Diminishing-returns Bayesian-like confidence lift capped at 0.96
                prop.confidence = round(min(0.96, prop.confidence + 0.12 * (1.0 - prop.confidence)), 3)
            prop.updated_at = now
            profile.updated_at = now
            return True

    if len(profile.propositions) >= MAX_PROPOSITIONS:
        # Evict lowest-confidence non-explicit proposition
        evict_idx = min(
            range(len(profile.propositions)),
            key=lambda i: (1 if profile.propositions[i].source == "explicit" else 0, profile.propositions[i].confidence),
        )
        if profile.propositions[evict_idx].source != "explicit":
            profile.propositions.pop(evict_idx)
        else:
            return False

    profile.propositions.append(
        GUMProposition(
            prop_id=prop_id,
            dimension=dimension,
            key=key,
            value=value,
            statement_ar=statement_ar,
            statement_en=statement_en,
            confidence=1.0 if source == "explicit" else round(base_confidence, 3),
            evidence_count=1,
            source=source,  # type: ignore[arg-type]
            sensitive_opt_in=sensitive_opt_in,
            updated_at=now,
        )
    )
    profile.updated_at = now
    return True


def _boost_weight(bucket: Dict[str, float], key: str, delta: float = 0.22) -> None:
    if key in bucket:
        bucket[key] = round(min(1.0, bucket[key] + delta), 3)
    else:
        bucket[key] = round(min(1.0, 0.5 + delta), 3)


def observe_and_revise(
    profile: TravelerProfile,
    frame: QueryFrame,
    *,
    allow_sensitive_persist: Optional[bool] = None,
) -> List[str]:
    """CS329Z L19 GUM loop: Observe & Audit -> Propose -> Retrieve -> Revise.

    Contextual-integrity rule (PrivacyLens):
    - Faith heritage and medical traits are persisted ONLY when the user explicitly
      opted in (`profile.faith_opt_in` / `profile.medical_opt_in` or explicit override).
    """
    applied: List[str] = []
    deltas = frame.inferred_persona_deltas

    # 1. Budget
    if deltas.get("budget_tier"):
        tier = deltas["budget_tier"]
        profile.budget_tier = tier
        if _upsert_proposition(
            profile,
            dimension="budget",
            key="tier",
            value=tier,
            statement_ar=f"يفضل ميزانية سفر من فئة: {tier}",
            statement_en=f"Prefers {tier} travel budget",
        ):
            applied.append(f"budget:{tier}")

    # 2. Party / family / smoke-free / accessibility
    if deltas.get("family_kids"):
        profile.family_kids = True
        profile.party_type = "family_kids"
        if _upsert_proposition(
            profile,
            dimension="party",
            key="family_kids",
            value=True,
            statement_ar="يسافر مع العائلة/الأطفال ويفضّل الأماكن العائلية الآمنة",
            statement_en="Traveling with family/children; prefers family-friendly venues",
            base_confidence=0.88,
        ):
            applied.append("party:family_kids")

    if deltas.get("smoke_free_required"):
        profile.smoke_free_required = True
        if _upsert_proposition(
            profile,
            dimension="party",
            key="smoke_free_required",
            value=True,
            statement_ar="يفضل الأماكن الخالية من التدخين والأرجيلة",
            statement_en="Requires smoke-free / shisha-free seating",
            base_confidence=0.90,
        ):
            applied.append("party:smoke_free_required")

    if deltas.get("accessible"):
        profile.accessible_required = True
        profile.max_difficulty = "easy"
        if _upsert_proposition(
            profile,
            dimension="party",
            key="accessible_required",
            value=True,
            statement_ar="يحتاج مسارات ميسّرة وسهلة الوصول",
            statement_en="Needs accessible, step-friendly routes",
            base_confidence=0.90,
        ):
            applied.append("party:accessible_required")

    if deltas.get("vegetarian_friendly"):
        profile.vegetarian_friendly = True
        applied.append("diet:vegetarian_friendly")

    if deltas.get("solar_24h"):
        profile.require_solar_24h = True
        if _upsert_proposition(
            profile,
            dimension="stays",
            key="solar_24h",
            value=True,
            statement_ar="يفضل الإقامات المزودة بطاقة شمسية/كهرباء 24 ساعة",
            statement_en="Prefers stays with 24h solar/backup power",
            base_confidence=0.86,
        ):
            applied.append("stays:solar_24h")

    # 3. Environment settings
    for setting in deltas.get("setting_types", []):
        _boost_weight(profile.environment_weights, setting, delta=0.20)
        applied.append(f"setting:{setting}")

    # 4. Food & specialty coffee
    if frame.primary_intent == "specialty_coffee":
        _boost_weight(profile.culinary_weights, "specialty_coffee_roasteries", delta=0.28)
        if _upsert_proposition(
            profile,
            dimension="food_coffee",
            key="specialty_coffee",
            value=True,
            statement_ar="مهتم بالقهوة المختصة والمحامص المحلية",
            statement_en="Interested in specialty coffee and local roasteries",
            base_confidence=0.82,
        ):
            applied.append("food_coffee:specialty_coffee")
    elif frame.food_categories:
        if "shawarma" in frame.food_categories or "falafel" in frame.food_categories:
            _boost_weight(profile.culinary_weights, "street_food_shawarma", delta=0.22)
        if "sweets" in frame.food_categories or "ice_cream" in frame.food_categories:
            _boost_weight(profile.culinary_weights, "regional_sweets", delta=0.22)
        if "traditional_syrian" in frame.food_categories or "kibbeh" in frame.food_categories:
            _boost_weight(profile.culinary_weights, "traditional_regional_cuisine", delta=0.22)
        applied.append(f"food_categories:{','.join(frame.food_categories)}")

    # 5. Evening / night culture
    if frame.primary_intent == "evening_culture" or deltas.get("time_of_day") == "evening_night":
        _boost_weight(profile.time_of_day_weights, "sunset_evening", delta=0.20)
        _boost_weight(profile.time_of_day_weights, "night_social", delta=0.20)
        applied.append("time:evening_night")

    # 6. Outdoor / hiking / camping
    if frame.primary_intent == "outdoor_activity":
        _boost_weight(profile.nature_weights, "hiking_trails", delta=0.20)
        applied.append("nature:outdoor_activity")

    # 7. Sensitive traits — strict PrivacyLens opt-in gate!
    faith_allowed = profile.faith_opt_in if allow_sensitive_persist is None else allow_sensitive_persist
    if frame.faith_traditions and faith_allowed:
        profile.faith_opt_in = True
        for trad in frame.faith_traditions:
            _boost_weight(profile.faith_weights, trad, delta=0.25)
            _upsert_proposition(
                profile,
                dimension="faith",
                key=trad,
                value=True,
                statement_ar=f"مهتم بالتراث الديني ({trad}) [محلي باختيار المستخدم]",
                statement_en=f"Interested in {trad} religious heritage [opt-in local]",
                sensitive_opt_in=True,
                base_confidence=0.80,
            )
            applied.append(f"faith:{trad}")

    med_allowed = profile.medical_opt_in if allow_sensitive_persist is None else allow_sensitive_persist
    if frame.primary_intent == "medical_wellness" and med_allowed:
        profile.medical_opt_in = True
        _upsert_proposition(
            profile,
            dimension="medical",
            key="logistics_interest",
            value=True,
            statement_ar="يبحث عن معلومات لوجستية للسياحة العلاجية أو الاستشفائية [محلي باختيار المستخدم]",
            statement_en="Exploring medical/wellness travel logistics [opt-in local]",
            sensitive_opt_in=True,
            base_confidence=0.80,
        )
        applied.append("medical:logistics_interest")

    profile.updated_at = _now_iso()
    return applied


def score_item_alignment(
    profile: TravelerProfile,
    item: Dict[str, Any],
) -> Tuple[float, List[str]]:
    """Score how well a POI/district/stay/tour matches `profile`.

    Returns `(-1.0, [violation_reason])` when a HARD constraint is violated
    (caller should exclude the item). Otherwise returns `(score [0..1], matched_reasons)`.
    """
    reasons: List[str] = []

    # --- Hard Constraints (prune before ranking) ---
    if profile.smoke_free_required and item.get("smoke_free_options") is False:
        return -1.0, ["violates:smoke_free_required"]

    if profile.family_kids and item.get("family_friendly") is False:
        return -1.0, ["violates:family_kids"]

    if profile.accessible_required and item.get("accessible") is False:
        return -1.0, ["violates:accessible_required"]

    if profile.require_solar_24h and item.get("power_24h_solar") is False:
        return -1.0, ["violates:require_solar_24h"]

    item_diff = str(item.get("difficulty", "")).lower()
    if item_diff in _DIFFICULTY_RANK:
        if _DIFFICULTY_RANK[item_diff] > _DIFFICULTY_RANK[profile.max_difficulty]:
            return -1.0, [f"violates:max_difficulty({item_diff})"]

    if profile.budget_tier and item.get("budget_tiers"):
        user_rank = _BUDGET_RANK[profile.budget_tier]
        item_ranks = [_BUDGET_RANK[b] for b in item["budget_tiers"] if b in _BUDGET_RANK]
        if item_ranks and min(item_ranks) > user_rank + 1:
            return -1.0, [f"violates:budget_tier({profile.budget_tier})"]

    # --- Soft Weighted Alignment ---
    score = 0.50
    matches = 0

    for setting in item.get("setting_types", []):
        w = profile.environment_weights.get(setting, 0.5)
        if w > 0.55:
            score += 0.14 * (w - 0.5) * 2.0
            matches += 1
            reasons.append(f"setting:{setting}")

    for c_key in item.get("culinary_tags", []):
        w = profile.culinary_weights.get(c_key, 0.5)
        if w > 0.55:
            score += 0.16 * (w - 0.5) * 2.0
            matches += 1
            reasons.append(f"culinary:{c_key}")

    for cult_key in item.get("culture_tags", []):
        w = profile.culture_weights.get(cult_key, 0.5)
        if w > 0.55:
            score += 0.14 * (w - 0.5) * 2.0
            matches += 1
            reasons.append(f"culture:{cult_key}")

    for nat_key in item.get("nature_tags", []):
        w = profile.nature_weights.get(nat_key, 0.5)
        if w > 0.55:
            score += 0.14 * (w - 0.5) * 2.0
            matches += 1
            reasons.append(f"nature:{nat_key}")

    for tod in item.get("best_time_of_day", []):
        w = profile.time_of_day_weights.get(tod, 0.5)
        if w > 0.55:
            score += 0.10 * (w - 0.5) * 2.0
            matches += 1
            reasons.append(f"time:{tod}")

    if profile.faith_opt_in:
        item_faith = item.get("faith_tradition")
        if item_faith and profile.faith_weights.get(item_faith, 0.0) > 0.5:
            score += 0.22
            matches += 1
            reasons.append(f"faith:{item_faith}")

    if profile.family_kids and item.get("family_friendly") is True:
        score += 0.08
        reasons.append("bonus:family_friendly")
    if profile.smoke_free_required and item.get("smoke_free_options") is True:
        score += 0.08
        reasons.append("bonus:smoke_free")
    if profile.vegetarian_friendly and item.get("vegetarian_friendly") is True:
        score += 0.10
        reasons.append("bonus:vegetarian")

    return round(min(1.0, max(0.0, score)), 4), reasons


def evaluate_gumbo_nudge(
    *,
    probability_useful: float,
    benefit: float = 1.0,
    cost_false_positive: float = 0.6,
    cost_false_negative: float = 0.2,
) -> GUMBOUtilityResult:
    """CS329Z L19 GUMBO utility threshold for proactive offline travel nudges.

    Interrupt iff: P(tau) * B + (1 - P(tau)) * (-C_FP) > P(tau) * (-C_FN)
    """
    p = max(0.0, min(1.0, float(probability_useful)))
    eu_interrupt = p * benefit + (1.0 - p) * (-cost_false_positive)
    eu_silent = p * (-cost_false_negative)
    margin = eu_interrupt - eu_silent
    should = margin > 0.0
    return GUMBOUtilityResult(
        should_interrupt=should,
        expected_utility_interrupt=round(eu_interrupt, 4),
        expected_utility_silent=round(eu_silent, 4),
        margin=round(margin, 4),
        reason="utility_positive" if should else "suppress_low_utility",
    )


def wipe_sensitive_traits(profile: TravelerProfile) -> TravelerProfile:
    """PrivacyLens 1-tap wipe of opt-in religious & medical traits."""
    profile.faith_opt_in = False
    profile.faith_weights = {}
    profile.medical_opt_in = False
    profile.medical_specialties = []
    profile.propositions = [
        p for p in profile.propositions if p.dimension not in _SENSITIVE_DIMENSIONS and not p.sensitive_opt_in
    ]
    profile.updated_at = _now_iso()
    return profile


def export_privacy_summary(profile: TravelerProfile) -> Dict[str, Any]:
    """Return a transparent on-device PrivacyLens inspection snapshot."""
    return {
        "storage": "on_device_only",
        "budget_tier": profile.budget_tier,
        "family_kids": profile.family_kids,
        "smoke_free_required": profile.smoke_free_required,
        "accessible_required": profile.accessible_required,
        "faith_opt_in": profile.faith_opt_in,
        "medical_opt_in": profile.medical_opt_in,
        "proposition_count": len(profile.propositions),
        "sensitive_proposition_count": sum(1 for p in profile.propositions if p.sensitive_opt_in),
        "propositions": [p.model_dump() for p in profile.propositions],
    }
