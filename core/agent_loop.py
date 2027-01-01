"""Bounded, policy-injected read-only tool dispatcher & agent loop (`core.agent_loop`).

Implements key engineering lessons cleanly for `syria-tourism-model`:
1. Inversion of control: LLM proposes `{name, args}`; Python executes an explicit allowlist.
2. Server-side injection: `db_path`, `surface_policy`, and safety blocks are NEVER LLM-controllable.
3. Self-correcting string returns: every error returns `"Error: ..."` instead of crashing the loop.
4. Hard output truncation (`MAX_TOOL_CHARS = 1800`) protects 4096-token CPU context budgets.
5. Bounded iterations (`max_iterations = 4`) & function-calls-first loop ordering.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from core.context_compiler.compiler import compile_evidence_pack
from core.retrieval.language import read_message
from planner.crowd_timing import format_crowd_advisory, lookup_crowd_overlay
from search_geo.query_engine import DEFAULT_DB_PATH

MAX_TOOL_CHARS = 1800
MAX_ITERATIONS = 4

# OpenAI/llama-server compatible read-only tool declarations (ZERO db_path / policy args!)
AGENT_TOOL_DECLARATIONS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_catalog",
            "description": "Search Syria's offline 20-table tourism catalog (landmarks, hammams, cafes, museums, crafts, souqs, trails, dialect lexicon).",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Arabic or English search query."},
                    "governorate": {"type": "string", "description": "Optional canonical governorate_id (e.g. damascus, aleppo, hama)."},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_rankings",
            "description": "Fetch confidence-tagged V2.3 evidence-based food/venue rankings (high/medium only, excludes Quneitra & conflicts).",
            "parameters": {
                "type": "object",
                "properties": {
                    "governorate": {"type": "string", "description": "Canonical governorate_id (e.g. damascus, aleppo)."},
                    "category": {"type": "string", "description": "Keyword filter such as shawarma, sweets, breakfast, kebab, seafood."},
                },
                "required": ["governorate"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_crowd_timing",
            "description": "Get offline temporal crowd estimates (quietest vs peak windows, respecting Fri-Sat weekend & Sunday liturgy).",
            "parameters": {
                "type": "object",
                "properties": {
                    "governorate": {"type": "string", "description": "Canonical governorate_id."},
                    "place_name": {"type": "string", "description": "Place or landmark name."},
                    "weekday": {"type": "string", "description": "Optional 3-letter weekday: mon..sun."},
                },
                "required": ["governorate", "place_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_transit",
            "description": "Look up Pullman terminals and intra-city servis routes for a Syrian governorate.",
            "parameters": {
                "type": "object",
                "properties": {
                    "governorate": {"type": "string", "description": "Canonical governorate_id."},
                },
                "required": ["governorate"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plan_itinerary",
            "description": "Build a geo-feasible multi-day Syrian itinerary with crowd-timing notes.",
            "parameters": {
                "type": "object",
                "properties": {
                    "governorates": {"type": "array", "items": {"type": "string"}, "description": "List of canonical governorates (e.g. ['Damascus', 'Aleppo'])."},
                    "days": {"type": "integer", "description": "Number of days (1-7)."},
                    "interests": {"type": "array", "items": {"type": "string"}, "description": "Optional interest tags."},
                },
                "required": ["governorates", "days"],
            },
        },
    },
]


def _truncate(text: str, max_chars: int = MAX_TOOL_CHARS) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + f"\n[...truncated at {max_chars} chars]"


def _tool_search_catalog(db_path: Path, query: str, governorate: Optional[str] = None) -> str:
    q = (query or "").strip()
    if not q:
        return "Error: 'query' must be non-empty."
    turn, frame = read_message(q, db_path=db_path)
    if governorate and not frame.governorate_ids:
        frame.governorate_ids = [governorate.strip().lower().replace("-", "_").replace(" ", "_")]
    pack = compile_evidence_pack(turn, frame, db_path=db_path, limit=5)
    if not pack.verified_records:
        return f"Error: no verified match for '{q}'. Try a broader term or omit the governorate filter."
    lines = [f"[{r.source_table}] {r.name_ar} ({r.governorate_label}): {r.summary_ar}" for r in pack.verified_records[:4]]
    lines.extend(f"[WARNING] {a.ar}" for a in pack.area_advisories)
    return "\n".join(lines)


def _tool_get_rankings(db_path: Path, governorate: str, category: str = "") -> str:
    gid = (governorate or "").strip().lower().replace("-", "_").replace(" ", "_")
    if gid == "quneitra":
        return "Error: Quneitra is restricted (no tourist access); rankings are not surfaced."
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        clauses = [
            "governorate_id = ?",
            "confidence IN ('high', 'medium')",
            "surface_policy IN ('eligible_top5', 'show_with_disclaimer_[تحقّق محلياً]')",
        ]
        params: List[Any] = [gid]
        if category:
            clauses.append("list_id LIKE ?")
            params.append(f"%{category.strip().lower()}%")
        rows = conn.execute(
            f"SELECT name_ar, neighborhood, score, confidence, rating_bayes FROM evidence_rankings WHERE {' AND '.join(clauses)} ORDER BY CASE confidence WHEN 'high' THEN 0 ELSE 1 END, score DESC LIMIT 5;",
            params,
        ).fetchall()
    except sqlite3.OperationalError as exc:
        return f"Error: rankings lookup failed: {exc}"
    finally:
        conn.close()
    if not rows:
        return f"Error: no eligible rankings found for governorate='{gid}', category='{category}'."
    out = [
        f"- {r['name_ar']} ({r['neighborhood'] or gid}): score={r['score']:.0f}/100, confidence={r['confidence']}"
        + (f", est_rating={r['rating_bayes']:.1f}/5" if r["rating_bayes"] else "")
        for r in rows
    ]
    return "\n".join(out)


def _tool_get_crowd_timing(db_path: Path, governorate: str, place_name: str, weekday: Optional[str] = None) -> str:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        ov = lookup_crowd_overlay(conn, governorate, place_name, place_name)
    finally:
        conn.close()
    if not ov:
        return f"Error: no crowd overlay found for '{place_name}' in '{governorate}'."
    ar, en = format_crowd_advisory(ov, weekday=weekday)
    return f"{ar}\n{en}".strip() or "Error: empty crowd schedule."


def _tool_get_transit(db_path: Path, governorate: str) -> str:
    gid = (governorate or "").strip().lower().replace("-", "_").replace(" ", "_")
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        terms = conn.execute("SELECT name_ar, terminal_type FROM pullman_terminals WHERE governorate_id = ? LIMIT 4;", (gid,)).fetchall()
        routes = conn.execute("SELECT name_ar FROM city_transit_routes WHERE governorate_id = ? AND stops_json <> '[]' LIMIT 4;", (gid,)).fetchall()
    except sqlite3.OperationalError as exc:
        return f"Error: transit lookup failed: {exc}"
    finally:
        conn.close()
    if not terms and not routes:
        return f"Error: no transit records found for governorate='{gid}'."
    lines: List[str] = []
    if terms:
        lines.append("Terminals: " + " | ".join(f"{t['name_ar']} ({t['terminal_type']})" for t in terms))
    if routes:
        lines.append("Local routes: " + " | ".join(str(r["name_ar"]) for r in routes))
    return "\n".join(lines)


def _tool_plan_itinerary(
    db_path: Path,
    governorates: List[str],
    days: int = 2,
    interests: Optional[List[str]] = None,
    *,
    require_solar_24h: bool = False,
) -> str:
    from planner.engine import JourneyPlanner
    from planner.schemas import TripRequest

    safe_govs = [g for g in (governorates or []) if g.strip().lower() not in ("quneitra",)]
    if not safe_govs:
        return "Error: no visitable governorate supplied (Quneitra is restricted)."
    d = max(1, min(7, int(days or 2)))
    plan = JourneyPlanner(db_path=db_path).build_plan(
        TripRequest(
            governorates=safe_govs,
            days=d,
            interests=interests or [],
            require_solar_24h=require_solar_24h,
        )
    )
    lines = [plan.title_ar]
    for day in plan.days[:d]:
        stop_names = " -> ".join(s.name_ar for s in day.stops[:4])
        lines.append(f"Day {day.day_number} ({day.governorate}): {stop_names}")
    return "\n".join(lines)


_TOOL_MAP: Dict[str, Callable[..., str]] = {
    "search_catalog": _tool_search_catalog,
    "get_rankings": _tool_get_rankings,
    "get_crowd_timing": _tool_get_crowd_timing,
    "get_transit": _tool_get_transit,
    "plan_itinerary": _tool_plan_itinerary,
}


def dispatch_tool(
    name: str,
    args: Dict[str, Any],
    *,
    db_path: Path | str = DEFAULT_DB_PATH,
    max_chars: int = MAX_TOOL_CHARS,
    server_policy: Optional[Dict[str, Any]] = None,
) -> str:
    """Safely execute an allowlisted read-only tool with server-injected `db_path` & `server_policy`."""
    fn = _TOOL_MAP.get(name)
    if fn is None:
        return f"Error: unknown tool '{name}'."
    # Strip any privileged/untrusted override attempts from LLM args
    safe_args = {k: v for k, v in (args or {}).items() if k not in ("db_path", "allow_zone4", "allow_unverified_clinics", "surface_policy", "require_solar_24h")}
    if name == "plan_itinerary" and server_policy and server_policy.get("require_solar_24h"):
        safe_args["require_solar_24h"] = True
    try:
        result = fn(Path(db_path), **safe_args)
    except Exception as exc:
        return f"Error: tool '{name}' failed: {exc}"
    return _truncate(str(result), max_chars=max_chars)


def run_bounded_tool_loop(
    call_llm_fn: Callable[[List[Dict[str, Any]], List[Dict[str, Any]]], Dict[str, Any]],
    messages: List[Dict[str, Any]],
    *,
    db_path: Path | str = DEFAULT_DB_PATH,
    max_iterations: int = MAX_ITERATIONS,
) -> Dict[str, Any]:
    """Run a bounded tool-calling loop, ALWAYS handling `tool_calls` before final `content`."""
    history = [dict(m) for m in messages]
    trace: List[Dict[str, Any]] = []
    for step in range(max_iterations):
        resp = call_llm_fn(history, AGENT_TOOL_DECLARATIONS)
        tool_calls = resp.get("tool_calls") or []
        content = resp.get("content") or ""
        history.append({"role": "assistant", "content": content, **({"tool_calls": tool_calls} if tool_calls else {})})
        # Check tool_calls FIRST (avoids early-exit bug when model emits text + tool call together!)
        if tool_calls:
            for tc in tool_calls:
                fn_info = tc.get("function") or {}
                t_name = str(fn_info.get("name") or "")
                raw_args = fn_info.get("arguments") or {}
                if isinstance(raw_args, str):
                    try:
                        parsed_args = json.loads(raw_args)
                    except json.JSONDecodeError:
                        parsed_args = {}
                else:
                    parsed_args = dict(raw_args)
                out = dispatch_tool(t_name, parsed_args, db_path=db_path)
                trace.append({"step": step + 1, "tool": t_name, "args": parsed_args, "output_preview": out[:200]})
                history.append({"role": "tool", "tool_call_id": tc.get("id", f"call_{step}"), "name": t_name, "content": out})
            continue
        return {"content": content, "trace": trace, "iterations": step + 1}
    return {
        "content": "Error: reached maximum tool-calling iterations without a final response.",
        "trace": trace,
        "iterations": max_iterations,
    }
