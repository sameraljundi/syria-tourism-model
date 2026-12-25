"""Zero-friction WhatsApp/Telegram Syrian Dialect Local Organizer Bot Parser.

Parses natural Arabic / Syrian Levantine organizer messages (such as:
"رحلة مشي الجمعة بصلنفة، التجمع 7 الصبح، 15 مقعد، الصعوبة متوسطة، لازم حذاء جبلي ودليل مرخص")
into a validated `InitiativeEventDraft` with canonical Syrian governorate resolution,
mandatory `safety_checklist`, `leave_no_trace` rules, and missing-safety-field detection.
"""

from __future__ import annotations

import functools
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parents[2]
ENTITIES_PATH = ROOT_DIR / "data" / "registry" / "syria_entities.json"

ActivityType = Literal[
    "hiking",
    "camping",
    "horseback_riding",
    "artisan_craft",
    "agro_homestay",
    "eco_tour",
]
DifficultyLevel = Literal["easy", "moderate", "hard"]

OUTDOOR_ACTIVITIES: frozenset[str] = frozenset(
    {"hiking", "camping", "horseback_riding", "eco_tour"}
)

_ARABIC_INDIC_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def _to_ascii_digits(text: str) -> str:
    return text.translate(_ARABIC_INDIC_MAP)


def _normalize_ar(text: str) -> str:
    text = _to_ascii_digits(text)
    text = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", text.lower().strip())
    text = re.sub(r"[أإآٱ]", "ا", text)
    text = text.replace("ة", "ه").replace("ى", "ي")
    return text


class InitiativeEventDraft(BaseModel):
    """Structured event draft extracted from a Syrian organizer WhatsApp/Telegram message."""

    raw_message: str
    activity_type: ActivityType
    governorate: str = Field(..., description="Canonical English governorate name or 'Unspecified'")
    governorate_ar: str = Field(default="غير محدد", description="Canonical Arabic governorate name")
    governorate_id: str | None = Field(default=None, description="Canonical governorate slug")
    location: str | None = Field(default=None, description="Specific Syrian town, trail, mountain, or quarter")
    day_or_date: str | None = Field(default=None, description="Extracted day of week or calendar date")
    meeting_time: str | None = Field(default=None, description="Normalized 24h HH:MM meeting time")
    meeting_time_raw: str | None = Field(default=None, description="Original Arabic time phrase")
    seats_available: int | None = Field(default=None, ge=1, description="Number of open participant seats")
    difficulty: DifficultyLevel | None = Field(default=None, description="easy, moderate, or hard")
    guide_required: bool | None = Field(
        default=None,
        description="True when a local/licensed guide accompanies the group; None if unspecified",
    )
    licensed_guide_verified_in_text: bool = Field(
        default=False,
        description="True if organizer explicitly noted a licensed guide (دليل مرخص)",
    )
    gear_requirements: list[str] = Field(
        default_factory=list,
        description="Extracted required equipment/clothing items",
    )
    safety_checklist: list[str] = Field(
        default_factory=list,
        description="Auto-attached mandatory safety checklist for this activity & terrain",
    )
    leave_no_trace: list[str] = Field(
        default_factory=list,
        description="Auto-attached SSCW-aligned Leave No Trace eco-tourism rules",
    )
    missing_mandatory_safety_fields: list[str] = Field(
        default_factory=list,
        description="Mandatory safety fields missing or violated in the organizer's message",
    )
    safety_warnings: list[str] = Field(
        default_factory=list,
        description="Explicit safety warnings (e.g., solo/unguided wilderness trip prohibition)",
    )
    ready_for_confirmation: bool = Field(
        default=False,
        description="True only when zero mandatory safety fields are missing and no safety bans are triggered",
    )
    organizer_followup_ar: str = Field(
        default="",
        description="Syrian-Arabic WhatsApp bot reply confirming draft or requesting missing safety details",
    )


