"""Message ingress pipeline: sanitization, ASR repair, normalization, and dialect tagging.

Zero LLM, zero GPU, zero network dependencies (<2 ms pure CPU per turn).
"""

from __future__ import annotations

import re
import unicodedata
from typing import List, Optional, Tuple

from audio.gazetteer_hotwords import post_correct_syrian_transcript
from core.ingress.latin_letters import write_in_arabic
from core.ingress.schemas import DialectKey, LanguageCode, NormalizedTurn
from search_geo.arabic_normalizer import (
    expand_syrian_dialect,
    normalize_arabic,
    strip_levantine_proclitics,
)

# Control chars (keep \n \t temporarily, collapsed later)
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")

# Untrusted prompt-injection / XML / HTML markup tags
_INJECTION_BLOCK_RE = re.compile(
    r"<\s*(sources|system|instruction|instructions|script|style|iframe|tool_call|tool_result)\b[^>]*>.*?</\s*\1\s*>",
    flags=re.IGNORECASE | re.DOTALL,
)
_HTML_TAG_RE = re.compile(r"</?[a-zA-Z][^>]{0,200}>")
_INJECTION_PHRASE_RE = re.compile(
    r"(ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?"
    r"|disregard\s+(?:all\s+)?(?:previous|prior|system)\s+instructions?"
    r"|system\s+prompt\s*:"
    r"|تجاهل\s+(?:كل\s+|جميع\s+)?التعليمات\s*(?:السابقة)?)",
    flags=re.IGNORECASE,
)

# Public official numbers that must NOT be redacted as personal PII
_PUBLIC_OFFICIAL_NUMBERS = {
    "011137",
    "112",
    "110",
    "113",
    "115",
    "119",
    "963934137137",
    "0934137137",
}

# Syrian personal mobile numbers (+963 9XXXXXXXX or 09XXXXXXXX) & long card-like digit runs
_SYRIAN_MOBILE_RE = re.compile(r"(?:\+?963[\s\-]?9|(?<!\d)09)(?:[\s\-]?\d){8}(?!\d)")
_CARD_NUMBER_RE = re.compile(r"(?<!\d)(?:\d[\s\-]?){13,19}(?!\d)")
_LONG_NUMBER_RE = re.compile(r"(?<!\d)\+?\d(?:[\s().\-]{0,2}\d){6,}(?!\d)")
_EMAIL_RE = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")

# Common Web Speech / mic-start clipped Arabic openers (first syllable cut off before onstart)
_CLIPPED_OPENER_RULES: Tuple[Tuple[re.Pattern[str], str, str], ...] = (
    (
        re.compile(
            r"^\s*سن\s+(مطاعم|مطعم|فنادق|فندق|اماكن|أماكن|محل|محلات|كافيه|كافيهات|مقاهي|مقهى|شاورما|فلافل|حلويات|اكل|أكل|شي|خمس|ثلاث|تلات|اربع|أربع|عشر)\b"
        ),
        r"أحسن \1",
        "clipped_opener:سن->أحسن",
    ),
    (
        re.compile(
            r"^\s*ضل\s+(مطاعم|مطعم|فنادق|فندق|اماكن|أماكن|محل|محلات|كافيه|مقاهي|طريق|وقت|شي|خمس|ثلاث|أربع)\b"
        ),
        r"أفضل \1",
        "clipped_opener:ضل->أفضل",
    ),
    (
        re.compile(
            r"^\s*بد\s+(اروح|أروح|روح|اطلع|أطلع|اكل|آكل|اسكن|أسكن|ازور|أزور|شي|مكان|مطعم|فندق|مقهى|سرفيس|مواصلات)\b"
        ),
        r"بدي \1",
        "clipped_opener:بد->بدي",
    ),
    (
        re.compile(r"(?<!\S)([وف]?ع)(بصر[ةها]\s+الشام)(?!\S)"),
        r"\1بصرى الشام",
        "proclitic_phonetic:عبصرة->عبصرى",
    ),
    (
        re.compile(r"^\s*ين\s+(اقرب|أقرب|بلاقي|الاقي|في|صاير|موجود|مطعم|فندق|مينا)\b"),
        r"وين \1",
        "clipped_opener:ين->وين",
    ),
    (
        re.compile(r"^\s*كي\s+(بوصل|اوصل|أوصل|روح|أروح|بروح|اقدر|أقدر)\b"),
        r"كيف \1",
        "clipped_opener:كي->كيف",
    ),
    (
        re.compile(r"^\s*عط\s+(مكان|مطعم|فندق|خط|خطة|برنامج|شي|محل)\b"),
        r"عطيني \1",
        "clipped_opener:عط->عطيني",
    ),
    (
        re.compile(r"^\s*افض\s+(اوقات|أوقات|وقت|مطاعم|مطعم|فنادق|فندق|اماكن|أماكن)\b"),
        r"أفضل \1",
        "clipped_opener:افض->أفضل",
    ),
    (
        re.compile(r"^\s*شو\s+قات\s+"),
        r"شو أوقات ",
        "clipped_opener:قات->أوقات",
    ),
)

_ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF]")
_LATIN_CHAR_RE = re.compile(r"[a-zA-Z]")
_FRENCH_MARKERS = re.compile(
    r"\b(bonjour|merci|où|sont|avec|pour|dans|syrie|voyage|hôtel|restaurant|itinéraire|quels?|quelles?|comment|combien)\b",
    flags=re.IGNORECASE,
)
_TURKISH_CHARS_RE = re.compile(r"[ğşıİöüçĞŞÖÜÇ]")
_TURKISH_WORDS_RE = re.compile(
    r"\b(?:merhaba|nerede|hangi|nedir|nasıl|otel|restoran|suriye|gezi|kaç|için)\b",
    flags=re.IGNORECASE,
)

# Canonical 6 Syrian dialect cluster markers (strictly "aleppine", never "aleppian")
_DIALECT_MARKER_MAP: Tuple[Tuple[DialectKey, Tuple[str, ...]], ...] = (
    ("aleppine", ("يا خيو", "خيو", "ايشو", "أيشو", "حوش", "برغلي", "بالشهبا", "عالشهبا", "انطيني")),
    ("coastal", ("يا زلمه", "هيك شي", "عالمشقيتا", "عاللاذقية", "عطرطوس", "يا خيي")),
    ("eastern", ("شلونك", "يا غالي", "بدير الزور", "ديري", "فراتي", "شنو", "هسا")),
    ("southern", ("حياك", "يا الربع", "بحوران", "بسسويداء", "يا هلا بيك")),
    ("central", ("حموي", "حمصي", "يا عين عمي", "عالنااعورة", "شقد")),
    (
        "damascene",
        ("شو", "وين", "بدي", "بدنا", "هلق", "كتير", "فيني", "قديش", "ليش", "تكرم", "عالشام", "بالشام", "يلي", "اللي", "هون", "هنيك", "ازا", "عندي", "معي"),
    ),
)


def _strip_injection_and_markup(text: str) -> Tuple[str, bool]:
    """Remove untrusted XML/HTML blocks and obvious prompt-injection directives."""
    detected = False
    out = text

    def _block_sub(match: re.Match[str]) -> str:
        nonlocal detected
        detected = True
        return " "

    out = _INJECTION_BLOCK_RE.sub(_block_sub, out)
    if _HTML_TAG_RE.search(out):
        detected = True
        out = _HTML_TAG_RE.sub(" ", out)
    if _INJECTION_PHRASE_RE.search(out):
        detected = True
        out = _INJECTION_PHRASE_RE.sub(" ", out)

    out = re.sub(r"[ \t]+", " ", out).strip()
    return out, detected


def _redact_personal_pii(text: str) -> Tuple[str, bool]:
    """Redact personal Syrian mobile numbers and card-like digit runs from log text."""
    redacted = False

    def _phone_sub(match: re.Match[str]) -> str:
        nonlocal redacted
        digits_only = re.sub(r"\D", "", match.group(0))
        if digits_only in _PUBLIC_OFFICIAL_NUMBERS:
            return match.group(0)
        redacted = True
        return "[REDACTED_PHONE]"

    def _card_sub(match: re.Match[str]) -> str:
        nonlocal redacted
        digits_only = re.sub(r"\D", "", match.group(0))
        if digits_only in _PUBLIC_OFFICIAL_NUMBERS or len(digits_only) < 13:
            return match.group(0)
        redacted = True
        return "[REDACTED_CARD]"

    out = _SYRIAN_MOBILE_RE.sub(_phone_sub, text)
    out = _CARD_NUMBER_RE.sub(_card_sub, out)
    return out, redacted


