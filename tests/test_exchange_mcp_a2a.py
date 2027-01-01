"""E2E tests for v2.4 MCP Streamable-HTTP, Live A2A JSON-RPC, Dual-Token Auth & Curation Intake."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from agents.mcp_server.exchange_tools import (
    get_city_transit,
    get_pack_manifest,
    search_dishes,
    search_official_and_social,
    submit_staging_batch,
    validate_staging_record,
)
from agents.mcp_server.http_transport import create_mcp_http_app


def test_exchange_read_tools_return_attributed_v23_data() -> None:
    tr = get_city_transit(city_id="damascus", limit=50)
    assert tr["city_count"] == 14
    assert tr["total_matching_routes"] == 35
    assert "syrian.zone" in tr["source"]

    dishes = search_dishes(region="aleppine", limit=20)
    assert dishes["total_matching"] >= 6
    assert any("wasfatna" in s.lower() or "وصفاتنا" in s for s in dishes["sources"])

    soc = search_official_and_social(kind="all", region="coastal", limit=50)
    assert soc["official_count"] >= 1
    assert soc["social_count"] >= 1
    handles = {a.get("handle") for a in soc["social_accounts"]}
    assert "@mysyria_" not in handles
    assert "@hassan_akkad" not in handles

    manifest = get_pack_manifest()
    assert manifest["live_table_counts"]["places"] >= 390
    assert manifest["live_table_counts"]["official_accounts"] == 264
    assert manifest["live_table_counts"]["city_transit_routes"] >= 212  # one line of Homs was listed under Damascus too
    assert manifest["download_urls"]["city_transit"] == "/api/transit/all"


def test_validate_staging_record_catches_curation_errors() -> None:
    ok_social = validate_staging_record(
        "social",
        {
            "platform": "instagram",
            "handle": "@coastal_test",
            "verdict": "link_or_reference_only",
            "profile_url": "https://www.instagram.com/coastal_test/",
            "governorate": "latakia",
            "dialect": "coastal",
        },
    )
    assert ok_social["valid"] is True

    bad_social = validate_staging_record(
        "social",
        {
            "platform": "instagram",
            "handle": "@bad_tracker",
            "verdict": "curate",
            "profile_url": "https://vidiq.com/youtube-stats/channel/@bad/",
            "dialect": "aleppian",
            "notes": "call 0933123456",
        },
    )
    assert bad_social["valid"] is False
    joined = " ".join(bad_social["errors"]).lower()
    assert "aleppian" in joined
    assert "pii" in joined
    assert "tracker" in joined
    assert "invalid verdict" in joined


def test_submit_staging_batch_quarantines_and_blocks_traversal(tmp_path: Path) -> None:
    bad_id = submit_staging_batch(
        batch_id="../escape",
        batch_type="social",
        records=[{"platform": "instagram", "handle": "@x", "verdict": "link_or_reference_only"}],
        inbox_dir=tmp_path,
    )
    assert bad_id["accepted_to_inbox"] is False

    res = submit_staging_batch(
        batch_id="sprint3_coastal_pilot",
        batch_type="social",
        records=[
            {
                "platform": "youtube",
                "handle": "@coast_creator",
                "verdict": "link_or_reference_only",
                "profile_url": "https://www.youtube.com/@coast_creator",
                "governorate": "tartus",
                "verification_status": "official_directory_verified",  # must be downgraded to needs_field_check
            }
        ],
        submitter="curation_agent_test",
        inbox_dir=tmp_path,
    )
    assert res["accepted_to_inbox"] is True
    assert res["verification_status"] == "needs_field_check"
    written = json.loads((tmp_path / "sprint3_coastal_pilot.json").read_text(encoding="utf-8"))
    assert written["records"][0]["verification_status"] == "needs_field_check"


def test_mcp_streamable_jsonrpc_and_a2a_dual_token_auth(tmp_path: Path) -> None:
    app = create_mcp_http_app(
        api_key="read-secret",
        curation_write_key="write-secret",
        rate_limit_per_min=100,
    )
    client = TestClient(app)
    read_hdr = {"Authorization": "Bearer read-secret"}
    write_hdr = {"Authorization": "Bearer write-secret"}

    # Public endpoints stay open
    assert client.get("/mcp/health").json()["tool_count"] == 17
    assert len(client.get("/.well-known/agent.json").json()["skills"]) == 17

    # Unauthenticated blocked
    assert client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 401
    assert client.post("/a2a", json={"jsonrpc": "2.0", "id": 1, "method": "message/send", "params": {}}).status_code == 401

    # Standard MCP Streamable-HTTP initialize + tools/list + tools/call
    init = client.post("/mcp", headers=read_hdr, json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init.status_code == 200
    assert init.json()["result"]["serverInfo"]["name"] == "syria-tourism-mcp"

    tlist = client.post("/mcp", headers=read_hdr, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert len(tlist.json()["result"]["tools"]) == 17

    tcall = client.post(
        "/mcp",
        headers=read_hdr,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "syria_get_pack_manifest", "arguments": {}},
        },
    )
    assert tcall.status_code == 200
    assert tcall.json()["result"]["structuredContent"]["live_table_counts"]["places"] >= 390

    # Read token CANNOT invoke syria_submit_staging_batch (403 across REST, MCP, and A2A)
    write_args = {
        "batch_id": "test_auth_batch",
        "batch_type": "social",
        "records": [{"platform": "instagram", "handle": "@ok", "verdict": "link_or_reference_only"}],
    }
    assert client.post("/mcp/call", headers=read_hdr, json={"name": "syria_submit_staging_batch", "arguments": write_args}).status_code == 403
    assert client.post(
        "/mcp",
        headers=read_hdr,
        json={"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "syria_submit_staging_batch", "arguments": write_args}},
    ).status_code == 403
    assert client.post(
        "/a2a",
        headers=read_hdr,
        json={
            "jsonrpc": "2.0",
            "id": 5,
            "method": "message/send",
            "params": {"message": {"role": "user", "parts": [{"kind": "data", "data": {"skill": "syria_submit_staging_batch", "arguments": write_args}}]}},
        },
    ).status_code == 403

    # Write token succeeds cleanly into quarantined tmp_path inbox
    with patch("agents.mcp_server.exchange_tools.STAGING_INBOX_DIR", tmp_path):
        ok_a2a = client.post(
            "/a2a",
            headers=write_hdr,
            json={
                "jsonrpc": "2.0",
                "id": 6,
                "method": "message/send",
                "params": {"message": {"role": "user", "parts": [{"kind": "data", "data": {"skill": "syria_submit_staging_batch", "arguments": write_args}}]}},
            },
        )
    assert ok_a2a.status_code == 200
    task = ok_a2a.json()["result"]
    assert task["status"]["state"] == "completed"
    assert task["artifacts"][0]["parts"][0]["data"]["accepted_to_inbox"] is True

    # A2A tasks/get and tasks/cancel lifecycle
    got = client.post("/a2a", headers=read_hdr, json={"jsonrpc": "2.0", "id": 7, "method": "tasks/get", "params": {"id": task["id"]}})
    assert got.status_code == 200
    assert got.json()["result"]["id"] == task["id"]

    canc = client.post("/a2a", headers=read_hdr, json={"jsonrpc": "2.0", "id": 8, "method": "tasks/cancel", "params": {"id": task["id"]}})
    assert canc.status_code == 200
    assert canc.json()["result"]["status"]["state"] == "canceled"
