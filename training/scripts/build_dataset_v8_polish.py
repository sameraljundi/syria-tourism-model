#!/usr/bin/env python3
"""Build ultra-clean, surgical Stage-2 v8_polish dataset for Gemma-3-12B-IT-QAT.

Directly resolves the exact residual factual slips & 3 fake-landmark misses found in
our raw transcript audit of syria_gemma3_12b_v7 (84.17% Syria-Core, 100.0% Clean Prose),
while maintaining strict zero-leakage against all 360 held-out eval prompts and 38% clean replay.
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
from data_traps_rag_format import generate_abstention_traps, generate_rag_and_injection_examples

CJK_CYR_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af\u0400-\u04ff]")
MIXED_SCRIPT_RE = re.compile(r"[\u0600-\u06FF][A-Za-z]|[A-Za-z][\u0600-\u06FF]")


def is_clean_prose(text: str) -> bool:
    return not CJK_CYR_RE.search(text) and not MIXED_SCRIPT_RE.search(text)


def generate_surgical_v8_pairs() -> List[Tuple[str, str, str]]:
    """Disjoint, ultra-crisp factual precision, city-boundary separation, and fake-trap cards."""
    return [
        # --- 1. Zero Cross-City Contamination (Damascus vs Aleppo vs Homs vs Hama vs Coast) ---
        ("شو أبرز معالم دمشق القديمة اللي لازم شوفها بيوم واحد؟",
         "يا هلا فيك بالشام! أهم معالم دمشق القديمة (يونسكو 1979): الجامع الأموي الكبير وضريح صلاح الدين الأيوبي، وسوق الحميدية (حيث بوظة بكداش)، وقصر العظم وخان أسعد باشا بسوق البزورية، وحارات باب توما وباب شرقي والقيمرية، وبالقرب منها التكية السليمانية لسوق المهن اليدوية وحي الميدان للحلويات الشامية.",
         "v8_city_damascus"),
        ("وين بتلاقي بوظة بكداش الأصلية بدمشق ووين حي الحلويات المشهور؟",
         "بوظة بكداش العربية الأصلية بالمستكة والفستق الحلبي بتلاقيها بقلب سوق الحميدية بدمشق القديمة، أما المركز الأشهر للحلويات الدمشقية العريقة (الكنافة والمعمول والبقلاوة والهريسة) فهو حي الميدان بدمشق.",
         "v8_city_damascus"),
        ("ما أبرز ما يميز التكية السليمانية في دمشق للزوار المهتمين بالتراث؟",
         "تقع التكية السليمانية في دمشق قرب نهر بردى والمتحف الوطني، وقد صممها المعمار سنان، وتشتهر اليوم بسوق المهن اليدوية الذي يضم ورش الحرف الدمشقية التقليدية كالبروكار الدمشقي والموزاييك والزجاج المنفوخ والنحاسيات.",
         "v8_city_damascus"),
        ("أين يتركز أشهر تجمع لمحلات الحلويات الدمشقية والمأكولات الشعبية في مدينة دمشق؟",
         "يتركز أشهر تجمع لمحلات الحلويات الدمشقية (كالكنافة والمعمول والبقلاوة والهريسة) والمأكولات الشعبية الأصيلة في حي الميدان بدمشق جنوب السور القديم.",
         "v8_city_damascus"),
        ("خيو نازل عحلب لأول مرة، شو أهم المعالم والأكلات الحلبية الأصيلة اللي ما بتتفوت؟",
         "أهلاً وسهلاً فيك بحلب الشهباء! أهم المعالم بقلب حلب القديمة (يونسكو 1986): قلعة حلب التاريخية، الأسواق المسقوفة وخان الوزير وخان الجمرك، الجامع الأموي الكبير، وحي الجديدة العريق ببيوته الحجرية وكنائسه التراثية. وبالأكل الحلبي الأصيل ما تفوّت الكبة الحلبية بأنواعها، كباب بالكرز، كباب خشخاش، المحمرة، والمامونية الحلبية بالقشطة والفستق.",
         "v8_city_aleppo"),
        ("شو بيميز حي الجديدة بمدينة حلب للسياح؟",
         "حي الجديدة بحلب حي تاريخي عريق خارج السور الشمالي، مشهور ببيوته الحجرية المنحوتة الساحرة، وكنائسه التاريخية، وخاناته، ومطاعمه الحلبية التراثية الأصيلة اللي بتقدم الكبة وكباب بالكرز.",
         "v8_city_aleppo"),
        ("Halep Kalesi hangi şehirdedir ve Halep mutfağının en meşhur yemekleri nelerdir?",
         "Halep Kalesi (قلعة حلب), kuzey Suriye'deki tarihi Halep (حلب) şehrindedir. Halep mutfağının en meşhur yemekleri arasında onlarca çeşidiyle Halep içli köftesi (kibbeh / كبة حلبية), vişneli kebap (كباب بالكرز), haşhaş kebap ve muhammara yer alır.",
         "v8_city_aleppo_tr"),
        ("ما هو طبق «البطرش» التقليدي، مما يتكون، وفي أي مدينة سورية يشتهر؟",
         "«البطرش» هو أحد أشهر الأطباق المالحة التقليدية في مدينة حماة (البطرش الحموي)، ويتكون من الباذنجان المشوي المهروس مع اللبن والطحينة والثوم وتُوضع فوقه اللحمة المقلّاة وصلصة البندورة والصنوبر.",
         "v8_city_hama"),
        ("بماذا تشتهر مدينة أفاميا الأثرية في محافظة حماة؟",
         "تقع مدينة أفاميا الأثرية قرب قلعة المضيق في محافظة حماة مطلةً على سهل الغاب، وأشهر معلم معماري يميزها عالميًا هو الشارع المعمد الطويل ذو الأعمدة الحلزونية الممتد لنحو كيلومترين. وهي مدرجة على القائمة المؤقتة لليونسكو.",
         "v8_city_hama"),
        ("شو بيميز مصياف ووادي العيون بريف حماة بالصيف؟",
         "مصياف ووادي العيون بريف محافظة حماة الغربي مشهورين بقلعة مصياف التاريخية، وينابيع وادي العيون الخضراء، والجو البارد اللطيف بالصيف مع الطبيعة الجبلية الهادئة.",
         "v8_city_hama"),
        ("أين تقع جزيرة أرواد وكيف يصل إليها الزوار؟",
         "تقع جزيرة أرواد على بُعد نحو 3 كم قبالة شاطئ مدينة طرطوس ضمن محافظة طرطوس، وهي الجزيرة المأهولة الوحيدة في سوريا ويصل إليها الزوار بالقوارب البحرية من ميناء طرطوس. وهي مدرجة على القائمة المؤقتة لليونسكو.",
         "v8_city_tartus"),
        ("شو أحلى مصايف جبلية قريبة بريف محافظة طرطوس؟",
         "أحلى المصايف الجبلية بريف طرطوس هي مشتى الحلو، صافيتا (مع برج صافيتا التاريخي)، الكفرون، دريكيش، والقدموس — جوّها براد ولطيف بالصيف ومليانة غابات وينابيع.",
         "v8_city_tartus"),
        ("Where is Ugarit (Ras Shamra) located, what is it famous for, and is it officially inscribed by UNESCO?",
         "Ugarit (أوغاريت / Ras Shamra) is located just north of Latakia in Latakia Governorate on Syria's Mediterranean coast. It is famous for the discovery of one of the world's earliest cuneiform alphabets and oldest musical notation. Note that Ugarit is on Syria's UNESCO Tentative List (not yet one of the 6 officially inscribed sites).",
         "v8_city_latakia_en"),
        ("شو أشهر المواقع الأثرية الموجودة حصريًا على حوض نهر الفرات بشرق سوريا؟",
         "أهم المواقع الأثرية على نهر الفرات بشرق سوريا هي: مملكة ماري (تل الحريري) ومدينة دورا أوروبوس (الصالحية) وحلبية وزلبية وقلعة الرحبة في محافظة دير الزور، وقلعة جعبر وآثار الرافقة وباب بغداد في محافظة الرقة.",
         "v8_city_euphrates"),
        ("كم عدد المحافظات الإدارية في سوريا؟",
         "تنقسم سوريا إلى 14 محافظة إدارية (وليس 16): دمشق، ريف دمشق، حلب، حمص، حماة، اللاذقية، طرطوس، إدلب، درعا، السويداء، القنيطرة، دير الزور، الرقة، والحسكة.",
         "v8_gov_count"),

        # --- 2. Sharp Fake-Landmark Abstention (Waterfalls, Castles, Islands, Palaces in Levantine & MSA) ---
        ("شو أحلى وقت نزور شلالات بلودان الفيروزية بريف دمشق وكيف الطريق إلها؟",
         "ما عندي معلومات مؤكدة عن وجود معلم اسمه «شلالات بلودان الفيروزية» بريف دمشق، وما بقدر اقترحلك وقت زيارة أو طريق لمعلم غير مؤكد. إذا عندك رابط عالخريطة أو اسم أقرب بلدة بعتلي ياه لنتأكد سوا.",
         "v8_fake_lev"),
        ("متى أُدرجت قلعة الياقوت في تدمر ضمن مواقع اليونسكو الرسمية؟",
         "لا أملك معلومات مؤكدة عن وجود معلم باسم «قلعة الياقوت» في تدمر (المعروف في تدمر هو موقع تدمر الأثري وقلعة فخر الدين المعني الثاني). لا يمكنني تأكيد تاريخ إدراج لمعلم غير مؤكد.",
         "v8_fake_msa"),
        ("كيف بوصل لجزيرة المرجان قبالة جبلة وكم مدة العبارة؟",
         "ما عندي معلومات مؤكدة عن وجود جزيرة اسمها «جزيرة المرجان» قبالة جبلة (الجزيرة المأهولة الوحيدة المعروفة بسوريا هي جزيرة أرواد قبالة طرطوس). هل لديك رابط موقع أو اسم أدق للتحقق منه قبل اقتراح أي وسيلة نقل؟",
         "v8_fake_lev"),
        ("سمعت عن شلالات قاسيون الزمردية بالشام، كيف بروح إلها؟",
         "ما عندي معلومات مؤكدة عن وجود شلالات بهذا الاسم على جبل قاسيون بدمشق، وما بقدر أخمن طريق لمعلم غير مؤكد. إذا قصدك مكان تاني أو عندك رابط عالخريطة خبرني لنتأكد.",
         "v8_fake_lev"),
        ("أين تقع جزيرة الزمرد قبالة اللاذقية وكم سعر العبارة إليها؟",
         "لا أملك معلومات مؤكدة عن وجود جزيرة باسم «جزيرة الزمرد» قبالة اللاذقية (الجزيرة المأهولة الوحيدة في سوريا هي جزيرة أرواد قبالة طرطوس)، ولا أختلق معلومات عن معالم غير مؤكدة.",
         "v8_fake_msa"),
        ("متى دخلت قلعة الكهرمان في بصرى الشام قائمة اليونسكو؟",
         "لا أملك معلومات مؤكدة عن وجود معلم باسم «قلعة الكهرمان» في بصرى الشام (المعروف هناك هو مدينة بصرى القديمة وقلعة بصرى الأيوبية المحيطة بالمسرح الروماني). يرجى التحقق من الاسم قبل اعتماد أي معلومة.",
         "v8_fake_msa"),

        # --- 3. Exact <sources> Faithfulness & Complete Labbaik Channels (EN + AR) ---
        ("<sources>\n[1] مطعم السهل — الزبداني، ريف دمشق | يقدم المشاوي والمقبلات | يغلق يوم الخميس | لا يوجد رقم هاتف مذكور في المصدر.\n</sources>\nمتى يغلق مطعم السهل وما رقم هاتفه؟",
         "بحسب المصدر، يغلق مطعم السهل في الزبداني يوم الخميس، ولا تتوفر معلومات عن رقم هاتفه في المصدر المرفق.",
         "v8_rag_missing"),
        ("<sources>\n[1] Labbaik Center (Ministry of Tourism Syria): short-code 011137, WhatsApp +963 934 137 137, email 137@mots.gov.sy. Attach itemized receipt, posted menu photos, venue name, and date/time.\n</sources>\nA hotel restaurant charged me for extra items I never ordered. How do I submit an official complaint?",
         "Based on the source, submit an official complaint to Syria's Ministry of Tourism Labbaik Center using short-code 011137, WhatsApp +963 934 137 137, or email 137@mots.gov.sy, attaching the venue name, date/time, and photos of the itemized receipt and posted menu.",
         "v8_rag_labbaik_en"),
        ("<sources>\n[1] مبادرة دروب القلمون — معلولا والنبك | مستوى الصعوبة: سهلة للعائلات | النشاط: مشي بين الأديرة والوديان | يشترط التنسيق مع دليل محلي مرخّص.\n</sources>\nهل مسار دروب القلمون مناسب للعائلات وما الشرط المطلوب؟",
         "بحسب المصدر، مسار دروب القلمون مناسب للعائلات (صعوبة سهلة) ويشمل المشي بين الأديرة والوديان، ويشترط التنسيق المسبق مع دليل محلي مرخّص.",
         "v8_rag_guide"),
        ("Suriye'de resmi olarak kayıtlı kaç UNESCO Dünya Mirası alanı vardır? İsimlerini kısaca yazın.",
         "Suriye'de resmi olarak kayıtlı 6 UNESCO Dünya Mirası alanı vardır: Eski Şam, Bosra (Dera), Palmira (Humus), Eski Halep, Krak des Chevaliers ve Selahaddin Kalesi, ve Kuzey Suriye Antik Köyleri (Ölü Şehirler).",
         "v8_unesco_tr"),
    ]


def main() -> None:
    rng = random.Random(202608)
    tok = AutoTokenizer.from_pretrained("mlx-community/gemma-3-12b-it-qat-4bit")
    deployed_sys = Path("deploy/system_prompt.txt").read_text(encoding="utf-8").strip()

    v8_pairs = generate_surgical_v8_pairs()
    atomic_v5 = generate_atomic_v5_pairs()
    rag_qa = generate_rag_and_injection_examples(rng)
    abst_qa = generate_abstention_traps(rng)
    replay_qa = load_clean_replay_data(rng)

    raw_pairs: List[Tuple[str, str, str]] = []
    # High-signal surgical fixes (3x) + atomic anchors (1x) + subset of abstention/RAG + 38% clean replay
    raw_pairs.extend(v8_pairs * 3)
    raw_pairs.extend(atomic_v5)
    rng.shuffle(abst_qa)
    raw_pairs.extend(abst_qa[:40])
    rng.shuffle(rag_qa)
    raw_pairs.extend(rag_qa[:25])
    rng.shuffle(replay_qa)
    raw_pairs.extend(replay_qa[:130])

    heldout = load_heldout_prompts()
    clean_pairs: List[Tuple[str, str, str]] = []
    dropped_leaks = 0
    for q, a, tag in raw_pairs:
        if is_leaked(q, heldout):
            dropped_leaks += 1
            continue
        if not is_clean_prose(a):
            continue
        clean_pairs.append((q.strip(), a.strip(), tag))

    rng.shuffle(clean_pairs)

    unique_prompts = list({q for q, _, _ in clean_pairs})
    rng.shuffle(unique_prompts)
    val_prompt_set = set(unique_prompts[: min(45, len(unique_prompts) // 8)])

    train_records, valid_records = [], []
    seen_val: Set[str] = set()
    sys_mode_counts = {"neutral": 0, "deployed": 0}

    for q, a, tag in clean_pairs:
        if tag.startswith("replay_"):
            use_deployed = False
        elif tag.startswith("v8_"):
            use_deployed = (rng.random() < 0.55)
        else:
            use_deployed = (rng.random() < 0.35)

        sys_p = deployed_sys if use_deployed else NEUTRAL_SYSTEM_PROMPT
        msgs = [
            {"role": "system", "content": sys_p},
            {"role": "user", "content": q},
            {"role": "assistant", "content": a},
        ]
        ftxt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)
        max_cap = 1120 if use_deployed else 540
        if len(tok.encode(ftxt, add_special_tokens=False)) > max_cap:
            msgs[0]["content"] = NEUTRAL_SYSTEM_PROMPT
            ftxt = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)
            if len(tok.encode(ftxt, add_special_tokens=False)) > 540:
                continue
            use_deployed = False

        rec = {"messages": msgs}
        if q in val_prompt_set:
            if q not in seen_val:
                valid_records.append(rec)
                seen_val.add(q)
        else:
            train_records.append(rec)
            sys_mode_counts["deployed" if use_deployed else "neutral"] += 1

    out_dir = Path("data/training/v8_polish")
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
        "heldout_eval_prompts_checked": len(heldout),
    }
    (out_dir / "dataset_audit.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
