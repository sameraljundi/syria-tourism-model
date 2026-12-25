"""Remote HTTP/SSE transport gateway wrapping the 11-tool FastMCP server and A2A Agent Card."""

from __future__ import annotations

import asyncio
import hmac
import inspect
import json
import os
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from agents.a2a_gateway.a2a_router import A2ATaskStore, handle_a2a_jsonrpc
from agents.a2a_gateway.validate_card import load_agent_card
from agents.mcp_server.server import SERVER_NAME, SERVER_VERSION, mcp

WRITE_PROTECTED_TOOLS: frozenset[str] = frozenset({"syria_submit_staging_batch"})


class ToolCallRequest(BaseModel):
    name: str = Field(..., min_length=1)
    arguments: Dict[str, Any] = Field(default_factory=dict)


async def _list_tools() -> List[Dict[str, Any]]:
    raw = await mcp.list_tools() if inspect.iscoroutinefunction(mcp.list_tools) else mcp.list_tools()
    out: List[Dict[str, Any]] = []
    for t in raw:
        schema = getattr(t, "input_schema", None) or getattr(t, "inputSchema", {})
        out.append({"name": t.name, "description": t.description, "input_schema": schema})
    return out


async def _call_tool(name: str, arguments: Dict[str, Any]) -> Any:
    res = (
        await mcp.call_tool(name, arguments)
        if inspect.iscoroutinefunction(mcp.call_tool)
        else mcp.call_tool(name, arguments)
    )
    if hasattr(res, "content") and res.content:
        text = getattr(res.content[0], "text", None)
        if isinstance(text, str):
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return text
    return res


def _check_bearer(auth_header: str, expected_token: str) -> bool:
    if not expected_token:
        return False
    scheme, _, token = auth_header.partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(token.strip(), expected_token)


