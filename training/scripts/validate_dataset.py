#!/usr/bin/env python3
"""Sanity-check MLX chat JSONL files for schema, token lengths, and zero leakage."""

import json
import statistics
from pathlib import Path
from transformers import AutoTokenizer


def main() -> None:
    tok = AutoTokenizer.from_pretrained("mlx-community/Qwen3.5-4B-MLX-4bit")
    heldout = set()
    for ep in ["eval/syria_core_eval.jsonl", "eval/arabic_mmlu_eval.jsonl", "eval/alghafa_eval.jsonl"]:
        with Path(ep).open("r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    heldout.add(json.loads(line)["prompt"].strip())

    for split in ["train", "valid"]:
        p = Path(f"data/training/v1/{split}.jsonl")
        lens = []
        exact_leaks = 0
        empty_ans = 0
        with p.open("r", encoding="utf-8") as f:
            rows = [json.loads(l) for l in f if l.strip()]
        for r in rows:
            msgs = r["messages"]
            assert len(msgs) == 3 and [m["role"] for m in msgs] == ["system", "user", "assistant"]
            if msgs[1]["content"].strip() in heldout:
                exact_leaks += 1
            if not msgs[2]["content"].strip():
                empty_ans += 1
            toks = tok.apply_chat_template(msgs, tokenize=True, return_dict=False)
            lens.append(len(toks))
        print(
            f"{split}: n={len(rows)}, exact_leaks={exact_leaks}, empty_ans={empty_ans}, "
            f"tok_len min={min(lens)} med={int(statistics.median(lens))} p95={sorted(lens)[int(0.95*len(lens))]} max={max(lens)}"
        )
        assert exact_leaks == 0 and empty_ans == 0


if __name__ == "__main__":
    main()
