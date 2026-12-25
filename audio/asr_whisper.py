"""Offline-ready Arabic & Syrian Dialect ASR Module.

Normalizes arbitrary input audio (`.wav`, `.mp3`, `.m4a`, `.ogg` WhatsApp Opus voice notes)
into 16 kHz mono 16-bit PCM WAV using `ffmpeg` on CPU with optional speech band-filtering and
leading/trailing silence trimming, provides CPU-only VAD inspection, and wraps `mlx_whisper`
with lazy importing (so importing or running CPU workflows never initializes Metal GPU memory).
"""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
import wave
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

import numpy as np

from audio.gazetteer_hotwords import (
    build_global_hotword_prompt,
    build_governorate_hotword_prompt,
    post_correct_syrian_transcript,
)

DEFAULT_EDGE_WHISPER_MODEL = "mlx-community/whisper-small-mlx"
DEFAULT_TURBO_WHISPER_MODEL = "mlx-community/whisper-large-v3-turbo"


@dataclass(frozen=True)
class AudioInspection:
    """CPU-computed acoustic summary of a normalized 16 kHz PCM WAV file."""

    path: str
    sample_rate: int
    channels: int
    sample_width_bytes: int
    num_frames: int
    duration_sec: float
    rms_db: float
    peak_amplitude: float
    speech_ratio: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ASRTranscriptionResult:
    """Structured Syrian Arabic ASR output with hotword prompt & post-correction audit trail."""

    raw_text: str
    text: str
    language: str
    governorate_id: str | None
    initial_prompt: str
    normalized_wav_path: str
    duration_sec: float
    speech_segments: list[tuple[float, float]]
    model_id: str
    backend: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def find_ffmpeg() -> str:
    """Locate the `ffmpeg` binary, preferring Homebrew on Apple Silicon."""
    homebrew_path = Path("/opt/homebrew/bin/ffmpeg")
    if homebrew_path.is_file():
        return str(homebrew_path)
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise FileNotFoundError(
        "ffmpeg binary not found. Expected /opt/homebrew/bin/ffmpeg or `ffmpeg` on PATH."
    )


