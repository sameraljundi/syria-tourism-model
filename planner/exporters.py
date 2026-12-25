"""Offline-first itinerary exporters: GPX, ICS, KML, Organic Maps links, and Markdown."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Dict, List
from urllib.parse import quote
from xml.sax.saxutils import escape

from planner.schemas import TripPlan


def export_gpx(plan: TripPlan) -> str:
    """Export all itinerary stops as a GPX 1.1 waypoint + track file for Organic Maps / OsmAnd."""
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<gpx version="1.1" creator="SyriaTourismAI-v2" xmlns="http://www.topografix.com/GPX/1/1">',
        f"  <metadata><name>{escape(plan.title_en)}</name></metadata>",
    ]
    trkpts: List[str] = []
    for day in plan.days:
        for stop in day.stops:
            name = escape(f"D{day.day_number}: {stop.name_en} ({stop.name_ar})")
            desc = escape(f"{stop.start_time}-{stop.end_time} | {stop.governorate}")
            lines.append(
                f'  <wpt lat="{stop.lat:.6f}" lon="{stop.lon:.6f}"><name>{name}</name><desc>{desc}</desc></wpt>'
            )
            trkpts.append(f'      <trkpt lat="{stop.lat:.6f}" lon="{stop.lon:.6f}"></trkpt>')

    lines.append(f"  <trk><name>{escape(plan.title_en)}</name><trkseg>")
    lines.extend(trkpts)
    lines.append("    </trkseg></trk>")
    lines.append("</gpx>")
    return "\n".join(lines)


def export_kml(plan: TripPlan) -> str:
    """Export itinerary stops as KML for offline map viewers."""
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<kml xmlns="http://www.opengis.net/kml/2.2">',
        "  <Document>",
        f"    <name>{escape(plan.title_en)}</name>",
    ]
    for day in plan.days:
        for stop in day.stops:
            lines.append("    <Placemark>")
            lines.append(f"      <name>{escape(f'Day {day.day_number}: {stop.name_en}')}</name>")
            lines.append(
                f"      <description>{escape(f'{stop.name_ar} | {stop.start_time}-{stop.end_time}')}</description>"
            )
            lines.append(
                f"      <Point><coordinates>{stop.lon:.6f},{stop.lat:.6f},0</coordinates></Point>"
            )
            lines.append("    </Placemark>")
    lines.extend(["  </Document>", "</kml>"])
    return "\n".join(lines)


def export_ics(plan: TripPlan) -> str:
    """Export itinerary stops as a standard iCalendar (.ics) file."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SyriaTourismAI//Planner v2//EN",
    ]
    base_date = date.today()
    for day in plan.days:
        day_dt = date.fromisoformat(day.date_iso) if day.date_iso else (base_date + timedelta(days=day.day_number - 1))
        for idx, stop in enumerate(day.stops, start=1):
            sh, sm = (int(x) for x in stop.start_time.split(":"))
            eh, em = (int(x) for x in stop.end_time.split(":"))
            dt_start = datetime(day_dt.year, day_dt.month, day_dt.day, sh, sm)
            dt_end = datetime(day_dt.year, day_dt.month, day_dt.day, eh, em)
            lines.extend([
                "BEGIN:VEVENT",
                f"UID:syria-trip-d{day.day_number}-s{idx}-{stop.place_id}@syria-tourism.local",
                f"DTSTART:{dt_start.strftime('%Y%m%dT%H%M%S')}",
                f"DTEND:{dt_end.strftime('%Y%m%dT%H%M%S')}",
                f"SUMMARY:{stop.name_en} ({stop.name_ar})",
                f"LOCATION:{stop.governorate}, Syria ({stop.lat:.5f},{stop.lon:.5f})",
                "END:VEVENT",
            ])
    lines.append("END:VCALENDAR")
    return "\n".join(lines)


def export_organic_maps_links(plan: TripPlan) -> List[Dict[str, str]]:
    """Generate offline Organic Maps (`om://`) and standard (`geo:`) deep links per stop."""
    links: List[Dict[str, str]] = []
    for day in plan.days:
        for stop in day.stops:
            encoded_name = quote(stop.name_en)
            links.append({
                "day": str(day.day_number),
                "place_id": stop.place_id,
                "name_ar": stop.name_ar,
                "name_en": stop.name_en,
                "om_uri": f"om://map?ll={stop.lat:.6f},{stop.lon:.6f}&n={encoded_name}",
                "geo_uri": f"geo:{stop.lat:.6f},{stop.lon:.6f}?q={stop.lat:.6f},{stop.lon:.6f}({encoded_name})",
            })
    return links


def export_markdown(plan: TripPlan) -> str:
    """Render a clean bilingual Markdown summary of the itinerary."""
    parts = [f"# {plan.title_en} | {plan.title_ar}", ""]
    for day in plan.days:
        date_label = f" ({day.date_iso})" if day.date_iso else ""
        parts.append(f"## Day {day.day_number}{date_label} — {day.governorate}")
        for stop in day.stops:
            parts.append(
                f"- **{stop.start_time}–{stop.end_time}** | {stop.name_en} ({stop.name_ar}) "
                f"— {stop.travel_km_from_prev:.1f} km / {stop.travel_minutes_from_prev} min"
            )
        if day.stay:
            solar = "24h Solar" if day.stay.solar_24h else "Standard power"
            parts.append(f"- **Stay:** {day.stay.name_en} ({day.stay.name_ar}) · {solar}")
        for adv in day.advisories:
            parts.append(f"- *Advisory:* {adv}")
        parts.append("")
    if plan.warnings:
        parts.append("### Warnings")
        for w in plan.warnings:
            parts.append(f"- {w}")
    return "\n".join(parts)
