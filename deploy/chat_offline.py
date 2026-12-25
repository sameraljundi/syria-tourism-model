#!/usr/bin/env python3
"""Offline interactive CLI chat for Syria-Tourism-AI with built-in SQLite FTS5/R-Tree Offline RAG.

Supported verified offline deployment tiers:
  - --tier 12b (Default, Flagship, 8.2 GB total, 100% clean prose, 88.33% Syria-Core):
      mlx-community/gemma-3-12b-it-qat-4bit + outputs/release/syria-tourism-12b-gemma3-adapter
  - --tier 4b-gemma3 (3.5 GB mobile/edge clean-prose tier, 100% clean prose):
      mlx-community/gemma-3-4b-it-4bit + outputs/release/syria-tourism-4b-gemma3-adapter
  - --tier 4b-8bit (4.0 GB standalone Apache 2.0):
      outputs/release/syria-tourism-4b-mlx-8bit
  - --tier 4b-light (2.4 GB ultra-light Apache 2.0):
      mlx-community/Qwen3-4B-Instruct-2507-4bit + outputs/release/syria-tourism-4b-adapter

Supports Arabic (MSA + all 6 Syrian dialects), English, French, and Turkish completely offline.
"""

import argparse
from pathlib import Path
from mlx_lm import generate, load
from mlx_lm.sample_utils import make_logits_processors, make_sampler

TIERS = {
    "12b": (
        "mlx-community/gemma-3-12b-it-qat-4bit",
        "outputs/release/syria-tourism-12b-gemma3-adapter",
    ),
    "4b-gemma3": (
        "mlx-community/gemma-3-4b-it-4bit",
        "outputs/release/syria-tourism-4b-gemma3-adapter",
    ),
    "4b-gemma3-8bit": (
        "outputs/release/syria-tourism-4b-gemma3-mlx-8bit",
        None,
    ),
    "4b-8bit": (
        "outputs/release/syria-tourism-4b-mlx-8bit",
        None,
    ),
    "4b-light": (
        "mlx-community/Qwen3-4B-Instruct-2507-4bit",
        "outputs/release/syria-tourism-4b-adapter",
    ),
}


def main() -> None:
    ap = argparse.ArgumentParser(description="Syria-Tourism-AI Offline CLI")
    ap.add_argument(
        "--tier",
        choices=list(TIERS.keys()),
        default="12b",
        help="Verified offline release tier (default: 12b flagship)",
    )
    ap.add_argument("--model", default=None, help="Override base/fused model path or HF ID")
    ap.add_argument("--adapter-path", default=None, help="Override LoRA adapter path")
    ap.add_argument("--system-prompt", default="deploy/system_prompt.txt")
    ap.add_argument("--no-rag", action="store_true", help="Disable offline SQLite FTS5/R-Tree RAG grounding")
    ap.add_argument("--lat", type=float, default=None, help="Optional GPS latitude for nearby POI boost")
    ap.add_argument("--lon", type=float, default=None, help="Optional GPS longitude for nearby POI boost")
    ap.add_argument("--temp", type=float, default=0.15)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--prompt", default=None, help="Single-shot query (omits interactive loop)")
    ap.add_argument("--audio-in", default=None, help="Transcribe spoken Arabic audio (.wav/.ogg/.m4a/.mp3) as the query")
    ap.add_argument("--voice-out", default=None, help="Synthesize the reply offline to an Arabic .ogg Opus or .wav file")
    args = ap.parse_args()

    default_model, default_adapter = TIERS[args.tier]
    model_path = args.model or default_model
    adapter_path = args.adapter_path if args.adapter_path is not None else default_adapter
    use_rag = not args.no_rag

    repo_root = str(Path(__file__).resolve().parent.parent)
    import sys
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)

    if args.audio_in:
        from audio.asr_whisper import SyrianWhisperASR
        asr_res = SyrianWhisperASR().transcribe(args.audio_in, live_asr=True)
        args.prompt = asr_res.corrected_text
        print(f"[ASR transcript] {args.prompt}", flush=True)

    retriever = None
    if use_rag:
        from search_geo.query_engine import retrieve_rag_sources
        retriever = retrieve_rag_sources

    sys_prompt = Path(args.system_prompt).read_text(encoding="utf-8").strip()
    print(
        f"Loading offline Syria-Tourism-AI (tier={args.tier}, offline_rag={use_rag}, "
        f"model={model_path}, adapter={adapter_path})...",
        flush=True,
    )
    model, tokenizer = load(model_path, adapter_path=adapter_path)
    sampler = make_sampler(temp=args.temp, top_p=0.85, top_k=20)
    logits_processors = make_logits_processors(repetition_penalty=1.08, repetition_context_size=64)

    def augment_prompt(user_text: str) -> str:
        if retriever is not None and "<sources>" not in user_text:
            ctx = retriever(user_text, lat=args.lat, lon=args.lon, top_k=5)
            if ctx:
                return f"{ctx}\n\n{user_text}"
        return user_text

    def reply(history):
        prompt_txt = tokenizer.apply_chat_template(
            history, tokenize=False, add_generation_prompt=True
        )
        return generate(
            model,
            tokenizer,
            prompt=prompt_txt,
            max_tokens=args.max_tokens,
            sampler=sampler,
            logits_processors=logits_processors,
            verbose=False,
        ).strip()

    if args.prompt:
        msgs = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": augment_prompt(args.prompt)},
        ]
        answer = reply(msgs)
        print(answer)
        if args.voice_out:
            from audio.tts_arabic import synthesize_arabic_speech
            tts_res = synthesize_arabic_speech(answer, args.voice_out)
            print(f"[TTS saved] {tts_res.output_path} ({tts_res.size_bytes} bytes)", flush=True)
        return

    print(f"Syria-Tourism-AI ({args.tier}, offline_rag={use_rag}) Ready! Type 'exit' or 'خروج' to quit.\n")
    history = [{"role": "system", "content": sys_prompt}]
    while True:
        try:
            user_in = input("أنت / You > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not user_in or user_in.lower() in {"exit", "quit", "خروج"}:
            break
        history.append({"role": "user", "content": augment_prompt(user_in)})
        ans = reply(history)
        history.append({"role": "assistant", "content": ans})
        print(f"\nدليل سوريا > {ans}\n")


if __name__ == "__main__":
    main()
