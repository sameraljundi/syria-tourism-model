"""Deterministic validator for rich YAML content packs and walking tours."""

from __future__ import annotations

import hashlib
import json
import re
import struct
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import yaml
from pydantic import ValidationError

from content.schema import RichPlaceContent, WalkingTour

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parents[1] / "data" / "registry" / "syria_entities.json"
_FORBIDDEN_LEGACY_KEYS = ("aleppian",)
_FORBIDDEN_WEBP_CHUNKS = (b"EXIF", b"XMP ")

# Tight Syria geographic bounding box for sanity checks
SYRIA_LAT_BOUNDS = (32.3, 37.4)
SYRIA_LON_BOUNDS = (35.6, 42.4)

# Detect personal Syrian mobile numbers (+963 9xx... or 09xx...) leaked in editorial prose
_SYRIAN_MOBILE_RE = re.compile(r"(?:\+?963[\s-]?9\d{2}|09\d{2})[\s-]?\d{3}[\s-]?\d{3}")
# Detect raw HTML/script injection attempts in YAML text
_UNSAFE_MARKUP_RE = re.compile(r"<\s*script\b|javascript:|on\w+\s*=", re.IGNORECASE)
_MAX_WEBP_BYTES = 40 * 1024  # 40 KB offline thumbnail budget


def _token_jaccard(a: str, b: str) -> float:
    toks_a = set(re.findall(r"\w+", a.lower()))
    toks_b = set(re.findall(r"\w+", b.lower()))
    if not toks_a or not toks_b:
        return 0.0
    return len(toks_a & toks_b) / len(toks_a | toks_b)


@dataclass
class ValidationReport:
    places_loaded: int = 0
    tours_loaded: int = 0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def _load_canonical_unesco_ids(registry_path: Path = DEFAULT_REGISTRY_PATH) -> Set[str]:
    if not registry_path.exists():
        return set()
    data = json.loads(registry_path.read_text(encoding="utf-8"))
    ids = {str(item["id"]) for item in data.get("unesco_inscribed", []) if item.get("id")}
    ids.update(
        str(item["id"]) for item in data.get("unesco_tentative_not_inscribed", []) if item.get("id")
    )
    return ids


def inspect_webp_bytes(data: bytes) -> List[str]:
    """Pure-Python WebP RIFF container inspector (no Pillow dependency).

    Validates:
    - RIFF....WEBP magic header
    - Byte size <= 40 KB offline thumbnail budget
    - Absence of privacy-leaking EXIF or XMP metadata chunks
    """
    issues: List[str] = []
    if len(data) > _MAX_WEBP_BYTES:
        issues.append(f"exceeds 40 KB offline budget ({len(data)} bytes)")
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        issues.append("invalid WebP RIFF header")
        return issues

    offset = 12
    total_len = len(data)
    while offset + 8 <= total_len:
        fourcc = data[offset : offset + 4]
        chunk_size = struct.unpack("<I", data[offset + 4 : offset + 8])[0]
        if fourcc in _FORBIDDEN_WEBP_CHUNKS:
            issues.append(f"contains forbidden metadata chunk '{fourcc.decode('ascii', errors='replace').strip()}'")
        # Chunks are padded to even byte lengths per RIFF spec
        offset += 8 + chunk_size + (chunk_size & 1)
    return issues


def _scan_text_safety(text: str, context: str, errors: List[str]) -> None:
    if _SYRIAN_MOBILE_RE.search(text):
        errors.append(f"{context}: personal Syrian mobile number pattern detected in editorial text")
    if _UNSAFE_MARKUP_RE.search(text):
        errors.append(f"{context}: unsafe HTML/script markup detected")


