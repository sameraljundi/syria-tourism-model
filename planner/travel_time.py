"""Offline road-factor + intercity corridor travel-time estimator (OSRM/Valhalla port)."""

from __future__ import annotations

import math
from typing import Dict, Protocol, Tuple

# Calibrated intercity Pullman/highway estimates (distance_km, drive_minutes)
_INTERCITY_CORRIDORS: Dict[Tuple[str, str], Tuple[float, int]] = {
    ("Damascus", "Rif Dimashq"): (38.0, 50),
    ("Damascus", "Daraa"): (105.0, 95),
    ("Damascus", "As-Suwayda"): (115.0, 105),
    ("Damascus", "Homs"): (162.0, 130),
    ("Homs", "Hama"): (48.0, 45),
    ("Homs", "Tartus"): (92.0, 85),
    ("Homs", "Latakia"): (182.0, 155),
    ("Hama", "Aleppo"): (145.0, 120),
    ("Latakia", "Tartus"): (88.0, 80),
    ("Latakia", "Aleppo"): (185.0, 165),
    ("Damascus", "Aleppo"): (355.0, 285),
}

_MOUNTAIN_GOVS = {"Latakia", "Tartus", "Rif Dimashq", "As-Suwayda"}


class RoutingPort(Protocol):
    """Port interface for travel distance and time estimation (swappable with OSRM/Valhalla)."""

    def estimate_leg(
        self,
        lat1: float,
        lon1: float,
        gov1: str,
        lat2: float,
        lon2: float,
        gov2: str,
    ) -> Tuple[float, int]: ...


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two WGS84 coordinates in kilometers."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


class OfflineRoadMatrixRouter:
    """Deterministic offline travel-time estimator calibrated for Syrian roads."""

    def estimate_leg(
        self,
        lat1: float,
        lon1: float,
        gov1: str,
        lat2: float,
        lon2: float,
        gov2: str,
    ) -> Tuple[float, int]:
        air_km = haversine_km(lat1, lon1, lat2, lon2)
        if air_km < 0.15:
            return 0.2, 5

        if gov1 == gov2:
            tortuosity = 1.40 if gov1 in _MOUNTAIN_GOVS else 1.28
            road_km = round(air_km * tortuosity, 1)
            speed_kmh = 24.0 if road_km < 8.0 else 48.0
            minutes = max(5, int(round((road_km / speed_kmh) * 60)))
            return road_km, minutes

        pair = (gov1, gov2)
        rev_pair = (gov2, gov1)
        if pair in _INTERCITY_CORRIDORS:
            return _INTERCITY_CORRIDORS[pair]
        if rev_pair in _INTERCITY_CORRIDORS:
            return _INTERCITY_CORRIDORS[rev_pair]

        tortuosity = 1.38 if (gov1 in _MOUNTAIN_GOVS or gov2 in _MOUNTAIN_GOVS) else 1.25
        road_km = round(air_km * tortuosity, 1)
        minutes = max(15, int(round((road_km / 68.0) * 60)))
        return road_km, minutes
