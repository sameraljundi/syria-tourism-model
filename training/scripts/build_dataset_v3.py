#!/usr/bin/env python3
"""Assemble clean, balanced, strictly zero-leakage v3 Arabic-first & Syrian Levantine SFT dataset.

Key v3 improvements based on calib_v3 error analysis:
  1. Removes noisy Aya replay artifacts ('الإجابة هي:', tabs, fragments) while preserving
     clean general Arabic + Levantine replay for >=97% ArabicMMLU / AlGhafa retention.
  2. Balances fake-landmark abstention (1x, ~45 items) vs real Syrian geography/landmarks/UNESCO/
     dialects (2x-4x) so the model NEVER falsely abstains on real Syrian sites like Arwad or Bosra.
  3. Enforces automated zero-leakage filtering against ALL 360 held-out eval items AND caps
     all sequences strictly at <= 460 tokens for zero-truncation, zero-Metal-timeout training.
"""

import json
import random
import re
from pathlib import Path
from typing import Dict, List, Set, Tuple

from datasets import load_dataset
from transformers import AutoTokenizer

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

NEUTRAL_SYSTEM_PROMPT = (
    "أنت مساعد ذكي للسياحة والثقافة في سوريا. أجب بدقة ووضوح وإيجاز بنفس لغة ولهجة المستخدم. "
    "إذا لم تكن متأكدًا من وجود معلم أو رقم هاتف أو سعر حي، صرّح بذلك دون اختلاق. "
    "عند طلب حرف واحد فقط أو JSON خام، التزم بالتنسيق المطلوب فقط دون شرح."
)

COMPACT_SYRIA_PROMPT = (
    "أنت «دليل سوريا»، مساعد متخصص للسياحة والتراث في سوريا (14 محافظة). أجب بنفس لغة ولهجة المستخدم بدقة وإيجاز دون اختلاق. "
    "مواقع اليونسكو الرسمية 6 فقط: دمشق القديمة (1979)، بصرى الشام بدرعا (1980)، تدمر بحمص (1980)، حلب القديمة (1986)، قلعة الحصن بحمص وقلعة صلاح الدين باللاذقية (2006)، والقرى الأثرية شمال سوريا (2011). "
    "نواعير حماة وأوغاريت وإيبلا وأفاميا ومعلولا وأرواد على القائمة المؤقتة فقط. "
    "شكاوى السياحة لبيك: 011137، واتساب +963 934 137 137، بريد 137@mots.gov.sy؛ الطوارئ: شرطة 112، إسعاف 110، إطفاء 113."
)

BAD_AYA_SUBSTRINGS = [
    "الإجابة هي:", "الإجابة الصحيحة", "الجواب هو:", "\t", "http://", "https://",
]


def norm_words(text: str) -> Set[str]:
    t = text.lower()
    t = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", t)
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي")
    t = re.sub(r"[^\w\u0600-\u06FF]+", " ", t)
    return {w for w in t.split() if len(w) > 1}


