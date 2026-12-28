"""Comprehensive 100% CPU-based test suite for Syrian Arabic Voice (ASR/TTS) & Receipt OCR Auditor.

Strictly avoids loading MLX/Metal GPU models so background LLM training runs undisturbed.
"""

from __future__ import annotations

import json
import sys
import wave
from pathlib import Path
from typing import Any

import numpy as np
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from audio.asr_whisper import (
    DEFAULT_EDGE_WHISPER_MODEL,
    SyrianWhisperASR,
    detect_voice_activity_cpu,
    inspect_wav_properties,
    normalize_audio_to_16k_wav,
)
from audio.gazetteer_hotwords import (
    PRIORITY_SYRIAN_HOTWORDS,
    build_global_hotword_prompt,
    build_governorate_hotword_prompt,
    get_all_governorate_prompts,
    post_correct_syrian_transcript,
)
from audio.receipt_ocr import (
    DEFAULT_SAMPLE_POSTED_MENU,
    QariVLMOCRBackend,
    audit_receipt,
    render_sample_syrian_receipt_image,
)
from audio.tts_arabic import (
    LOW_BANDWIDTH_MAX_BYTES,
    build_linux_tts_fallback_command,
    detect_arabic_macos_voice,
    preprocess_arabic_for_tts,
    synthesize_arabic_speech,
)
from audio.voice_cli import main as voice_cli_main


# ---------------------------------------------------------------------------
# 1. Syrian Gazetteer Hotword Prompts & Phonetic Post-Correction
# ---------------------------------------------------------------------------


def test_global_hotword_prompt_covers_all_tricky_syrian_nouns() -> None:
    prompt = build_global_hotword_prompt(max_chars=750)
    assert len(prompt) <= 750
    for term in PRIORITY_SYRIAN_HOTWORDS:
        assert term in prompt, f"Expected tricky Syrian proper noun '{term}' in global prompt"


def test_governorate_hotword_prompts_all_14_governorates() -> None:
    all_prompts = get_all_governorate_prompts(max_chars=700)
    assert len(all_prompts) == 14

    assert "صلنفة" in all_prompts["latakia"]
    assert "كسب" in all_prompts["latakia"]
    assert "مشقيتا" in all_prompts["latakia"]
    assert "أوغاريت" in all_prompts["latakia"]
    assert "قلعة صلاح الدين" in all_prompts["latakia"]

    assert "بصرى الشام" in all_prompts["daraa"]
    assert "معلولا" in all_prompts["rif_dimashq"]
    assert "صيدنايا" in all_prompts["rif_dimashq"]
    assert "دير مار موسى" in all_prompts["rif_dimashq"]
    assert "قلعة الحصن" in all_prompts["homs"]
    assert "وادي النضارى" in all_prompts["homs"]
    assert "أفاميا" in all_prompts["hama"]
    assert "البطرش" in all_prompts["hama"]
    assert "جزيرة أرواد" in all_prompts["tartus"]
    assert "قلعة المرقب" in all_prompts["tartus"]
    assert "مشتى الحلو" in all_prompts["tartus"]
    assert "سرجيلا" in all_prompts["idlib"]
    assert "المامونية" in all_prompts["aleppo"]
    assert "بوظة بكداش" in all_prompts["damascus"]

    # Resolve by Arabic name and alias as well
    by_ar = build_governorate_hotword_prompt("اللاذقية")
    assert by_ar == all_prompts["latakia"]
    by_alias = build_governorate_hotword_prompt("الشام")
    assert by_alias == all_prompts["damascus"]

    with pytest.raises(ValueError, match="Unknown Syrian governorate"):
        build_governorate_hotword_prompt("atlantis")