@functools.lru_cache(maxsize=1)
def _load_gazetteer() -> list[tuple[str, str, str, str, str]]:
    """Build `(normalized_alias, display_location, gov_id, gov_ar, gov_en)` sorted longest-first."""
    entries: list[tuple[str, str, str, str, str]] = []
    if ENTITIES_PATH.exists():
        data = json.loads(ENTITIES_PATH.read_text(encoding="utf-8"))
        gov_lookup: dict[str, tuple[str, str]] = {}
        for gov in data.get("governorates", []):
            gid = gov["id"]
            gar = gov["name_ar"]
            gen = gov["name_en"]
            gov_lookup[gid] = (gar, gen)
            entries.append((_normalize_ar(gar), gar, gid, gar, gen))
            entries.append((_normalize_ar(gen), gar, gid, gar, gen))
            for alias in gov.get("aliases_ar", []):
                entries.append((_normalize_ar(alias), alias, gid, gar, gen))
            for sub in gov.get("sub_areas_ar", []):
                # Also index without parenthetical suffixes e.g. "ماري (تل الحريري)" -> "ماري"
                base_sub = re.sub(r"\s*\(.*?\)", "", sub).strip()
                entries.append((_normalize_ar(sub), base_sub or sub, gid, gar, gen))
                if base_sub and base_sub != sub:
                    entries.append((_normalize_ar(base_sub), base_sub, gid, gar, gen))
        for lm in data.get("landmarks", []):
            gid = lm.get("governorate_id", "")
            if gid in gov_lookup:
                gar, gen = gov_lookup[gid]
                base_name = re.sub(r"\s*\(.*?\)", "", lm["name_ar"]).strip()
                entries.append((_normalize_ar(lm["name_ar"]), base_name, gid, gar, gen))
                entries.append((_normalize_ar(lm["name_en"]), base_name, gid, gar, gen))
                if base_name != lm["name_ar"]:
                    entries.append((_normalize_ar(base_name), base_name, gid, gar, gen))

    # Extra common Levantine trail / mountain colloquialisms
    extra = [
        ("النبي يونس", "قمة النبي يونس - صلنفة", "latakia", "اللاذقية", "Latakia"),
        ("الفرلق", "غابات الفرلق", "latakia", "اللاذقية", "Latakia"),
        ("البحيرات السبع", "مشقيتا", "latakia", "اللاذقية", "Latakia"),
        ("جبل قاسيون", "جبل قاسيون", "damascus", "دمشق", "Damascus"),
        ("سوق المهن اليدويه", "التكية السليمانية", "damascus", "دمشق", "Damascus"),
        ("ظهر الجبل", "ظهر الجبل", "as_suwayda", "السويداء", "As-Suwayda"),
    ]
    for raw_alias, disp, gid, gar, gen in extra:
        entries.append((_normalize_ar(raw_alias), disp, gid, gar, gen))

    # Sort longest normalized string first so specific sub-areas beat shorter governorate substrings
    entries.sort(key=lambda item: len(item[0]), reverse=True)
    return entries


def _extract_location_and_governorate(message: str) -> tuple[str | None, str | None, str, str]:
    """Resolve Syrian town/landmark and governorate, handling Levantine prefixes (`بـ`, `عـ`, `لـ`)."""
    norm_msg = _normalize_ar(message)
    # Tokenize punctuation into spaces for clean boundary checks
    padded = " " + re.sub(r"[،,.;:!/\\()\[\]\-–—]+", " ", norm_msg) + " "
    gazetteer = _load_gazetteer()

    best_sub: tuple[str, str, str, str] | None = None
    best_gov_only: tuple[str, str, str, str] | None = None

    for norm_alias, display_loc, gid, gar, gen in gazetteer:
        if len(norm_alias) < 3:
            continue
        # Match standalone phrase OR prefixed with Levantine preposition ب / ع / ل / ف / بال / عال
        # Also allow bare stem when gazetteer entry starts with "ال" (e.g. "بلاذقيه" / "باللاذقيه")
        candidates = [norm_alias]
        if norm_alias.startswith("ال") and len(norm_alias) > 4:
            bare = norm_alias[2:]
            candidates.extend([f"بال{bare}", f"عال{bare}", f"لل{bare}", f"ب{bare}", f"ع{bare}"])
        else:
            candidates.extend([f"ب{norm_alias}", f"ع{norm_alias}", f"ل{norm_alias}", f"بال{norm_alias}"])

        matched = any(f" {cand} " in padded for cand in candidates)
        if matched:
            is_gov_root = _normalize_ar(display_loc) in {_normalize_ar(gar), _normalize_ar(gen)}
            if not is_gov_root:
                best_sub = (display_loc, gid, gar, gen)
                break
            if best_gov_only is None:
                best_gov_only = (display_loc, gid, gar, gen)

    if best_sub is not None:
        loc, gid, gar, gen = best_sub
        return loc, gid, gar, gen
    if best_gov_only is not None:
        loc, gid, gar, gen = best_gov_only
        return loc, gid, gar, gen
    return None, None, "غير محدد", "Unspecified"


