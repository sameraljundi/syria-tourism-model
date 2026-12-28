"""The 14 Syrian governorates: canonical id -> (Arabic name, English name)."""

from __future__ import annotations

from typing import Dict, Tuple

GOVERNORATE_NAMES: Dict[str, Tuple[str, str]] = {
    "damascus": ("دمشق", "Damascus"),
    "rif_dimashq": ("ريف دمشق", "Rif Dimashq"),
    "aleppo": ("حلب", "Aleppo"),
    "homs": ("حمص", "Homs"),
    "hama": ("حماة", "Hama"),
    "latakia": ("اللاذقية", "Latakia"),
    "tartus": ("طرطوس", "Tartus"),
    "idlib": ("إدلب", "Idlib"),
    "daraa": ("درعا", "Daraa"),
    "as_suwayda": ("السويداء", "As-Suwayda"),
    "quneitra": ("القنيطرة", "Quneitra"),
    "deir_ez_zor": ("دير الزور", "Deir ez-Zor"),
    "raqqa": ("الرقة", "Raqqa"),
    "al_hasakah": ("الحسكة", "Al-Hasakah"),
}

NATIONWIDE_NAME: Tuple[str, str] = ("سوريا", "Syria")


def governorate_name(governorate_id: str, *, is_en: bool = False) -> str:
    """Return the traveler-facing name. Anything that is not one governorate reads as Syria."""
    ar, en = GOVERNORATE_NAMES.get(governorate_id, NATIONWIDE_NAME)
    return en if is_en else ar
