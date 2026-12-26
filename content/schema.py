"""Pydantic v2 schemas for Syria Tourism v2 rich editorial content and walking tours."""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

CANONICAL_GOVERNORATES: tuple[str, ...] = (
    "Damascus",
    "Rif Dimashq",
    "Aleppo",
    "Homs",
    "Hama",
    "Latakia",
    "Tartus",
    "Idlib",
    "Deir ez-Zor",
    "Raqqa",
    "Al-Hasakah",
    "Daraa",
    "As-Suwayda",
    "Quneitra",
)

VALID_DAYS: tuple[str, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
CANONICAL_DIALECT_CLUSTERS: tuple[str, ...] = (
    "damascene",
    "aleppine",
    "coastal",
    "central",
    "southern",
    "eastern",
)


class TrustTier(str, Enum):
    CANONICAL_T1 = "canonical_t1"
    VERIFIED_T2 = "verified_t2"
    VOLATILE_T3 = "volatile_t3"


class VerificationStatus(str, Enum):
    FIELD_VERIFIED = "field_verified"
    SOURCE_VERIFIED = "source_verified"
    NEEDS_FIELD_CHECK = "needs_field_check"
    EXPIRED = "expired"


class PlaceImage(BaseModel):
    """Offline-ready image metadata with clean attribution and integrity hash."""

    path: str = Field(..., min_length=3)
    credit: str = Field(..., min_length=2)
    license: str = Field(..., min_length=2)
    sha256: str = Field(..., pattern=r"^[a-fA-F0-9]{64}$")
    caption_ar: str = ""
    caption_en: str = ""


class DialectStory(BaseModel):
    """Multilingual and 6-cluster Syrian-dialect narrative (MSA & English required)."""

    msa: str = Field(..., min_length=20, description="Modern Standard Arabic narrative (required fallback)")
    english: str = Field(..., min_length=20, description="English narrative")
    damascene: Optional[str] = Field(default=None, description="Damascene dialect narrative")
    aleppine: Optional[str] = Field(default=None, description="Aleppine dialect narrative")
    coastal: Optional[str] = Field(default=None, description="Coastal Syrian dialect narrative")
    central: Optional[str] = Field(default=None, description="Central (Homs/Hama) dialect narrative")
    southern: Optional[str] = Field(default=None, description="Southern (Hauran/Suwayda) dialect narrative")
    eastern: Optional[str] = Field(default=None, description="Eastern (Euphrates/Jazira) dialect narrative")


class OpeningHours(BaseModel):
    """Versioned opening schedule for deterministic itinerary feasibility."""

    days_open: List[str] = Field(
        default_factory=lambda: ["mon", "tue", "wed", "thu", "sat", "sun"]
    )
    open_time: str = Field(default="09:00", pattern=r"^\d{2}:\d{2}$")
    close_time: str = Field(default="17:00", pattern=r"^\d{2}:\d{2}$")
    closed_days: List[str] = Field(default_factory=list)
    verified_at: Optional[date] = None
    expires_at: Optional[date] = None
    verification_status: VerificationStatus = VerificationStatus.NEEDS_FIELD_CHECK
    source_url: Optional[str] = None
    notes_ar: str = ""
    notes_en: str = ""

    @field_validator("days_open", "closed_days")
    @classmethod
    def _validate_days(cls, values: List[str]) -> List[str]:
        normalized = [v.strip().lower() for v in values]
        for day in normalized:
            if day not in VALID_DAYS:
                raise ValueError(f"Invalid day code '{day}'; expected one of {VALID_DAYS}")
        return normalized

    @model_validator(mode="after")
    def _check_dates(self) -> "OpeningHours":
        if self.verification_status in (
            VerificationStatus.SOURCE_VERIFIED,
            VerificationStatus.FIELD_VERIFIED,
        ):
            if not self.verified_at or not self.expires_at:
                raise ValueError(
                    "opening_hours requires both verified_at and expires_at when "
                    f"verification_status is '{self.verification_status.value}'"
                )
        if self.verified_at and self.expires_at and self.expires_at < self.verified_at:
            raise ValueError("opening_hours.expires_at must be on or after verified_at")
        return self


class VolatileFact(BaseModel):
    """Time-sensitive fact (ticket prices, temporary closures, transit fares) with explicit TTL."""

    fact_id: str = Field(..., min_length=2)
    category: str = Field(..., min_length=2)
    value_ar: str = Field(..., min_length=2)
    value_en: str = Field(..., min_length=2)
    verified_at: date
    expires_at: date
    verification_status: VerificationStatus = VerificationStatus.SOURCE_VERIFIED
    source_url: Optional[str] = None
    source_note: str = Field(default="curated_field_check", min_length=2)

    @model_validator(mode="after")
    def _check_dates(self) -> "VolatileFact":
        if self.expires_at < self.verified_at:
            raise ValueError("expires_at must be on or after verified_at")
        return self


class SeasonalWindow(BaseModel):
    """Seasonal recommendations and local festival calendar."""

    best_months: List[int] = Field(default_factory=lambda: [3, 4, 5, 9, 10, 11])
    avoid_months: List[int] = Field(default_factory=list)
    festival_notes_ar: str = ""
    festival_notes_en: str = ""

    @field_validator("best_months", "avoid_months")
    @classmethod
    def _validate_months(cls, values: List[int]) -> List[int]:
        for m in values:
            if m < 1 or m > 12:
                raise ValueError(f"Month must be 1..12, got {m}")
        return values


class RichPlaceContent(BaseModel):
    """Validated rich editorial record for a Syrian tourism landmark or district."""

    id: str = Field(..., pattern=r"^[a-z0-9_-]+$")
    name_ar: str = Field(..., min_length=2)
    name_en: str = Field(..., min_length=2)
    governorate: str
    lat: float = Field(..., ge=32.0, le=37.6)
    lon: float = Field(..., ge=35.4, le=42.5)
    category: str = Field(..., min_length=2)
    trust_tier: TrustTier = TrustTier.VERIFIED_T2
    unesco_status: str = Field(default="none")
    unesco_id: Optional[str] = Field(default=None, pattern=r"^unesco_[a-z0-9_]+$")
    recommended_dwell_minutes: int = Field(default=60, ge=15, le=480)
    etiquette_ar: str = ""
    etiquette_en: str = ""
    opening_hours: OpeningHours = Field(default_factory=OpeningHours)
    seasonal: SeasonalWindow = Field(default_factory=SeasonalWindow)
    stories: DialectStory
    images: List[PlaceImage] = Field(default_factory=list)
    volatile_facts: List[VolatileFact] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)
    source_urls: List[str] = Field(default_factory=list)
    license: str = Field(default="CC-BY-4.0-Syria-Tourism-Curated")

    @field_validator("governorate")
    @classmethod
    def _validate_governorate(cls, value: str) -> str:
        if value not in CANONICAL_GOVERNORATES:
            raise ValueError(
                f"Unknown governorate '{value}'; expected one of {CANONICAL_GOVERNORATES}"
            )
        return value

    @model_validator(mode="after")
    def _check_tier1_sources(self) -> "RichPlaceContent":
        if self.trust_tier == TrustTier.CANONICAL_T1 and not self.source_urls:
            raise ValueError("canonical_t1 records must include at least one URL in source_urls")
        for url in self.source_urls:
            if not url.startswith(("https://", "http://")):
                raise ValueError(f"source_urls entry must start with http(s)://, got '{url}'")
        return self