def _extract_activity_type(norm_msg: str) -> ActivityType:
    if any(
        w in norm_msg
        for w in ("خيل", "فروسيه", "خيول", "اسطبل", "ركوب الخيل", "فرس", "horse")
    ):
        return "horseback_riding"
    if any(
        w in norm_msg
        for w in ("تخييم", "كامبينغ", "كامبنغ", "خيم", "مبيت خيم", "رصد نجوم", "camp")
    ):
        return "camping"
    if any(
        w in norm_msg
        for w in (
            "ورشه حرف",
            "حرف يدويه",
            "صابون غار",
            "موزاييك",
            "بروكار",
            "زجاج منفوخ",
            "فخار",
            "خط عربي",
            "نحاس",
            "ورشه",
            "craft",
            "artisan",
        )
    ):
        return "artisan_craft"
    if any(
        w in norm_msg
        for w in ("قطاف", "مونه", "بيت ريفي", "زيتون", "تفاح", "كرز", "ورده شاميه", "homestay")
    ):
        return "agro_homestay"
    if any(
        w in norm_msg
        for w in ("مشي", "مسير", "هايكنغ", "هايكنج", "تريكنغ", "تسلق", "مسار جبلي", "hike", "hiking", "trek")
    ):
        return "hiking"
    return "eco_tour"


_DAYS_PATTERNS: list[tuple[str, str]] = [
    ("الجمعه", "الجمعة"),
    ("جمعه", "الجمعة"),
    ("السبت", "السبت"),
    ("سبت", "السبت"),
    ("الاحد", "الأحد"),
    ("احد", "الأحد"),
    ("الاثنين", "الاثنين"),
    ("اثنين", "الاثنين"),
    ("الثلاثاء", "الثلاثاء"),
    ("ثلاثاء", "الثلاثاء"),
    ("الاربعاء", "الأربعاء"),
    ("اربعاء", "الأربعاء"),
    ("الخميس", "الخميس"),
    ("خميس", "الخميس"),
    ("بكره", "غداً (بكرة)"),
    ("غدا", "غداً"),
    ("بعد بكره", "بعد غد"),
]


def _extract_day_or_date(raw_msg: str, norm_msg: str) -> str | None:
    ascii_msg = _to_ascii_digits(raw_msg)
    iso_match = re.search(r"\b(20\d{2}-\d{1,2}-\d{1,2})\b", ascii_msg)
    slash_match = re.search(r"\b(\d{1,2}/\d{1,2}(?:/20\d{2})?)\b", ascii_msg)

    day_found: str | None = None
    padded = " " + re.sub(r"[،,.;:!/\\()\[\]\-]+", " ", norm_msg) + " "
    # Check multi-word "بعد بكره" before single-word "بكره"
    for pat, canonical in sorted(_DAYS_PATTERNS, key=lambda x: len(x[0]), reverse=True):
        if f" {pat} " in padded or f" يوم {pat} " in padded:
            day_found = canonical
            break

    if day_found and iso_match:
        return f"{day_found} ({iso_match.group(1)})"
    if day_found and slash_match:
        return f"{day_found} ({slash_match.group(1)})"
    if iso_match:
        return iso_match.group(1)
    if slash_match:
        return slash_match.group(1)
    return day_found


