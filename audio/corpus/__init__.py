"""Phase 4 consented Syrian voice corpus schemas, prompt deck, validator, WER evaluator, and tour builder."""

from audio.corpus.eval_wer import EvaluationSummary, evaluate_asr_predictions
from audio.corpus.prompts import get_prompt_deck
from audio.corpus.schema import (
    ConsentScope,
    CorpusAuditReport,
    DialectGroup,
    PromptItem,
    RecordingEntry,
    SpeakerConsent,
)
from audio.corpus.tour_builder import build_audio_tour_manifest
from audio.corpus.validator import audit_corpus_manifest, filter_consented_recordings

__all__ = [
    "ConsentScope",
    "CorpusAuditReport",
    "DialectGroup",
    "EvaluationSummary",
    "PromptItem",
    "RecordingEntry",
    "SpeakerConsent",
    "audit_corpus_manifest",
    "build_audio_tour_manifest",
    "evaluate_asr_predictions",
    "filter_consented_recordings",
    "get_prompt_deck",
]
