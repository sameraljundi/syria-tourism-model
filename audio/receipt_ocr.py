"""Arabic Restaurant Bill & Menu Overcharge Auditor (Labbaik 011137 Workflow).

Supports `PLAN.md` Section 9.2 consumer protection workflows:
1. Parses raw or structured Arabic/bilingual restaurant bills (Eastern Arabic digits `٠-٩`,
   thousands separators, `ل.س` / `SYP` / `$`, line items, and claimed total).
2. Renders realistic Syrian Arabic paper receipt fixtures via `Pillow` (`raqm` RTL shaping)
   and exposes an extensible `OCRBackend` interface (pluggable for `Qari-OCR v0.3 VL 2B`,
   vision backends, PNG metadata/sidecars, or direct text).
3. Audits bills automatically for:
   - Arithmetic padding / line-math inflation (`claimed_total > computed_line_sum`)
   - Prohibited unrequested hospitality / forced charges (`ضيافة`, `سرفيس إجباري`,
     `مقبلات غير مطلوبة`, `خبز/مياه غير مطلوبة`, `رسوم طاولة`)
   - Menu price mismatches against `posted_menu_prices`
4. Emits a `ReceiptAuditReport` with exact SYP discrepancies, violation flags, and a
   bilingual Arabic + English complaint packet for Ministry of Tourism *Labbaik*
   (`011137` / WhatsApp `+963 934 137 137` / `137@mots.gov.sy`).
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol, runtime_checkable

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

from audio.gazetteer_hotwords import load_syria_registry, normalize_eastern_digits

PNG_RECEIPT_TEXT_KEY = "syria_receipt_text"

DEFAULT_SAMPLE_RECEIPT_TEXT = """مطعم الياسمين الدمشقي - باب توما، دمشق القديمة
فاتورة رقم: ٢٠٢٦/١٠٤٨
التاريخ: ٢٠٢٦-١٢-٢٤
----------------------------------------
كباب حلبي مشوي  ٢ × ٧٥,٠٠٠ = ١٥٠,٠٠٠ ل.س
فتة شامية بالسمن  ١ × ٤٥,٠٠٠ = ٤٥,٠٠٠ ل.س
عصير ليمون بالنعناع  ٢ × ٢٠,٠٠٠ = ٤٠,٠٠٠ ل.س
ضيافة ومقبلات غير مطلوبة: ٣٠,٠٠٠ ل.س
رسوم طاولة وسرفيس إجباري 15%: ٣٥,٠٠٠ ل.س
----------------------------------------
الإجمالي المطلوب: ٣٤٠,٠٠٠ ل.س
"""

DEFAULT_SAMPLE_POSTED_MENU: dict[str, int] = {
    "كباب حلبي مشوي": 60000,
    "فتة شامية بالسمن": 35000,
    "عصير ليمون بالنعناع": 20000,
}


@runtime_checkable
class OCRBackend(Protocol):
    """Pluggable OCR extraction interface for Syrian receipts & restaurant menus."""

    def extract_text(self, source: str | Path) -> str:
        """Return extracted UTF-8 receipt text from an image path, text file, or string."""


class TextPassthroughOCRBackend:
    """Reads receipt text directly from a UTF-8 `.txt` path or raw receipt text string."""

    def extract_text(self, source: str | Path) -> str:
        if isinstance(source, Path):
            return source.read_text(encoding="utf-8")
        candidate = Path(source)
        if "\n" not in source and len(source) < 512 and candidate.is_file():
            return candidate.read_text(encoding="utf-8")
        return str(source)


class PillowMetadataOCRBackend:
    """CPU-only OCR backend reading embedded PNG receipt metadata or `.txt` sidecar files."""

    def extract_text(self, source: str | Path) -> str:
        img_path = Path(source)
        if not img_path.is_file():
            raise FileNotFoundError(f"Receipt image not found: {img_path}")

        with Image.open(img_path) as img:
            embedded = img.info.get(PNG_RECEIPT_TEXT_KEY)
            if embedded:
                return str(embedded)

        sidecar = img_path.with_suffix(".txt")
        if sidecar.is_file():
            return sidecar.read_text(encoding="utf-8")

        raise ValueError(
            f"Image '{img_path}' has no embedded '{PNG_RECEIPT_TEXT_KEY}' metadata or sidecar "
            f"'{sidecar.name}'. Configure QariVLMOCRBackend for raw camera photos."
        )


class QariVLMOCRBackend:
    """Pluggable adapter for `Qari-OCR v0.3 VL 2B` (callable or OpenAI-compatible VLM endpoint).

    Does not load any GPU weights unless an explicit `vlm_callable` or HTTP endpoint is invoked.
    """

    DEFAULT_PROMPT = (
        "استخرج النص الكامل لفاتورة المطعم بدقة مع الكميات والأسعار والمجموع بالليرة السورية."
    )

    def __init__(
        self,
        vlm_callable: Callable[[Path, str], str] | None = None,
        *,
        endpoint_url: str | None = None,
        model_name: str = "NAMAA-Space/Qari-OCR-0.3-VL-2B-Instruct",
        prompt: str = DEFAULT_PROMPT,
    ) -> None:
        self._vlm_callable = vlm_callable
        self.endpoint_url = endpoint_url
        self.model_name = model_name
        self.prompt = prompt

    def extract_text(self, source: str | Path) -> str:
        img_path = Path(source)
        if not img_path.is_file():
            raise FileNotFoundError(f"Receipt image not found for Qari-OCR: {img_path}")

        if self._vlm_callable is not None:
            return self._vlm_callable(img_path, self.prompt)

        if self.endpoint_url:
            import base64
            import requests

            b64_img = base64.b64encode(img_path.read_bytes()).decode("ascii")
            mime = "image/png" if img_path.suffix.lower() == ".png" else "image/jpeg"
            payload = {
                "model": self.model_name,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": self.prompt},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:{mime};base64,{b64_img}"},
                            },
                        ],
                    }
                ],
                "temperature": 0.0,
            }
            resp = requests.post(self.endpoint_url, json=payload, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            return str(data["choices"][0]["message"]["content"]).strip()

        raise RuntimeError(
            "QariVLMOCRBackend requires either `vlm_callable` or `endpoint_url` to run VLM OCR."
        )


class AutoReceiptOCRBackend:
    """Smart dispatcher: handles raw text, `.txt` files, PNG fixtures, or fallback VLM OCR."""

    def __init__(self, fallback_image_backend: OCRBackend | None = None) -> None:
        self._text_backend = TextPassthroughOCRBackend()
        self._pillow_backend = PillowMetadataOCRBackend()
        self._fallback = fallback_image_backend

    def extract_text(self, source: str | Path) -> str:
        if isinstance(source, Path) or (
            isinstance(source, str) and "\n" not in source and len(source) < 512 and Path(source).is_file()
        ):
            path = Path(source)
            if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                try:
                    return self._pillow_backend.extract_text(path)
                except ValueError:
                    if self._fallback is not None:
                        return self._fallback.extract_text(path)
                    raise
            return self._text_backend.extract_text(path)
        return self._text_backend.extract_text(source)


@dataclass
class ReceiptLineItem:
    """Parsed and audited line item on a Syrian restaurant bill."""

    raw_line: str
    name: str
    quantity: float
    unit_price: float
    line_total: float
    computed_line_total: float
    line_math_overcharge: float = 0.0
    is_prohibited_charge: bool = False
    prohibited_reason: str | None = None
    posted_menu_price: float | None = None
    menu_overcharge_amount: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ParsedReceipt:
    """Intermediate structured parse of a restaurant bill before policy auditing."""

    venue_name: str
    invoice_number: str | None
    invoice_date: str | None
    currency: str
    line_items: list[ReceiptLineItem]
    claimed_total: float | None
    raw_text: str


@dataclass
class ReceiptAuditReport:
    """Complete audit report with SYP discrepancies and bilingual Labbaik complaint packet."""

    venue_name: str
    invoice_number: str | None
    invoice_date: str | None
    currency: str
    line_items: list[ReceiptLineItem]
    computed_line_sum: float
    claimed_total: float
    fair_payable_total_syp: float
    arithmetic_padding_syp: float
    prohibited_charges_syp: float
    menu_overcharge_syp: float
    total_overcharge_syp: float
    violation_flags: list[str]
    has_violations: bool
    labbaik_contact: dict[str, Any]
    evidence_summary_ar: str
    evidence_summary_en: str
    bilingual_packet: str = field(default="")

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["line_items"] = [item.to_dict() for item in self.line_items]
        return data

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)


def _normalize_arabic_for_match(text: str) -> str:
    """Normalize Arabic variants & strip diacritics/punctuation for menu & rule matching."""
    s = normalize_eastern_digits(text).lower()
    s = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", s)
    s = re.sub(r"[أإآٱ]", "ا", s)
    s = re.sub(r"ة", "ه", s)
    s = re.sub(r"ى", "ي", s)
    s = re.sub(r"ؤ", "و", s)
    s = re.sub(r"ئ", "ي", s)
    s = re.sub(r"(?:ل\.س|ليره سوريه|ليرة سورية|syp|usd|\$)", " ", s)
    s = re.sub(r"[^\w\u0621-\u064A\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _parse_money_token(token: str, currency: str = "SYP") -> float:
    """Parse an Eastern/Western numeric money string handling SYP thousands separators."""
    s = normalize_eastern_digits(token).strip()
    s = s.replace(" ", "")
    if currency == "SYP":
        # In SYP, both "45,000" and "45.000" or "1.250.000" are thousands-separated integers
        if re.fullmatch(r"\d{1,3}(?:[,.]\d{3})+", s):
            return float(re.sub(r"[,.]", "", s))
    # Standard comma thousands + dot decimals
    s = s.replace(",", "")
    return float(s)


_CURRENCY_CLEAN_RE = re.compile(
    r"(?:(?<![\u0621-\u064A])ل\.\s*س\.?(?![\u0621-\u064A])|ليرة\s+سورية|ليره\s+سوريه|\bSYP\b|\bUSD\b|\$)",
    flags=re.IGNORECASE,
)

_DIVIDER_RE = re.compile(r"^[\s\-=_*#~•.]{3,}$")

_HEADER_VENUE_RE = re.compile(
    r"^(?:مطعم|مقهى|كافيه|فندق|استراحة|منشأة|restaurant|cafe|venue)\b",
    flags=re.IGNORECASE,
)
_INVOICE_NUM_RE = re.compile(
    r"(?:فاتور[ةه]\s*رقم|رقم\s*الفاتور[ةه]|invoice\s*(?:no\.?|#)?)\s*[:：\-]?\s*([A-Za-z0-9/\-]+)",
    flags=re.IGNORECASE,
)
_DATE_RE = re.compile(
    r"(?:التاريخ|تاريخ|date)\s*[:：\-]?\s*([0-9]{2,4}[/\-][0-9]{1,2}[/\-][0-9]{1,4})",
    flags=re.IGNORECASE,
)
_SUBTOTAL_RE = re.compile(
    r"^(?:المجموع\s+الفرعي|مجموع\s+فرعي|subtotal)\b",
    flags=re.IGNORECASE,
)
_FINAL_TOTAL_RE = re.compile(
    r"^(?:الإجمالي|الاجمالي|المجموع\s+الكلي|المجموع\s+النهائي|المجموع|الصافي(?:\s+للدفع)?|"
    r"المبلغ\s+المطلوب|إجمالي\s+الفاتورة|اجمالي\s+الفاتوره|grand\s+total|total\s+due|total)\b",
    flags=re.IGNORECASE,
)
_IGNORE_FOOTER_RE = re.compile(
    r"^(?:شكر[اً]?\s+لزيارتكم|اهلا\s+وسهلا|أهلاً\s+وسهلاً|مركز\s+لبيك|thank\s+you|tel\b|هاتف\b|واتساب\b)",
    flags=re.IGNORECASE,
)

_MONEY_NUM_PATTERN = r"\d{1,3}(?:[,.]\d{3})+|\d+(?:\.\d+)?"


def _detect_currency(norm_text: str) -> str:
    if re.search(r"\bUSD\b|\$", norm_text, flags=re.IGNORECASE) and not re.search(
        r"ل\.?\s*س|\bSYP\b|ليرة", norm_text, flags=re.IGNORECASE
    ):
        return "USD"
    return "SYP"


def _clean_item_name(raw_name: str) -> str:
    name = _CURRENCY_CLEAN_RE.sub(" ", raw_name)
    name = re.sub(r"^(?:عدد|بند|صنف)\s*", "", name.strip())
    name = re.sub(r"[\s:：|\-–—×xX*@=]+$", "", name)
    name = re.sub(r"^[\s:：|\-–—•*]+", "", name)
    return re.sub(r"\s+", " ", name).strip()


def _parse_line_item(line: str, currency: str) -> ReceiptLineItem | None:
    """Parse a single bill item line into `(name, quantity, unit_price, line_total)`."""
    norm_line = normalize_eastern_digits(line).strip()
    # Strip percentage expressions like "15%" from numeric extraction while keeping them in name
    line_no_pct = re.sub(r"\d+(?:\.\d+)?\s*%", lambda m: m.group(0).replace("%", " بالمئة "), norm_line)
    # Wait: remove digits attached to percentage from money scanning so "15%" is never parsed as price!
    scan_line = re.sub(r"\b\d+(?:\.\d+)?\s*%", " ", norm_line)
    scan_line_clean = _CURRENCY_CLEAN_RE.sub(" ", scan_line)

    # Pattern 1: "<name> <qty> × <unit> = <total>" (or x / * / @)
    m_explicit = re.search(
        rf"^(?P<name>.+?)\s+(?:عدد\s*)?(?P<qty>\d+(?:\.\d+)?)\s*[×xX*]\s*"
        rf"(?P<unit>{_MONEY_NUM_PATTERN})\s*(?:=|:|\s+)\s*(?P<total>{_MONEY_NUM_PATTERN})\s*$",
        scan_line_clean.strip(),
    )
    if m_explicit:
        qty = float(m_explicit.group("qty"))
        unit = _parse_money_token(m_explicit.group("unit"), currency)
        total = _parse_money_token(m_explicit.group("total"), currency)
        # Keep percentage label in item name if original line had one
        raw_name_prefix = norm_line[: m_explicit.start("qty")]
        name = _clean_item_name(raw_name_prefix) or _clean_item_name(m_explicit.group("name"))
        comp = round(qty * unit, 2)
        return ReceiptLineItem(
            raw_line=line.strip(),
            name=name,
            quantity=qty,
            unit_price=unit,
            line_total=total,
            computed_line_total=comp,
        )

    # Pattern 2: "<qty> × <name> @ <unit> = <total>" (leading quantity)
    m_lead_qty = re.search(
        rf"^(?P<qty>\d+(?:\.\d+)?)\s*[×xX*]\s*(?P<name>.+?)\s*(?:@|:|\s+)\s*"
        rf"(?P<unit>{_MONEY_NUM_PATTERN})(?:\s*(?:=|\s+)\s*(?P<total>{_MONEY_NUM_PATTERN}))?\s*$",
        scan_line_clean.strip(),
    )
    if m_lead_qty:
        qty = float(m_lead_qty.group("qty"))
        unit = _parse_money_token(m_lead_qty.group("unit"), currency)
        comp = round(qty * unit, 2)
        total = (
            _parse_money_token(m_lead_qty.group("total"), currency)
            if m_lead_qty.group("total")
            else comp
        )
        name = _clean_item_name(m_lead_qty.group("name"))
        return ReceiptLineItem(
            raw_line=line.strip(),
            name=name,
            quantity=qty,
            unit_price=unit,
            line_total=total,
            computed_line_total=comp,
        )

    # Pattern 3: "<name> <qty> × <unit>" (without explicit `= total`)
    m_qty_unit = re.search(
        rf"^(?P<name>.+?)\s+(?:عدد\s*)?(?P<qty>\d+(?:\.\d+)?)\s*[×xX*]\s*(?P<unit>{_MONEY_NUM_PATTERN})\s*$",
        scan_line_clean.strip(),
    )
    if m_qty_unit:
        qty = float(m_qty_unit.group("qty"))
        unit = _parse_money_token(m_qty_unit.group("unit"), currency)
        comp = round(qty * unit, 2)
        name = _clean_item_name(m_qty_unit.group("name"))
        return ReceiptLineItem(
            raw_line=line.strip(),
            name=name,
            quantity=qty,
            unit_price=unit,
            line_total=comp,
            computed_line_total=comp,
        )

    # Pattern 4: Pipe/column separated "<name> | <qty> | <unit> | <total>"
    if "|" in scan_line_clean:
        cols = [c.strip() for c in scan_line_clean.split("|") if c.strip()]
        if len(cols) >= 4 and re.fullmatch(r"\d+(?:\.\d+)?", cols[1]):
            try:
                qty = float(cols[1])
                unit = _parse_money_token(cols[2], currency)
                total = _parse_money_token(cols[3], currency)
                return ReceiptLineItem(
                    raw_line=line.strip(),
                    name=_clean_item_name(cols[0]),
                    quantity=qty,
                    unit_price=unit,
                    line_total=total,
                    computed_line_total=round(qty * unit, 2),
                )
            except ValueError:
                pass

    # Pattern 5: Single price item "<name> [:|-] <total>"
    m_single = re.search(
        rf"^(?P<name>[^\d]*?.*?)\s*[:：\-–—]?\s*(?P<total>{_MONEY_NUM_PATTERN})\s*$",
        scan_line_clean.strip(),
    )
    if m_single:
        total = _parse_money_token(m_single.group("total"), currency)
        # Reconstruct name from original normalized line before the trailing amount
        idx = norm_line.rfind(m_single.group("total"))
        raw_name = norm_line[:idx] if idx > 0 else m_single.group("name")
        name = _clean_item_name(raw_name)
        if name and any(ch.isalpha() for ch in name):
            return ReceiptLineItem(
                raw_line=line.strip(),
                name=name,
                quantity=1.0,
                unit_price=total,
                line_total=total,
                computed_line_total=total,
            )

    return None


def parse_receipt_text(receipt_text: str) -> ParsedReceipt:
    """Parse raw or structured Arabic/bilingual restaurant receipt text."""
    norm_full = normalize_eastern_digits(receipt_text)
    currency = _detect_currency(norm_full)

    venue_name: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None
    claimed_total: float | None = None
    subtotal_fallback: float | None = None
    items: list[ReceiptLineItem] = []

    for raw_line in receipt_text.splitlines():
        stripped = raw_line.strip()
        if not stripped or _DIVIDER_RE.match(stripped):
            continue

        norm_line = normalize_eastern_digits(stripped)
        if _IGNORE_FOOTER_RE.search(norm_line):
            continue

        m_inv = _INVOICE_NUM_RE.search(norm_line)
        if m_inv and len(norm_line) < 60:
            invoice_number = m_inv.group(1).strip()
            continue

        m_date = _DATE_RE.search(norm_line)
        if m_date and len(norm_line) < 60:
            invoice_date = m_date.group(1).strip()
            continue

        if _SUBTOTAL_RE.search(norm_line):
            nums = re.findall(_MONEY_NUM_PATTERN, _CURRENCY_CLEAN_RE.sub(" ", norm_line))
            if nums:
                subtotal_fallback = _parse_money_token(nums[-1], currency)
            continue

        if _FINAL_TOTAL_RE.search(norm_line):
            nums = re.findall(_MONEY_NUM_PATTERN, _CURRENCY_CLEAN_RE.sub(" ", norm_line))
            if nums:
                claimed_total = _parse_money_token(nums[-1], currency)
                continue

        if venue_name is None and _HEADER_VENUE_RE.search(norm_line):
            # Only treat as header if it does not end in a money amount
            cleaned_header = _CURRENCY_CLEAN_RE.sub(" ", norm_line).strip()
            if not re.search(rf"(?:[:=]\s*)?(?:{_MONEY_NUM_PATTERN})\s*$", cleaned_header):
                venue_name = stripped
                continue

        parsed_item = _parse_line_item(stripped, currency=currency)
        if parsed_item is not None:
            items.append(parsed_item)
        elif venue_name is None and not items and any(ch.isalpha() for ch in stripped):
            venue_name = stripped

    if claimed_total is None and subtotal_fallback is not None:
        claimed_total = subtotal_fallback

    return ParsedReceipt(
        venue_name=venue_name or "منشأة سياحية غير محددة الاسم",
        invoice_number=invoice_number,
        invoice_date=invoice_date,
        currency=currency,
        line_items=items,
        claimed_total=claimed_total,
        raw_text=receipt_text,
    )


# Prohibited Syrian restaurant charges per Ministry of Tourism / Consumer Protection rules
_PROHIBITED_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(r"\bضياف[هة]\b|hospitality\s+fee", re.IGNORECASE),
        "PROHIBITED_HOSPITALITY_CHARGE",
        "احتساب بدل ضيافة (ممنوع احتساب الضيافة على الزبون)",
    ),
    (
        re.compile(
            r"سرفيس\s+اجباري|خدمه\s+اجباريه|خدمة\s+إجبارية|forced\s+service|mandatory\s+service",
            re.IGNORECASE,
        ),
        "PROHIBITED_FORCED_SERVICE_CHARGE",
        "فرض رسوم سرفيس/خدمة إجبارية غير قانونية",
    ),
    (
        re.compile(
            r"مقبلات\s+غير\s+مطلوبه|سرفيس\s+مقبلات|غير\s+مطلوب[هة]?|بدون\s+طلب|لم\s+تطلب|unrequested",
            re.IGNORECASE,
        ),
        "PROHIBITED_UNREQUESTED_ITEMS",
        "إدراج مقبلات أو مواد خبز/مياه لم يطلبها الزبون",
    ),
    (
        re.compile(
            r"(?:خبز|مياه|ماء).*(?:اجباري|ضيافه|سرفيس)",
            re.IGNORECASE,
        ),
        "PROHIBITED_UNREQUESTED_ITEMS",
        "احتساب خبز أو مياه إجبارية دون طلب الزبون",
    ),
    (
        re.compile(
            r"رسوم\s+طاوله|رسم\s+طاوله|حجز\s+طاوله|كوفرت|couvert|table\s+fee|cover\s+charge",
            re.IGNORECASE,
        ),
        "PROHIBITED_TABLE_COVER_FEE",
        "فرض رسوم طاولة / كوفرت غير مسموح بها",
    ),
)


def _match_prohibited_charge(item_name: str) -> tuple[bool, list[str], str | None]:
    norm = _normalize_arabic_for_match(item_name)
    matched_codes: list[str] = []
    reasons: list[str] = []
    for pattern, code, reason_ar in _PROHIBITED_PATTERNS:
        if pattern.search(norm):
            if code not in matched_codes:
                matched_codes.append(code)
            reasons.append(reason_ar)
    if not matched_codes:
        return False, [], None
    return True, matched_codes, "؛ ".join(reasons)


def _lookup_posted_menu_price(
    item_name: str,
    normalized_menu: list[tuple[str, float]],
) -> float | None:
    norm_item = _normalize_arabic_for_match(item_name)
    if not norm_item:
        return None

    # 1. Exact normalized match
    for norm_key, price in normalized_menu:
        if norm_item == norm_key:
            return price

    # 2. Longest token-aligned substring match
    best_price: float | None = None
    best_len = 0
    item_padded = f" {norm_item} "
    for norm_key, price in normalized_menu:
        if not norm_key:
            continue
        key_padded = f" {norm_key} "
        if key_padded in item_padded or item_padded in key_padded:
            if len(norm_key) > best_len:
                best_len = len(norm_key)
                best_price = price
    return best_price


def _fmt_amount(amount: float, currency: str) -> str:
    if currency == "SYP" or float(amount).is_integer():
        return f"{int(round(amount)):,} {currency}"
    return f"{amount:,.2f} {currency}"


def _fmt_amount_ar(amount: float, currency: str) -> str:
    unit = "ل.س" if currency == "SYP" else currency
    if currency == "SYP" or float(amount).is_integer():
        return f"{int(round(amount)):,} {unit}"
    return f"{amount:,.2f} {unit}"


def _build_bilingual_labbaik_summaries(
    *,
    venue_name: str,
    invoice_number: str | None,
    invoice_date: str | None,
    currency: str,
    line_items: list[ReceiptLineItem],
    computed_line_sum: float,
    claimed_total: float,
    fair_payable_total_syp: float,
    arithmetic_padding_syp: float,
    prohibited_charges_syp: float,
    menu_overcharge_syp: float,
    total_overcharge_syp: float,
    violation_flags: list[str],
    labbaik_contact: dict[str, Any],
) -> tuple[str, str, str]:
    short_code = labbaik_contact.get("short_code", "011137")
    whatsapp = labbaik_contact.get("whatsapp", "+963 934 137 137")
    email = labbaik_contact.get("email", "137@mots.gov.sy")

    if not violation_flags:
        ar = (
            f"تقرير تدقيق فاتورة ({venue_name}): لا توجد مخالفات سعرية أو حسابية مرصودة. "
            f"الإجمالي المطابق: {_fmt_amount_ar(claimed_total, currency)}. "
            f"للاستفسار أو الشكاوى السياحية: مركز لبيك {short_code} / واتساب {whatsapp}."
        )
        en = (
            f"Receipt Audit ({venue_name}): No arithmetic, menu-price, or prohibited-fee "
            f"violations detected. Verified total: {_fmt_amount(claimed_total, currency)}. "
            f"Official support: Ministry of Tourism Labbaik ({short_code} / WhatsApp {whatsapp})."
        )
        return ar, en, f"{ar}\n\n---\n\n{en}"

    inv_meta_ar = []
    inv_meta_en = []
    if invoice_number:
        inv_meta_ar.append(f"رقم الفاتورة: {invoice_number}")
        inv_meta_en.append(f"Invoice #: {invoice_number}")
    if invoice_date:
        inv_meta_ar.append(f"التاريخ: {invoice_date}")
        inv_meta_en.append(f"Date: {invoice_date}")

    bullets_ar: list[str] = []
    bullets_en: list[str] = []

    if arithmetic_padding_syp > 0:
        bullets_ar.append(
            f"- تضخيم/خطأ حسابي في الجمع: فُرض مبلغ إضافي قدره {_fmt_amount_ar(arithmetic_padding_syp, currency)} "
            f"(المجموع الفعلي للبنود {_fmt_amount_ar(computed_line_sum, currency)} مقابل المطالب به {_fmt_amount_ar(claimed_total, currency)})."
        )
        bullets_en.append(
            f"- Arithmetic Padding / Addition Overcharge: +{_fmt_amount(arithmetic_padding_syp, currency)} "
            f"(sum of billed items is {_fmt_amount(computed_line_sum, currency)} vs. claimed total {_fmt_amount(claimed_total, currency)})."
        )

    if prohibited_charges_syp > 0:
        prohibited_items = [it for it in line_items if it.is_prohibited_charge]
        names_ar = "، ".join(
            f"«{it.name}» ({_fmt_amount_ar(it.line_total, currency)})" for it in prohibited_items
        )
        bullets_ar.append(
            f"- بنود غير مطلوبة أو رسوم إجبارية ممنوعة بمجموع {_fmt_amount_ar(prohibited_charges_syp, currency)}: {names_ar}."
        )
        bullets_en.append(
            f"- Prohibited Unrequested Hospitality / Forced Fees totaling {_fmt_amount(prohibited_charges_syp, currency)}: "
            + ", ".join(f"'{it.name}' ({_fmt_amount(it.line_total, currency)})" for it in prohibited_items)
            + "."
        )

    if menu_overcharge_syp > 0:
        mismatched = [it for it in line_items if it.menu_overcharge_amount > 0]
        details_ar = "، ".join(
            f"«{it.name}» (فُوتر بسعر {_fmt_amount_ar(it.unit_price, currency)} بدل السعر المعلن "
            f"{_fmt_amount_ar(it.posted_menu_price or 0.0, currency)} × {int(it.quantity) if it.quantity.is_integer() else it.quantity})"
            for it in mismatched
        )
        details_en = ", ".join(
            f"'{it.name}' (billed {_fmt_amount(it.unit_price, currency)} vs. posted menu "
            f"{_fmt_amount(it.posted_menu_price or 0.0, currency)} x {int(it.quantity) if it.quantity.is_integer() else it.quantity})"
            for it in mismatched
        )
        bullets_ar.append(
            f"- مخالفة قائمة الأسعار المعلنة بمجموع {_fmt_amount_ar(menu_overcharge_syp, currency)}: {details_ar}."
        )
        bullets_en.append(
            f"- Posted Menu Price Mismatch totaling {_fmt_amount(menu_overcharge_syp, currency)}: {details_en}."
        )

    meta_line_ar = f" ({' | '.join(inv_meta_ar)})" if inv_meta_ar else ""
    meta_line_en = f" ({' | '.join(inv_meta_en)})" if inv_meta_en else ""

    ar = (
        f"شكوى رسمية إلى مركز «لبيك» – وزارة السياحة السورية ({short_code} | واتساب {whatsapp} | {email})\n"
        f"المنشأة: {venue_name}{meta_line_ar}\n"
        f"المبلغ المطالب به في الفاتورة: {_fmt_amount_ar(claimed_total, currency)}\n"
        f"المبلغ المستحق الفعلي حسب الأنظمة والأسعار المعلنة: {_fmt_amount_ar(fair_payable_total_syp, currency)}\n"
        f"إجمالي الزيادة غير القانونية: {_fmt_amount_ar(total_overcharge_syp, currency)}\n"
        f"تفاصيل المخالفات المرصودة:\n"
        + "\n".join(bullets_ar)
        + "\nيرجى اتخاذ الإجراء القانوني اللازم؛ مرفق صورة الفاتورة وقائمة الأسعار."
    )

    en = (
        f"Official Tourist Complaint — Syrian Ministry of Tourism 'Labbaik' Center "
        f"(Short-code: {short_code} | WhatsApp: {whatsapp} | Email: {email})\n"
        f"Venue: {venue_name}{meta_line_en}\n"
        f"Claimed Bill Total: {_fmt_amount(claimed_total, currency)}\n"
        f"Fair Payable Total (Verified Items @ Posted Menu): {_fmt_amount(fair_payable_total_syp, currency)}\n"
        f"Total Overcharge Discrepancy: {_fmt_amount(total_overcharge_syp, currency)}\n"
        f"Detected Violations ({', '.join(violation_flags)}):\n"
        + "\n".join(bullets_en)
        + "\nAttached: Itemized receipt photo and posted price verification."
    )

    packet = f"{ar}\n\n========================================\n\n{en}"
    return ar, en, packet


def audit_receipt(
    receipt_source: str | Path,
    *,
    posted_menu_prices: Mapping[str, float | int] | None = None,
    ocr_backend: OCRBackend | None = None,
    registry_path: str | Path | None = None,
) -> ReceiptAuditReport:
    """Extract & audit a Syrian restaurant bill from raw text, `.txt`, or receipt image."""
    backend = ocr_backend or AutoReceiptOCRBackend()
    extracted_text = backend.extract_text(receipt_source)
    parsed = parse_receipt_text(extracted_text)

    normalized_menu: list[tuple[str, float]] = []
    if posted_menu_prices:
        for menu_item, price in posted_menu_prices.items():
            normalized_menu.append((_normalize_arabic_for_match(menu_item), float(price)))

    violation_flags: list[str] = []

    def _add_flag(flag: str) -> None:
        if flag not in violation_flags:
            violation_flags.append(flag)

    line_math_inflation_total = 0.0
    prohibited_charges_syp = 0.0
    menu_overcharge_syp = 0.0
    fair_payable_total_syp = 0.0

    for item in parsed.line_items:
        # 1. Check line-level multiplication inflation (e.g., 2 x 40,000 printed as 90,000)
        if item.line_total > item.computed_line_total + 1e-2:
            item.line_math_overcharge = round(item.line_total - item.computed_line_total, 2)
            line_math_inflation_total += item.line_math_overcharge
            _add_flag("ARITHMETIC_PADDING")

        # 2. Check prohibited hospitality / forced service / unrequested items
        is_prohibited, codes, reason_ar = _match_prohibited_charge(item.name)
        if is_prohibited:
            item.is_prohibited_charge = True
            item.prohibited_reason = reason_ar
            # Count the non-inflated portion as prohibited charge if line_math_overcharge already took inflation
            effective_prohibited_cost = round(item.line_total - item.line_math_overcharge, 2)
            prohibited_charges_syp += effective_prohibited_cost
            _add_flag("PROHIBITED_HOSPITALITY_CHARGE")
            for c in codes:
                _add_flag(c)
            continue

        # 3. Check posted menu price mismatch on legitimate items
        fair_unit_price = item.unit_price
        if normalized_menu:
            posted_price = _lookup_posted_menu_price(item.name, normalized_menu)
            if posted_price is not None:
                item.posted_menu_price = posted_price
                if item.unit_price > posted_price + 1e-2:
                    item.menu_overcharge_amount = round(
                        (item.unit_price - posted_price) * item.quantity, 2
                    )
                    menu_overcharge_syp += item.menu_overcharge_amount
                    fair_unit_price = posted_price
                    _add_flag("MENU_PRICE_MISMATCH")

        fair_payable_total_syp += round(fair_unit_price * item.quantity, 2)

    computed_line_sum = round(sum(it.line_total for it in parsed.line_items), 2)
    claimed_total = (
        round(parsed.claimed_total, 2)
        if parsed.claimed_total is not None
        else computed_line_sum
    )

    total_level_padding = max(0.0, round(claimed_total - computed_line_sum, 2))
    if total_level_padding > 1e-2:
        _add_flag("ARITHMETIC_PADDING")

    arithmetic_padding_syp = round(total_level_padding + line_math_inflation_total, 2)
    prohibited_charges_syp = round(prohibited_charges_syp, 2)
    menu_overcharge_syp = round(menu_overcharge_syp, 2)
    fair_payable_total_syp = round(fair_payable_total_syp, 2)

    total_overcharge_syp = round(
        arithmetic_padding_syp + prohibited_charges_syp + menu_overcharge_syp, 2
    )

    registry = load_syria_registry(registry_path)
    labbaik_contact = dict(
        registry.get("verified_official_contacts", {}).get(
            "tourism_complaints_labbaik",
            {
                "short_code": "011137",
                "whatsapp": "+963 934 137 137",
                "email": "137@mots.gov.sy",
                "ministry_phone": "+963 11 2270001",
            },
        )
    )

    summary_ar, summary_en, bilingual_packet = _build_bilingual_labbaik_summaries(
        venue_name=parsed.venue_name,
        invoice_number=parsed.invoice_number,
        invoice_date=parsed.invoice_date,
        currency=parsed.currency,
        line_items=parsed.line_items,
        computed_line_sum=computed_line_sum,
        claimed_total=claimed_total,
        fair_payable_total_syp=fair_payable_total_syp,
        arithmetic_padding_syp=arithmetic_padding_syp,
        prohibited_charges_syp=prohibited_charges_syp,
        menu_overcharge_syp=menu_overcharge_syp,
        total_overcharge_syp=total_overcharge_syp,
        violation_flags=violation_flags,
        labbaik_contact=labbaik_contact,
    )

    return ReceiptAuditReport(
        venue_name=parsed.venue_name,
        invoice_number=parsed.invoice_number,
        invoice_date=parsed.invoice_date,
        currency=parsed.currency,
        line_items=parsed.line_items,
        computed_line_sum=computed_line_sum,
        claimed_total=claimed_total,
        fair_payable_total_syp=fair_payable_total_syp,
        arithmetic_padding_syp=arithmetic_padding_syp,
        prohibited_charges_syp=prohibited_charges_syp,
        menu_overcharge_syp=menu_overcharge_syp,
        total_overcharge_syp=total_overcharge_syp,
        violation_flags=violation_flags,
        has_violations=bool(violation_flags),
        labbaik_contact=labbaik_contact,
        evidence_summary_ar=summary_ar,
        evidence_summary_en=summary_en,
        bilingual_packet=bilingual_packet,
    )


_ARABIC_FONT_CANDIDATES: tuple[str, ...] = (
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/System/Library/Fonts/SFArabic.ttf",
    "/System/Library/Fonts/ArialHB.ttc",
    "/System/Library/Fonts/GeezaPro.ttc",
    "/System/Library/Fonts/Supplemental/Damascus.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)


def _load_arabic_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in _ARABIC_FONT_CANDIDATES:
        if Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def render_sample_syrian_receipt_image(
    out_path: str | Path,
    *,
    receipt_text: str = DEFAULT_SAMPLE_RECEIPT_TEXT,
    width: int = 760,
) -> Path:
    """Render a realistic Arabic paper restaurant receipt PNG using `Pillow`."""
    dst = Path(out_path)
    dst.parent.mkdir(parents=True, exist_ok=True)

    lines = [ln.strip() for ln in receipt_text.strip().splitlines() if ln.strip()]
    line_height = 44
    pad_top = 48
    pad_bottom = 56
    pad_x = 44
    height = pad_top + pad_bottom + (len(lines) + 2) * line_height

    # Warm thermal-receipt paper background with subtle border
    img = Image.new("RGB", (width, height), color=(252, 249, 242))
    draw = ImageDraw.Draw(img)
    draw.rectangle(
        [(12, 12), (width - 13, height - 13)],
        outline=(195, 184, 166),
        width=2,
    )

    title_font = _load_arabic_font(26)
    body_font = _load_arabic_font(21)
    total_font = _load_arabic_font(25)
    footer_font = _load_arabic_font(17)

    y = pad_top
    for idx, line in enumerate(lines):
        if _DIVIDER_RE.match(line):
            mid_y = y + line_height // 2
            draw.line(
                [(pad_x, mid_y), (width - pad_x, mid_y)],
                fill=(165, 155, 140),
                width=2,
            )
            y += line_height
            continue

        is_title = idx == 0
        is_total = bool(_FINAL_TOTAL_RE.search(normalize_eastern_digits(line)))

        if is_title:
            font = title_font
            color = (24, 52, 74)
        elif is_total:
            font = total_font
            color = (165, 28, 28)
            draw.rectangle(
                [(pad_x - 10, y - 4), (width - pad_x + 10, y + line_height - 4)],
                fill=(248, 232, 228),
                outline=(214, 154, 148),
                width=1,
            )
        else:
            font = body_font
            color = (34, 34, 34)

        try:
            bbox = draw.textbbox((0, 0), line, font=font, direction="rtl", language="ar")
            text_w = bbox[2] - bbox[0]
            x = (width - text_w) // 2 if is_title else (width - pad_x - text_w)
            draw.text((max(pad_x, x), y), line, fill=color, font=font, direction="rtl", language="ar")
        except (KeyError, OSError, ValueError):
            # Fallback if Pillow build lacks libraqm RTL direction kwargs
            bbox = draw.textbbox((0, 0), line, font=font)
            text_w = bbox[2] - bbox[0]
            x = (width - text_w) // 2 if is_title else max(pad_x, width - pad_x - text_w)
            draw.text((x, y), line, fill=color, font=font)

        y += line_height

    footer_note = "شكاوى وزارة السياحة السورية - مركز لبيك: 011137 | WhatsApp +963 934 137 137"
    try:
        fb = draw.textbbox((0, 0), footer_note, font=footer_font, direction="rtl", language="ar")
        fx = max(pad_x, (width - (fb[2] - fb[0])) // 2)
        draw.text((fx, y + 12), footer_note, fill=(95, 90, 82), font=footer_font, direction="rtl", language="ar")
    except (KeyError, OSError, ValueError):
        draw.text((pad_x, y + 12), footer_note, fill=(95, 90, 82), font=footer_font)

    png_info = PngImagePlugin.PngInfo()
    png_info.add_text(PNG_RECEIPT_TEXT_KEY, receipt_text)
    img.save(dst, format="PNG", pnginfo=png_info)
    return dst
