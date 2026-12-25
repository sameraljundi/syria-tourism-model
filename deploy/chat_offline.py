#!/usr/bin/env python3
"""Offline interactive CLI chat for Syria-Tourism-AI (Flagship 12B & Ultra-Light 4B).

Supported verified offline deployment tiers:
  - --tier 12b (Default, Flagship, 8.2 GB total, 100% clean prose, 88.33% Syria-Core):
      mlx-community/gemma-3-12b-it-qat-4bit + outputs/release/syria-tourism-12b-gemma3-adapter
  - --tier 4b-8bit (4.0 GB standalone Apache 2.0, faster on 8 GB devices):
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
    ap.add_argument("--temp", type=float, default=0.15)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--prompt", default=None, help="Single-shot query (omits interactive loop)")
    args = ap.parse_args()

    default_model, default_adapter = TIERS[args.tier]
    model_path = args.model or default_model
    adapter_path = args.adapter_path if args.adapter_path is not None else default_adapter

    sys_prompt = Path(args.system_prompt).read_text(encoding="utf-8").strip()
    print(
        f"Loading offline Syria-Tourism-AI (tier={args.tier}, model={model_path}, adapter={adapter_path})...",
        flush=True,
    )
    model, tokenizer = load(model_path, adapter_path=adapter_path)
    sampler = make_sampler(temp=args.temp, top_p=0.85, top_k=20)
    logits_processors = make_logits_processors(repetition_penalty=1.08, repetition_context_size=64)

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
            {"role": "user", "content": args.prompt},
        ]
        print(reply(msgs))
        return

    print(f"Syria-Tourism-AI ({args.tier}) Offline Ready! Type 'exit' or 'خروج' to quit.\n")
    history = [{"role": "system", "content": sys_prompt}]
    while True:
        try:
            user_in = input("أنت / You > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not user_in or user_in.lower() in {"exit", "quit", "خروج"}:
            break
        history.append({"role": "user", "content": user_in})
        ans = reply(history)
        history.append({"role": "assistant", "content": ans})
        print(f"\nدليل سوريا > {ans}\n")


if __name__ == "__main__":
    main()
