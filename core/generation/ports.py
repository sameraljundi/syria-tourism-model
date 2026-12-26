"""Swappable NarrationPort & Deterministic Post-Verifier (`core.generation`).

Implements CS329Z Lecture 2, 5, 9, 17 best practices:
- Same `EvidencePack` feeds 0B Deterministic, `llama-server` GGUF, MLX, or OpenAI-compatible backends.
- Deterministic Post-Verifier protects against category-refusal bugs, citation leaks,
  ungrounded personal mobile numbers, and missing medical disclaimers.
- Exportable JSON Schema for `llama.cpp` GBNF / FSM constrained decoding.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional, Protocol

from pydantic import BaseModel, Field

from core.context_compiler.compiler import EvidencePack, render_deterministic_answer, render_sources_prompt

_META_TAG_RE = re.compile(r"</?sources[^>]*>|\[[^\]]{1,40}\]", re.IGNORECASE)
_CATEGORY_REFUSAL_BUG_RE = re.compile(
    r"(?:مطعم|مقهى|كافيه|فندق)\s+اسمه\s*[«\"']?\s*(?:شاورما|فلافل|كبة|كباب|مشاوي|سمك|فطور|قهوة|حلويات)",
    re.IGNORECASE,
)
_PRIVATE_MOBILE_RE = re.compile(r"(?:\+?963[\s\-]?9|(?<!\d)09)(?:[\s\-]?\d){8}(?!\d)")
_PUBLIC_ALLOWED_PHONES = frozenset({"963934137137", "0934137137", "011137", "112", "110", "113", "115", "119"})


class NarrationOutput(BaseModel):
    """Structured output contract (also usable for GBNF / JSON-Schema constrained decoding)."""

    reply: str
    backend: str
    post_verified: bool = True
    verifier_overrides: list[str] = Field(default_factory=list)


class NarrationPort(Protocol):
    """Protocol implemented by every swappable LLM or deterministic narrator."""

    name: str

    def narrate(self, pack: EvidencePack, *, dialect: str) -> NarrationOutput: ...


def post_verify_output(text: str, pack: EvidencePack, *, dialect: str, backend: str) -> NarrationOutput:
    """Deterministic output firewall applied to EVERY LLM generation."""
    overrides: list[str] = []
    cleaned = re.sub(r"\s{2,}", " ", _META_TAG_RE.sub("", text)).strip()

    # 1. Block category-as-named-venue hallucination (e.g. "مطعم اسمه «شاورما»")
    if pack.crag_verdict == "CATEGORY_DISTRICT_FALLBACK" and _CATEGORY_REFUSAL_BUG_RE.search(cleaned):
        overrides.append("category_refusal_bug_override")
        return NarrationOutput(
            reply=render_deterministic_answer(pack, dialect=dialect),
            backend=backend,
            post_verified=True,
            verifier_overrides=overrides,
        )

    # 2. Enforce non-clinical medical disclaimer
    if (
        pack.query_frame.primary_intent == "medical_wellness"
        and "تشخيص" not in cleaned
        and "medical advice" not in cleaned.lower()
    ):
        overrides.append("medical_disclaimer_enforced")
        return NarrationOutput(
            reply=render_deterministic_answer(pack, dialect=dialect),
            backend=backend,
            post_verified=True,
            verifier_overrides=overrides,
        )

    # 3. Strip ungrounded personal mobile numbers (allow public Labbaik WhatsApp)
    evidence_blob = render_sources_prompt(pack)

    def _scrub_phone(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        if digits in _PUBLIC_ALLOWED_PHONES or digits in re.sub(r"\D", "", evidence_blob):
            return match.group(0)
        overrides.append("ungrounded_mobile_redacted")
        return "[رقم خاص غير موثّق]"

    cleaned = _PRIVATE_MOBILE_RE.sub(_scrub_phone, cleaned)
    return NarrationOutput(
        reply=cleaned,
        backend=backend,
        post_verified=True,
        verifier_overrides=overrides,
    )


class DeterministicNarrationAdapter:
    """0B CPU/offline adapter reading `EvidencePack` directly."""

    name = "rag_deterministic"

    def narrate(self, pack: EvidencePack, *, dialect: str) -> NarrationOutput:
        return NarrationOutput(
            reply=render_deterministic_answer(pack, dialect=dialect),
            backend=self.name,
            post_verified=True,
        )


class OpenAICompatibleNarrationAdapter:
    """Swappable adapter for `llama-server` GGUF, vLLM, Ollama, or future fine-tuned v10+ endpoints."""

    def __init__(
        self,
        base_url: str,
        *,
        system_prompt_path: Optional[Path] = None,
        model: str = "local",
        api_key: str = "",
        name: str = "llm_gguf_server",
        timeout: int = 60,
    ) -> None:
        self.base_url = base_url.strip().rstrip("/")
        self.system_prompt_path = system_prompt_path
        self.model = model
        self.api_key = api_key or os.getenv("LLM_API_KEY", "")
        self.name = name
        self.timeout = timeout

    def narrate(self, pack: EvidencePack, *, dialect: str) -> NarrationOutput:
        sys_prompt = (
            self.system_prompt_path.read_text(encoding="utf-8").strip()
            if self.system_prompt_path and self.system_prompt_path.exists()
            else "You are an offline Syria tourism assistant."
        )
        rag_ctx = render_sources_prompt(pack)
        user_query = pack.turn.clean_text or pack.turn.raw_text
        user_content = f"{rag_ctx}\n\n{user_query}" if rag_ctx else user_query

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload = json.dumps(
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": f"{sys_prompt}\nRespond naturally in dialect/language: {dialect}."},
                    {"role": "user", "content": user_content},
                ],
                "temperature": 0.15,
                "top_p": 0.85,
                "max_tokens": 420,
            }
        ).encode("utf-8")

        req = urllib.request.Request(
            f"{self.base_url}/v1/chat/completions",
            data=payload,
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        raw = str(data["choices"][0]["message"]["content"])
        return post_verify_output(raw, pack, dialect=dialect, backend=self.name)


def get_gbnf_json_schema() -> Dict[str, Any]:
    """Export JSON Schema for `llama.cpp` / SGLang constrained decoding of `NarrationOutput`."""
    return NarrationOutput.model_json_schema()
