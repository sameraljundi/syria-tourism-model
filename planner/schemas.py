"""Typed Pydantic v2 schemas for deterministic multi-day Syria itineraries."""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class TripRequest(BaseModel):
    """Input parameters for deterministic journey planning."""

    governorates: List[str] = Field(default_factory=lambda: ["Damascus"])
    days: int = Field(default=2, ge=1, le=14)
    start_date: Optional[date] = None
    pace: Literal["relaxed", "balanced", "packed"] = "balanced"
    interests: List[str] = Field(default_factory=list)
    require_solar_24h: bool = False
    pay_on_arrival: bool = True
    include_initiatives: bool = True
    language: Literal["ar", "en", "bilingual"] = "bilingual"


class TripStop(BaseModel):
    """A single scheduled stop inside a TripDay."""

    place_id: str
    name_ar: str
    name_en: str
    governorate: str
    category: str
    lat: float
    lon: float
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    dwell_minutes: int = Field(..., ge=10, le=480)
    travel_minutes_from_prev: int = Field(default=0, ge=0)
    travel_km_from_prev: float = Field(default=0.0, ge=0.0)
    unesco_status: str = "none"
    notes_ar: str = ""
    notes_en: str = ""


class TripStayOption(BaseModel):
    """Recommended stay paired with a trip day."""

    name_ar: str
    name_en: str
    governorate: str
    stay_type: str = "guesthouse"
    solar_24h: bool = False
    pay_on_arrival: bool = True


class TripDay(BaseModel):
    """One day of a multi-day itinerary."""

    day_number: int = Field(..., ge=1)
    date_iso: Optional[str] = None
    weekday: Optional[str] = None
    governorate: str
    stops: List[TripStop] = Field(default_factory=list)
    stay: Optional[TripStayOption] = None
    total_drive_minutes: int = Field(default=0, ge=0)
    total_distance_km: float = Field(default=0.0, ge=0.0)
    advisories: List[str] = Field(default_factory=list)


class TripPlan(BaseModel):
    """Complete deterministic itinerary with validation status."""

    title_ar: str
    title_en: str
    days: List[TripDay] = Field(default_factory=list)
    initiatives: List[Dict[str, Any]] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    feasible: bool = True


class FeasibilityReport(BaseModel):
    """Result of deterministic itinerary feasibility validation."""

    feasible: bool
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    total_stops: int = 0
    total_drive_minutes: int = 0
