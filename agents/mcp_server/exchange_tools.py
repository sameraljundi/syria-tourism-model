"""Read-only v2.3 data exchange helpers and quarantined curation intake tools for MCP & A2A.

Security & Governance Boundary (`Curate -> Validate -> Accept -> Use`):
- Read helpers ONLY read accepted registries (`data/registry/*.json`) and `data/offline_pack/`.
- `validate_staging_record` is a pure read-only dry-run validator.
- `submit_staging_batch` writes ONLY inside `data/content/staging/inbox/<batch_id>.json`
  with forced `verification_status: "needs_field_check"`. It can NEVER modify `data/registry/`,
  `data/content/*.yaml`, or `data/offline_pack/syria_tourism_offline.sqlite`.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import urlparse

ROOT_DIR = Path(__file__).resolve().parents[2]
REGISTRY_DIR = ROOT_DIR / "data" / "registry"
OFFLINE_PACK_DIR = ROOT_DIR / "data" / "offline_pack"
STAGING_INBOX_DIR = ROOT_DIR / "data" / "content" / "staging" / "inbox"

VALID_VERDICTS: frozenset[str] = frozenset(
    {
        "approved_open_ingest",
        "link_or_reference_only",
        "partner_or_permission_required",
        "restricted_do_not_scrape",
    }
)
TRACKER_DOMAINS: tuple[str, ...] = (
    "vidiq.com",
    "reachmedia.network",
    "instastatistics.com",
    "zolotube.com",
    "tele.garden",
    "starngage",
    "socialblade",
)
PLAT_DOMAINS: Dict[str, tuple[str, ...]] = {
    "instagram": ("instagram.com",),
    "facebook": ("facebook.com", "fb.com"),
    "youtube": ("youtube.com", "youtu.be"),
    "tiktok": ("tiktok.com",),
    "telegram": ("t.me", "telegram.me"),
    "x": ("x.com", "twitter.com"),
}
CANONICAL_GOV_IDS: frozenset[str] = frozenset(
    {
        "damascus",
        "rif_dimashq",
        "aleppo",
        "homs",
        "hama",
        "latakia",
        "tartus",
        "idlib",
        "daraa",
        "as_suwayda",
        "quneitra",
        "deir_ez_zor",
        "raqqa",
        "al_hasakah",
        "national",
        "all_syria",
        "international",
    }
)
_BATCH_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
_MOBILE_PII_RE = re.compile(r"(?:\+?963[\s-]?9\d{2}|09\d{2})[\s-]?\d{3}[\s-]?\d{3}")


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


# ----------------------------------------------------------------------
# Read-only v2.3 Data Exchange Helpers
# ----------------------------------------------------------------------
def get_city_transit(city_id: str = "", query: str = "", limit: int = 50) -> Dict[str, Any]:
    """Return `syrian.zone` intra-city transit cities and routes (14 cities, 138 routes)."""
    data = _load_json(REGISTRY_DIR / "syrian_zone_city_transit.json")
    cities = data.get("cities", [])
    routes = list(data.get("routes", []))
    cid = city_id.strip().lower()
    ql = query.strip().lower()
    if cid:
        routes = [r for r in routes if str(r.get("city_id", "")).lower() == cid]
    if ql:
        routes = [
            r
            for r in routes
            if ql in str(r.get("name_ar", "")).lower() or ql in str(r.get("name_en", "")).lower()
        ]
    capped = max(1, min(limit, 200))
    return {
        "source": data.get("source", "syrian.zone (المساحة السورية — open source)"),
        "source_url": data.get("source_url", "https://syrian.zone/transit"),
        "license_note": data.get("license_note", "Attributed to syrian.zone; fares needs_field_check."),
        "city_count": len(cities),
        "total_matching_routes": len(routes),
        "cities": cities,
        "routes": routes[:capped],
    }


def search_dishes(
    region: str = "",
    query: str = "",
    include_wasfatna: bool = True,
    limit: int = 40,
) -> Dict[str, Any]:
    """Search curated regional Syrian dishes (30) and MIT Wasfatna recipes (92)."""
    data = _load_json(REGISTRY_DIR / "syrian_dishes_catalog_v2.json")
    items: List[Dict[str, Any]] = [{**d, "kind": "curated_dish"} for d in data.get("dishes", [])]
    if include_wasfatna:
        for r in data.get("wasfatna_recipes", []):
            items.append(
                {
                    "id": f"wasfatna_{r.get('slug', '')}",
                    "name_ar": r.get("title_ar", ""),
                    "name_en": r.get("title_en") or "",
                    "region_cluster": r.get("dialect_key") or "national",
                    "category": "recipe_wasfatna",
                    "author_credit": r.get("author_credit") or "",
                    "source": r.get("source", "syrian.zone / وصفاتنا (wasfatna)"),
                    "source_url": r.get("source_url", "https://syrian.zone/recipes"),
                    "license": r.get("license", "MIT"),
                    "kind": "wasfatna_recipe",
                }
            )
    reg_l = region.strip().lower()
    ql = query.strip().lower()
    if reg_l:
        items = [x for x in items if str(x.get("region_cluster", "")).lower() == reg_l]
    if ql:
        items = [
            x
            for x in items
            if ql in str(x.get("name_ar", "")).lower() or ql in str(x.get("name_en", "")).lower()
        ]
    capped = max(1, min(limit, 150))
    return {
        "sources": data.get("sources", []),
        "license_note": data.get("license_note", ""),
        "total_matching": len(items),
        "dishes": items[:capped],
    }


def search_official_and_social(
    kind: str = "all",
    category: str = "",
    region: str = "",
    query: str = "",
    limit: int = 40,
) -> Dict[str, Any]:
    """Search 264 MIT SyOfficial entities and 81 active Sprint 2 creators/NGOs (zero held rows)."""
    kind_l = (kind or "all").strip().lower()
    cat_l = category.strip().lower()
    reg_l = region.strip().lower()
    ql = query.strip().lower()
    capped = max(1, min(limit, 300))

    official_out: List[Dict[str, Any]] = []
    social_out: List[Dict[str, Any]] = []

    if kind_l in ("all", "official", "syofficial"):
        sdata = _load_json(REGISTRY_DIR / "syofficial_directory_v2.json")
        ents = list(sdata.get("entities", []))
        if cat_l:
            ents = [e for e in ents if str(e.get("category_id", "")).lower() == cat_l]
        if reg_l:
            ents = [
                e
                for e in ents
                if reg_l in str(e.get("governorate_id") or "").lower()
                or reg_l in str(e.get("dialect_key") or "").lower()
            ]
        if ql:
            ents = [
                e
                for e in ents
                if ql in str(e.get("name_ar", "")).lower()
                or ql in str(e.get("name_en", "")).lower()
                or ql in str(e.get("id", "")).lower()
            ]
        official_out = ents[:capped]

    if kind_l in ("all", "social", "creators", "ngo"):
        pdata = _load_json(REGISTRY_DIR / "platforms_and_social_v2.json")
        accs = [
            a
            for a in pdata.get("curated_creators_and_ngos", [])
            if a.get("editorial_status") == "active"
        ]
        if cat_l:
            accs = [a for a in accs if str(a.get("trust_tier", "")).lower() == cat_l]
        if reg_l:
            accs = [
                a
                for a in accs
                if reg_l in str(a.get("region_cluster", "")).lower()
                or reg_l in str(a.get("dialect", "")).lower()
                or reg_l in str(a.get("governorate") or "").lower()
            ]
        if ql:
            accs = [
                a
                for a in accs
                if ql in str(a.get("handle") or "").lower()
                or ql in str(a.get("org_name") or "").lower()
                or any(ql in str(t).lower() for t in (a.get("topics") or []))
            ]
        social_out = accs[:capped]

    return {
        "kind": kind_l,
        "media_policy": "link_only_no_rehost",
        "sources": [
            "syrian.zone/syofficial (MIT)",
            "SAWWAH-Syria-14-Social-Creators-Sprint2 (active only, held rows excluded)",
        ],
        "official_count": len(official_out),
        "social_count": len(social_out),
        "official_entities": official_out,
        "social_accounts": social_out,
    }


def get_pack_manifest() -> Dict[str, Any]:
    """Return offline pack metadata, live SQLite table counts, delta URLs, and attributions."""
    manifest = _load_json(OFFLINE_PACK_DIR / "manifest.json")
    db_path = OFFLINE_PACK_DIR / "syria_tourism_offline.sqlite"
    pmtiles_path = OFFLINE_PACK_DIR / "syria.pmtiles"
    live_counts: Dict[str, int] = {}
    if db_path.exists():
        conn = sqlite3.connect(db_path)
        try:
            for tbl in (
                "governorates",
                "unesco_registry",
                "places",
                "stays_guide",
                "initiatives",
                "dishes",
                "official_accounts",
                "city_transit_routes",
                "verified_contacts",
            ):
                try:
                    live_counts[tbl] = int(conn.execute(f"SELECT COUNT(*) FROM {tbl};").fetchone()[0])
                except sqlite3.OperationalError:
                    continue
        finally:
            conn.close()
    return {
        **manifest,
        "live_table_counts": live_counts,
        "pmtiles_available": pmtiles_path.exists(),
        "pmtiles_size_bytes": pmtiles_path.stat().st_size if pmtiles_path.exists() else 0,
        "download_urls": {
            "sqlite_zst": "/api/pack/download",
            "sqlite_raw": "/api/pack/sqlite",
            "geojson": "/api/map/geojson",
            "pmtiles": "/api/map/syria.pmtiles" if pmtiles_path.exists() else None,
            "city_transit": "/api/transit/all",
        },
        "attributions": [
            "syrian.zone (المساحة السورية) — MIT open source",
            "Wasfatna (وصفاتنا, github.com/hadealahmad/wasfatna) — MIT",
            "OpenStreetMap contributors / HOTOSM — ODC-ODbL",
            "Pleiades Ancient World — CC-BY 3.0",
            "Wikivoyage — CC-BY-SA",
        ],
    }


# ----------------------------------------------------------------------
# Sandboxed Curation Validation & Quarantined Staging Intake
# ----------------------------------------------------------------------
def _validate_social_record(rec: Dict[str, Any]) -> List[str]:
    errs: List[str] = []
    raw_s = json.dumps(rec, ensure_ascii=False)
    if "aleppian" in raw_s.lower():
        errs.append("Legacy spelling 'aleppian' forbidden; use canonical 'aleppine'.")
    if _MOBILE_PII_RE.search(raw_s):
        errs.append("Possible Syrian mobile PII detected; redact before staging.")
    verdict = rec.get("verdict") or rec.get("curation_verdict")
    if verdict not in VALID_VERDICTS:
        errs.append(f"Invalid verdict '{verdict}'; expected one of {sorted(VALID_VERDICTS)}.")
    plat = str(rec.get("platform") or "").lower()
    if plat not in PLAT_DOMAINS:
        errs.append(f"Invalid platform '{plat}'; expected one of {sorted(PLAT_DOMAINS)}.")
    purl = rec.get("profile_url")
    if purl:
        pl = str(purl).lower()
        if any(t in pl for t in TRACKER_DOMAINS):
            errs.append(f"Tracker/mirror URL forbidden in profile_url (move to evidence_url): {purl}")
        if "/_u/" in pl:
            errs.append("Instagram '/_u/' redirect must be normalized in profile_url.")
        if any(seg in pl for seg in ("/reel/", "/p/", "/posts/", "/video/", "watch?v=")):
            errs.append("Single-post URL must go in sample_post_url, not profile_url.")
        host = urlparse(pl).netloc.replace("www.", "")
        expected = PLAT_DOMAINS.get(plat, ())
        if expected and not any(host == d or host.endswith("." + d) for d in expected):
            errs.append(f"Cross-platform URL '{purl}' does not match platform '{plat}'.")
    gov = rec.get("governorate")
    if gov is not None and str(gov).lower() not in CANONICAL_GOV_IDS:
        errs.append(f"Non-canonical governorate '{gov}'.")
    sid = rec.get("syofficial_entity_id")
    if sid:
        syoff = _load_json(REGISTRY_DIR / "syofficial_directory_v2.json")
        known_ids = {e["id"] for e in syoff.get("entities", [])}
        if known_ids and sid not in known_ids:
            errs.append(f"Unknown syofficial_entity_id '{sid}'.")
    return errs


def validate_staging_record(batch_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Dry-run validate a single candidate record (`social`, `place`, `tour`, or `dpo`)."""
    btype = (batch_type or "").strip().lower()
    errors: List[str] = []

    if btype == "social":
        errors.extend(_validate_social_record(payload))
    elif btype == "place":
        raw_s = json.dumps(payload, ensure_ascii=False)
        if "aleppian" in raw_s.lower():
            errors.append("Legacy spelling 'aleppian' forbidden; use 'aleppine'.")
        if _MOBILE_PII_RE.search(raw_s):
            errors.append("Possible Syrian mobile PII detected.")
        try:
            from content.schema import RichPlaceContent

            RichPlaceContent.model_validate(payload)
        except Exception as exc:
            errors.append(str(exc))
    elif btype == "tour":
        raw_s = json.dumps(payload, ensure_ascii=False)
        if "aleppian" in raw_s.lower():
            errors.append("Legacy spelling 'aleppian' forbidden; use 'aleppine'.")
        try:
            from content.schema import WalkingTour

            WalkingTour.model_validate(payload)
        except Exception as exc:
            errors.append(str(exc))
    elif btype == "dpo":
        for req_k in ("prompt", "chosen", "rejected"):
            if not str(payload.get(req_k) or "").strip():
                errors.append(f"Missing required DPO field '{req_k}'.")
        if not (payload.get("pair_id") or payload.get("id")):
            errors.append("Missing required DPO identifier ('pair_id' or 'id').")
        raw_s = json.dumps(payload, ensure_ascii=False)
        if "aleppian" in raw_s.lower():
            errors.append("Legacy spelling 'aleppian' forbidden; use 'aleppine'.")
        chosen = str(payload.get("chosen") or "")
        rejected = str(payload.get("rejected") or "")
        if chosen and rejected:
            from training.v2_alignment.validate_dpo import _is_english_only, _is_primarily_arabic

            if _is_primarily_arabic(chosen) and _is_english_only(rejected):
                errors.append("Language mismatch: Arabic chosen paired with English-only rejected.")
    else:
        errors.append(f"Unsupported batch_type '{batch_type}'. Expected: social, place, tour, dpo.")

    return {"valid": len(errors) == 0, "batch_type": btype, "errors": errors}


