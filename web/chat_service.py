"""Offline-first AI Guide chat & voice service for the Syria Tourism PWA.

Core Principle: "Engines decide; LLMs parse intent and narrate."
- By default runs 100% on CPU using SQLite FTS5/R-Tree RAG (`retrieve_rag_sources`)
  with deterministic fact composition — ZERO `mlx` imports during tests or CPU deployments.
- When `SYRIA_PWA_ENABLE_LLM=1` (or `enable_llm=True`), lazily loads the fine-tuned
  Gemma-3 adapter from `deploy/chat_offline.py` tiers (`12b` or `4b-gemma3`).
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional

from search_geo.query_engine import DEFAULT_DB_PATH, SyriaOfflineSearchDB, retrieve_rag_sources

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_SYSTEM_PROMPT = ROOT_DIR / "deploy" / "system_prompt.txt"
DEFAULT_AUDIO_SAMPLES_DIR = ROOT_DIR / "audio" / "samples"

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
_COMPLAINT_KEYWORDS = ("شكوى", "لبيك", "فاتورة", "مطعم", "غلاء", "استغلال", "مخالفة", "complaint", "labbaik", "receipt", "overcharge")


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
                "max_tokens": 420,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.llama_server_url}/v1/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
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

    def reply(
        self,
        message: str,
        dialect: str = "damascene",
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        top_k: int = 4,
    ) -> Dict[str, Any]:
        norm_dialect = dialect if dialect in DIALECT_LABELS else "msa"
        rag_ctx, hits = self._retrieve_structured(message, lat=lat, lon=lon, top_k=top_k)
        used_llm = False
        mode = "rag_deterministic"
        if self.llama_server_url:
            try:
                answer = self._generate_with_llama_server(message, norm_dialect, rag_ctx)
                used_llm = True
                mode = "llm_gguf_server"
            except Exception:
                answer = self._compose_deterministic_reply(message, norm_dialect, rag_ctx, hits)
        elif self._ensure_llm():
            try:
                answer = self._generate_with_llm(message, norm_dialect, rag_ctx)
                used_llm = True
                mode = f"llm_{self.tier}"
            except Exception:
                answer = self._compose_deterministic_reply(message, norm_dialect, rag_ctx, hits)
        else:
            answer = self._compose_deterministic_reply(message, norm_dialect, rag_ctx, hits)

        sources = [
            {
                "slug": h.get("slug", ""),
                "name_ar": h.get("name_ar", ""),
                "name_en": h.get("name_en", ""),
                "governorate": h.get("governorate_en") or h.get("governorate_ar") or "",
                "unesco_status": h.get("unesco_status", "none"),
                "lat": h.get("lat"),
                "lon": h.get("lon"),
            }
            for h in hits[:top_k]
        ]
        return {
            "reply": answer,
            "dialect": norm_dialect,
            "mode": mode if used_llm else "rag_deterministic",
            "sources": sources,
        }

    def stream_sse(
        self,
        message: str,
        dialect: str = "damascene",
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        top_k: int = 4,
    ) -> Generator[str, None, None]:
        result = self.reply(message, dialect=dialect, lat=lat, lon=lon, top_k=top_k)
        yield f"data: {json.dumps({'type': 'meta', 'mode': result['mode'], 'dialect': result['dialect'], 'sources': result['sources']}, ensure_ascii=False)}\n\n"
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
