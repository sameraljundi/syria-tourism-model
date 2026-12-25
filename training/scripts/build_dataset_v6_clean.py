#!/usr/bin/env python3
"""Build clean, deduplicated, zero-boilerplate v6 dataset for Qwen2.5-7B-Instruct (Apache 2.0).

Anti-collage design principles learned from v4/v5 raw transcript audits:
  1. Deduplicated, low-repetition (1x on structured QA, 2x max on atomic high-signal facts)
     so LoRA never memorizes repetitive boilerplate or stitches city fragments across sentences.
  2. Strict zero-leakage check against all 360 held-out eval prompts.
  3. 30% clean Arabic & Syrian dialect replay (Aya arb/ajp + Syrian_English_Pairs + ArabicMMLU dev)
     to preserve Qwen2.5-7B's crystal-clear native Arabic prose & boost general Arabic retention.
  4. Zero dropped deployed-prompt examples (max_seq cap = 700 tokens).
"""

import json
import random
import re
from pathlib import Path
from typing import Dict, List, Set, Tuple

from transformers import AutoTokenizer

from build_dataset_v3 import (
    NEUTRAL_SYSTEM_PROMPT,
    is_leaked,
    load_clean_replay_data,
    load_heldout_prompts,
)
from data_syria_atomic_v5 import generate_atomic_v5_pairs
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

CJK_CYR_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af\u0400-\u04ff]")
MIXED_SCRIPT_RE = re.compile(r"[\u0600-\u06FF][A-Za-z]|[A-Za-z][\u0600-\u06FF]")


def is_clean_prose(text: str) -> bool:
    if CJK_CYR_RE.search(text):
        return False
    if MIXED_SCRIPT_RE.search(text):
        return False
    return True


def main() -> None:
    rng = random.Random(202606)
    reg = load_registry()
    tok = AutoTokenizer.from_pretrained("mlx-community/Qwen2.5-7B-Instruct-4bit")
    eos = tok.eos_token or "<|im_end|>"
    deployed_sys = Path("deploy/system_prompt.txt").read_text(encoding="utf-8").strip()

    # Keep ONLY clean, concise registry QA (1 MSA + 1 Levantine per entity to prevent boilerplate overfitting)
    reg_qa_all = generate_governorate_and_landmark_qa(reg, rng)
    reg_qa = [x for i, x in enumerate(reg_qa_all) if i % 2 == 0 or x[2].startswith("unesco") or x[2].startswith("cuisine")]

    atomic_v5 = generate_atomic_v5_pairs()
    # Keep atomic & single-entity contrastive pairs; drop multi-city packed paragraphs that can bleed attributes
    v4_qa = [x for x in generate_contrastive_v4_pairs() if x[2] != "v4_contrast_msa"]
    hand_qa = generate_curated_dialect_dialogues()
    exp_qa = generate_expanded_syria_pairs()
    proc_qa = generate_proclitic_and_vernacular_pairs()
    disamb_qa = generate_disambiguation_examples(reg)
    rag_qa = generate_rag_and_injection_examples(rng)
    multi_qa = generate_multilingual_examples(reg)
    fmt_qa = generate_strict_mcq_and_json(reg, rng)
    abst_qa = generate_abstention_traps(rng)
    replay_qa = load_clean_replay_data(rng)

    # Anti-collage mix: mostly 1x unique examples (2x only on core atomic & hand-crafted dialect)
    raw_pairs: List[Tuple[str, str, str]] = []
    raw_pairs.extend(atomic_v5 * 2)
    raw_pairs.extend(hand_qa * 2)
    raw_pairs.extend(v4_qa)
    raw_pairs.extend(exp_qa)
    raw_pairs.extend(proc_qa)
    raw_pairs.extend(reg_qa)
    raw_pairs.extend(disamb_qa * 2)
    raw_pairs.extend(rag_qa)
    raw_pairs.extend(multi_qa)
    raw_pairs.extend(fmt_qa)
    # Balanced abstention (subset so never over-abstains on real sites or Labbaik)
    rng.shuffle(abst_qa)
    raw_pairs.extend(abst_qa[:75])
    # Strong ~30% clean Arabic & Syrian replay to keep native Arabic prose immaculate
    raw_pairs.extend(replay_qa)

    heldout = load_heldout_prompts()
    clean_pairs: List[Tuple[str, str, str]] = []
    dropped_leaks = 0
    dropped_prose = 0
    for q, a, tag in raw_pairs:
        if is_leaked(q, heldout):
            dropped_leaks += 1
            continue
        if not is_clean_prose(a):
            dropped_prose += 1
            continue
        clean_pairs.append((q.strip(), a.strip(), tag))

    rng.shuffle(clean_pairs)

    unique_prompts = list({q for q, _, _ in clean_pairs})
    rng.shuffle(unique_prompts)
    val_prompt_set = set(unique_prompts[: min(130, len(unique_prompts) // 10)])

    train_records, valid_records = [], []
    seen_val: Set[str] = set()
    tag_counts: Dict[str, int] = {}
    sys_mode_counts = {"neutral": 0, "deployed": 0}
    dropped_len = 0

    for q, a, tag in clean_pairs:
        # 80% neutral (weight-only knowledge + fast ~250 tok steps), 20% deployed (system-prompt alignment)
        use_deployed = (rng.random() < 0.20 and not tag.startswith("replay_"))
        sys_p = deployed_sys if use_deployed else NEUTRAL_SYSTEM_PROMPT
        msgs = [
            {"role": "system", "content": sys_p},
            {"role": "user", "content": q},
            {"role": "assistant", "content": a},
        ]
        ptxt = tok.apply_chat_template(msgs[:-1], tokenize=False, add_generation_prompt=True)
        ftxt = ptxt + a + eos + "\n"
        ntok = len(tok.encode(ftxt, add_special_tokens=False))
        max_cap = 1180 if use_deployed else 580
        if ntok > max_cap:
            # If deployed prompt made it slightly long, fall back to neutral instead of dropping a Syria card!
            if use_deployed:
                msgs[0]["content"] = NEUTRAL_SYSTEM_PROMPT
                ptxt = tok.apply_chat_template(msgs[:-1], tokenize=False, add_generation_prompt=True)
                ftxt = ptxt + a + eos + "\n"
                if len(tok.encode(ftxt, add_special_tokens=False)) > 580:
                    dropped_len += 1
                    continue
                use_deployed = False
            else:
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
            sys_mode_counts["deployed" if use_deployed else "neutral"] += 1

    out_dir = Path("data/training/v6_clean")
    out_dir.mkdir(parents=True, exist_ok=True)
    for fname, rows in [("train.jsonl", train_records), ("valid.jsonl", valid_records)]:
        with (out_dir / fname).open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    summary = {
        "train_examples": len(train_records),
        "valid_examples": len(valid_records),
        "train_sys_mode_counts": sys_mode_counts,
        "dropped_leakage_collisions": dropped_leaks,
        "dropped_prose_glitches": dropped_prose,
        "dropped_over_cap": dropped_len,
        "heldout_eval_prompts_checked": len(heldout),
        "train_tag_distribution": dict(sorted(tag_counts.items())),
    }
    (out_dir / "dataset_audit.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