def _extract_meeting_time(raw_msg: str) -> tuple[str | None, str | None]:
    ascii_msg = _to_ascii_digits(raw_msg)
    norm = _normalize_ar(ascii_msg)

    # Match patterns like: "التجمع 7 الصبح", "الساعة 6:30 صباحاً", "الانطلاق 8 ونص الصبح", "الساعة 14:00"
    pattern = re.compile(
        r"(?:التجمع|الانطلاق|الموعد|الساعه|ساعه|عالـ|عالساعه)?\s*"
        r"(\b(?:[01]?\d|2[0-3])(?::[0-5]\d)?)\s*"
        r"(ونص|ونصف|وربع|الا ربع)?\s*"
        r"(الصبح|صباحا|صباح|الفجر|بكير|الضهر|الظهر|ظهرا|بعد الضهر|بعد الظهر|العصر|عصرا|المسا|مساء|بالليل|ليلا|am|pm)?"
    )

    for m in pattern.finditer(norm):
        full_span = m.group(0).strip()
        time_part = m.group(1)
        frac = (m.group(2) or "").strip()
        meridiem = (m.group(3) or "").strip()

        # Require either explicit colon HH:MM, or meridiem, or preceding time cue keyword
        has_cue = any(
            cue in full_span for cue in ("التجمع", "الانطلاق", "الموعد", "الساعه", "ساعه", "عالساعه")
        )
        if ":" not in time_part and not meridiem and not has_cue:
            continue

        if ":" in time_part:
            hour_s, min_s = time_part.split(":", 1)
            hour, minute = int(hour_s), int(min_s)
        else:
            hour, minute = int(time_part), 0

        if frac in ("ونص", "ونصف"):
            minute = 30
        elif frac == "وربع":
            minute = 15
        elif frac == "الا ربع":
            hour = (hour - 1) % 24
            minute = 45

        if meridiem in ("الضهر", "الظهر", "ظهرا"):
            if 1 <= hour <= 4:
                hour += 12
        elif meridiem in ("بعد الضهر", "بعد الظهر", "العصر", "عصرا", "المسا", "مساء", "بالليل", "ليلا", "pm"):
            if 1 <= hour <= 11:
                hour += 12
        elif meridiem in ("الصبح", "صباحا", "صباح", "الفجر", "بكير", "am"):
            if hour == 12:
                hour = 0

        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return f"{hour:02d}:{minute:02d}", full_span

    return None, None


def _extract_seats(norm_msg: str) -> int | None:
    patterns = [
        r"(\d{1,3})\s*(?:مقعد|مقاعد|شخص|اشخاص|مشترك|مشتركين|مكان|اماكن|راكب)",
        r"(?:المقاعد|العدد|سعه|متاح)\s*[:\-]?\s*(\d{1,3})",
    ]
    for pat in patterns:
        m = re.search(pat, norm_msg)
        if m:
            val = int(m.group(1))
            if val > 0:
                return val
    return None


def _extract_difficulty(norm_msg: str) -> DifficultyLevel | None:
    if any(
        w in norm_msg
        for w in (
            "صعوبه عاليه",
            "شديد الصعوبه",
            "صعبه",
            "صعب",
            "متقدم",
            "قاسي",
            "قاسيه",
            "محترفين",
            "hard",
            "difficult",
        )
    ):
        return "hard"
    if any(
        w in norm_msg
        for w in ("متوسطه", "متوسط", "معتدل", "معتدله", "عاديه", "moderate", "medium")
    ):
        return "moderate"
    if any(
        w in norm_msg
        for w in ("سهله", "سهل", "خفيف", "خفيفه", "مبتدئين", "عائلي", "عائليه", "easy", "beginner")
    ):
        return "easy"
    return None


def _extract_guide_status(norm_msg: str) -> tuple[bool | None, bool, list[str]]:
    """Return `(guide_required, licensed_guide_verified_in_text, warnings)`."""
    warnings: list[str] = []
    if any(
        bad in norm_msg
        for bad in ("بدون دليل", "بلا دليل", "بدون مرافق", "مشي فردي", "فرديه بدون", "خارج المسار")
    ):
        warnings.append(
            "تحذير سلامة إلزامي: يُمنع الترويج لرحلات المشي أو التخييم الفردية أو خارج المسارات المعتمدة بدون دليل محلي مرخص."
        )
        return False, False, warnings

    licensed = any(
        phrase in norm_msg
        for phrase in ("دليل مرخص", "مرشد مرخص", "دليل سياحي مرخص", "دليل جبلي مرخص", "licensed guide")
    )
    has_guide = licensed or any(
        phrase in norm_msg
        for phrase in ("دليل", "مرشد", "مرافق جبلي", "باشراف", "قائد مسير", "مع كابتن", "guide")
    )
    if has_guide:
        return True, licensed, warnings
    return None, False, warnings


