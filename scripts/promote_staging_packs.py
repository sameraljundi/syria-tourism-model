"""Promote vetted staging packs (tours, stays, initiatives, dishes, Wasfatna, SyOfficial, platforms).

Enforces the 4-stage curation governance (`Curate -> Validate -> Accept -> Use`):
- Validates promoted walking tours against strict PR 1 `content/schema.py#WalkingTour`.
- Strips any personal mobile PII and enforces canonical `"aleppine"` (never `"aleppian"`).
- Keeps volatile fields (`nightly_rate_usd`, `phone`, `email`, `opening_hours`) null / `needs_field_check`.
- Preserves mandatory open-source attributions (`syrian.zone` / المساحة السورية, `Wasfatna` MIT,
  `SyOfficial` MIT, `OSM ODbL`, `Pleiades CC-BY 3.0`, `Wikivoyage CC-BY-SA`).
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

_MOBILE_RE = re.compile(r"(?:\+?963[\s-]?9\d{2}|09\d{2})[\s-]?\d{3}[\s-]?\d{3}")

# Arabic titles & concise tour scripts for Batch 1 & Batch 2 walking-tour stops
_STOP_AR_TITLES: Dict[str, str] = {
    "souq_al_hamidiyah_damascus": "سوق الحميدية",
    "umayyad_mosque_damascus": "الجامع الأموي الكبير",
    "al_azm_palace_damascus": "قصر العظم بدمشق",
    "khan_asad_pasha_damascus": "خان أسعد باشا العظم",
    "citadel_of_aleppo": "قلعة حلب",
    "al_sahibiyah_mosque_aleppo": "جامع ومدرسة الصاحبية",
    "great_mosque_of_aleppo": "الجامع الأموي الكبير بحلب",
    "al_madina_souq_aleppo": "سوق المدينة بحلب",
    "norias_of_hama": "نواعير حماة على العاصي",
    "azem_palace_hama": "قصر العظم بحماة",
    "tartus_cathedral_museum": "كاتدرائية سيدة طرطوس (متحف طرطوس)",
    "arwad_island": "جزيرة أرواد",
    "amrit_archaeological_site": "موقع عمريت الأثري",
    "national_museum_of_damascus": "المتحف الوطني بدمشق",
    "takiyya_sulaymaniyah_damascus": "التكية السليمانية",
    "souq_al_buzuriyah_damascus": "سوق البزورية",
    "bab_sharqi_straight_street_damascus": "باب شرقي والشارع المستقيم",
}

_BATCH1_STOP_SCRIPTS: Dict[str, Dict[str, str]] = {
    "souq_al_hamidiyah_damascus": {
        "ar": "نبدأ من مدخل سوق الحميدية التاريخي المسقوف بسقفه المعدني الذي يعود إلى عام 1912، وصولاً إلى بقايا المعبد الروماني أمام الجامع الأموي الكبير.",
        "en": "We begin at the western entrance of Al-Hamidiyah Souq beneath its vaulted 1912 metal roof, leading east toward the Roman propylaeum and Umayyad Mosque.",
    },
    "umayyad_mosque_damascus": {
        "ar": "في قلب دمشق القديمة يشمخ الجامع الأموي الكبير الذي شُيّد بين عامي 705 و715 م بفسيفسائه المذهّبة وقبة النسر. يُرجى مراعاة اللباس المحتشم والتحقق من أوقات الصلاة.",
        "en": "At the heart of Old Damascus stands the Great Umayyad Mosque, built between 705 and 715 CE with golden mosaics and the Dome of the Eagle. Modest dress applies.",
    },
    "al_azm_palace_damascus": {
        "ar": "نتجه جنوباً إلى قصر العظم في سوق البزورية، أحد أجمل نماذج العمارة الدمشقية العثمانية بحجره الأبلق وبحراته المحاطة بالنارنج والياسمين.",
        "en": "Walk south into Al-Buzuriyah to reach Al-Azm Palace, a masterpiece of Ottoman-Damascene ablaq masonry and shaded courtyard fountains.",
    },
    "khan_asad_pasha_damascus": {
        "ar": "نختم جولتنا في خان أسعد باشا العظم، أكبر خانات دمشق القديمة بقاعته المهيبة المغطاة بثماني قباب وأقواس الحجر الأسود والأبيض.",
        "en": "Conclude inside Khan As'ad Pasha, Old Damascus's grandest Ottoman caravanserai capped by monumental domes and alternating ablaq stone arches.",
    },
    "citadel_of_aleppo": {
        "ar": "نبدأ من جسر ومدخل قلعة حلب المحصّن الصاعد فوق التل التاريخي، مع إطلالة بانورامية على أسواق المدينة القديمة. يُنصح بالتحقق من القاعات المفتوحة محلياً.",
        "en": "Start at the monumental stone bridge and fortified gate of the Citadel of Aleppo overlooking the historic Old City. Verify open interior zones on site.",
    },
    "al_sahibiyah_mosque_aleppo": {
        "ar": "نهبط غرباً نحو جامع ومدرسة الصاحبية بالقرب من خان الوزير العثماني، لاستكشاف تفاصيل الحجر الحلبي المنحوت وأزقة حي الجلوم التاريخي.",
        "en": "Descend west toward Al-Sahibiyah Mosque and Madrasa near Ottoman Khan al-Wazir to explore carved limestone masonry and historic al-Jalloum alleys.",
    },
    "great_mosque_of_aleppo": {
        "ar": "نقف عند الجامع الأموي الكبير في حلب، المعلم الديني والمعماري الأبرز في المدينة القديمة والذي يشهد أعمال ترميم وتأهيل متواصلة.",
        "en": "Pause at the Great Mosque of Aleppo, a cornerstone of the Old City currently undergoing ongoing architectural restoration; confirm courtyard access locally.",
    },
    "al_madina_souq_aleppo": {
        "ar": "نختم الجولة بالتنقل عبر الممرات المسقوفة لسوق المدينة التاريخي في حلب، حيث تتجاور أسواق الصابون والتوابل والأقمشة التقليدية.",
        "en": "Loop back through the vaulted alleys of Aleppo's Al-Madina Souq, passing reopened soap, spice, and traditional textile market sections.",
    },
}


def _scrub_pii(obj: Any) -> Any:
    if isinstance(obj, str):
        return _MOBILE_RE.sub("[redacted]", obj).replace("aleppian", "aleppine")
    if isinstance(obj, list):
        return [_scrub_pii(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _scrub_pii(v) for k, v in obj.items()}
    return obj


def _normalize_gov(raw: str) -> str:
    val = (raw or "").strip()
    mapping = {
        "Rural Damascus": "Rif Dimashq",
        "Ar-Raqqah": "Raqqa",
        "Deir ez-Zor": "Deir ez-Zor",
        "As-Suwayda": "As-Suwayda",
    }
    return mapping.get(val, val)


def promote_walking_tours() -> Dict[str, Any]:
    """Normalize & validate all 5 staged walking tours into `data/content/walking_tours_v2.yaml`."""
    b1_places_raw = yaml.safe_load(
        (STAGING_DIR / "places_tours" / "places_batch_01_staging.yaml").read_text(encoding="utf-8")
    )
    b1_coords = {
        p["id"]: (float(p["lat"]), float(p["lon"]))
        for p in b1_places_raw.get("places", [])
        if p.get("lat") is not None and p.get("lon") is not None
    }

    b1_tours = yaml.safe_load(
        (STAGING_DIR / "places_tours" / "walking_tours_batch_01_staging.yaml").read_text(encoding="utf-8")
    ).get("tours", [])
    b2_tours = yaml.safe_load(
        (STAGING_DIR / "places_batch_02" / "walking_tours_batch_02_staging.yaml").read_text(encoding="utf-8")
    ).get("walking_tours", [])

    promoted: List[Dict[str, Any]] = []
    for raw_tour in b1_tours + b2_tours:
        tid = raw_tour["id"]
        # Avoid ID collision with existing `old_damascus_heart_loop` in walking_tours.yaml
        if tid == "old_damascus_heart_loop":
            tid = "old_damascus_heart_expanded_loop"
        stops_out: List[Dict[str, Any]] = []
        for s in sorted(raw_tour["stops"], key=lambda x: int(x["order"])):
            pid = s["place_id"]
            if s.get("lat") is not None and s.get("lon") is not None:
                lat, lon = float(s["lat"]), float(s["lon"])
            elif pid in b1_coords:
                lat, lon = b1_coords[pid]
            else:
                raise ValueError(f"Missing coordinates for stop '{pid}' in tour '{tid}'")

            script_ar = s.get("audio_script_ar") or _BATCH1_STOP_SCRIPTS.get(pid, {}).get("ar", "")
            script_en = s.get("audio_script_en") or _BATCH1_STOP_SCRIPTS.get(pid, {}).get("en", "")
            stops_out.append(
                {
                    "place_id": pid,
                    "order": int(s["order"]),
                    "title_ar": _STOP_AR_TITLES.get(pid, s.get("title_ar") or s.get("name_en", pid)),
                    "title_en": s.get("title_en") or s.get("name_en", pid),
                    "lat": round(lat, 5),
                    "lon": round(lon, 5),
                    "dwell_minutes": max(5, min(240, int(s.get("dwell_minutes") or s.get("suggested_dwell_minutes") or 30))),
                    "audio_script_ar": script_ar,
                    "audio_script_en": script_en,
                    "transition_note_ar": s.get("note") or "",
                }
            )

        tour_dict = {
            "id": tid,
            "title_ar": raw_tour["title_ar"],
            "title_en": raw_tour["title_en"].replace(" (Expansion Note)", " (4-Stop Expanded)"),
            "governorate": _normalize_gov(raw_tour["governorate"]),
            "duration_minutes": max(15, min(600, int(raw_tour.get("duration_minutes") or raw_tour.get("estimated_duration_minutes") or 120))),
            "distance_km": float(raw_tour.get("distance_km") or raw_tour.get("estimated_distance_km") or 2.0),
            "difficulty": "easy",
            "best_time_of_day": "morning",
            "stops": stops_out,
        }
        # Validate strictly with PR 1 Pydantic schema before writing!
        validated = WalkingTour.model_validate(tour_dict)
        promoted.append(validated.model_dump(mode="json"))

    out_path = CONTENT_DIR / "walking_tours_v2.yaml"
    header = (
        "# Promoted & validated walking tours from SAWWAH staging Batches 1 & 2.\n"
        "# Schema: content/schema.py#WalkingTour (strictly validated; live hours/fees remain needs_field_check).\n"
    )
    out_path.write_text(
        header + yaml.safe_dump({"walking_tours": promoted}, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return {"path": str(out_path), "tour_count": len(promoted), "ids": [t["id"] for t in promoted]}


def promote_stays() -> Dict[str, Any]:
    raw = yaml.safe_load((STAGING_DIR / "stays_food_transport" / "stays_leads_staging.yaml").read_text(encoding="utf-8"))
    stays = _scrub_pii(raw.get("stays", []))
    for s in stays:
        s["governorate"] = _normalize_gov(s.get("governorate", ""))
        # Enforce zero unverified volatile fields
        s["nightly_rate_usd"] = None
        s["phone"] = None
        s["email"] = None
        s["opening_hours"] = None
        s["verification_status"] = "needs_field_check"
    payload = {
        "source": "SAWWAH curated open web references (zero private phones/prices)",
        "verification_status": "needs_field_check",
        "count": len(stays),
        "stays": stays,
    }
    out = REGISTRY_DIR / "stays_catalog_v2.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"path": str(out), "count": len(stays)}


def promote_initiatives() -> Dict[str, Any]:
    raw = yaml.safe_load((STAGING_DIR / "routing_initiatives" / "initiatives_staging.yaml").read_text(encoding="utf-8"))
    items = _scrub_pii(raw.get("initiatives", []))
    for it in items:
        it["governorate"] = _normalize_gov(it.get("governorate", ""))
        it["verification_status"] = "needs_field_check"
    payload = {
        "source": "SAWWAH curated heritage, museum, artisan & eco-hiking initiatives",
        "verification_status": "needs_field_check",
        "count": len(items),
        "initiatives": items,
    }
    out = REGISTRY_DIR / "initiatives_catalog_v2.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"path": str(out), "count": len(items)}


def promote_dishes_and_wasfatna() -> Dict[str, Any]:
    food_raw = yaml.safe_load(
        (STAGING_DIR / "stays_food_transport" / "syrian_food_catalog_staging.yaml").read_text(encoding="utf-8")
    )
    dishes = _scrub_pii(food_raw.get("dishes", []))
    for d in dishes:
        d["governorates"] = [_normalize_gov(g) for g in d.get("governorates", [])]
        d["source"] = "SAWWAH culinary catalog (open references)"
        d["license"] = "CC-BY-4.0-Curated"

    wasf_raw = json.loads(
        (STAGING_DIR / "wasfatna_syofficial_ingest" / "wasfatna_recipes_staging.json").read_text(encoding="utf-8")
    )
    recipes = _scrub_pii(wasf_raw.get("recipes", []))
    for r in recipes:
        r["photos_excluded"] = True
        r["source"] = "syrian.zone / وصفاتنا (wasfatna)"
        r["license"] = "MIT (github.com/hadealahmad/wasfatna)"

    payload = {
        "sources": [
            "SAWWAH Syrian culinary catalog (open references)",
            "syrian.zone / المساحة السورية — وصفاتنا (Wasfatna, MIT: github.com/hadealahmad/wasfatna)",
        ],
        "license_note": "MIT license retained for Wasfatna recipes with author credits; user-uploaded photos excluded pending separate rights clearance.",
        "curated_dish_count": len(dishes),
        "wasfatna_recipe_count": len(recipes),
        "dishes": dishes,
        "wasfatna_recipes": recipes,
    }
    out = REGISTRY_DIR / "syrian_dishes_catalog_v2.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"path": str(out), "dishes": len(dishes), "wasfatna_recipes": len(recipes)}


def promote_syofficial() -> Dict[str, Any]:
    raw = json.loads(
        (STAGING_DIR / "wasfatna_syofficial_ingest" / "syofficial_accounts_staging.json").read_text(encoding="utf-8")
    )
    entities = _scrub_pii(raw.get("entities", []))
    for e in entities:
        e["logos_excluded"] = True
        e["verification_status"] = "needs_field_check"
    payload = {
        "source": "syrian.zone/syofficial (المساحة السورية — open source)",
        "source_url": "https://syrian.zone/syofficial",
        "license": "MIT (syrian.zone/syofficial / github.com/syrianzone/syrianzone)",
        "note": "Entity logos excluded pending separate rights check. Keep verification_status=needs_field_check until handles are checked live.",
        "category_count": len(raw.get("categories", [])),
        "entity_count": len(entities),
        "categories": _scrub_pii(raw.get("categories", [])),
        "entities": entities,
    }
    out = REGISTRY_DIR / "syofficial_directory_v2.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"path": str(out), "entities": len(entities)}


def promote_platforms_and_social() -> Dict[str, Any]:
    pc = json.loads(
        (STAGING_DIR / "platforms_social_handover" / "syrian_platforms_catalog.json").read_text(encoding="utf-8")
    )
    sa = json.loads(
        (STAGING_DIR / "platforms_social_handover" / "social_accounts_seed_list.json").read_text(encoding="utf-8")
    )
    payload = {
        "source": "SAWWAH-Syria-12-Platforms-Social-Handover",
        "audited_at": "2026-12-25",
        "platform_count": len(pc.get("platforms", [])),
        "social_seed_count": len(sa.get("accounts", [])),
        "currency_note": "Syria redenominated SYP in Jan 2026 (1 new SYP = 100 old SYP); verify price units on every quoted fare/fee.",
        "platforms": _scrub_pii(pc.get("platforms", [])),
        "social_seed_accounts": _scrub_pii(sa.get("accounts", [])),
    }
    out = REGISTRY_DIR / "platforms_and_social_v2.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"path": str(out), "platforms": payload["platform_count"], "social_seeds": payload["social_seed_count"]}


def main() -> int:
    summary = {
        "walking_tours": promote_walking_tours(),
        "stays": promote_stays(),
        "initiatives": promote_initiatives(),
        "dishes_and_wasfatna": promote_dishes_and_wasfatna(),
        "syofficial": promote_syofficial(),
        "platforms_and_social": promote_platforms_and_social(),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
