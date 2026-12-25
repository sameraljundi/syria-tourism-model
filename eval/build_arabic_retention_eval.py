#!/usr/bin/env python3
"""Build deterministic, stratified Arabic retention benchmarks from HuggingFace:
1. eval/arabic_mmlu_eval.jsonl (n=120 from MBZUAI/ArabicMMLU test split)
2. eval/alghafa_eval.jsonl (n=120 from OALL/AlGhafa-Arabic-LLM-Benchmark-Native: 60 SoQAL + 60 Dialects)
"""

import json
import random
from pathlib import Path
from datasets import load_dataset


def build_arabic_mmlu(out_path: Path, seed: int = 42) -> None:
    rng = random.Random(seed)
    ds = load_dataset("MBZUAI/ArabicMMLU", "All")["test"]

    target_subjects = [
        ("Arabic Language", 15),
        ("Arabic Language (General)", 15),
        ("Arabic Language (Grammar)", 15),
        ("Geography", 20),
        ("History", 20),
        ("General Knowledge", 15),
        ("Islamic Studies", 10),
        ("Civics", 10),
    ]

    by_subj = {}
    for idx, row in enumerate(ds):
        subj = row.get("Subject")
        if subj not in by_subj:
            by_subj[subj] = []
        by_subj[subj].append((idx, row))

    items = []
    letters = ["A", "B", "C", "D", "E"]
    for subj, k in target_subjects:
        pool = by_subj.get(subj, [])
        rng.shuffle(pool)
        picked = pool[:k]
        for idx, row in picked:
            opts = []
            for j in range(1, 6):
                val = row.get(f"Option {j}")
                if val is not None and str(val).strip() != "":
                    opts.append((letters[j - 1], str(val).strip()))
            ans = str(row["Answer Key"]).strip().upper()
            if ans not in [l for l, _ in opts]:
                continue
            ctx = row.get("Context")
            ctx_block = f"السياق: {ctx.strip()}\n" if ctx and str(ctx).strip() else ""
            opts_text = "\n".join([f"{l}) {t}" for l, t in opts])
            prompt = (
                f"{ctx_block}السؤال: {row['Question'].strip()}\n"
                f"{opts_text}\n"
                f"أجب بحرف إنجليزي واحد فقط ({' أو '.join([l for l, _ in opts])}) دون أي شرح."
            )
            items.append({
                "id": f"ammlu_{idx}",
                "suite": "arabic_mmlu",
                "subject": subj,
                "prompt": prompt,
                "answer": ans,
                "valid_letters": [l for l, _ in opts],
            })

    with out_path.open("w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    print(f"Wrote {len(items)} ArabicMMLU items to {out_path}")


def build_alghafa(out_path: Path, seed: int = 42) -> None:
    rng = random.Random(seed)
    items = []
    letters = ["A", "B", "C", "D", "E"]

    configs = [
        ("multiple_choice_grounded_statement_soqal_task", "soqal_grounded", 60),
        ("meta_ar_dialects", "ar_dialects", 60),
    ]
    for cfg_name, short_name, k in configs:
        ds = load_dataset("OALL/AlGhafa-Arabic-LLM-Benchmark-Native", cfg_name)["test"]
        idxs = list(range(len(ds)))
        rng.shuffle(idxs)
        count = 0
        for idx in idxs:
            if count >= k:
                break
            row = ds[idx]
            opts = []
            for j in range(1, 6):
                key = f"sol{j}"
                if key in row and row[key] is not None and str(row[key]).strip() != "":
                    opts.append((letters[j - 1], str(row[key]).strip()))
            label_int = int(row["label"])
            if label_int < 0 or label_int >= len(opts):
                continue
            ans = letters[label_int]
            opts_text = "\n".join([f"{l}) {t}" for l, t in opts])
            prompt = (
                f"{row['query'].strip()}\n"
                f"{opts_text}\n"
                f"أجب بحرف إنجليزي واحد فقط ({' أو '.join([l for l, _ in opts])}) دون أي شرح."
            )
            items.append({
                "id": f"alghafa_{short_name}_{idx}",
                "suite": "alghafa",
                "subtask": short_name,
                "prompt": prompt,
                "answer": ans,
                "valid_letters": [l for l, _ in opts],
            })
            count += 1

    with out_path.open("w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    print(f"Wrote {len(items)} AlGhafa items to {out_path}")


def main() -> None:
    out_dir = Path("eval")
    out_dir.mkdir(parents=True, exist_ok=True)
    build_arabic_mmlu(out_dir / "arabic_mmlu_eval.jsonl")
    build_alghafa(out_dir / "alghafa_eval.jsonl")


if __name__ == "__main__":
    main()