@pytest.mark.parametrize(
    ("raw_asr", "expected"),
    [
        ("رحنا على بصرة الشام وشفنا مسرح بصرة", "رحنا على بصرى الشام وشفنا مسرح بصرى الروماني"),
        ("بدنا نزور معلوله وبمعلوله وصيدنايه", "بدنا نزور معلولا وبمعلولا وصيدنايا"),
        ("قارب على جزيره ارواد ومنها لقلعة المركب ومشتا الحلو", "قارب على جزيرة أرواد ومنها لقلعة المرقب ومشتى الحلو"),
        ("تخييم بصلنفه ومشقيتة وزيارة اوغاريت", "تخييم بصلنفة ومشقيتا وزيارة أوغاريت"),
        ("مرقنا على افاميا وسرجيله ووادي النصارى", "مرقنا على أفاميا وسرجيلا ووادي النضارى"),
        ("أكلنا بوظه بغداش وفطور المامونيه والبترش", "أكلنا بوظة بكداش وفطور المامونية والبطرش"),
        ("اهلين فيكم، اتصلوا على مركز البيك ٠١١١٣٧ أو 011 137 والسعر ٢٥٠٬٠٠٠", "أهلين فيكم، اتصلوا على مركز لبيك 011137 أو 011137 والسعر 250,000"),
    ],
)
def test_post_correct_syrian_transcript(raw_asr: str, expected: str) -> None:
    assert post_correct_syrian_transcript(raw_asr) == expected


# ---------------------------------------------------------------------------
# 2. Offline Arabic TTS Preprocessing & Synthesis (`say -v Majed` + `ffmpeg`)
# ---------------------------------------------------------------------------


def test_preprocess_arabic_for_tts() -> None:
    raw = (
        "## **أهلين بدمشق!**\n"
        "- احجز عبر [أهلين](https://ahleen.sy) أو https://syriabooking.sy\n"
        "- للشكاوى اتصل على `011137` أو طوارئ الشرطة 112 والإسعاف 110 والإطفاء 113.\n"
        "- السعر 50000 ل.س."
    )
    spoken = preprocess_arabic_for_tts(raw)
    assert "**" not in spoken
    assert "##" not in spoken
    assert "https://" not in spoken
    assert "أهلين" in spoken
    assert "صفر واحد واحد، واحد ثلاثة سبعة" in spoken
    assert "واحد واحد اثنان" in spoken
    assert "واحد واحد صفر" in spoken
    assert "واحد واحد ثلاثة" in spoken
    assert "ليرة سورية" in spoken


def test_committed_welcome_damascus_ogg_sample_fixture() -> None:
    sample_ogg = PROJECT_ROOT / "audio" / "samples" / "welcome_damascus.ogg"
    assert sample_ogg.is_file(), "Expected committed offline voice fixture audio/samples/welcome_damascus.ogg"
    size_bytes = sample_ogg.stat().st_size
    assert 4_000 < size_bytes < 60 * 1024, f"Expected <60 KB low-bandwidth Opus file, got {size_bytes} B"
    assert size_bytes <= LOW_BANDWIDTH_MAX_BYTES, f"Expected <=50 KB Opus budget, got {size_bytes} B"

    raw_header = sample_ogg.read_bytes()[:64]
    assert raw_header.startswith(b"OggS"), "Expected valid Ogg container header"
    assert b"OpusHead" in raw_header, "Expected Opus codec stream inside Ogg container"


def test_offline_tts_synthesizes_wav_and_low_bandwidth_ogg(tmp_path: Path) -> None:
    # macOS speaks with `say`; Linux servers and CI speak with espeak-ng
    expected_backend = "macos_say" if sys.platform == "darwin" else "espeak-ng"
    if sys.platform == "darwin":
        assert detect_arabic_macos_voice("Majed") == "Majed"

    phrase = "أهلين وسهلين فيكم بسوق الحميدية بدمشق القديمة! للتواصل مع مركز لبيك 011137."
    wav_out = tmp_path / "guide.wav"
    ogg_out = tmp_path / "guide.ogg"

    res_wav = synthesize_arabic_speech(phrase, wav_out, rate_wpm=190)
    assert res_wav.format == "wav_pcm16"
    assert res_wav.backend == expected_backend
    assert wav_out.is_file() and res_wav.size_bytes > 10_000
    assert wav_out.read_bytes()[:4] == b"RIFF"

    res_ogg = synthesize_arabic_speech(phrase, ogg_out, rate_wpm=190, opus_bitrate_kbps=16)
    assert res_ogg.format == "ogg_opus"
    assert ogg_out.is_file()
    assert res_ogg.size_bytes <= LOW_BANDWIDTH_MAX_BYTES
    assert res_ogg.within_low_bandwidth_budget is True
    assert res_ogg.duration_sec > 2.0


