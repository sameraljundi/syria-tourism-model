"""Phase 5 Model v2 alignment: DPO preference pairs, RLVR reward scorers, and GGUF export helper."""

from training.v2_alignment.dpo_builder import (
    DPOPair,
    build_core_dpo_pairs,
    export_dpo_jsonl,
)
from training.v2_alignment.export_gguf_plan import build_gguf_export_commands
from training.v2_alignment.rlvr_rewards import (
    RewardBreakdown,
    compute_composite_reward,
    score_no_english_leak,
    score_no_meta_citations,
    score_tool_call_json,
    score_unesco_accuracy,
    score_verified_contact,
)

__all__ = [
    "DPOPair",
    "RewardBreakdown",
    "build_core_dpo_pairs",
    "build_gguf_export_commands",
    "compute_composite_reward",
    "export_dpo_jsonl",
    "score_no_english_leak",
    "score_no_meta_citations",
    "score_tool_call_json",
    "score_unesco_accuracy",
    "score_verified_contact",
]
