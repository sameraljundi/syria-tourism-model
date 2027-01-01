"""Tests for MVP Launch Sprint: Linux Piper TTS, LLAMA_SERVER_URL, promoted packs, media & transit."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from audio.tts_arabic import build_linux_tts_fallback_command, resolve_piper_model_path
from content.validate import load_content_dir
from web.api import create_app
from web.chat_service import SyriaChatService

ROOT_DIR = Path(__file__).resolve().parents[1]


def test_resolve_piper_model_and_python_module_command(tmp_path: Path, monkeypatch) -> None:
    fake_onnx = tmp_path / "ar_test.onnx"
    fake_onnx.write_bytes(b"fake-onnx")
    monkeypatch.setenv("PIPER_MODEL_PATH", str(fake_onnx))

    resolved = resolve_piper_model_path()
    assert resolved == fake_onnx

    with (
        patch("audio.tts_arabic.shutil.which", return_value=None),
        patch("audio.tts_arabic._has_piper_python_module", return_value=True),
    ):
        backend, argv, stdin_text = build_linux_tts_fallback_command(
            "أهلاً بكم في دمشق",
            tmp_path / "out.wav",
            piper_model_path=fake_onnx,
        )
    assert backend == "piper"
    assert argv[1:3] == ["-m", "piper"]
    assert str(fake_onnx) in argv
    assert stdin_text == "أهلاً بكم في دمشق"


def test_chat_service_llama_server_url_backend() -> None:
    svc = SyriaChatService(llama_server_url="http://127.0.0.1:8080", enable_llm=False, model_writes_answers=True)

    class _FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self) -> bytes:
            return json.dumps(
                {
                    "choices": [
                        {
                            "message": {
                                "content": "تكرم عينك <sources>[umayyad]</sources> الجامع الأموي بدمشق."
                            }
                        }
                    ]
                }
            ).encode("utf-8")

    with patch("web.chat_service.urllib.request.urlopen", return_value=_FakeResp()):
        res = svc.reply("وين الجامع الأموي؟", dialect="damascene")

    assert res["mode"] == "llm_gguf_server"
    assert "<sources>" not in res["reply"]
    assert "الجامع الأموي" in res["reply"]


def test_promoted_walking_tours_and_webp_media_validate() -> None:
    places, tours, errors = load_content_dir(ROOT_DIR / "data" / "content")
    assert errors == []
    assert len(places) >= 5
    assert len(tours) >= 6
    with_images = [p for p in places if p.images]
    assert len(with_images) >= 5


def test_sqlite_contains_promoted_v2_tables() -> None:
    db_path = ROOT_DIR / "data" / "offline_pack" / "syria_tourism_offline.sqlite"
    assert db_path.exists()
    conn = sqlite3.connect(db_path)
    try:
        counts = {
            tbl: conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            for tbl in (
                "stays_guide",
                "initiatives",
                "dishes",
                "official_accounts",
                "city_transit_routes",
            )
        }
    finally:
        conn.close()
    assert counts["stays_guide"] >= 33
    assert counts["initiatives"] >= 29
    assert counts["dishes"] >= 122
    assert counts["official_accounts"] == 264
    assert counts["city_transit_routes"] >= 212  # one line of Homs was listed under Damascus too


def test_api_v23_transit_dishes_official_and_media_endpoints() -> None:
    client = TestClient(create_app())

    tr = client.get("/api/transit/all")
    assert tr.status_code == 200
    tr_data = tr.json()
    assert tr_data["city_count"] == 14
    assert tr_data["route_count"] == 138
    assert "syrian.zone" in tr_data["source"]

    dishes = client.get("/api/dishes", params={"region": "aleppine", "limit": 20})
    assert dishes.status_code == 200
    d_data = dishes.json()
    assert d_data["count"] >= 6
    assert any("wasfatna" in s.lower() or "وصفاتنا" in s for s in d_data["sources"])

    off = client.get("/api/official-accounts", params={"category": "ministries", "limit": 50})
    assert off.status_code == 200
    o_data = off.json()
    assert o_data["total_available"] >= 20
    assert "syrian.zone" in o_data["source"]

    media = client.get("/api/media/umayyad_mosque_damascus.webp")
    assert media.status_code == 200
    assert media.headers["content-type"].startswith("image/webp")
    assert media.content[:4] == b"RIFF" and media.content[8:12] == b"WEBP"

    bad = client.get("/api/media/..%2Fplaces_core.yaml")
    assert bad.status_code in (400, 404)


def test_dockerfile_and_compose_exist() -> None:
    assert (ROOT_DIR / "Dockerfile").exists()
    assert (ROOT_DIR / "docker-compose.yml").exists()
    assert (ROOT_DIR / "requirements-server.txt").exists()
    dockerfile_txt = (ROOT_DIR / "Dockerfile").read_text(encoding="utf-8")
    assert "espeak-ng" in dockerfile_txt
    assert "ffmpeg" in dockerfile_txt
    req_lines = [
        ln.strip().lower()
        for ln in (ROOT_DIR / "requirements-server.txt").read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    assert all("mlx" not in ln for ln in req_lines)


def test_sprint2_social_curation_hygiene() -> None:
    path = ROOT_DIR / "data" / "registry" / "platforms_and_social_v2.json"
    raw = path.read_text(encoding="utf-8")
    assert "aleppian" not in raw.lower()
    data = json.loads(raw)
    items = data.get("curated_creators_and_ngos", [])
    assert len(items) == 81
    valid_verdicts = {
        "approved_open_ingest",
        "link_or_reference_only",
        "partner_or_permission_required",
        "restricted_do_not_scrape",
    }
    trackers = ("vidiq.com", "reachmedia.network", "instastatistics.com", "zolotube.com", "tele.garden")
    for r in items:
        assert r.get("editorial_status") == "active"
        assert r.get("verdict") in valid_verdicts
        purl = (r.get("profile_url") or "").lower()
        assert not any(t in purl for t in trackers)
