"""Pydantic v2 v3-vertical schemas for Batch P0 & P1 curated packs (`content.schema_v3`).

Validates:
- `CulinaryDistrictRecord` (Batch P0 / Folder 22)
- `EveningCultureRecord` (Batch P0 / Folder 23)
- `FaithHeritageRecord` (Batch P0 / Folder 24)
- `MedicalLogisticsGuideRecord` (Batch P1 — non-clinical logistics & thermal wellness)
- `MedicalFacilityVerifiedRecord` (Batch P1 — HARD 90-day licensing TTL gate)
"""

from __future__ import annotations

from datetime import date
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from content.schema import CANONICAL_DIALECT_CLUSTERS, CANONICAL_GOVERNORATES


def _check_gov(v: str) -> str:
    if v not in CANONICAL_GOVERNORATES:
        raise ValueError(f"Unknown governorate '{v}'; expected one of {CANONICAL_GOVERNORATES}")
    return v


def _check_region(v: str) -> str:
    if v == "aleppian":
        raise ValueError("Forbidden legacy spelling 'aleppian'; use canonical 'aleppine'")
    if v not in CANONICAL_DIALECT_CLUSTERS:
        raise ValueError(f"Unknown region_cluster '{v}'; expected one of {CANONICAL_DIALECT_CLUSTERS}")
    return v


class BaseV3Record(BaseModel):
    """Common attribution, freshness, and Contextual Retrieval fields."""

    id: str = Field(..., pattern=r"^[a-zA-Z0-9_-]+$")
    name_ar: str = Field(..., min_length=2)
    name_en: str = Field(..., min_length=2)
    governorate: str
    region_cluster: str
    summary_ar: str = Field(..., min_length=10)
    summary_en: str = Field(..., min_length=10)
    contextual_header_ar: Optional[str] = None
    contextual_header_en: Optional[str] = None
    trust_tier: str = Field(default="verified_t2")
    verification_status: str = Field(default="needs_field_check")
    verified_at: Optional[date] = None
    expires_at: Optional[date] = None
    source_urls: List[str] = Field(default_factory=list)

    @field_validator("governorate")
    @classmethod
    def _val_gov(cls, v: str) -> str:
        return _check_gov(v)

    @field_validator("region_cluster")
    @classmethod
    def _val_reg(cls, v: str) -> str:
        return _check_region(v)


class CulinaryDistrictRecord(BaseV3Record):
    specialties: List[str] = Field(default_factory=list)
    vibe: List[str] = Field(default_factory=list)
    budget_tier: List[str] = Field(default_factory=list)
    family_friendly: Optional[bool] = None
    smoke_free_options: Optional[bool] = None
    best_time_of_day: List[str] = Field(default_factory=list)
    live_directory_url: str = Field(default="https://syrian.zone/mishwar")


class EveningCultureRecord(BaseV3Record):
    record_kind: str = Field(default="evening_zone")
    vibe: List[str] = Field(default_factory=list)
    smoke_free_family_section: Optional[bool] = None
    best_time_of_day: List[str] = Field(default_factory=list)


class FaithHeritageRecord(BaseV3Record):
    faith_tradition: Literal["islamic", "christian", "jewish", "druze_other"]
    etiquette_ar: str = ""
    etiquette_en: str = ""
    conservation_status: Optional[str] = None
    public_access_status: Optional[str] = None


class MedicalFacilityVerifiedRecord(BaseV3Record):
    """HARD SAFETY GATE: unverified or expired (>90 days) clinics are NEVER promoted."""

    specialty: Literal["dental", "ophthalmology", "general_checkup", "dermatology", "thermal_wellness", "rehabilitation"]
    licensing_authority: str = Field(..., min_length=3)
    license_id: str = Field(..., min_length=2)
    verified_by_human: bool = False
    disclaimer_required: bool = True

    @model_validator(mode="after")
    def _enforce_90_day_ttl(self) -> "MedicalFacilityVerifiedRecord":
        if self.verification_status == "license_verified":
            if not self.verified_by_human:
                raise ValueError("license_verified medical facility requires verified_by_human=True")
            if not self.verified_at or not self.expires_at:
                raise ValueError("license_verified medical facility requires verified_at and expires_at")
            if (self.expires_at - self.verified_at).days > 90:
                raise ValueError("Medical facility TTL cannot exceed 90 days")
        return self


