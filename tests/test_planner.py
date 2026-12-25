"""Tests for Phase 2 deterministic journey planner, validator, and exporters."""

from __future__ import annotations

from datetime import date
import xml.etree.ElementTree as ET

from planner import (
    JourneyPlanner,
    TripRequest,
    export_gpx,
    export_ics,
    export_kml,
    export_markdown,
    export_organic_maps_links,
    validate_itinerary,
)


def test_build_damascus_aleppo_plan_is_feasible() -> None:
    planner = JourneyPlanner()
    req = TripRequest(
        governorates=["Damascus", "Aleppo"],
        days=2,
        start_date=date(2026, 11, 2),  # Monday
        pace="balanced",
        require_solar_24h=False,
    )
    plan = planner.build_plan(req)
    assert plan.feasible is True
    assert len(plan.days) == 2
    assert plan.days[0].governorate == "Damascus"
    assert plan.days[1].governorate == "Aleppo"
    assert len(plan.days[0].stops) >= 2
    assert len(plan.days[1].stops) >= 2
    assert plan.days[0].stay is not None


def test_exporters_produce_valid_gpx_ics_kml_and_om_links() -> None:
    planner = JourneyPlanner()
    plan = planner.build_plan(TripRequest(governorates=["Damascus"], days=1, pace="relaxed"))

    gpx = export_gpx(plan)
    root = ET.fromstring(gpx)
    assert root.tag.endswith("gpx")
    assert "<wpt " in gpx and "<trkpt " in gpx

    kml = export_kml(plan)
    kml_root = ET.fromstring(kml)
    assert kml_root.tag.endswith("kml")

    ics = export_ics(plan)
    assert "BEGIN:VCALENDAR" in ics and "BEGIN:VEVENT" in ics and "END:VCALENDAR" in ics

    links = export_organic_maps_links(plan)
    assert len(links) == len(plan.days[0].stops)
    assert links[0]["om_uri"].startswith("om://map?ll=")

    md = export_markdown(plan)
    assert "Day 1" in md


def test_validator_catches_closed_day_and_excessive_driving() -> None:
    planner = JourneyPlanner()
    # Tuesday (2026-11-03): Citadel of Aleppo is closed on Tuesdays in places_core.yaml
    plan = planner.build_plan(
        TripRequest(governorates=["Aleppo"], days=1, start_date=date(2026, 11, 3))
    )
    # Engine skips closed sites automatically, so plan should not schedule citadel_of_aleppo on Tuesday
    stop_ids = [s.place_id for s in plan.days[0].stops]
    assert "citadel_of_aleppo" not in stop_ids

    # If someone forces excessive driving, validator rejects it
    plan.days[0].total_drive_minutes = 420
    report = validate_itinerary(plan)
    assert report.feasible is False
    assert any("exceeds" in e for e in report.errors)
