"""Deterministic safety rules: emergencies and area warnings."""

from core.safety.areas import (
    EMERGENCY_NUMBERS,
    EMERGENCY_NUMBERS_FIRST,
    FOOD_ALLERGY,
    NOT_KNOWN_IF_CARDS,
    NOT_KNOWN_IF_SAFE,
    NOT_KNOWN_RULES,
    OTHER_LANGUAGE,
    AreaAdvisory,
    add_advisories,
    advisories_for,
    is_reference_only,
    mentions_food_allergy,
    no_bridge_photos,
)
from core.safety.emergency import (
    EmergencyMatch,
    asks_something,
    calls_for_help,
    detect_emergency,
    emergency_reply,
    tells_what_happened,
)

__all__ = [
    "EMERGENCY_NUMBERS",
    "EMERGENCY_NUMBERS_FIRST",
    "FOOD_ALLERGY",
    "NOT_KNOWN_IF_CARDS",
    "NOT_KNOWN_IF_SAFE",
    "NOT_KNOWN_RULES",
    "OTHER_LANGUAGE",
    "AreaAdvisory",
    "EmergencyMatch",
    "add_advisories",
    "advisories_for",
    "asks_something",
    "calls_for_help",
    "detect_emergency",
    "emergency_reply",
    "is_reference_only",
    "no_bridge_photos",
    "mentions_food_allergy",
    "tells_what_happened",
]