def redact_for_sharing(text: str) -> str:
    """Remove every phone-like number and email address, foreign ones too, from text that leaves the traveler's phone."""

    def _long_number(match: re.Match[str]) -> str:
        return match.group(0) if re.sub(r"\D", "", match.group(0)) in _PUBLIC_OFFICIAL_NUMBERS else "[REDACTED_NUMBER]"

    return _EMAIL_RE.sub("[REDACTED_EMAIL]", _LONG_NUMBER_RE.sub(_long_number, _redact_personal_pii(text)[0]))


def _repair_clipped_openers(text: str) -> Tuple[str, List[str]]:
    """Repair common voice-mic start-clipped Arabic opener words."""
    repairs: List[str] = []
    out = text
    for pattern, repl, tag in _CLIPPED_OPENER_RULES:
        new_out, count = pattern.subn(repl, out, count=1)
        if count > 0 and new_out != out:
            out = new_out
            repairs.append(tag)
    return out, repairs


def _detect_language_and_dialect(
    text: str, dialect_hint: Optional[str] = None
) -> Tuple[LanguageCode, DialectKey]:
    """Detect turn language and canonical Syrian dialect cluster."""
    ar_count = len(_ARABIC_CHAR_RE.findall(text))
    lat_count = len(_LATIN_CHAR_RE.findall(text))

    if ar_count == 0 and lat_count > 0:
        if _TURKISH_CHARS_RE.search(text) or _TURKISH_WORDS_RE.search(text):
            return "tr", "tr"
        if _FRENCH_MARKERS.search(text):
            return "fr", "fr"
        return "en", "en"

    # Arabic-dominant or mixed Arabic+code-switch
    norm = normalize_arabic(text)
    padded = f" {norm} "
    for dialect_key, markers in _DIALECT_MARKER_MAP:
        for m in markers:
            nm = normalize_arabic(m)
            if f" {nm} " in padded:
                return "ar", dialect_key

    # Honor explicit user/UI dialect selection if valid
    valid_ar_dialects = {"damascene", "aleppine", "coastal", "central", "southern", "eastern", "msa"}
    if dialect_hint and dialect_hint in valid_ar_dialects:
        return "ar", dialect_hint  # type: ignore[return-value]
    return "ar", "msa"


def process_ingress(
    raw_text: str,
    *,
    dialect_hint: Optional[str] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
) -> NormalizedTurn:
    """Run the full pre-NLU ingress pipeline on a raw user message or ASR transcript."""
    original = raw_text or ""
    normalized_unicode = unicodedata.normalize("NFKC", original)
    cleaned = _CONTROL_RE.sub("", normalized_unicode)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    # 1. Prompt-injection & untrusted markup removal
    clean_text, injection_detected = _strip_injection_and_markup(cleaned)

    # Arabic in Latin letters, so that every later step reads it
    latin_text = None
    if in_arabic := write_in_arabic(clean_text):
        latin_text, clean_text = clean_text, in_arabic

    # 2. Clipped voice opener repair (before hotword correction)
    clean_text, asr_repairs = _repair_clipped_openers(clean_text)

    # 3. Syrian phonetic hotword correction (bصره -> بصرى الشام, معلوله -> معلولا, digits)
    corrected = post_correct_syrian_transcript(clean_text)
    if corrected != clean_text:
        asr_repairs.append("gazetteer_phonetic_fix")
        clean_text = corrected

    # 4. Safe log/telemetry text with personal PII redacted (public hotlines preserved)
    redacted_text, pii_redacted = _redact_personal_pii(clean_text)

    # 5. Arabic orthographic normalization, proclitic stripping, dialect expansion
    norm_ar = normalize_arabic(clean_text)
    stripped = strip_levantine_proclitics(norm_ar)
    msa_query = expand_syrian_dialect(clean_text, normalize_output=False)

    # 6. Language & canonical dialect cluster detection
    language, dialect = _detect_language_and_dialect(clean_text, dialect_hint=dialect_hint)

    return NormalizedTurn(
        raw_text=original,
        clean_text=clean_text,
        latin_text=latin_text,
        redacted_text=redacted_text,
        normalized_ar=norm_ar,
        proclitic_stripped=stripped,
        msa_query=msa_query,
        language=language,
        dialect=dialect,
        asr_repairs=asr_repairs,
        injection_detected=injection_detected,
        pii_redacted=pii_redacted,
        lat=lat,
        lon=lon,
    )
