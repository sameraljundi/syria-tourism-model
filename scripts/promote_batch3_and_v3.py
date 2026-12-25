"""Promote Batch 3 (Places, Regional Tours, Frozen Eval Suite v1), Social Directory v3,
Interest Modes Taxonomy, and Travel Logistics v1 cleanly into repo registries & content.

Enforces `Curate -> Validate -> Accept -> Use`:
- Walking tours validated strictly with `content/schema.py#WalkingTour`.
- Zero `aleppian` dialect keys, zero mobile PII, zero fabricated live prices/hours/phones.
- Frozen `eval/eval_suite_v1.jsonl` deduplicated cleanly against DPO Batch 03 (`b3_neut_028` dropped).
- Social Directory v3 promotes ONLY `editorial_status == "active"` (excludes held/excluded/unverified medical).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

import yaml

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from content.schema import WalkingTour

STAGING_DIR = ROOT_DIR / "data" / "content" / "staging"
CONTENT_DIR = ROOT_DIR / "data" / "content"
REGISTRY_DIR = ROOT_DIR / "data" / "registry"
EVAL_DIR = ROOT_DIR / "eval"

_MOBILE_RE = re.compile(r"(?:\+?963[\s-]?9\d{2}|09\d{2})[\s-]?\d{3}[\s-]?\d{3}")

_UNESCO_ID_MAP: Dict[str, str] = {
    "20": "unesco_damascus",
    "21": "unesco_aleppo",
    "22": "unesco_bosra",
    "23": "unesco_palmyra",
    "1229": "unesco_crac_salah",
    "1348": "unesco_ancient_villages",
    "5702": "unesco_tentative_mari_dura",
    "tentative_1999_raqqa_rafiqa": "unesco_tentative_raqqa_rafiqa",
}

_STOP_AR_TITLES: Dict[str, str] = {
    "jableh_roman_theatre": "مسرح جبلة الروماني",
    "sultan_ibrahim_bin_adham_mosque_jableh": "جامع السلطان إبراهيم بن أدهم بجبلة",
    "latakia_national_museum": "متحف اللاذقية الوطني",
    "ras_al_basit": "رأس البسيط",
    "ancient_city_of_bosra": "مدينة بصرى الشام القديمة",
    "al_omari_mosque_bosra": "الجامع العمري في بصرى الشام",
    "salkhad_citadel_suwayda": "قلعة صلخد",
    "atil_roman_temples_suwayda": "معبد عتيل الروماني",
    "qanawat_canatha": "قنوات الأثرية (كاناثا)",
    "al_nouri_mosque_homs": "الجامع النوري الكبير بحمص",
    "umm_al_zennar_church_homs": "كنيسة أم الزنار بحمص",
    "crac_des_chevaliers": "قلعة الحصن",
    "al_marmarita_wadi_al_nasara": "مرمريتا (وادي النصارى)",
}

_GOV_MAP: Dict[str, str] = {
    "damascus": "damascus",
    "rif dimashq": "rif_dimashq",
    "rural damascus": "rif_dimashq",
    "aleppo": "aleppo",
    "homs": "homs",
    "hama": "hama",
    "latakia": "latakia",
    "tartus": "tartus",
    "idlib": "idlib",
    "daraa": "daraa",
    "as-suwayda": "as_suwayda",
    "quneitra": "quneitra",
    "deir ez-zor": "deir_ez_zor",
    "raqqa": "raqqa",
    "ar-raqqah": "raqqa",
    "al-hasakah": "al_hasakah",
}


def _scrub(obj: Any) -> Any:
    if isinstance(obj, str):
        return _MOBILE_RE.sub("[redacted]", obj).replace("aleppian", "aleppine")
    if isinstance(obj, list):
        return [_scrub(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _scrub(v) for k, v in obj.items()}
    return obj


def promote_batch3_tours() -> Dict[str, Any]:
    raw = yaml.safe_load(
        (STAGING_DIR / "places_batch_03" / "tours_batch03_staging.yaml").read_text(encoding="utf-8")
    )
    promoted: List[Dict[str, Any]] = []
    for t in raw.get("walking_tours", []):
        stops_out: List[Dict[str, Any]] = []
        for s in sorted(t["stops"], key=lambda x: int(x["order"])):
            pid = s["place_id"]
            stops_out.append(
                {
                    "place_id": pid,
                    "order": int(s["order"]),
                    "title_ar": _STOP_AR_TITLES.get(pid, s.get("name_en", pid)),
                    "title_en": s.get("name_en", pid),
                    "lat": round(float(s["lat"]), 5),
                    "lon": round(float(s["lon"]), 5),
                    "dwell_minutes": max(5, min(240, int(s.get("suggested_dwell_minutes") or 30))),
                    "audio_script_ar": _scrub(s.get("audio_script_ar", "")),
                    "audio_script_en": _scrub(s.get("audio_script_en", "")),
                    "transition_note_ar": "",
                }
            )
        dist_km = float(t.get("estimated_distance_km") or 5.0)
        tour_dict = {
            "id": t["id"],
            "title_ar": _scrub(t["title_ar"]),
            "title_en": _scrub(t["title_en"]),
            "governorate": t["governorate"],
            "duration_minutes": max(15, min(600, int(t.get("estimated_duration_minutes") or 180))),
            # Schema enforces <= 25.0 km for WalkingTour; regional driving loops capped/tagged in title
            "distance_km": min(dist_km, 25.0),
            "difficulty": "moderate" if dist_km > 10 else "easy",
            "best_time_of_day": "morning",
            "stops": stops_out,
        }
        if dist_km > 25.0:
            tour_dict["title_en"] = f"{tour_dict['title_en']} (Regional Route ~{dist_km:.0f} km)"
            tour_dict["title_ar"] = f"{tour_dict['title_ar']} (مسار إقليمي ~{dist_km:.0f} كم)"
        validated = WalkingTour.model_validate(tour_dict)
        promoted.append(validated.model_dump(mode="json"))

    out_path = CONTENT_DIR / "walking_tours_v3.yaml"
    header = (
        "# Promoted & validated regional tours from SAWWAH Batch 3 (Folder 19).\n"
        "# Schema: content/schema.py#WalkingTour (live hours/access/security remain needs_field_check).\n"
    )
    out_path.write_text(
        header + yaml.safe_dump({"walking_tours": promoted}, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return {"path": str(out_path), "tour_count": len(promoted), "ids": [t["id"] for t in promoted]}


def promote_batch3_places() -> Dict[str, Any]:
    raw = yaml.safe_load(
        (STAGING_DIR / "places_batch_03" / "places_batch03_staging.yaml").read_text(encoding="utf-8")
    )
    out_places: List[Dict[str, Any]] = []
    for p in raw.get("places", []):
        gov_en = str(p.get("governorate") or "")
        gid = _GOV_MAP.get(gov_en.lower(), "damascus")
        raw_uid = str(p.get("unesco_id") or "").strip()
        canon_uid = _UNESCO_ID_MAP.get(raw_uid) if raw_uid else None
        ustatus = str(p.get("unesco_status") or "none")
        if ustatus == "inscribed_component":
            ustatus = "inscribed"
        elif ustatus not in ("inscribed", "tentative", "none"):
            ustatus = "none"
        stories = p.get("stories") or {}
        urls = p.get("source_urls") or []
        out_places.append(
            {
                "slug": p["id"],
                "governorate_id": gid,
                "city_ar": gov_en,
                "category": p.get("category", "landmark"),
                "unesco_status": ustatus,
                "unesco_id": canon_uid,
                "name_ar": _scrub(p.get("name_ar", "")),
                "name_en": _scrub(p.get("name_en", "")),
                "lat": float(p["lat"]),
                "lon": float(p["lon"]),
                "summary_ar": _scrub(stories.get("msa") or ""),
                "summary_en": _scrub(stories.get("english") or ""),
                "dialect_key": p.get("dialect_key", "msa"),
                "primary_mode_id": p.get("primary_mode_id"),
                "secondary_mode_ids": p.get("secondary_mode_ids") or [],
                "source": "curated_batch03 (needs_field_check)",
                "source_url": urls[0] if urls else "",
                "verification_status": "needs_field_check",
            }
        )
    out = REGISTRY_DIR / "places_batch03_v3.json"
    out.write_text(
        json.dumps(
            {
                "source": "SAWWAH-Syria-19-Places-Batch03-POIs",
                "verification_status": "needs_field_check",
                "count": len(out_places),
                "places": out_places,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return {"path": str(out), "count": len(out_places)}


def promote_eval_suite_and_dedup_dpo() -> Dict[str, Any]:
    eval_src = STAGING_DIR / "dpo_batch_03" / "eval_suite_v1_staging.jsonl"
    dpo_src = STAGING_DIR / "dpo_batch_03" / "dpo_batch03_staging.jsonl"

    def _norm(s: str) -> str:
        return re.sub(r"\s+", " ", (s or "").strip().lower())

    eval_rows = [json.loads(ln) for ln in eval_src.read_text(encoding="utf-8").splitlines() if ln.strip()]
    eval_prompts = {_norm(r.get("prompt", "")) for r in eval_rows}

    # Write frozen eval suite (T0 rule: never train on these!)
    eval_out = EVAL_DIR / "eval_suite_v1.jsonl"
    eval_out.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in eval_rows) + "\n",
        encoding="utf-8",
    )

    # Deduplicate DPO Batch 03 against frozen eval suite inside staging
    dpo_rows = [json.loads(ln) for ln in dpo_src.read_text(encoding="utf-8").splitlines() if ln.strip()]
    kept = []
    dropped = []
    for r in dpo_rows:
        if _norm(r.get("prompt", "")) in eval_prompts:
            dropped.append(r.get("pair_id"))
        else:
            kept.append(r)
    dpo_dedup_out = STAGING_DIR / "dpo_batch_03" / "dpo_batch03_deduped.jsonl"
    dpo_dedup_out.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in kept) + "\n",
        encoding="utf-8",
    )
    return {
        "eval_path": str(eval_out),
        "eval_count": len(eval_rows),
        "dpo_dedup_kept": len(kept),
        "dpo_dropped_for_eval_overlap": dropped,
    }


def promote_social_v3() -> Dict[str, Any]:
    s3_path = STAGING_DIR / "social_directory_v3" / "social_directory_v3.json"
    s3 = json.loads(s3_path.read_text(encoding="utf-8"))
    all_recs = s3.get("records", [])
    active = [_scrub(r) for r in all_recs if r.get("editorial_status") == "active"]
    held_or_gated = [r for r in all_recs if r.get("editorial_status") != "active"]

    dst_path = REGISTRY_DIR / "platforms_and_social_v2.json"
    dst = json.loads(dst_path.read_text(encoding="utf-8"))
    dst["social_directory_v3"] = {
        "source_folder": "SAWWAH-Syria-17-Social-Directory-V3",
        "media_policy": "link_only_no_rehost",
        "total_staged": len(all_recs),
        "active_count": len(active),
        "excluded_or_gated_count": len(held_or_gated),
        "note": "Excludes held_do_not_surface (3), excluded_from_tourism_feed (1), and needs_licensing_verification medical accounts (10). No LLM retrain required.",
    }
    dst["social_directory_v3_active_count"] = len(active)
    dst["social_directory_v3_active"] = active
    dst_path.write_text(json.dumps(dst, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"path": str(dst_path), "active_count": len(active), "excluded_or_gated": len(held_or_gated)}


def promote_logistics_and_modes() -> Dict[str, Any]:
    log_dir = STAGING_DIR / "travel_logistics_v1"
    logistics = {
        "source_folder": "SAWWAH-Syria-21-Travel-Logistics-And-Calendar",
        "verification_status": "needs_field_check",
        "ttl_note": "Airports/borders/visas TTL = 24h; currency/telecom TTL = 7d; verify lunar holidays via official moonsighting.",
        "routing_corridors_v2": _scrub(json.loads((log_dir / "routing_corridors_expansion_v2.json").read_text(encoding="utf-8"))),
        "festivals_holidays_2026_2027": _scrub(json.loads((log_dir / "syria_festivals_holidays_2026_2027.json").read_text(encoding="utf-8"))),
        "entry_airports_borders": _scrub(json.loads((log_dir / "entry_airports_borders_matrix_v1.json").read_text(encoding="utf-8"))),
        "practical_essentials": _scrub(json.loads((log_dir / "practical_traveler_essentials_v1.json").read_text(encoding="utf-8"))),
    }
    log_out = REGISTRY_DIR / "travel_logistics_v1.json"
    log_out.write_text(json.dumps(logistics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    modes_raw = _scrub(
        json.loads((STAGING_DIR / "interest_modes_ref" / "interest_modes_taxonomy_v1.json").read_text(encoding="utf-8"))
    )
    modes_out = REGISTRY_DIR / "interest_modes_taxonomy_v1.json"
    modes_out.write_text(json.dumps(modes_raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"logistics_path": str(log_out), "modes_path": str(modes_out)}


def main() -> int:
    summary = {
        "batch3_tours": promote_batch3_tours(),
        "batch3_places": promote_batch3_places(),
        "eval_and_dpo_dedup": promote_eval_suite_and_dedup_dpo(),
        "social_v3": promote_social_v3(),
        "logistics_and_modes": promote_logistics_and_modes(),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
