#!/usr/bin/env python3
"""Audit saved eval JSON responses and optionally re-score with updated rules without re-running inference."""

import argparse
import json
from pathlib import Path
from run_eval import score_syria_item


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("report_json", help="Path to saved eval JSON report")
    ap.add_argument("--category", default=None, help="Filter failure inspection by category")
    ap.add_argument("--show-all", action="store_true")
    args = ap.parse_args()

    items_by_id = {}
    with Path("eval/syria_core_eval.jsonl").open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                it = json.loads(line)
                items_by_id[it["id"]] = it

    rep = json.loads(Path(args.report_json).read_text(encoding="utf-8"))
    results = rep.get("syria_core", {}).get("results", [])
    shown = 0
    for r in results:
        if args.category and r["category"] != args.category:
            continue
        if not args.show_all and r["passed"]:
            continue
        it = items_by_id[r["id"]]
        print(f"--- [{r['id']}] ({r['category']} | {r['lang']}) passed={r['passed']} reasons={r['reasons']} ---")
        print(f"Q: {it['prompt'][:160]}")
        print(f"A: {r['response'][:320].replace(chr(10), ' ')}")
        shown += 1
    print(f"\nTotal shown: {shown}")


if __name__ == "__main__":
    main()
