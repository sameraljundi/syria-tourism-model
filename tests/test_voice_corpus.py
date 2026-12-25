"""CPU-only tests for Phase 4 consented Syrian voice corpus, WER/CER, and audio-tour manifests."""

from __future__ import annotations

from datetime import date
import sys

from audio.corpus import (
    ConsentScope,
    DialectGroup,
    RecordingEntry,
    SpeakerConsent,
    audit_corpus_manifest,
    build_audio_tour_manifest,
    evaluate_asr_predictions,
    filter_consented_recordings,
    get_prompt_deck,
)

_FAKE_SHA256 = "a" * 64


def test_prompt_deck_covers_all_dialect_groups() -> None:
    deck = get_prompt_deck()
    assert len(deck) >= 12
    groups = {p.dialect_group for p in deck}
    assert groups == set(DialectGroup)
    toponyms = {t for p in deck for t in p.target_toponyms}
    assert "بصرى الشام" in toponyms
    assert "معلولا" in toponyms
    assert "أرواد" in toponyms


def test_consent_gatekeeper_rejects_revoked_and_unscoped() -> None:
    speakers = [
        SpeakerConsent(
            speaker_id="spk_dam_01",
            display_alias="Damascus Voice A",
            dialect_group=DialectGroup.DAMASCENE,
            governorate="Damascus",
            gender="female",
            consent_signed=True,
            consent_date=date(2026, 12, 1),
            consent_file_sha256=_FAKE_SHA256,
            allowed_scopes=[ConsentScope.ASR_TRAINING, ConsentScope.TTS_TRAINING],
        ),
        SpeakerConsent(
            speaker_id="spk_ale_01",
            display_alias="Aleppo Voice B",
            dialect_group=DialectGroup.ALEPPINE,
            governorate="Aleppo",
            gender="male",
            consent_signed=True,
            consent_date=date(2026, 12, 1),
            consent_file_sha256=_FAKE_SHA256,
            allowed_scopes=[ConsentScope.ASR_TRAINING],
            revoked=True,
        ),
    ]
    recordings = [
        RecordingEntry(
            recording_id="rec_001",
            speaker_id="spk_dam_01",
            prompt_id="dam_souq_walk",
            dialect_group=DialectGroup.DAMASCENE,
            audio_path="clips/rec_001.wav",
            duration_sec=5.5,
            sample_rate_hz=22050,
            transcript_ar="هلق إذا بدك تروح عالحميدية",
            snr_db_est=32.0,
        ),
        RecordingEntry(
            recording_id="rec_002",
            speaker_id="spk_ale_01",
            prompt_id="ale_citadel_greeting",
            dialect_group=DialectGroup.ALEPPINE,
            audio_path="clips/rec_002.wav",
            duration_sec=4.2,
            sample_rate_hz=22050,
            transcript_ar="يا خيو إذا نزلت ع حلب",
            snr_db_est=30.0,
        ),
    ]

    accepted, reasons = filter_consented_recordings(
        speakers, recordings, ConsentScope.TTS_TRAINING
    )
    assert len(accepted) == 1
    assert accepted[0].recording_id == "rec_001"
    assert any("rec_002" in r for r in reasons)

    report = audit_corpus_manifest(speakers, recordings, ConsentScope.ASR_TRAINING)
    assert report.ok is False
    assert report.accepted_recordings == 1
    assert report.rejected_recordings == 1


def test_wer_cer_and_toponym_accuracy() -> None:
    refs = ["ذهبنا إلى مسرح بصرى الشام ثم إلى معلولا"]
    hyps_norm_match = ["ذهبنا الي مسرح بصرى الشام ثم الي معلولا"]
    summary = evaluate_asr_predictions(refs, hyps_norm_match, [["بصرى الشام", "معلولا"]])
    assert summary.wer == 0.0  # normalized alef/ya match
    assert summary.cer == 0.0
    assert summary.toponym_accuracy == 1.0

    hyps_spelling_miss = ["ذهبنا الي مسرح بصرى الشام ثم الي معلولة"]
    miss = evaluate_asr_predictions(refs, hyps_spelling_miss, [["بصرى الشام", "معلولا"]])
    assert miss.wer == 0.125  # 1/8 words: معلولا vs معلولة
    assert miss.missed_toponyms == ["معلولا"]

    bad = evaluate_asr_predictions(refs, ["ذهبنا إلى البصرة ثم دمشق"], [["بصرى الشام", "معلولا"]])
    assert bad.wer > 0.0
    assert bad.toponym_accuracy == 0.0
    assert set(bad.missed_toponyms) == {"بصرى الشام", "معلولا"}


def test_audio_tour_manifest_builder_from_seed_tours() -> None:
    manifest = build_audio_tour_manifest()
    assert manifest["tour_count"] >= 1
    assert manifest["codec"] == "opus_16kbps_ogg"
    assert manifest["max_clip_kb_budget"] == 50
    first_tour = manifest["tours"][0]
    assert first_tour["waypoint_count"] >= 2
    assert first_tour["waypoints"][0]["audio_asset_ar"].endswith(".ogg")
    assert "mlx" not in sys.modules
