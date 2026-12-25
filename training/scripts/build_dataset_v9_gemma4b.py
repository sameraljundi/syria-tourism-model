#!/usr/bin/env python3
"""Build clean, balanced, anti-hallucination v9 dataset for Gemma-3-4B-IT (clean mobile/edge tier).

Combines v7_gemma's balanced UNESCO + 6-dialect Syrian + multilingual + 38% clean replay
with v8_polish's surgical city-boundary & abstention cards, PLUS explicit anti-drift cards
for the exact micro-hallucinations caught in manual transcript audits:
  - Citadel of Aleppo (قلعة حلب) != Qal'at Salah El-Din (قلعة صلاح الدين بالحفة، اللاذقية)
  - Arwad Island (جزيرة أرواد) is boat-only from Tartus harbor (NO sea bridge!)
  - Batrash (البطرش الحموي) = roasted eggplant + yogurt/tahini + minced meat in Hama
  - Apamea (أفاميا) = famous 2km spiral colonnaded street in Hama
  - Bakdash booza = inside Al-Hamidiyah Souq in Old Damascus (sweets hub = Al-Midan)
Strictly zero-leakage checked against all 360 held-out evaluation prompts.
"""

import json
import random
from pathlib import Path
from typing import Dict, List, Set, Tuple

from transformers import AutoTokenizer

from build_dataset_v3 import (
    NEUTRAL_SYSTEM_PROMPT,
    is_leaked,
    load_clean_replay_data,
    load_heldout_prompts,
)
from build_dataset_v7_gemma import (
    generate_balanced_unesco_inscribed_anchors,
    is_clean_prose,
)
from build_dataset_v8_polish import generate_surgical_v8_pairs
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


def generate_anti_microdrift_cards() -> List[Tuple[str, str, str]]:
    return [
        ("هل قلعة حلب هي نفسها قلعة صلاح الدين الأيوبي في سوريا؟",
         "لا، هما قلعتان مختلفتان تمامًا: قلعة حلب تقع فوق تل أثري وسط مدينة حلب القديمة (يونسكو 1986)، بينما تقع قلعة صلاح الدين الأيوبي في منطقة الحفة بريف محافظة اللاذقية الجبلي (يونسكو 2006 ضمن موقع مشترك مع قلعة الحصن بحمص).",
         "v9_antidrift_msa"),
        ("خيو قلعة حلب نفسها قلعة صلاح الدين ولا غيرها؟",
         "لأ طبعًا غيرها! قلعة حلب موجودة بقلب مدينة حلب القديمة (يونسكو 1986)، أما قلعة صلاح الدين الأيوبي بسوريا فموجودة بمنطقة الحفة بريف اللاذقية وسط الغابات (يونسكو 2006). وبدمشق القديمة جنب الجامع الأموي في ضريح صلاح الدين الأيوبي.",
         "v9_antidrift_lev"),
        ("هل يوجد جسر بحري يربط جزيرة أرواد بمدينة طرطوس أم كيف نصل إليها؟",
         "لا يوجد أي جسر بحري إلى جزيرة أرواد؛ الوصول إليها يتم حصريًا عبر القوارب والمراكب البحرية من ميناء مدينة طرطوس (تستغرق الرحلة نحو 15–20 دقيقة لمسافة 3 كم).",
         "v9_antidrift_msa"),
        ("في جسر بيوصل لجزيرة أرواد بالسيارة ولا لازم قارب؟",
         "لأ ما في جسر أبدًا وما بتفوتها سيارات! جزيرة أرواد قبالة طرطوس بتروحلها حصريًا بقارب بحري من مرفأ طرطوس خلال ربع ساعة تقريبًا، وبتتمشى بحاراتها وقلعتها عالأقدام.",
         "v9_antidrift_lev"),
        ("هل قلعة الحصن في حمص مسجلة رسميًا في اليونسكو أم على القائمة المؤقتة؟",
         "قلعة الحصن في ريف حمص الغربي مسجلة رسميًا على لائحة التراث العالمي لليونسكو منذ عام 2006 (ضمن موقع مشترك مع قلعة صلاح الدين باللاذقية)، وليست على القائمة المؤقتة.",
         "v9_antidrift_msa"),
    ]


def main() -> None:
    rng = random.Random(202609)
    reg = load_registry()
    tok = AutoTokenizer.from_pretrained("mlx-community/gemma-3-4b-it-4bit")
    deployed_sys = Path("deploy/system_prompt.txt").read_text(encoding="utf-8").strip()

    reg_qa_all = generate_governorate_and_landmark_qa(reg, rng)
    reg_qa = []
    tent_count = 0
    for i, item in enumerate(reg_qa_all):
        q, a, tag = item
        if tag.startswith("unesco_tent"):
            if tent_count < 14:
                reg_qa.append(item)
                tent_count += 1
        elif i % 2 == 0 or tag.startswith("unesco") or tag.startswith("cuisine"):
            reg_qa.append(item)

    inscribed_v7 = generate_balanced_unesco_inscribed_anchors()
    surgical_v8 = generate_surgical_v8_pairs()
    antidrift_v9 = generate_anti_microdrift_cards()
    atomic_v5 = generate_atomic_v5_pairs()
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

    raw_pairs: List[Tuple[str, str, str]] = []
    raw_pairs.extend(antidrift_v9 * 2)
    raw_pairs.extend(surgical_v8 * 2)
    raw_pairs.extend(inscribed_v7 * 2)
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
    rng.shuffle(abst_qa)
    raw_pairs.extend(abst_qa[:85])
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
    sys_mode_counts = {"neutral": 0, "deployed": 0}
    dropped_len = 0

    for q, a, tag in clean_pairs:
        is_multi = ("multi_" in tag or tag.endswith("_en") or tag.endswith("_fr") or tag.endswith("_tr"))
        if tag.startswith("replay_"):
            use_deployed = False
        elif is_multi:
            use_deployed = (rng.random() < 0.50)
        else:
            use_deployed = (rng.random() < 0.25)

        sys_p = deployed_sys if use_deployed else NEUTRAL_SYSTEM_PROMPT
        msgs = [
            {"role": "system", "content": sys_p},
            {"role": "user", "content": q},
            {"role": "assistant", "content": a},
        ]
        ftxt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)
        ntok = len(tok.encode(ftxt, add_special_tokens=False))
        max_cap = 1120 if use_deployed else 540
        if ntok > max_cap:
            if use_deployed:
                msgs[0]["content"] = NEUTRAL_SYSTEM_PROMPT
                ftxt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)
                if len(tok.encode(ftxt, add_special_tokens=False)) > 540:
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
            sys_mode_counts["deployed" if use_deployed else "neutral"] += 1

    out_dir = Path("data/training/v9_gemma4b")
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
    }
    (out_dir / "dataset_audit.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
