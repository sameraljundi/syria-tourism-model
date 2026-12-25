"""Offline Store-and-Forward Tourism Complaint Engine for Syria's Labbaik (011137) & 119.

Implements:
- Strict Pydantic validation of complaint inputs.
- Automatic detection of Syrian Ministry of Tourism & Consumer Protection violations
  (unrequested hospitality/table items, missing posted price list, refusing itemized receipt,
  arbitrary hidden surcharges/exchange coercion, food safety/hygiene, general overcharging).
- Formal bilingual (Arabic + English) official complaint packet synthesis.
- Ready-to-click URL-encoded WhatsApp deep link (https://wa.me/963934137137?text=...)
  and mailto URI (mailto:137@mots.gov.sy...).
- Deterministic SHA-256 evidence digest and anti-abuse `evidence_verified` gating.
- Local SQLite store-and-forward queue (`QUEUED_OFFLINE` -> `DISPATCHED`).
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.parse
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from agents.complaints.outbox_store import ComplaintsOutboxStore, OutboxRecord

# Canonical verified official hotlines (NEVER invent private phone numbers)
LABBAIK_SHORT_CODE = "011137"
LABBAIK_WHATSAPP_DISPLAY = "+963 934 137 137"
LABBAIK_WHATSAPP_E164_DIGITS = "963934137137"
LABBAIK_EMAIL = "137@mots.gov.sy"
LABBAIK_ALT_EMAIL = "info@mots.gov.sy"
MINISTRY_SWITCHBOARD = "+963 11 2270001"
CONSUMER_PROTECTION_HOTLINE = "119"

ROOT_DIR = Path(__file__).resolve().parents[2]
ENTITIES_PATH = ROOT_DIR / "data" / "registry" / "syria_entities.json"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _normalize_ar(text: str) -> str:
    cleaned = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", text.lower().strip())
    cleaned = re.sub(r"[أإآٱ]", "ا", cleaned)
    cleaned = cleaned.replace("ة", "ه").replace("ى", "ي")
    return cleaned


def _resolve_governorate(city_or_gov: str) -> tuple[str | None, str | None, str | None]:
    """Match a city, neighborhood, or governorate string to canonical Syrian governorate."""
    if not ENTITIES_PATH.exists():
        return None, None, None
    data = json.loads(ENTITIES_PATH.read_text(encoding="utf-8"))
    q_norm = _normalize_ar(city_or_gov)
    for gov in data.get("governorates", []):
        candidates = [
            gov["id"],
            gov["name_en"],
            gov["name_ar"],
            gov.get("capital_ar", ""),
            gov.get("capital_en", ""),
            *gov.get("aliases_ar", []),
            *gov.get("sub_areas_ar", []),
        ]
        for cand in candidates:
            if not cand:
                continue
            c_norm = _normalize_ar(str(cand))
            if q_norm == c_norm or (len(c_norm) >= 3 and c_norm in q_norm):
                return gov["id"], gov["name_ar"], gov["name_en"]
    return None, None, None


class ComplaintInput(BaseModel):
    """Validated tourist complaint submission."""

    venue_name: str = Field(..., min_length=2, description="Establishment name (restaurant, hotel, guide, taxi)")
    governorate_or_city: str = Field(..., min_length=2, description="Syrian governorate, city, or neighborhood")
    issue_type: str = Field(
        default="overcharging",
        description="Complaint category (overcharging, unrequested_items, missing_price_list, no_itemized_receipt, hygiene_food_safety, hotel_dispute, service_misconduct)",
    )
    description: str = Field(..., min_length=5, description="Incident narrative in Arabic, Syrian dialect, or foreign language")
    receipt_audit_summary: str = Field(
        default="",
        description="Optional Qari-OCR or manual itemized receipt audit summary",
    )
    unrequested_items_charged: bool = Field(
        default=False,
        description="True if the venue billed unsolicited water, appetizers, tissues, nuts, fruit, or table service",
    )
    gps_lat_lon: tuple[float, float] | None = Field(
        default=None,
        description="Optional opt-in GPS coordinates (latitude, longitude)",
    )
    evidence_files: list[str] = Field(
        default_factory=list,
        description="Paths or URIs of receipt photos, menu photos, or booking confirmations",
    )
    visit_timestamp_utc: str | None = Field(
        default=None,
        description="Optional ISO-8601 UTC timestamp of the incident",
    )

    @field_validator("venue_name", "governorate_or_city", "issue_type", "description")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field must not be blank or whitespace-only.")
        return stripped

    @field_validator("gps_lat_lon")
    @classmethod
    def _validate_gps(cls, value: tuple[float, float] | None) -> tuple[float, float] | None:
        if value is None:
            return None
        lat, lon = float(value[0]), float(value[1])
        if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
            raise ValueError(f"Invalid GPS coordinates: ({lat}, {lon})")
        return (round(lat, 6), round(lon, 6))


class ConsumerViolation(BaseModel):
    """Detected consumer-rights violation under Syrian tourism & supply regulations."""

    code: str
    severity: Literal["high", "medium"]
    title_ar: str
    title_en: str
    rule_ar: str
    rule_en: str
    authority_channel: str


class ComplaintPacket(BaseModel):
    """Complete bilingual official Labbaik complaint packet and dispatch links."""

    packet_id: str
    created_at_utc: str
    venue_name: str
    governorate_or_city: str
    normalized_governorate_id: str | None = None
    normalized_governorate_ar: str | None = None
    normalized_governorate_en: str | None = None
    issue_type: str
    description: str
    receipt_audit_summary: str = ""
    unrequested_items_charged: bool = False
    gps_lat_lon: tuple[float, float] | None = None
    geo_uri: str | None = None
    evidence_files: list[str] = Field(default_factory=list)
    evidence_sha256: str
    evidence_verified: bool
    public_ledger_eligible: bool
    anti_abuse_notice_ar: str
    anti_abuse_notice_en: str
    violations: list[ConsumerViolation]
    official_channels: dict[str, Any]
    arabic_packet: str
    english_packet: str
    bilingual_packet_text: str
    whatsapp_url: str
    mailto_url: str
    outbox_status: str | None = None


_UNREQUESTED_KEYWORDS = (
    "ضيافه",
    "غير مطلوب",
    "لم نطلب",
    "ما طلبنا",
    "بدون طلب",
    "اجباري",
    "مقبلات اجباريه",
    "مكسرات",
    "محارم",
    "سرفيس اجباري",
    "فواكه بدون طلب",
    "مياه بدون طلب",
    "unrequested",
    "unsolicited",
    "not ordered",
    "didn't order",
    "did not order",
    "forced appetizer",
    "mandatory hospitality",
)

_MISSING_PRICE_LIST_PATTERNS = (
    r"(?:بدون|بلا|عدم\s*وجود)\s*(?:لائحه|قائمه|منيو)",
    r"(?:ما|لا)\s*(?:كان\s*)?(?:في|يوجد|حاطين)\s*(?:منيو|لائحه|قائمه)",
    r"(?:قائمه|لائحه|منيو|اسعار)\s*(?:الاسعار\s*)?غير\s*معلنه?",
    r"(?:اعلي|اكتر|اكثر|مختلف)\s*(?:من|عن)\s*(?:القائمه|المنيو|اللائحه|السعر\s*المعلن)",
    r"no\s+(?:posted\s+)?(?:price\s+list|menu)",
    r"missing\s+(?:posted\s+)?(?:price\s+list|menu)",
    r"unposted\s+price",
    r"(?:higher|above)\s+(?:than\s+)?(?:posted\s+)?(?:menu|price)",
)

_NO_ITEMIZED_RECEIPT_PATTERNS = (
    r"(?:بدون|بلا)\s*فاتوره",
    r"(?:رفض(?:وا)?|امتنع(?:وا)?|ما\s*رضي(?:وا)?)\s*(?:اعطاء|عطونا|تقديم|تسليم)?\s*فاتوره",
    r"ما\s*(?:اعطانا|اعطونا|عطانا|عطونا|سلمونا)\s*فاتوره",
    r"فاتوره\s*غير\s*مفصله",
    r"بدون\s*تفصيل",
    r"ورقه\s*(?:عاديه|بيضه|صغيره|مكتوب\s*عليها\s*مبلغ\s*اجمالي)",
    r"مبلغ\s*اجمالي\s*فقط",
    r"no\s+(?:itemized\s+)?receipt",
    r"refused\s+(?:to\s+(?:give|issue)\s+)?(?:an?\s+)?(?:itemized\s+)?(?:receipt|invoice|bill)",
    r"handwritten\s+total\s+only",
    r"lump[\s\-]+sum\s+bill",
)

_HIDDEN_SURCHARGE_KEYWORDS = (
    "رسم خدمه غير معلن",
    "ضريبه وهميه",
    "اضافه عشوائيه",
    "فرق تصريف",
    "اجبار بالدولار",
    "hidden fee",
    "hidden surcharge",
    "arbitrary tax",
    "fake tax",
    "service fee not disclosed",
)

_HYGIENE_KEYWORDS = (
    "تسمم",
    "فاسد",
    "نظافه",
    "قذاره",
    "صلاحيه منتهيه",
    "تموين",
    "hygiene",
    "food poisoning",
    "spoiled",
    "unsanitary",
    "expired food",
)

_OVERCHARGE_KEYWORDS = (
    "استغلال",
    "مبالغه بالسعر",
    "سعر مضاعف",
    "غالي كثير",
    "تلاعب بالفاتوره",
    "فرق بالسعر",
    "overcharg",
    "overbill",
    "price goug",
    "double charged",
    "inflated bill",
)


def detect_consumer_rights_violations(complaint: ComplaintInput) -> list[ConsumerViolation]:
    """Detect applicable Syrian Ministry of Tourism & Consumer Protection violations."""
    combined_raw = " ".join(
        [complaint.issue_type, complaint.description, complaint.receipt_audit_summary]
    )
    combined = _normalize_ar(combined_raw)
    violations: list[ConsumerViolation] = []

    if (
        complaint.unrequested_items_charged
        or complaint.issue_type == "unrequested_items"
        or any(k in combined for k in _UNREQUESTED_KEYWORDS)
    ):
        violations.append(
            ConsumerViolation(
                code="SY_MOTS_UNREQUESTED_HOSPITALITY",
                severity="high",
                title_ar="احتساب ضيافة أو مواد غير مطلوبة على الفاتورة",
                title_en="Charging for Unrequested Hospitality or Table Items",
                rule_ar="تمنع تعليمات وزارة السياحة السورية منعاً باتاً إلزام الزبون أو احتساب أي مواد أو ضيافة (مياه، مكسرات، فواكه، مقبلات، محارم) لم يطلبها صراحةً.",
                rule_en="Syrian Ministry of Tourism regulations strictly prohibit billing guests for unsolicited hospitality or table items (water, nuts, fruit, appetizers, tissues) not explicitly ordered.",
                authority_channel=f"Labbaik ({LABBAIK_SHORT_CODE} / {LABBAIK_WHATSAPP_DISPLAY})",
            )
        )

    if complaint.issue_type == "missing_price_list" or any(
        re.search(pat, combined) is not None for pat in _MISSING_PRICE_LIST_PATTERNS
    ):
        violations.append(
            ConsumerViolation(
                code="SY_MOTS_MISSING_OR_MISMATCHED_PRICE_LIST",
                severity="high",
                title_ar="عدم إعلان لائحة الأسعار الرسمية أو مخالفة الأسعار المعلنة",
                title_en="Missing Posted Official Price List or Charging Above Menu Prices",
                rule_ar="تلتزم جميع المنشآت السياحية والمطاعم بإبراز لائحة أسعار رسمية مختومة ومعلنة بوضوح والتقيد التام بالأسعار الواردة فيها.",
                rule_en="All tourist establishments must visibly display an officially stamped price list and strictly charge no more than posted menu rates.",
                authority_channel=f"Labbaik ({LABBAIK_SHORT_CODE}) & Consumer Protection ({CONSUMER_PROTECTION_HOTLINE})",
            )
        )

    if complaint.issue_type == "no_itemized_receipt" or any(
        re.search(pat, combined) is not None for pat in _NO_ITEMIZED_RECEIPT_PATTERNS
    ):
        violations.append(
            ConsumerViolation(
                code="SY_MOTS_REFUSED_ITEMIZED_RECEIPT",
                severity="high",
                title_ar="الامتناع عن تقديم فاتورة نظامية مفصّلة",
                title_en="Refusal to Issue an Official Itemized Receipt",
                rule_ar="يحق للمستهلك والسائح استلام فاتورة نظامية مفصّلة توضح الأصناف والكميات والأسعار الفردية والإجمالي قبل الدفع.",
                rule_en="Consumers and visitors have the legal right to receive an itemized official invoice detailing individual items, quantities, and unit prices prior to payment.",
                authority_channel=f"Labbaik ({LABBAIK_SHORT_CODE}) & Consumer Protection ({CONSUMER_PROTECTION_HOTLINE})",
            )
        )

    if any(k in combined for k in _HIDDEN_SURCHARGE_KEYWORDS):
        violations.append(
            ConsumerViolation(
                code="SY_MOTS_UNDISCLOSED_SURCHARGE",
                severity="medium",
                title_ar="إضافة رسوم أو إضافات غير معلنة على الفاتورة",
                title_en="Undisclosed Surcharges or Arbitrary Bill Additions",
                rule_ar="لا يجوز فرض أي رسوم خدمة أو إضافات مالية غير منصوص عليها صراحةً في لائحة الأسعار المعتمدة.",
                rule_en="Establishments may not add undisclosed service charges or arbitrary fees outside the officially approved price schedule.",
                authority_channel=f"Labbaik ({LABBAIK_SHORT_CODE})",
            )
        )

    if complaint.issue_type == "hygiene_food_safety" or any(
        k in combined for k in _HYGIENE_KEYWORDS
    ):
        violations.append(
            ConsumerViolation(
                code="SY_SUPPLY_HYGIENE_FOOD_SAFETY",
                severity="high",
                title_ar="مخالفة شروط السلامة الغذائية والنظافة الصحية",
                title_en="Food Safety and Hygiene Standards Violation",
                rule_ar="تخضع المنشآت السياحية والمطاعم لرقابة وزارة السياحة ومديريات حماية المستهلك (119) لضمان سلامة الغذاء والنظافة العامة.",
                rule_en="Tourist venues and restaurants are subject to joint Ministry of Tourism and Consumer Protection (119) oversight for food safety and sanitation.",
                authority_channel=f"Labbaik ({LABBAIK_SHORT_CODE}) & Consumer Protection ({CONSUMER_PROTECTION_HOTLINE})",
            )
        )

    if not violations or complaint.issue_type == "overcharging" or any(
        k in combined for k in _OVERCHARGE_KEYWORDS
    ):
        # Avoid duplicate generic entry only if specific pricing codes already cover it,
        # unless overcharging was explicitly indicated.
        existing_codes = {v.code for v in violations}
        if not existing_codes or complaint.issue_type == "overcharging" or any(
            k in combined for k in _OVERCHARGE_KEYWORDS
        ):
            violations.append(
                ConsumerViolation(
                    code="SY_MOTS_TOURISM_PRICE_OVERCHARGE",
                    severity="medium",
                    title_ar="تجاوز الأسعار المعتمدة أو المغالاة في الفاتورة السياحية",
                    title_en="Tourist Overcharging / Exceeding Approved Tariff",
                    rule_ar="يحق للزائر مراجعة مركز «لبيك» (011137) أو حماية المستهلك (119) عند أي مغالاة في الأسعار أو مخالفة للتعرفة الرسمية.",
                    rule_en="Visitors are protected against tariff violations and price gouging via Ministry of Tourism Labbaik (011137) and Consumer Protection (119).",
                    authority_channel=f"Labbaik ({LABBAIK_SHORT_CODE}) & Consumer Protection ({CONSUMER_PROTECTION_HOTLINE})",
                )
            )

    return violations


def compute_evidence_sha256(
    complaint: ComplaintInput,
) -> tuple[str, bool]:
    """Compute SHA-256 digest of attached evidence and determine anti-abuse verification status.

    Returns `(sha256_hex, evidence_verified)`.
    `evidence_verified` is True only when concrete documentary proof is provided
    (at least one evidence file/photo reference OR a concrete receipt OCR audit summary >= 12 chars).
    """
    hasher = hashlib.sha256()
    has_concrete_file = False

    for file_ref in sorted(complaint.evidence_files):
        cleaned_ref = file_ref.strip()
        if not cleaned_ref:
            continue
        has_concrete_file = True
        p = Path(cleaned_ref)
        if p.exists() and p.is_file():
            hasher.update(b"FILE_BYTES:")
            hasher.update(p.name.encode("utf-8"))
            hasher.update(b":")
            hasher.update(p.read_bytes())
        else:
            hasher.update(b"FILE_REF:")
            hasher.update(cleaned_ref.encode("utf-8"))

    receipt_clean = complaint.receipt_audit_summary.strip()
    has_receipt_audit = len(receipt_clean) >= 12

    canonical_meta = json.dumps(
        {
            "venue_name": complaint.venue_name,
            "governorate_or_city": complaint.governorate_or_city,
            "issue_type": complaint.issue_type,
            "unrequested_items_charged": complaint.unrequested_items_charged,
            "receipt_audit_summary": receipt_clean,
            "evidence_count": len([f for f in complaint.evidence_files if f.strip()]),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    hasher.update(b"|META:")
    hasher.update(canonical_meta.encode("utf-8"))

    evidence_verified = bool(has_concrete_file or has_receipt_audit)
    return hasher.hexdigest(), evidence_verified


class LabbaikComplaintEngine:
    """End-to-end bilingual Labbaik (011137) complaint packet builder & offline SQLite outbox."""

    def __init__(self, outbox_db_path: str | Path | None = None) -> None:
        self.outbox_db_path = outbox_db_path
        self._store: ComplaintsOutboxStore | None = None

    @property
    def store(self) -> ComplaintsOutboxStore:
        if self._store is None:
            self._store = ComplaintsOutboxStore(db_path=self.outbox_db_path)
        return self._store

    def build_packet(self, complaint: ComplaintInput | dict[str, Any]) -> ComplaintPacket:
        """Validate complaint input and synthesize a formal bilingual packet + deep links."""
        validated = (
            complaint
            if isinstance(complaint, ComplaintInput)
            else ComplaintInput.model_validate(complaint)
        )
        created_at = validated.visit_timestamp_utc or _utc_now_iso()
        date_compact = created_at[:10].replace("-", "")
        short_uid = uuid.uuid4().hex[:8].upper()
        packet_id = f"LBK-{date_compact}-{short_uid}"

        gov_id, gov_ar, gov_en = _resolve_governorate(validated.governorate_or_city)
        violations = detect_consumer_rights_violations(validated)
        evidence_sha256, evidence_verified = compute_evidence_sha256(validated)

        geo_uri: str | None = None
        gps_line_ar = "غير مرفق (اختياري)"
        gps_line_en = "Not attached (opt-in)"
        if validated.gps_lat_lon is not None:
            lat, lon = validated.gps_lat_lon
            geo_uri = f"geo:{lat},{lon}"
            gps_line_ar = f"{lat}, {lon} ({geo_uri})"
            gps_line_en = f"{lat}, {lon} ({geo_uri})"

        loc_ar = (
            f"{validated.governorate_or_city} (محافظة {gov_ar})"
            if gov_ar and gov_ar not in validated.governorate_or_city
            else validated.governorate_or_city
        )
        loc_en = (
            f"{validated.governorate_or_city} ({gov_en} Governorate)"
            if gov_en and gov_en.lower() not in validated.governorate_or_city.lower()
            else validated.governorate_or_city
        )

        violations_ar_lines = "\n".join(
            f"  - [{v.code}] {v.title_ar}: {v.rule_ar}" for v in violations
        )
        violations_en_lines = "\n".join(
            f"  - [{v.code}] {v.title_en}: {v.rule_en}" for v in violations
        )

        receipt_ar = validated.receipt_audit_summary.strip() or "لا يوجد ملخص فاتورة آلي مرفق؛ يرجى إرفاق صورة الفاتورة وقائمة الأسعار عند الإرسال."
        receipt_en = validated.receipt_audit_summary.strip() or "No OCR receipt audit attached; please attach photos of the bill and posted price list when sending."

        evidence_list_str = (
            ", ".join(validated.evidence_files) if validated.evidence_files else "None attached yet"
        )
        evidence_status_ar = (
            "موثّقة مبدئياً (مرفق فاتورة/دليل)"
            if evidence_verified
            else "بانتظار إرفاق صورة الفاتورة أو قائمة الأسعار لمنع الشكاوى الكيدية"
        )
        evidence_status_en = (
            "Evidence Attached (Receipt/Photo Hash Verified)"
            if evidence_verified
            else "Pending Receipt/Menu Photo Attachment (Required for Public Quality Ledger)"
        )

        arabic_packet = (
            f"شكوى سياحية رسمية – مركز «لبيك» للشكاوى ودعم الزوار ({LABBAIK_SHORT_CODE})\n"
            f"إلى السادة في وزارة السياحة السورية / مديرية حماية المستهلك ({CONSUMER_PROTECTION_HOTLINE}) المحترمين،\n"
            f"رقم المرجع: {packet_id}\n"
            f"التاريخ والوقت (UTC): {created_at}\n"
            f"اسم المنشأة / الجهة المشكو منها: {validated.venue_name}\n"
            f"المحافظة / المدينة: {loc_ar}\n"
            f"الإحداثيات الجغرافية: {gps_line_ar}\n"
            f"نوع المخالفة: {validated.issue_type}\n"
            f"فرض ضيافة أو مواد غير مطلوبة: {'نعم' if validated.unrequested_items_charged else 'لا'}\n"
            f"تفاصيل الواقعة:\n  {validated.description}\n"
            f"تدقيق الفاتورة / الأسعار:\n  {receipt_ar}\n"
            f"المخالفات التنظيمية المرصودة:\n{violations_ar_lines}\n"
            f"حالة توثيق الدليل: {evidence_status_ar}\n"
            f"بصمة الدليل الرقمية (SHA-256): {evidence_sha256}\n"
            f"نرجو التفضل باتخاذ الإجراءات القانونية اللازمة وفق الأنظمة النافذة. مع خالص الشكر والتقدير."
        )

        english_packet = (
            f"OFFICIAL TOURISM COMPLAINT – LABBAIK VISITOR SUPPORT CENTER ({LABBAIK_SHORT_CODE})\n"
            f"To: Syrian Ministry of Tourism (Labbaik) & Consumer Protection Directorate ({CONSUMER_PROTECTION_HOTLINE})\n"
            f"Reference ID: {packet_id}\n"
            f"Timestamp (UTC): {created_at}\n"
            f"Establishment / Venue Name: {validated.venue_name}\n"
            f"Governorate / City: {loc_en}\n"
            f"GPS Coordinates: {gps_line_en}\n"
            f"Issue Category: {validated.issue_type}\n"
            f"Unrequested Hospitality/Items Billed: {'Yes' if validated.unrequested_items_charged else 'No'}\n"
            f"Incident Description:\n  {validated.description}\n"
            f"Receipt / Price Audit Summary:\n  {receipt_en}\n"
            f"Detected Consumer-Rights Violations:\n{violations_en_lines}\n"
            f"Evidence Files: {evidence_list_str}\n"
            f"Evidence Status: {evidence_status_en}\n"
            f"Evidence SHA-256: {evidence_sha256}\n"
            f"Kindly review and take appropriate regulatory action under Syrian tourism and consumer protection rules."
        )

        bilingual_packet_text = f"{arabic_packet}\n\n{'=' * 72}\n\n{english_packet}"

        # Concise WhatsApp message pre-formatted for 1-tap Labbaik (+963 934 137 137) submission
        wa_violation_titles = " | ".join(v.title_ar for v in violations)
        whatsapp_text = (
            f"شكوى سياحية رسمية (مركز لبيك {LABBAIK_SHORT_CODE})\n"
            f"المرجع: {packet_id}\n"
            f"المنشأة: {validated.venue_name} - {loc_ar}\n"
            f"المخالفة: {wa_violation_titles}\n"
            f"التفاصيل: {validated.description}\n"
            + (f"الفاتورة: {validated.receipt_audit_summary}\n" if validated.receipt_audit_summary.strip() else "")
            + (f"الموقع: {geo_uri}\n" if geo_uri else "")
            + "---\n"
            + f"Official Tourism Complaint ({packet_id})\n"
            + f"Venue: {validated.venue_name} ({loc_en})\n"
            + f"Issue: {validated.issue_type} | Unrequested items billed: {'Yes' if validated.unrequested_items_charged else 'No'}\n"
            + f"Evidence SHA-256: {evidence_sha256[:16]}..."
        )
        encoded_wa_text = urllib.parse.quote(whatsapp_text, safe="")
        whatsapp_url = f"https://wa.me/{LABBAIK_WHATSAPP_E164_DIGITS}?text={encoded_wa_text}"

        email_subject = urllib.parse.quote(
            f"[Labbaik {packet_id}] شكوى سياحية رسمية / Official Complaint - {validated.venue_name} ({loc_en})",
            safe="",
        )
        email_body = urllib.parse.quote(bilingual_packet_text, safe="")
        email_cc = urllib.parse.quote(LABBAIK_ALT_EMAIL, safe="")
        mailto_url = f"mailto:{LABBAIK_EMAIL}?cc={email_cc}&subject={email_subject}&body={email_body}"

        needs_119 = any(CONSUMER_PROTECTION_HOTLINE in v.authority_channel for v in violations)
        official_channels = {
            "labbaik_short_code": LABBAIK_SHORT_CODE,
            "labbaik_whatsapp": LABBAIK_WHATSAPP_DISPLAY,
            "labbaik_email": LABBAIK_EMAIL,
            "labbaik_alt_email": LABBAIK_ALT_EMAIL,
            "ministry_switchboard": MINISTRY_SWITCHBOARD,
            "consumer_protection_hotline": CONSUMER_PROTECTION_HOTLINE,
            "recommend_cc_consumer_protection_119": needs_119,
        }

        anti_abuse_ar = (
            "حمايةً للمنشآت المحلية من الشكاوى الكيدية، لا يظهر أي تنبيه عام في سجل الجودة إلا بعد توثيق صورة الفاتورة أو الحجز ومراجعة المشرف مع حق الرد للمنشأة."
        )
        anti_abuse_en = (
            "To protect honest local venues from weaponized fake reviews, public quality-ledger warnings require verified receipt/booking evidence, moderation, and venue right-of-reply."
        )

        return ComplaintPacket(
            packet_id=packet_id,
            created_at_utc=created_at,
            venue_name=validated.venue_name,
            governorate_or_city=validated.governorate_or_city,
            normalized_governorate_id=gov_id,
            normalized_governorate_ar=gov_ar,
            normalized_governorate_en=gov_en,
            issue_type=validated.issue_type,
            description=validated.description,
            receipt_audit_summary=validated.receipt_audit_summary,
            unrequested_items_charged=validated.unrequested_items_charged,
            gps_lat_lon=validated.gps_lat_lon,
            geo_uri=geo_uri,
            evidence_files=validated.evidence_files,
            evidence_sha256=evidence_sha256,
            evidence_verified=evidence_verified,
            public_ledger_eligible=False,  # Requires moderator review + venue right-of-reply even after evidence_verified
            anti_abuse_notice_ar=anti_abuse_ar,
            anti_abuse_notice_en=anti_abuse_en,
            violations=violations,
            official_channels=official_channels,
            arabic_packet=arabic_packet,
            english_packet=english_packet,
            bilingual_packet_text=bilingual_packet_text,
            whatsapp_url=whatsapp_url,
            mailto_url=mailto_url,
            outbox_status=None,
        )

    def submit_or_queue(
        self,
        complaint: ComplaintInput | dict[str, Any],
        queue_offline: bool = True,
    ) -> tuple[ComplaintPacket, OutboxRecord | None]:
        """Build a bilingual Labbaik complaint packet and optionally persist it in the SQLite outbox."""
        packet = self.build_packet(complaint)
        record: OutboxRecord | None = None
        if queue_offline:
            record = self.store.enqueue(packet.model_dump())
            packet.outbox_status = record.status
        return packet, record

    def mark_dispatched(
        self,
        packet_id: str,
        channel: str = "whatsapp_wa_me",
    ) -> OutboxRecord:
        """Mark an offline-queued complaint as DISPATCHED once sent."""
        return self.store.mark_dispatched(packet_id=packet_id, channel=channel)

    def list_queued(self, limit: int = 100) -> list[OutboxRecord]:
        """Return all pending QUEUED_OFFLINE complaints."""
        return self.store.list_pending(limit=limit)

    def get_record(self, packet_id: str) -> OutboxRecord | None:
        """Fetch an outbox record by packet_id."""
        return self.store.get(packet_id)
