"""Syrian Tourism ASR Hotword Prompt & Phonetic Post-Correction Engine.

Builds compact Arabic Whisper `initial_prompt` hotword bias strings directly from
`data/registry/syria_entities.json` (global Syria + all 14 governorates) and fixes
common Arabic ASR phonetic/orthographic confusions on Syrian heritage landmarks,
cuisine, local platforms, and numbers.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

DEFAULT_REGISTRY_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "registry" / "syria_entities.json"
)

# High-confusion Syrian proper nouns & tourism hotwords prioritized in global prompts
PRIORITY_SYRIAN_HOTWORDS: tuple[str, ...] = (
    "بصرى الشام",
    "معلولا",
    "صيدنايا",
    "صلنفة",
    "كسب",
    "مشقيتا",
    "مشتى الحلو",
    "قلعة الحصن",
    "قلعة المرقب",
    "أوغاريت",
    "أفاميا",
    "سرجيلا",
    "دير مار موسى",
    "بوظة بكداش",
    "المامونية",
    "البطرش",
    "وادي النضارى",
    "أرواد",
    "مركز لبيك 011137",
)

# Secondary iconic Syrian tourism terms to enrich remaining prompt budget
SECONDARY_GLOBAL_HOTWORDS: tuple[str, ...] = (
    "دمشق القديمة",
    "الجامع الأموي",
    "سوق الحميدية",
    "باب توما",
    "قلعة حلب",
    "تدمر",
    "نواعير حماة",
    "قلعة صلاح الدين",
    "بلودان",
    "الزبداني",
    "صافيتا",
    "الكفرون",
    "إيبلا",
    "قلب لوزة",
    "شهبا",
    "قنوات",
    "دورا أوروبوس",
    "ماري",
    "قلعة جعبر",
    "الرصافة",
    "القامشلي",
    "شاكرية",
    "حراق بأصبعه",
    "كباب بالكرز",
    "حلاوة الجبن",
    "أهلين",
)

_EASTERN_DIGIT_MAP = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "01234567890123456789",
)

# Arabic word boundary helpers: match when not preceded/followed by Arabic letters
_AR_LETTER = r"\u0621-\u064A\u0671-\u06D3"
_WB_LEFT = rf"(?<![{_AR_LETTER}])"
_WB_RIGHT = rf"(?![{_AR_LETTER}])"
# Prefix-tolerant left boundary: allows Arabic conjunction + preposition proclitics (و، ف، ب، ل، ك، وب، ول...)
_PREF_LEFT = rf"(?<![{_AR_LETTER}])(?P<pref>[وف]?[بلك]?)"
_CONJ_LEFT = rf"(?<![{_AR_LETTER}])(?P<pref>[وف]?)"


@lru_cache(maxsize=4)
def load_syria_registry(registry_path: str | Path | None = None) -> dict[str, Any]:
    """Load and cache the canonical Syrian entities registry JSON."""
    path = Path(registry_path) if registry_path is not None else DEFAULT_REGISTRY_PATH
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _clean_registry_term(raw: str) -> str:
    """Strip parenthetical explanations from registry display names for compact ASR prompts."""
    cleaned = re.sub(r"\s*\([^)]*\)", "", raw).strip()
    return re.sub(r"\s+", " ", cleaned)


def _dedupe_preserve_order(terms: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for term in terms:
        t = term.strip()
        if not t or t in seen:
            continue
        seen.add(t)
        ordered.append(t)
    return ordered


def _pack_hotwords_into_prompt(prefix: str, terms: list[str], max_chars: int) -> str:
    """Join deduplicated Arabic hotword terms with '، ' while respecting `max_chars`."""
    selected: list[str] = []
    current_len = len(prefix) + 1  # trailing period
    for idx, term in enumerate(terms):
        sep_len = 2 if idx > 0 else 0  # "، "
        if current_len + sep_len + len(term) > max_chars:
            break
        selected.append(term)
        current_len += sep_len + len(term)
    if not selected:
        return prefix.rstrip("：: ")
    return f"{prefix}{'، '.join(selected)}."


def _governorate_matches(item_gov_id: str, target_gov_id: str) -> bool:
    if item_gov_id == target_gov_id:
        return True
    # Handle serial UNESCO entries like "homs_and_latakia" or "aleppo_and_idlib"
    parts = [p.strip() for p in item_gov_id.split("_and_")]
    return target_gov_id in parts


def resolve_governorate_id(
    governorate: str,
    registry_path: str | Path | None = None,
) -> str:
    """Resolve an ID, English name, or Arabic name/alias to canonical `governorate_id`."""
    registry = load_syria_registry(registry_path)
    needle = governorate.strip().lower()
    needle_norm = re.sub(r"[\s\-]+", "_", needle)

    for gov in registry.get("governorates", []):
        gov_id = gov["id"]
        if needle_norm == gov_id or needle == gov["name_en"].strip().lower():
            return gov_id
        if governorate.strip() == gov["name_ar"].strip():
            return gov_id
        for alias in gov.get("aliases_ar", []):
            if governorate.strip() == alias.strip():
                return gov_id

    valid_ids = ", ".join(g["id"] for g in registry.get("governorates", []))
    raise ValueError(f"Unknown Syrian governorate '{governorate}'. Valid IDs: {valid_ids}")


def build_global_hotword_prompt(
    max_chars: int = 750,
    registry_path: str | Path | None = None,
) -> str:
    """Build a compact global Syrian tourism Arabic Whisper `initial_prompt`.

    Guaranteed to include all high-confusion Syrian heritage landmarks, mountain/coastal
    towns, signature dishes, local booking names, and Labbaik 011137 within `max_chars`.
    """
    registry = load_syria_registry(registry_path)
    labbaik = (
        registry.get("verified_official_contacts", {})
        .get("tourism_complaints_labbaik", {})
        .get("short_code", "011137")
    )

    terms: list[str] = list(PRIORITY_SYRIAN_HOTWORDS)
    if f"مركز لبيك {labbaik}" not in terms:
        terms.append(f"مركز لبيك {labbaik}")

    # Add all 14 canonical governorate Arabic names from the registry
    for gov in registry.get("governorates", []):
        terms.append(gov["name_ar"])

    terms.extend(SECONDARY_GLOBAL_HOTWORDS)

    # Fill any remaining budget with cleaned UNESCO tentative & landmark names
    for site in registry.get("unesco_tentative_not_inscribed", []):
        terms.append(_clean_registry_term(site["name_ar"]))
    for lm in registry.get("landmarks", []):
        terms.append(_clean_registry_term(lm["name_ar"]))

    prefix = "دليل السياحة في سوريا: "
    return _pack_hotwords_into_prompt(prefix, _dedupe_preserve_order(terms), max_chars=max_chars)


def build_governorate_hotword_prompt(
    governorate: str,
    max_chars: int = 750,
    registry_path: str | Path | None = None,
) -> str:
    """Build a governorate-focused Whisper `initial_prompt` from `syria_entities.json`."""
    registry = load_syria_registry(registry_path)
    gov_id = resolve_governorate_id(governorate, registry_path=registry_path)

    gov_entry = next(g for g in registry["governorates"] if g["id"] == gov_id)
    labbaik = (
        registry.get("verified_official_contacts", {})
        .get("tourism_complaints_labbaik", {})
        .get("short_code", "011137")
    )

    terms: list[str] = [gov_entry["name_ar"]]
    terms.extend(gov_entry.get("aliases_ar", []))
    terms.extend(_clean_registry_term(s) for s in gov_entry.get("sub_areas_ar", []))

    for site in registry.get("unesco_inscribed", []):
        if _governorate_matches(site.get("governorate_id", ""), gov_id):
            terms.append(_clean_registry_term(site["name_ar"]))
            for hl in site.get("highlights_ar", []):
                terms.append(_clean_registry_term(hl))

    for site in registry.get("unesco_tentative_not_inscribed", []):
        if _governorate_matches(site.get("governorate_id", ""), gov_id):
            terms.append(_clean_registry_term(site["name_ar"]))

    for lm in registry.get("landmarks", []):
        if _governorate_matches(lm.get("governorate_id", ""), gov_id):
            terms.append(_clean_registry_term(lm["name_ar"]))

    for cuisine_group in registry.get("cuisine", []):
        if _governorate_matches(cuisine_group.get("governorate_id", ""), gov_id):
            for dish in cuisine_group.get("dishes_ar", []):
                terms.append(_clean_registry_term(dish))
        # Also attach coastal/central shared cuisine to Tartus & Hama
        elif gov_id == "tartus" and cuisine_group.get("governorate_id") == "latakia":
            for dish in cuisine_group.get("dishes_ar", []):
                terms.append(_clean_registry_term(dish))
        elif gov_id == "hama" and cuisine_group.get("governorate_id") == "homs":
            for dish in cuisine_group.get("dishes_ar", []):
                terms.append(_clean_registry_term(dish))
        elif gov_id == "as_suwayda" and cuisine_group.get("governorate_id") == "daraa":
            for dish in cuisine_group.get("dishes_ar", []):
                terms.append(_clean_registry_term(dish))

    # Add Damascus Bakdash shorthand explicitly for Damascus
    if gov_id == "damascus":
        terms.insert(2, "بوظة بكداش")
    elif gov_id == "rif_dimashq":
        terms.insert(2, "دير مار موسى")
    elif gov_id == "tartus":
        terms.insert(2, "أرواد")
    elif gov_id == "hama":
        terms.insert(2, "البطرش")
    elif gov_id == "aleppo":
        terms.insert(2, "المامونية")

    terms.extend(["أهلين", f"مركز لبيك {labbaik}"])

    prefix = f"سياحة محافظة {gov_entry['name_ar']} في سوريا: "
    return _pack_hotwords_into_prompt(prefix, _dedupe_preserve_order(terms), max_chars=max_chars)


def get_all_governorate_prompts(
    max_chars: int = 750,
    registry_path: str | Path | None = None,
) -> dict[str, str]:
    """Return hotword prompts keyed by canonical `governorate_id` for all 14 governorates."""
    registry = load_syria_registry(registry_path)
    return {
        gov["id"]: build_governorate_hotword_prompt(
            gov["id"], max_chars=max_chars, registry_path=registry_path
        )
        for gov in registry.get("governorates", [])
    }


def normalize_eastern_digits(text: str) -> str:
    """Convert Eastern Arabic (٠-٩) and Persian (۰-۹) digits to Western ASCII digits (0-9)."""
    normalized = text.translate(_EASTERN_DIGIT_MAP)
    # Normalize Arabic thousands separator (٬) between digits to ASCII comma and decimal (٫) to dot
    normalized = re.sub(r"(?<=\d)٬(?=\d)", ",", normalized)
    normalized = re.sub(r"(?<=\d)٫(?=\d)", ".", normalized)
    return normalized


# Multi-word phrase corrections applied first (before single-token corrections)
_PHRASE_CORRECTIONS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(rf"{_PREF_LEFT}(?:{pattern}){_WB_RIGHT}"), replacement)
    for pattern, replacement in [
        # Bosra al-Sham vs Basra Iraq confusion
        (r"بصر[ةها]\s+الشام", "بصرى الشام"),
        (r"مسرح\s+بصر[ةها](?:\s+الروماني)?", "مسرح بصرى الروماني"),
        (r"قلع[ةه]\s+بصر[ةها]", "قلعة بصرى"),
        (r"مدين[ةه]\s+بصر[ةها]\s+القديم[ةه]", "مدينة بصرى القديمة"),
        # Castles & heritage sites
        (r"قلع[ةه]\s+الحصن", "قلعة الحصن"),
        (r"قلع[ةه]\s+المر[قك]ب", "قلعة المرقب"),
        (r"قلع[ةه]\s+صلاح\s+الدين", "قلعة صلاح الدين"),
        (r"قلع[ةه]\s+حلب", "قلعة حلب"),
        (r"قلع[ةه]\s+سمعان", "قلعة سمعان"),
        (r"قلع[ةه]\s+جعبر", "قلعة جعبر"),
        (r"قلع[ةه]\s+مصياف", "قلعة مصياف"),
        (r"قلع[ةه]\s+شيزر", "قلعة شيزر"),
        (r"قلع[ةه]\s+صلخد", "قلعة صلخد"),
        # Monasteries, valleys, islands, resorts
        (r"دير\s+مار\s+موس[ىا]", "دير مار موسى"),
        (r"دير\s+مار\s+تقل[ىاةه]", "دير مار تقلا"),
        (r"دير\s+سيد[ةه]\s+صي[دت]ناي[اةه]", "دير سيدة صيدنايا"),
        (r"وادي\s+الن[ضص]ار[ىاةه]", "وادي النضارى"),
        (r"مشت[ىا]\s+الحلو[ةه]?", "مشتى الحلو"),
        (r"جزير[ةه]\s+[أاإ]رواد", "جزيرة أرواد"),
        (r"بحيرات\s+مشقيت[اةه]", "بحيرات مشقيتا"),
        (r"نواعير\s+حما[ةه]", "نواعير حماة"),
        (r"مدين[ةه]\s+حما[ةه]", "مدينة حماة"),
        (r"محافظ[ةه]\s+حما[ةه]", "محافظة حماة"),
        (r"سوق\s+الحميدي[ةه]", "سوق الحميدية"),
        (r"الجامع\s+ال[أا]موي", "الجامع الأموي"),
        (r"باب\s+توم[اةهء]", "باب توما"),
        (r"باب\s+شرقي", "باب شرقي"),
        (r"قلب\s+لوز[ةه]", "قلب لوزة"),
        (r"دورا\s+[أا]وروبوس", "دورا أوروبوس"),
        # Iconic Syrian food & hospitality
        (r"بو[ظض][ةه]\s+ب[كغق]داش", "بوظة بكداش"),
        (r"حلاو[ةه]\s+الجبن", "حلاوة الجبن"),
        (r"حراق\s+ب[أاإ]صبع[هو]", "حراق بأصبعه"),
        (r"مركز\s+البيك", "مركز لبيك"),
        (r"مركز\s+لبيك", "مركز لبيك"),
    ]
)

# Single-word proper nouns & dialect greeting corrections (supporting proclitics و/ف/ب/ل/ك)
_WORD_CORRECTIONS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(rf"{_PREF_LEFT}{pattern}{_WB_RIGHT}"), replacement)
    for pattern, replacement in [
        (r"معلول[هة]|معلولاء", "معلولا"),
        (r"صي[دت]ناي[هة]|صيتنايا", "صيدنايا"),
        (r"[أاإ]رواد|أروات|اروات", "أرواد"),
        (r"[صس]لنف[هةا]|سلنفة", "صلنفة"),
        (r"مشقيت[ةه]", "مشقيتا"),
        (r"[أاإ]وغاريت|[أاإ]وغريت", "أوغاريت"),
        (r"[أاإ]فاميا|[أاإ]فامي[ةه]", "أفاميا"),
        (r"سرجيل[ةه]", "سرجيلا"),
        (r"[أاإ]يبلا", "إيبلا"),
        (r"الماموني[هة]|المأموني[ةه]|المأمونيه", "المامونية"),
        (r"البترش", "البطرش"),
        (r"الشاكري[هة]", "الشاكرية"),
        (r"اللاذقي[هة]|الاذقي[ةه]", "اللاذقية"),
        (r"القنيطر[هة]", "القنيطرة"),
        (r"السويدا(?![ءئ])", "السويداء"),
    ]
) + (
    (re.compile(rf"{_CONJ_LEFT}(?:اهلين|إهلين){_WB_RIGHT}"), "أهلين"),
)


def post_correct_syrian_transcript(text: str) -> str:
    """Fix common Arabic ASR phonetic/orthographic confusions and normalize digits.

    Examples:
        - ``بصرة الشام`` -> ``بصرى الشام``
        - ``معلوله`` -> ``معلولا``
        - ``ارواد`` -> ``أرواد``
        - ``صلنفه`` -> ``صلنفة``
        - ``مشقيتة`` -> ``مشقيتا``
        - ``اهلين`` -> ``أهلين``
        - ``٠١١١٣٧`` -> ``011137``
    """
    if not text:
        return text

    corrected = normalize_eastern_digits(text)

    for pattern, canonical in _PHRASE_CORRECTIONS:
        corrected = pattern.sub(lambda m, c=canonical: f"{m.group('pref')}{c}", corrected)

    for pattern, canonical in _WORD_CORRECTIONS:
        corrected = pattern.sub(lambda m, c=canonical: f"{m.group('pref')}{c}", corrected)

    # Normalize split Labbaik short-code digits spoken with spaces/hyphens (e.g. "011 137" -> "011137")
    corrected = re.sub(r"\b011[\s\-]+137\b", "011137", corrected)

    # Collapse repeated horizontal spaces while preserving newlines
    corrected = re.sub(r"[ \t]{2,}", " ", corrected).strip()
    return corrected
