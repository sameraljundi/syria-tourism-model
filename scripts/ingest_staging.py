"""Normalize curated Google Drive staging batches into PR 1 / PR 2 schemas for local audit.

Never writes to `data/offline_pack/` or accepted `data/content/*.yaml` — outputs strictly
into a staging/audit directory so human sign-off (Stage 3: 'Accept') remains mandatory.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import yaml

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from content.validate import validate_content_dir
from training.v2_alignment.validate_dpo import validate_dpo_jsonl

UNESCO_REF_MAP: Dict[str, str] = {
    "20": "unesco_damascus",
    "21": "unesco_aleppo",
    "22": "unesco_bosra",
    "23": "unesco_palmyra",
    "1229": "unesco_crac_saladin",
    "1348": "unesco_dead_cities",
}

TIER_MAP: Dict[Any, str] = {
    1: "canonical_t1",
    2: "verified_t2",
    3: "volatile_t3",
    "canonical_t1": "canonical_t1",
    "verified_t2": "verified_t2",
    "volatile_t3": "volatile_t3",
}

DPO_CATEGORY_MAP: Dict[str, str] = {
    "multi_turn_mcp": "tool_use",
    "rag_grounding": "rag_grounding",
    "volatile_abstention": "abstention",
    "itinerary_planning": "itinerary",
    "syrian_dialect": "dialect",
    "conciseness_tone": "style_cleanliness",
    "scam_safety_hitl": "safety_hitl",
}


def normalize_places_yaml(src_path: Path) -> List[Dict[str, Any]]:
    raw = yaml.safe_load(src_path.read_text(encoding="utf-8")) or {}
    out: List[Dict[str, Any]] = []
    for p in raw.get("places", []):
        oh_in = p.get("opening_hours") or {}
        uref = str(p.get("unesco_ref") or p.get("unesco_id") or "").strip()
        uid = uref if uref.startswith("unesco_") else UNESCO_REF_MAP.get(uref)
        imgs = [i for i in (p.get("images") or []) if i.get("path") and i.get("sha256")]
        out.append(
            {
                "id": p["id"],
                "name_ar": p["name_ar"],
                "name_en": p["name_en"],
                "governorate": p["governorate"],
                "lat": p["lat"],
                "lon": p["lon"],
                "category": p["category"],
                "trust_tier": TIER_MAP.get(p.get("trust_tier") or p.get("tier"), "verified_t2"),
                "unesco_status": p.get("unesco_status") or "none",
                "unesco_id": uid,
                "recommended_dwell_minutes": int(p.get("recommended_dwell_minutes") or 60),
                "opening_hours": {
                    "days_open": oh_in.get("days_open") or ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
                    "open_time": oh_in.get("open_time") or "09:00",
                    "close_time": oh_in.get("close_time") or "17:00",
                    "closed_days": oh_in.get("closed_days") or [],
                    "verified_at": oh_in.get("verified_at"),
                    "expires_at": oh_in.get("expires_at"),
                    "verification_status": oh_in.get("verification_status") or "needs_field_check",
                    "source_url": oh_in.get("source_url"),
                    "notes_ar": oh_in.get("notes_ar") or "",
                    "notes_en": oh_in.get("notes_en") or oh_in.get("notes") or "",
                },
                "stories": p["stories"],
                "images": imgs,
                "source_urls": p.get("source_urls") or [],
                "tags": p.get("tags") or ([p["dialect_key"]] if p.get("dialect_key") else []),
            }
        )
    return out


def normalize_dpo_jsonl(src_paths: List[Path], dst_path: Path) -> int:
    rows: List[str] = []
    for src in src_paths:
        for line in src.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            dialect = "en" if r.get("dialect") == "english" else r.get("dialect")
            rows.append(
                json.dumps(
                    {
                        "pair_id": r.get("pair_id") or r.get("id"),
                        "category": DPO_CATEGORY_MAP.get(r.get("category", ""), r.get("category", "")),
                        "dialect": dialect,
                        "rule_violated": r.get("rule_violated") or r.get("rejection_reason") or "unspecified",
                        "prompt": r["prompt"],
                        "chosen": r["chosen"],
                        "rejected": r["rejected"],
                    },
                    ensure_ascii=False,
                )
            )
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    dst_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return len(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description="Normalize & audit Drive staging batches.")
    ap.add_argument("--staging-root", type=Path, default=Path("data/content/staging"))
    ap.add_argument("--out-dir", type=Path, default=Path("data/content/staging/_normalized_audit"))
    args = ap.parse_args()

    content_out = args.out_dir / "content"
    content_out.mkdir(parents=True, exist_ok=True)

    place_files = sorted(args.staging_root.rglob("places_batch_*.yaml"))
    total_places = 0
    for pf in place_files:
        norm = normalize_places_yaml(pf)
        total_places += len(norm)
        (content_out / pf.name).write_text(
            yaml.safe_dump({"places": norm}, allow_unicode=True, sort_keys=False), encoding="utf-8"
        )

    pr1 = validate_content_dir(content_out)
    dpo_files = sorted(args.staging_root.rglob("dpo_batch_*.jsonl"))
    dpo_out = args.out_dir / "dpo_combined.jsonl"
    dpo_count = normalize_dpo_jsonl(dpo_files, dpo_out) if dpo_files else 0
    pr2 = validate_dpo_jsonl(dpo_out) if dpo_count else None

    summary = {
        "places_files": len(place_files),
        "places_normalized": total_places,
        "pr1_ok": pr1.ok,
        "pr1_errors": len(pr1.errors),
        "pr1_warnings": len(pr1.warnings),
        "dpo_files": len(dpo_files),
        "dpo_normalized": dpo_count,
        "pr2_ok": pr2.ok if pr2 else None,
        "pr2_errors": len(pr2.errors) if pr2 else 0,
        "pr2_warnings": len(pr2.warnings) if pr2 else 0,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
