"""Pydantic v2 schemas for consented Syrian voice actor manifests and recordings."""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class DialectGroup(str, Enum):
    MSA = "msa"
    DAMASCENE = "damascene"
    ALEPPINE = "aleppine"
    COASTAL = "coastal"
    CENTRAL = "central"
    SOUTHERN = "southern"
    EASTERN = "eastern"


class ConsentScope(str, Enum):
    ASR_TRAINING = "asr_training"
    TTS_TRAINING = "tts_training"
    OFFLINE_AUDIO_TOUR = "offline_audio_tour"
    PUBLIC_DATASET = "public_dataset"


class SpeakerConsent(BaseModel):
    """Non-PII consent manifest entry for a single Syrian voice actor."""

    speaker_id: str = Field(..., pattern=r"^spk_[a-z0-9_]+$")
    display_alias: str = Field(..., min_length=2)
    dialect_group: DialectGroup
    governorate: str = Field(..., min_length=2)
    gender: str = Field(default="unspecified", pattern=r"^(female|male|unspecified)$")
    age_band: str = Field(default="25-39")
    consent_signed: bool
    consent_date: date
    consent_file_sha256: str = Field(..., pattern=r"^[a-fA-F0-9]{64}$")
    allowed_scopes: List[ConsentScope] = Field(default_factory=list)
    revoked: bool = False
    notes: str = ""

    def permits(self, scope: ConsentScope) -> bool:
        return self.consent_signed and not self.revoked and scope in self.allowed_scopes


class PromptItem(BaseModel):
    """Scripted recording prompt for Syrian ASR/TTS voice actors."""

    prompt_id: str = Field(..., pattern=r"^[a-z0-9_-]+$")
    dialect_group: DialectGroup
    category: str = Field(..., min_length=2)
    text_ar: str = Field(..., min_length=8)
    target_toponyms: List[str] = Field(default_factory=list)
    difficulty: str = Field(default="standard", pattern=r"^(easy|standard|hard)$")


class RecordingEntry(BaseModel):
    """Metadata for a single recorded clip linked to a speaker and prompt."""

    recording_id: str = Field(..., pattern=r"^[a-z0-9_-]+$")
    speaker_id: str = Field(..., pattern=r"^spk_[a-z0-9_]+$")
    prompt_id: str = Field(..., min_length=2)
    dialect_group: DialectGroup
    audio_path: str = Field(..., min_length=3)
    duration_sec: float = Field(..., gt=0.0)
    sample_rate_hz: int = Field(..., ge=8000)
    transcript_ar: str = Field(..., min_length=2)
    snr_db_est: Optional[float] = None


class CorpusAuditReport(BaseModel):
    """Deterministic audit result verifying consent integrity and technical quality."""

    ok: bool
    target_scope: ConsentScope
    total_speakers: int
    consented_speakers: int
    total_recordings: int
    accepted_recordings: int
    rejected_recordings: int
    dialect_counts: Dict[str, int] = Field(default_factory=dict)
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