def load_content_dir(
    content_dir: Path | str,
) -> Tuple[List[RichPlaceContent], List[WalkingTour], List[str]]:
    """Load all *.yaml/*.yml files under content_dir into validated Pydantic models."""
    root = Path(content_dir)
    places: List[RichPlaceContent] = []
    tours: List[WalkingTour] = []
    errors: List[str] = []

    if not root.exists():
        return places, tours, [f"Content directory not found: {root}"]

    for path in sorted(list(root.glob("*.yaml")) + list(root.glob("*.yml"))):
        try:
            raw_text = path.read_text(encoding="utf-8")
            raw = yaml.safe_load(raw_text) or {}
        except yaml.YAMLError as exc:
            errors.append(f"{path.name}: YAML parse error: {exc}")
            continue

        for legacy_key in _FORBIDDEN_LEGACY_KEYS:
            if legacy_key in raw_text:
                errors.append(
                    f"{path.name}: legacy dialect key '{legacy_key}' is forbidden; use 'aleppine'"
                )

        if not isinstance(raw, dict):
            errors.append(f"{path.name}: top-level YAML must be a mapping")
            continue

        for idx, item in enumerate(raw.get("places", []) or []):
            try:
                places.append(RichPlaceContent.model_validate(item))
            except ValidationError as exc:
                errors.append(f"{path.name}: places[{idx}] validation failed: {exc}")

        for idx, item in enumerate(raw.get("walking_tours", []) or []):
            try:
                norm_item = item
                if isinstance(item, dict) and "title_ar" not in item and "name_ar" in item:
                    dur_min = int(round(float(item.get("duration_hours") or 2.0) * 60))
                    raw_stops = item.get("stops") or []
                    per_stop_dwell = max(15, dur_min // max(1, len(raw_stops)))
                    norm_stops = []
                    for s_idx, st in enumerate(raw_stops, start=1):
                        if not isinstance(st, dict):
                            continue
                        norm_stops.append(
                            {
                                "order": int(st.get("order") or s_idx),
                                "place_id": st.get("place_id") or f"{item.get('id', 'tour')}_stop_{s_idx}",
                                "title_ar": st.get("title_ar") or st.get("stop_name_ar") or "",
                                "title_en": st.get("title_en") or st.get("stop_name_en") or "",
                                "lat": st.get("lat"),
                                "lon": st.get("lon"),
                                "dwell_minutes": int(st.get("dwell_minutes") or per_stop_dwell),
                                "audio_script_ar": st.get("audio_script_ar") or "",
                                "audio_script_en": st.get("audio_script_en") or "",
                            }
                        )
                    norm_item = {
                        "id": item.get("id", ""),
                        "governorate": item.get("governorate", ""),
                        "title_ar": item.get("name_ar", ""),
                        "title_en": item.get("name_en", ""),
                        "duration_minutes": dur_min,
                        "distance_km": float(item.get("distance_km") or 0.0),
                        "difficulty": item.get("difficulty") or "easy",
                        "stops": norm_stops,
                    }
                tours.append(WalkingTour.model_validate(norm_item))
            except ValidationError as exc:
                errors.append(f"{path.name}: walking_tours[{idx}] validation failed: {exc}")

    return places, tours, errors


def validate_content_dir(
    content_dir: Path | str,
    reference_date: Optional[date] = None,
    registry_path: Optional[Path] = None,
) -> ValidationReport:
    """Validate schemas, coordinate bounds, duplicate IDs, UNESCO IDs, WebP/SHA-256, PII leaks, and volatile TTLs."""
    ref_date = reference_date or date.today()
    valid_unesco_ids = _load_canonical_unesco_ids(registry_path or DEFAULT_REGISTRY_PATH)
    places, tours, load_errors = load_content_dir(content_dir)
    report = ValidationReport(
        places_loaded=len(places),
        tours_loaded=len(tours),
        errors=list(load_errors),
    )

    seen_place_ids: Dict[str, str] = {}
    for place in places:
        if place.id in seen_place_ids:
            report.errors.append(f"Duplicate place id '{place.id}'")
        seen_place_ids[place.id] = place.name_en

        if not (SYRIA_LAT_BOUNDS[0] <= place.lat <= SYRIA_LAT_BOUNDS[1]):
            report.errors.append(f"{place.id}: lat {place.lat} outside Syria bounds")
        if not (SYRIA_LON_BOUNDS[0] <= place.lon <= SYRIA_LON_BOUNDS[1]):
            report.errors.append(f"{place.id}: lon {place.lon} outside Syria bounds")

        for field_name, text in (
            ("stories.msa", place.stories.msa),
            ("stories.english", place.stories.english),
            ("stories.damascene", place.stories.damascene or ""),
            ("stories.aleppine", place.stories.aleppine or ""),
            ("stories.coastal", place.stories.coastal or ""),
            ("stories.central", place.stories.central or ""),
            ("stories.southern", place.stories.southern or ""),
            ("stories.eastern", place.stories.eastern or ""),
            ("etiquette_ar", place.etiquette_ar),
            ("etiquette_en", place.etiquette_en),
        ):
            if text:
                _scan_text_safety(text, f"{place.id}.{field_name}", report.errors)

        if place.opening_hours.expires_at and place.opening_hours.expires_at < ref_date:
            report.warnings.append(
                f"{place.id}.opening_hours: expired on {place.opening_hours.expires_at.isoformat()}"
            )

        for fact in place.volatile_facts:
            if fact.expires_at < ref_date:
                report.warnings.append(
                    f"{place.id}.volatile_facts[{fact.fact_id}]: expired on {fact.expires_at.isoformat()}"
                )

        if place.unesco_id and valid_unesco_ids and place.unesco_id not in valid_unesco_ids:
            report.errors.append(
                f"{place.id}: unknown unesco_id '{place.unesco_id}' (not in syria_entities.json)"
            )

        # Offline WebP RIFF, EXIF/XMP, <=40 KB budget, and SHA-256 integrity checks
        for img in place.images:
            candidate = Path(content_dir) / img.path
            if candidate.exists():
                raw_bytes = candidate.read_bytes()
                actual_sha = hashlib.sha256(raw_bytes).hexdigest()
                if actual_sha.lower() != img.sha256.lower():
                    report.errors.append(
                        f"{place.id}.images[{img.path}]: sha256 mismatch (expected {img.sha256}, got {actual_sha})"
                    )
                if candidate.suffix.lower() == ".webp":
                    for issue in inspect_webp_bytes(raw_bytes):
                        report.errors.append(f"{place.id}.images[{img.path}]: {issue}")

    # Near-duplicate description detection across places
    for i in range(len(places)):
        for j in range(i + 1, len(places)):
            sim = _token_jaccard(places[i].stories.msa, places[j].stories.msa)
            if sim >= 0.85:
                report.warnings.append(
                    f"Near-duplicate MSA story ({sim:.2f}): {places[i].id} <-> {places[j].id}"
                )

    seen_tour_ids: Dict[str, str] = {}
    for tour in tours:
        if tour.id in seen_tour_ids:
            report.errors.append(f"Duplicate walking tour id '{tour.id}'")
        seen_tour_ids[tour.id] = tour.title_en

        for stop in tour.stops:
            _scan_text_safety(stop.audio_script_ar, f"{tour.id}.stop[{stop.order}].ar", report.errors)
            _scan_text_safety(stop.audio_script_en, f"{tour.id}.stop[{stop.order}].en", report.errors)

    return report
