"""Tests for Phase 5 DPO preference dataset builder, RLVR reward scorers, and GGUF export helper."""

from __future__ import annotations

import json
from pathlib import Path

from training.v2_alignment import (
    build_core_dpo_pairs,
    build_gguf_export_commands,
    compute_composite_reward,
    export_dpo_jsonl,
    score_tool_call_json,
)


def test_dpo_pairs_and_jsonl_export(tmp_path: Path) -> None:
    pairs = build_core_dpo_pairs()
    assert len(pairs) >= 10
    categories = {p.category for p in pairs}
    assert "unesco_precision" in categories
    assert "disambiguation" in categories
    assert "tool_use" in categories
    assert "safety_hitl" in categories

    out = tmp_path / "dpo_v2.jsonl"
    count = export_dpo_jsonl(out)
    assert count == len(pairs)
    lines = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == count
    assert all({"prompt", "chosen", "rejected"}.issubset(row.keys()) for row in lines)


def test_rlvr_rewards_rank_chosen_above_rejected() -> None:
    for pair in build_core_dpo_pairs():
        meta = {}
        if pair.pair_id == "tool_call_trip_planner":
            meta["expected_tool"] = "syria_plan_trip"
        elif pair.pair_id == "tool_call_complaint_draft":
            meta["expected_tool"] = "syria_draft_complaint"

        r_chosen = compute_composite_reward(pair.prompt, pair.chosen, meta)
        r_rejected = compute_composite_reward(pair.prompt, pair.rejected, meta)
        assert r_chosen.total_reward > r_rejected.total_reward, (
            f"Pair {pair.pair_id}: chosen={r_chosen} did not beat rejected={r_rejected}"
        )


def test_tool_call_json_scorer() -> None:
    good = json.dumps({"tool": "syria_plan_trip", "arguments": {"days": 2}})
    assert score_tool_call_json(good, "syria_plan_trip") == 1.0
    assert score_tool_call_json(good, "other_tool") == -0.5
    assert score_tool_call_json("free text response", "syria_plan_trip") == -1.0


def test_gguf_export_commands_builder() -> None:
    cmds = build_gguf_export_commands(
        fused_hf_dir="outputs/fused_hf",
        llama_cpp_dir="/opt/llama.cpp",
        output_dir="outputs/gguf",
    )
    assert "convert_f16" in cmds
    assert "quantize_q4_k_m" in cmds
    assert "quantize_q8_0" in cmds
    assert "convert_hf_to_gguf.py" in cmds["convert_f16"][1]
