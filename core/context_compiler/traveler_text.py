"""Turn record fields into text for travelers.

Many summaries hold notes written for the search index ("this record is not a hotel"), machine tags and
English governorate names inside Arabic sentences. The records keep them; travelers do not see them.
"""

from __future__ import annotations

import re
from typing import Dict, Tuple

from core.governorates import GOVERNORATE_NAMES

_SENTENCE_END_RE = re.compile(r"(?<=[.؟!])\s+")
_RECORD_NOTE_RE = re.compile(
    r"(?:\S+ )?هذا (?:السجل|الكيان) |(?:this (?:record|entity)|it is an? [^.]*?(?:property|site/route))\b[^.]*\bnot an?\b",
    re.IGNORECASE,
)
# "... is a bus garage, not a hotel, restaurant or museum" keeps its first half
_NOT_A_HOTEL_RE = re.compile(r"،?\s*وليس(?:ت)?\s+فندقاً[^.؟!]*|,?\s*\bNOT an? hotel\b[^.?!]*", re.IGNORECASE)
_MACHINE_TAG_RE = re.compile(r"\s*\[[a-z]+(?:_[a-z]+)+\]")
_ARABIC_NAME_BY_ENGLISH = {en: ar for ar, en in GOVERNORATE_NAMES.values()}
_ENGLISH_GOVERNORATE_RE = re.compile(
    r"(?<=محافظة )(" + "|".join(sorted(map(re.escape, _ARABIC_NAME_BY_ENGLISH), key=len, reverse=True)) + r")\b"
)

# By `RetrievedCandidate.access_status`.
# "Open" is not repeated to travelers: nobody has checked it on site.
_VISIT_NOTES: Dict[str, Tuple[str, str]] = {
    "closed_needs_field_check": (
        "مغلق بحسب آخر المعلومات، تحقّق محلياً قبل الذهاب", "Closed according to our latest information, check locally before you go"
    ),
    "damaged_needs_field_check": (
        "متضرّر، تحقّق محلياً من إمكانية الزيارة", "Damaged, check locally whether it can be visited"
    ),
    "partially_restored_needs_field_check": (
        "مرمّم جزئياً، تحقّق محلياً من إمكانية الزيارة", "Partly restored, check locally whether it can be visited"
    ),
    "partly_open_needs_field_check": (
        "مفتوح جزئياً، تحقّق محلياً مما يمكن زيارته", "Partly open, check locally what can be visited"
    ),
    "unknown_needs_field_check": (
        "لا نعرف إن كان يستقبل الزوار الآن، اسأل محلياً قبل الذهاب", "We do not know whether it receives visitors now, ask locally before you go"
    ),
    "restricted_access": ("الدخول مقيّد، تحقّق محلياً قبل الذهاب", "Access is restricted, check locally before you go"),
    "exterior_only": ("يُشاهد من الخارج فقط", "Can be seen from the outside only"),
}


def traveler_text(summary: str) -> str:
    """The summary without index notes and machine tags, with governorates named in the language of the sentence."""
    text = summary.replace("[needs_field_check]", "[تحقّق محلياً]" if re.search(r"[\u0621-\u064a]", summary) else "[check locally]")
    text = _MACHINE_TAG_RE.sub("", text)
    text = " ".join(s for s in _SENTENCE_END_RE.split(text.strip()) if not _RECORD_NOTE_RE.match(s))
    text = _NOT_A_HOTEL_RE.sub("", text).replace("Rural Damascus", "Rif Dimashq")
    return _ENGLISH_GOVERNORATE_RE.sub(lambda m: _ARABIC_NAME_BY_ENGLISH[m.group(1)], text).strip()


# The records hold the dangers of walks and activities in English only
_HAZARDS_AR: Tuple[Tuple[str, str], ...] = (
    (r"\buxo\b|\berw\b|remnants", "خطر مخلفات حرب، ابقَ على المسارات المستخدمة"),
    (r"\bborder\b|ceasefire|buffer-zone", "منطقة حدودية"),
    (r"clearance|permits?\b|permission|local access rules", "تحقّق من التصريح المطلوب قبل الذهاب"),
    (r"\bguide\b|escort", "اذهب مع مرافق محلي"),
    (r"\bflood|discharge|water-release|currents", "خطر فيضان أو تيارات قوية، ابتعد عن مجرى الماء"),
    (r"\bdam\b[^.;]*(?:security|spillways)", "ابتعد عن محيط السد"),
    (r"wildfire|fire ban|fire hazard|summer fires|(?:open|light) fires|campfires", "خطر حرائق، لا تشعل النار"),
    (r"not swim|swimming[^.]*prohibited", "لا تسبح هناك"),
    (r"lifeguards|rescue station", "لا منقذين مؤكدين في الماء"),
    (r"not drink", "لا تشرب الماء دون معالجة"),
)
_CHECK_FIRST_RE = re.compile(r"\s*(?:verify|confirm|check)\b", re.IGNORECASE)
_CHECK_FIRST_AR = "تحقّق محلياً قبل الذهاب"

# The same for archaeological sites, where the wording of the records is general enough to be replaced
_SITE_DANGERS: Tuple[Tuple[str, str, str], ...] = (
    (r"(?<!no active )(?<!low )\buxo\b|ordnance|remnants of war", "خطر مخلفات حرب، ابقَ على المسارات المستخدمة",
     "danger from remnants of war, stay on used paths"),
    (r"\bborder(?:land)?\b|disengagement", "منطقة حدودية", "border area"),
    (r"\bguide\b|escort", "اذهب مع مرافق محلي", "go with a local guide"),
    (r"\bsecurity\b|checkpoint|permission|military", "تحقّق من الوضع الأمني والحواجز قبل الذهاب",
     "check security and checkpoints before you go"),
    (r"structural|masonry|vaults|earthquake|walkways|unsupported|spandrel|deck safety|footings|curtain walls|interior hall",
     "أجزاء من البناء قد لا تكون ثابتة، ابتعد عن الجدران المتضرّرة", "parts may be unstable, keep away from damaged walls"),
    (r"steep|\bfall hazards?|cliff|rockfall|trench|\bpits?\b|pitting|slopes|shafts|drops", "خطر سقوط، انتبه للحواف والحفر",
     "danger of falling, watch for edges and pits"),
)


def safety_note(advisory: str, *, is_en: bool = False) -> str:
    """The dangers of a walk or activity. In Arabic: the main ones in fixed words, then the recorded English text."""
    if not advisory or is_en:
        return advisory
    dangers = [ar for pattern, ar in _HAZARDS_AR if re.search(pattern, advisory, re.IGNORECASE)]
    if not dangers and _CHECK_FIRST_RE.match(advisory):
        dangers = [_CHECK_FIRST_AR]
    return f"{'؛ '.join(dangers)} ({advisory.rstrip('.')})" if dangers else advisory


def site_danger_note(advisory: str, *, is_en: bool = False) -> str:
    """The dangers of an archaeological site in fixed words; empty when the record names none."""
    found = [(ar, en) for pattern, ar, en in _SITE_DANGERS if re.search(pattern, advisory, re.IGNORECASE)]
    note = "; ".join(en for _, en in found) if is_en else "؛ ".join(ar for ar, _ in found)
    return note[:1].upper() + note[1:]


def visit_note(access_status: str) -> Tuple[str, str]:
    """What a traveler must know before going there (Arabic, English); empty when there is nothing to warn about."""
    return _VISIT_NOTES.get(access_status, ("", ""))
