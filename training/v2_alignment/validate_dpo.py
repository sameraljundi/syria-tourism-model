"""CI validator for DPO alignment JSONL batches (PR 2).

Enforces:
- Required schema fields (`pair_id`, `prompt`, `chosen`, `rejected`, `category`, `dialect`)
- Unique `pair_id` and near-unique `prompt` (duplicate detection)
- Same-language rule: Arabic-script `chosen` cannot pair with English-only `rejected`
  (prevents lazy "Arabic good, English bad" DPO shortcuts)
- Registry-driven RLVR reward ordering (`chosen_reward > rejected_reward`)
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set

from training.v2_alignment.rlvr_rewards import compute_composite_reward

REQUIRED_DPO_KEYS: tuple[str, ...] = ("pair_id", "category", "dialect", "prompt", "chosen", "rejected")
_ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z]{2,}")


@dataclass
class DPOValidationReport:
    pairs_checked: int = 0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def _is_primarily_arabic(text: str) -> bool:
    ar_count = len(_ARABIC_CHAR_RE.findall(text))
    lat_count = len(_LATIN_WORD_RE.findall(text))
    return ar_count >= 5 and ar_count >= lat_count


def _is_english_only(text: str) -> bool:
    return len(_ARABIC_CHAR_RE.findall(text)) == 0 and len(_LATIN_WORD_RE.findall(text)) >= 3


def validate_dpo_jsonl(jsonl_path: Path | str) -> DPOValidationReport:
    path = Path(jsonl_path)
    report = DPOValidationReport()
    if not path.exists():
        report.errors.append(f"DPO file not found: {path}")
        return report

    seen_ids: Set[str] = set()
    seen_prompts: Dict[str, str] = {}

    for line_no, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            report.errors.append(f"line {line_no}: invalid JSON: {exc}")
            continue

        report.pairs_checked += 1
        missing = [k for k in REQUIRED_DPO_KEYS if not row.get(k)]
        if missing:
            report.errors.append(f"line {line_no}: missing required keys {missing}")
            continue

        pid = str(row["pair_id"])
        if pid in seen_ids:
            report.errors.append(f"line {line_no}: duplicate pair_id '{pid}'")
        seen_ids.add(pid)

        norm_prompt = re.sub(r"\s+", " ", str(row["prompt"]).strip().lower())
        if norm_prompt in seen_prompts:
            report.warnings.append(
                f"line {line_no} ({pid}): duplicate prompt matching '{seen_prompts[norm_prompt]}'"
            )
        seen_prompts[norm_prompt] = pid

        chosen = str(row["chosen"])
        rejected = str(row["rejected"])
        dialect = str(row["dialect"]).strip().lower()
        category = str(row["category"]).strip().lower()

        # Prevent easy cross-language shortcut negatives on non-tool-call pairs
        if category != "tool_use" and _is_primarily_arabic(chosen) and _is_english_only(rejected):
            report.errors.append(
                f"{pid}: language mismatch — Arabic chosen paired with English-only rejected"
            )

        # Build RLVR metadata hint for tool_use pairs
        meta = {"expect_arabic": dialect != "en"}
        if category == "tool_use":
            try:
                parsed_tool = json.loads(chosen)
                if isinstance(parsed_tool, dict) and parsed_tool.get("tool"):
                    meta["expected_tool"] = str(parsed_tool["tool"])
            except json.JSONDecodeError:
                pass

        # Categories scored deterministically by RLVR vs. those requiring human spot-check
        _HUMAN_SPOT_CHECK_CATEGORIES = {"rag_grounding", "itinerary", "dialect", "style_cleanliness"}
        c_reward = compute_composite_reward(row["prompt"], chosen, meta).total_reward
        r_reward = compute_composite_reward(row["prompt"], rejected, meta).total_reward
        if c_reward < r_reward:
            report.errors.append(
                f"{pid}: chosen reward ({c_reward}) is lower than rejected reward ({r_reward})"
            )
        elif c_reward == r_reward:
            if category in _HUMAN_SPOT_CHECK_CATEGORIES:
                report.warnings.append(
                    f"{pid}: reward tie ({c_reward}) in '{category}' — queued for human spot-check"
                )
            else:
                report.errors.append(
                    f"{pid}: chosen reward ({c_reward}) must exceed rejected reward ({r_reward})"
                )

    return report


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/training/dpo_v2_core.jsonl")
    report = validate_dpo_jsonl(target)
    print(
        json.dumps(
            {
                "ok": report.ok,
                "pairs_checked": report.pairs_checked,
                "errors": report.errors,
                "warnings": report.warnings,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
