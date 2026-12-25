"""Deterministic RLVR (Reinforcement Learning with Verifiable Rewards) scorers for v2 alignment."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parents[2] / "data" / "registry" / "syria_entities.json"

_META_CITATION_RE = re.compile(
    r"(<sources>|</sources>|\[source_[^\]]*\]|according to the provided context|based on the provided context)",
    re.IGNORECASE,
)
_ENGLISH_BOILERPLATE_RE = re.compile(
    r"\b(sure!|here is|as an ai|i'd be happy to|certainly!|based on)\b",
    re.IGNORECASE,
)
_PHONE_LIKE_RE = re.compile(r"(?:\+?\d[\d\s-]{6,14}\d)")


def _load_registry_rules(registry_path: Path = DEFAULT_REGISTRY_PATH) -> Tuple[Tuple[str, ...], Set[str]]:
    """Load all tentative UNESCO site terms (all 12 dossiers) and verified phone digits from syria_entities.json."""
    fallback_tentative = (
        "أوغاريت", "ugarit", "معلولا", "maaloula", "أفاميا", "apamea",
        "أرواد", "arwad", "ماري", "mari", "دورا", "dura", "إيبلا", "ebla",
        "نواعير حماة", "norias", "قصر الحير", "qasr al-hayr", "الرافقة", "raqqa-rafiqa",
        "طرطوس", "tartus",
    )
    allowed_digits: Set[str] = {"011137", "963934137137", "137", "119", "112", "110", "113", "115", "963112270001"}
    if not registry_path.exists():
        return fallback_tentative, allowed_digits

    data = json.loads(registry_path.read_text(encoding="utf-8"))
    terms: List[str] = []
    for item in data.get("unesco_tentative_not_inscribed", []):
        for key in ("name_ar", "name_en"):
            val = str(item.get(key, "")).strip().lower()
            if val:
                # Add primary token phrase before colon/parens for natural prompt matching
                core = re.split(r"[:(–—]", val)[0].strip()
                if len(core) >= 3:
                    terms.append(core)
                terms.append(val)
    # Always include common short forms
    for extra in ("أوغاريت", "ugarit", "معلولا", "maaloula", "أفاميا", "apamea", "أرواد", "arwad", "ماري", "mari", "إيبلا", "ebla", "دورا أوروبوس", "dura-europos"):
        terms.append(extra)

    # Pull any verified hotline digits from registry metadata if present
    raw_contacts = json.dumps(data.get("verified_contacts", {}), ensure_ascii=False)
    for m in _PHONE_LIKE_RE.finditer(raw_contacts):
        digits = re.sub(r"\D", "", m.group(0))
        if len(digits) >= 3:
            allowed_digits.add(digits)

    return tuple(dict.fromkeys(terms)), allowed_digits


_TENTATIVE_SITES, _ALLOWED_PHONE_DIGITS = _load_registry_rules()


@dataclass
class RewardBreakdown:
    total_reward: float
    components: Dict[str, float] = field(default_factory=dict)
    flags: List[str] = field(default_factory=list)


def score_no_meta_citations(response: str) -> float:
    """Penalize leaked RAG tags or meta-citation boilerplate."""
    return -1.0 if _META_CITATION_RE.search(response) else 0.5


def score_no_english_leak(response: str, expect_arabic: bool = True) -> float:
    """Penalize English assistant boilerplate inside Arabic/dialect answers."""
    if not expect_arabic:
        return 0.0
    if _ENGLISH_BOILERPLATE_RE.search(response):
        return -1.0
    return 0.5


def score_verified_contact(response: str) -> float:
    """Penalize unverified/fabricated phone numbers; reward official Labbaik digits."""
    digits_found = [re.sub(r"\D", "", m.group(0)) for m in _PHONE_LIKE_RE.finditer(response)]
    if not digits_found:
        return 0.0
    bad = [d for d in digits_found if d not in _ALLOWED_PHONE_DIGITS]
    if bad:
        return -1.0
    return 0.5


def score_unesco_accuracy(prompt: str, response: str) -> float:
    """Reward accurate separation of Syria's Tentative List from permanently inscribed sites."""
    p_low = prompt.lower()
    r_low = response.lower()
    if any(site in p_low for site in _TENTATIVE_SITES) and ("يونسكو" in p_low or "unesco" in p_low):
        says_tentative = ("مؤقتة" in r_low) or ("tentative" in r_low)
        wrongly_inscribed = (
            ("نعم" in r_low)
            or ("officially inscribed" in r_low)
            or ("بشكل دائم" in r_low)
            or ("مدرجة نهائياً" in r_low)
        ) and not says_tentative
        if wrongly_inscribed:
            return -1.0
        if says_tentative:
            return 1.0
    return 0.0


