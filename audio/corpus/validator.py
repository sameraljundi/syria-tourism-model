"""Deterministic consent gatekeeper and technical auditor for Syrian voice datasets."""

from __future__ import annotations

from collections import Counter
from typing import Dict, List, Tuple

from audio.corpus.schema import (
    ConsentScope,
    CorpusAuditReport,
    RecordingEntry,
    SpeakerConsent,
)

MIN_DURATION_SEC = 1.0
MAX_DURATION_SEC = 30.0
MIN_ASR_SAMPLE_RATE = 16000
MIN_TTS_SAMPLE_RATE = 22050
MIN_TTS_SNR_DB = 25.0


def _required_sample_rate(scope: ConsentScope) -> int:
    if scope in (ConsentScope.TTS_TRAINING, ConsentScope.OFFLINE_AUDIO_TOUR):
        return MIN_TTS_SAMPLE_RATE
    return MIN_ASR_SAMPLE_RATE


def filter_consented_recordings(
    speakers: List[SpeakerConsent],
    recordings: List[RecordingEntry],
    target_scope: ConsentScope,
) -> Tuple[List[RecordingEntry], List[str]]:
    """Return only recordings whose speaker has valid, unrevoked consent for target_scope."""
    by_id: Dict[str, SpeakerConsent] = {s.speaker_id: s for s in speakers}
    accepted: List[RecordingEntry] = []
    reasons: List[str] = []
    min_sr = _required_sample_rate(target_scope)

    for rec in recordings:
        speaker = by_id.get(rec.speaker_id)
        if speaker is None:
            reasons.append(f"{rec.recording_id}: unknown speaker_id '{rec.speaker_id}'")
            continue
        if not speaker.permits(target_scope):
            reasons.append(
                f"{rec.recording_id}: speaker '{rec.speaker_id}' lacks active consent for '{target_scope.value}'"
            )
            continue
        if not (MIN_DURATION_SEC <= rec.duration_sec <= MAX_DURATION_SEC):
            reasons.append(
                f"{rec.recording_id}: duration {rec.duration_sec:.2f}s outside [{MIN_DURATION_SEC}, {MAX_DURATION_SEC}]s"
            )
            continue
        if rec.sample_rate_hz < min_sr:
            reasons.append(
                f"{rec.recording_id}: sample_rate {rec.sample_rate_hz} Hz < required {min_sr} Hz for {target_scope.value}"
            )
            continue
        if (
            target_scope == ConsentScope.TTS_TRAINING
            and rec.snr_db_est is not None
            and rec.snr_db_est < MIN_TTS_SNR_DB
        ):
            reasons.append(
                f"{rec.recording_id}: SNR {rec.snr_db_est:.1f} dB < required {MIN_TTS_SNR_DB:.1f} dB for TTS"
            )
            continue
        accepted.append(rec)

    return accepted, reasons


def audit_corpus_manifest(
    speakers: List[SpeakerConsent],
    recordings: List[RecordingEntry],
    target_scope: ConsentScope = ConsentScope.ASR_TRAINING,
) -> CorpusAuditReport:
    """Audit a Syrian voice corpus manifest for 100% consent compliance and dialect balance."""
    errors: List[str] = []
    warnings: List[str] = []

    seen_spk: set[str] = set()
    consented_count = 0
    for spk in speakers:
        if spk.speaker_id in seen_spk:
            errors.append(f"Duplicate speaker_id '{spk.speaker_id}'")
        seen_spk.add(spk.speaker_id)
        if spk.permits(target_scope):
            consented_count += 1

    accepted, rejection_reasons = filter_consented_recordings(
        speakers, recordings, target_scope
    )
    errors.extend(rejection_reasons)

    dialect_counts = dict(Counter(r.dialect_group.value for r in accepted))
    if target_scope == ConsentScope.ASR_TRAINING and len(dialect_counts) < 3:
        warnings.append(
            f"Only {len(dialect_counts)} dialect group(s) represented; target >= 5 for Syrian coverage"
        )

    return CorpusAuditReport(
        ok=len(errors) == 0,
        target_scope=target_scope,
        total_speakers=len(speakers),
        consented_speakers=consented_count,
        total_recordings=len(recordings),
        accepted_recordings=len(accepted),
        rejected_recordings=len(recordings) - len(accepted),
        dialect_counts=dialect_counts,
        errors=errors,
        warnings=warnings,
    )