def create_mcp_http_app(
    api_key: Optional[str] = None,
    curation_write_key: Optional[str] = None,
    rate_limit_per_min: Optional[int] = None,
) -> FastAPI:
    """Create a FastAPI app serving MCP (Streamable-HTTP JSON-RPC + REST + SSE) and live A2A JSON-RPC.

    Dual-Token Security:
    - `MCP_API_KEY` (read token): grants access to read/exchange tools & `syria_validate_staging_record`.
    - `MCP_CURATION_WRITE_KEY` (scoped write token): required for `syria_submit_staging_batch`
      (quarantined writes to `data/content/staging/inbox/`). Whenever either key is configured,
      a read-only key cannot invoke write-protected tools (returns HTTP 403).
    - Sliding-window per-client IP rate limiting (`MCP_RATE_LIMIT_PER_MIN`, default 120/min).
    """
    configured_read_key = api_key if api_key is not None else os.getenv("MCP_API_KEY", "").strip()
    configured_write_key = (
        curation_write_key
        if curation_write_key is not None
        else os.getenv("MCP_CURATION_WRITE_KEY", "").strip()
    )
    auth_enabled = bool(configured_read_key or configured_write_key)
    limit_rpm = (
        int(rate_limit_per_min)
        if rate_limit_per_min is not None
        else int(os.getenv("MCP_RATE_LIMIT_PER_MIN", "120"))
    )
    hits: Dict[str, Deque[float]] = defaultdict(deque)
    task_store = A2ATaskStore()

    app = FastAPI(
        title="Syria Tourism MCP & A2A Data Exchange Gateway",
        version=SERVER_VERSION,
    )

    def _is_write_authorized(request: Request) -> bool:
        if not auth_enabled:
            return True
        auth_header = request.headers.get("authorization", "")
        return _check_bearer(auth_header, configured_write_key)

    @app.middleware("http")
    async def auth_and_rate_limit(request: Request, call_next):
        path = request.url.path
        if path in ("/mcp/health", "/.well-known/agent.json"):
            return await call_next(request)

        # Sliding-window rate limit per client IP
        if limit_rpm > 0:
            client_ip = (request.client.host if request.client else "unknown")
            now = time.monotonic()
            bucket = hits[client_ip]
            while bucket and now - bucket[0] > 60.0:
                bucket.popleft()
            if len(bucket) >= limit_rpm:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded; retry in a minute."},
                )
            bucket.append(now)

        # Dual-token Bearer auth: accept either read key or scoped curation write key
        if auth_enabled:
            auth_header = request.headers.get("authorization", "")
            ok_read = _check_bearer(auth_header, configured_read_key)
            ok_write = _check_bearer(auth_header, configured_write_key)
            if not (ok_read or ok_write):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Missing or invalid Bearer API key."},
                    headers={"WWW-Authenticate": "Bearer"},
                )

        return await call_next(request)

    @app.get("/mcp/health")
    async def mcp_health() -> Dict[str, Any]:
        tools = await _list_tools()
        return {
            "status": "ok",
            "server": SERVER_NAME,
            "version": SERVER_VERSION,
            "transport": "streamable-http+jsonrpc+sse+a2a",
            "tool_count": len(tools),
            "auth_enabled": auth_enabled,
            "curation_write_key_configured": bool(configured_write_key),
        }

    @app.get("/mcp/tools")
    async def mcp_tools() -> Dict[str, Any]:
        tools = await _list_tools()
        return {"count": len(tools), "tools": tools}

    @app.post("/mcp/call")
    async def mcp_call(body: ToolCallRequest, request: Request) -> Dict[str, Any]:
        tools = await _list_tools()
        valid_names = {t["name"] for t in tools}
        if body.name not in valid_names:
            raise HTTPException(status_code=404, detail=f"Unknown MCP tool '{body.name}'")
        if body.name in WRITE_PROTECTED_TOOLS and not _is_write_authorized(request):
            raise HTTPException(
                status_code=403,
                detail=f"Tool '{body.name}' requires scoped curation write token (MCP_CURATION_WRITE_KEY).",
            )
        result = await _call_tool(body.name, body.arguments)
        return {"tool": body.name, "result": result}

    @app.post("/mcp")
    async def mcp_streamable_jsonrpc(request: Request) -> Response:
        """Standard MCP Streamable-HTTP JSON-RPC 2.0 endpoint (`initialize`, `tools/list`, `tools/call`, `ping`)."""
        try:
            body = await request.json()
        except Exception:
            return JSONResponse(
                status_code=400,
                content={"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}},
            )
        req_id = body.get("id")
        method = body.get("method", "")
        params = body.get("params") or {}

        if method == "notifications/initialized":
            return Response(status_code=202)
        if method == "ping":
            return JSONResponse(content={"jsonrpc": "2.0", "id": req_id, "result": {}})
        if method == "initialize":
            return JSONResponse(
                content={
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                    },
                }
            )
        if method == "tools/list":
            tools = await _list_tools()
            formatted = [
                {
                    "name": t["name"],
                    "description": t["description"],
                    "inputSchema": t["input_schema"],
                }
                for t in tools
            ]
            return JSONResponse(content={"jsonrpc": "2.0", "id": req_id, "result": {"tools": formatted}})
        if method == "tools/call":
            name = str(params.get("name") or "")
            arguments = params.get("arguments") or {}
            tools = await _list_tools()
            valid_names = {t["name"] for t in tools}
            if name not in valid_names:
                return JSONResponse(
                    status_code=404,
                    content={"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown tool: {name}"}},
                )
            if name in WRITE_PROTECTED_TOOLS and not _is_write_authorized(request):
                return JSONResponse(
                    status_code=403,
                    content={"jsonrpc": "2.0", "id": req_id, "error": {"code": -32003, "message": f"Tool '{name}' requires MCP_CURATION_WRITE_KEY."}},
                )
            result = await _call_tool(name, arguments)
            return JSONResponse(
                content={
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                        "structuredContent": result if isinstance(result, dict) else {"value": result},
                    },
                }
            )
        return JSONResponse(
            status_code=404,
            content={"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}},
        )

    @app.post("/a2a")
    async def a2a_jsonrpc(request: Request) -> JSONResponse:
        """Live A2A JSON-RPC 2.0 endpoint (`message/send`, `tasks/get`, `tasks/cancel`)."""
        try:
            body = await request.json()
        except Exception:
            return JSONResponse(
                status_code=400,
                content={"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}},
            )
        tools = await _list_tools()
        valid_names = {t["name"] for t in tools}
        status_code, resp_body = await handle_a2a_jsonrpc(
            body,
            task_store=task_store,
            valid_tools=valid_names,
            call_tool_fn=_call_tool,
            write_authorized=_is_write_authorized(request),
            write_protected_tools=set(WRITE_PROTECTED_TOOLS),
        )
        return JSONResponse(status_code=status_code, content=resp_body)

    @app.get("/mcp/sse")
    async def mcp_sse() -> StreamingResponse:
        tools = await _list_tools()
        payload = json.dumps(
            {
                "server": SERVER_NAME,
                "version": SERVER_VERSION,
                "tools": [t["name"] for t in tools],
            },
            ensure_ascii=False,
        )

        async def _event_stream():
            yield f"event: ready\ndata: {payload}\n\n"
            await asyncio.sleep(0)

        return StreamingResponse(_event_stream(), media_type="text/event-stream")

    @app.get("/.well-known/agent.json")
    def well_known_agent_card() -> JSONResponse:
        return JSONResponse(content=load_agent_card())

    return app


app = create_mcp_http_app()
