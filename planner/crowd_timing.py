"""Crowd-aware timing helpers backed by offline SQLite `crowd_overlays` (Batch P4 / Folder 43).

Respects Syria's Fri-Sat weekend (`friday` / `weekend`) and `sunday_liturgy`
windows for Christian churches and monasteries.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

# Map POIs/categories to canonical archetypes present in `crowd_overlays`
_CATEGORY_TO_ARCHETYPE: Dict[str, Tuple[str, ...]] = {
    "souq": ("souk", "souq", "market"),
    "souq_or_khan": ("souk", "souq", "market", "khan"),
    "museum": ("museum",),
    "museum_palace": ("museum", "palace"),
    "heritage_religious": ("mosque", "church/monastery", "religious"),
    "heritage": ("citadel", "fortress", "archaeological", "ruins"),
    "unesco_heritage": ("citadel", "souk", "ruins", "archaeological"),
    "food_heritage": ("restaurant", "food", "sweets"),
    "food_neighborhood": ("restaurant", "food", "souk"),
    "nature_viewpoint": ("viewpoint", "corniche", "park", "mountain"),
}


def _gov_to_id(gov: str) -> str:
    norm = gov.strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "rural_damascus": "rif_dimashq",
        "sweida": "as_suwayda",
        "hasakah": "al_hasakah",
    }
    return aliases.get(norm, norm)


def lookup_crowd_overlay(
    conn: sqlite3.Connection,
    governorate: str,
    name_en: str,
    name_ar: str,
    category: str = "",
) -> Optional[Dict[str, Any]]:
    """Return the best matching `crowd_overlays` row for a stop, if present."""
    gid = _gov_to_id(governorate)
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM crowd_overlays WHERE governorate_id = ?;",
                (gid,),
            ).fetchall()
        ]
    except sqlite3.OperationalError:
        return None
    if not rows:
        return None

    name_en_l = (name_en or "").lower()
    name_ar_l = (name_ar or "").lower()

    # 1. Exact/token overlap with place_name_or_archetype
    best_row: Optional[Dict[str, Any]] = None
    best_score = 0
    for r in rows:
        label = str(r.get("place_name_or_archetype") or "").lower()
        tokens = [t for t in label.replace("-", " ").split() if len(t) >= 4 and t not in ("area", "quarter", "city", "old", "syria")]
        hits = sum(1 for t in tokens if t in name_en_l)
        if ("mosque" in label and ("جامع" in name_ar_l or "مسجد" in name_ar_l)) or (
            "church" in label and ("كنيسة" in name_ar_l or "دير" in name_ar_l)
        ) or ("souq" in label and "سوق" in name_ar_l):
            hits += 1
        if hits > best_score:
            best_score = hits
            best_row = r
    if best_row is not None and best_score >= 2:
        return best_row

    # 2. Archetype fallback within the same governorate
    preferred = _CATEGORY_TO_ARCHETYPE.get(category.lower(), ())
    if "كنيسة" in name_ar_l or "دير" in name_ar_l or "church" in name_en_l or "monastery" in name_en_l:
        preferred = ("church/monastery",) + preferred
    elif "جامع" in name_ar_l or "مسجد" in name_ar_l or "mosque" in name_en_l:
        preferred = ("mosque",) + preferred
    for arch in preferred:
        for r in rows:
            if arch in str(r.get("archetype") or "").lower():
                return r
    return None


def _select_day_type(day_windows: List[Dict[str, Any]], weekday: Optional[str]) -> Optional[Dict[str, Any]]:
    """Choose the right day regime respecting Syria's Fri-Sat weekend and Sunday liturgy."""
    by_type = {str(d.get("day_type") or "").lower(): d for d in day_windows if isinstance(d, dict)}
    if weekday == "fri" and "friday" in by_type:
        return by_type["friday"]
    if weekday == "sat" and "weekend" in by_type:
        return by_type["weekend"]
    if weekday == "sun" and "sunday_liturgy" in by_type:
        return by_type["sunday_liturgy"]
    return by_type.get("weekday") or (day_windows[0] if day_windows else None)


def format_crowd_advisory(
    overlay: Dict[str, Any],
    weekday: Optional[str] = None,
) -> Tuple[str, str]:
    """Return `(note_ar, note_en)` summarizing quiet/low and peak/high windows."""
    try:
        day_windows = json.loads(overlay.get("day_crowd_windows_json") or "[]")
    except (TypeError, ValueError):
        return "", ""
    if not day_windows:
        return "", ""

    regime = _select_day_type(day_windows, weekday)
    if not regime:
        return "", ""
    windows = regime.get("windows") or []
    quiet = [f"{w.get('start')}-{w.get('end')}" for w in windows if w.get("level") in ("low", "quiet")]
    moderate = [f"{w.get('start')}-{w.get('end')}" for w in windows if w.get("level") == "moderate"]
    peak = [f"{w.get('start')}-{w.get('end')}" for w in windows if w.get("level") in ("high", "peak", "peak_crowded")]

    day_lbl_en = str(regime.get("day_type") or "typical day").replace("_", " ")
    day_lbl_ar = {
        "weekday": "أيام الدوام",
        "friday": "الجمعة",
        "weekend": "عطلة نهاية الأسبوع (الجمعة-السبت)",
        "sunday_liturgy": "قداس الأحد",
    }.get(str(regime.get("day_type") or "").lower(), "الأيام العادية")

    best = quiet or moderate
    if not best and not peak:
        return "", ""

    ar_parts = [f"الازدحام ({day_lbl_ar}):"]
    en_parts = [f"Crowd ({day_lbl_en}):"]
    if best:
        ar_parts.append(f"أهدأ وقت {' / '.join(best[:2])}")
        en_parts.append(f"quietest {' / '.join(best[:2])}")
    if peak:
        ar_parts.append(f"الذروة {' / '.join(peak[:2])}")
        en_parts.append(f"peak {' / '.join(peak[:2])}")
    return " ".join(ar_parts) + " (تقدير مرجعي).", " ".join(en_parts) + " (estimate)."
