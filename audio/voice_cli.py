"""Unified CLI for Syrian Arabic Voice (TTS & ASR), Hotword Biasing, and Receipt Auditing.

Subcommands:
- `speak`: Offline Arabic TTS via `say -v Majed` + `ffmpeg` to `.wav` and/or <50 KB `.ogg` Opus.
- `transcribe`: Normalizes `.wav`/`.mp3`/`.m4a`/`.ogg` to 16 kHz mono WAV + CPU VAD + Syrian
  hotword prompt (`mlx_whisper` GPU transcription is gated behind explicit `--live-asr`).
- `hotwords`: Prints canonical Syrian global or governorate Whisper prompts & tests post-correction.
- `audit-receipt`: Audits restaurant bills/images for arithmetic padding, prohibited hospitality
  fees, and menu price mismatches, generating bilingual *Labbaik* (`011137`) complaint packets.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from audio.asr_whisper import (
    DEFAULT_EDGE_WHISPER_MODEL,
    SyrianWhisperASR,
)
from audio.gazetteer_hotwords import (
    build_global_hotword_prompt,
    build_governorate_hotword_prompt,
    get_all_governorate_prompts,
    post_correct_syrian_transcript,
)
from audio.receipt_ocr import (
    DEFAULT_SAMPLE_POSTED_MENU,
    audit_receipt,
    render_sample_syrian_receipt_image,
)
from audio.tts_arabic import synthesize_arabic_speech


def _cmd_speak(args: argparse.Namespace) -> int:
    if args.text_file:
        raw_text = Path(args.text_file).read_text(encoding="utf-8")
    elif args.text:
        raw_text = args.text
    else:
        raise ValueError("Provide either `--text` or `--text-file` for `speak`.")

    results = []
    if args.ogg_out:
        res_ogg = synthesize_arabic_speech(
            raw_text,
            args.ogg_out,
            preferred_voice=args.voice,
            rate_wpm=args.rate,
            opus_bitrate_kbps=args.bitrate_kbps,
        )
        results.append(res_ogg.to_dict())

    if args.wav_out:
        res_wav = synthesize_arabic_speech(
            raw_text,
            args.wav_out,
            preferred_voice=args.voice,
            rate_wpm=args.rate,
        )
        results.append(res_wav.to_dict())

    if not args.ogg_out and not args.wav_out:
        if not args.out:
            raise ValueError("Provide `--out`, `--ogg-out`, or `--wav-out` for `speak`.")
        res = synthesize_arabic_speech(
            raw_text,
            args.out,
            preferred_voice=args.voice,
            rate_wpm=args.rate,
            opus_bitrate_kbps=args.bitrate_kbps,
        )
        results.append(res.to_dict())

    payload = results[0] if len(results) == 1 else {"outputs": results}
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def _cmd_transcribe(args: argparse.Namespace) -> int:
    engine = SyrianWhisperASR(model_id=args.model)
    result = engine.transcribe(
        args.input,
        governorate=args.governorate,
        normalized_wav_out=args.wav_out,
        trim_silence=not args.no_trim_silence,
        live_asr=args.live_asr,
    )
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0


def _cmd_hotwords(args: argparse.Namespace) -> int:
    if args.post_correct is not None:
        corrected = post_correct_syrian_transcript(args.post_correct)
        print(
            json.dumps(
                {"raw": args.post_correct, "corrected": corrected},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if args.all_governorates:
        prompts = get_all_governorate_prompts(max_chars=args.max_chars)
        print(json.dumps(prompts, ensure_ascii=False, indent=2))
        return 0

    if args.governorate:
        prompt = build_governorate_hotword_prompt(args.governorate, max_chars=args.max_chars)
        print(
            json.dumps(
                {"scope": args.governorate, "length": len(prompt), "initial_prompt": prompt},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    prompt = build_global_hotword_prompt(max_chars=args.max_chars)
    print(
        json.dumps(
            {"scope": "syria_global", "length": len(prompt), "initial_prompt": prompt},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _cmd_audit_receipt(args: argparse.Namespace) -> int:
    if args.render_sample:
        sample_img = render_sample_syrian_receipt_image(args.render_sample)
        source: str | Path = sample_img
        menu_prices = DEFAULT_SAMPLE_POSTED_MENU if not (args.menu or args.menu_json) else None
    elif args.input:
        source = args.input
        menu_prices = None
    else:
        raise ValueError("Provide `--input <receipt.png|.txt>` or `--render-sample <out.png>`.")

    if args.menu_json:
        menu_prices = json.loads(Path(args.menu_json).read_text(encoding="utf-8"))
    elif args.menu:
        menu_prices = json.loads(args.menu)

    report = audit_receipt(source, posted_menu_prices=menu_prices)
    report_json = report.to_json(indent=2)
    if args.out_json:
        out_path = Path(args.out_json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report_json + "\n", encoding="utf-8")

    print(report_json)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="voice_cli",
        description="Syria Tourism AI — Offline Arabic Voice (TTS/ASR), Hotwords & Receipt Auditor",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # speak
    p_speak = sub.add_parser(
        "speak",
        help="Synthesize offline Arabic voice note (.wav or <50 KB Opus .ogg)",
    )
    p_speak.add_argument("--text", type=str, help="Arabic text to synthesize")
    p_speak.add_argument("--text-file", type=str, help="UTF-8 text file to synthesize")
    p_speak.add_argument("--out", type=str, help="Output .ogg or .wav path")
    p_speak.add_argument("--ogg-out", type=str, help="Low-bandwidth Opus .ogg output path")
    p_speak.add_argument("--wav-out", type=str, help="16 kHz PCM .wav output path")
    p_speak.add_argument("--voice", type=str, default="Majed", help="macOS Arabic voice (default: Majed)")
    p_speak.add_argument("--rate", type=int, default=175, help="Speech rate in WPM (default: 175)")
    p_speak.add_argument(
        "--bitrate-kbps",
        type=int,
        default=16,
        help="Opus bitrate in kbps for low-bandwidth .ogg (default: 16)",
    )
    p_speak.set_defaults(func=_cmd_speak)

    # transcribe
    p_trans = sub.add_parser(
        "transcribe",
        help="Normalize audio to 16 kHz WAV + CPU VAD + Syrian hotword ASR",
    )
    p_trans.add_argument("--input", required=True, type=str, help="Input audio (.ogg, .wav, .mp3, .m4a)")
    p_trans.add_argument("--governorate", type=str, help="Optional Syrian governorate ID or Arabic name")
    p_trans.add_argument(
        "--model",
        type=str,
        default=DEFAULT_EDGE_WHISPER_MODEL,
        help=f"MLX Whisper repo/path (default: {DEFAULT_EDGE_WHISPER_MODEL})",
    )
    p_trans.add_argument("--wav-out", type=str, help="Optional output path for normalized 16 kHz WAV")
    p_trans.add_argument(
        "--no-trim-silence",
        action="store_true",
        help="Disable leading/trailing silence trimming",
    )
    p_trans.add_argument(
        "--live-asr",
        action="store_true",
        help="Run live mlx_whisper.transcribe on Metal GPU (omitted by default to stay 100%% CPU)",
    )
    p_trans.set_defaults(func=_cmd_transcribe)

    # hotwords
    p_hot = sub.add_parser(
        "hotwords",
        help="Generate Syrian Whisper initial_prompt hotwords or run phonetic post-correction",
    )
    p_hot.add_argument("--governorate", type=str, help="Syrian governorate ID or Arabic/English name")
    p_hot.add_argument(
        "--all-governorates",
        action="store_true",
        help="Output prompts for all 14 Syrian governorates",
    )
    p_hot.add_argument("--max-chars", type=int, default=750, help="Prompt character budget (default: 750)")
    p_hot.add_argument("--post-correct", type=str, help="Run Syrian ASR phonetic post-correction on text")
    p_hot.set_defaults(func=_cmd_hotwords)

    # audit-receipt
    p_rec = sub.add_parser(
        "audit-receipt",
        help="Audit Syrian restaurant bill/image for overcharges & draft Labbaik 011137 complaint",
    )
    p_rec.add_argument("--input", type=str, help="Path to receipt image (.png) or text (.txt)")
    p_rec.add_argument(
        "--render-sample",
        type=str,
        help="Render a sample Syrian restaurant receipt PNG to this path and audit it",
    )
    p_rec.add_argument("--menu", type=str, help="Inline JSON dict of posted menu prices in SYP")
    p_rec.add_argument("--menu-json", type=str, help="Path to JSON file of posted menu prices in SYP")
    p_rec.add_argument("--out-json", type=str, help="Write structured ReceiptAuditReport JSON to file")
    p_rec.set_defaults(func=_cmd_audit_receipt)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
