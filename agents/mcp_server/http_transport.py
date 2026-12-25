"""Remote HTTP/SSE transport gateway wrapping the 11-tool FastMCP server and A2A Agent Card."""

from __future__ import annotations

import asyncio
import inspect
import json
from pathlib import Path
from typing import Any, Dict, List

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from agents.a2a_gateway.validate_card import load_agent_card
from agents.mcp_server.server import SERVER_NAME, SERVER_VERSION, mcp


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


def create_mcp_http_app() -> FastAPI:
    """Create a FastAPI app serving the Syria Tourism MCP tools and A2A card over HTTP/SSE."""
    app = FastAPI(
        title="Syria Tourism MCP HTTP/SSE Gateway",
        version=SERVER_VERSION,
    )

    @app.get("/mcp/health")
    async def mcp_health() -> Dict[str, Any]:
        tools = await _list_tools()
        return {
            "status": "ok",
            "server": SERVER_NAME,
            "version": SERVER_VERSION,
            "transport": "http+sse",
            "tool_count": len(tools),
        }

    @app.get("/mcp/tools")
    async def mcp_tools() -> Dict[str, Any]:
        tools = await _list_tools()
        return {"count": len(tools), "tools": tools}

    @app.post("/mcp/call")
    async def mcp_call(body: ToolCallRequest) -> Dict[str, Any]:
        tools = await _list_tools()
        valid_names = {t["name"] for t in tools}
        if body.name not in valid_names:
            raise HTTPException(status_code=404, detail=f"Unknown MCP tool '{body.name}'")
        result = await _call_tool(body.name, body.arguments)
        return {"tool": body.name, "result": result}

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
