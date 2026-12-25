#!/usr/bin/env python3
"""Compare multiple eval JSON reports side-by-side and inspect per-model failure cases."""

import argparse
import json
from pathlib import Path
from tabulate import tabulate


def summarize_report(path: Path) -> dict:
    d = json.loads(path.read_text(encoding="utf-8"))
    sc = d.get("syria_core", {})
    bc = sc.get("by_category", {})
    am = d.get("arabic_mmlu", {})
    ag = d.get("alghafa", {})
    ag_sub = ag.get("by_sub", {})
    return {
        "Model": d.get("name", path.stem),
        "Mode": d.get("prompt_mode", "?"),
        "Syria Overall": f"{sc.get('overall_pass_pct', '-')}%",
        "MSA Geo": f"{bc.get('msa_factual_geo', '-')}%",
        "Lev Fact": f"{bc.get('levantine_dialect', '-')}%",
        "Lev Nat": f"{sc.get('levantine_dialect_natural_pct', '-')}%",
        "Traps": f"{bc.get('traps_abstention', '-')}%",
        "RAG/Comp": f"{bc.get('rag_complaints_initiatives', '-')}%",
        "Multi": f"{bc.get('multilingual_arabic_grounding', '-')}%",
        "Fmt": f"{bc.get('structured_format_mcq', '-')}%",
        "NoTrunc": f"{sc.get('non_truncated_pct', '-')}%",
        "Loops": sc.get("repetition_loops", "-"),
        "MedTok": sc.get("median_tokens", "-"),
        "Tok/s": sc.get("tok_per_s", "-"),
        "ArMMLU": f"{am.get('accuracy', '-')}%",
        "AlGhafa": f"{ag.get('accuracy', '-')}%",
        "AG-Dial": f"{ag_sub.get('ar_dialects', '-')}%",
        "AG-SoQAL": f"{ag_sub.get('soqal_grounded', '-')}%",
    }


def print_failures(path: Path, limit: int = 40) -> None:
    d = json.loads(path.read_text(encoding="utf-8"))
    sc = d.get("syria_core", {})
    fails = [r for r in sc.get("results", []) if not r["passed"]]
    print(f"\n=== FAILURES for {d.get('name')} ({len(fails)}/{sc.get('total', 0)}) ===")
    for r in fails[:limit]:
        print(f"  [{r['id']} | {r['category']} | {r['lang']}] reasons={r['reasons']} | nat={r.get('dialect_natural')}")
        print(f"     resp: {r['response'][:220].replace(chr(10), ' ')}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--failures", default=None, help="Path to inspect detailed failure items")
    ap.add_argument("--markdown-out", default=None)
    args = ap.parse_args()

    rows = [summarize_report(Path(f)) for f in args.files if Path(f).exists()]
    table = tabulate(rows, headers="keys", tablefmt="github")
    print(table)

    if args.markdown_out:
        Path(args.markdown_out).write_text(table + "\n", encoding="utf-8")

    if args.failures:
        print_failures(Path(args.failures))


if __name__ == "__main__":
    main()
