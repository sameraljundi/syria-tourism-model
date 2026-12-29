"""Typed Pydantic v2 schemas for the message ingress pipeline (`core.ingress`)."""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field

LanguageCode = Literal["ar", "en", "fr", "tr"]
DialectKey = Literal[
    "damascene",
    "aleppine",
    "coastal",
    "central",
    "southern",
    "eastern",
    "msa",
    "en",
    "fr",
    "tr",
]


class NormalizedTurn(BaseModel):
    """Sanitized, normalized, and dialect-tagged user turn before NLU/RAG/LLM."""

    raw_text: str
    clean_text: str
    latin_text: Optional[str] = Field(None, description="The message as it was typed, when it was Arabic in Latin letters.")
    misspelled_text: Optional[str] = Field(None, description="The message as it was typed, when it was English with typing mistakes.")
    redacted_text: str = Field(
        ..., description="Safe text for logs/telemetry with personal phone/card PII redacted."
    )
    normalized_ar: str
    proclitic_stripped: str
    msa_query: str = Field(
        ..., description="Dialect-expanded query string suitable for hybrid retrieval."
    )
    language: LanguageCode = "ar"
    dialect: DialectKey = "msa"
    asr_repairs: List[str] = Field(default_factory=list)
    injection_detected: bool = False
    pii_redacted: bool = False
    lat: Optional[float] = None
    lon: Optional[float] = None
