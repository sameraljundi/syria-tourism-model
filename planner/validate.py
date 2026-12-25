"""Deterministic feasibility validator for Syria itineraries."""

from __future__ import annotations

from typing import Dict, List, Optional

from content.schema import RichPlaceContent
from planner.schemas import FeasibilityReport, TripPlan

MAX_WARN_DRIVE_MINUTES_PER_DAY = 240
MAX_HARD_DRIVE_MINUTES_PER_DAY = 360


def validate_itinerary(
    plan: TripPlan,
    content_places: Optional[Dict[str, RichPlaceContent]] = None,
) -> FeasibilityReport:
    """Audit a TripPlan for driving limits, closed days, time ordering, and safety advisories."""
    errors: List[str] = []
    warnings: List[str] = list(plan.warnings)
    total_stops = 0
    total_drive = 0

    if not plan.days:
        errors.append("Itinerary must contain at least one day")

    for day in plan.days:
        total_drive += day.total_drive_minutes
        if day.total_drive_minutes > MAX_HARD_DRIVE_MINUTES_PER_DAY:
            errors.append(
                f"Day {day.day_number}: driving time {day.total_drive_minutes}m exceeds {MAX_HARD_DRIVE_MINUTES_PER_DAY}m limit"
            )
        elif day.total_drive_minutes > MAX_WARN_DRIVE_MINUTES_PER_DAY:
            warnings.append(
                f"Day {day.day_number}: heavy driving day ({day.total_drive_minutes}m)"
            )

        if not day.stops:
            warnings.append(f"Day {day.day_number} ({day.governorate}): no stops scheduled")
            continue

        total_stops += len(day.stops)
        for stop in day.stops:
            if stop.start_time >= stop.end_time:
                errors.append(
                    f"Day {day.day_number} stop '{stop.place_id}': start_time {stop.start_time} >= end_time {stop.end_time}"
                )

            if content_places and stop.place_id in content_places and day.weekday:
                rich = content_places[stop.place_id]
                if day.weekday in rich.opening_hours.closed_days:
                    errors.append(
                        f"Day {day.day_number} ({day.weekday}): '{stop.name_en}' is closed on {day.weekday}"
                    )

            if "palmyra" in stop.place_id.lower() or "tadmur" in stop.place_id.lower():
                if not any("guide" in adv.lower() or "دليل" in adv for adv in day.advisories):
                    warnings.append(
                        f"Day {day.day_number}: Palmyra/Tadmur stop should carry a licensed-guide advisory"
                    )

    return FeasibilityReport(
        feasible=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        total_stops=total_stops,
        total_drive_minutes=total_drive,
    )
