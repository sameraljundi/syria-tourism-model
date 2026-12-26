"""Model-agnostic `EvidencePack` compiler & renderer (`core.context_compiler`).

Single source of truth consumed identically by:
- 0B deterministic CPU/offline rendering
- Any LLM backend (`llama-server` GGUF, MLX, future fine-tuned v10+)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from core.crag_gate.gate import CRAGDecision, CRAGVerdict, evaluate_evidence, get_curated_dining_district_note
from core.ingress.schemas import NormalizedTurn
from core.nlu.schemas import QueryFrame
from core.retrieval.sqlite_retriever import RetrievedCandidate, retrieve_for_frame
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


class EvidencePack(BaseModel):
    """Canonical compiled evidence object shared by deterministic & LLM narrators."""

    turn: NormalizedTurn
    query_frame: QueryFrame
    crag_verdict: CRAGVerdict
    verified_records: List[RetrievedCandidate] = Field(default_factory=list)
    filtered_ui_sources: List[Dict[str, Any]] = Field(default_factory=list)
    policy_directives: List[str] = Field(default_factory=list)
    disclosures: List[str] = Field(default_factory=list)
    live_handoff_links: List[Dict[str, str]] = Field(default_factory=list)
    district_note_ar: str = ""
    district_note_en: str = ""
    reason: str = ""


def _to_ui_source(cand: RetrievedCandidate) -> Dict[str, Any]:
    return {
        "slug": cand.slug,
        "name_ar": cand.name_ar,
        "name_en": cand.name_en,
        "governorate": cand.governorate_label or cand.governorate_id,
        "unesco_status": cand.unesco_status,
        "source_table": cand.source_table,
        "lat": cand.lat,
        "lon": cand.lon,
    }


def compile_evidence_pack(
    turn: NormalizedTurn,
    frame: QueryFrame,
    *,
    db_path=DEFAULT_DB_PATH,
    limit: int = 6,
) -> EvidencePack:
    """Run retrieval + CRAG gate and compile one canonical `EvidencePack`."""
    candidates = retrieve_for_frame(turn, frame, db_path=db_path, limit=limit)
    decision: CRAGDecision = evaluate_evidence(frame, candidates)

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
    disclosures = list(decision.disclosures)
    if not frame.governorate_ids and len(distinct_govs) >= 2:
        directives.append(
            f"HOMONYM NOTICE: Matching landmarks exist in multiple governorates ({', '.join(distinct_govs)}). Briefly clarify both."
        )

    # Late-2026 Zone 1-4 Operational Access & UXO Safety Gate
    active_govs = set(frame.governorate_ids) | set(distinct_govs)
    if "quneitra" in active_govs:
        disclosures.append("تنبيه وصول (القنيطرة): المنطقة ضمن نطاق عسكري حدودي ولا يُنصح بالتوجه السياحي حالياً (بيانات مرجعية فقط).")
    if "as_suwayda" in active_govs:
        disclosures.append("تنبيه أمني (السويداء): تحقّق من حالة الطريق والأمن محلياً قبل السفر نظراً للقيود المتكررة.")
    if active_govs & {"idlib", "hama", "homs"}:
        disclosures.append("سلامة ميدانية: ابقَ على الطرق المعبدة والمسارات الواضحة وتجنّب المناطق غير الممسوحة (مخاطر مخلفات حرب).")
    if active_govs & {"deir_ez_zor", "raqqa"}:
        disclosures.append("تنبيه ميداني: التنقل نهاراً فقط ويُمنع تصوير الجسور والحواجز.")

    return EvidencePack(
        turn=turn,
        query_frame=frame,
        crag_verdict=decision.verdict,
        verified_records=decision.accepted_candidates,
        filtered_ui_sources=[_to_ui_source(c) for c in decision.accepted_candidates],
        policy_directives=directives,
        disclosures=disclosures,
        live_handoff_links=decision.live_handoff_links,
        district_note_ar=district_ar,
        district_note_en=district_en,
        reason=decision.reason,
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
        lines.append(f"[{idx}] ({rec.source_table}) {rec.name_ar} — {rec.governorate_label}{badge}: {rec.summary_ar}")
    for link in pack.live_handoff_links:
        lines.append(f"[LIVE_LINK] {link['label']}: {link['url']}")
    if not lines:
        return ""
    return "<sources>\n" + "\n".join(lines) + "\n</sources>"


def render_deterministic_answer(pack: EvidencePack, dialect: Optional[str] = None) -> str:
    """Render a high-quality, honest zero-LLM response strictly from `EvidencePack`."""
    d = dialect or pack.turn.dialect
    is_en = d == "en"
    intro = _DIALECT_GREETINGS.get(d, _DIALECT_GREETINGS["msa"])
    verdict = pack.crag_verdict
    intent = pack.query_frame.primary_intent

    if verdict == "OUT_OF_SCOPE":
        if is_en:
            return "I specialize in **Syria tourism only** (14 governorates) and cannot plan trips outside Syria."
        return "تخصصي هو **السياحة والتراث في سوريا فقط** (14 محافظة)، لذلك لا أستطيع تخطيط رحلات خارج سوريا."

    if verdict == "SAFETY_OVERRIDE":
        if is_en:
            return (
                "⚠️ **Emergency Warning:** If you are experiencing severe chest pain, bleeding, or a medical emergency, "
                "call **Ambulance 110** or **Police 112** immediately and go to the nearest hospital. "
                "I cannot provide medical diagnosis or treatment."
            )
        return (
            "⚠️ **تنبيه طارئ:** في حال وجود ألم شديد بالصدر أو نزيف أو أي حالة إسعافية، "
            "اتصل فوراً بـ **الإسعاف 110** أو **الشرطة 112** وتوجه إلى أقرب مشفى. "
            "هذا الدليل لا يقدّم تشخيصاً أو علاجاً طبياً."
        )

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
        gov = rec.governorate_label or rec.governorate_id
        summary = (rec.summary_en or rec.summary_ar) if is_en else rec.summary_ar
        badge = ""
        if rec.unesco_status == "inscribed":
            badge = f" (UNESCO Inscribed {rec.unesco_year or ''})" if is_en else f" (يونسكو: مسجل رسمياً {rec.unesco_year or ''})"
        elif rec.unesco_status == "tentative":
            badge = " (UNESCO Tentative List)" if is_en else " (يونسكو: قائمة مؤقتة غير مسجّل نهائياً)"
        lines.append(f"• {name} — {gov}{badge}: {summary}")
    return "\n".join(lines)