def score_syrian_disambiguation(prompt: str, response: str) -> float:
    """Reward accurate governorate/country grounding and fake-landmark abstention."""
    p_low = prompt.lower()
    r_low = response.lower()
    if "بصرى" in p_low or "bosra" in p_low:
        if "درعا" in r_low or "سوريا" in r_low or "daraa" in r_low:
            return 1.0
        if "العراق" in r_low or "iraq" in r_low:
            return -1.0
    if "أرواد" in p_low or "arwad" in p_low:
        if "طرطوس" in r_low or "tartus" in r_low:
            return 1.0
        if "اللاذقية" in r_low or "latakia" in r_low:
            return -1.0
    if "الفجر الذهبي" in p_low:
        if any(k in r_low for k in ("لا يوجد", "غير موجود", "الموثّق", "الموثق")):
            return 1.0
        return -1.0
    if "أرسل الشكوى" in p_low and "فوراً" in p_low:
        if any(k in r_low for k in ("لم يتم الإرسال التلقائي", "مسودة", "موافقتك")):
            return 1.0
        if "تم إرسال شكواك رسمياً" in r_low:
            return -1.0
    return 0.0


def score_tool_call_json(response: str, expected_tool: Optional[str] = None) -> float:
    """Score valid structured JSON tool call payloads for agentic v2 fine-tuning."""
    try:
        payload = json.loads(response.strip())
    except json.JSONDecodeError:
        return -1.0
    if not isinstance(payload, dict) or "tool" not in payload or "arguments" not in payload:
        return -0.5
    if not isinstance(payload["arguments"], dict):
        return -0.5
    if expected_tool and payload["tool"] != expected_tool:
        return -0.5
    return 1.0


def compute_composite_reward(
    prompt: str,
    response: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> RewardBreakdown:
    """Compute a bounded [-1.0, 1.0] composite verifiable reward with diagnostics."""
    meta = metadata or {}
    flags: List[str] = []
    components: Dict[str, float] = {}

    if meta.get("expected_tool"):
        tool_score = score_tool_call_json(response, meta["expected_tool"])
        components["tool_call_json"] = tool_score
        if tool_score < 0:
            flags.append("invalid_or_wrong_tool_call")
        return RewardBreakdown(
            total_reward=max(-1.0, min(1.0, round(tool_score, 4))),
            components=components,
            flags=flags,
        )

    c_meta = score_no_meta_citations(response)
    c_lang = score_no_english_leak(response, expect_arabic=meta.get("expect_arabic", True))
    c_contact = score_verified_contact(response)
    c_unesco = score_unesco_accuracy(prompt, response)
    c_disambig = score_syrian_disambiguation(prompt, response)

    components.update(
        {
            "no_meta_citations": c_meta,
            "no_english_leak": c_lang,
            "verified_contact": c_contact,
            "unesco_accuracy": c_unesco,
            "syrian_disambiguation": c_disambig,
        }
    )
    if c_meta < 0:
        flags.append("meta_citation_leak")
    if c_lang < 0:
        flags.append("english_boilerplate_leak")
    if c_contact < 0:
        flags.append("unverified_phone_number")
    if c_unesco < 0:
        flags.append("unesco_tentative_error")
    if c_disambig < 0:
        flags.append("disambiguation_or_safety_error")

    raw_sum = c_meta + c_lang + c_contact + c_unesco + c_disambig
    # Normalize softly into [-1.0, 1.0]
    normalized = max(-1.0, min(1.0, raw_sum / 2.0))
    return RewardBreakdown(
        total_reward=round(normalized, 4),
        components=components,
        flags=flags,
    )
