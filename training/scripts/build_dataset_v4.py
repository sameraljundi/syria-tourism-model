#!/usr/bin/env python3
"""Assemble high-precision, low-boilerplate, strictly zero-leakage v4 dataset
designed for ALL-36-LAYER LoRA training (factual middle MLPs + dialect + multilingual + RAG).
"""

import json
import random
import re
from pathlib import Path
from typing import Dict, List, Set, Tuple

from transformers import AutoTokenizer

from build_dataset_v3 import (
    COMPACT_SYRIA_PROMPT,
    NEUTRAL_SYSTEM_PROMPT,
    is_leaked,
    load_clean_replay_data,
    load_heldout_prompts,
)
from data_syria_contrastive_v4 import generate_contrastive_v4_pairs
from data_syria_expanded import generate_expanded_syria_pairs
from data_syria_knowledge import (
    generate_curated_dialect_dialogues,
    generate_governorate_and_landmark_qa,
    load_registry,
)
from data_syria_proclitics import generate_proclitic_and_vernacular_pairs
from data_traps_rag_format import (
    generate_abstention_traps,
    generate_disambiguation_examples,
    generate_multilingual_examples,
    generate_rag_and_injection_examples,
    generate_strict_mcq_and_json,
)


def main() -> None:
    rng = random.Random(202604)
    reg = load_registry()
    tok = AutoTokenizer.from_pretrained("mlx-community/Qwen3-4B-Instruct-2507-4bit")
    eos = tok.eos_token or "<|im_end|>"

    reg_qa = generate_governorate_and_landmark_qa(reg, rng)
    hand_qa = generate_curated_dialect_dialogues()
    exp_qa = generate_expanded_syria_pairs()
    proc_qa = generate_proclitic_and_vernacular_pairs()
    v4_qa = generate_contrastive_v4_pairs()
    abst_qa = generate_abstention_traps(rng)
    disamb_qa = generate_disambiguation_examples(reg)
    rag_qa = generate_rag_and_injection_examples(rng)
    multi_qa = generate_multilingual_examples(reg)
    fmt_qa = generate_strict_mcq_and_json(reg, rng)
    replay_qa = load_clean_replay_data(rng)

    # Low-boilerplate, high-signal factual binding mix:
    # - reg_qa at 1x (no repetitive boilerplate overfitting!)
    # - contrastive v4, curated 6-dialect, proclitics, disambiguation, multilingual, RAG: 2x-3x
    # - abstention traps: 1x (clean calibration, zero false abstention on real sites)
    # - clean Arabic + Syrian replay: 1x (~20% share for >=97% ArabicMMLU & AlGhafa retention)
    raw_pairs: List[Tuple[str, str, str]] = []
    raw_pairs.extend(reg_qa)
    raw_pairs.extend(hand_qa * 3)
    raw_pairs.extend(exp_qa * 2)
    raw_pairs.extend(proc_qa * 2)
    raw_pairs.extend(v4_qa * 3)
    raw_pairs.extend(disamb_qa * 3)
    raw_pairs.extend(rag_qa * 2)
    raw_pairs.extend(multi_qa * 2)
    raw_pairs.extend(fmt_qa * 2)
    raw_pairs.extend(abst_qa)
    raw_pairs.extend(replay_qa)

    heldout = load_heldout_prompts()
    clean_pairs: List[Tuple[str, str, str]] = []
    dropped_leaks = 0
    for q, a, tag in raw_pairs:
        if is_leaked(q, heldout):
            dropped_leaks += 1
            continue
        clean_pairs.append((q.strip(), a.strip(), tag))

    rng.shuffle(clean_pairs)

    unique_prompts = list({q for q, _, _ in clean_pairs})
    rng.shuffle(unique_prompts)
    val_prompt_set = set(unique_prompts[: min(160, len(unique_prompts) // 10)])

    train_records, valid_records = [], []
    seen_val: Set[str] = set()
    tag_counts: Dict[str, int] = {}
    dropped_len = 0

    for q, a, tag in clean_pairs:
        sys_p = COMPACT_SYRIA_PROMPT if (rng.random() < 0.20 and not tag.startswith("replay_")) else NEUTRAL_SYSTEM_PROMPT
        msgs = [
            {"role": "system", "content": sys_p},
            {"role": "user", "content": q},
            {"role": "assistant", "content": a},
        ]
        ptxt = tok.apply_chat_template(msgs[:-1], tokenize=False, add_generation_prompt=True)
        ftxt = ptxt + a + eos + "\n"
        if len(tok.encode(ftxt, add_special_tokens=False)) > 460:
            dropped_len += 1
            continue
        rec = {"messages": msgs}
        if q in val_prompt_set:
            if q not in seen_val:
                valid_records.append(rec)
                seen_val.add(q)
        else:
            train_records.append(rec)
            tag_counts[tag] = tag_counts.get(tag, 0) + 1

    out_dir = Path("data/training/v4")
    out_dir.mkdir(parents=True, exist_ok=True)
    for fname, rows in [("train.jsonl", train_records), ("valid.jsonl", valid_records)]:
        with (out_dir / fname).open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    summary = {
        "train_examples": len(train_records),
        "valid_examples": len(valid_records),
        "dropped_leakage_collisions": dropped_leaks,
        "dropped_over_460_toks": dropped_len,
        "heldout_eval_prompts_checked": len(heldout),
        "train_tag_distribution": dict(sorted(tag_counts.items())),
    }
    (out_dir / "dataset_audit.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
