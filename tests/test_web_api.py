"""Tests for Phase 3 FastAPI companion backend and Offline-First PWA assets."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from web.api import create_app


def _make_client(tmp_path: Path) -> TestClient:
    app = create_app(outbox_db_path=tmp_path / "test_outbox.sqlite")
    return TestClient(app)


def test_pwa_shell_and_service_worker_served(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    idx = client.get("/")
    assert idx.status_code == 200
    assert 'dir="rtl"' in idx.text
    assert "/manifest.webmanifest" in idx.text

    manifest = client.get("/manifest.webmanifest")
    assert manifest.status_code == 200
    assert manifest.json()["dir"] == "rtl"
    assert manifest.json()["lang"] == "ar"

    sw = client.get("/sw.js")
    assert sw.status_code == 200
    assert "Service-Worker-Allowed" in sw.headers
    assert "syria-tourism-pwa" in sw.text

    icon = client.get("/icon.svg")
    assert icon.status_code == 200
    assert "<svg" in icon.text


def test_health_and_pack_manifest(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    health = client.get("/api/health")
    assert health.status_code == 200
    data = health.json()
    assert data["status"] == "ok"
    assert data["sqlite_present"] is True
    assert data["rich_places_count"] >= 5
    assert data["walking_tours_count"] >= 1

    manifest = client.get("/api/pack/manifest")
    assert manifest.status_code == 200
    assert manifest.json()["download_url"] == "/api/pack/download"


def test_search_and_rich_content_endpoints(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    search = client.get("/api/places/search", params={"q": "بصرى"})
    assert search.status_code == 200
    assert search.json()["count"] >= 1

    nearby = client.get("/api/places/nearby", params={"lat": 33.5119, "lon": 36.3064, "radius_km": 10})
    assert nearby.status_code == 200
    assert nearby.json()["count"] >= 1

    rich = client.get("/api/content/places")
    assert rich.status_code == 200
    assert rich.json()["count"] >= 5

    tours = client.get("/api/content/tours")
    assert tours.status_code == 200
    assert tours.json()["count"] >= 1

    audio_tours = client.get("/api/audio/tours")
    assert audio_tours.status_code == 200
    assert audio_tours.json()["tour_count"] >= 1

    stays = client.get("/api/stays/search", params={"require_solar_24h": True, "limit": 5})
    assert stays.status_code == 200
    assert stays.json()["count"] >= 1
    assert stays.json()["results"][0]["power_24h_solar"] in (1, True)

    inits = client.get("/api/initiatives", params={"limit": 5})
    assert inits.status_code == 200
    assert inits.json()["count"] >= 1

    contacts = client.get("/api/contacts", params={"category": "labbaik"})
    assert contacts.status_code == 200
    assert contacts.json()["contacts"][0]["short_code"] == "011137"

    eco = client.get("/api/ecosystem")
    assert eco.status_code == 200

    heritage = client.get("/api/heritage/verify", params={"entity": "أوغاريت"})
    assert heritage.status_code == 200
    assert "TENTATIVE" in heritage.json()["unesco_status"]

    dl = client.get("/api/pack/download")
    assert dl.status_code == 200
    assert len(dl.content) > 50000


def test_trip_plan_validate_and_exports(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    plan_res = client.post(
        "/api/trips/plan",
        json={"governorates": ["Damascus", "Aleppo"], "days": 2, "pace": "balanced"},
    )
    assert plan_res.status_code == 200
    plan_payload = plan_res.json()
    assert plan_payload["feasible"] is True
    assert len(plan_payload["days"]) == 2
    assert len(plan_payload["organic_maps_links"]) >= 2

    val_res = client.post("/api/trips/validate", json=plan_payload)
    assert val_res.status_code == 200
    assert val_res.json()["feasible"] is True

    gpx = client.post("/api/trips/export/gpx", json={"plan": plan_payload})
    assert gpx.status_code == 200
    assert "<gpx " in gpx.text

    ics = client.post("/api/trips/export/ics", json={"plan": plan_payload})
    assert ics.status_code == 200
    assert "BEGIN:VCALENDAR" in ics.text

    kml = client.post("/api/trips/export/kml", json={"plan": plan_payload})
    assert kml.status_code == 200
    assert "<kml " in kml.text

    md = client.post("/api/trips/export/markdown", json={"plan": plan_payload})
    assert md.status_code == 200
    assert "Day 1" in md.text


def test_complaints_receipt_audit_and_organizer_parse(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    org = client.post(
        "/api/initiatives/parse",
        json={"raw_message": "رحلة مشي الجمعة بصلنفة، التجمع 7 الصبح، 15 مقعد، الصعوبة متوسطة"},
    )
    assert org.status_code == 200

    audit = client.post(
        "/api/receipts/audit",
        json={
            "receipt_text": "شاورما 25000\nماء 5000\nضيافة طاولة 15000\nالمجموع 50000",
            "city": "Damascus",
            "queue_offline": False,
        },
    )
    assert audit.status_code == 200
    assert "receipt_audit" in audit.json()
    assert "complaint" in audit.json()

    comp = client.post(
        "/api/complaints/draft",
        json={
            "venue_name": "مطعم تجريبي",
            "city": "دمشق",
            "issue_description": "إضافة ضيافة غير مطلوبة على الفاتورة",
            "unrequested_items_charged": True,
            "queue_offline": True,
        },
    )
    assert comp.status_code == 200
    assert "packet" in comp.json() or "labbaik" in str(comp.json()).lower()

    outbox = client.get("/api/complaints/outbox")
    assert outbox.status_code == 200
    assert outbox.json()["count"] >= 1