_GEAR_CATALOG: list[tuple[tuple[str, ...], str]] = [
    (("حذاء جبلي", "بوط جبلي", "حذاء مشي", "حذاء هايكنغ", "hiking boots", "hiking shoes"), "حذاء جبلي"),
    (("عصا مشي", "عصي مشي", "عصايه جبليه", "trekking poles"), "عصا مشي"),
    (("مياه", "ماء", "ميه", "لترين ماء", "مطره ماء", "water"), "مياه شرب كافية (2 لتر+)"),
    (("قبعه", "طاقيه", "واقي شمس", "كريم شمسي"), "قبعة وواقي شمسي"),
    (("جاكيت مطري", "معطف مطري", "جاكيت ريح", "ملابس دافئه", "كنزه صوف"), "جاكيت مطري / ملابس دافئة"),
    (("خيمه", "كيس نوم", "فرشه تخييم", "سليبنغ باغ", "sleeping bag"), "معدات تخييم وكيس نوم"),
    (("كشاف", "اضاءه راس", "بيل", "headlamp", "flashlight"), "كشاف رأسي / إضاءة"),
    (("خوذه", "واقي راس", "helmet"), "خوذة أمان"),
    (("حقيبه ظهر", "باكباك", "backpack"), "حقيبة ظهر مريحة"),
]


def _extract_gear(norm_msg: str) -> list[str]:
    found: list[str] = []
    for keywords, canonical_label in _GEAR_CATALOG:
        if any(k in norm_msg for k in keywords):
            found.append(canonical_label)
    return found


def _build_safety_checklist(activity: ActivityType, gov_id: str | None) -> list[str]:
    checklist = [
        "التحقق من حالة الطقس والسيول قبل الانطلاق بـ 24 ساعة (Weather & flash-flood check 24h prior).",
        "حفظ أرقام الطوارئ السورية دون اتصال: الإسعاف 110، الشرطة 112، الإطفاء/الدفاع المدني 113، وشكاوى السياحة لبيك 011137.",
        "تحميل الخريطة الطبوغرافية ومسار GPX مسبقاً للاستخدام دون إنترنت عبر Organic Maps أو OsmAnd.",
        "حقيبة إسعافات أولية، صافرة طوارئ، ومياه شرب كافية (لا تقل عن 2 لتر للشخص).",
    ]
    if activity in OUTDOOR_ACTIVITIES:
        checklist.insert(
            0,
            "مرافقة دليل محلي مرخص والالتزام التام بالمسار المعتمد وعدم الانفراد خارج المجموعة (No solo off-trail wandering).",
        )
    if activity == "horseback_riding":
        checklist.append("ارتداء خوذة الأمان والتحقق من جاهزية السرج وإشراف مدرب فروسية مختص.")
    if gov_id in {"latakia", "tartus"}:
        checklist.append("الانتباه لخطر الحرائق الحراجية في غابات الساحل السوري والتقيد بتعليمات الحراج والدفاع المدني.")
    return checklist


def _build_leave_no_trace(activity: ActivityType, gov_id: str | None) -> list[str]:
    rules = [
        "لا تترك أثراً (Leave No Trace): جمع كافة النفايات والبلاستيك وإعادتها كاملةً من المسار.",
        "احترام الحياة البرية والغطاء النباتي المحلي وعدم قطف النباتات البرية النادرة (توجيهات الجمعية السورية لحماية الحياة البرية SSCW).",
        "احترام خصوصية القرى والمجتمعات الريفية والبساتين الزراعية وعدم دخول الأملاك الخاصة دون إذن.",
        "البقاء على المسارات المحددة لمنع انجراف التربة وحماية المواقع الأثرية.",
    ]
    if gov_id in {"latakia", "tartus"} or activity == "camping":
        rules.insert(
            0,
            "منع إشعال النيران المفتوحة أو الفحم في الغابات الصنوبرية والأحراج منعاً باتاً لحمايتها من الحرائق.",
        )
    return rules


