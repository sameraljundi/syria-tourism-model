"""FastAPI companion backend serving the Offline-First Syria Tourism PWA and deterministic engines.

Core Principle: "Engines decide; LLMs parse intent and narrate."
All routes work 100% deterministically offline without requiring a live LLM runtime.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agents.complaints.outbox_store import ComplaintsOutboxStore
from agents.initiatives.organizer_intake import parse_organizer_message
from agents.mcp_server.data_bridge import SyriaDataBridge
from audio.corpus.tour_builder import build_audio_tour_manifest
from audio.receipt_ocr import audit_receipt
from content.validate import load_content_dir
from planner import (
    JourneyPlanner,
    TripPlan,
    TripRequest,
    export_gpx,
    export_ics,
    export_kml,
    export_markdown,
    export_organic_maps_links,
    validate_itinerary,
)
from search_geo.query_engine import DEFAULT_DB_PATH, SyriaOfflineSearchDB

ROOT_DIR = Path(__file__).resolve().parents[1]
PWA_DIR = Path(__file__).resolve().parent / "pwa"
DEFAULT_CONTENT_DIR = ROOT_DIR / "data" / "content"
DEFAULT_PACK_DIR = ROOT_DIR / "data" / "offline_pack"
DEFAULT_MANIFEST_PATH = DEFAULT_PACK_DIR / "manifest.json"
DEFAULT_ZST_PACK_PATH = DEFAULT_PACK_DIR / "syria_pack_v1.sqlite.zst"


class ComplaintDraftBody(BaseModel):
    venue_name: str = Field(..., min_length=1)
    city: str = Field(..., min_length=1)
    issue_description: str = Field(..., min_length=3)
    unrequested_items_charged: bool = False
    receipt_summary: str = ""
    queue_offline: bool = True


class ReceiptAuditBody(BaseModel):
    receipt_text: str = Field(..., min_length=3)
    city: str = Field(default="Damascus")
    venue_name: str = ""
    posted_menu_prices: Optional[Dict[str, float]] = None
    queue_offline: bool = True


class OrganizerParseBody(BaseModel):
    raw_message: str = Field(..., min_length=3)


class ExportPlanBody(BaseModel):
    plan: TripPlan


def create_app(
    db_path: Path | str = DEFAULT_DB_PATH,
    content_dir: Path | str = DEFAULT_CONTENT_DIR,
    pack_dir: Path | str = DEFAULT_PACK_DIR,
    outbox_db_path: Optional[Path | str] = None,
) -> FastAPI:
    """Create the FastAPI companion application for the Offline-First PWA."""
    resolved_db = Path(db_path)
    resolved_content = Path(content_dir)
    resolved_pack = Path(pack_dir)
    manifest_path = resolved_pack / "manifest.json"
    zst_path = resolved_pack / "syria_pack_v1.sqlite.zst"

    bridge = SyriaDataBridge(sqlite_path=resolved_db, outbox_db_path=outbox_db_path)
    planner = JourneyPlanner(db_path=resolved_db, content_dir=resolved_content)
    outbox = bridge.outbox_store if hasattr(bridge, "outbox_store") else (
        ComplaintsOutboxStore(db_path=outbox_db_path) if outbox_db_path else None
    )

    app = FastAPI(
        title="Syria Tourism AI v2 — Offline PWA Companion API",
        version="2.0.0",
        description="Deterministic offline-first API backing search, rich dialect content, geo-feasible trip planning, receipt auditing, and Labbaik complaint outbox.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    def _get_outbox() -> ComplaintsOutboxStore:
        return outbox if outbox is not None else ComplaintsOutboxStore()

    def _load_rich_content_map() -> Dict[str, Any]:
        if not resolved_content.exists():
            return {}
        places, _, _ = load_content_dir(resolved_content)
        return {p.id: p for p in places}

    # ------------------------------------------------------------------
    # Health & Offline Delta Pack Endpoints
    # ------------------------------------------------------------------
    @app.get("/api/health")
    def health() -> Dict[str, Any]:
        places, tours, content_errors = (
            load_content_dir(resolved_content) if resolved_content.exists() else ([], [], [])
        )
        manifest: Dict[str, Any] = {}
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        return {
            "status": "ok",
            "mode": "offline-first",
            "sqlite_present": resolved_db.exists(),
            "zstd_pack_present": zst_path.exists(),
            "pack_version": manifest.get("version", "unknown"),
            "rich_places_count": len(places),
            "walking_tours_count": len(tours),
            "content_validation_errors": len(content_errors),
        }

    @app.get("/api/pack/manifest")
    def get_pack_manifest() -> Dict[str, Any]:
        if not manifest_path.exists():
            raise HTTPException(status_code=404, detail="Offline pack manifest not found")
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        data["download_url"] = "/api/pack/download"
        return data

    @app.get("/api/pack/download")
    def download_pack() -> FileResponse:
        if not zst_path.exists():
            raise HTTPException(status_code=404, detail="Compressed offline pack not found")
        return FileResponse(
            path=zst_path,
            media_type="application/zstd",
            filename=zst_path.name,
        )

    # ------------------------------------------------------------------
    # Search, Geo Proximity, Stays, Initiatives & Heritage Verification
    # ------------------------------------------------------------------
    @app.get("/api/places/search")
    def search_places(
        q: str = Query(default=""),
        governorate: Optional[str] = Query(default=None),
        unesco_only: bool = Query(default=False),
        limit: int = Query(default=10, ge=1, le=50),
    ) -> Dict[str, Any]:
        with SyriaOfflineSearchDB(resolved_db) as db:
            unesco_filter = "any" if unesco_only else None
            results = db.search_places(
                query=q,
                governorate=governorate or None,
                unesco_filter=unesco_filter,
                limit=limit,
            )
        return {"count": len(results), "results": results}

    @app.get("/api/places/nearby")
    def search_nearby(
        lat: float = Query(..., ge=32.0, le=37.6),
        lon: float = Query(..., ge=35.4, le=42.5),
        radius_km: float = Query(default=25.0, ge=0.5, le=200.0),
        category: Optional[str] = Query(default=None),
        limit: int = Query(default=10, ge=1, le=50),
    ) -> Dict[str, Any]:
        with SyriaOfflineSearchDB(resolved_db) as db:
            results = db.search_nearby(
                lat=lat,
                lon=lon,
                radius_km=radius_km,
                category=category or None,
                limit=limit,
            )
        return {"count": len(results), "results": results}

    @app.get("/api/stays/search")
    def search_stays(
        governorate: Optional[str] = Query(default=None),
        stay_type: Optional[str] = Query(default=None),
        require_solar_24h: bool = Query(default=False),
        pay_on_arrival: bool = Query(default=True),
        limit: int = Query(default=10, ge=1, le=50),
    ) -> Dict[str, Any]:
        payload = bridge.search_stays(
            governorate=governorate or "",
            stay_type=stay_type or "",
            require_solar_24h=require_solar_24h,
            pay_on_arrival=pay_on_arrival,
        )
        results = list(payload.get("results", []))[:limit]
        return {**payload, "count": len(results), "results": results}

    @app.get("/api/initiatives")
    def list_initiatives(
        activity_type: Optional[str] = Query(default=None),
        governorate: Optional[str] = Query(default=None),
        difficulty: Optional[str] = Query(default=None),
        limit: int = Query(default=15, ge=1, le=50),
    ) -> Dict[str, Any]:
        payload = bridge.find_initiatives(
            activity_type=activity_type or "",
            governorate=governorate or "",
            difficulty=difficulty or "",
        )
        results = list(payload.get("results", []))[:limit]
        return {**payload, "count": len(results), "results": results}

    @app.get("/api/contacts")
    def get_contacts(category: str = Query(default="all")) -> Dict[str, Any]:
        return bridge.get_verified_contacts(category=category)

    @app.get("/api/ecosystem")
    def get_ecosystem(category: str = Query(default="all")) -> Dict[str, Any]:
        return bridge.get_ecosystem_links(category=category)

    @app.get("/api/heritage/verify")
    def verify_heritage(entity: str = Query(..., min_length=1)) -> Dict[str, Any]:
        return bridge.verify_heritage_fact(entity_name=entity)

    # ------------------------------------------------------------------
    # Rich Editorial Content & Walking Tours (Phase 1)
    # ------------------------------------------------------------------
    @app.get("/api/content/places")
    def get_rich_places() -> Dict[str, Any]:
        places, _, errors = load_content_dir(resolved_content)
        return {
            "count": len(places),
            "errors": errors,
            "places": [p.model_dump(mode="json") for p in places],
        }

    @app.get("/api/content/tours")
    def get_walking_tours() -> Dict[str, Any]:
        _, tours, errors = load_content_dir(resolved_content)
        return {
            "count": len(tours),
            "errors": errors,
            "walking_tours": [t.model_dump(mode="json") for t in tours],
        }

    @app.get("/api/audio/tours")
    def get_audio_tour_manifest() -> Dict[str, Any]:
        return build_audio_tour_manifest(content_dir=resolved_content)

    # ------------------------------------------------------------------
    # Geo-Feasible Journey Planner & Exporters (Phase 2)
    # ------------------------------------------------------------------
    @app.post("/api/trips/plan")
    def plan_trip(request: TripRequest) -> Dict[str, Any]:
        plan = planner.build_plan(request)
        payload = plan.model_dump(mode="json")
        payload["organic_maps_links"] = export_organic_maps_links(plan)
        payload["markdown"] = export_markdown(plan)
        return payload

    @app.post("/api/trips/validate")
    def validate_trip(plan: TripPlan) -> Dict[str, Any]:
        report = validate_itinerary(plan, _load_rich_content_map())
        return report.model_dump(mode="json")

    @app.post("/api/trips/export/{fmt}")
    def export_trip(fmt: str, body: ExportPlanBody) -> Response:
        fmt_lower = fmt.lower()
        if fmt_lower == "gpx":
            return Response(
                content=export_gpx(body.plan),
                media_type="application/gpx+xml",
                headers={"Content-Disposition": 'attachment; filename="syria_itinerary.gpx"'},
            )
        if fmt_lower == "ics":
            return Response(
                content=export_ics(body.plan),
                media_type="text/calendar; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="syria_itinerary.ics"'},
            )
        if fmt_lower == "kml":
            return Response(
                content=export_kml(body.plan),
                media_type="application/vnd.google-earth.kml+xml",
                headers={"Content-Disposition": 'attachment; filename="syria_itinerary.kml"'},
            )
        if fmt_lower in ("md", "markdown"):
            return PlainTextResponse(
                content=export_markdown(body.plan),
                media_type="text/markdown; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="syria_itinerary.md"'},
            )
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported export format '{fmt}'. Expected gpx, ics, kml, or markdown.",
        )

    # ------------------------------------------------------------------
    # Labbaik Complaints Outbox, Receipt Auditor & Organizer Intake
    # ------------------------------------------------------------------
    @app.post("/api/complaints/draft")
    def draft_complaint(body: ComplaintDraftBody) -> Dict[str, Any]:
        return bridge.draft_complaint(
            venue_name=body.venue_name,
            city=body.city,
            issue_description=body.issue_description,
            unrequested_items_charged=body.unrequested_items_charged,
            receipt_summary=body.receipt_summary,
            queue_offline=body.queue_offline,
        )

    @app.get("/api/complaints/outbox")
    def list_complaint_outbox() -> Dict[str, Any]:
        store = _get_outbox()
        items = store.list_all() if hasattr(store, "list_all") else store.list_pending()
        return {"count": len(items), "items": items}

    @app.post("/api/receipts/audit")
    def audit_receipt_endpoint(body: ReceiptAuditBody) -> Dict[str, Any]:
        report = audit_receipt(body.receipt_text, posted_menu_prices=body.posted_menu_prices)
        unrequested = any(
            ("PROHIBITED" in f or "UNREQUESTED" in f or "HOSPITALITY" in f)
            for f in report.violation_flags
        )
        resolved_venue = body.venue_name.strip() or report.venue_name or "غير محدد / Unspecified Venue"
        complaint = bridge.draft_complaint(
            venue_name=resolved_venue,
            city=body.city,
            issue_description=report.evidence_summary_ar,
            unrequested_items_charged=unrequested,
            receipt_summary=report.evidence_summary_en,
            queue_offline=body.queue_offline,
        )
        return {
            "receipt_audit": report.to_dict(),
            "complaint": complaint,
        }

    @app.post("/api/initiatives/parse")
    def parse_organizer(body: OrganizerParseBody) -> Dict[str, Any]:
        draft = parse_organizer_message(body.raw_message)
        return draft.model_dump() if hasattr(draft, "model_dump") else dict(draft)

    # ------------------------------------------------------------------
    # Offline-First PWA Delivery
    # ------------------------------------------------------------------
    if PWA_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(PWA_DIR)), name="pwa-static")

    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        return FileResponse(PWA_DIR / "index.html", media_type="text/html; charset=utf-8")

    @app.get("/manifest.webmanifest", include_in_schema=False)
    def serve_manifest() -> FileResponse:
        return FileResponse(
            PWA_DIR / "manifest.webmanifest",
            media_type="application/manifest+json; charset=utf-8",
        )

    @app.get("/sw.js", include_in_schema=False)
    def serve_sw() -> FileResponse:
        return FileResponse(
            PWA_DIR / "sw.js",
            media_type="application/javascript; charset=utf-8",
            headers={
                "Service-Worker-Allowed": "/",
                "Cache-Control": "no-cache",
            },
        )

    @app.get("/icon.svg", include_in_schema=False)
    def serve_icon() -> FileResponse:
        return FileResponse(PWA_DIR / "icon.svg", media_type="image/svg+xml")

    return app


app = create_app()
