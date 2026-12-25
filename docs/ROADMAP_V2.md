# Syria Tourism AI v2 — Execution Roadmap

This roadmap translates our master architecture ([ARCHITECTURE_AND_SYSTEM_DESIGN.md](file:///Users/sam/Documents/GitHub/syria-tourism-model/docs/ARCHITECTURE_AND_SYSTEM_DESIGN.md)) into 7 concrete phases, incorporating our locked product decisions:
1. **Offline Web App (PWA) First**
2. **Consented Syrian Voice Actors & Speech Corpus**
3. **Open/Original Content Only (No External Permission Dependencies)**

---

## Phase 0: Baseline AI Core & E2E Platform (Completed)
- **Delivered:**
  - `Syria-Tourism-12B-Gemma3` (`90.83%` + RAG, `100%` Levantine factual accuracy) & `Syria-Tourism-4B-Gemma3` (`80.83%` + RAG, 8-bit edge build).
  - `search_geo/`: Arabic normalizer, FTS5 + R-Tree SQLite pack (`117 KB` `zstd`), smart `<sources>` RAG router.
  - `agents/`: 9-tool FastMCP server, A2A Agent Card, *Labbaik* (`011137`) offline outbox, Syrian dialect organizer intake.
  - `audio/`: Gazetteer hotword biasing, `ffmpeg` + Whisper wrapper, offline Arabic TTS, 3-way restaurant receipt auditor.
  - **Verification:** `72/72` pytest tests passing; MCP self-test & A2A validation passing.

---

## Phase 1: Rich Editorial Content Foundation (`content/`) — *Current Sprint*
- **Goal:** Replace flat, atomic facts with validated, multilingual, freshness-tracked editorial content & walking tours using open/original sources only.
- **Deliverables:**
  - `content/schema.py` — Pydantic v2 schemas for `RichPlaceContent`, `DialectStory` (MSA, Damascene, Aleppine, Coastal, English), `OpeningHours`, `SeasonalCalendar`, `WalkingTour`, and `VolatileFact` (`verified_at`, `expires_at`).
  - `content/validate.py` — Deterministic validator checking Syria coordinate bounds, governorate consistency, PII/phone-number leaks, duplicate IDs, and expired volatile facts.
  - `data/content/` — Seeded rich YAML packs (Old Damascus, Aleppo Citadel & Souqs, Palmyra/Tadmur, Latakia/Ugarit, Bosra) + curated neighborhood walking tours.
  - `tests/test_content.py` — Automated schema, bounds, and freshness test suite.
- **Acceptance Criteria:** `pytest tests/test_content.py` 100% green; zero PII leaks; every volatile record carries explicit verification/expiry metadata.

---

## Phase 2: Geo-Feasible Journey Planner Engine (`planner/`) — *Current Sprint*
- **Goal:** Deterministic multi-day itinerary builder and feasibility validator that never hallucinates travel times, opening days, or coordinates.
- **Deliverables:**
  - `planner/schemas.py` — `TripRequest`, `TripStop`, `TripDay`, `TripPlan`.
  - `planner/travel_time.py` — Calibrated regional road-factor + intercity Pullman corridor matrix, behind a clean routing port (ready for future OSRM/Valhalla).
  - `planner/engine.py` — Day-by-day geographic clustering, opening-hour & seasonal constraint checks, stay pairing (`solar_24h`, `pay_on_arrival`), and local initiative matching.
  - `planner/validate.py` — Feasibility auditor (flags impossible drive times, closed-day visits, excessive daily stops, missing guide advisories).
  - `planner/exporters.py` — Export to `.ics` calendar, `.gpx` trail/waypoint pack, **Organic Maps** deep links, `.kml`, and bilingual Markdown.
  - **MCP Integration:** `syria_plan_trip` & `syria_validate_itinerary` wired into `agents/mcp_server/server.py` and `agents/a2a_gateway/agent_card.json`.
- **Acceptance Criteria:** `pytest tests/test_planner.py` green; MCP server self-test passes with 11 tools; exported GPX/ICS parse cleanly.

---

## Phase 3: Offline Web App (PWA) & Companion Runtime
- **Goal:** Ship an installable, offline-first Progressive Web App that works seamlessly in low-connectivity environments across Syria.
- **Deliverables:**
  - FastAPI backend (`web/api.py`) wrapping `search_geo/`, `planner/`, `audio/`, and `agents/` with CORS and streaming SSE for local/edge Gemma-3.
  - Offline PWA frontend (`web/pwa/`): Service Worker app-shell cache, OPFS/IndexedDB storage for `syria_tourism_offline.sqlite` (`zstd` delta sync), interactive map pins + walking tour route preview, trip builder UI (export GPX/ICS/Organic Maps), receipt auditor upload, and *Labbaik* offline complaint outbox UI.
  - Per-governorate downloadable pack manifests so users on 2G/3G only pull what they need.
- **Acceptance Criteria:** Lighthouse PWA offline audit passes; core search, trip planning, and complaint drafting work with network disabled in browser DevTools.

---

## Phase 4: Consented Syrian Voice Corpus, ASR & Neural TTS
- **Goal:** Replace generic Arabic speech models with authentic, consented Syrian voices and dialect-accurate ASR.
- **Deliverables:**
  - **Voice Collection Protocol (`audio/corpus/`):** Consent forms, recording scripts covering 14 governorates, 200+ Syrian toponyms, and 5 dialect groups (Damascene, Aleppine, Coastal, Homsi, Hourani/Jazira).
  - **Whisper-Levantine Fine-Tuning:** LoRA/full fine-tune on noisy Syrian speech + gazetteer hotwords; target `<10%` WER on Syrian place names.
  - **Offline Syrian TTS (<50 MB):** Train/quantize Piper/VITS voices for female & male Syrian speakers, outputting `<50 KB` 16 kbps Opus `.ogg` clips.
  - **Geo-Fenced Audio Tours:** Pre-generated or on-demand dialect stories triggered by walking-tour GPS waypoints inside the PWA.
- **Acceptance Criteria:** Recorded consent manifest verified for 100% of training speakers; `<50 MB` TTS model runs faster than real-time on CPU; WER benchmark improves over baseline Whisper.

---

## Phase 5: Model v2 Alignment (DPO / RLVR & Tool-Use)
- **Goal:** Upgrade Gemma-3 12B & 4B for native tool-calling, multi-turn trip refinement, and stricter refusal of unverified claims.
- **Deliverables:**
  - Agent training strategy and release pipeline documented in [`docs/TRAINING_STRATEGY.md`](TRAINING_STRATEGY.md) (`T0 Freeze evals → T1 Assemble accepted dataset → T2 Conditional mid-train → T3 RAFT SFT → T4 MCP trajectories → T5 DPO ≥1,500 → T6 Optional RLVR/GRPO → T7 Eval gate → T8 Distill 12B→4B → T9 Fuse & GGUF export`).
  - Preference dataset (DPO) penalizing English boilerplate leaks, fabricated UNESCO dates, and ignored opening-hour constraints.
  - RLVR / verifiable reward checks against `planner/validate.py` and `search_geo/` ground truth.
  - Export quantized GGUF builds via `llama.cpp` alongside MLX 8-bit releases.
- **Acceptance Criteria:** `12B + RAG >= 94%` and `4B + RAG >= 85%` on expanded 100-question Syrian tourism + itinerary eval suite; `0` fabricated landmarks.

---

## Phase 6: Ecosystem Integration & Field Hardening
- **Goal:** Connect the offline-first core to live optional ecosystem endpoints when connectivity is available.
- **Deliverables:**
  - Remote HTTP/SSE MCP transport alongside `stdio` for partner agents.
  - Optional live connectors for local stay availability (`Ahleen`, `SyriaBooking`), transit schedules, and WhatsApp/Telegram *Labbaik* relay.
  - Automated CI pipeline running `pytest`, schema freshness checks, and regression evals on every PR.
- **Acceptance Criteria:** End-to-end field test in low-bandwidth simulation (`50 kbps` throttle + intermittent offline) with zero data loss in complaint outbox or saved trips.
