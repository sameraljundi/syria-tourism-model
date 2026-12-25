"""Standardized Syria Tourism MCP Server (`syria-tourism-mcp`) and offline/online data bridge."""

from __future__ import annotations

from typing import Any

from agents.mcp_server.data_bridge import SyriaDataBridge

__all__ = [
    "FastMCP",
    "SyriaDataBridge",
    "mcp",
    "syria_draft_complaint",
    "syria_find_initiatives",
    "syria_get_ecosystem_links",
    "syria_get_verified_contacts",
    "syria_search_places",
    "syria_search_stays",
    "syria_verify_heritage_fact",
]


def __getattr__(name: str) -> Any:
    if name in {
        "FastMCP",
        "mcp",
        "syria_draft_complaint",
        "syria_find_initiatives",
        "syria_get_ecosystem_links",
        "syria_get_verified_contacts",
        "syria_search_places",
        "syria_search_stays",
        "syria_verify_heritage_fact",
    }:
        from agents.mcp_server import server

        return getattr(server, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
