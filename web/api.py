"""FastAPI companion backend serving the Offline-First Syria Tourism PWA and deterministic engines.

Core Principle: "Engines decide; LLMs parse intent and narrate."
All routes work 100% deterministically offline without requiring a live LLM runtime.
"""

from __future__ import annotations

import base64
import json
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agents.complaints.outbox_store import ComplaintsOutboxStore
from agents.initiatives.organizer_intake import parse_organizer_message
from agents.mcp_server.data_bridge import SyriaDataBridge
from audio.corpus.tour_builder import build_audio_tour_manifest
from audio.receipt_ocr import audit_receipt
from content.validate import load_content_dir
from core.safety.areas import ADVISORIES_PATH as AREA_ADVISORIES_PATH
from core.safety.emergency import RULES_PATH as EMERGENCY_RULES_PATH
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
from web.answer_log import SharedAnswers, answer_log_from_env
from web.chat_service import DEFAULT_AUDIO_SAMPLES_DIR, DIALECT_LABELS, SyriaChatService
from web.phone_engine import build_engine_zip, runtime_manifest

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


class ChatRequestBody(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    dialect: str = Field(default="damascene")
    lat: Optional[float] = Field(default=None, ge=32.0, le=37.6)
    lon: Optional[float] = Field(default=None, ge=35.4, le=42.5)
    top_k: int = Field(default=4, ge=1, le=10)
    stream: bool = Field(default=False)
    context_governorate: Optional[str] = Field(default=None, max_length=64)
    debug: bool = Field(default=False)


class VoiceRequestBody(BaseModel):
    text: Optional[str] = Field(default=None, max_length=1500)
    audio_base64: Optional[str] = None
    audio_ext: str = Field(default=".ogg", pattern=r"^\.(ogg|wav|m4a|mp3|webm)$")
    dialect: str = Field(default="damascene")
    lat: Optional[float] = Field(default=None, ge=32.0, le=37.6)
    lon: Optional[float] = Field(default=None, ge=35.4, le=42.5)
    synthesize_audio: bool = Field(default=False)
    live_asr: bool = Field(default=False)
    context_governorate: Optional[str] = Field(default=None, max_length=64)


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
    chat_service = SyriaChatService(db_path=resolved_db)
    answer_log = answer_log_from_env()
    pmtiles_path = resolved_pack / "syria.pmtiles"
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

    @app.get("/api/pack/sqlite")
    def download_raw_sqlite() -> FileResponse:
        if not resolved_db.exists():
            raise HTTPException(status_code=404, detail="Offline SQLite database not found")
        return FileResponse(
            path=resolved_db,
            media_type="application/x-sqlite3",
            filename=resolved_db.name,
            headers={"Cache-Control": "public, max-age=3600"},
        )

    @app.get("/api/pack/phone-engine")
    def phone_engine_manifest() -> Dict[str, Any]:
        """The Python runtime the phone downloads to answer without a connection; None when this server lacks it."""
        return {"runtime": runtime_manifest()}

    @app.get("/api/pack/phone-engine.zip")
    def phone_engine_source() -> Response:
        return Response(content=build_engine_zip(), media_type="application/zip")

    # ------------------------------------------------------------------
    # AI Guide Chat, Voice Notes & Offline GeoJSON / PMTiles Map
    # ------------------------------------------------------------------
    @app.get("/api/chat/dialects")
    def list_chat_dialects() -> Dict[str, Any]:
        return {
            "dialects": [{"id": k, "label": v} for k, v in DIALECT_LABELS.items()],
            "llm_enabled": chat_service.enable_llm,
            "tier": chat_service.tier,
        }

    @app.get("/api/answers/settings")
    def shared_answers_settings() -> Dict[str, bool]:
        """Whether this server collects answers. The phone shows no rating and asks nothing when it does not."""
        return {"collect": answer_log is not None}

    @app.post("/api/answers")
    def share_answers(body: SharedAnswers) -> Dict[str, int]:
        if answer_log is None:
            raise HTTPException(status_code=404, detail="This server does not collect answers")
        return {"stored": answer_log.add(body.answers)}

    @app.get("/api/safety/rules")
    def get_safety_rules() -> Dict[str, Any]:
        """Emergency rules and area warnings, so the phone page can apply them without a connection."""
        return {
            "emergency": json.loads(EMERGENCY_RULES_PATH.read_text(encoding="utf-8")),
            "areas": json.loads(AREA_ADVISORIES_PATH.read_text(encoding="utf-8")),
        }

    @app.post("/api/chat")
    def chat_endpoint(body: ChatRequestBody) -> Response:
        if body.stream:
            return StreamingResponse(
                chat_service.stream_sse(
                    message=body.message,
                    dialect=body.dialect,
                    lat=body.lat,
                    lon=body.lon,
                    top_k=body.top_k,
                    context_governorate=body.context_governorate,
                ),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )
        result = chat_service.reply(
            message=body.message,
            dialect=body.dialect,
            lat=body.lat,
            lon=body.lon,
            top_k=body.top_k,
            context_governorate=body.context_governorate,
            debug=body.debug,
        )
        return JSONResponse(content=result)

    @app.post("/api/voice")
    def voice_endpoint(body: VoiceRequestBody) -> Dict[str, Any]:
        transcript = (body.text or "").strip()
        asr_info: Dict[str, Any] = {}
        if not transcript and body.audio_base64:
            try:
                raw_audio = base64.b64decode(body.audio_base64, validate=True)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Invalid base64 audio payload: {exc}")
            with tempfile.NamedTemporaryFile(suffix=body.audio_ext, delete=False) as tmp:
                tmp.write(raw_audio)
                tmp_path = Path(tmp.name)
            try:
                asr_info = chat_service.transcribe_audio_note(tmp_path, live_asr=body.live_asr)
                transcript = str(asr_info.get("transcript", "")).strip()
            finally:
                tmp_path.unlink(missing_ok=True)

        if not transcript:
            return {
                "transcript": "",
                "reply": "لم يتم التقاط نص صوتي واضح. اكتب سؤالك أو أرسل تسجيلاً صوتياً أوضح.",
                "mode": "asr_empty",
                "sources": [],
                "asr": asr_info,
                "audio_reply_url": None,
            }

        chat_res = chat_service.reply(
            message=transcript,
            dialect=body.dialect,
            lat=body.lat,
            lon=body.lon,
            top_k=4,
            context_governorate=body.context_governorate,
        )
        audio_reply_url: Optional[str] = None
        if body.synthesize_audio:
            DEFAULT_AUDIO_SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
            out_file = DEFAULT_AUDIO_SAMPLES_DIR / "last_pwa_reply.ogg"
            tts_info = chat_service.synthesize_voice_reply(chat_res["reply"], out_file)
            if tts_info:
                audio_reply_url = f"/api/voice/sample/{tts_info['filename']}"

        return {
            "transcript": transcript,
            "asr": asr_info,
            **chat_res,
            "audio_reply_url": audio_reply_url,
        }

    @app.get("/api/voice/sample/{filename}")
    def serve_voice_sample(filename: str) -> FileResponse:
        safe_name = Path(filename).name
        if safe_name != filename or not safe_name.endswith((".ogg", ".wav")):
            raise HTTPException(status_code=400, detail="Invalid audio filename")
        target = DEFAULT_AUDIO_SAMPLES_DIR / safe_name
        if not target.exists():
            raise HTTPException(status_code=404, detail="Audio sample not found")
        media = "audio/ogg" if safe_name.endswith(".ogg") else "audio/wav"
        return FileResponse(path=target, media_type=media, filename=safe_name)

    @app.get("/api/map/geojson")
    def get_map_geojson() -> Dict[str, Any]:
        features: List[Dict[str, Any]] = []
        if resolved_db.exists():
            with SyriaOfflineSearchDB(resolved_db) as db:
                for p in db.search_places(query="", limit=150):
                    if p.get("lat") is None or p.get("lon") is None:
                        continue
                    features.append(
                        {
                            "type": "Feature",
                            "geometry": {"type": "Point", "coordinates": [float(p["lon"]), float(p["lat"])]},
                            "properties": {
                                "kind": "place",
                                "slug": p.get("slug", ""),
                                "name_ar": p.get("name_ar", ""),
                                "name_en": p.get("name_en", ""),
                                "governorate": p.get("governorate_en") or p.get("governorate_ar") or "",
                                "category": p.get("category", ""),
                                "unesco_status": p.get("unesco_status", "none"),
                            },
                        }
                    )
        if resolved_content.exists():
            _, tours, _ = load_content_dir(resolved_content)
            for tour in tours:
                coords = [[float(s.lon), float(s.lat)] for s in sorted(tour.stops, key=lambda x: x.order)]
                if len(coords) >= 2:
                    features.append(
                        {
                            "type": "Feature",
                            "geometry": {"type": "LineString", "coordinates": coords},
                            "properties": {
                                "kind": "walking_tour",
                                "id": tour.id,
                                "title_ar": tour.title_ar,
                                "title_en": tour.title_en,
                                "governorate": tour.governorate,
                            },
                        }
                    )
        return {
            "type": "FeatureCollection",
            "pmtiles_available": pmtiles_path.exists(),
            "pmtiles_url": "/api/map/syria.pmtiles" if pmtiles_path.exists() else None,
            "features": features,
        }

    @app.get("/api/map/syria.pmtiles")
    def serve_pmtiles(request: Request) -> Response:
        if not pmtiles_path.exists():
            raise HTTPException(
                status_code=404,
                detail="Offline syria.pmtiles extract not bundled yet; using GeoJSON vector fallback.",
            )
        file_size = pmtiles_path.stat().st_size
        range_header = request.headers.get("range")
        if range_header and range_header.startswith("bytes="):
            start_s, _, end_s = range_header[6:].partition("-")
            start = int(start_s) if start_s else 0
            end = int(end_s) if end_s else file_size - 1
            end = min(end, file_size - 1)
            length = max(0, end - start + 1)
            with pmtiles_path.open("rb") as fh:
                fh.seek(start)
                data = fh.read(length)
            return Response(
                content=data,
                status_code=206,
                media_type="application/octet-stream",
                headers={
                    "Accept-Ranges": "bytes",
                    "Content-Range": f"bytes {start}-{end}/{file_size}",
                    "Content-Length": str(len(data)),
                },
            )
        return FileResponse(
            path=pmtiles_path,
            media_type="application/octet-stream",
            headers={"Accept-Ranges": "bytes"},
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

    @app.get("/api/transit/cities")
    def list_city_transit() -> Dict[str, Any]:
        transit_path = ROOT_DIR / "data" / "registry" / "syrian_zone_city_transit.json"
        if not transit_path.exists():
            return {"source": "syrian.zone", "city_count": 0, "route_count": 0, "cities": []}
        data = json.loads(transit_path.read_text(encoding="utf-8"))
        return {
            "source": data["source"],
            "source_url": data["source_url"],
            "license_note": data["license_note"],
            "city_count": data["city_count"],
            "route_count": data["route_count"],
            "cities": data["cities"],
        }

    @app.get("/api/transit/city/{city_id}")
    def get_city_transit_routes(city_id: str) -> Dict[str, Any]:
        transit_path = ROOT_DIR / "data" / "registry" / "syrian_zone_city_transit.json"
        if not transit_path.exists():
            raise HTTPException(status_code=404, detail="City transit registry not found")
        data = json.loads(transit_path.read_text(encoding="utf-8"))
        cid = city_id.strip().lower()
        routes = [r for r in data.get("routes", []) if r.get("city_id") == cid]
        if not routes:
            raise HTTPException(status_code=404, detail=f"No transit routes found for city '{city_id}'")
        return {
            "source": data["source"],
            "source_url": data["source_url"],
            "city_id": cid,
            "count": len(routes),
            "routes": routes,
        }

    @app.get("/api/transit/all")
    def get_all_city_transit() -> Dict[str, Any]:
        transit_path = ROOT_DIR / "data" / "registry" / "syrian_zone_city_transit.json"
        if not transit_path.exists():
            return {"source": "syrian.zone", "city_count": 0, "route_count": 0, "cities": [], "routes": []}
        return json.loads(transit_path.read_text(encoding="utf-8"))

    @app.get("/api/dishes")
    def list_dishes(
        region: Optional[str] = Query(default=None),
        q: Optional[str] = Query(default=None),
        include_wasfatna: bool = Query(default=True),
        limit: int = Query(default=40, ge=1, le=150),
    ) -> Dict[str, Any]:
        dishes_path = ROOT_DIR / "data" / "registry" / "syrian_dishes_catalog_v2.json"
        if not dishes_path.exists():
            return {"count": 0, "dishes": [], "sources": []}
        data = json.loads(dishes_path.read_text(encoding="utf-8"))
        items: List[Dict[str, Any]] = []
        for d in data.get("dishes", []):
            items.append({**d, "kind": "curated_dish"})
        if include_wasfatna:
            for r in data.get("wasfatna_recipes", []):
                items.append(
                    {
                        "id": f"wasfatna_{r.get('slug', '')}",
                        "name_ar": r.get("title_ar", ""),
                        "name_en": r.get("title_en") or "",
                        "region_cluster": r.get("dialect_key") or "national",
                        "category": "recipe_wasfatna",
                        "author_credit": r.get("author_credit") or "",
                        "source": r.get("source", "syrian.zone / وصفاتنا"),
                        "source_url": r.get("source_url", "https://syrian.zone/recipes"),
                        "license": r.get("license", "MIT"),
                        "kind": "wasfatna_recipe",
                    }
                )
        if region:
            reg_l = region.strip().lower()
            items = [x for x in items if str(x.get("region_cluster", "")).lower() == reg_l]
        if q:
            ql = q.strip().lower()
            items = [
                x
                for x in items
                if ql in str(x.get("name_ar", "")).lower() or ql in str(x.get("name_en", "")).lower()
            ]
        return {
            "sources": data.get("sources", []),
            "license_note": data.get("license_note", ""),
            "count": min(len(items), limit),
            "total_available": len(items),
            "dishes": items[:limit],
        }

    @app.get("/api/official-accounts")
    def list_official_accounts(
        category: Optional[str] = Query(default=None),
        q: Optional[str] = Query(default=None),
        limit: int = Query(default=40, ge=1, le=300),
    ) -> Dict[str, Any]:
        syoff_path = ROOT_DIR / "data" / "registry" / "syofficial_directory_v2.json"
        if not syoff_path.exists():
            return {"count": 0, "entities": [], "source": "syrian.zone/syofficial"}
        data = json.loads(syoff_path.read_text(encoding="utf-8"))
        ents = list(data.get("entities", []))
        if category:
            cl = category.strip().lower()
            ents = [e for e in ents if str(e.get("category_id", "")).lower() == cl]
        if q:
            ql = q.strip().lower()
            ents = [
                e
                for e in ents
                if ql in str(e.get("name_ar", "")).lower() or ql in str(e.get("name_en", "")).lower()
            ]
        return {
            "source": data.get("source", "syrian.zone/syofficial"),
            "source_url": data.get("source_url", "https://syrian.zone/syofficial"),
            "license": data.get("license", "MIT"),
            "count": min(len(ents), limit),
            "total_available": len(ents),
            "entities": ents[:limit],
        }

    @app.get("/api/media/{filename}")
    def serve_place_media(filename: str) -> FileResponse:
        safe_name = Path(filename).name
        if safe_name != filename or not safe_name.endswith(".webp"):
            raise HTTPException(status_code=400, detail="Invalid media filename")
        target = resolved_content / "media" / safe_name
        if not target.exists():
            raise HTTPException(status_code=404, detail="Media thumbnail not found")
        return FileResponse(
            path=target,
            media_type="image/webp",
            headers={"Cache-Control": "public, max-age=86400"},
        )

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
