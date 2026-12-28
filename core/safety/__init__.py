"""Deterministic safety rules: emergencies and area warnings."""

from core.safety.areas import (
    EMERGENCY_NUMBERS,
    EMERGENCY_NUMBERS_FIRST,
    FOOD_ALLERGY,
    AreaAdvisory,
    add_advisories,
    advisories_for,
    is_reference_only,
    mentions_food_allergy,
)
from core.safety.emergency import (
    EmergencyMatch,
    asks_something,
    detect_emergency,
    emergency_reply,
    tells_what_happened,
)

__all__ = [
    "EMERGENCY_NUMBERS",
    "EMERGENCY_NUMBERS_FIRST",
    "FOOD_ALLERGY",
    "AreaAdvisory",
    "EmergencyMatch",
    "add_advisories",
    "advisories_for",
    "asks_something",
    "detect_emergency",
    "emergency_reply",
    "is_reference_only",
    "mentions_food_allergy",
    "tells_what_happened",
]
