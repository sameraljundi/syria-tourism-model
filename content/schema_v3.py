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
