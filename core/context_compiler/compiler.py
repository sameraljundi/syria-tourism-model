"""Model-agnostic `EvidencePack` compiler & renderer (`core.context_compiler`).

Single source of truth consumed identically by:
- 0B deterministic CPU/offline rendering
- Any LLM backend (`llama-server` GGUF, MLX, future fine-tuned v10+)
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from core.context_compiler.traveler_text import safety_note, site_danger_note, traveler_text, visit_note
from core.crag_gate.gate import CRAGDecision, CRAGVerdict, evaluate_evidence, get_curated_dining_district_note
from core.ingress.schemas import NormalizedTurn
from core.nlu.schemas import QueryFrame
from core.retrieval.sqlite_retriever import RetrievedCandidate, match_tokens, retrieve_for_frame
from core.safety import EMERGENCY_NUMBERS, AreaAdvisory, add_advisories, advisories_for, emergency_reply
from search_geo.query_engine import DEFAULT_DB_PATH

_DIALECT_GREETINGS: Dict[str, str] = {
    "msa": "إليك المعلومات الموثّقة:",
    "damascene": "تكرم عينك، هي المعلومات الموثّقة:",
    "aleppine": "يا خيو، هي المعلومات الموثّقة:",
    "coastal": "أهلاً فيك، هي المعلومات الموثّقة:",
    "central": "يا هلا، هي المعلومات الموثّقة:",
    "southern": "حياك الله، هي المعلومات الموثّقة:",
    "eastern": "يا هلا بالغالي، هي المعلومات الموثّقة:",
    "en": "Here is what is verified in the offline Syria registry:",
    "fr": "Voici les informations vérifiées :",
    "tr": "Doğrulanmış bilgiler:",
}


_ARABIC_LETTER_RE = re.compile(r"[\u0621-\u064a]")


class EvidencePack(BaseModel):
    """Canonical compiled evidence object shared by deterministic & LLM narrators."""

    turn: NormalizedTurn
    query_frame: QueryFrame
    crag_verdict: CRAGVerdict
    verified_records: List[RetrievedCandidate] = Field(default_factory=list)
    filtered_ui_sources: List[Dict[str, Any]] = Field(default_factory=list)
    policy_directives: List[str] = Field(default_factory=list)
    disclosures: List[str] = Field(default_factory=list)
    area_advisories: List[AreaAdvisory] = Field(default_factory=list)
    live_handoff_links: List[Dict[str, str]] = Field(default_factory=list)
    district_note_ar: str = ""
    district_note_en: str = ""
    reason: str = ""
    # True when the reply must be the built-in text, because a model would only distort it
    fixed_text_only: bool = False


def _to_ui_source(cand: RetrievedCandidate) -> Dict[str, Any]:
    return {
        "slug": cand.slug,
        "name_ar": cand.name_ar,
        "name_en": cand.name_en,
        "governorate": cand.governorate_label,
        "governorate_ar": cand.governorate_label_ar,
        "unesco_status": cand.unesco_status,
        "source_table": cand.source_table,
        "lat": cand.lat,
        "lon": cand.lon,
    }


def _only_names_a_place(words: List[str], frame: QueryFrame, records: List[RetrievedCandidate]) -> bool:
    """True when the traveler's words are just the name of a place that was found ("خان الوزير", "qal3et 7alab")."""
    if any(len(match_tokens(" ".join([r.name_ar, r.name_en, *r.other_names]), words)) == len(words) for r in records):
        return True
    words = [w for w in words if w not in ("el", "al", "il")]
    return bool(records) and any(len(words) <= len(name.split()) for name in frame.canonical_names)


