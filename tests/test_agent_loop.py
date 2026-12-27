"""Tests for bounded, policy-injected read-only `core.agent_loop`."""

from __future__ import annotations

from typing import Any, Dict, List

from core.agent_loop import MAX_TOOL_CHARS, dispatch_tool, run_bounded_tool_loop


def test_dispatch_tool_blocks_unknown_and_privileged_overrides() -> None:
    assert dispatch_tool("run_python_file", {"file_path": "evil.py"}).startswith("Error: unknown tool")
    # Attempting to override db_path or surface_policy is silently stripped server-side
    out = dispatch_tool("get_rankings", {"governorate": "quneitra", "surface_policy": "eligible_top5"})
    assert out.startswith("Error:") and "Quneitra" in out


def test_dispatch_tool_returns_grounded_results_and_truncates() -> None:
    out = dispatch_tool("search_catalog", {"query": "قهوه النوفره"})
    assert "النوفرة" in out
    long_out = dispatch_tool("search_catalog", {"query": "دمشق"}, max_chars=80)
    assert "[...truncated at 80 chars]" in long_out
    assert MAX_TOOL_CHARS == 1800


def test_bounded_tool_loop_handles_tool_calls_before_text_and_caps_iterations() -> None:
    calls = 0

    def fake_llm(messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> Dict[str, Any]:
        nonlocal calls
        calls += 1
        if calls == 1:
            # Emits BOTH content AND tool_calls -> loop MUST execute tool first (no early break!)
            return {
                "content": "Let me look that up first.",
                "tool_calls": [
                    {
                        "id": "tc_1",
                        "function": {"name": "get_rankings", "arguments": {"governorate": "damascus", "category": "shawarma"}},
                    }
                ],
            }
        return {"content": "Top Damascus pick: مطعم الصديق.", "tool_calls": []}

    res = run_bounded_tool_loop(fake_llm, [{"role": "user", "content": "best shawarma in damascus"}])
    assert res["iterations"] == 2
    assert len(res["trace"]) == 1
    assert res["trace"][0]["tool"] == "get_rankings"
    assert "مطعم الصديق" in res["content"]


def test_plan_itinerary_tool_blocks_quneitra_and_enforces_server_policy() -> None:
    blocked = dispatch_tool("plan_itinerary", {"governorates": ["Quneitra"], "days": 1})
    assert blocked.startswith("Error:") and "Quneitra" in blocked
    ok = dispatch_tool(
        "plan_itinerary",
        {"governorates": ["Damascus"], "days": 1},
        server_policy={"require_solar_24h": True},
    )
    assert "Day 1" in ok and "Damascus" in ok