def load_heldout_prompts() -> List[Tuple[str, Set[str]]]:
    heldout = []
    for p in [
        Path("eval/syria_core_eval.jsonl"),
        Path("eval/arabic_mmlu_eval.jsonl"),
        Path("eval/alghafa_eval.jsonl"),
    ]:
        if not p.exists():
            continue
        with p.open("r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                obj = json.loads(line)
                pr = obj["prompt"]
                heldout.append((pr.strip(), norm_words(pr)))
    return heldout


def is_leaked(prompt: str, heldout: List[Tuple[str, Set[str]]], threshold: float = 0.72) -> bool:
    p_strip = prompt.strip()
    pw = norm_words(p_strip)
    for h_raw, hw in heldout:
        if p_strip == h_raw:
            return True
        if pw and hw:
            inter = len(pw & hw)
            union = len(pw | hw)
            if union > 0 and (inter / union) >= threshold:
                return True
    return False


def load_clean_replay_data(rng: random.Random) -> List[Tuple[str, str, str]]:
    replay: List[Tuple[str, str, str]] = []

    # 1. Clean CohereLabs/aya_dataset (filtered for natural prose, no trivia templates)
    print("Loading clean CohereLabs/aya_dataset (arb + ajp) replay...")
    ds_aya = load_dataset("CohereLabs/aya_dataset", split="train", streaming=True)
    arb_pool, ajp_pool = [], []
    for row in ds_aya:
        lc = row.get("language_code", "")
        inp = (row.get("inputs") or "").strip()
        tgt = (row.get("targets") or "").strip()
        if not inp or not tgt or len(inp) > 240 or len(tgt) > 320 or len(tgt) < 25:
            continue
        if any(bad in tgt or bad in inp for bad in BAD_AYA_SUBSTRINGS):
            continue
        if lc == "arb":
            arb_pool.append((inp, tgt))
        elif lc == "ajp":
            ajp_pool.append((inp, tgt))
        if len(arb_pool) >= 1200 and len(ajp_pool) >= 60:
            break
    rng.shuffle(arb_pool)
    for inp, tgt in arb_pool[:220]:
        replay.append((inp, tgt, "replay_aya_arb"))
    for inp, tgt in ajp_pool[:50]:
        replay.append((inp, tgt, "replay_aya_ajp"))

    # 2. Authentic Syrian Arabic <-> English pairs (Elfsong/Syrian_English_Pairs)
    print("Loading Elfsong/Syrian_English_Pairs (apc <-> en)...")
    ds_syr = load_dataset("Elfsong/Syrian_English_Pairs", split="train", streaming=True)
    syr_rows = []
    for row in ds_syr:
        apc = (row.get("apc") or "").strip()
        eng = (row.get("eng") or "").strip()
        if 20 <= len(apc) <= 180 and 20 <= len(eng) <= 180:
            syr_rows.append((apc, eng))
        if len(syr_rows) >= 400:
            break
    rng.shuffle(syr_rows)
    for idx, (apc, eng) in enumerate(syr_rows[:120]):
        if idx % 2 == 0:
            replay.append((f"ترجم الجملة التالية إلى اللهجة السورية (الشامية) بشكل طبيعي:\n{eng}", apc, "replay_syrian_en2apc"))
        else:
            replay.append((f"Translate this Syrian Arabic sentence naturally into English:\n{apc}", eng, "replay_syrian_apc2en"))

    # 3. MBZUAI/ArabicMMLU DEV split ONLY (strictly zero test overlap!)
    print("Loading MBZUAI/ArabicMMLU dev split ONLY...")
    ds_dev = load_dataset("MBZUAI/ArabicMMLU", "All")["dev"]
    letters = ["A", "B", "C", "D", "E"]
    for row in ds_dev:
        opts = []
        for j in range(1, 6):
            val = row.get(f"Option {j}")
            if val is not None and str(val).strip():
                opts.append((letters[j - 1], str(val).strip()))
        ans = str(row["Answer Key"]).strip().upper()
        if ans not in [l for l, _ in opts]:
            continue
        ctx = row.get("Context")
        if ctx and len(str(ctx)) > 350:
            continue
        ctx_block = f"السياق: {ctx.strip()}\n" if ctx and str(ctx).strip() else ""
        opts_text = "\n".join(f"{l}) {t}" for l, t in opts)
        prompt = (
            f"{ctx_block}السؤال: {row['Question'].strip()}\n"
            f"{opts_text}\n"
            f"أجب بحرف إنجليزي واحد فقط ({' أو '.join(l for l, _ in opts)}) دون أي شرح."
        )
        replay.append((prompt, ans, "replay_ammlu_dev"))

    return replay


def main() -> None:
    rng = random.Random(2026)
    reg = load_registry()
    tok = AutoTokenizer.from_pretrained("mlx-community/Qwen3-4B-Instruct-2507-4bit")
    eos = tok.eos_token or "<|im_end|>"

    reg_qa = generate_governorate_and_landmark_qa(reg, rng)
    hand_qa = generate_curated_dialect_dialogues()
    exp_qa = generate_expanded_syria_pairs()
    proc_qa = generate_proclitic_and_vernacular_pairs()
    abst_qa = generate_abstention_traps(rng)
    disamb_qa = generate_disambiguation_examples(reg)
    rag_qa = generate_rag_and_injection_examples(rng)
    multi_qa = generate_multilingual_examples(reg)
    fmt_qa = generate_strict_mcq_and_json(reg, rng)
    replay_qa = load_clean_replay_data(rng)

    # Carefully balanced v3 weighting:
    # - Real Syrian geography, UNESCO, dialects, proclitics, cuisine, complaints, initiatives: STRONG (2x-4x)
    # - Fake-landmark abstentions: MODERATE (1x) so the model abstains on fake names WITHOUT over-abstaining on real sites!
    # - General Arabic + Syrian replay: ~22% share to keep ArabicMMLU & AlGhafa retention >=97%
    raw_pairs: List[Tuple[str, str, str]] = []
    raw_pairs.extend(reg_qa * 2)
    raw_pairs.extend(hand_qa * 4)
    raw_pairs.extend(exp_qa * 3)
    raw_pairs.extend(proc_qa * 3)
    raw_pairs.extend(disamb_qa * 4)
    raw_pairs.extend(rag_qa * 2)
    raw_pairs.extend(multi_qa * 3)
    raw_pairs.extend(fmt_qa * 2)
    # Only 1x on abstention traps (fake landmarks, live phones, foreign scope)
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
        # 80% neutral prompt (forces pure weight-level Syrian knowledge!), 20% compact Syria prompt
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

    out_dir = Path("data/training/v3")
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