def compile_evidence_pack(
    turn: NormalizedTurn,
    frame: QueryFrame,
    *,
    db_path=DEFAULT_DB_PATH,
    limit: int = 6,
) -> EvidencePack:
    """Run retrieval + CRAG gate and compile one canonical `EvidencePack`."""
    asked_words = list(frame.subject_tokens)  # retrieval adds dictionary names to the frame
    candidates = retrieve_for_frame(turn, frame, db_path=db_path, limit=limit)
    decision: CRAGDecision = evaluate_evidence(frame, candidates)
    for rec in decision.accepted_candidates:
        rec.summary_ar = traveler_text(rec.summary_ar)
        rec.summary_en = traveler_text(rec.summary_en)

    district_ar = ""
    district_en = ""
    if (
        decision.verdict == "CATEGORY_DISTRICT_FALLBACK"
        and frame.primary_intent in ("dining_discovery", "specialty_coffee", "evening_culture")
    ):
        district_ar = get_curated_dining_district_note(frame.governorate_ids, is_en=False)
        district_en = get_curated_dining_district_note(frame.governorate_ids, is_en=True)

    distinct_govs = list(dict.fromkeys(c.governorate_id for c in decision.accepted_candidates[:3] if c.governorate_id and c.governorate_id not in ("nationwide", "national")))
    directives = list(decision.policy_directives)
    if not frame.governorate_ids and len(distinct_govs) >= 2:
        directives.append(
            f"HOMONYM NOTICE: Matching landmarks exist in multiple governorates ({', '.join(distinct_govs)}). Briefly clarify both."
        )

    # Late-2026 Zone 1-4 access & UXO warnings: for the governorates asked about and every record shown
    advisories: List[AreaAdvisory] = []
    if frame.entity_resolution_type != "ACTION_OR_SAFETY" and decision.verdict != "CLARIFICATION_NEEDED":
        advisories = advisories_for([*frame.governorate_ids, *(c.governorate_id for c in decision.accepted_candidates)])

    # An emergency in words the rules do not know ends up here, so the numbers go with the answer
    is_word_meaning = decision.reason == "dictionary_meaning"
    if (
        not frame.topic_recognised
        and not is_word_meaning
        and not _only_names_a_place(asked_words, frame, decision.accepted_candidates)
    ):
        advisories.append(EMERGENCY_NUMBERS)

    return EvidencePack(
        turn=turn,
        query_frame=frame,
        crag_verdict=decision.verdict,
        verified_records=decision.accepted_candidates,
        filtered_ui_sources=[_to_ui_source(c) for c in decision.accepted_candidates],
        policy_directives=directives,
        disclosures=list(decision.disclosures),
        area_advisories=advisories,
        live_handoff_links=decision.live_handoff_links,
        district_note_ar=district_ar,
        district_note_en=district_en,
        reason=decision.reason,
        fixed_text_only=is_word_meaning or any(a.reference_only for a in advisories),
    )


def render_sources_prompt(pack: EvidencePack) -> str:
    """Render concise, highest-score-first `<sources>` block for LLM narration (KV-safe)."""
    lines: List[str] = []
    if pack.policy_directives:
        lines.append("RULES: " + " | ".join(pack.policy_directives))
    if pack.district_note_ar:
        lines.append(f"[مناطق الطعام الموثقة] {pack.district_note_ar}")
    for idx, rec in enumerate(pack.verified_records[:4], start=1):
        badge = ""
        if rec.unesco_status == "inscribed":
            badge = f" [UNESCO Inscribed {rec.unesco_year or ''}]"
        elif rec.unesco_status == "tentative":
            badge = " [UNESCO Tentative List]"
        note = _before_you_go(rec)
        lines.append(
            f"[{idx}] ({rec.source_table}) {rec.name_ar} — {rec.governorate_label_ar}{badge}: "
            f"{f'{note} ' if note else ''}{rec.summary_ar}"
        )
    for link in pack.live_handoff_links:
        lines.append(f"[LIVE_LINK] {link['label']}: {link['url']}")
    if not lines:
        return ""
    return "<sources>\n" + "\n".join(lines) + "\n</sources>"


def _before_you_go(rec: RetrievedCandidate, *, is_en: bool = False) -> str:
    """Closed, damaged or restricted, and the dangers of the site or walk. Empty when nothing is recorded."""
    access = visit_note(rec.access_status)[1 if is_en else 0]
    danger = safety_note(rec.safety_advisory, is_en=is_en) or site_danger_note(rec.site_advisory, is_en=is_en)
    return " ".join(x for x in (f"**{access}.**" if access else "", f"⚠️ {danger.rstrip('.')}." if danger else "") if x)


