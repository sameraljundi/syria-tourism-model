"""Deterministic validator for rich YAML content packs and walking tours."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml
from pydantic import ValidationError

from content.schema import RichPlaceContent, WalkingTour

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
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            errors.append(f"{path.name}: YAML parse error: {exc}")
            continue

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
                tours.append(WalkingTour.model_validate(item))
            except ValidationError as exc:
                errors.append(f"{path.name}: walking_tours[{idx}] validation failed: {exc}")

    return places, tours, errors


def validate_content_dir(
    content_dir: Path | str,
    reference_date: Optional[date] = None,
) -> ValidationReport:
    """Validate schemas, coordinate bounds, duplicate IDs, PII leaks, and volatile TTLs."""
    ref_date = reference_date or date.today()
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

        # Offline WebP thumbnail budget check when local asset exists
        for img in place.images:
            candidate = Path(content_dir) / img.path
            if candidate.exists() and candidate.stat().st_size > _MAX_WEBP_BYTES:
                report.errors.append(
                    f"{place.id}.images[{img.path}]: exceeds 40 KB offline budget ({candidate.stat().st_size} bytes)"
                )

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
