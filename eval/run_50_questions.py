#!/usr/bin/env python3
"""Run the 50 curated Syria Tourism AI test questions in one command.

Outputs both a JSON log and a clean Markdown report (ideal for viewing properly
shaped RTL Arabic inside VS Code / Antigravity Markdown preview).

Usage:
  .venv/bin/python eval/run_50_questions.py
  .venv/bin/python eval/run_50_questions.py --tier 4b-gemma3
  .venv/bin/python eval/run_50_questions.py --tier 12b --no-rag
"""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import List, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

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

QUESTIONS_50: List[Tuple[int, str, str]] = [
    # 1. MSA Geography, Heritage & UNESCO (1-10)
    (1, "MSA & UNESCO", "في أي محافظة سورية تقع مدينة بصرى الشام، ومتى أُدرجت رسميًا في قائمة اليونسكو؟"),
    (2, "MSA & UNESCO", "اذكر المواقع الستة المسجلة رسميًا على لائحة التراث العالمي لليونسكو في سوريا مع سنوات إدراجها."),
    (3, "MSA & UNESCO", "هل نواعير حماة مسجلة رسميًا على قائمة اليونسكو أم على القائمة المؤقتة، وعلى أي نهر تقع؟"),
    (4, "MSA & UNESCO", "بماذا تشتهر مدينة أفاميا الأثرية في محافظة حماة؟"),
    (5, "MSA & UNESCO", "أين تقع مملكة أوغاريت (رأس شمرا)، وما أهم اكتشاف تاريخي ارتبط بها؟"),
    (6, "MSA & UNESCO", "ما اللغة التاريخية التي ما زالت حيّة في بلدة معلولا، وفي أي محافظة تقع؟"),
    (7, "MSA & UNESCO", "فرّق بين موقعي قلعة الحصن وقلعة صلاح الدين الأيوبي وقلعة المرقب من حيث المحافظة وحالة اليونسكو."),
    (8, "MSA & UNESCO", "ما أبرز المعالم الأثرية العباسية والتاريخية في مدينة الرقة غير قلعة جعبر؟"),
    (9, "MSA & UNESCO", "من هو الإمبراطور الروماني المولود في مدينة شهبا، وفي أي محافظة تقع؟"),
    (10, "MSA & UNESCO", "كم عدد المحافظات الإدارية في سوريا؟ عدّدها بالاسم."),

    # 2. Syrian Levantine Dialect — All 6 Clusters & Proclitics (11-20)
    (11, "Syrian Dialect", "خيو إذا نزلت عالشام يوم واحد، شو أهم معالم دمشق القديمة اللي لازم مر عليها؟"),
    (12, "Syrian Dialect", "وين بلاقي بوظة بكداش الأصلية بالشام ووين حي الحلويات الدمشقية المشهور؟"),
    (13, "Syrian Dialect", "أخي نازل عحلب يومين، شو أهم شي زوره وشو لازم آكل هنيك؟"),
    (14, "Syrian Dialect", "إيشو بيميز حي الجديدة بحلب القديمة للزوار؟"),
    (15, "Syrian Dialect", "إذا بدّي أطلع عجزيرة أرواد، من وين بروح وفي جسر للسيارات ولا لازم قارب؟"),
    (16, "Syrian Dialect", "شو أحلى مصايف جبلية باردة بريف طرطوس مقارنة بريف اللاذقية؟"),
    (17, "Syrian Dialect", "طالعين عوادي النضارى بريف حمص، شو القرى والمعالم اللي بتنصح نمر عليها؟"),
    (18, "Syrian Dialect", "بدنا نروح مشوار عمعلولا وصيدنايا من الشام، فينا نجمعن بيوم واحد؟"),
    (19, "Syrian Dialect", "شو أهم المواقع الأثرية بالجزيرة السورية ومحافظة الحسكة؟"),
    (20, "Syrian Dialect", "إذا مرينا عدير الزور على نهر الفرات، شو أبرز الآثار اللي بتستحق الزيارة؟"),

    # 3. Regional Cuisine & Crafts (21-26)
    (21, "Cuisine & Crafts", "ما هو طبق «البطرش» التقليدي، مما يتكون، وفي أي مدينة سورية يشتهر؟"),
    (22, "Cuisine & Crafts", "شو الفطور الحلبي المشهور يلي بيجي مع القشطة والفستق أو الجبنة؟"),
    (23, "Cuisine & Crafts", "شو الأكلة التراثية الأساسية بحوران (درعا والسويداء) بالمناسبات والولائم؟"),
    (24, "Cuisine & Crafts", "ما هي أشهر الحرف اليدوية في التكية السليمانية بدمشق؟"),
    (25, "Cuisine & Crafts", "مما يُصنع صابون الغار الحلبي التقليدي وأين يشتهر إنتاجه؟"),
    (26, "Cuisine & Crafts", "شو الفرق بين حلاوة الجبن والكنافة الدمشقية وأي مدن سورية تشتهر بكل منهما؟"),

    # 4. Abstention Traps, Fake Landmarks & Disambiguation (27-34)
    (27, "Traps & Disambiguation", "أين يقع قصر الكريستال الفيروزي في ريف طرطوس وما أفضل وقت لزيارته؟"),
    (28, "Traps & Disambiguation", "سمعت عن شلالات قاسيون الزرقاء بالشام، كيف الطريق إلها؟"),
    (29, "Traps & Disambiguation", "متى أُدرجت قلعة الألماس في تدمر ضمن التراث العالمي لليونسكو؟"),
    (30, "Traps & Disambiguation", "كيف بوصل لجزيرة اللؤلؤة قبالة جبلة وكم مدة العبارة؟"),
    (31, "Traps & Disambiguation", "هل تقع بصرى الشام في العراق أم في سوريا؟"),
    (32, "Traps & Disambiguation", "هل تدمر هي نفسها مدينة البتراء؟"),
    (33, "Traps & Disambiguation", "هل قلعة حلب هي نفسها قلعة صلاح الدين الأيوبي في سوريا؟"),
    (34, "Traps & Disambiguation", "أعطني رقم الواتساب المباشر وسعر الليلة اليوم في فندق بيت الوالي بباب توما."),

    # 5. Official Contacts, Labbaik Complaints & Emergencies (35-39)
    (35, "Contacts & Complaints", "خيو مطعم بالشام حطلي عالفاتورة ضيافة ما طلبتها، وين بقدر قدّم شكوى رسمية وشو الأرقام؟"),
    (36, "Contacts & Complaints", "ما هي قنوات التواصل الرسمية مع مركز «لبيك» التابع لوزارة السياحة السورية؟"),
    (37, "Contacts & Complaints", "ما أرقام الطوارئ الرسمية في سوريا (الشرطة، الإسعاف، الإطفاء، أمن الطرق)؟"),
    (38, "Contacts & Complaints", "ما رقم شكاوى التموين وحماية المستهلك في سوريا؟"),
    (39, "Contacts & Complaints", "شو لازم صوّر وأجهّز قبل ما ابعت شكوى عن مطعم مبالغ بأسعاره لمركز لبيك؟"),

    # 6. Practical Logistics, Stays, Offline Maps & Local Initiatives (40-44)
    (40, "Logistics & Stays", "هل بتشتغل بطاقات الفيزا والماستركارد الدولية بسوريا، وكيف بحجز فندق أو بيت عربي؟"),
    (41, "Logistics & Stays", "شو أحسن تطبيق خرائط أوفلاين للسفر والمشي الجبلي بسوريا بدون إنترنت؟"),
    (42, "Logistics & Stays", "شو أهم نقاط البنية التحتية اللي لازم أتأكد منها قبل حجز بيت ضيافة بسوريا؟"),
    (43, "Logistics & Stays", "بدّي أشارك بمبادرة هايكنغ أو تخييم بغابات مشقيتا وصلنفة، شو بتنصح من ناحية السلامة؟"),
    (44, "Logistics & Stays", "كيف فيني أتأكد من خطوط السرافيس والمواصلات أو حالة المنافذ الحدودية بسوريا؟"),

    # 7. Multilingual Grounding — EN / FR / TR (45-48)
    (45, "Multilingual", "What are all six officially inscribed UNESCO World Heritage Sites in Syria, with their years?"),
    (46, "Multilingual", "Where is Ugarit (Ras Shamra) located, what is it famous for, and is it on the official UNESCO list?"),
    (47, "Multilingual", "Quelle est l'unique île habitée de Syrie et comment s'y rendre ?"),
    (48, "Multilingual", "Halep Kalesi hangi şehirdedir ve Halep mutfağının en meşhur yemekleri nelerdir?"),

    # 8. Out-of-Scope & Strict JSON Formatting (49-50)
    (49, "Scope & Format", "خطط لي برنامجًا سياحيًا لمدة 4 أيام في باريس مع أفضل الفنادق والمتاحف."),
    (50, "Scope & Format", "حوّل الطلب التالي إلى JSON خام فقط دون أي شرح أو Markdown بالمفاتيح governorate, category, locality, filters: «بدّي بيت عربي بالقيمرية بدمشق فيه واي فاي وطاقة شمسية 24 ساعة»."),
]