class TourStop(BaseModel):
    """Single stop in a curated walking tour with geo-fenced audio script."""

    place_id: str = Field(..., pattern=r"^[a-z0-9_-]+$")
    order: int = Field(..., ge=1)
    title_ar: str = Field(..., min_length=2)
    title_en: str = Field(..., min_length=2)
    lat: float = Field(..., ge=32.0, le=37.6)
    lon: float = Field(..., ge=35.4, le=42.5)
    dwell_minutes: int = Field(..., ge=5, le=240)
    audio_script_ar: str = Field(..., min_length=15)
    audio_script_en: str = Field(..., min_length=15)
    transition_note_ar: str = ""


class WalkingTour(BaseModel):
    """Curated neighborhood walking tour with ordered stops and audio scripts."""

    id: str = Field(..., pattern=r"^[a-z0-9_-]+$")
    title_ar: str = Field(..., min_length=4)
    title_en: str = Field(..., min_length=4)
    governorate: str
    duration_minutes: int = Field(..., ge=15, le=600)
    distance_km: float = Field(..., gt=0.1, le=250.0)
    difficulty: str = Field(default="easy", pattern=r"^(easy|moderate|challenging)$")
    best_time_of_day: str = Field(default="morning")
    stops: List[TourStop] = Field(..., min_length=2)

    @field_validator("governorate")
    @classmethod
    def _validate_governorate(cls, value: str) -> str:
        if value not in CANONICAL_GOVERNORATES:
            raise ValueError(f"Unknown governorate '{value}'")
        return value

    @model_validator(mode="after")
    def _check_stop_order(self) -> "WalkingTour":
        orders = [s.order for s in self.stops]
        if sorted(orders) != list(range(1, len(orders) + 1)):
            raise ValueError("TourStop order values must be contiguous 1..N")
        return self
