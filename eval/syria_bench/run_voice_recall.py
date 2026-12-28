"""Voice-Recall Golden Benchmark (`Recall@1`, `Recall@3`, `Recall@5`) over `voice_recall_golden_100.jsonl`."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

from core.context_compiler.compiler import compile_evidence_pack, render_deterministic_answer
from core.nlu.router import analyze_message

GOLDEN_PATH = Path(__file__).resolve().parent / "voice_recall_golden_100.jsonl"


def run_voice_recall_benchmark(path: Path = GOLDEN_PATH) -> Dict[str, Any]:
    rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    r1 = r3 = r5 = 0
    by_bucket: Dict[str, Dict[str, int]] = defaultdict(lambda: {"total": 0, "r1": 0, "r3": 0, "r5": 0})
    misses: List[Dict[str, Any]] = []

    for row in rows:
        turn, frame = analyze_message(row["query"])
        pack = compile_evidence_pack(turn, frame, limit=6)
        reply = render_deterministic_answer(pack, dialect=turn.dialect)
        expected_any = row["expected_any"]
        sources = pack.filtered_ui_sources

        def _hit_at(k: int) -> bool:
            # Check top-k retrieved sources OR deterministic reply for safety/category cases
            blob = " ".join(
                f"{s.get('name_ar','')} {s.get('name_en','')} {s.get('governorate','')} {s.get('governorate_ar','')}"
                for s in sources[:k]
            )
            if k == 1 and not sources:
                blob = reply
            return any(exp in blob or exp in reply for exp in expected_any) if k >= 3 else (
                any(exp in (f"{sources[0].get('name_ar','')} {sources[0].get('name_en','')} {sources[0].get('governorate','')} {sources[0].get('governorate_ar','')}" if sources else reply) for exp in expected_any)
            )

        h1 = _hit_at(1)
        h3 = _hit_at(3)
        h5 = _hit_at(5)
        r1 += int(h1)
        r3 += int(h3)
        r5 += int(h5)

        b = row["bucket"]
        by_bucket[b]["total"] += 1
        by_bucket[b]["r1"] += int(h1)
        by_bucket[b]["r3"] += int(h3)
        by_bucket[b]["r5"] += int(h5)

        if not h3:
            misses.append({
                "id": row["id"],
                "bucket": b,
                "query": row["query"],
                "verdict": pack.crag_verdict,
                "top3": [s.get("name_ar") for s in sources[:3]],
            })

    total = len(rows)
    return {
        "total": total,
        "recall_at_1": round(r1 / total, 4),
        "recall_at_3": round(r3 / total, 4),
        "recall_at_5": round(r5 / total, 4),
        "by_bucket": {
            b: {
                "total": d["total"],
                "r1": round(d["r1"] / d["total"], 3),
                "r3": round(d["r3"] / d["total"], 3),
            }
            for b, d in by_bucket.items()
        },
        "misses_at_3": misses,
    }


if __name__ == "__main__":
    res = run_voice_recall_benchmark()
    print(json.dumps(res, ensure_ascii=False, indent=2))