def submit_staging_batch(
    batch_id: str,
    batch_type: str,
    records: List[Dict[str, Any]],
    submitter: str = "curation_agent",
    inbox_dir: Path | None = None,
) -> Dict[str, Any]:
    """Validate and quarantine a submitted batch into `data/content/staging/inbox/<batch_id>.json`.

    Never touches production registries or the offline SQLite database.
    """
    bid = (batch_id or "").strip().lower()
    if not _BATCH_ID_RE.match(bid):
        return {
            "accepted_to_inbox": False,
            "error": "Invalid batch_id; use lowercase letters, digits, '-' or '_' (2-64 chars).",
        }
    if not records or not isinstance(records, list):
        return {"accepted_to_inbox": False, "error": "records must be a non-empty list of objects."}

    report: List[Dict[str, Any]] = []
    error_count = 0
    quarantined_records: List[Dict[str, Any]] = []
    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            error_count += 1
            report.append({"index": idx, "valid": False, "errors": ["Record must be a JSON object."]})
            continue
        res = validate_staging_record(batch_type, rec)
        if not res["valid"]:
            error_count += 1
            report.append({"index": idx, "valid": False, "errors": res["errors"]})
        else:
            # Force staging quarantine status on every submitted record
            copy = dict(rec)
            copy["verification_status"] = "needs_field_check"
            quarantined_records.append(copy)

    if error_count > 0:
        return {
            "accepted_to_inbox": False,
            "batch_id": bid,
            "batch_type": batch_type,
            "records_submitted": len(records),
            "error_count": error_count,
            "validation_errors": report,
        }

    target_dir = Path(inbox_dir) if inbox_dir is not None else STAGING_INBOX_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    out_file = (target_dir / f"{bid}.json").resolve()
    if target_dir.resolve() not in out_file.parents:
        return {"accepted_to_inbox": False, "error": "Invalid inbox target path."}

    envelope = {
        "batch_id": bid,
        "batch_type": batch_type.strip().lower(),
        "submitter": submitter.strip() or "curation_agent",
        "submitted_at": datetime.now(timezone.utc).isoformat(),
        "gate_stage": "curate_quarantined_inbox",
        "verification_status": "needs_field_check",
        "record_count": len(quarantined_records),
        "records": quarantined_records,
    }
    out_file.write_text(json.dumps(envelope, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "accepted_to_inbox": True,
        "batch_id": bid,
        "batch_type": batch_type.strip().lower(),
        "record_count": len(quarantined_records),
        "inbox_path": str(out_file),
        "verification_status": "needs_field_check",
        "note": "Quarantined in staging/inbox/. Requires human Accept before promotion to production packs.",
    }