def normalize_audio_to_16k_wav(
    input_path: str | Path,
    output_path: str | Path | None = None,
    *,
    trim_silence: bool = True,
    silence_threshold_db: float = -42.0,
    min_silence_duration: float = 0.20,
    bandpass_speech: bool = True,
) -> Path:
    """Convert any audio file (`.wav`, `.mp3`, `.m4a`, `.ogg` Opus) to 16 kHz mono PCM WAV.

    Runs entirely on CPU via `ffmpeg`. If `trim_silence` removes all audio on a purely silent
    clip, automatically falls back to untrimmed 16 kHz conversion so downstream callers always
    receive a valid non-empty WAV container.
    """
    src = Path(input_path)
    if not src.is_file():
        raise FileNotFoundError(f"Audio input file not found: {src}")

    if output_path is None:
        fd_tmp = tempfile.NamedTemporaryFile(prefix="syria_asr_16k_", suffix=".wav", delete=False)
        fd_tmp.close()
        dst = Path(fd_tmp.name)
    else:
        dst = Path(output_path)
        dst.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg_bin = find_ffmpeg()
    filters: list[str] = []
    if bandpass_speech:
        filters.extend(["highpass=f=70", "lowpass=f=7600"])
    if trim_silence:
        thresh = f"{silence_threshold_db:.1f}dB"
        dur = f"{min_silence_duration:.2f}"
        # Trim leading silence, reverse, trim trailing silence, reverse back
        filters.extend(
            [
                f"silenceremove=start_periods=1:start_silence={dur}:start_threshold={thresh}",
                "areverse",
                f"silenceremove=start_periods=1:start_silence={dur}:start_threshold={thresh}",
                "areverse",
            ]
        )

    def _run_ffmpeg(filter_chain: list[str]) -> None:
        cmd = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src)]
        if filter_chain:
            cmd.extend(["-af", ",".join(filter_chain)])
        cmd.extend(["-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(dst)])
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(
                f"ffmpeg failed normalizing '{src}' (exit {proc.returncode}): {proc.stderr.strip()}"
            )

    _run_ffmpeg(filters)

    # Guard against 0-frame output when input clip is near-total silence
    if trim_silence:
        with wave.open(str(dst), "rb") as wf:
            nframes = wf.getnframes()
        if nframes == 0:
            fallback_filters = ["highpass=f=70", "lowpass=f=7600"] if bandpass_speech else []
            _run_ffmpeg(fallback_filters)

    return dst


def _read_pcm16_mono_float(wav_path: str | Path) -> tuple[np.ndarray, int, int, int]:
    """Read a PCM WAV file on CPU and return `(mono_float32_samples, rate, channels, sampwidth)`."""
    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        rate = wf.getframerate()
        nframes = wf.getnframes()
        raw_bytes = wf.readframes(nframes)

    if sampwidth != 2:
        raise ValueError(f"Expected 16-bit PCM WAV (sampwidth=2), got sampwidth={sampwidth}")

    if nframes == 0:
        return np.zeros(0, dtype=np.float32), rate, channels, sampwidth

    pcm = np.frombuffer(raw_bytes, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        pcm = pcm.reshape(-1, channels).mean(axis=1)
    return pcm, rate, channels, sampwidth


def detect_voice_activity_cpu(
    wav_path: str | Path,
    *,
    frame_ms: int = 20,
    energy_threshold_db: float = -40.0,
    min_speech_ms: int = 80,
    merge_gap_ms: int = 160,
) -> list[tuple[float, float]]:
    """Lightweight CPU energy-based VAD returning `[(start_sec, end_sec), ...]` speech spans."""
    samples, rate, _, _ = _read_pcm16_mono_float(wav_path)
    if samples.size == 0 or rate <= 0:
        return []

    frame_len = max(1, int(rate * frame_ms / 1000))
    num_frames = samples.size // frame_len
    if num_frames == 0:
        rms = float(np.sqrt(np.mean(np.square(samples)) + 1e-12))
        db = 20.0 * math.log10(max(rms, 1e-7))
        return [(0.0, round(samples.size / rate, 3))] if db >= energy_threshold_db else []

    framed = samples[: num_frames * frame_len].reshape(num_frames, frame_len)
    rms_per_frame = np.sqrt(np.mean(np.square(framed), axis=1) + 1e-12)
    db_per_frame = 20.0 * np.log10(np.maximum(rms_per_frame, 1e-7))
    active = db_per_frame >= energy_threshold_db

    frame_sec = frame_len / rate
    raw_spans: list[list[float]] = []
    in_speech = False
    start_idx = 0

    for idx, is_speech in enumerate(active):
        if is_speech and not in_speech:
            in_speech = True
            start_idx = idx
        elif not is_speech and in_speech:
            in_speech = False
            raw_spans.append([start_idx * frame_sec, idx * frame_sec])
    if in_speech:
        raw_spans.append([start_idx * frame_sec, num_frames * frame_sec])

    # Merge short intra-word pauses
    merge_gap_sec = merge_gap_ms / 1000.0
    merged: list[list[float]] = []
    for span in raw_spans:
        if merged and (span[0] - merged[-1][1]) <= merge_gap_sec:
            merged[-1][1] = span[1]
        else:
            merged.append(span)

    min_speech_sec = min_speech_ms / 1000.0
    return [
        (round(s[0], 3), round(s[1], 3))
        for s in merged
        if (s[1] - s[0]) >= min_speech_sec
    ]


def inspect_wav_properties(
    wav_path: str | Path,
    *,
    energy_threshold_db: float = -40.0,
) -> AudioInspection:
    """Inspect a WAV file's format, loudness, and speech activity ratio purely on CPU."""
    samples, rate, channels, sampwidth = _read_pcm16_mono_float(wav_path)
    num_frames = int(samples.size)
    duration_sec = round(num_frames / rate, 4) if rate > 0 else 0.0
    if num_frames == 0:
        rms_db = -120.0
        peak = 0.0
        speech_ratio = 0.0
    else:
        rms = float(np.sqrt(np.mean(np.square(samples)) + 1e-12))
        rms_db = round(20.0 * math.log10(max(rms, 1e-7)), 2)
        peak = round(float(np.max(np.abs(samples))), 4)
        spans = detect_voice_activity_cpu(wav_path, energy_threshold_db=energy_threshold_db)
        speech_sec = sum(end - start for start, end in spans)
        speech_ratio = round(min(1.0, speech_sec / max(duration_sec, 1e-6)), 3)

    return AudioInspection(
        path=str(Path(wav_path)),
        sample_rate=rate,
        channels=channels,
        sample_width_bytes=sampwidth,
        num_frames=num_frames,
        duration_sec=duration_sec,
        rms_db=rms_db,
        peak_amplitude=peak,
        speech_ratio=speech_ratio,
    )


def _mlx_whisper_transcribe(
    wav_path: str,
    *,
    model_id: str,
    language: str,
    initial_prompt: str,
) -> dict[str, Any]:
    """Lazy-import and execute `mlx_whisper.transcribe` only when live GPU ASR is requested."""
    import mlx_whisper  # Lazy import: avoids Metal GPU initialization during CPU operations/tests

    return mlx_whisper.transcribe(
        wav_path,
        path_or_hf_repo=model_id,
        language=language,
        initial_prompt=initial_prompt,
        condition_on_previous_text=False,
    )


class SyrianWhisperASR:
    """Offline-ready Syrian Arabic ASR wrapper with hotword biasing & phonetic post-correction."""

    def __init__(
        self,
        model_id: str = DEFAULT_EDGE_WHISPER_MODEL,
        *,
        language: str = "ar",
        registry_path: str | Path | None = None,
        transcribe_fn: Callable[..., dict[str, Any]] | None = None,
    ) -> None:
        self.model_id = model_id
        self.language = language
        self.registry_path = registry_path
        self._transcribe_fn = transcribe_fn

    def build_prompt(self, governorate: str | None = None, max_chars: int = 750) -> str:
        if governorate:
            return build_governorate_hotword_prompt(
                governorate, max_chars=max_chars, registry_path=self.registry_path
            )
        return build_global_hotword_prompt(
            max_chars=max_chars, registry_path=self.registry_path
        )

    def transcribe(
        self,
        audio_path: str | Path,
        *,
        governorate: str | None = None,
        normalized_wav_out: str | Path | None = None,
        trim_silence: bool = True,
        live_asr: bool = True,
    ) -> ASRTranscriptionResult:
        """Normalize input audio, apply Syrian hotword prompt, transcribe, and post-correct.

        Set `live_asr=False` to run the entire CPU preprocessing + VAD + hotword prompt pipeline
        without invoking `mlx_whisper` on the Metal GPU.
        """
        wav_path = normalize_audio_to_16k_wav(
            audio_path,
            output_path=normalized_wav_out,
            trim_silence=trim_silence,
        )
        inspection = inspect_wav_properties(wav_path)
        speech_segments = detect_voice_activity_cpu(wav_path)
        initial_prompt = self.build_prompt(governorate=governorate)

        if self._transcribe_fn is not None:
            response = self._transcribe_fn(
                str(wav_path),
                path_or_hf_repo=self.model_id,
                language=self.language,
                initial_prompt=initial_prompt,
            )
            backend = "custom_transcribe_fn"
        elif live_asr:
            response = _mlx_whisper_transcribe(
                str(wav_path),
                model_id=self.model_id,
                language=self.language,
                initial_prompt=initial_prompt,
            )
            backend = "mlx_whisper"
        else:
            response = {"text": ""}
            backend = "cpu_dry_run_no_gpu"

        raw_text = str(response.get("text", "")).strip()
        corrected_text = post_correct_syrian_transcript(raw_text)

        return ASRTranscriptionResult(
            raw_text=raw_text,
            text=corrected_text,
            language=self.language,
            governorate_id=governorate,
            initial_prompt=initial_prompt,
            normalized_wav_path=str(wav_path),
            duration_sec=inspection.duration_sec,
            speech_segments=speech_segments,
            model_id=self.model_id,
            backend=backend,
        )


def transcribe_syrian_audio(
    audio_path: str | Path,
    *,
    model_id: str = DEFAULT_EDGE_WHISPER_MODEL,
    governorate: str | None = None,
    trim_silence: bool = True,
    live_asr: bool = True,
    transcribe_fn: Callable[..., dict[str, Any]] | None = None,
) -> ASRTranscriptionResult:
    """Convenience function to transcribe a Syrian Arabic voice clip or WhatsApp `.ogg` note."""
    engine = SyrianWhisperASR(model_id=model_id, transcribe_fn=transcribe_fn)
    return engine.transcribe(
        audio_path,
        governorate=governorate,
        trim_silence=trim_silence,
        live_asr=live_asr,
    )