def test_linux_tts_fallback_command_builders(tmp_path: Path) -> None:
    fake_model = tmp_path / "ar_SY-medium.onnx"
    fake_model.write_bytes(b"onnx")
    out_wav = tmp_path / "raw.wav"

    backend, cmd, stdin_text = build_linux_tts_fallback_command(
        "مرحبا بكم في سوريا",
        out_wav,
        piper_bin="/usr/local/bin/piper",
        piper_model_path=fake_model,
    )
    assert backend == "piper"
    assert "--model" in cmd and str(fake_model) in cmd
    assert stdin_text == "مرحبا بكم في سوريا"

    backend2, cmd2, stdin2 = build_linux_tts_fallback_command(
        "مرحبا بكم في سوريا",
        out_wav,
        piper_bin=None,
        espeak_bin="/usr/bin/espeak-ng",
    )
    assert backend2 == "espeak-ng"
    assert "-v" in cmd2 and "ar" in cmd2
    assert stdin2 is None


# ---------------------------------------------------------------------------
# 3. Audio 16 kHz Normalization, Silence Trimming, CPU VAD & ASR Wrapper
# ---------------------------------------------------------------------------


def test_normalize_ogg_to_16khz_mono_wav_and_cpu_vad(tmp_path: Path) -> None:
    sample_ogg = PROJECT_ROOT / "audio" / "samples" / "welcome_damascus.ogg"
    norm_wav = tmp_path / "normalized_16k.wav"

    out = normalize_audio_to_16k_wav(sample_ogg, norm_wav, trim_silence=True)
    assert out == norm_wav and norm_wav.is_file()

    info = inspect_wav_properties(norm_wav)
    assert info.sample_rate == 16000
    assert info.channels == 1
    assert info.sample_width_bytes == 2
    assert info.duration_sec > 5.0
    assert info.rms_db > -38.0
    assert info.speech_ratio > 0.4

    spans = detect_voice_activity_cpu(norm_wav)
    assert len(spans) >= 1
    assert spans[0][1] > spans[0][0]


