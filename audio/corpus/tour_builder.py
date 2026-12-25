"""Geo-fenced offline audio-tour manifest builder from curated walking tours."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from content.validate import load_content_dir

DEFAULT_CONTENT_DIR = Path(__file__).resolve().parents[2] / "data" / "content"
DEFAULT_TRIGGER_RADIUS_M = 45


def build_audio_tour_manifest(
    content_dir: Path | str = DEFAULT_CONTENT_DIR,
    trigger_radius_m: int = DEFAULT_TRIGGER_RADIUS_M,
    codec: str = "opus_16kbps_ogg",
) -> Dict[str, Any]:
    """Generate a PWA-ready geo-fenced audio-tour manifest for all curated walking tours."""
    _, tours, errors = load_content_dir(content_dir)
    if errors:
        raise ValueError(f"Content validation errors while building audio tour manifest: {errors}")

    tour_entries: List[Dict[str, Any]] = []
    for tour in tours:
        waypoints: List[Dict[str, Any]] = []
        for stop in tour.stops:
            clip_id = f"{tour.id}_stop_{stop.order:02d}"
            waypoints.append(
                {
                    "clip_id": clip_id,
                    "order": stop.order,
                    "place_id": stop.place_id,
                    "title_ar": stop.title_ar,
                    "title_en": stop.title_en,
                    "lat": stop.lat,
                    "lon": stop.lon,
                    "trigger_radius_m": trigger_radius_m,
                    "dwell_minutes": stop.dwell_minutes,
                    "audio_asset_ar": f"audio/tours/{tour.id}/{clip_id}_ar.ogg",
                    "audio_asset_en": f"audio/tours/{tour.id}/{clip_id}_en.ogg",
                    "script_ar": stop.audio_script_ar,
                    "script_en": stop.audio_script_en,
                }
            )
        tour_entries.append(
            {
                "tour_id": tour.id,
                "title_ar": tour.title_ar,
                "title_en": tour.title_en,
                "governorate": tour.governorate,
                "duration_minutes": tour.duration_minutes,
                "distance_km": tour.distance_km,
                "waypoint_count": len(waypoints),
                "waypoints": waypoints,
            }
        )

    return {
        "schema_version": 1,
        "codec": codec,
        "max_clip_kb_budget": 50,
        "default_trigger_radius_m": trigger_radius_m,
        "tour_count": len(tour_entries),
        "tours": tour_entries,
    }