def visit_note_lines(pack: EvidencePack, *, is_en: bool = False) -> str:
    """What to know before going to the places of an answer, one per line, for text that a model wrote."""
    noted = ((rec, _before_you_go(rec, is_en=is_en)) for rec in pack.verified_records[:4])
    return "\n".join(f"• {(rec.name_en or rec.name_ar) if is_en else rec.name_ar}: {note}" for rec, note in noted if note)


def render_deterministic_answer(pack: EvidencePack, dialect: Optional[str] = None) -> str:
    """Render a high-quality, honest zero-LLM response strictly from `EvidencePack`, with its area warnings."""
    d = dialect or pack.turn.dialect
    return add_advisories(_render_answer_body(pack, d), pack.area_advisories, is_en=d == "en")


def _render_emergency(pack: EvidencePack, is_en: bool) -> str:
    """Fixed emergency text. A message in Latin letters gets English first and Arabic below it."""
    service = str(pack.query_frame.hard_constraints.get("emergency_service") or "ambulance")
    if is_en:
        return emergency_reply(service, is_en=True)
    if not _ARABIC_LETTER_RE.search(pack.turn.clean_text):
        return f"{emergency_reply(service, is_en=True)}\n\n{emergency_reply(service)}"
    return emergency_reply(service)


def _render_answer_body(pack: EvidencePack, d: str) -> str:
    is_en = d == "en"
    intro = _DIALECT_GREETINGS.get(d, _DIALECT_GREETINGS["msa"])
    verdict = pack.crag_verdict
    intent = pack.query_frame.primary_intent

    if verdict == "OUT_OF_SCOPE":
        if is_en:
            return "I specialize in **Syria tourism only** (14 governorates) and cannot plan trips outside Syria."
        return "تخصصي هو **السياحة والتراث في سوريا فقط** (14 محافظة)، لذلك لا أستطيع تخطيط رحلات خارج سوريا."

    if verdict == "SAFETY_OVERRIDE":
        return _render_emergency(pack, is_en)

    if verdict == "CLARIFICATION_NEEDED":
        if intent == "city_commute":
            return (
                "Which city and starting/ending neighborhood do you need a *servis* / bus route for?"
                if is_en
                else "بأي مدينة ومن وين لوين بدك خط السرفيس أو المواصلات؟ (مثلاً: دمشق، من البرامكة للمزة)"
            )
        return (
            "Which Syrian city or governorate are you asking about?"
            if is_en
            else "بأي محافظة أو مدينة بسوريا عم تسأل؟"
        )

    if intent == "complaints_audit":
        if is_en:
            return (
                "For official tourism or restaurant bill complaints in Syria, contact **Labbaik** "
                "on **011137**, WhatsApp **+963934137137**, or email **137@mots.gov.sy**. "
                "Keep a photo of your receipt. You can draft and queue the complaint offline in the **Labbaik & Audit** tab "
                "(nothing is submitted automatically without your confirmation)."
            )
        return (
            f"{intro} لتقديم شكوى رسمية بخصوص مطعم أو فاتورة أو خدمة سياحية، الرقم الرسمي المعتمد "
            "لمركز **لبيك** هو **011137**، وواتساب **+963934137137**، والبريد **137@mots.gov.sy**. "
            "احتفظ بصورة الفاتورة، ويمكنك تجهيز مسودة الشكوى وحفظها دون إنترنت في تبويب **لبيك وتدقيق الفواتير** "
            "(لا يتم الإرسال التلقائي بدون تأكيدك)."
        )

    if intent == "medical_wellness":
        if is_en:
            return (
                "**Disclaimer:** This guide provides logistical travel information only and does NOT provide medical advice, diagnosis, or unverified clinic recommendations.\n"
                "For medical/wellness trips in Syria, verify Ministry of Health / Medical Syndicate licensing directly, plan extra recovery days, keep original medical reports, and save emergency **Ambulance 110**."
            )
        return (
            "**إخلاء مسؤولية:** هذا الدليل يقدّم معلومات لوجستية للسفر فقط، ولا يقدّم تشخيصاً أو استشارة طبية، كما لا يعرض عيادات غير متحقّق من ترخيصها رسمياً.\n"
            "• خطّط لأيام إقامة إضافية للمتابعة بعد الإجراء، واحتفظ بالتقارير الطبية الأصلية، وتحقّق من الترخيص عبر وزارة الصحة/النقابة المختصة.\n"
            "• للطوارئ الطبية داخل سوريا: **الإسعاف 110**."
        )

    if verdict == "CATEGORY_DISTRICT_FALLBACK":
        parts: List[str] = []
        if is_en:
            if pack.district_note_en:
                parts.append(pack.district_note_en)
            parts.append(
                "No live commercial Top-5 restaurant ranking is bundled offline (avoiding unverified listings). "
                "For live listings, check **syrian.zone/mishwar**."
            )
            for rec in pack.verified_records[:3]:
                parts.append(f"• {rec.name_en or rec.name_ar} — {rec.summary_en or rec.summary_ar}")
            return "\n".join(parts)

        if pack.district_note_ar:
            parts.append(pack.district_note_ar)
        has_ranked = any(r.source_table == "evidence_rankings" for r in pack.verified_records)
        if has_ranked:
            parts.append("أبرز الخيارات الموثّقة حسب الأدلة العامة (تقييمات مرجعية غير حيّة — تحقّق من الساعات والأسعار محلياً):")
            for rec in pack.verified_records[:4]:
                parts.append(f"• {rec.summary_ar}" if rec.source_table == "evidence_rankings" else f"• {rec.name_ar}: {rec.summary_ar}")
            parts.append("وللمزيد من القوائم الحيّة: **مشوار — المساحة السورية (syrian.zone/mishwar)**.")
        else:
            parts.append(
                "لا تتوفر حالياً في القاعدة المحلية دون إنترنت قائمة تجارية حيّة ومحدّثة لأفضل 5 مطاعم أو الأسعار "
                "(لتجنب اقتراح معلومات غير متحقّق منها). يمكنك استعراض الدليل الحي عبر **مشوار — المساحة السورية (syrian.zone/mishwar)**."
            )
            if pack.verified_records:
                parts.append("ومن أبرز المأكولات أو المحطات الموثّقة:")
                for rec in pack.verified_records[:3]:
                    parts.append(f"• {rec.name_ar}: {rec.summary_ar}")
        return "\n".join(parts)

    if verdict == "UNKNOWN_NAMED_ENTITY":
        entity = pack.query_frame.named_entity_candidate
        if is_en:
            if entity:
                return f"I do not have verified information about a place named «{entity}» in the offline Syria registry. Could you share a map link or the nearest town?"
            return "I could not find a verified record for that query in the offline Syria registry. Try searching by governorate or landmark name."
        if entity:
            return f"لا أملك معلومات موثّقة عن مكان باسم «{entity}» في السجل المحلي دون إنترنت. هل لديك رابط للموقع على الخريطة أو اسم أقرب منطقة؟"
        return "لم أجد سجلاً موثّقاً مطابقاً في القاعدة المحلية دون إنترنت. جرّب البحث باسم محافظة أو معلم معروف."

    # CORRECT verdict: render verified records cleanly
    lines = [intro]
    for rec in pack.verified_records[:4]:
        name = (rec.name_en or rec.name_ar) if is_en else rec.name_ar
        gov = rec.governorate_label if is_en else rec.governorate_label_ar
        summary = (rec.summary_en or rec.summary_ar) if is_en else rec.summary_ar
        badge = ""
        if rec.unesco_status == "inscribed":
            year = f" {rec.unesco_year}" if rec.unesco_year else ""
            badge = f" (UNESCO Inscribed{year})" if is_en else f" (يونسكو: مسجل رسمياً{year})"
        elif rec.unesco_status == "tentative":
            badge = " (UNESCO Tentative List)" if is_en else " (يونسكو: قائمة مؤقتة غير مسجّل نهائياً)"
        place = "" if rec.category == "word_meaning" else f" — {gov}"
        note = _before_you_go(rec, is_en=is_en)
        lines.append(f"• {name}{place}{badge}: {f'{note} ' if note else ''}{summary}")
    return "\n".join(lines)
