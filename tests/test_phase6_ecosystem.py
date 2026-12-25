"""Tests for Phase 6 HTTP/SSE MCP gateway, ecosystem connector ports, and CI workflow."""

from __future__ import annotations

from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from agents.connectors import (
    OfflineStayAdapter,
    OfflineTransitAdapter,
    StoreAndForwardRelayAdapter,
)
from agents.mcp_server.http_transport import create_mcp_http_app

ROOT_DIR = Path(__file__).resolve().parents[1]


def test_mcp_http_gateway_endpoints() -> None:
    client = TestClient(create_mcp_http_app())

    health = client.get("/mcp/health")
    assert health.status_code == 200
    assert health.json()["tool_count"] == 17
    assert "streamable-http" in health.json()["transport"]
    assert "a2a" in health.json()["transport"]

    tools = client.get("/mcp/tools")
    assert tools.status_code == 200
    assert tools.json()["count"] == 17

    call = client.post(
        "/mcp/call",
        json={"name": "syria_verify_heritage_fact", "arguments": {"entity_name": "بصرى الشام"}},
    )
    assert call.status_code == 200
    assert call.json()["result"]["unesco_status"] == "INSCRIBED"

    missing = client.post("/mcp/call", json={"name": "nonexistent_tool", "arguments": {}})
    assert missing.status_code == 404

    sse = client.get("/mcp/sse")
    assert sse.status_code == 200
    assert "event: ready" in sse.text

    card = client.get("/.well-known/agent.json")
    assert card.status_code == 200
    assert len(card.json()["skills"]) == 17


def test_offline_connector_adapters() -> None:
    assert OfflineStayAdapter().check_availability("Damascus") == []
    assert OfflineTransitAdapter().get_routes("Damascus", "Aleppo") == []

    relay = StoreAndForwardRelayAdapter()
    unconfirmed = relay.submit("pkt-1", {"venue": "Test"}, user_confirmed=False)
    assert unconfirmed.queued is True
    assert unconfirmed.dispatched is False
    assert unconfirmed.channel == "offline_outbox"

    confirmed = relay.submit("pkt-2", {"venue": "Test"}, user_confirmed=True)
    assert confirmed.queued is True
    assert confirmed.dispatched is False


def test_ci_workflow_is_valid_yaml() -> None:
    ci_path = ROOT_DIR / ".github" / "workflows" / "ci.yml"
    assert ci_path.exists()
    data = yaml.safe_load(ci_path.read_text(encoding="utf-8"))
    assert "jobs" in data and "verify" in data["jobs"]
