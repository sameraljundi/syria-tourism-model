"""Comprehensive tests for the v2.1 Immediate Sprint:
- AI Guide Chat (JSON + SSE streaming, dialects, Labbaik safety, zero meta-citation leaks)
- Voice endpoint (text + graceful empty/audio handling, sample safety)
- Raw SQLite & GeoJSON/PMTiles offline map endpoints
- MCP HTTP/SSE Bearer API key auth & sliding-window rate limiting
- Receipt OCR benchmark PII-redaction gate, split isolation, and scoring
- Content WebP <=40 KB check & duplicate story warning
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agents.mcp_server.http_transport import create_mcp_http_app
from audio.receipt_benchmark import (
    ReceiptGroundTruth,
    ReceiptLineItem,
    check_entity_split_isolation,
    score_receipt_predictions,
)
from content.validate import validate_content_dir
from web.api import create_app


def test_pwa_v21_chat_voice_sqlite_and_geojson(tmp_path: Path) -> None:
    app = create_app(outbox_db_path=tmp_path / "outbox.sqlite")
    client = TestClient(app)

    # 1. Chat dialects endpoint & LLM disabled by default (CPU-safe)
    dialects = client.get("/api/chat/dialects")
    assert dialects.status_code == 200
    d_json = dialects.json()
    assert d_json["llm_enabled"] is False
    assert any(d["id"] == "damascene" for d in d_json["dialects"])

    # 2. Deterministic RAG chat (UNESCO / Bosra / Labbaik safety)
    r_chat = client.post(
        "/api/chat",
        json={"message": "شو رقم الشكاوى إذا مطعم بالغ بالفاتورة؟", "dialect": "damascene"},
    )
    assert r_chat.status_code == 200
    c_json = r_chat.json()
    assert "011137" in c_json["reply"]
    assert "<sources>" not in c_json["reply"]
    assert c_json["mode"] == "rag_deterministic"

    # 3. SSE streaming chat
    r_sse = client.post(
        "/api/chat",
        json={"message": "أخبرني عن الجامع الأموي", "dialect": "msa", "stream": True},
    )
    assert r_sse.status_code == 200
    assert "text/event-stream" in r_sse.headers["content-type"]
    events = [
        json.loads(line[5:].strip())
        for line in r_sse.text.splitlines()
        if line.startswith("data:")
    ]
    assert any(e["type"] == "meta" for e in events)
    assert any(e["type"] == "token" for e in events)
    assert events[-1]["type"] == "done"

    # 4. Voice endpoint (text path) & path traversal guard
    r_voice = client.post(
        "/api/voice",
        json={"text": "معلومات عن بصرى الشام", "dialect": "msa", "synthesize_audio": False},
    )
    assert r_voice.status_code == 200
    assert "بصرى" in r_voice.json()["reply"]

    r_bad_sample = client.get("/api/voice/sample/..%2F..%2Fsecret.ogg")
    assert r_bad_sample.status_code in (400, 404)

    # 5. Raw SQLite pack download & GeoJSON vector map
    r_sqlite = client.get("/api/pack/sqlite")
    assert r_sqlite.status_code == 200
    assert len(r_sqlite.content) > 100_000

    r_geo = client.get("/api/map/geojson")
    assert r_geo.status_code == 200
    geo = r_geo.json()
    assert geo["type"] == "FeatureCollection"
    places = [f for f in geo["features"] if f["properties"]["kind"] == "place"]
    tours = [f for f in geo["features"] if f["properties"]["kind"] == "walking_tour"]
    assert len(places) >= 80
    assert len(tours) >= 1

    # 6. PMTiles endpoint returns 206 Range bytes when bundled, or 404 when absent
    r_pm = client.get("/api/map/syria.pmtiles", headers={"Range": "bytes=0-127"})
    if geo["pmtiles_available"]:
        assert r_pm.status_code == 206
        assert len(r_pm.content) == 128
        assert r_pm.content[:7] == b"PMTiles"
    else:
        assert r_pm.status_code == 404

    # 7. New PWA static JS modules & vendored WASM/MapLibre assets served cleanly
    for path in (
        "/static/offline_sqlite.js",
        "/static/offline_map.js",
        "/static/vendor/sql-wasm.js",
        "/static/vendor/sql-wasm.wasm",
        "/static/vendor/pmtiles.js",
        "/static/vendor/maplibre-gl.js",
        "/static/vendor/maplibre-gl.css",
    ):
        res = client.get(path)
        assert res.status_code == 200, f"Failed serving {path}"

    # 8. Zero mlx GPU imports leaked into Python runtime
    assert "mlx" not in sys.modules
    assert "mlx_lm" not in sys.modules


def test_mcp_http_bearer_auth_and_rate_limit() -> None:
    app = create_mcp_http_app(api_key="test-secret-key", rate_limit_per_min=2)
    client = TestClient(app)

    # Health & agent card stay public
    assert client.get("/mcp/health").status_code == 200
    assert client.get("/.well-known/agent.json").status_code == 200

    # Protected route rejects missing/wrong token
    assert client.get("/mcp/tools").status_code == 401
    assert client.get("/mcp/tools", headers={"Authorization": "Bearer wrong"}).status_code == 401

    # Rate limit triggers 429 after 2 requests (within the 60s window)
    resp = client.get("/mcp/tools", headers={"Authorization": "Bearer test-secret-key"})
    assert resp.status_code == 429


def test_mcp_http_valid_bearer_token() -> None:
    app = create_mcp_http_app(api_key="valid-token", rate_limit_per_min=10)
    client = TestClient(app)
    resp = client.get("/mcp/tools", headers={"Authorization": "Bearer valid-token"})
    assert resp.status_code == 200
    assert resp.json()["count"] == 17


def test_receipt_benchmark_redaction_gate_and_scorer() -> None:
    with pytest.raises(Exception):
        ReceiptGroundTruth(
            receipt_id="rcpt_dms_001",
            restaurant_group_id="grp_old_01",
            tags=["thermal_fade"],
            items=[ReceiptLineItem(name_ar="فتوش", qty=1, unit_price=45000)],
            subtotal=45000,
            total=45000,
            redacted=False,
        )

    gold = [
        ReceiptGroundTruth(
            receipt_id="rcpt_dms_002",
            restaurant_group_id="grp_old_02",
            tags=["mixed_digits", "service_fee_trap"],
            items=[
                ReceiptLineItem(name_ar="فتوش", qty=1, unit_price=45000),
                ReceiptLineItem(name_ar="شاورما", qty=2, unit_price=30000),
            ],
            subtotal=105000,
            service_or_tax=10500,
            total=115500,
            redacted=True,
        )
    ]
    preds = [
        {
            "receipt_id": "rcpt_dms_002",
            "items": [{"name_ar": "فتوش"}, {"name_ar": "شاورما"}],
            "total": 115500,
        }
    ]
    metrics = score_receipt_predictions(gold, preds)
    assert metrics["exact_total_match_rate"] == 1.0
    assert metrics["line_item_f1"] == 1.0

    # Entity split isolation catches leakage
    assert check_entity_split_isolation(["a", "b"], ["c"], ["d"]) == []
    assert len(check_entity_split_isolation(["a", "b"], ["b", "c"], ["d"])) == 1


def test_content_validator_checks_webp_budget_and_real_pack() -> None:
    report = validate_content_dir(ROOT_DIR / "data" / "content")
    assert report.ok, f"Content validation failed: {report.errors}"
    assert report.places_loaded >= 5
