"""Build clean, attributed, zero-PII nationwide registries from staged open-source datasets.

Outputs:
1. `data/registry/syrian_zone_city_transit.json` (14 cities, 138 intra-city transit routes,
   attributed to `syrian.zone / المساحة السورية`; fares tagged `needs_field_check`).
2. `data/registry/nationwide_places_pack.json` (geo-deduplicated places across all 14 governorates,
   merging curated Batch 1+2 places, `syrian.zone` Mishwar places, and precise `Pleiades` ancient sites).
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

ROOT_DIR = Path(__file__).resolve().parents[1]
STAGING_DIR = ROOT_DIR / "data" / "content" / "staging"
OUT_TRANSIT = ROOT_DIR / "data" / "registry" / "syrian_zone_city_transit.json"
OUT_PLACES = ROOT_DIR / "data" / "registry" / "nationwide_places_pack.json"

SYRIA_LAT = (32.3, 37.4)
SYRIA_LON = (35.6, 42.4)
DEDUP_RADIUS_KM = 0.30
_MOBILE_RE = re.compile(r"(?:\+?963[\s-]?9\d{2}|09\d{2})[\s-]?\d{3}[\s-]?\d{3}")
_SLUG_RE = re.compile(r"[^a-z0-9]+")

GOV_CENTROIDS: Dict[str, Tuple[float, float]] = {
    "damascus": (33.5138, 36.2765),
    "rif_dimashq": (33.5722, 36.4028),
    "aleppo": (36.2021, 37.1343),
    "homs": (34.7324, 36.7137),
    "hama": (35.1318, 36.7578),
    "latakia": (35.5317, 35.7918),
    "tartus": (34.8890, 35.8866),
    "idlib": (35.9306, 36.6339),
    "daraa": (32.6189, 36.1021),
    "as_suwayda": (32.7090, 36.5695),
    "quneitra": (33.1259, 35.8246),
    "deir_ez_zor": (35.3359, 40.1408),
    "raqqa": (35.9528, 39.0079),
    "al_hasakah": (36.5024, 40.7477),
}


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _nearest_gov(lat: float, lon: float) -> str:
    return min(GOV_CENTROIDS.items(), key=lambda kv: _haversine_km(lat, lon, kv[1][0], kv[1][1]))[0]


def _in_syria(lat: Any, lon: Any) -> bool:
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return False
    return SYRIA_LAT[0] <= la <= SYRIA_LAT[1] and SYRIA_LON[0] <= lo <= SYRIA_LON[1]


def _clean_text(val: Any) -> str:
    if not val:
        return ""
    return _MOBILE_RE.sub("[redacted]", str(val)).strip()


def _slugify(prefix: str, text: str) -> str:
    core = _SLUG_RE.sub("_", text.lower()).strip("_")[:48]
    return f"{prefix}_{core}" if core else prefix


def build_city_transit() -> Dict[str, Any]:
    src = STAGING_DIR / "syrian_zone_ingest" / "syrian_zone_transit_staging.json"
    raw = json.loads(src.read_text(encoding="utf-8"))
    cities = [
        {
            "city_id": c["city_id"],
            "governorate_id": c.get("canonical_governorate_id") or c["city_id"],
            "name_ar": c["name_ar"],
            "name_en": c["name_en"],
            "center_lon": c["center"][0],
            "center_lat": c["center"][1],
            "route_count": int(c.get("retrieved_route_count") or 0),
            "source_url": c.get("source_url", "https://syrian.zone/transit"),
        }
        for c in raw.get("cities", [])
    ]
    routes = [
        {
            "route_id": r["id"],
            "city_id": r["city_id"],
            "governorate_id": r.get("canonical_governorate_id") or r["city_id"],
            "name_ar": _clean_text(r.get("nameAr")),
            "name_en": _clean_text(r.get("nameEn") or ""),
            "stops_count": int(r.get("stopsCount") or 0),
            "fare_syp_note": r.get("priceNew"),
            "verification_status": "needs_field_check",
            "source": "syrian.zone",
        }
        for r in raw.get("routes", [])
    ]
    payload = {
        "source": "syrian.zone (المساحة السورية — open source)",
        "source_url": "https://syrian.zone/transit",
        "license_note": "Public civic open-source platform; attributed to syrian.zone (المساحة السورية). Fares tagged needs_field_check.",
        "city_count": len(cities),
        "route_count": len(routes),
        "cities": cities,
        "routes": routes,
    }
    OUT_TRANSIT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def build_nationwide_places() -> Dict[str, Any]:
    merged: List[Dict[str, Any]] = []
    seen_slugs: set[str] = set()
    counts_by_source: Dict[str, int] = {}

    def _is_dup(lat: float, lon: float) -> bool:
        return any(_haversine_km(lat, lon, p["lat"], p["lon"]) <= DEDUP_RADIUS_KM for p in merged)

    def _add(rec: Dict[str, Any], source_key: str) -> bool:
        slug = rec["slug"]
        if slug in seen_slugs or not _in_syria(rec["lat"], rec["lon"]):
            return False
        if _is_dup(rec["lat"], rec["lon"]):
            return False
        seen_slugs.add(slug)
        merged.append(rec)
        counts_by_source[source_key] = counts_by_source.get(source_key, 0) + 1
        return True

    # 1. Curated Batch 1 + Batch 2 places (highest priority)
    unesco_map = {
        "20": "unesco_damascus",
        "21": "unesco_aleppo",
        "22": "unesco_bosra",
        "23": "unesco_palmyra",
        "1229": "unesco_crac_saladin",
        "1348": "unesco_dead_cities",
    }
    for rel in (
        "places_tours/places_batch_01_staging.yaml",
        "places_batch_02/places_batch_02_staging.yaml",
    ):
        data = yaml.safe_load((STAGING_DIR / rel).read_text(encoding="utf-8")) or {}
        for p in data.get("places", []):
            gov_id = str(p["governorate"]).lower().replace("-", "_").replace(" ", "_")
            uref = str(p.get("unesco_ref") or "").strip()
            ust = str(p.get("unesco_status") or "none")
            unesco_status = "inscribed" if ust.startswith("inscribed") else (
                "tentative" if ust.startswith("tentative") else "none"
            )
            stories = p.get("stories") or {}
            _add(
                {
                    "slug": p["id"],
                    "governorate_id": gov_id,
                    "city_ar": p["governorate"],
                    "category": p.get("category") or "heritage",
                    "unesco_status": unesco_status,
                    "unesco_id": unesco_map.get(uref),
                    "name_ar": _clean_text(p["name_ar"]),
                    "name_en": _clean_text(p["name_en"]),
                    "lat": round(float(p["lat"]), 5),
                    "lon": round(float(p["lon"]), 5),
                    "summary_ar": _clean_text(stories.get("msa")),
                    "summary_en": _clean_text(stories.get("english")),
                    "source": "curated_v2",
                    "source_url": (p.get("source_urls") or [""])[0],
                    "verification_status": "needs_field_check",
                },
                "curated_v2",
            )

    # 2. Syria Zone Mishwar places (attributed to syrian.zone)
    ms = json.loads((STAGING_DIR / "syrian_zone_ingest" / "syrian_zone_mishwar_staging.json").read_text(encoding="utf-8"))
    for p in ms.get("places", []):
        lat, lon = p.get("lat"), p.get("lng")
        if not _in_syria(lat, lon):
            continue
        gov_id = p.get("canonical_governorate_id") or _nearest_gov(float(lat), float(lon))
        name = _clean_text(p.get("name"))
        if not name:
            continue
        _add(
            {
                "slug": f"sz_mishwar_{p['id']}",
                "governorate_id": gov_id,
                "city_ar": _clean_text(p.get("governorate_name_ar") or gov_id),
                "category": str(p.get("category") or "landmark"),
                "unesco_status": "none",
                "unesco_id": None,
                "name_ar": name,
                "name_en": name,
                "lat": round(float(lat), 5),
                "lon": round(float(lon), 5),
                "summary_ar": _clean_text(p.get("description") or name),
                "summary_en": f"{name} (source: syrian.zone / Mishwar)",
                "source": "syrian.zone",
                "source_url": p.get("source_url") or "https://syrian.zone/mishwar",
                "verification_status": "needs_field_check",
            },
            "syrian.zone",
        )

    # 3. Pleiades precise ancient Syrian sites with Wikidata QID (CC-BY)
    pl = json.loads((STAGING_DIR / "opengis_ingest" / "pleiades_syria_ancient_places.json").read_text(encoding="utf-8"))
    pleiades_added = 0
    for p in pl.get("places", []):
        if pleiades_added >= 120:
            break
        if p.get("location_precision") != "precise" or not p.get("has_wikidata_p1584"):
            continue
        lat, lon = p.get("latitude"), p.get("longitude")
        if not _in_syria(lat, lon):
            continue
        title = _clean_text(p.get("title"))
        desc = _clean_text(p.get("description"))
        if not title or len(desc) < 20:
            continue
        gov_id = _nearest_gov(float(lat), float(lon))
        if _add(
            {
                "slug": _slugify(f"pleiades_{p['pleiades_id']}", title),
                "governorate_id": gov_id,
                "city_ar": gov_id,
                "category": "archaeological_site",
                "unesco_status": "none",
                "unesco_id": None,
                "name_ar": title,
                "name_en": title,
                "lat": round(float(lat), 5),
                "lon": round(float(lon), 5),
                "summary_ar": desc,
                "summary_en": desc,
                "source": "pleiades",
                "source_url": p.get("uri") or "",
                "verification_status": "source_verified",
            },
            "pleiades",
        ):
            pleiades_added += 1

    payload = {
        "version": "2.2.0",
        "attribution": {
            "curated_v2": "Syria Tourism AI original curated YAML (Batch 1 + Batch 2)",
            "syrian.zone": "Syria Zone / المساحة السورية — Mishwar open civic dataset (https://syrian.zone)",
            "pleiades": "Pleiades Gazetteer of Ancient Places (CC-BY 3.0, https://pleiades.stoa.org)",
        },
        "total_places": len(merged),
        "counts_by_source": counts_by_source,
        "places": merged,
    }
    OUT_PLACES.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    transit = build_city_transit()
    places = build_nationwide_places()
    print(
        json.dumps(
            {
                "transit_cities": transit["city_count"],
                "transit_routes": transit["route_count"],
                "nationwide_places": places["total_places"],
                "counts_by_source": places["counts_by_source"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
