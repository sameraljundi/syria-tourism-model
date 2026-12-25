"""100% Offline Arabic & Syrian Voice Synthesizer.

Preprocesses text for natural spoken Arabic (stripping Markdown/URLs, expanding Labbaik
`011137` and emergency numbers `112`/`110`/`113` cleanly for speech, and preserving warm
Syrian/MSA phrasing), synthesizes speech offline using macOS `say -v Majed` (with clean
fallback adapters for Linux `piper` and `espeak-ng`), and encodes via `ffmpeg` to either
standard `.wav` or ultra-low-bandwidth `.ogg` (Opus 16 kbps, <50 KB per voice note for
constrained Syrian 2G/3G/WhatsApp networks).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from audio.asr_whisper import find_ffmpeg
from audio.gazetteer_hotwords import normalize_eastern_digits

LOW_BANDWIDTH_MAX_BYTES = 50 * 1024  # 50 KB target from PLAN.md Section 3
DEFAULT_PIPER_MODELS_DIR = Path(__file__).resolve().parent / "models"

_AR_DIGIT_WORDS: dict[str, str] = {
    "0": "صفر",
    "1": "واحد",
    "2": "اثنان",
    "3": "ثلاثة",
    "4": "أربعة",
    "5": "خمسة",
    "6": "ستة",
    "7": "سبعة",
    "8": "ثمانية",
    "9": "تسعة",
}


@dataclass(frozen=True)
class TTSSynthesisResult:
    """Metadata for an offline synthesized Arabic voice file."""

    output_path: str
    format: str
    backend: str
    voice: str
    spoken_text: str
    size_bytes: int
    size_kb: float
    duration_sec: float
    bitrate_kbps: int | None
    within_low_bandwidth_budget: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _digits_to_arabic_words(digits: str) -> str:
    return " ".join(_AR_DIGIT_WORDS[ch] for ch in digits if ch in _AR_DIGIT_WORDS)


def preprocess_arabic_for_tts(text: str) -> str:
    """Clean Markdown/URLs and expand Syrian tourism phone/emergency codes for natural TTS."""
    if not text:
        return ""

    cleaned = normalize_eastern_digits(text)

    # Replace Markdown links [label](url) -> label, then strip standalone raw URLs
    cleaned = re.sub(r"\[([^\]]+)\]\((?:https?://|www\.)[^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"https?://\S+|www\.\S+", " ", cleaned)

    # Strip Markdown headings, bold/italic markers, inline backticks, and blockquote markers
    cleaned = re.sub(r"(?m)^\s*#{1,6}\s*", "", cleaned)
    cleaned = re.sub(r"(?m)^\s*>\s*", "", cleaned)
    cleaned = re.sub(r"(?m)^\s*[-*•]\s+", "", cleaned)
    cleaned = re.sub(r"\*\*|__|\*|_|`", "", cleaned)

    # Expand Labbaik short-code 011137 / 011-137 into grouped spoken Arabic digits
    cleaned = re.sub(
        r"(?<!\d)011[\s\-]?137(?!\d)",
        "صفر واحد واحد، واحد ثلاثة سبعة",
        cleaned,
    )

    # Expand official Labbaik WhatsApp +963 934 137 137 cleanly
    cleaned = re.sub(
        r"\+963[\s\-]*934[\s\-]*137[\s\-]*137(?!\d)",
        "زائد تسعة ستة ثلاثة، تسعة ثلاثة أربعة، واحد ثلاثة سبعة، واحد ثلاثة سبعة",
        cleaned,
    )

    # Expand national emergency short numbers (112 police, 110 ambulance, 113 fire)
    for code in ("112", "110", "113"):
        spoken = _digits_to_arabic_words(code)
        cleaned = re.sub(rf"(?<!\d){code}(?!\d)", spoken, cleaned)

    # Expand Syrian currency & symbols for smooth vocalization
    cleaned = re.sub(r"ل\.س\.?|SYP", " ليرة سورية ", cleaned)
    cleaned = re.sub(r"\$|USD", " دولار ", cleaned)
    cleaned = re.sub(r"%", " بالمئة ", cleaned)

    # Collapse whitespace and normalize sentence pauses
    cleaned = re.sub(r"\s*\n+\s*", "، ", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip(" ،")
    return cleaned


def detect_arabic_macos_voice(preferred_voice: str = "Majed") -> str | None:
    """Detect an installed macOS `say` Arabic voice (preferring `Majed`)."""
    say_bin = Path("/usr/bin/say")
    if not say_bin.is_file():
        return None
    proc = subprocess.run(
        [str(say_bin), "-v", "?"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None

    arabic_voices: list[str] = []
    for line in proc.stdout.splitlines():
        if re.search(r"\bar[_-][A-Za-z0-9]+\b", line):
            voice_name = line.strip().split()[0]
            arabic_voices.append(voice_name)

    if preferred_voice in arabic_voices:
        return preferred_voice
    return arabic_voices[0] if arabic_voices else None


def resolve_piper_model_path(explicit_path: str | Path | None = None) -> Path | None:
    """Resolve an available Piper Arabic `.onnx` model from arg, env var, or `audio/models/`."""
    candidates: list[Path] = []
    if explicit_path:
        candidates.append(Path(explicit_path))
    env_path = os.getenv("PIPER_MODEL_PATH")
    if env_path:
        candidates.append(Path(env_path))
    if DEFAULT_PIPER_MODELS_DIR.exists():
        candidates.extend(sorted(DEFAULT_PIPER_MODELS_DIR.glob("*.onnx")))
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def _has_piper_python_module() -> bool:
    try:
        import importlib.util

        return importlib.util.find_spec("piper") is not None
    except Exception:
        return False


def build_linux_tts_fallback_command(
    spoken_text: str,
    raw_wav_path: Path,
    *,
    piper_bin: str | None = None,
    piper_model_path: str | Path | None = None,
    espeak_bin: str | None = None,
) -> tuple[str, list[str], str | None]:
    """Build a cross-platform Linux offline TTS command (`piper` preferred, then `espeak-ng`).

    Supports both standalone `piper` binary and `python -m piper` (`piper-tts` package).
    Returns `(backend_name, argv, stdin_text)`.
    """
    resolved_model = resolve_piper_model_path(piper_model_path)
    resolved_piper = piper_bin or shutil.which("piper")
    if resolved_model is not None:
        if resolved_piper:
            return (
                "piper",
                [
                    resolved_piper,
                    "--model",
                    str(resolved_model),
                    "--output_file",
                    str(raw_wav_path),
                ],
                spoken_text,
            )
        if _has_piper_python_module():
            return (
                "piper",
                [
                    sys.executable,
                    "-m",
                    "piper",
                    "--model",
                    str(resolved_model),
                    "--output_file",
                    str(raw_wav_path),
                ],
                spoken_text,
            )

    resolved_espeak = espeak_bin or shutil.which("espeak-ng") or shutil.which("espeak")
    if resolved_espeak:
        return (
            "espeak-ng",
            [resolved_espeak, "-v", "ar", "-s", "155", "-w", str(raw_wav_path), spoken_text],
            None,
        )

    raise RuntimeError(
        "No offline Arabic TTS engine available. Expected macOS `/usr/bin/say` (Majed), "
        "Linux `piper` / `piper-tts` (with `PIPER_MODEL_PATH=<ar.onnx>`), or `espeak-ng`."
    )


def _probe_audio_duration_sec(audio_path: Path, ffmpeg_bin: str) -> float:
    """Measure encoded audio duration in seconds via `ffprobe` or `ffmpeg` stderr."""
    ffprobe_candidate = Path(ffmpeg_bin).with_name("ffprobe")
    ffprobe_bin = (
        str(ffprobe_candidate)
        if ffprobe_candidate.is_file()
        else shutil.which("ffprobe")
    )
    if ffprobe_bin:
        proc = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(audio_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            try:
                return round(float(proc.stdout.strip()), 3)
            except ValueError:
                pass

    proc = subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-i", str(audio_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if match:
        hours, mins, secs = int(match.group(1)), int(match.group(2)), float(match.group(3))
        return round(hours * 3600 + mins * 60 + secs, 3)
    return 0.0


def synthesize_arabic_speech(
    text: str,
    output_path: str | Path,
    *,
    preferred_voice: str = "Majed",
    rate_wpm: int = 175,
    opus_bitrate_kbps: int = 16,
    wav_sample_rate: int = 16000,
    piper_model_path: str | Path | None = None,
    force_linux_fallback: bool = False,
) -> TTSSynthesisResult:
    """Synthesize Arabic speech 100% offline to `.wav` or low-bandwidth `.ogg` (Opus 16 kbps).

    Args:
        text: Raw Arabic/Syrian guidance text (may include Markdown, URLs, or numbers).
        output_path: Destination `.ogg` (Opus low-bandwidth) or `.wav` path.
        preferred_voice: macOS Arabic voice name (defaults to `Majed`).
        rate_wpm: Speaking rate in words per minute for `say`.
        opus_bitrate_kbps: Target Opus bitrate for `.ogg` output (default 16 kbps for <50 KB notes).
        wav_sample_rate: Output sample rate when saving `.wav` (default 16000 Hz).
        piper_model_path: Optional ONNX model path for Linux `piper` fallback.
        force_linux_fallback: Force `piper`/`espeak-ng` path even on macOS (useful for testing).
    """
    spoken_text = preprocess_arabic_for_tts(text)
    if not spoken_text:
        raise ValueError("Cannot synthesize empty Arabic text after preprocessing.")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    ext = out.suffix.lower()
    if ext not in {".ogg", ".opus", ".wav"}:
        raise ValueError(f"Unsupported TTS output extension '{ext}'. Use '.ogg' or '.wav'.")

    ffmpeg_bin = find_ffmpeg()
    prefer_piper = os.getenv("SYRIA_TTS_BACKEND", "").strip().lower() == "piper"
    resolved_piper_model = resolve_piper_model_path(piper_model_path)
    macos_voice = (
        None
        if (force_linux_fallback or prefer_piper)
        else detect_arabic_macos_voice(preferred_voice)
    )

    with tempfile.TemporaryDirectory(prefix="syria_tts_") as tmp_dir:
        tmp_dir_path = Path(tmp_dir)
        if macos_voice is not None:
            backend = "macos_say"
            voice_used = macos_voice
            intermediate_path = tmp_dir_path / "raw_say.aiff"
            cmd = [
                "/usr/bin/say",
                "-v",
                macos_voice,
                "-r",
                str(rate_wpm),
                "-o",
                str(intermediate_path),
                spoken_text,
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if proc.returncode != 0:
                raise RuntimeError(f"macOS `say` failed: {proc.stderr.strip()}")
        else:
            intermediate_path = tmp_dir_path / "raw_fallback.wav"
            backend, cmd, stdin_payload = build_linux_tts_fallback_command(
                spoken_text,
                intermediate_path,
                piper_model_path=resolved_piper_model,
            )
            voice_used = (
                resolved_piper_model.stem
                if (backend == "piper" and resolved_piper_model is not None)
                else "ar"
            )
            proc = subprocess.run(
                cmd,
                input=stdin_payload,
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Fallback TTS `{backend}` failed: {proc.stderr.strip()}")

        if ext in {".ogg", ".opus"}:
            out_format = "ogg_opus"
            bitrate = opus_bitrate_kbps
            ffmpeg_cmd = [
                ffmpeg_bin,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(intermediate_path),
                "-af",
                "silenceremove=start_periods=1:start_silence=0.1:start_threshold=-45dB",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "libopus",
                "-b:a",
                f"{opus_bitrate_kbps}k",
                "-vbr",
                "on",
                "-compression_level",
                "10",
                "-application",
                "voip",
                str(out),
            ]
        else:
            out_format = "wav_pcm16"
            bitrate = None
            ffmpeg_cmd = [
                ffmpeg_bin,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(intermediate_path),
                "-ac",
                "1",
                "-ar",
                str(wav_sample_rate),
                "-c:a",
                "pcm_s16le",
                str(out),
            ]

        enc_proc = subprocess.run(ffmpeg_cmd, capture_output=True, text=True, check=False)
        if enc_proc.returncode != 0:
            raise RuntimeError(
                f"ffmpeg failed encoding '{out}' ({out_format}): {enc_proc.stderr.strip()}"
            )

    size_bytes = out.stat().st_size
    duration_sec = _probe_audio_duration_sec(out, ffmpeg_bin)

    return TTSSynthesisResult(
        output_path=str(out),
        format=out_format,
        backend=backend,
        voice=voice_used,
        spoken_text=spoken_text,
        size_bytes=size_bytes,
        size_kb=round(size_bytes / 1024.0, 2),
        duration_sec=duration_sec,
        bitrate_kbps=bitrate,
        within_low_bandwidth_budget=size_bytes <= LOW_BANDWIDTH_MAX_BYTES,
    )
