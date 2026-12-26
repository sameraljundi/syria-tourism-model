"""Domain-routed multi-table SQLite retriever (`core.retrieval`).

Wires ALL offline SQLite tables (places, dishes, stays_guide, city_transit_routes,
initiatives, verified_contacts, transit_and_crossings) so food queries never dump
football stadiums and commute queries search actual city transit routes.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from pydantic import BaseModel, Field

from core.ingress.schemas import NormalizedTurn
from core.nlu.schemas import QueryFrame
from planner.crowd_timing import format_crowd_advisory, lookup_crowd_overlay
from search_geo.arabic_normalizer import normalize_arabic, normalize_query
from search_geo.query_engine import DEFAULT_DB_PATH, SyriaOfflineSearchDB

# Map canonical governorate_id -> region_cluster used in `dishes` table
_GOV_TO_REGION_CLUSTER: Dict[str, str] = {
    "damascus": "damascene",
    "rif_dimashq": "damascene",
    "aleppo": "aleppine",
    "homs": "central",
    "hama": "central",
    "latakia": "coastal",
    "tartus": "coastal",
    "daraa": "southern",
    "as_suwayda": "southern",
    "quneitra": "southern",
    "deir_ez_zor": "eastern",
    "raqqa": "eastern",
    "al_hasakah": "eastern",
    "idlib": "aleppine",
}

_FOOD_CATEGORY_MARKERS = ("food", "restaurant", "cafe", "coffee", "dining", "sweet")
_OUTDOOR_CATEGORY_MARKERS = ("nature", "hiking", "camping", "mountain", "coastal", "island", "waterfall", "lake", "reserve")
_NON_DINING_CATEGORIES = frozenset({"other", "viewpoint", "historical", "archaeological_site", "castle_fortress", "palace_museum", "museum_palace", "governorate_hub", "religious", "religious_heritage"})

_FOOD_CAT_AR_TERMS: Dict[str, tuple[str, ...]] = {
    "shawarma": ("شاورما", "shawarma"),
    "falafel": ("فلافل", "falafel"),
    "kibbeh": ("كبة", "كبه", "kibbeh"),
    "kebab": ("كباب", "kebab"),
    "grilled_meat": ("مشاوي", "مشويات", "كباب"),
    "seafood": ("سمك", "صيادية", "بحر"),
    "sweets": ("بقلاوة", "شعيبيات", "حلاوة", "بلورية", "حلو"),
    "ice_cream": ("بوظة", "بكداش"),
    "breakfast": ("مامونية", "فطور", "فتة", "فول"),
    "fatteh_hummus": ("فتة", "فول", "مسبحة", "حمص"),
    "traditional_syrian": ("بطرش", "باطرش", "محمرة", "شاكرية", "حراق", "يبرق", "منسف", "مليحي", "ثريد"),
}


class RetrievedCandidate(BaseModel):
    """Normalized record returned by any SQLite domain table."""

    source_table: str
    slug: str
    name_ar: str
    name_en: str = ""
    governorate_id: str = ""
    governorate_label: str = ""
    category: str = ""
    summary_ar: str = ""
    summary_en: str = ""
    lat: Optional[float] = None
    lon: Optional[float] = None
    unesco_status: str = "none"
    unesco_year: Optional[int] = None
    score: float = 0.0
    matched_subject_tokens: List[str] = Field(default_factory=list)
    extra: Dict[str, Any] = Field(default_factory=dict)


def _match_tokens(text_blob: str, tokens: List[str]) -> List[str]:
    norm_blob = normalize_arabic(text_blob, unify_teh_marbuta=True)
    hits: List[str] = []
    for tok in tokens:
        nt = normalize_arabic(tok, unify_teh_marbuta=True)
        bare = nt[2:] if nt.startswith("ال") and len(nt) >= 4 else nt
        if len(bare) >= 2 and (nt in norm_blob or bare in norm_blob):
            hits.append(tok)
    return hits


_DOMAIN_BOOST_BY_INTENT: Dict[str, tuple[str, ...]] = {
    "evening_culture": ("evening_cafe", "culture_event"),
    "specialty_coffee": ("evening_cafe", "dining_food"),
    "dining_discovery": ("dining_food",),
    "religious_heritage": ("faith", "heritage_landmark"),
    "stays": ("stay",),
    "outdoor_activity": ("outdoor",),
    "cultural_music_events": ("culture_event", "evening_cafe"),
    "city_commute": ("transit",),
    "intercity_transit": ("transit",),
    "heritage_places": ("heritage_landmark", "faith"),
    "trip_planning": ("itinerary", "heritage_landmark"),
}


def _safe_fts_terms(query_text: str) -> List[str]:
    """Extract safe, quoted FTS5 OR-terms with normalized ة/ه and bare stems."""
    import re as _re

    nq = normalize_query(query_text)
    terms: List[str] = []
    seen: Set[str] = set()
    for raw_tok in nq["fts_tokens"]:
        for variant in (raw_tok, normalize_arabic(raw_tok, unify_teh_marbuta=True)):
            cleaned = _re.sub(r"[^\w\u0621-\u064A\u0671-\u06D3]+", "", variant, flags=_re.UNICODE)
            if len(cleaned) < 2:
                continue
            for cand in (cleaned, cleaned[2:] if cleaned.startswith("ال") and len(cleaned) >= 5 else ""):
                if len(cand) >= 2 and cand not in seen:
                    seen.add(cand)
                    terms.append(cand)
    return terms[:18]


def _search_catalog_fts(
    conn: sqlite3.Connection,
    query_text: str,
    frame: QueryFrame,
    *,
    allowed_domains: Optional[tuple[str, ...]] = None,
    exclude_tables: tuple[str, ...] = (),
    limit: int = 8,
) -> List[RetrievedCandidate]:
    """Cross-table FTS5 search over `catalog_index` + `catalog_fts` (all 20 curated tables)."""
    terms = _safe_fts_terms(query_text)
    if not terms:
        return []
    match_expr = " OR ".join(f'"{t}"' for t in terms)
    clauses = ["catalog_fts MATCH ?"]
    params: List[Any] = [match_expr]
    if len(frame.governorate_ids) == 1:
        clauses.append("(c.governorate_id = ? OR c.governorate_id = 'nationwide' OR c.governorate_id = '')")
        params.append(frame.governorate_ids[0])
    if allowed_domains:
        ph = ", ".join("?" for _ in allowed_domains)
        clauses.append(f"c.domain_group IN ({ph})")
        params.extend(allowed_domains)
    if exclude_tables:
        ph = ", ".join("?" for _ in exclude_tables)
        clauses.append(f"c.source_table NOT IN ({ph})")
        params.extend(exclude_tables)
    sql = f"""
        SELECT c.*, (-bm25(catalog_fts, 12.0, 6.0, 1.5)) AS bm25_score
        FROM catalog_fts
        JOIN catalog_index c ON c.id = catalog_fts.rowid
        WHERE {' AND '.join(clauses)}
        ORDER BY bm25_score DESC
        LIMIT ?;
    """
    params.append(max(limit * 3, 20))
    try:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    except sqlite3.OperationalError:
        return []

    preferred_domains = _DOMAIN_BOOST_BY_INTENT.get(frame.primary_intent, ())
    out: List[RetrievedCandidate] = []
    for r in rows:
        blob = f"{r.get('name_ar','')} {r.get('name_en','')} {r.get('summary_ar','')}"
        matched = _match_tokens(blob, frame.subject_tokens)
        score = float(r.get("bm25_score") or 0.0)
        # Domain-aware tie-breaker & priority boost (e.g. قهوه النوفره -> evening_zones #1!)
        if r.get("domain_group") in preferred_domains:
            score += 8.0
            if preferred_domains and r.get("domain_group") == preferred_domains[0]:
                score += 4.0
        # Exact name match boost over summary-only mention
        name_matched = _match_tokens(f"{r.get('name_ar','')} {r.get('name_en','')}", frame.subject_tokens)
        score += 5.0 * len(name_matched)
        # Keep governorate_hubs below specific landmarks when subject tokens exist
        if r.get("category") == "governorate_hub" and frame.subject_tokens:
            score -= 6.0
        out.append(
            RetrievedCandidate(
                source_table=str(r.get("source_table") or "catalog_index"),
                slug=str(r.get("slug") or ""),
                name_ar=str(r.get("name_ar") or ""),
                name_en=str(r.get("name_en") or ""),
                governorate_id=str(r.get("governorate_id") or ""),
                governorate_label=str(r.get("governorate_label") or r.get("governorate_id") or ""),
                category=str(r.get("category") or ""),
                summary_ar=str(r.get("summary_ar") or ""),
                summary_en=str(r.get("summary_en") or ""),
                lat=r.get("lat"),
                lon=r.get("lon"),
                unesco_status=str(r.get("unesco_status") or "none"),
                unesco_year=r.get("unesco_year"),
                score=round(score, 3),
                matched_subject_tokens=matched,
            )
        )
    out.sort(key=lambda c: (-len(c.matched_subject_tokens), -c.score, c.slug))
    return out[:limit]


def _dedup_candidates(candidates: List[RetrievedCandidate]) -> List[RetrievedCandidate]:
    """Deduplicate identical landmarks across tables (e.g. `places` vs `souqs_and_khans` in same governorate)."""
    kept: List[RetrievedCandidate] = []
    for cand in candidates:
        c_norm = normalize_arabic(cand.name_ar, unify_teh_marbuta=True)
        c_toks = {t for t in c_norm.split() if len(t) >= 2}
        is_dup = False
        for prev in kept:
            if prev.governorate_id and cand.governorate_id and prev.governorate_id == cand.governorate_id:
                # Same coordinates within ~200m
                if (
                    prev.lat is not None and prev.lon is not None
                    and cand.lat is not None and cand.lon is not None
                    and abs(prev.lat - cand.lat) < 0.002 and abs(prev.lon - cand.lon) < 0.002
                ):
                    is_dup = True
                    break
                p_norm = normalize_arabic(prev.name_ar, unify_teh_marbuta=True)
                p_toks = {t for t in p_norm.split() if len(t) >= 2}
                if c_toks and p_toks and (c_toks <= p_toks or p_toks <= c_toks):
                    is_dup = True
                    break
        if not is_dup:
            kept.append(cand)
    return kept


def _attach_directions_if_asked(
    conn: sqlite3.Connection,
    turn: NormalizedTurn,
    candidates: List[RetrievedCandidate],
) -> List[RetrievedCandidate]:
    """When user asks 'كيف اروح / كيف اوصل', enrich top hit with access_notes_ar & city transit."""
    if not any(k in turn.normalized_ar for k in ("كيف اروح", "كيف اوصل", "وين صاير", "how do i get", "directions")):
        return candidates
    if not candidates:
        return candidates
    top = candidates[0]
    extras: List[str] = []
    if top.source_table == "places":
        try:
            row = conn.execute("SELECT access_notes_ar FROM places WHERE slug = ?", (top.slug,)).fetchone()
            if row and row[0]:
                extras.append(str(row[0]))
        except sqlite3.OperationalError:
            pass
    if top.lat is not None and top.lon is not None:
        extras.append(f"الإحداثيات: {top.lat:.4f}, {top.lon:.4f}")
    if top.governorate_id and top.governorate_id not in ("nationwide", "national"):
        try:
            routes = conn.execute(
                "SELECT name_ar FROM city_transit_routes WHERE governorate_id = ? LIMIT 2;",
                (top.governorate_id,),
            ).fetchall()
            if routes:
                extras.append("خطوط نقل قريبة: " + " | ".join(str(r[0]) for r in routes))
        except sqlite3.OperationalError:
            pass
    if extras:
        top.summary_ar = f"{top.summary_ar} — {' · '.join(extras)}".strip(" —")
    return candidates


def _attach_crowd_hints(
    conn: sqlite3.Connection,
    candidates: List[RetrievedCandidate],
    *,
    max_items: int = 3,
) -> List[RetrievedCandidate]:
    """Attach compact offline crowd-window timing metadata to top candidates."""
    for cand in candidates[:max_items]:
        if not cand.governorate_id or cand.governorate_id in ("nationwide", "national"):
            continue
        ov = lookup_crowd_overlay(
            conn,
            cand.governorate_id,
            cand.name_en,
            cand.name_ar,
            cand.category,
        )
        if not ov:
            continue
        c_ar, c_en = format_crowd_advisory(ov, weekday=None)
        if c_ar:
            cand.extra["crowd_hint_ar"] = c_ar
        if c_en:
            cand.extra["crowd_hint_en"] = c_en
    return candidates


def _retrieve_culinary_districts(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: int = 4,
) -> List[RetrievedCandidate]:
    try:
        if frame.governorate_ids:
            ph = ", ".join("?" for _ in frame.governorate_ids)
            rows = [
                dict(r)
                for r in conn.execute(
                    f"SELECT * FROM culinary_districts WHERE governorate_id IN ({ph});",
                    frame.governorate_ids,
                ).fetchall()
            ]
        else:
            rows = [dict(r) for r in conn.execute("SELECT * FROM culinary_districts LIMIT 20;").fetchall()]
    except sqlite3.OperationalError:
        return []

    import json as _json

    scored: List[RetrievedCandidate] = []
    for r in rows:
        if frame.hard_constraints.get("smoke_free_required") and r.get("smoke_free_options") == 0:
            continue
        if frame.hard_constraints.get("family_kids") and r.get("family_friendly") == 0:
            continue
        specs = _json.loads(r.get("specialties_json") or "[]")
        score = 6.0
        matched: List[str] = []
        for fc in frame.food_categories:
            if fc in specs:
                score += 6.0
                matched.append(fc)
        if frame.neighborhoods:
            blob_n = normalize_arabic(f"{r.get('slug','')} {r.get('name_ar','')} {r.get('name_en','')}")
            for nb in frame.neighborhoods:
                if nb.replace("_", " ") in blob_n or nb in str(r.get("slug", "")):
                    score += 5.0
                    matched.append(nb)
        if frame.primary_intent == "specialty_coffee" and "specialty_coffee" in specs:
            score += 5.0
        scored.append(
            RetrievedCandidate(
                source_table="culinary_districts",
                slug=str(r.get("slug", "")),
                name_ar=str(r.get("name_ar", "")),
                name_en=str(r.get("name_en", "")),
                governorate_id=str(r.get("governorate_id", "")),
                governorate_label=str(r.get("region_cluster", "")),
                category="culinary_district",
                summary_ar=str(r.get("summary_ar", "")),
                summary_en=str(r.get("summary_en", "")),
                lat=r.get("lat"),
                lon=r.get("lon"),
                score=round(score, 3),
                matched_subject_tokens=matched,
                extra={"specialties": specs, "live_directory_url": r.get("live_directory_url", "")},
            )
        )
    scored.sort(key=lambda c: (-c.score, c.slug))
    return scored[:limit]


def _retrieve_evening_zones(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: int = 4,
) -> List[RetrievedCandidate]:
    try:
        if frame.governorate_ids:
            ph = ", ".join("?" for _ in frame.governorate_ids)
            rows = [
                dict(r)
                for r in conn.execute(
                    f"SELECT * FROM evening_zones WHERE governorate_id IN ({ph});",
                    frame.governorate_ids,
                ).fetchall()
            ]
        else:
            rows = [dict(r) for r in conn.execute("SELECT * FROM evening_zones LIMIT 100;").fetchall()]
    except sqlite3.OperationalError:
        return []

    scored: List[RetrievedCandidate] = []
    for r in rows:
        if frame.hard_constraints.get("smoke_free_required") and r.get("smoke_free_family_section") == 0:
            continue
        if frame.hard_constraints.get("family_kids") and r.get("family_friendly") == 0:
            continue
        subtype = str(r.get("record_subtype", "evening_zone"))
        name_blob = f"{r.get('name_ar','')} {r.get('name_en','')} {r.get('summary_ar','')}"
        subj_hits = _match_tokens(name_blob, [t for t in frame.subject_tokens if t not in ("قهوه", "قهوة", "مقهى", "مقهي", "كافيه")])
        score = 6.0 + (12.0 * len(subj_hits))
        if frame.primary_intent == "specialty_coffee" and "coffee" in subtype:
            score += 7.0
        if frame.hard_constraints.get("smoke_free_required") and r.get("smoke_free_family_section") == 1:
            score += 4.0
        safe_ar = f" — النقل الآمن: {r['safe_return_transit_note_ar']}" if r.get("safe_return_transit_note_ar") else ""
        scored.append(
            RetrievedCandidate(
                source_table="evening_zones",
                slug=str(r.get("slug", "")),
                name_ar=str(r.get("name_ar", "")),
                name_en=str(r.get("name_en", "")),
                governorate_id=str(r.get("governorate_id", "")),
                governorate_label=str(r.get("region_cluster", "")),
                category=subtype,
                summary_ar=f"{r.get('summary_ar','')}{safe_ar}",
                summary_en=str(r.get("summary_en", "")),
                lat=r.get("lat"),
                lon=r.get("lon"),
                score=round(score, 3),
                matched_subject_tokens=[subtype],
                extra={
                    "smoke_free_family_section": bool(r.get("smoke_free_family_section")),
                    "time_window": r.get("time_window", ""),
                },
            )
        )
    scored.sort(key=lambda c: (-c.score, c.slug))
    return scored[:limit]


def _retrieve_faith_sites(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: int = 5,
) -> List[RetrievedCandidate]:
    try:
        clauses: List[str] = []
        params: List[Any] = []
        if frame.governorate_ids:
            ph = ", ".join("?" for _ in frame.governorate_ids)
            clauses.append(f"governorate_id IN ({ph})")
            params.extend(frame.governorate_ids)
        if frame.faith_traditions:
            ph = ", ".join("?" for _ in frame.faith_traditions)
            clauses.append(f"faith_tradition IN ({ph})")
            params.extend(frame.faith_traditions)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = [dict(r) for r in conn.execute(f"SELECT * FROM faith_sites {where} LIMIT 25;", params).fetchall()]
    except sqlite3.OperationalError:
        return []

    scored: List[RetrievedCandidate] = []
    for r in rows:
        blob = f"{r.get('name_ar','')} {r.get('name_en','')} {r.get('sub_tradition','')} {r.get('summary_ar','')}"
        matched = _match_tokens(blob, frame.subject_tokens)
        score = 6.0 + (3.0 * len(matched))
        if r.get("unesco_status") == "inscribed":
            score += 2.0
        etiquette = f" — آداب الزيارة: {r['etiquette_ar']}" if r.get("etiquette_ar") else ""
        access = f" [الحالة: {r['conservation_access_status']}]" if r.get("conservation_access_status") else ""
        scored.append(
            RetrievedCandidate(
                source_table="faith_sites",
                slug=str(r.get("slug", "")),
                name_ar=str(r.get("name_ar", "")),
                name_en=str(r.get("name_en", "")),
                governorate_id=str(r.get("governorate_id", "")),
                governorate_label=str(r.get("governorate_id", "")),
                category=f"faith_{r.get('faith_tradition','')}",
                summary_ar=f"{r.get('summary_ar','')}{access}{etiquette}",
                summary_en=str(r.get("summary_en", "")),
                lat=r.get("lat"),
                lon=r.get("lon"),
                unesco_status=str(r.get("unesco_status") or "none"),
                score=round(score, 3),
                matched_subject_tokens=matched or [str(r.get("faith_tradition", ""))],
                extra={
                    "faith_tradition": r.get("faith_tradition", ""),
                    "conservation_access_status": r.get("conservation_access_status", ""),
                },
            )
        )
    scored.sort(key=lambda c: (-c.score, c.slug))
    return scored[:limit]


def _retrieve_stays_v2(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: int = 5,
) -> List[RetrievedCandidate]:
    try:
        clauses: List[str] = []
        params: List[Any] = []
        if frame.governorate_ids:
            ph = ", ".join("?" for _ in frame.governorate_ids)
            clauses.append(f"governorate_id IN ({ph})")
            params.extend(frame.governorate_ids)
        if frame.hard_constraints.get("solar_24h"):
            clauses.append("power_24h_solar = 1")
        if frame.hard_constraints.get("family_kids"):
            clauses.append("(family_suitable IS NULL OR family_suitable = 1)")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = [dict(r) for r in conn.execute(f"SELECT * FROM stays_v2 {where} LIMIT 20;", params).fetchall()]
        # If strict solar_24h filter yielded 0 verified hits, relax to governorate + mark clearly
        if not rows and frame.governorate_ids:
            ph = ", ".join("?" for _ in frame.governorate_ids)
            rows = [
                dict(r)
                for r in conn.execute(
                    f"SELECT * FROM stays_v2 WHERE governorate_id IN ({ph}) LIMIT 10;",
                    frame.governorate_ids,
                ).fetchall()
            ]
    except sqlite3.OperationalError:
        return []

    out: List[RetrievedCandidate] = []
    for s in rows[:limit]:
        solar_lbl = "نعم" if s.get("power_24h_solar") == 1 else "قيد التحقق"
        cash_lbl = "نعم" if s.get("pay_on_arrival_cash") == 1 else "حسب المنصة"
        out.append(
            RetrievedCandidate(
                source_table="stays_v2",
                slug=str(s.get("slug", "")),
                name_ar=str(s.get("name_ar", "")),
                name_en=str(s.get("name_en", "")),
                governorate_id=str(s.get("governorate_id", "")),
                governorate_label=str(s.get("region_cluster", "")),
                category=str(s.get("stay_type", "stay")),
                summary_ar=f"طاقة شمسية: {solar_lbl} | الدفع عند الوصول: {cash_lbl} | المنصة: {s.get('booking_platform','')}",
                summary_en=f"Solar: {solar_lbl} | Platform: {s.get('booking_platform','')}",
                lat=s.get("lat"),
                lon=s.get("lon"),
                score=8.2,
                matched_subject_tokens=["stay"],
                extra={
                    "power_24h_solar": s.get("power_24h_solar"),
                    "booking_platform": s.get("booking_platform", ""),
                    "booking_url": s.get("booking_url", ""),
                },
            )
        )
    return out


def _retrieve_outdoor_v2(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: int = 4,
) -> List[RetrievedCandidate]:
    out: List[RetrievedCandidate] = []
    for tbl, cat_lbl in (("nature_trails", "nature_trail"), ("activities", "activity")):
        try:
            if frame.governorate_ids:
                ph = ", ".join("?" for _ in frame.governorate_ids)
                rows = [
                    dict(r)
                    for r in conn.execute(
                        f"SELECT * FROM {tbl} WHERE governorate_id IN ({ph}) LIMIT 10;",
                        frame.governorate_ids,
                    ).fetchall()
                ]
            else:
                rows = [dict(r) for r in conn.execute(f"SELECT * FROM {tbl} LIMIT 10;").fetchall()]
        except sqlite3.OperationalError:
            rows = []
        for r in rows[:limit]:
            dist = f"{r['distance_km']} كم · " if r.get("distance_km") else ""
            diff = f"الصعوبة: {r['difficulty']}" if r.get("difficulty") else ""
            adv = f" — سلامة: {r['safety_advisory']}" if r.get("safety_advisory") else ""
            out.append(
                RetrievedCandidate(
                    source_table=tbl,
                    slug=str(r.get("slug", "")),
                    name_ar=str(r.get("name_ar", "")),
                    name_en=str(r.get("name_en", "")),
                    governorate_id=str(r.get("governorate_id", "")),
                    governorate_label=str(r.get("region_cluster", "")),
                    category=str(r.get("activity_type") or cat_lbl),
                    summary_ar=f"{dist}{diff}{adv}",
                    summary_en=str(r.get("contextual_header_en") or ""),
                    lat=r.get("lat"),
                    lon=r.get("lon"),
                    score=8.6,
                    matched_subject_tokens=["outdoor"],
                )
            )
    return out[:limit]


def _retrieve_cultural_events(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: int = 4,
) -> List[RetrievedCandidate]:
    try:
        if frame.governorate_ids:
            ph = ", ".join("?" for _ in frame.governorate_ids)
            rows = [
                dict(r)
                for r in conn.execute(
                    f"SELECT * FROM cultural_events WHERE governorate_id IN ({ph}) LIMIT 10;",
                    frame.governorate_ids,
                ).fetchall()
            ]
        else:
            rows = [dict(r) for r in conn.execute("SELECT * FROM cultural_events LIMIT 10;").fetchall()]
    except sqlite3.OperationalError:
        return []
    out: List[RetrievedCandidate] = []
    for r in rows[:limit]:
        note = r.get("live_schedule_note_ar") or "تحقق من البرنامج الحي قبل الزيارة."
        out.append(
            RetrievedCandidate(
                source_table="cultural_events",
                slug=str(r.get("slug", "")),
                name_ar=str(r.get("name_ar", "")),
                name_en=str(r.get("name_en", "")),
                governorate_id=str(r.get("governorate_id", "")),
                governorate_label=str(r.get("region_cluster", "")),
                category=str(r.get("category") or "cultural_event"),
                summary_ar=f"{r.get('sub_genre') or ''} — {note}",
                summary_en=str(r.get("live_schedule_note_en") or ""),
                lat=r.get("lat"),
                lon=r.get("lon"),
                score=8.0,
                matched_subject_tokens=["cultural"],
            )
        )
    return out


def _retrieve_dishes(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: int = 5,
) -> List[RetrievedCandidate]:
    rows = [dict(r) for r in conn.execute("SELECT * FROM dishes;").fetchall()]
    target_clusters: Set[str] = {_GOV_TO_REGION_CLUSTER[g] for g in frame.governorate_ids if g in _GOV_TO_REGION_CLUSTER}
    food_terms: List[str] = []
    for fc in frame.food_categories:
        food_terms.extend(_FOOD_CAT_AR_TERMS.get(fc, (fc,)))
    if not food_terms:
        food_terms = [t for t in frame.subject_tokens if t not in ("مطاعم", "مطعم", "احسن", "افضل")]

    scored: List[RetrievedCandidate] = []
    for r in rows:
        cluster = str(r.get("region_cluster") or "")
        if target_clusters and cluster and cluster not in target_clusters and cluster != "nationwide":
            # Only allow cross-region dish if it directly matches an explicit requested food keyword
            blob_check = f"{r.get('name_ar','')} {r.get('description_ar','')} {r.get('name_en','')}"
            if not _match_tokens(blob_check, food_terms):
                continue

        blob = f"{r.get('name_ar','')} {r.get('name_en','')} {r.get('description_ar','')} {r.get('description_en','')} {r.get('category','')}"
        matched = _match_tokens(blob, food_terms) if food_terms else []
        score = 0.0
        if cluster in target_clusters:
            score += 4.0
        if matched:
            score += 6.0 * len(matched)
        # Prefer curated non-generic dishes over generic recipe dumps when no exact food term matched
        if not str(r.get("slug", "")).startswith("wasfatna_"):
            score += 1.5
        if score <= 0.0:
            continue

        scored.append(
            RetrievedCandidate(
                source_table="dishes",
                slug=str(r.get("slug", "")),
                name_ar=str(r.get("name_ar", "")),
                name_en=str(r.get("name_en", "")),
                governorate_id=frame.governorate_ids[0] if frame.governorate_ids else "",
                governorate_label=cluster,
                category=str(r.get("category", "dish")),
                summary_ar=str(r.get("description_ar", "")),
                summary_en=str(r.get("description_en", "")),
                score=round(score, 3),
                matched_subject_tokens=matched,
                extra={
                    "vegetarian_friendly": bool(r.get("vegetarian_friendly")),
                    "source": r.get("source", ""),
                    "source_url": r.get("source_url", ""),
                },
            )
        )
    scored.sort(key=lambda c: (-c.score, c.slug))
    return scored[:limit]


def _retrieve_transit_routes(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: int = 6,
) -> List[RetrievedCandidate]:
    if frame.governorate_ids:
        placeholders = ", ".join("?" for _ in frame.governorate_ids)
        rows = [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM city_transit_routes WHERE governorate_id IN ({placeholders});",
                frame.governorate_ids,
            ).fetchall()
        ]
    else:
        rows = [dict(r) for r in conn.execute("SELECT * FROM city_transit_routes LIMIT 40;").fetchall()]

    scored: List[RetrievedCandidate] = []
    for r in rows:
        blob = f"{r.get('name_ar','')} {r.get('name_en','')} {r.get('city_id','')}"
        matched = _match_tokens(blob, frame.subject_tokens + frame.neighborhoods)
        score = 3.0 + (5.0 * len(matched))
        scored.append(
            RetrievedCandidate(
                source_table="city_transit_routes",
                slug=str(r.get("route_id", r.get("id", ""))),
                name_ar=str(r.get("name_ar", "")),
                name_en=str(r.get("name_en", "")),
                governorate_id=str(r.get("governorate_id", "")),
                governorate_label=str(r.get("city_id", "")),
                category="city_transit_route",
                summary_ar=f"خط نقل داخلي ({r.get('stops_count', 0)} موقف) — المصدر: {r.get('source', 'syrian.zone')}",
                summary_en=f"Intra-city transit route ({r.get('stops_count', 0)} stops) — Source: {r.get('source', 'syrian.zone')}",
                score=round(score, 3),
                matched_subject_tokens=matched,
                extra={"stops_count": r.get("stops_count", 0), "fare_syp_note": r.get("fare_syp_note", "")},
            )
        )
    scored.sort(key=lambda c: (-c.score, c.slug))
    return scored[:limit]


def _retrieve_contacts(
    db: SyriaOfflineSearchDB,
    turn: NormalizedTurn,
    frame: QueryFrame,
    limit: int = 5,
) -> List[RetrievedCandidate]:
    topic = "emergency" if frame.hard_constraints.get("medical_emergency") else turn.clean_text
    rows = db.get_verified_contacts(topic=topic)
    out: List[RetrievedCandidate] = []
    for r in rows[:limit]:
        bits = [f"الرقم: {r.get('short_code','')}"]
        if r.get("whatsapp"):
            bits.append(f"واتساب: {r['whatsapp']}")
        if r.get("email"):
            bits.append(f"البريد: {r['email']}")
        out.append(
            RetrievedCandidate(
                source_table="verified_contacts",
                slug=str(r.get("slug", "")),
                name_ar=str(r.get("authority_ar", "")),
                name_en=str(r.get("authority_en", "")),
                governorate_id="nationwide",
                governorate_label="Syria",
                category="verified_contact",
                summary_ar=f"{' | '.join(bits)} — {r.get('instructions_ar','')}",
                summary_en=f"Code: {r.get('short_code','')} — {r.get('instructions_en','')}",
                score=10.0,
                matched_subject_tokens=["contact"],
                extra={"short_code": r.get("short_code", ""), "whatsapp": r.get("whatsapp", ""), "email": r.get("email", "")},
            )
        )
    return out


def retrieve_for_frame(
    turn: NormalizedTurn,
    frame: QueryFrame,
    *,
    db_path: Path | str = DEFAULT_DB_PATH,
    limit: int = 6,
) -> List[RetrievedCandidate]:
    """Retrieve domain-appropriate candidates strictly matched to `QueryFrame.primary_intent`."""
    path = Path(db_path)
    if not path.exists():
        return []

    intent = frame.primary_intent
    if intent == "out_of_scope" or frame.needs_clarification:
        return []

    candidates: List[RetrievedCandidate] = []
    with SyriaOfflineSearchDB(path) as db:
        conn = db._conn  # noqa: SLF001 - intentional internal read-only adapter reuse

        if intent in ("complaints_audit", "official_contacts"):
            return _retrieve_contacts(db, turn, frame, limit=limit)

        # Cross-table NAMED_ENTITY resolution via unified catalog_fts (all 20 curated tables!)
        if frame.entity_resolution_type == "NAMED_ENTITY" and frame.named_entity_candidate:
            exclude: tuple[str, ...] = ("dishes",) if intent in ("dining_discovery", "specialty_coffee", "evening_culture", "stays") else ()
            named_hits = _search_catalog_fts(
                conn,
                frame.named_entity_candidate,
                frame,
                exclude_tables=exclude,
                limit=limit,
            )
            if named_hits:
                deduped = _dedup_candidates(named_hits)
                return _attach_crowd_hints(conn, _attach_directions_if_asked(conn, turn, deduped), max_items=3)

        if intent == "stays":
            v2_stays = _retrieve_stays_v2(conn, frame, limit=limit)
            if v2_stays:
                return v2_stays
            gov = frame.governorate_ids[0] if frame.governorate_ids else None
            stays = db.search_stays(
                governorate=gov,
                stay_type=turn.clean_text,
                require_solar_24h=bool(frame.hard_constraints.get("solar_24h")),
                limit=limit,
            )
            for s in stays:
                candidates.append(
                    RetrievedCandidate(
                        source_table="stays_guide",
                        slug=str(s.get("slug", "")),
                        name_ar=str(s.get("name_ar", "")),
                        name_en=str(s.get("name_en", "")),
                        governorate_id=str(s.get("governorate_id", "")),
                        governorate_label=str(s.get("locality_ar", "")),
                        category=str(s.get("stay_type", "stay")),
                        summary_ar=str(s.get("notes_ar", "")),
                        summary_en=f"Platform: {s.get('booking_platform','')} | Solar 24h: {bool(s.get('power_24h_solar'))}",
                        score=8.0,
                        matched_subject_tokens=["stay"],
                        extra={
                            "power_24h_solar": bool(s.get("power_24h_solar")),
                            "pay_on_arrival": bool(s.get("pay_on_arrival")),
                            "booking_platform": s.get("booking_platform", ""),
                            "booking_url": s.get("booking_url", ""),
                        },
                    )
                )
            return candidates

        if intent == "city_commute":
            commute_hits = _retrieve_transit_routes(conn, frame, limit=limit)
            if any(k in turn.normalized_ar for k in ("كراج", "بولمان", "محطة", "terminal", "garage")):
                term_hits = _search_catalog_fts(
                    conn,
                    turn.clean_text,
                    frame,
                    allowed_domains=("transit",),
                    limit=limit,
                )
                seen_s = {c.slug for c in term_hits}
                return (term_hits + [c for c in commute_hits if c.slug not in seen_s])[:limit]
            return commute_hits

        if intent == "cultural_music_events":
            ev_hits = _retrieve_cultural_events(conn, frame, limit=limit)
            if ev_hits:
                return ev_hits

        if intent == "intercity_transit":
            corridors: List[RetrievedCandidate] = []
            # Batch P3b: Pullman terminals & central microbus hubs (40 records, 14/14 govs)
            if any(k in turn.normalized_ar for k in ("كراج", "بولمان", "محطة", "انطلاق", "pullman", "terminal", "garage")):
                try:
                    if frame.governorate_ids:
                        ph = ", ".join("?" for _ in frame.governorate_ids)
                        t_rows = [
                            dict(r)
                            for r in conn.execute(
                                f"SELECT * FROM pullman_terminals WHERE governorate_id IN ({ph}) LIMIT 6;",
                                frame.governorate_ids,
                            ).fetchall()
                        ]
                    else:
                        t_rows = [dict(r) for r in conn.execute("SELECT * FROM pullman_terminals LIMIT 8;").fetchall()]
                    for t in t_rows:
                        corridors.append(
                            RetrievedCandidate(
                                source_table="pullman_terminals",
                                slug=str(t.get("slug", "")),
                                name_ar=str(t.get("name_ar", "")),
                                name_en=str(t.get("name_en", "")),
                                governorate_id=str(t.get("governorate_id", "")),
                                governorate_label=str(t.get("region_cluster", "")),
                                category=str(t.get("terminal_type") or "pullman_terminal"),
                                summary_ar=str(t.get("contextual_header_ar") or t.get("notes") or ""),
                                summary_en=str(t.get("contextual_header_en") or ""),
                                lat=t.get("lat"),
                                lon=t.get("lon"),
                                score=9.2,
                                matched_subject_tokens=["terminal"],
                            )
                        )
                except sqlite3.OperationalError:
                    pass
            try:
                rows = [dict(r) for r in conn.execute("SELECT * FROM inter_city_corridors LIMIT 64;").fetchall()]
                for c in rows:
                    blob = f"{c.get('origin','')} {c.get('destination','')} {c.get('contextual_header_ar','')}"
                    if not frame.governorate_ids or any(g.replace("_", " ") in blob.lower() or g in blob.lower() for g in frame.governorate_ids):
                        corridors.append(
                            RetrievedCandidate(
                                source_table="inter_city_corridors",
                                slug=str(c.get("slug", "")),
                                name_ar=f"{c.get('origin','')} ↔ {c.get('destination','')}",
                                name_en=f"{c.get('origin','')} <-> {c.get('destination','')}",
                                governorate_id="nationwide",
                                governorate_label="Syria",
                                category="inter_city_corridor",
                                summary_ar=str(c.get("contextual_header_ar") or c.get("route_note") or ""),
                                summary_en=str(c.get("contextual_header_en") or ""),
                                score=8.2,
                                matched_subject_tokens=["corridor"],
                            )
                        )
            except sqlite3.OperationalError:
                pass
            if corridors:
                return corridors[:limit]
            for tr in db.get_transit_and_ecosystem(category=turn.clean_text)[:limit]:
                candidates.append(
                    RetrievedCandidate(
                        source_table="transit_and_crossings",
                        slug=str(tr.get("slug", "")),
                        name_ar=str(tr.get("name_ar", "")),
                        name_en=str(tr.get("name_en", "")),
                        governorate_id="nationwide",
                        governorate_label=str(tr.get("corridor_or_scope_ar", "")),
                        category=str(tr.get("category", "transit")),
                        summary_ar=str(tr.get("details_ar", "")),
                        summary_en=str(tr.get("details_en", "")),
                        score=7.5,
                        matched_subject_tokens=["transit"],
                        extra={"reference_url": tr.get("reference_url", "")},
                    )
                )
            return candidates

        if intent in ("specialty_coffee", "evening_culture"):
            candidates.extend(_retrieve_evening_zones(conn, frame, limit=limit))
            if intent == "specialty_coffee":
                candidates.extend(_retrieve_culinary_districts(conn, frame, limit=2))
            candidates.sort(key=lambda c: (-c.score, c.slug))
            return candidates[:limit]

        if intent == "religious_heritage":
            faith_hits = _retrieve_faith_sites(conn, frame, limit=limit)
            if faith_hits:
                return faith_hits

        if intent == "dining_discovery":
            # 0. Evidence-based V2.3 ranked picks (high/medium confidence only, excludes Quneitra / held_conflict!)
            try:
                clauses = [
                    "confidence IN ('high', 'medium')",
                    "governorate_id != 'quneitra'",
                    "surface_policy IN ('eligible_top5', 'show_with_disclaimer_[تحقّق محلياً]')",
                ]
                params_rk: List[Any] = []
                if frame.governorate_ids:
                    ph = ", ".join("?" for _ in frame.governorate_ids)
                    clauses.append(f"governorate_id IN ({ph})")
                    params_rk.extend(frame.governorate_ids)
                if "shawarma" in frame.food_categories:
                    clauses.append("list_id LIKE '%shawarma%'")
                elif "sweets" in frame.food_categories or "ice_cream" in frame.food_categories:
                    clauses.append("(list_id LIKE '%sweet%' OR list_id LIKE '%booza%' OR list_id LIKE '%kunafa%')")
                elif "breakfast" in frame.food_categories or "fatteh_hummus" in frame.food_categories:
                    clauses.append("(list_id LIKE '%breakfast%' OR list_id LIKE '%fatteh%')")
                elif "grilled_meat" in frame.food_categories or "kebab" in frame.food_categories:
                    clauses.append("(list_id LIKE '%kebab%' OR list_id LIKE '%grill%')")
                elif "seafood" in frame.food_categories:
                    clauses.append("list_id LIKE '%seafood%'")
                rk_rows = [
                    dict(r)
                    for r in conn.execute(
                        f"SELECT * FROM evidence_rankings WHERE {' AND '.join(clauses)} ORDER BY CASE confidence WHEN 'high' THEN 0 ELSE 1 END, score DESC, rank ASC LIMIT 5;",
                        params_rk,
                    ).fetchall()
                ]
                for rr in rk_rows:
                    nb = f" ({rr['neighborhood']})" if rr.get("neighborhood") else ""
                    rb = f" · تقييم تقديري {rr['rating_bayes']:.1f}/5" if rr.get("rating_bayes") else ""
                    conf_lbl = "ثقة عالية" if rr.get("confidence") == "high" else "ثقة متوسطة — تحقّق محلياً"
                    candidates.append(
                        RetrievedCandidate(
                            source_table="evidence_rankings",
                            slug=f"{rr['list_id']}_{rr['rank']}",
                            name_ar=str(rr["name_ar"]),
                            name_en=str(rr.get("name_en") or ""),
                            governorate_id=str(rr["governorate_id"]),
                            governorate_label=str(rr["governorate_id"]).title(),
                            category="food_ranked",
                            summary_ar=f"{rr['name_ar']}{nb} — نتيجة {rr['score']:.0f}/100 ({conf_lbl}){rb}",
                            summary_en=f"Score {rr['score']:.0f}/100 ({rr['confidence']})",
                            score=18.0 + (float(rr["score"]) / 10.0),
                            matched_subject_tokens=["food_ranked"],
                        )
                    )
            except sqlite3.OperationalError:
                pass
            # 1. Real curated culinary districts across all 14 governorates (Batch P0 / Folder 22)
            candidates.extend(_retrieve_culinary_districts(conn, frame, limit=3))
            # 2. Dishes matched by region_cluster & food keywords
            candidates.extend(_retrieve_dishes(conn, frame, limit=2))
            # 3. Strictly food/sweet/coffee places ONLY (never stadiums/palaces/viewpoints!)
            gov_filter = frame.governorate_ids[0] if len(frame.governorate_ids) == 1 else None
            place_hits = db.search_places(turn.clean_text, governorate=gov_filter, limit=15)
            for p in place_hits:
                cat = str(p.get("category", "")).lower()
                if not any(m in cat for m in _FOOD_CATEGORY_MARKERS) or cat in _NON_DINING_CATEGORIES:
                    continue
                blob = f"{p.get('name_ar','')} {p.get('name_en','')} {p.get('summary_ar','')}"
                matched = _match_tokens(blob, frame.subject_tokens)
                candidates.append(
                    RetrievedCandidate(
                        source_table="places",
                        slug=str(p.get("slug", "")),
                        name_ar=str(p.get("name_ar", "")),
                        name_en=str(p.get("name_en", "")),
                        governorate_id=str(p.get("governorate_id", "")),
                        governorate_label=str(p.get("governorate_en") or p.get("governorate_ar") or ""),
                        category=cat,
                        summary_ar=str(p.get("summary_ar", "")),
                        summary_en=str(p.get("summary_en", "")),
                        lat=p.get("lat"),
                        lon=p.get("lon"),
                        unesco_status=str(p.get("unesco_status", "none")),
                        unesco_year=p.get("unesco_year"),
                        score=round(float(p.get("score", 0.0)), 3),
                        matched_subject_tokens=matched,
                    )
                )
            candidates.sort(key=lambda c: (-c.score, c.slug))
            return candidates[:limit]

        if intent == "outdoor_activity":
            v2_outdoor = _retrieve_outdoor_v2(conn, frame, limit=limit)
            if v2_outdoor:
                return v2_outdoor
            gov = frame.governorate_ids[0] if frame.governorate_ids else None
            for ini in db.find_initiatives(activity_type=turn.clean_text, governorate=gov, limit=3):
                candidates.append(
                    RetrievedCandidate(
                        source_table="initiatives",
                        slug=str(ini.get("slug", "")),
                        name_ar=str(ini.get("name_ar", "")),
                        name_en=str(ini.get("name_en", "")),
                        governorate_id=str(ini.get("governorate_id", "")),
                        governorate_label=str(ini.get("regions_ar", "")),
                        category=str(ini.get("activity_type", "initiative")),
                        summary_ar=str(ini.get("summary_ar", "")),
                        summary_en="",
                        score=8.5,
                        matched_subject_tokens=["outdoor"],
                        extra={"difficulty": ini.get("difficulty", ""), "reference_url": ini.get("reference_url", "")},
                    )
                )
            for p in db.search_places(turn.clean_text, governorate=gov, limit=8):
                cat = str(p.get("category", "")).lower()
                if not any(m in cat for m in _OUTDOOR_CATEGORY_MARKERS):
                    continue
                candidates.append(
                    RetrievedCandidate(
                        source_table="places",
                        slug=str(p.get("slug", "")),
                        name_ar=str(p.get("name_ar", "")),
                        name_en=str(p.get("name_en", "")),
                        governorate_id=str(p.get("governorate_id", "")),
                        governorate_label=str(p.get("governorate_en") or p.get("governorate_ar") or ""),
                        category=cat,
                        summary_ar=str(p.get("summary_ar", "")),
                        summary_en=str(p.get("summary_en", "")),
                        lat=p.get("lat"),
                        lon=p.get("lon"),
                        unesco_status=str(p.get("unesco_status", "none")),
                        score=round(float(p.get("score", 0.0)), 3),
                        matched_subject_tokens=_match_tokens(f"{p.get('name_ar','')} {p.get('summary_ar','')}", frame.subject_tokens),
                    )
                )
            return candidates[:limit]

        # Medical tourism: NEVER return unverified scraped clinics
        if intent == "medical_wellness":
            return []

        # Default: heritage / religious / general places with hard governorate constraint when unambiguous
        gov_filter = frame.governorate_ids[0] if len(frame.governorate_ids) == 1 else None
        place_hits = db.search_places(turn.clean_text, governorate=gov_filter, limit=max(limit, 12))
        for p in place_hits:
            blob = f"{p.get('name_ar','')} {p.get('name_en','')} {p.get('aliases_ar','')} {p.get('summary_ar','')}"
            matched = _match_tokens(blob, frame.subject_tokens)
            candidates.append(
                RetrievedCandidate(
                    source_table="places",
                    slug=str(p.get("slug", "")),
                    name_ar=str(p.get("name_ar", "")),
                    name_en=str(p.get("name_en", "")),
                    governorate_id=str(p.get("governorate_id", "")),
                    governorate_label=str(p.get("governorate_en") or p.get("governorate_ar") or ""),
                    category=str(p.get("category", "")),
                    summary_ar=str(p.get("summary_ar", "")),
                    summary_en=str(p.get("summary_en", "")),
                    lat=p.get("lat"),
                    lon=p.get("lon"),
                    unesco_status=str(p.get("unesco_status", "none")),
                    unesco_year=p.get("unesco_year"),
                    score=round(float(p.get("score", 0.0)), 3),
                    matched_subject_tokens=matched,
                )
            )
        # Batch P3a: Query historic_hammams table directly when user asks about hammams/bathhouses
        hammam_tok = next((t for t in frame.subject_tokens if t in ("حمامات", "حمام", "الحمامات", "الحمام", "hammam", "hammams", "bathhouse")), None)
        if hammam_tok:
            try:
                sql = "SELECT h.*, g.name_en AS governorate_en, g.name_ar AS governorate_ar FROM historic_hammams h LEFT JOIN governorates g ON g.id = h.governorate_id"
                params_h: List[Any] = []
                if gov_filter:
                    sql += " WHERE h.governorate_id = ?"
                    params_h.append(gov_filter)
                sql += " ORDER BY CASE h.conservation_access_status WHEN 'operating_bathhouse' THEN 0 WHEN 'museum_or_cultural_venue' THEN 1 ELSE 2 END LIMIT 8;"
                for row in conn.execute(sql, params_h).fetchall():
                    hr = dict(row)
                    status_note = f" [{hr['conservation_access_status']}]" if hr.get("conservation_access_status") else ""
                    sched_note = f" — {hr['gender_schedule_note_ar']}" if hr.get("gender_schedule_note_ar") else ""
                    candidates.append(
                        RetrievedCandidate(
                            source_table="historic_hammams",
                            slug=str(hr.get("slug", "")),
                            name_ar=str(hr.get("name_ar", "")),
                            name_en=str(hr.get("name_en", "")),
                            governorate_id=str(hr.get("governorate_id", "")),
                            governorate_label=str(hr.get("governorate_en") or hr.get("governorate_ar") or ""),
                            category="historic_hammam",
                            summary_ar=f"{hr.get('summary_ar') or hr.get('contextual_header_ar') or ''}{status_note}{sched_note}",
                            summary_en=str(hr.get("summary_en") or hr.get("contextual_header_en") or ""),
                            lat=hr.get("lat"),
                            lon=hr.get("lon"),
                            unesco_status="inscribed" if hr.get("unesco_status") == "inscribed" else "none",
                            score=24.0,
                            matched_subject_tokens=[hammam_tok],
                        )
                    )
            except sqlite3.OperationalError:
                pass
            # Also match singular stem "حمام" inside places when user asks plural "حمامات"
            try:
                sql = "SELECT p.*, g.name_en AS governorate_en, g.name_ar AS governorate_ar FROM places p JOIN governorates g ON g.id = p.governorate_id WHERE (p.name_ar LIKE '%حمام%' OR p.name_en LIKE '%hammam%' OR p.name_en LIKE '%bath%')"
                params_p: List[Any] = []
                if gov_filter:
                    sql += " AND p.governorate_id = ?"
                    params_p.append(gov_filter)
                for row in conn.execute(sql + " LIMIT 4;", params_p).fetchall():
                    pr = dict(row)
                    if not any(c.slug == pr.get("slug") for c in candidates):
                        candidates.append(
                            RetrievedCandidate(
                                source_table="places",
                                slug=str(pr.get("slug", "")),
                                name_ar=str(pr.get("name_ar", "")),
                                name_en=str(pr.get("name_en", "")),
                                governorate_id=str(pr.get("governorate_id", "")),
                                governorate_label=str(pr.get("governorate_en") or pr.get("governorate_ar") or ""),
                                category=str(pr.get("category", "")),
                                summary_ar=str(pr.get("summary_ar", "")),
                                summary_en=str(pr.get("summary_en", "")),
                                lat=pr.get("lat"),
                                lon=pr.get("lon"),
                                unesco_status=str(pr.get("unesco_status", "none")),
                                score=20.0,
                                matched_subject_tokens=[hammam_tok],
                            )
                        )
            except sqlite3.OperationalError:
                pass

        # Batch P3c/d/e: Direct lookup across museums, artisan_crafts, souqs_and_khans, archaeological_sites
        _p3_table_triggers = (
            ("museums", ("متحف", "متاحف", "museum", "museums"), "museum", 21.0),
            ("artisan_crafts", ("حرف", "حرفة", "صناعة", "صابون", "بروكار", "نحاس", "فسيفساء", "craft", "artisan", "soap", "brocade"), "artisan_craft", 20.5),
            ("souqs_and_khans", ("سوق", "اسواق", "أسواق", "خان", "خانات", "بازار", "souq", "souk", "khan", "bazaar"), "souq_or_khan", 20.5),
            ("archaeological_sites", ("قلعة", "قلاع", "حصن", "تل", "اثار", "آثار", "citadel", "castle", "fortress", "archaeological"), "archaeological_site", 20.0),
        )
        for tbl_name, triggers, cat_label, base_score in _p3_table_triggers:
            hit_tok = next((t for t in frame.subject_tokens if any(tr in t for tr in triggers)), None)
            if not hit_tok:
                continue
            try:
                sql = f"SELECT t.*, g.name_en AS governorate_en, g.name_ar AS governorate_ar FROM {tbl_name} t LEFT JOIN governorates g ON g.id = t.governorate_id"
                params_t: List[Any] = []
                if gov_filter:
                    sql += " WHERE t.governorate_id = ?"
                    params_t.append(gov_filter)
                for row in conn.execute(sql + " LIMIT 6;", params_t).fetchall():
                    tr = dict(row)
                    if any(c.slug == tr.get("slug") for c in candidates):
                        continue
                    blob = f"{tr.get('name_ar','')} {tr.get('name_en','')} {tr.get('contextual_header_ar','')}"
                    matched = _match_tokens(blob, frame.subject_tokens) or [hit_tok]
                    candidates.append(
                        RetrievedCandidate(
                            source_table=tbl_name,
                            slug=str(tr.get("slug", "")),
                            name_ar=str(tr.get("name_ar", "")),
                            name_en=str(tr.get("name_en", "")),
                            governorate_id=str(tr.get("governorate_id", "")),
                            governorate_label=str(tr.get("governorate_en") or tr.get("governorate_ar") or ""),
                            category=cat_label,
                            summary_ar=str(tr.get("contextual_header_ar") or tr.get("access_note_ar") or ""),
                            summary_en=str(tr.get("contextual_header_en") or tr.get("access_note_en") or ""),
                            lat=tr.get("lat"),
                            lon=tr.get("lon"),
                            unesco_status="inscribed" if tr.get("unesco_status") == "inscribed" else ("tentative" if tr.get("unesco_status") == "tentative" else "none"),
                            score=base_score,
                            matched_subject_tokens=matched,
                        )
                    )
            except sqlite3.OperationalError:
                pass
        candidates.sort(key=lambda c: (-len(c.matched_subject_tokens), -c.score, c.slug))
        # Merge cross-table catalog_fts hits so any entity in any of the 20 curated tables is discoverable!
        existing_keys = {(c.source_table, c.slug) for c in candidates}
        for fc in _search_catalog_fts(conn, turn.clean_text, frame, limit=limit):
            if (fc.source_table, fc.slug) not in existing_keys:
                candidates.append(fc)
                existing_keys.add((fc.source_table, fc.slug))
        candidates.sort(key=lambda c: (-len(c.matched_subject_tokens), -c.score, c.slug))
        deduped = _dedup_candidates(candidates)
        return _attach_crowd_hints(conn, _attach_directions_if_asked(conn, turn, deduped[:limit]), max_items=3)