class SyrianOrganizerIntakeParser:
    """Zero-friction WhatsApp/Telegram Syrian dialect organizer message parser."""

    def parse(self, message: str) -> InitiativeEventDraft:
        cleaned = message.strip()
        if len(cleaned) < 4:
            raise ValueError("Organizer message must contain at least 4 characters.")

        norm_msg = _normalize_ar(cleaned)
        activity_type = _extract_activity_type(norm_msg)
        location, gov_id, gov_ar, gov_en = _extract_location_and_governorate(cleaned)
        day_or_date = _extract_day_or_date(cleaned, norm_msg)
        meeting_time, meeting_time_raw = _extract_meeting_time(cleaned)
        seats_available = _extract_seats(norm_msg)
        difficulty = _extract_difficulty(norm_msg)
        guide_required, licensed_guide, warnings = _extract_guide_status(norm_msg)
        gear_requirements = _extract_gear(norm_msg)

        missing: list[str] = []
        if location is None:
            missing.append("location")
        if day_or_date is None:
            missing.append("day_or_date")
        if meeting_time is None:
            missing.append("meeting_time")

        if activity_type in OUTDOOR_ACTIVITIES:
            if difficulty is None:
                missing.append("difficulty")
            if guide_required is not True:
                missing.append("guide_required")
            if not gear_requirements:
                missing.append("gear_requirements")

        safety_checklist = _build_safety_checklist(activity_type, gov_id)
        leave_no_trace = _build_leave_no_trace(activity_type, gov_id)
        ready = len(missing) == 0 and len(warnings) == 0

        if ready:
            followup_ar = (
                f"يعطيك العافية! تم استلام مسودة فعالية ({activity_type}) في {location} - محافظة {gov_ar} "
                f"يوم {day_or_date} الساعة {meeting_time}. تم إرفاق قائمة السلامة وقواعد «لا تترك أثراً» تلقائياً؛ "
                f"أرسل «تأكيد» لنشرها في دليل المبادرات المحلية."
            )
        else:
            missing_labels_ar = {
                "location": "الموقع الدقيق / المحافظة",
                "day_or_date": "اليوم أو التاريخ",
                "meeting_time": "وقت التجمع",
                "difficulty": "مستوى الصعوبة (سهل / متوسط / صعب)",
                "guide_required": "تأكيد مرافقة دليل محلي مرخص",
                "gear_requirements": "التجهيزات المطلوبة (مثل حذاء جبلي ومياه)",
            }
            needed = "، ".join(missing_labels_ar.get(f, f) for f in missing)
            warn_prefix = f"{warnings[0]} " if warnings else ""
            followup_ar = (
                f"{warn_prefix}شكراً لمبادرتك! قبل نشر الفعالية نحتاج استكمال حقول السلامة الإلزامية التالية: {needed}."
            )

        return InitiativeEventDraft(
            raw_message=cleaned,
            activity_type=activity_type,
            governorate=gov_en,
            governorate_ar=gov_ar,
            governorate_id=gov_id,
            location=location,
            day_or_date=day_or_date,
            meeting_time=meeting_time,
            meeting_time_raw=meeting_time_raw,
            seats_available=seats_available,
            difficulty=difficulty,
            guide_required=guide_required,
            licensed_guide_verified_in_text=licensed_guide,
            gear_requirements=gear_requirements,
            safety_checklist=safety_checklist,
            leave_no_trace=leave_no_trace,
            missing_mandatory_safety_fields=missing,
            safety_warnings=warnings,
            ready_for_confirmation=ready,
            organizer_followup_ar=followup_ar,
        )


def parse_organizer_message(message: str) -> InitiativeEventDraft:
    """Convenience function to parse a Syrian organizer WhatsApp/Telegram message."""
    return SyrianOrganizerIntakeParser().parse(message)
