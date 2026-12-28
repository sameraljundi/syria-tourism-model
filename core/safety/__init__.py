"""Deterministic safety rules: emergencies and area warnings."""

from core.safety.areas import EMERGENCY_NUMBERS, AreaAdvisory, add_advisories, advisories_for, is_reference_only
from core.safety.emergency import EmergencyMatch, detect_emergency, emergency_reply

__all__ = [
    "EMERGENCY_NUMBERS",
    "AreaAdvisory",
    "EmergencyMatch",
    "add_advisories",
    "advisories_for",
    "detect_emergency",
    "emergency_reply",
    "is_reference_only",
]
