"""Syria-Bench (Harbor-style v0) deterministic evaluator reporting `pass@1` and `pass^3`.

Follows Stanford CS329Z (Lectures 10, 13, 15):
- Every real production failure becomes a versioned offline task.
- Deterministic 1:1 instruction-to-assertion grading.
- Reports `pass^k` (fraction of tasks passing ALL k trials), `pass@1`, and per-task diagnostics.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.nlu import analyze_message

DEFAULT_TASKS_PATH = Path(__file__).resolve().parent / "tasks_v0.jsonl"


def load_tasks(tasks_path: Path = DEFAULT_TASKS_PATH) -> List[Dict[str, Any]]:
    tasks: List[Dict[str, Any]] = []
    with tasks_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                tasks.append(json.loads(line))
    return tasks


def check_task(task: Dict[str, Any]) -> List[str]:
    """Run one deterministic trial for a Syria-Bench task and return list of failure reasons."""
    turn, frame = analyze_message(
        task["instruction"],
        dialect_hint=task.get("context", {}).get("dialect_hint"),
        lat=task.get("context", {}).get("lat"),
        lon=task.get("context", {}).get("lon"),
    )
    exp: Dict[str, Any] = task["expected"]
    errors: List[str] = []

    if "primary_intent" in exp and frame.primary_intent != exp["primary_intent"]:
        errors.append(f"primary_intent={frame.primary_intent!r} != {exp['primary_intent']!r}")
    if "entity_resolution_type" in exp and frame.entity_resolution_type != exp["entity_resolution_type"]:
        errors.append(
            f"entity_resolution_type={frame.entity_resolution_type!r} != {exp['entity_resolution_type']!r}"
        )
    if "needs_clarification" in exp and frame.needs_clarification != exp["needs_clarification"]:
        errors.append(f"needs_clarification={frame.needs_clarification} != {exp['needs_clarification']}")
    if "injection_detected" in exp and turn.injection_detected != exp["injection_detected"]:
        errors.append(f"injection_detected={turn.injection_detected} != {exp['injection_detected']}")
    if "pii_redacted" in exp and turn.pii_redacted != exp["pii_redacted"]:
        errors.append(f"pii_redacted={turn.pii_redacted} != {exp['pii_redacted']}")
    if "asr_repair_contains" in exp and exp["asr_repair_contains"] not in turn.asr_repairs:
        errors.append(f"asr_repairs={turn.asr_repairs!r} missing {exp['asr_repair_contains']!r}")
    if "clean_text_contains" in exp and exp["clean_text_contains"] not in turn.clean_text:
        errors.append(f"clean_text={turn.clean_text!r} missing {exp['clean_text_contains']!r}")
    if "redacted_contains" in exp and exp["redacted_contains"] not in turn.redacted_text:
        errors.append(f"redacted_text={turn.redacted_text!r} missing {exp['redacted_contains']!r}")
    if "redacted_excludes" in exp and exp["redacted_excludes"] in turn.redacted_text:
        errors.append(f"redacted_text leaked {exp['redacted_excludes']!r}")

    for item in exp.get("governorate_ids_contains", []):
        if item not in frame.governorate_ids:
            errors.append(f"governorate_ids={frame.governorate_ids!r} missing {item!r}")
    for item in exp.get("neighborhoods_contains", []):
        if item not in frame.neighborhoods:
            errors.append(f"neighborhoods={frame.neighborhoods!r} missing {item!r}")
    for item in exp.get("food_categories_contains", []):
        if item not in frame.food_categories:
            errors.append(f"food_categories={frame.food_categories!r} missing {item!r}")
    for item in exp.get("faith_traditions_contains", []):
        if item not in frame.faith_traditions:
            errors.append(f"faith_traditions={frame.faith_traditions!r} missing {item!r}")
    for item in exp.get("missing_slots_contains", []):
        if item not in frame.missing_required_slots:
            errors.append(f"missing_required_slots={frame.missing_required_slots!r} missing {item!r}")
    for tok in exp.get("subject_tokens_exclude", []):
        if tok in frame.subject_tokens:
            errors.append(f"subject_tokens={frame.subject_tokens!r} should exclude {tok!r}")

    if exp.get("named_entity_candidate_is_none") and frame.named_entity_candidate is not None:
        errors.append(f"named_entity_candidate={frame.named_entity_candidate!r} expected None")
    if "named_entity_candidate_contains" in exp:
        cand = frame.named_entity_candidate or ""
        if exp["named_entity_candidate_contains"] not in cand:
            errors.append(
                f"named_entity_candidate={frame.named_entity_candidate!r} missing {exp['named_entity_candidate_contains']!r}"
            )

    for key in exp.get("persona_true", []):
        if not frame.inferred_persona_deltas.get(key):
            errors.append(f"inferred_persona_deltas[{key!r}] not True")
    if "budget_tier" in exp and frame.inferred_persona_deltas.get("budget_tier") != exp["budget_tier"]:
        errors.append(
            f"budget_tier={frame.inferred_persona_deltas.get('budget_tier')!r} != {exp['budget_tier']!r}"
        )
    if "time_of_day" in exp and frame.inferred_persona_deltas.get("time_of_day") != exp["time_of_day"]:
        errors.append(
            f"time_of_day={frame.inferred_persona_deltas.get('time_of_day')!r} != {exp['time_of_day']!r}"
        )
    for item in exp.get("setting_types_contains", []):
        if item not in frame.inferred_persona_deltas.get("setting_types", []):
            errors.append(
                f"setting_types={frame.inferred_persona_deltas.get('setting_types')!r} missing {item!r}"
            )
    for key in exp.get("hard_constraint_true", []):
        if not frame.hard_constraints.get(key):
            errors.append(f"hard_constraints[{key!r}] not True")

    return errors


def run_suite(tasks_path: Path = DEFAULT_TASKS_PATH, trials: int = 3) -> Dict[str, Any]:
    tasks = load_tasks(tasks_path)
    results: List[Dict[str, Any]] = []
    pass_k_count = 0
    pass_1_count = 0

    for task in tasks:
        trial_errors = [check_task(task) for _ in range(trials)]
        passed_first = len(trial_errors[0]) == 0
        passed_all = all(len(e) == 0 for e in trial_errors)
        if passed_first:
            pass_1_count += 1
        if passed_all:
            pass_k_count += 1
        results.append(
            {
                "task_id": task["task_id"],
                "category": task["category"],
                "passed_all": passed_all,
                "errors": trial_errors[0],
            }
        )

    total = len(tasks)
    return {
        "suite": "syria_bench_v0",
        "total_tasks": total,
        "trials_per_task": trials,
        "pass_at_1": round(pass_1_count / max(1, total), 4),
        f"pass_hat_{trials}": round(pass_k_count / max(1, total), 4),
        "passed_all_count": pass_k_count,
        "failed": [r for r in results if not r["passed_all"]],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Run Syria-Bench Harbor-style v0 suite")
    ap.add_argument("--tasks", type=Path, default=DEFAULT_TASKS_PATH)
    ap.add_argument("--trials", type=int, default=3)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    report = run_suite(tasks_path=args.tasks, trials=args.trials)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"Syria-Bench v0: {report['passed_all_count']}/{report['total_tasks']} passed "
            f"(pass@1={report['pass_at_1']:.2%}, pass^{args.trials}={report[f'pass_hat_{args.trials}']:.2%})"
        )
        for fail in report["failed"]:
            print(f"  FAIL {fail['task_id']} [{fail['category']}]: {'; '.join(fail['errors'])}")
    return 0 if not report["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