def test_silence_trimming_removes_leading_and_trailing_padding(tmp_path: Path) -> None:
    rate = 16000
    silence_1s = np.zeros(rate, dtype=np.int16)
    t = np.linspace(0.0, 0.6, int(rate * 0.6), endpoint=False)
    tone = (0.35 * 32767 * np.sin(2 * np.pi * 440.0 * t)).astype(np.int16)
    padded_pcm = np.concatenate([silence_1s, tone, silence_1s])

    padded_wav = tmp_path / "padded.wav"
    with wave.open(str(padded_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(padded_pcm.tobytes())

    trimmed_wav = normalize_audio_to_16k_wav(padded_wav, tmp_path / "trimmed.wav", trim_silence=True)
    untrimmed_wav = normalize_audio_to_16k_wav(padded_wav, tmp_path / "untrimmed.wav", trim_silence=False)

    trimmed_info = inspect_wav_properties(trimmed_wav)
    untrimmed_info = inspect_wav_properties(untrimmed_wav)
    assert untrimmed_info.duration_sec == pytest.approx(2.6, abs=0.08)
    assert trimmed_info.duration_sec < 1.2
    assert trimmed_info.duration_sec >= 0.5


def test_syrian_whisper_asr_wrapper_cpu_mock_and_hotword_injection(tmp_path: Path) -> None:
    sample_ogg = PROJECT_ROOT / "audio" / "samples" / "welcome_damascus.ogg"
    captured_kwargs: dict[str, Any] = {}

    def fake_whisper_transcribe(wav_path: str, **kwargs: Any) -> dict[str, Any]:
        captured_kwargs["wav_path"] = wav_path
        captured_kwargs.update(kwargs)
        return {
            "text": "اهلين، طلعنا رحلة على صلنفه ومشقيتة وبعدها على بصرة الشام واتصلنا على ٠١١١٣٧"
        }

    asr = SyrianWhisperASR(
        model_id=DEFAULT_EDGE_WHISPER_MODEL,
        transcribe_fn=fake_whisper_transcribe,
    )
    res = asr.transcribe(
        sample_ogg,
        governorate="latakia",
        normalized_wav_out=tmp_path / "latakia_16k.wav",
    )

    assert captured_kwargs["language"] == "ar"
    assert captured_kwargs["path_or_hf_repo"] == DEFAULT_EDGE_WHISPER_MODEL
    assert "صلنفة" in captured_kwargs["initial_prompt"]
    assert "مشقيتا" in captured_kwargs["initial_prompt"]
    assert Path(res.normalized_wav_path).is_file()
    assert res.text == "أهلين، طلعنا رحلة على صلنفة ومشقيتا وبعدها على بصرى الشام واتصلنا على 011137"


# ---------------------------------------------------------------------------
# 4. Arabic Restaurant Receipt OCR & Labbaik Overcharge Auditing
# ---------------------------------------------------------------------------


def test_receipt_auditor_detects_arithmetic_prohibited_and_menu_overcharges() -> None:
    bill_text = """
    مطعم قصر الشام - القيمرية
    فاتورة رقم: ٢٠٢٦/٧٧
    التاريخ: ٢٠٢٦-١٢-٢٤
    --------------------------------
    شاورما دجاج عربي  ٢ × ٤٥,٠٠٠ = ٩٠,٠٠٠ ل.س
    فتة شامية بالسمن  ١ × ٤٠.٠٠٠ = ٤٠.٠٠٠ ل.س
    ضيافة غير مطلوبة: ٢٥,٠٠٠ ل.س
    خبز ومياه سرفيس إجباري: ١٥,٠٠٠ ل.س
    رسوم طاولة: ٢٠,٠٠٠ ل.س
    --------------------------------
    الإجمالي المطلوب: ٢٢٠,٠٠٠ ل.س
    """
    posted_menu = {
        "شاورما دجاج عربي": 35000,  # +10,000 x 2 = 20,000 menu overcharge
        "فتة شامية بالسمن": 40000,  # exact match (also tests "بالسمن" ls preservation)
    }

    report = audit_receipt(bill_text, posted_menu_prices=posted_menu)
    assert report.has_violations is True
    assert report.computed_line_sum == 190000.0
    assert report.claimed_total == 220000.0
    assert report.arithmetic_padding_syp == 30000.0
    assert report.prohibited_charges_syp == 60000.0  # 25k + 15k + 20k
    assert report.menu_overcharge_syp == 20000.0  # (45k - 35k) * 2
    assert report.fair_payable_total_syp == 110000.0  # (35k * 2) + 40k
    assert report.total_overcharge_syp == 110000.0
    # Accounting identity check: claimed - fair == total_overcharge == padding + prohibited + menu
    assert (report.claimed_total - report.fair_payable_total_syp) == report.total_overcharge_syp

    assert "ARITHMETIC_PADDING" in report.violation_flags
    assert "PROHIBITED_HOSPITALITY_CHARGE" in report.violation_flags
    assert "PROHIBITED_FORCED_SERVICE_CHARGE" in report.violation_flags
    assert "PROHIBITED_TABLE_COVER_FEE" in report.violation_flags
    assert "MENU_PRICE_MISMATCH" in report.violation_flags

    # Verified Labbaik contacts present in both Arabic and English summaries
    assert report.labbaik_contact["short_code"] == "011137"
    assert "011137" in report.evidence_summary_ar
    assert "+963 934 137 137" in report.evidence_summary_ar
    assert "011137" in report.evidence_summary_en
    assert "+963 934 137 137" in report.evidence_summary_en


def test_clean_receipt_passes_with_zero_violations() -> None:
    clean_bill = """
    مطعم بيت حلب - العزيزية
    كباب حلبي  2 x 60,000 = 120,000 SYP
    سلطة فتوش  1 x 25,000 = 25,000 SYP
    المجموع: 145,000 SYP
    """
    report = audit_receipt(clean_bill, posted_menu_prices={"كباب حلبي": 60000, "سلطة فتوش": 25000})
    assert report.has_violations is False
    assert report.violation_flags == []
    assert report.total_overcharge_syp == 0.0
    assert report.fair_payable_total_syp == 145000.0


def test_render_sample_receipt_image_and_qari_vlm_adapter(tmp_path: Path) -> None:
    img_path = render_sample_syrian_receipt_image(tmp_path / "sample_bill.png")
    assert img_path.is_file() and img_path.stat().st_size > 10_000

    # 1. Audit directly from rendered PNG fixture
    report = audit_receipt(img_path, posted_menu_prices=DEFAULT_SAMPLE_POSTED_MENU)
    assert report.has_violations is True
    assert report.arithmetic_padding_syp == 40000.0
    assert report.prohibited_charges_syp == 65000.0
    assert report.menu_overcharge_syp == 40000.0
    assert report.total_overcharge_syp == 145000.0

    # 2. Verify committed sample image & audit JSON in audio/samples/
    committed_img = PROJECT_ROOT / "audio" / "samples" / "sample_overcharged_receipt.png"
    committed_json = PROJECT_ROOT / "audio" / "samples" / "sample_receipt_audit.json"
    assert committed_img.is_file()
    assert committed_json.is_file()
    saved_audit = json.loads(committed_json.read_text(encoding="utf-8"))
    assert saved_audit["total_overcharge_syp"] == 145000.0
    assert saved_audit["labbaik_contact"]["short_code"] == "011137"

    # 3. Verify pluggable QariVLMOCRBackend callable interface on CPU
    qari_backend = QariVLMOCRBackend(
        vlm_callable=lambda path, prompt: "مطعم الساحل\nسمك مشوي: 100,000 ل.س\nضيافة: 20,000 ل.س\nالإجمالي: 130,000 ل.س"
    )
    qari_report = audit_receipt(img_path, ocr_backend=qari_backend)
    assert qari_report.arithmetic_padding_syp == 10000.0
    assert qari_report.prohibited_charges_syp == 20000.0
    assert qari_report.total_overcharge_syp == 30000.0


# ---------------------------------------------------------------------------
# 5. CLI End-to-End & Zero-GPU Contention Verification
# ---------------------------------------------------------------------------


def test_voice_cli_subcommands_cpu_only(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # hotwords
    assert voice_cli_main(["hotwords", "--governorate", "daraa"]) == 0
    out_hot = json.loads(capsys.readouterr().out)
    assert "بصرى الشام" in out_hot["initial_prompt"]

    # hotwords --post-correct
    assert voice_cli_main(["hotwords", "--post-correct", "رحلة على معلوله و٠١١١٣٧"]) == 0
    out_corr = json.loads(capsys.readouterr().out)
    assert out_corr["corrected"] == "رحلة على معلولا و011137"

    # speak
    cli_ogg = tmp_path / "cli_note.ogg"
    assert voice_cli_main(["speak", "--text", "أهلاً بكم في حلب الشهباء.", "--out", str(cli_ogg)]) == 0
    out_speak = json.loads(capsys.readouterr().out)
    assert cli_ogg.is_file()
    assert out_speak["within_low_bandwidth_budget"] is True

    # transcribe (CPU dry-run without --live-asr)
    assert voice_cli_main(["transcribe", "--input", str(cli_ogg), "--governorate", "aleppo"]) == 0
    out_trans = json.loads(capsys.readouterr().out)
    assert out_trans["backend"] == "cpu_dry_run_no_gpu"
    assert "قلعة حلب" in out_trans["initial_prompt"]

    # audit-receipt
    audit_json_out = tmp_path / "cli_audit.json"
    sample_png = PROJECT_ROOT / "audio" / "samples" / "sample_overcharged_receipt.png"
    assert (
        voice_cli_main(
            [
                "audit-receipt",
                "--input",
                str(sample_png),
                "--menu",
                json.dumps(DEFAULT_SAMPLE_POSTED_MENU, ensure_ascii=False),
                "--out-json",
                str(audit_json_out),
            ]
        )
        == 0
    )
    _ = capsys.readouterr()
    assert audit_json_out.is_file()


def test_zero_mlx_gpu_imports_during_test_suite() -> None:
    """Ensure Metal GPU / MLX modules were never imported during CPU test execution."""
    assert "mlx" not in sys.modules
    assert "mlx.core" not in sys.modules
    assert "mlx_whisper" not in sys.modules