class ActivityRecord(BaseV3Record):
    """Outdoor, hiking, camping, sporting, running, cycling & night-nature activity zones/clubs."""

    activity_category: Literal[
        "hiking",
        "camping",
        "sporting",
        "running",
        "cycling",
        "horseback_riding",
        "climbing_caving",
        "water_coastal_sports",
        "night_nature_stargazing",
    ]
    setting_types: List[str] = Field(default_factory=list)
    difficulty: Literal["easy", "moderate", "challenging"] = "moderate"
    distance_km: Optional[float] = Field(default=None, gt=0.0, le=500.0)
    elevation_gain_m: Optional[int] = Field(default=None, ge=0, le=4000)
    season_months: List[int] = Field(default_factory=list)
    best_time_of_day: List[str] = Field(default_factory=list)
    guide_required: bool = False
    permit_required: bool = False
    water_source_note: Optional[str] = None
    cell_signal_note: Optional[str] = None
    safety_advisory_ar: str = ""
    safety_advisory_en: str = ""
    leave_no_trace_ar: str = ""
    family_friendly: Optional[bool] = None
    accessible: Optional[bool] = None
    organizer_or_community: Optional[str] = None
    official_social_url: Optional[str] = None


class CulturalMusicEventRecord(BaseV3Record):
    """Recurring music, theater, film, gallery, literary & seasonal cultural venues/events."""

    event_category: Literal[
        "music_traditional_tarab",
        "music_live_contemporary",
        "concert_opera_venue",
        "theater_performing_arts",
        "cinema_film_club",
        "art_gallery_exhibition",
        "literary_salon_bookfair",
        "seasonal_cultural_festival",
        "artisan_workshop",
    ]
    is_recurring_or_venue: bool = True
    typical_season_or_cadence_ar: str = ""
    typical_season_or_cadence_en: str = ""
    schedule_verification_note: str = Field(
        default="needs_field_check — verify live dates/tickets before travel"
    )
    time_of_day: List[str] = Field(default_factory=lambda: ["evening"])
    budget_tier: List[str] = Field(default_factory=list)
    family_friendly: Optional[bool] = None
    smoke_free_options: Optional[bool] = None
    live_announcement_url: Optional[str] = None


CrowdLevel = Literal["quiet", "moderate", "busy", "peak_crowded"]


class DayCrowdWindows(BaseModel):
    morning: CrowdLevel = "moderate"
    midday: CrowdLevel = "moderate"
    sunset_evening: CrowdLevel = "busy"
    late_night: CrowdLevel = "quiet"


class DemographicSignalNote(BaseModel):
    """Anonymized, original paraphrased consensus tagged by platform demographic lens."""

    platform: Literal["facebook", "instagram", "telegram", "youtube", "tiktok", "x", "google_maps_api", "first_party_pwa"]
    cohort: Literal[
        "local_families_30_55",
        "urban_youth_18_32",
        "gen_z_16_28",
        "commuters_and_locals",
        "diaspora_and_travelers",
        "outdoor_collectives",
        "mixed_general",
    ]
    sentiment: Literal["positive", "mixed", "caution"]
    consensus_ar: str = Field(..., min_length=10)
    consensus_en: str = Field(..., min_length=10)
    bias_warning: str = ""


class CrowdAndSentimentOverlayRecord(BaseModel):
    """Offline-friendly temporal crowd & demographic-weighted sentiment overlay (Batch P4)."""

    id: str = Field(..., pattern=r"^[a-zA-Z0-9_-]+$")
    target_table: Literal["places", "culinary_districts", "evening_zones", "stays_v2", "faith_sites", "activities"]
    target_id: str = Field(..., min_length=2)
    governorate: str
    region_cluster: str
    osm_id: Optional[str] = None
    google_place_id: Optional[str] = None
    weekday: DayCrowdWindows = Field(default_factory=DayCrowdWindows)
    weekend_thu_fri: DayCrowdWindows = Field(default_factory=DayCrowdWindows)
    seasonal_shift_ar: str = ""
    seasonal_shift_en: str = ""
    demographic_signals: List[DemographicSignalNote] = Field(default_factory=list)
    confidence: Literal["low", "medium", "high"] = "medium"
    verification_status: str = Field(default="needs_field_check")
    verified_at: Optional[date] = None
    expires_at: Optional[date] = None

    @field_validator("governorate")
    @classmethod
    def _val_gov(cls, v: str) -> str:
        return _check_gov(v)

    @field_validator("region_cluster")
    @classmethod
    def _val_reg(cls, v: str) -> str:
        return _check_region(v)


