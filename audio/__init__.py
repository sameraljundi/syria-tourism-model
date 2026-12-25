"""Offline-first Arabic & Syrian dialect voice, ASR hotwording, TTS, and receipt OCR auditing."""

from audio.asr_whisper import (
    ASRTranscriptionResult,
    AudioInspection,
    DEFAULT_EDGE_WHISPER_MODEL,
    DEFAULT_TURBO_WHISPER_MODEL,
    SyrianWhisperASR,
    detect_voice_activity_cpu,
    inspect_wav_properties,
    normalize_audio_to_16k_wav,
    transcribe_syrian_audio,
)
from audio.gazetteer_hotwords import (
    build_global_hotword_prompt,
    build_governorate_hotword_prompt,
    get_all_governorate_prompts,
    normalize_eastern_digits,
    post_correct_syrian_transcript,
)
from audio.receipt_ocr import (
    AutoReceiptOCRBackend,
    OCRBackend,
    PillowMetadataOCRBackend,
    QariVLMOCRBackend,
    ReceiptAuditReport,
    ReceiptLineItem,
    TextPassthroughOCRBackend,
    audit_receipt,
    parse_receipt_text,
    render_sample_syrian_receipt_image,
)
from audio.tts_arabic import (
    TTSSynthesisResult,
    detect_arabic_macos_voice,
    preprocess_arabic_for_tts,
    synthesize_arabic_speech,
)

__all__ = [
    "ASRTranscriptionResult",
    "AudioInspection",
    "AutoReceiptOCRBackend",
    "DEFAULT_EDGE_WHISPER_MODEL",
    "DEFAULT_TURBO_WHISPER_MODEL",
    "OCRBackend",
    "PillowMetadataOCRBackend",
    "QariVLMOCRBackend",
    "ReceiptAuditReport",
    "ReceiptLineItem",
    "SyrianWhisperASR",
    "TTSSynthesisResult",
    "TextPassthroughOCRBackend",
    "audit_receipt",
    "build_global_hotword_prompt",
    "build_governorate_hotword_prompt",
    "detect_arabic_macos_voice",
    "detect_voice_activity_cpu",
    "get_all_governorate_prompts",
    "inspect_wav_properties",
    "normalize_audio_to_16k_wav",
    "normalize_eastern_digits",
    "parse_receipt_text",
    "post_correct_syrian_transcript",
    "preprocess_arabic_for_tts",
    "render_sample_syrian_receipt_image",
    "synthesize_arabic_speech",
    "transcribe_syrian_audio",
]
