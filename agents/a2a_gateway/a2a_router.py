"""Live A2A (Agent-to-Agent) JSON-RPC 2.0 Task Router (`POST /a2a`).

Supports standard A2A methods:
- `message/send`: execute a deterministic tourism exchange or curation skill and return a Task artifact
- `tasks/get`: retrieve a previously created task by `id`
- `tasks/cancel`: mark a task canceled

Zero LLM requirement — routes directly to the grounded SQLite/registry engines and MCP tools.
"""

from __future__ import annotations

import json
import uuid
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Callable, Coroutine, Dict, Optional, Tuple

MAX_STORED_TASKS = 250


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_skill_and_args(params: Dict[str, Any]) -> Tuple[Optional[str], Dict[str, Any]]:
    """Extract `(skill_name, arguments)` from an A2A `message/send` params object."""
    msg = params.get("message") or {}
    parts = msg.get("parts") or []
    for part in parts:
        if not isinstance(part, dict):
            continue
        if part.get("kind") == "data" and isinstance(part.get("data"), dict):
            d = part["data"]
            skill = d.get("skill") or d.get("tool") or d.get("name")
            args = d.get("arguments") or d.get("args") or {}
            if isinstance(skill, str) and isinstance(args, dict):
                return skill.strip(), args
        if part.get("kind") == "text" and isinstance(part.get("text"), str):
            txt = part["text"].strip()
            # Allow raw JSON command inside text part
            if txt.startswith("{"):
                try:
                    parsed = json.loads(txt)
                    skill = parsed.get("skill") or parsed.get("tool") or parsed.get("name")
                    args = parsed.get("arguments") or parsed.get("args") or {}
                    if isinstance(skill, str) and isinstance(args, dict):
                        return skill.strip(), args
                except json.JSONDecodeError:
                    pass
            # Lightweight deterministic fallback routing for plain-text queries
            low = txt.lower()
            if any(k in low for k in ("pack", "manifest", "delta", "version", "حزمة")):
                return "syria_get_pack_manifest", {}
            if any(k in low for k in ("transit", "bus", "مواصلات", "باص", "ميكرو")):
                return "syria_get_city_transit", {"query": txt}
            if any(k in low for k in ("dish", "food", "recipe", "طبخ", "وصف", "أكل", "مطعم")):
                return "syria_search_dishes", {"query": txt}
            if any(k in low for k in ("unesco", "يونسكو", "verify", "bosra", "بصرى", "palmyra", "تدمر", "arwad", "أرواد")):
                return "syria_verify_heritage_fact", {"entity_name": txt}
            return "syria_search_places", {"query": txt}
    return None, {}


class A2ATaskStore:
    """Bounded in-memory A2A task state store."""

    def __init__(self, max_tasks: int = MAX_STORED_TASKS) -> None:
        self._tasks: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self._max_tasks = max_tasks

    def put(self, task: Dict[str, Any]) -> None:
        tid = task["id"]
        if tid in self._tasks:
            self._tasks.move_to_end(tid)
        self._tasks[tid] = task
        while len(self._tasks) > self._max_tasks:
            self._tasks.popitem(last=False)

    def get(self, task_id: str) -> Optional[Dict[str, Any]]:
        return self._tasks.get(task_id)

    def cancel(self, task_id: str) -> Optional[Dict[str, Any]]:
        task = self._tasks.get(task_id)
        if task is None:
            return None
        task["status"] = {"state": "canceled", "timestamp": _now_iso()}
        return task


def _jsonrpc_error(req_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


async def handle_a2a_jsonrpc(
    body: Dict[str, Any],
    *,
    task_store: A2ATaskStore,
    valid_tools: set[str],
    call_tool_fn: Callable[[str, Dict[str, Any]], Coroutine[Any, Any, Any]],
    write_authorized: bool = True,
    write_protected_tools: set[str] | None = None,
) -> Tuple[int, Dict[str, Any]]:
    """Handle one A2A JSON-RPC 2.0 request and return `(http_status, response_body)`."""
    req_id = body.get("id")
    if body.get("jsonrpc") != "2.0" or not isinstance(body.get("method"), str):
        return 400, _jsonrpc_error(req_id, -32600, "Invalid JSON-RPC 2.0 request.")

    method = body["method"]
    params = body.get("params") or {}
    if not isinstance(params, dict):
        return 400, _jsonrpc_error(req_id, -32602, "params must be an object.")

    if method == "tasks/get":
        tid = str(params.get("id") or "")
        task = task_store.get(tid)
        if task is None:
            return 404, _jsonrpc_error(req_id, -32001, f"Task not found: {tid}")
        return 200, {"jsonrpc": "2.0", "id": req_id, "result": task}

    if method == "tasks/cancel":
        tid = str(params.get("id") or "")
        task = task_store.cancel(tid)
        if task is None:
            return 404, _jsonrpc_error(req_id, -32001, f"Task not found: {tid}")
        return 200, {"jsonrpc": "2.0", "id": req_id, "result": task}

    if method != "message/send":
        return 404, _jsonrpc_error(req_id, -32601, f"Method not found: {method}")

    skill, arguments = _extract_skill_and_args(params)
    if not skill or skill not in valid_tools:
        return 400, _jsonrpc_error(
            req_id,
            -32602,
            f"Unknown or missing skill '{skill}'. Provide a data part with {{'skill': '<tool_name>', 'arguments': {{...}}}}.",
        )

    protected = write_protected_tools or set()
    if skill in protected and not write_authorized:
        return 403, _jsonrpc_error(
            req_id,
            -32003,
            f"Skill '{skill}' requires curation write token (MCP_CURATION_WRITE_KEY).",
        )

    task_id = str(params.get("id") or f"task-{uuid.uuid4().hex[:12]}")
    context_id = str((params.get("message") or {}).get("contextId") or f"ctx-{uuid.uuid4().hex[:8]}")

    try:
        result = await call_tool_fn(skill, arguments)
        task = {
            "id": task_id,
            "contextId": context_id,
            "status": {"state": "completed", "timestamp": _now_iso()},
            "skill": skill,
            "artifacts": [
                {
                    "artifactId": f"art-{uuid.uuid4().hex[:8]}",
                    "name": skill,
                    "parts": [{"kind": "data", "data": result}],
                }
            ],
        }
        task_store.put(task)
        return 200, {"jsonrpc": "2.0", "id": req_id, "result": task}
    except Exception as exc:
        task = {
            "id": task_id,
            "contextId": context_id,
            "status": {"state": "failed", "timestamp": _now_iso(), "error": str(exc)},
            "skill": skill,
            "artifacts": [],
        }
        task_store.put(task)
        return 500, _jsonrpc_error(req_id, -32000, f"Skill '{skill}' failed: {exc}")
