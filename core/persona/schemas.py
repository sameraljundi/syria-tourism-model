"""Typed Pydantic v2 schemas for the on-device Traveler GUM (`core.persona`).

Grounded in Stanford CS329Z Lecture 19:
- **GUM (General User Models, Shaikh et al., UIST 2025):** Confidence-weighted
  natural-language propositions updated via Observe & Audit -> Propose -> Revise.
- **PrivacyLens (Lecture 17):** Sensitive facets (faith heritage, medical/wellness)
  are strictly opt-in, stored on-device only, and wipeable in one call.
- **GUMBO Utility Gate:** Proactive offline nudges fire only when
  `P(tau)*B + (1-P(tau))*(-C_FP) > P(tau)*(-C_FN)`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

BudgetTier = Literal["shoestring", "budget", "mid_range", "boutique_luxury"]
PartyType = Literal["solo", "couple", "family_kids", "seniors_accessible", "friends_group"]
PaceType = Literal["relaxed", "balanced", "packed"]
PropositionSource = Literal["explicit", "implicit_turn", "itinerary_edit"]


class GUMProposition(BaseModel):
    """A single inspectable, confidence-weighted preference proposition."""

    prop_id: str
    dimension: str
    key: str
    value: Any
    statement_ar: str
    statement_en: str
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    evidence_count: int = Field(default=1, ge=1)
    source: PropositionSource = "implicit_turn"
    sensitive_opt_in: bool = False
    updated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )


class TravelerProfile(BaseModel):
    """10-dimension multi-faceted on-device traveler profile (zero server PII)."""

    schema_version: str = "2.0.0"
    # 1. Budget & payment reality
    budget_tier: Optional[BudgetTier] = None
    cash_on_arrival_only: bool = True

    # 2. Party & accessibility
    party_type: Optional[PartyType] = None
    family_kids: bool = False
    smoke_free_required: bool = False
    accessible_required: bool = False

    # 3. Environment / geographic setting weights [0..1]
    environment_weights: Dict[str, float] = Field(
        default_factory=lambda: {
            "cities_urban": 0.5,
            "countryside_villages": 0.5,
            "coastal_islands": 0.5,
            "mountains_highlands": 0.5,
            "desert_badia": 0.5,
        }
    )

    # 4. Culinary & specialty coffee weights [0..1] + dietary hard flags
    culinary_weights: Dict[str, float] = Field(
        default_factory=lambda: {
            "street_food_shawarma": 0.5,
            "traditional_regional_cuisine": 0.5,
            "specialty_coffee_roasteries": 0.5,
            "traditional_cafes_hakawati": 0.5,
            "regional_sweets": 0.5,
        }
    )
    vegetarian_friendly: bool = False
    halal_strict: bool = False

    # 5. Culture & living heritage weights [0..1]
    culture_weights: Dict[str, float] = Field(
        default_factory=lambda: {
            "archaeology_unesco": 0.5,
            "artisan_crafts_souqs": 0.5,
            "architecture_photography": 0.5,
            "music_arts_literature": 0.5,
        }
    )

    # 6. Faith & religious heritage (STRICTLY OPT-IN, ON-DEVICE ONLY)
    faith_opt_in: bool = False
    faith_weights: Dict[str, float] = Field(default_factory=dict)

    # 7. Nature & outdoor adventure weights [0..1]
    nature_weights: Dict[str, float] = Field(
        default_factory=lambda: {
            "hiking_trails": 0.5,
            "camping_stargazing": 0.5,
            "horseback_riding": 0.5,
            "rivers_waterfalls_wildlife": 0.5,
            "eco_volunteering": 0.5,
        }
    )
    max_difficulty: Literal["easy", "moderate", "challenging"] = "challenging"

    # 8. Time-of-day & nightlife weights [0..1]
    time_of_day_weights: Dict[str, float] = Field(
        default_factory=lambda: {
            "early_bird": 0.5,
            "daytime": 0.6,
            "sunset_evening": 0.5,
            "night_social": 0.4,
        }
    )

    # 9. Medical & wellness tourism (STRICTLY OPT-IN, ON-DEVICE ONLY)
    medical_opt_in: bool = False
    medical_specialties: List[str] = Field(default_factory=list)

    # 10. Pace, dialect & Syria-real infrastructure preferences
    pace: PaceType = "balanced"
    dialect: str = "damascene"
    require_solar_24h: bool = False

    # Evolving natural-language GUM propositions (bounded, inspectable, editable)
    propositions: List[GUMProposition] = Field(default_factory=list)
    updated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )


class GUMBOUtilityResult(BaseModel):
    """Decision from the CS329Z L19 GUMBO mixed-initiative interrupt utility gate."""

    should_interrupt: bool
    expected_utility_interrupt: float
    expected_utility_silent: float
    margin: float
    reason: str
