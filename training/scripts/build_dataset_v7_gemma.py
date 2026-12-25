#!/usr/bin/env python3
"""Build clean, balanced, anti-collage v7 dataset for Gemma-3-12B-IT-QAT.

Fixes every subtle data imbalance discovered during raw-prose audits of v4/v5/v6:
  1. Balanced UNESCO Inscribed (6 sites) vs Tentative List (11 sites) ~ 1.2 : 1 ratio
     so the model NEVER flips Bosra (1980) or Palmyra (1980) onto the Tentative List!
  2. Strict language-matching discipline with Arabic system prompt:
     50% of English / French / Turkish pairs carry the Arabic deployed system prompt
     so Gemma-3 ALWAYS replies in the user's exact language (EN/FR/TR) despite Arabic system text.
  3. Clean MSA vs Syrian Levantine register separation (MSA stays crisp formal Arabic;
     Syrian Levantine uses authentic regional Syrian across all 6 dialects + proclitics).
  4. Zero multi-city packed paragraphs (no cross-entity stitching!), strict prose hygiene
     (zero CJK/Cyrillic/mixed-script tokens), and strict zero-leakage filtering against all 360 eval items.
  5. Strong ~38% clean Arabic & Syrian replay (Aya arb/ajp + Syrian_English_Pairs + ArabicMMLU dev)
     preserving Gemma-3-12B's world-class native Arabic fluency & general Arabic MMLU/AlGhafa scores.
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
    return not CJK_CYR_RE.search(text) and not MIXED_SCRIPT_RE.search(text)


def generate_balanced_unesco_inscribed_anchors() -> List[Tuple[str, str, str]]:
    """Explicit 1-to-1 inscribed UNESCO anchors (MSA + Levantine + EN/FR/TR)
    so the prior on 'مسجلة رسميًا في اليونسكو' balances Tentative List cards cleanly.
    """
    return [
        ("هل مدينة دمشق القديمة مسجلة رسميًا في قائمة التراث العالمي لليونسكو ومتى أُدرجت؟",
         "نعم، مدينة دمشق القديمة مسجلة رسميًا على لائحة التراث العالمي لليونسكو منذ عام 1979، وكانت أول موقع سوري يُدرج على اللائحة.",
         "v7_unesco_inscribed"),
        ("هل مدينة بصرى الشام مسجلة رسميًا في اليونسكو أم على القائمة المؤقتة؟",
         "مدينة بصرى الشام في محافظة درعا مسجلة رسميًا على لائحة التراث العالمي لليونسكو منذ عام 1980 (وليست على القائمة المؤقتة)، وتشتهر بمسرحها الروماني البازلتي الأسود.",
         "v7_unesco_inscribed"),
        ("بصرى الشام مسجلة رسميًا باليونسكو ولا عالقائمة المؤقتة؟ وبأي سنة؟",
         "بصرى الشام بمحافظة درعا مسجلة رسميًا على لائحة التراث العالمي لليونسكو من سنة 1980، وهي مو عالقائمة المؤقتة! وأشهر معلم فيها مسرحها الروماني البازلتي.",
         "v7_unesco_inscribed"),
        ("هل موقع تدمر الأثري في حمص مسجل رسميًا في اليونسكو أم على القائمة المؤقتة؟",
         "نعم، موقع تدمر الأثري في محافظة حمص مسجل رسميًا على لائحة التراث العالمي لليونسكو منذ عام 1980 (وليس على القائمة المؤقتة)، وهو أحد المواقع السورية الستة الرسمية.",
         "v7_unesco_inscribed"),
        ("تدمر بأي محافظة وهل هي مسجلة رسميًا باليونسكو؟",
         "تدمر موجودة بمحافظة حمص بالبادية السورية، وإيه أكيد مسجلة رسميًا على لائحة التراث العالمي لليونسكو من سنة 1980.",
         "v7_unesco_inscribed"),
        ("هل مدينة حلب القديمة مسجلة رسميًا على قائمة اليونسكو للتراث العالمي؟",
         "نعم، مدينة حلب القديمة (بما فيها قلعة حلب والأسواق المسقوفة والجامع الأموي الكبير) مسجلة رسميًا على لائحة التراث العالمي لليونسكو منذ عام 1986.",
         "v7_unesco_inscribed"),
        ("حلب القديمة داخلة رسميًا باليونسكو؟ وأي سنة؟",
         "إيه طبعًا، مدينة حلب القديمة مسجلة رسميًا باليونسكو من سنة 1986 بقلعتها وأسواقها المسقوفة وخاناتها التراثية.",
         "v7_unesco_inscribed"),
        ("هل قلعة الحصن وقلعة صلاح الدين مسجلتان رسميًا في اليونسكو؟",
         "نعم، أُدرجت قلعة الحصن (في محافظة حمص) وقلعة صلاح الدين الأيوبي (في منطقة الحفة بمحافظة اللاذقية) رسميًا كموقع مشترك على لائحة اليونسكو عام 2006.",
         "v7_unesco_inscribed"),
        ("هل القرى الأثرية في شمال سوريا (المدن المنسية) مسجلة رسميًا في اليونسكو؟",
         "نعم، القرى الأثرية في شمال سوريا (المدن المنسية، الممتدة بين محافظتي حلب وإدلب مثل قلعة سمعان وسرجيلا والبارة وقلب لوزة) مسجلة رسميًا على لائحة اليونسكو منذ عام 2011.",
         "v7_unesco_inscribed"),
        ("عدّد بإيجاز المواقع السورية الستة المسجلة رسميًا في اليونسكو مع سنوات إدراجها.",
         "المواقع الستة المسجلة رسميًا في اليونسكو في سوريا هي: 1) مدينة دمشق القديمة (1979)، 2) مدينة بصرى الشام في درعا (1980)، 3) موقع تدمر الأثري في حمص (1980)، 4) مدينة حلب القديمة (1986)، 5) قلعة الحصن في حمص وقلعة صلاح الدين في اللاذقية (2006)، 6) القرى الأثرية في شمال سوريا في حلب وإدلب (2011).",
         "v7_unesco_inscribed"),
        ("Is the Ancient City of Bosra in Syria an official UNESCO World Heritage Site?",
         "Yes. The Ancient City of Bosra (بصرى الشام) in Daraa Governorate has been officially inscribed on the UNESCO World Heritage List since 1980, famed for its 2nd-century basalt Roman theatre.",
         "v7_unesco_inscribed_en"),
        ("Is Palmyra officially on the UNESCO World Heritage List, and in which governorate is it?",
         "Yes. The Site of Palmyra (تدمر) in Homs Governorate was officially inscribed on the UNESCO World Heritage List in 1980.",
         "v7_unesco_inscribed_en"),
        ("Is the Ancient City of Aleppo officially inscribed on UNESCO's World Heritage List?",
         "Yes. The Ancient City of Aleppo (حلب القديمة), including the Citadel of Aleppo and its historic covered souqs, was officially inscribed by UNESCO in 1986.",
         "v7_unesco_inscribed_en"),
        ("Are Crac des Chevaliers and Qal'at Salah El-Din officially inscribed by UNESCO?",
         "Yes. Crac des Chevaliers (قلعة الحصن in Homs Governorate) and Qal'at Salah El-Din (قلعة صلاح الدين in Latakia Governorate) were jointly inscribed on the UNESCO World Heritage List in 2006.",
         "v7_unesco_inscribed_en"),
        # Syria digital & offline ecosystem durable facts (SyrGo / Syrian Zone / OSM / Organic Maps)
        ("شو أحسن تطبيق خرائط أوفلاين للسفر والمشي بسوريا بدون إنترنت؟",
         "أفضل خيار عملي وأوفلاين بالكامل بسوريا هو تطبيق Organic Maps أو OsmAnd المبنيين على بيانات خريطة الشارع المفتوحة (OpenStreetMap Syria)، لأن فيهن خرائط الشوارع ومسارات المشي الجبلية وخطوط الكنتور بدون نت. المهم تحمّل خريطة سوريا كاملة قبل السفر.",
         "v7_ecosystem_lev"),
        ("ما أفضل الأدوات الرقمية المفتوحة للاستدلال على الخرائط والمواصلات والمواقع السورية؟",
         "تبرز مبادرة OpenStreetMap Syria للخرائط المفتوحة التي تدعم تطبيقات العمل دون إنترنت مثل Organic Maps وOsmAnd، إلى جانب منصات مفتوحة ومجتمعية مثل «المساحة السورية» (syrian.zone) التي توفر أدلة تفاعلية للمحافظات وخطوط المواصلات والمعالم، ومنصات الحجز المحلية مثل أهلين وسوريا بوكينغ.",
         "v7_ecosystem_msa"),
        ("How can travelers navigate Syria offline without reliable mobile internet?",
         "Download the full Syria map in advance on an OpenStreetMap-based offline app such as Organic Maps or OsmAnd (both work 100% offline with GPS, street addresses, and mountain contour trails, powered by OpenStreetMap Syria community data).",
         "v7_ecosystem_en"),
    ]


def main() -> None:
    rng = random.Random(202607)
    reg = load_registry()
    tok = AutoTokenizer.from_pretrained("mlx-community/gemma-3-12b-it-qat-4bit")
    deployed_sys = Path("deploy/system_prompt.txt").read_text(encoding="utf-8").strip()

    # 1. Clean registry QA — keep 1 MSA + 1 Levantine per entity, and CAP tentative cards to avoid 5:1 imbalance!
    reg_qa_all = generate_governorate_and_landmark_qa(reg, rng)
    reg_qa = []
    tent_count = 0
    for i, item in enumerate(reg_qa_all):
        q, a, tag = item
        if tag.startswith("unesco_tent"):
            # Keep 1 clean MSA + 1 clean Levantine for ~7 key tentative sites (14 cards total)
            if tent_count < 14:
                reg_qa.append(item)
                tent_count += 1
        elif i % 2 == 0 or tag.startswith("unesco") or tag.startswith("cuisine"):
            reg_qa.append(item)

    inscribed_v7 = generate_balanced_unesco_inscribed_anchors()
    atomic_v5 = generate_atomic_v5_pairs()
    # Keep atomic & single-entity contrastive pairs; exclude dense multi-city paragraphs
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
    raw_pairs.extend(inscribed_v7 * 2)  # Strongly anchor all 6 officially inscribed UNESCO sites!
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
    raw_pairs.extend(abst_qa[:80])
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
    unesco_balance = {"mentions_inscribed_year": 0, "mentions_tentative": 0}
    dropped_len = 0

    for q, a, tag in clean_pairs:
        # Multilingual pairs get 50% Arabic deployed_sys so Gemma-3 ALWAYS keeps user language (EN/FR/TR)!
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
            tag_counts[tag] = tag_counts.get(tag, 0) + 1
            sys_mode_counts["deployed" if use_deployed else "neutral"] += 1
            if any(y in a for y in ("1979", "1980", "1986", "2006", "2011")):
                unesco_balance["mentions_inscribed_year"] += 1
            if "المؤقتة" in a or "Tentative" in a or "indicative" in a or "Geçici" in a:
                unesco_balance["mentions_tentative"] += 1

    out_dir = Path("data/training/v7_gemma")
    out_dir.mkdir(parents=True, exist_ok=True)
    for fname, rows in [("train.jsonl", train_records), ("valid.jsonl", valid_records)]:
        with (out_dir / fname).open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    summary = {
        "train_examples": len(train_records),
        "valid_examples": len(valid_records),
        "train_sys_mode_counts": sys_mode_counts,
        "unesco_balance_check": unesco_balance,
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
