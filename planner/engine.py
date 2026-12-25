"""Deterministic multi-day Syrian itinerary builder backed by offline SQLite + rich content."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from content.schema import RichPlaceContent
from content.validate import load_content_dir
from planner.schemas import TripDay, TripPlan, TripRequest, TripStayOption, TripStop
from planner.travel_time import OfflineRoadMatrixRouter, RoutingPort
from planner.validate import validate_itinerary
from search_geo.query_engine import DEFAULT_DB_PATH, SyriaOfflineSearchDB

DEFAULT_CONTENT_DIR = Path(__file__).resolve().parent.parent / "data" / "content"

_PACE_MAX_STOPS = {
    "relaxed": 3,
    "balanced": 4,
    "packed": 5,
}


def _fmt_time(total_minutes: int) -> str:
    h = (total_minutes // 60) % 24
    m = total_minutes % 60
    return f"{h:02d}:{m:02d}"


def _nearest_neighbor_order(
    places: List[Dict[str, Any]],
    router: RoutingPort,
) -> List[Dict[str, Any]]:
    if len(places) <= 2:
        return list(places)
    remaining = list(places)
    ordered = [remaining.pop(0)]
    while remaining:
        last = ordered[-1]
        best_idx = 0
        best_dist = float("inf")
        for idx, cand in enumerate(remaining):
            dist_km, _ = router.estimate_leg(
                float(last["lat"]),
                float(last["lon"]),
                str(last["governorate_en"]),
                float(cand["lat"]),
                float(cand["lon"]),
                str(cand["governorate_en"]),
            )
            if dist_km < best_dist:
                best_dist = dist_km
                best_idx = idx
        ordered.append(remaining.pop(best_idx))
    return ordered


class JourneyPlanner:
    """Builds geo-feasible multi-day itineraries using SQLite POIs + rich content rules."""

    def __init__(
        self,
        db_path: Path | str = DEFAULT_DB_PATH,
        content_dir: Path | str = DEFAULT_CONTENT_DIR,
        router: Optional[RoutingPort] = None,
    ) -> None:
        self.db_path = Path(db_path)
        self.content_dir = Path(content_dir)
        self.router: RoutingPort = router or OfflineRoadMatrixRouter()
        self._rich_by_id: Dict[str, RichPlaceContent] = {}
        if self.content_dir.exists():
            places, _, _ = load_content_dir(self.content_dir)
            self._rich_by_id = {p.id: p for p in places}

    def build_plan(self, request: TripRequest) -> TripPlan:
        """Construct and deterministically validate a multi-day itinerary."""
        govs = request.governorates or ["Damascus"]
        max_stops_per_day = _PACE_MAX_STOPS[request.pace]
        days_out: List[TripDay] = []
        used_slugs: set[str] = set()
        all_initiatives: List[Dict[str, Any]] = []
        seen_init_ids: set[str] = set()

        with SyriaOfflineSearchDB(self.db_path) as db:
            for day_idx in range(request.days):
                gov = govs[day_idx % len(govs)]
                day_date: Optional[date] = (
                    request.start_date + timedelta(days=day_idx)
                    if request.start_date
                    else None
                )
                weekday = day_date.strftime("%a").lower()[:3] if day_date else None

                interest_query = " ".join(request.interests).strip()
                raw_candidates = db.search_places(
                    query=interest_query,
                    governorate=gov,
                    limit=12,
                )

                filtered: List[Dict[str, Any]] = []
                for cand in raw_candidates:
                    slug = str(cand.get("slug", cand.get("id")))
                    if slug in used_slugs:
                        continue
                    if cand.get("category") == "governorate_hub" and len(raw_candidates) > 1:
                        continue
                    rich = self._rich_by_id.get(slug)
                    if rich and weekday and weekday in rich.opening_hours.closed_days:
                        continue
                    filtered.append(cand)

                # Fallback if all specific sites were used on earlier days in same governorate
                if not filtered:
                    filtered = [
                        c for c in raw_candidates
                        if c.get("category") != "governorate_hub"
                    ][:max_stops_per_day]

                selected = _nearest_neighbor_order(
                    filtered[:max_stops_per_day], self.router
                )

                stops: List[TripStop] = []
                cursor_min = 9 * 60  # 09:00 start
                day_drive_min = 0
                day_dist_km = 0.0
                advisories: List[str] = [
                    "احمل نقداً بالليرة السورية (الدفع غالباً نقدي عند الوصول).",
                ]

                prev_lat: Optional[float] = None
                prev_lon: Optional[float] = None
                prev_gov = gov

                for cand in selected:
                    slug = str(cand.get("slug", cand.get("id")))
                    used_slugs.add(slug)
                    lat = float(cand["lat"])
                    lon = float(cand["lon"])
                    cand_gov = str(cand.get("governorate_en") or gov)

                    if prev_lat is not None and prev_lon is not None:
                        leg_km, leg_min = self.router.estimate_leg(
                            prev_lat, prev_lon, prev_gov, lat, lon, cand_gov
                        )
                    else:
                        leg_km, leg_min = 0.0, 0

                    cursor_min += leg_min
                    day_drive_min += leg_min
                    day_dist_km = round(day_dist_km + leg_km, 1)

                    rich = self._rich_by_id.get(slug)
                    dwell = rich.recommended_dwell_minutes if rich else 75
                    notes_ar = rich.etiquette_ar if rich else ""
                    notes_en = rich.etiquette_en if rich else ""

                    if ("palmyra" in slug.lower() or "tadmur" in slug.lower()) and not any(
                        "guide" in a.lower() for a in advisories
                    ):
                        advisories.append(
                            "Palmyra/Tadmur: coordinate with a licensed local guide and confirm road conditions."
                        )

                    start_str = _fmt_time(cursor_min)
                    end_str = _fmt_time(cursor_min + dwell)
                    cursor_min += dwell + 15  # 15m buffer

                    stops.append(
                        TripStop(
                            place_id=slug,
                            name_ar=str(cand["name_ar"]),
                            name_en=str(cand["name_en"]),
                            governorate=cand_gov,
                            category=str(cand.get("category", "heritage")),
                            lat=lat,
                            lon=lon,
                            start_time=start_str,
                            end_time=end_str,
                            dwell_minutes=dwell,
                            travel_minutes_from_prev=leg_min,
                            travel_km_from_prev=leg_km,
                            unesco_status=str(cand.get("unesco_status", "none")),
                            notes_ar=notes_ar,
                            notes_en=notes_en,
                        )
                    )
                    prev_lat, prev_lon, prev_gov = lat, lon, cand_gov

                stay_rows = db.search_stays(
                    governorate=gov,
                    require_solar_24h=request.require_solar_24h,
                    pay_on_arrival=request.pay_on_arrival,
                    limit=1,
                )
                stay_opt: Optional[TripStayOption] = None
                if stay_rows:
                    s = stay_rows[0]
                    stay_opt = TripStayOption(
                        name_ar=str(s["name_ar"]),
                        name_en=str(s["name_en"]),
                        governorate=str(s.get("governorate_en") or s.get("governorate_id") or gov),
                        stay_type=str(s.get("stay_type", "guesthouse")),
                        solar_24h=bool(s.get("power_24h_solar") or s.get("solar_24h", False)),
                        pay_on_arrival=bool(s.get("pay_on_arrival", True)),
                    )

                if request.include_initiatives:
                    for init in db.find_initiatives(governorate=gov, limit=2):
                        init_id = str(init.get("id", init.get("name_en")))
                        if init_id not in seen_init_ids:
                            seen_init_ids.add(init_id)
                            all_initiatives.append(init)

                days_out.append(
                    TripDay(
                        day_number=day_idx + 1,
                        date_iso=day_date.isoformat() if day_date else None,
                        weekday=weekday,
                        governorate=gov,
                        stops=stops,
                        stay=stay_opt,
                        total_drive_minutes=day_drive_min,
                        total_distance_km=day_dist_km,
                        advisories=advisories,
                    )
                )

        gov_label = " & ".join(dict.fromkeys(govs))
        plan = TripPlan(
            title_ar=f"برنامج سياحي في {gov_label} ({request.days} أيام)",
            title_en=f"{request.days}-Day {gov_label} Itinerary",
            days=days_out,
            initiatives=all_initiatives,
        )
        report = validate_itinerary(plan, self._rich_by_id)
        plan.feasible = report.feasible
        plan.warnings = report.warnings + report.errors
        return plan
