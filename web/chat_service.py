"""Offline-first AI Guide chat & voice service for the Syria Tourism PWA.

Core Principle: "Engines decide; LLMs parse intent and narrate."
- By default runs 100% on CPU using SQLite FTS5/R-Tree RAG (`retrieve_rag_sources`)
  with deterministic fact composition — ZERO `mlx` imports during tests or CPU deployments.
- A model writes answers only with `SYRIA_PWA_MODEL_WRITES_ANSWERS=1` (or `model_writes_answers=True`):
  through `LLAMA_SERVER_URL`, or with `SYRIA_PWA_ENABLE_LLM=1` through the fine-tuned Gemma-3 adapter
  from `deploy/chat_offline.py` tiers (`12b` or `4b-gemma3`).
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional

from core.context_compiler import (
    EvidencePack,
    also_in_line,
    compile_evidence_pack,
    render_deterministic_answer,
    render_sources_prompt,
    visit_note_lines,
)
from core.governorates import governorate_name
from core.nlu import shareable_question
from core.retrieval.language import read_message
from core.safety import add_advisories
from search_geo.query_engine import DEFAULT_DB_PATH, SyriaOfflineSearchDB, retrieve_rag_sources

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_SYSTEM_PROMPT = ROOT_DIR / "deploy" / "system_prompt.txt"
DEFAULT_AUDIO_SAMPLES_DIR = ROOT_DIR / "audio" / "samples"

_CATEGORY_REFUSAL_BUG_RE = re.compile(
    r"(?:مطعم|مقهى|كافيه|فندق)\s+اسمه\s*[«\"']?\s*(?:شاورما|فلافل|كبة|كباب|مشاوي|سمك|فطور|قهوة|حلويات)",
    re.IGNORECASE,
)

DIALECT_LABELS: Dict[str, str] = {
    "msa": "العربية الفصحى (MSA)",
    "damascene": "شامي / دمشقي",
    "aleppine": "حلبي",
    "coastal": "ساحلي (اللاذقية/طرطوس)",
    "central": "حمصي/حموي",
    "southern": "حوراني/جنوبي",
    "eastern": "شرقي/فراتي",
    "en": "English",
}

_DIALECT_GREETINGS: Dict[str, str] = {
    "msa": "إليك المعلومات الموثّقة:",
    "damascene": "تكرم عينك، هي المعلومات الموثّقة:",
    "aleppine": "يا خيو، هي المعلومات الموثّقة:",
    "coastal": "أهلاً فيك، هي المعلومات الموثّقة:",
    "central": "يا هلا، هي المعلومات الموثّقة:",
    "southern": "حياك الله، هي المعلومات الموثّقة:",
    "eastern": "يا هلا بالغالي، هي المعلومات الموثّقة:",
    "en": "Here is what is verified in the offline Syria registry:",
}

_META_TAG_RE = re.compile(r"</?sources[^>]*>|\[[^\]]{1,40}\]", re.IGNORECASE)
_COMPLAINT_KEYWORDS = ("شكوى", "لبيك", "فاتورة", "غلاء", "استغلال", "مخالفة", "complaint", "labbaik", "receipt", "overcharge")
_DINING_KEYWORDS = ("مطعم", "مطاعم", "مقهى", "مقاهي", "كافيه", "فطور", "غداء", "عشاء", "restaurant", "restaurants", "cafe", "dining")


def _strip_meta_citations(text: str) -> str:
    """Ensure no raw <sources> or internal ID tags leak into user-facing prose."""
    return re.sub(r"\s{2,}", " ", _META_TAG_RE.sub("", text)).strip()


class SyriaChatService:
    """Lazy LLM + deterministic offline RAG chat service."""

    def __init__(
        self,
        db_path: Path | str = DEFAULT_DB_PATH,
        system_prompt_path: Path | str = DEFAULT_SYSTEM_PROMPT,
        enable_llm: Optional[bool] = None,
        tier: str = "4b-gemma3",
        llama_server_url: Optional[str] = None,
        model_writes_answers: Optional[bool] = None,
    ) -> None:
        self.db_path = Path(db_path)
        self.system_prompt_path = Path(system_prompt_path)
        self.tier = os.getenv("SYRIA_PWA_LLM_TIER", tier)
        self.llama_server_url = (
            llama_server_url
            if llama_server_url is not None
            else os.getenv("LLAMA_SERVER_URL", "")
        ).strip().rstrip("/")
        if enable_llm is None:
            self.enable_llm = os.getenv("SYRIA_PWA_ENABLE_LLM", "0") == "1"
        else:
            self.enable_llm = enable_llm
        # Off by default: with the right records in hand, the 4B model still added claims they do not support
        self.model_writes_answers = (
            os.getenv("SYRIA_PWA_MODEL_WRITES_ANSWERS", "0") == "1" if model_writes_answers is None else model_writes_answers
        )
        self._model = None
        self._tokenizer = None
        self._llm_error: Optional[str] = None

    def _generate_with_llama_server(self, message: str, dialect: str, rag_context: str) -> str:
        """Call a cross-platform GGUF `llama-server` (OpenAI-compatible `/v1/chat/completions`)."""
        sys_prompt = (
            self.system_prompt_path.read_text(encoding="utf-8").strip()
            if self.system_prompt_path.exists()
            else "You are an offline Syria tourism assistant."
        )
        dialect_note = f"\nRespond naturally in: {DIALECT_LABELS.get(dialect, dialect)}."
        user_content = f"{rag_context}\n\n{message}" if rag_context else message
        payload = json.dumps(
            {
                "messages": [
                    {"role": "system", "content": sys_prompt + dialect_note},
                    {"role": "user", "content": user_content},
                ],
                "temperature": 0.15,
                "top_p": 0.85,
                "max_tokens": 200,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.llama_server_url}/v1/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        return _strip_meta_citations(str(content))

    def _ensure_llm(self) -> bool:
        """Lazily load MLX Gemma-3 only when explicitly enabled."""
        if not self.enable_llm:
            return False
        if self._model is not None and self._tokenizer is not None:
            return True
        if self._llm_error is not None:
            return False
        try:
            from deploy.chat_offline import TIERS
            from mlx_lm import load  # Lazy import: never loaded in CPU/test mode

            model_path, adapter_path = TIERS.get(self.tier, TIERS["4b-gemma3"])
            if adapter_path and not (ROOT_DIR / adapter_path).exists():
                adapter_path = None
            self._model, self._tokenizer = load(model_path, adapter_path=adapter_path)
            return True
        except Exception as exc:  # pragma: no cover - GPU/runtime specific
            self._llm_error = str(exc)
            return False

    def _retrieve_structured(
        self,
        message: str,
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        top_k: int = 4,
    ) -> tuple[str, List[Dict[str, Any]]]:
        raw_ctx = ""
        hits: List[Dict[str, Any]] = []
        if not self.db_path.exists():
            return raw_ctx, hits

        try:
            raw_ctx = retrieve_rag_sources(
                message,
                db_path=self.db_path,
                lat=lat,
                lon=lon,
                top_k=top_k,
            ) or ""
        except Exception:
            raw_ctx = ""

        try:
            with SyriaOfflineSearchDB(self.db_path) as db:
                if lat is not None and lon is not None and len(message.strip()) < 4:
                    hits = db.search_nearby(lat=lat, lon=lon, radius_km=25.0, limit=top_k)
                else:
                    hits = db.search_places(query=message, limit=top_k)
        except Exception:
            hits = []

        return raw_ctx, hits

    def _compose_deterministic_reply(
        self,
        message: str,
        dialect: str,
        rag_context: str,
        hits: List[Dict[str, Any]],
    ) -> str:
        msg_lower = message.lower()
        is_en = dialect == "en"
        intro = _DIALECT_GREETINGS.get(dialect, _DIALECT_GREETINGS["msa"])

        # Priority 1: Labbaik complaint / bill overcharge guidance
        if any(k in msg_lower for k in _COMPLAINT_KEYWORDS):
            if is_en:
                return (
                    "For official tourism or restaurant bill complaints in Syria, contact **Labbaik** "
                    "on **011137**, WhatsApp **+963934137137**, or email **137@mots.gov.sy**. "
                    "Keep a photo of your receipt. You can also draft and queue the complaint offline "
                    "in the **Labbaik & Audit** tab (nothing is submitted automatically without your confirmation)."
                )
            return (
                f"{intro} لتقديم شكوى رسمية بخصوص مطعم أو فاتورة أو خدمة سياحية، الرقم الرسمي المعتمد "
                "لمركز **لبيك** هو **011137**، وواتساب **+963934137137**، والبريد **137@mots.gov.sy**. "
                "احتفظ بصورة الفاتورة، ويمكنك تجهيز مسودة الشكوى وحفظها دون إنترنت في تبويب **لبيك وتدقيق الفواتير** "
                "(لا يتم الإرسال التلقائي بدون تأكيدك)."
            )

        # Priority 1.5: Restaurant / dining queries — avoid dumping non-dining landmarks
        if any(k in msg_lower for k in _DINING_KEYWORDS):
            dining_hits = [
                h for h in hits
                if any(tag in str(h.get("category", "")).lower() for tag in ("food", "restaurant", "cafe", "dining", "sweet"))
            ]
            if is_en:
                lines = [
                    "The offline Syria pack does not yet include a verified live ranking of restaurants for that city (avoiding unverified recommendations). "
                    "For live restaurant listings, check **syrian.zone/mishwar**."
                ]
                for h in dining_hits[:3]:
                    lines.append(f"• {h.get('name_en')} ({h.get('governorate_en')}): {h.get('summary_en') or ''}")
                return _strip_meta_citations("\n".join(lines))
            lines = [
                "لا تتوفر حالياً في القاعدة المحلية دون إنترنت قائمة موثّقة ومحدّثة بأسماء المطاعم لهذه المدينة (لتجنب اقتراح معلومات غير متحقّق منها). "
                "يمكنك استعراض دليل المطاعم والمقاهي الحي عبر منصة **مشوار — المساحة السورية (syrian.zone/mishwar)**."
            ]
            if dining_hits:
                lines.append("ومن أبرز المأكولات المحلية الموثّقة في القاعدة:")
                for h in dining_hits[:3]:
                    lines.append(f"• {h.get('name_ar')} — {h.get('governorate_ar')}: {h.get('summary_ar') or ''}")
            return _strip_meta_citations("\n".join(lines))

        # Priority 2: Direct SQLite matches
        if hits:
            lines = [intro]
            for h in hits[:3]:
                name = h.get("name_en") if is_en else h.get("name_ar")
                gov = h.get("governorate_en") if is_en else h.get("governorate_ar")
                summary = (h.get("summary_en") if is_en else h.get("summary_ar")) or ""
                status = h.get("unesco_status", "none")
                badge = ""
                if status == "inscribed":
                    yr = h.get("unesco_year") or ""
                    badge = f" (UNESCO Inscribed {yr})" if is_en else f" (يونسكو: مسجل رسمياً {yr})"
                elif status == "tentative":
                    badge = " (UNESCO Tentative List)" if is_en else " (يونسكو: قائمة مؤقتة غير مسجّل نهائياً)"
                lines.append(f"• {name} — {gov}{badge}: {summary}")
            return _strip_meta_citations("\n".join(lines))

        # Priority 3: Cleaned RAG context snippets
        if rag_context:
            clean = _strip_meta_citations(rag_context)
            snippets = [ln.strip() for ln in clean.splitlines() if ln.strip()][:4]
            if snippets:
                return f"{intro}\n" + "\n".join(f"• {s}" for s in snippets)

        # Priority 4: Honest abstention (never fabricate landmarks/hours/phones)
        if is_en:
            return (
                "I could not find a verified record for that query in the offline Syria registry. "
                "Try searching by governorate (Damascus, Aleppo, Homs, Latakia, Tartus, Daraa) or "
                "landmark name (Umayyad Mosque, Palmyra, Bosra, Maaloula, Ugarit)."
            )
        return (
            "لم أجد سجلاً موثّقاً مطابقاً في القاعدة المحلية دون إنترنت. "
            "جرّب البحث باسم محافظة (دمشق، حلب، حمص، اللاذقية، طرطوس، درعا) أو معلم معروف "
            "(الجامع الأموي، تدمر، بصرى الشام، معلولا، أوغاريت)."
        )

    def _generate_with_llm(self, message: str, dialect: str, rag_context: str) -> str:
        from mlx_lm import generate  # pragma: no cover
        from mlx_lm.sample_utils import make_logits_processors, make_sampler  # pragma: no cover

        sys_prompt = (
            self.system_prompt_path.read_text(encoding="utf-8").strip()
            if self.system_prompt_path.exists()
            else "You are an offline Syria tourism assistant."
        )
        dialect_note = f"\nRespond naturally in: {DIALECT_LABELS.get(dialect, dialect)}."
        user_content = f"{rag_context}\n\n{message}" if rag_context else message
        prompt_txt = self._tokenizer.apply_chat_template(
            [
                {"role": "system", "content": sys_prompt + dialect_note},
                {"role": "user", "content": user_content},
            ],
            tokenize=False,
            add_generation_prompt=True,
        )
        sampler = make_sampler(temp=0.15, top_p=0.85, top_k=20)
        processors = make_logits_processors(repetition_penalty=1.08, repetition_context_size=64)
        out = generate(
            self._model,
            self._tokenizer,
            prompt=prompt_txt,
            max_tokens=420,
            sampler=sampler,
            logits_processors=processors,
            verbose=False,
        )
        return _strip_meta_citations(str(out))

    def _post_verify_llm_output(self, text: str, pack: EvidencePack, dialect: str) -> str:
        """Deterministic output firewall protecting against known 4B failure modes."""
        cleaned = _strip_meta_citations(text)
        # Catch category-as-named-venue hallucination (e.g. "مطعم اسمه «شاورما»")
        if pack.crag_verdict == "CATEGORY_DISTRICT_FALLBACK" and _CATEGORY_REFUSAL_BUG_RE.search(cleaned):
            return render_deterministic_answer(pack, dialect=dialect)
        # Enforce medical non-clinical disclaimer when intent is medical_wellness
        if pack.query_frame.primary_intent == "medical_wellness" and "تشخيص" not in cleaned and "medical advice" not in cleaned.lower():
            return render_deterministic_answer(pack, dialect=dialect)
        # Closed places, other places with the same name and area warnings are added by code, so they never depend on
        # what the model wrote
        is_en = dialect == "en"
        notes = [visit_note_lines(pack, is_en=is_en), also_in_line(pack, is_en=is_en, written_by_model=cleaned)]
        return add_advisories("\n".join(filter(None, [cleaned, *notes])), pack.area_advisories, is_en=is_en)

    def reply(
        self,
        message: str,
        dialect: str = "damascene",
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        top_k: int = 4,
        context_governorate: Optional[str] = None,
        debug: bool = False,
    ) -> Dict[str, Any]:
        import time as _time
        t0 = _time.perf_counter()
        norm_dialect = dialect if dialect in DIALECT_LABELS else "msa"
        # Upstream Phase A–C pipeline: Ingress -> NLU -> Multi-table Retrieval -> CRAG -> EvidencePack
        turn, frame = read_message(message, db_path=self.db_path, dialect_hint=norm_dialect, lat=lat, lon=lon)
        if context_governorate and context_governorate not in ("nationwide", "national", "Syria") and frame.primary_intent != "out_of_scope":
            frame.context_governorate = context_governorate.strip().lower().replace("-", "_").replace(" ", "_")
            frame.governorate_ids = frame.governorate_ids or [frame.context_governorate]
        pack = compile_evidence_pack(turn, frame, db_path=self.db_path, limit=max(top_k, 6))
        # An English question gets an English answer, also when nobody changed the menu. Emergency texts come in both languages
        in_english = frame.answer_in_english and pack.crag_verdict != "SAFETY_OVERRIDE"
        effective_dialect = "en" if in_english else norm_dialect if norm_dialect in DIALECT_LABELS else turn.dialect

        # Hard upstream verdicts never invoke the LLM (zero hallucination, instant latency)
        bypass_llm_verdicts = {
            "OUT_OF_SCOPE",
            "SAFETY_OVERRIDE",
            "CLARIFICATION_NEEDED",
            "UNKNOWN_NAMED_ENTITY",
            "CATEGORY_DISTRICT_FALLBACK",
        }
        used_llm = False
        mode = "rag_deterministic"

        if not self.model_writes_answers or pack.crag_verdict in bypass_llm_verdicts or pack.fixed_text_only:
            answer = render_deterministic_answer(pack, dialect=effective_dialect)
        else:
            rag_ctx = render_sources_prompt(pack)
            user_query = turn.clean_text or message
            if self.llama_server_url:
                try:
                    raw_answer = self._generate_with_llama_server(user_query, effective_dialect, rag_ctx)
                    answer = self._post_verify_llm_output(raw_answer, pack, effective_dialect)
                    used_llm = True
                    mode = "llm_gguf_server"
                except Exception:
                    answer = render_deterministic_answer(pack, dialect=effective_dialect)
            elif self._ensure_llm():
                try:
                    raw_answer = self._generate_with_llm(user_query, effective_dialect, rag_ctx)
                    answer = self._post_verify_llm_output(raw_answer, pack, effective_dialect)
                    used_llm = True
                    mode = f"llm_{self.tier}"
                except Exception:
                    answer = render_deterministic_answer(pack, dialect=effective_dialect)
            else:
                answer = render_deterministic_answer(pack, dialect=effective_dialect)

        choices = pack.same_name_choices
        # After an answer about several places with one name, the conversation is not yet about one of them
        undecided = bool(choices) and len(pack.shown_governorates) > 1 or not {"regions", "sights_of_syria"}.isdisjoint(frame.hard_constraints)
        undecided = undecided or "lists_markets" in frame.hard_constraints and not frame.governorate_ids  # "سعر الذهب بسوريا"
        out: Dict[str, Any] = {
            "reply": answer,
            "dialect": effective_dialect,
            "mode": mode if used_llm else "rag_deterministic",
            "crag_verdict": pack.crag_verdict,
            "intent": frame.primary_intent,
            "active_governorate": None if undecided else (
                pack.verified_records[0].governorate_id
                if pack.verified_records and pack.verified_records[0].governorate_id not in ("", "nationwide", "national")
                else (frame.governorate_ids[0] if frame.governorate_ids else None)
            ),
            "sources": pack.filtered_ui_sources[:top_k],
            "same_name_choices": [
                {"id": g, "name_ar": governorate_name(g), "name_en": governorate_name(g, is_en=True)} for g in choices
            ],
            "shareable_question": shareable_question(turn, frame),
        }
        if debug:
            out["debug_trace"] = {
                "latency_ms": round((_time.perf_counter() - t0) * 1000, 1),
                "entity_resolution_type": frame.entity_resolution_type,
                "named_entity_candidate": frame.named_entity_candidate,
                "governorate_ids": frame.governorate_ids,
                "subject_tokens": frame.subject_tokens,
                "crag_reason": pack.reason,
                "policy_directives": pack.policy_directives,
                "disclosures": pack.disclosures,
                "area_advisories": [a.id for a in pack.area_advisories],
            }
        return out

    def stream_sse(
        self,
        message: str,
        dialect: str = "damascene",
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        top_k: int = 4,
        context_governorate: Optional[str] = None,
    ) -> Generator[str, None, None]:
        result = self.reply(
            message,
            dialect=dialect,
            lat=lat,
            lon=lon,
            top_k=top_k,
            context_governorate=context_governorate,
        )
        meta = {"type": "meta", **{key: value for key, value in result.items() if key != "reply"}}
        yield f"data: {json.dumps(meta, ensure_ascii=False)}\n\n"
        # Chunk by words for smooth progressive UI rendering without extra latency
        words = result["reply"].split(" ")
        for idx, word in enumerate(words):
            piece = word if idx == len(words) - 1 else word + " "
            yield f"data: {json.dumps({'type': 'token', 'text': piece}, ensure_ascii=False)}\n\n"
        yield f"data: {json.dumps({'type': 'done'}, ensure_ascii=False)}\n\n"

    def synthesize_voice_reply(self, text: str, output_path: Path) -> Optional[Dict[str, Any]]:
        """Best-effort offline TTS synthesis (<50 KB 16 kbps Opus .ogg)."""
        try:
            from audio.tts_arabic import synthesize_arabic_speech

            res = synthesize_arabic_speech(text[:300], str(output_path))
            return {
                "path": str(res.output_path),
                "size_bytes": int(res.size_bytes),
                "filename": Path(res.output_path).name,
            }
        except Exception:
            return None

    def transcribe_audio_note(self, audio_path: Path, live_asr: bool = False) -> Dict[str, Any]:
        """Transcribe uploaded audio via SyrianWhisperASR with gazetteer correction."""
        try:
            from audio.asr_whisper import SyrianWhisperASR

            asr = SyrianWhisperASR()
            res = asr.transcribe(str(audio_path), live_asr=live_asr)
            return {
                "transcript": res.corrected_text or res.raw_text,
                "raw_text": res.raw_text,
                "corrections": getattr(res, "corrections", []),
            }
        except Exception as exc:
            return {"transcript": "", "raw_text": "", "error": str(exc)}
