"""Tests for offline crowd-overlay lookup and planner timing notes (Batch P4 / Folder 43)."""

from __future__ import annotations

import sqlite3
from datetime import date

from planner.crowd_timing import format_crowd_advisory, lookup_crowd_overlay
from planner.engine import JourneyPlanner
from planner.schemas import TripRequest
from search_geo.query_engine import DEFAULT_DB_PATH


def test_crowd_overlay_matches_damascus_souq_and_friday_weekend() -> None:
    conn = sqlite3.connect(DEFAULT_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        ov = lookup_crowd_overlay(
            conn,
            "Damascus",
            "Al-Hamidiyah Souq",
            "سوق الحميدية",
            "souq",
        )
        assert ov is not None
        ar_fri, en_fri = format_crowd_advisory(ov, weekday="fri")
        assert "الجمعة" in ar_fri
        assert "quietest" in en_fri.lower()
        assert "peak" in en_fri.lower()
    finally:
        conn.close()


def test_crowd_overlay_respects_sunday_liturgy_for_churches() -> None:
    conn = sqlite3.connect(DEFAULT_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        ov = lookup_crowd_overlay(
            conn,
            "Damascus",
            "Chapel of Saint Ananias",
            "كنيسة القديس حنانيا",
            "heritage_religious",
        )
        assert ov is not None
        ar_sun, en_sun = format_crowd_advisory(ov, weekday="sun")
        assert "الأحد" in ar_sun or "الأيام العادية" in ar_sun
        assert en_sun != ""
    finally:
        conn.close()


def test_journey_planner_attaches_crowd_notes_to_stops() -> None:
    planner = JourneyPlanner()
    plan = planner.build_plan(
        TripRequest(
            governorates=["Damascus"],
            days=1,
            interests=["umayyad", "souq", "museum"],
            start_date=date(2026, 12, 25),  # Friday
        )
    )
    assert plan.days
    notes_combined = " ".join(s.notes_en for s in plan.days[0].stops)
    assert "Crowd (" in notes_combined
