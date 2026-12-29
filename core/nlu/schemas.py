"""Typed Pydantic v2 schemas for deterministic NLU routing (`core.nlu`)."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

QueryIntent = Literal[
    "dining_discovery",
    "specialty_coffee",
    "evening_culture",
    "heritage_places",
    "religious_heritage",
    "stays",
    "city_commute",
    "intercity_transit",
    "trip_planning",
    "outdoor_activity",
    "cultural_music_events",
    "medical_wellness",
    "complaints_audit",
    "official_contacts",
    "money_and_payment",
    "is_it_safe",
    "visiting_rules",
    "general_syria",
    "out_of_scope",
]

EntityResolutionType = Literal[
    "CATEGORY_QUERY",
    "NAMED_ENTITY",
    "LOCATION_OVERVIEW",
    "ROUTE_OR_PLAN",
    "ACTION_OR_SAFETY",
]

FaithTradition = Literal["islamic", "christian", "jewish", "druze_other"]


class NearPlace(BaseModel):
    """A town, quarter or sight that a hotel or restaurant should be near, and how far the nearest one is."""

    name_ar: str
    name_en: str
    nearest_km: Optional[float] = Field(default=None, description="In a straight line, to the nearest place to stay or eat. None if no record says where the place is.")


class QueryFrame(BaseModel):
    """Structured query representation emitted BEFORE retrieval or LLM generation.

    Separates hard location filters (`governorate_ids`, `neighborhoods`) from
    `subject_tokens`, and distinguishes `CATEGORY_QUERY` (e.g. shawarma restaurants)
    from `NAMED_ENTITY` (e.g. a specific restaurant name or landmark).
    """

    primary_intent: QueryIntent
    secondary_intents: List[QueryIntent] = Field(default_factory=list)
    entity_resolution_type: EntityResolutionType
    governorate_ids: List[str] = Field(
        default_factory=list,
        description="Hard spatial filter IDs (never used as standalone BM25 relevance crutch).",
    )
    context_governorate: Optional[str] = Field(
        default=None,
        description="Governorate of the conversation so far. Used when the question itself does not say one.",
    )
    same_name_governorates: List[str] = Field(
        default_factory=list,
        description="Every governorate that has a place with the name asked for, filled during retrieval when the question does not say which.",
    )
    near: List[NearPlace] = Field(
        default_factory=list,
        description="Set during retrieval when the question says where a hotel should be: \"فندق بتدمر\", \"hotel near the citadel\".",
    )
    unknown_kind: str = Field(default="", description="Set during retrieval when a governorate has no recorded sight of the kind asked for, a key of `KINDS`: \"قلاع الحسكة\".")
    unknown_kind_in: List[str] = Field(default_factory=list, description="Those governorates.")
    shown_kind: str = Field(default="", description="The kind that is shown instead, churches for monasteries. Empty if there is none either.")
    stay_wishes: List[str] = Field(default_factory=list, description="What the hotel should have, keys of `WISHES`: \"فندق فيه مسبح\".")
    unknown_wishes: List[str] = Field(default_factory=list, description="Those of them that no record of the hotels shown speaks about, set during retrieval.")
    road: Literal["", "between", "to", "unrecorded", "abroad"] = Field(
        default="",
        description="Set during retrieval for a question about the way: between two places, to one place, "
        "between two places without a recorded road, or out of Syria.",
    )
    neighborhoods: List[str] = Field(default_factory=list)
    subject_tokens: List[str] = Field(
        default_factory=list,
        description="Non-location content tokens driving retrieval subject-match gating.",
    )
    food_categories: List[str] = Field(default_factory=list)
    faith_traditions: List[FaithTradition] = Field(default_factory=list)
    named_entity_candidate: Optional[str] = Field(
        default=None,
        description="Populated ONLY when entity_resolution_type == 'NAMED_ENTITY'.",
    )
    canonical_names: List[str] = Field(
        default_factory=list,
        description="Canonical place/dish names behind spelling variants, filled from `syrian_lexicon` during retrieval.",
    )
    inferred_persona_deltas: Dict[str, Any] = Field(default_factory=dict)
    hard_constraints: Dict[str, Any] = Field(default_factory=dict)
    missing_required_slots: List[str] = Field(default_factory=list)
    needs_clarification: bool = False
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    # False when the message says something the router cannot tie to a travel topic
    topic_recognised: bool = True
    in_other_language: bool = Field(default=False, description="Neither English nor Arabic. Filled during retrieval, which knows the words of the records.")
    has_english_words: bool = Field(default=False, description="Has a word that no other language has, so that an emergency in German is not taken for English.")
    answer_in_english: bool = Field(default=False, description="Written in English, whichever dialect the menu of the app shows.")
    route_reason: str = ""