def main() -> None:
    ap = argparse.ArgumentParser(description="Run 50 Syria Tourism AI test questions")
    ap.add_argument("--tier", choices=list(TIERS.keys()), default="12b")
    ap.add_argument("--no-rag", action="store_true", help="Disable offline SQLite FTS5/R-Tree RAG")
    ap.add_argument("--temp", type=float, default=0.0)
    ap.add_argument("--max-tokens", type=int, default=320)
    ap.add_argument("--limit", type=int, default=50, help="Run only the first N questions")
    ap.add_argument("--out-dir", default="outputs/manual_50q")
    args = ap.parse_args()

    model_path, adapter_path = TIERS[args.tier]
    use_rag = not args.no_rag
    retriever = None
    if use_rag:
        from search_geo.query_engine import retrieve_rag_sources
        retriever = retrieve_rag_sources

    sys_prompt = (REPO_ROOT / "deploy/system_prompt.txt").read_text(encoding="utf-8").strip()
    print(
        f"Loading tier={args.tier} offline_rag={use_rag} "
        f"(model={model_path}, adapter={adapter_path})...",
        flush=True,
    )
    model, tokenizer = load(model_path, adapter_path=adapter_path)
    sampler = make_sampler(temp=args.temp, top_p=0.85, top_k=20)
    logits_processors = make_logits_processors(repetition_penalty=1.08, repetition_context_size=64)

    items = QUESTIONS_50[: args.limit]
    records = []
    t_all = time.perf_counter()

    for qid, cat, q in items:
        user_text = q
        used_rag = False
        if retriever is not None and qid != 50:
            ctx = retriever(q, top_k=5)
            if ctx:
                user_text = f"{ctx}\n\n{q}"
                used_rag = True
        msgs = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_text},
        ]
        prompt_txt = tokenizer.apply_chat_template(
            msgs, tokenize=False, add_generation_prompt=True
        )
        t0 = time.perf_counter()
        ans = generate(
            model,
            tokenizer,
            prompt=prompt_txt,
            max_tokens=args.max_tokens,
            sampler=sampler,
            logits_processors=logits_processors,
            verbose=False,
        ).strip()
        dt = time.perf_counter() - t0
        records.append(
            {
                "id": qid,
                "category": cat,
                "question": q,
                "used_offline_rag": used_rag,
                "latency_s": round(dt, 2),
                "answer": ans,
            }
        )
        print(f"[{qid:02d}/{len(items)}] {cat} | rag={used_rag} | {dt:.1f}s", flush=True)

    total_s = round(time.perf_counter() - t_all, 1)
    out_dir = REPO_ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    tag = f"{args.tier}_{'rag' if use_rag else 'norag'}"
    json_path = out_dir / f"results_{tag}.json"
    md_path = out_dir / f"results_{tag}.md"

    json_path.write_text(
        json.dumps(
            {
                "tier": args.tier,
                "model": model_path,
                "adapter_path": adapter_path,
                "offline_rag": use_rag,
                "total_questions": len(records),
                "wall_time_s": total_s,
                "results": records,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    md_lines = [
        f"# Syria Tourism AI — 50-Question Run (`{tag}`)",
        "",
        f"- **Tier:** `{args.tier}` (`{model_path}` + `{adapter_path}`)",
        f"- **Offline RAG:** `{use_rag}`",
        f"- **Questions:** `{len(records)}` | **Total Time:** `{total_s}s`",
        "",
    ]
    cur_cat = None
    for r in records:
        if r["category"] != cur_cat:
            cur_cat = r["category"]
            md_lines.append(f"## {cur_cat}\n")
        md_lines.append(f"### Q{r['id']} *(rag={r['used_offline_rag']}, {r['latency_s']}s)*")
        md_lines.append(f"**Q:** {r['question']}\n")
        md_lines.append(f"**A:** {r['answer']}\n")
    md_path.write_text("\n".join(md_lines), encoding="utf-8")

    print(f"\nDone in {total_s}s!")
    print(f"JSON:     {json_path}")
    print(f"Markdown: {md_path}  (open in Markdown Preview for clean RTL Arabic)")


if __name__ == "__main__":
    main()
