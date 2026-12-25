# Syria Tourism AI v2 — Architecture & System Design

> **Core Principle:** *"Engines decide; LLMs parse intent and narrate."*
> Every distance, opening hour, price check, complaint payload, and heritage fact is resolved deterministically by typed Python/SQLite engines before the model narrates in Modern Standard Arabic (MSA), Levantine/Syrian dialect, or English/French/Turkish.

---

## 1. System Context & Locked Decisions

The platform is built for Syria's real-world infrastructure constraints: intermittent power/connectivity, cash-dominated payments, fragmented local data, and high dialect diversity (Damascene, Aleppine, Coastal, Homsi, Southern/Hourani, Jazira).

### Architectural Decision Records (ADRs)

| ADR | Decision | Rationale | Consequences |
| :--- | :--- | :--- | :--- |
| **ADR-001** | **Offline-First Web App (PWA) First** | Native app stores are hard to distribute reliably under sanctions/connectivity constraints; a PWA installs directly over HTTPS/local LAN, caches the entire SQLite pack + audio tiles in **OPFS/IndexedDB**, and works offline via Service Worker. | Avoids native Android/iOS build overhead in v2; requires careful OPFS storage budgeting (<50 MB base pack, optional per-governorate packs). |
| **ADR-002** | **Consented Syrian Voice Corpus (ASR + Piper/VITS TTS)** | Standard Arabic TTS/ASR mispronounces Syrian toponyms (`بصرى`, `معلولا`, `أرواد`, `اللاذقية`) and fails on regional dialects. Recording consented Syrian voice actors enables both fine-tuned `Whisper-Levantine` and compact (<50 MB) offline neural TTS. | Requires structured consent manifests, speaker-balanced prompts across 5+ dialects, and non-MLX CPU fallback paths for testing. |
| **ADR-003** | **Open & Original Content Only (No External Permission Dependencies)** | Formal licensing negotiations with third-party portals slow iteration and introduce share-alike/proprietary lock-in. Rely exclusively on **OSM (ODbL)**, **Wikidata (CC0)**, **Wikimedia Commons**, and our **canonical curated YAML/SQLite registry**. | Zero legal/API-key blockers; requires strict internal schema validation, coordinate bounds checking, and freshness TTLs (`verified_at` / `expires_at`). |
| **ADR-004** | **Two-Tier Gemma-3 + Hybrid SQLite RAG Split** | Fine-tuned **Gemma-3 12B** (server/desktop, `90.83%` with RAG) and **Gemma-3 4B** (8-bit edge/mobile, `80.83%` with RAG) paired with deterministic SQLite **FTS5 + R-Tree** (`syria_tourism_offline.sqlite`) eliminate hallucinated UNESCO/governorate facts (`100%` Levantine accuracy). | Keeps model weights focused on dialect fluency and reasoning while volatile facts live in `zstd`-compressed delta packs (`~117 KB`). |
| **ADR-005** | **Store-and-Forward Outbox for Complaints & Intake** | Travelers in dead zones (e.g., Qalamoun, Dead Cities, desert routes) must still be able to file *Labbaik* (`011137`) overcharge/safety complaints or submit local initiative updates. | All outbound mutations write to a local SQLite outbox with idempotency keys and flush when connectivity returns. |

---

## 2. C4 Component & Clean Architecture

We follow **Ports & Adapters (Hexagonal Architecture)** so domain rules never depend on SQLite, FastAPI, MLX, or external HTTP clients.

```mermaid
flowchart TB
    subgraph Client["Delivery: Offline PWA & CLI"]
        PWA["Offline PWA (Service Worker + OPFS/IndexedDB)"]
        VoiceCLI["Voice & Receipt CLI (audio/voice_cli.py)"]
        MCPClient["External AI Clients (MCP / A2A)"]
    end

    subgraph App["Application & Agentic Layer"]
        FastAPI["Local / Edge API Gateway"]
        MCP["FastMCP Server (agents/mcp_server/server.py)"]
        A2A["A2A Gateway (agents/a2a_gateway/)"]
        Planner["Journey Planner Engine (planner/)"]
        Auditor["Receipt & Fact Auditor (audio/receipt_ocr.py)"]
    end

    subgraph Domain["Domain & Validation Core"]
        ContentSchema["Pydantic v2 Content Schemas (content/schema.py)"]
        ContentVal["Integrity & Freshness Validator (content/validate.py)"]
        TripVal["Itinerary Feasibility Validator (planner/validate.py)"]
        Outbox["Labbaik Store-and-Forward Outbox (agents/complaints/)"]
    end

    subgraph Infra["Infrastructure & Adapters"]
        SQLite["SQLite FTS5 + R-Tree Pack (search_geo/)"]
        LLM["Gemma-3 12B / 4B Runtime (MLX / Ollama / llama.cpp)"]
        AudioEngine["Whisper-Levantine + Offline TTS (audio/)"]
        RoutingPort["Routing Port (Haversine+RoadFactor -> OSRM/Valhalla)"]
    end

    PWA <--> FastAPI
    VoiceCLI --> AudioEngine
    VoiceCLI --> Auditor
    MCPClient <--> MCP
    MCPClient <--> A2A
    FastAPI --> Planner
    FastAPI --> LLM
    MCP --> Planner
    MCP --> SQLite
    MCP --> Outbox
    Planner --> TripVal
    Planner --> RoutingPort
    Planner --> SQLite
    ContentVal --> ContentSchema
    SQLite --> ContentVal
```

### Layer Responsibilities
1. **Domain (`content/`, `planner/schemas.py`, `planner/validate.py`):** Pure Pydantic v2 models and deterministic business rules (governorate bounding boxes, opening hours, freshness expiry, minimum dwell times, PII scrubbing). Zero network or model dependencies.
2. **Application (`planner/engine.py`, `agents/mcp_server/`, `agents/complaints/`, `audio/receipt_ocr.py`):** Orchestrates use cases—building feasible multi-day trips, auditing restaurant bills, building *Labbaik* complaint packets, and routing RAG context.
3. **Ports & Adapters (`search_geo/query_engine.py`, `planner/travel_time.py`, `audio/asr_whisper.py`, `audio/tts_arabic.py`):** Swappable interfaces. For example, `travel_time.py` uses a calibrated regional road-factor + intercity Pullman matrix offline today and exposes a clean interface for future offline OSRM/Valhalla graphs.
4. **Delivery (`PWA`, `FastMCP`, `A2A`, `CLI`):** Thin transport layers exposing typed JSON/Markdown/GPX/ICS outputs.

---

## 3. Data & Offline Sync Architecture

### 3.1 Canonical Content Pipeline (`content/` -> `search_geo/`)
- **Authoring Format:** Human-readable YAML files under `data/content/` validated strictly by `content/schema.py` and `content/validate.py`.
- **Trust & Freshness Tiers:**
  - **Tier 1 (Canonical):** Official emergency/complaint channels (`Labbaik 011137`, Civil Defense), UNESCO inscribed vs. Tentative List status, governorate geography.
  - **Tier 2 (Community/Verified):** Curated walking tours, seasonal calendars, local hiking/camping/horseback initiatives, vetted stays (solar power, cash/pay-on-arrival flags).
  - **Tier 3 (Volatile / Expiring):** Ticket prices, exchange-rate notes, temporary road closures, opening-hour overrides. Every volatile record **must** carry `verified_at` and `expires_at` ISO dates; expired records trigger staleness warnings rather than silent misinformation.
- **Offline Pack Distribution:**
  - `search_geo/build_offline_db.py` compiles validated JSON/YAML into `syria_tourism_offline.sqlite` (FTS5 Arabic-normalized full-text index + R-Tree 2D spatial index).
  - Compressed with `zstd` (`syria_pack_v1.sqlite.zst`, `~117 KB` core pack) for ultra-low-bandwidth delta sync over 2G/3G or local Wi-Fi.

### 3.2 Offline PWA Storage Strategy
- **Service Worker:** App-shell caching (HTML/CSS/JS/WASM) with stale-while-revalidate for UI assets.
- **OPFS / IndexedDB:** Stores the active SQLite pack (queried client-side via `sqlite-wasm` or local companion FastAPI), user-saved itineraries, offline *Labbaik* outbox queue, and downloaded audio tour clips per governorate.
- **Background Sync:** When `navigator.onLine` recovers, flushes queued *Labbaik* complaint packets and fetches delta `zstd` content patches.

---

## 4. AI Agentic Architecture & Guardrails

We follow production AI agentic best practices to prevent hallucination, prompt injection, and unsafe autonomous actions:

```mermaid
sequenceDiagram
    participant U as Traveler (Voice/Text)
    participant ASR as Whisper + Gazetteer Hotwords
    participant Guard as Intent & Injection Guard
    participant Orch as Agent / MCP Router
    participant Det as Deterministic Engines (SQLite / Planner / Auditor)
    participant LLM as Gemma-3 (12B / 4B)
    participant TTS as Syrian Offline TTS

    U->>ASR: Arabic / Levantine Voice Note (.ogg)
    ASR->>Guard: Normalized text + place-name correction
    Guard->>Orch: Sanitized intent + user constraints
    Orch->>Det: Typed tool calls (search_places, plan_trip, audit_receipt)
    Det-->>Orch: Verified JSON + freshness warnings + <sources>
    Orch->>LLM: System prompt + grounded <sources> (no raw web HTML)
    LLM-->>Orch: Dialect-matched response (no fabricated numbers/URLs)
    Orch->>TTS: Clean Arabic text
    TTS-->>U: <50 KB Opus audio + structured cards / GPX / ICS
```

### Agentic Best Practices Enforced
1. **Typed Tool Contracts (MCP):** Every tool exposed by `agents/mcp_server/server.py` uses strict parameter types, bounded limits, and deterministic JSON return schemas (`verified_facts`, `warnings`, `sources`).
2. **Untrusted Input & Prompt-Injection Defense:**
   - User-submitted organizer messages (`organizer_intake.py`), OCR text from receipts, and external descriptions are treated as **untrusted data**, never instructions.
   - `content/validate.py` rejects raw HTML/script tags, suspicious URLs, and unverified personal phone numbers in editorial text.
   - The RAG router (`retrieve_rag_sources`) injects structured `<sources>` blocks and strips meta-citation artifacts before user delivery.
3. **Human-in-the-Loop (HITL) for External Side Effects:**
   - *Labbaik* complaints are **drafted and queued** (`syria_draft_complaint` -> SQLite outbox), requiring explicit user confirmation before dispatch via `011137` / WhatsApp / email.
   - No automated payments, bookings, or external writes occur without explicit user confirmation.
4. **Model-Agnostic Evaluation Gates:**
   - Every change to prompts, RAG routing, or model weights must pass `pytest tests/` (deterministic unit & contract tests) AND `eval/run_50_questions.py` (factual accuracy, dialect naturalness, zero English boilerplate leak, zero fabricated UNESCO/landmark claims).
5. **Observability & Graceful Degradation:**
   - If the LLM runtime is unavailable or device RAM is constrained, the PWA and MCP server still serve **100% functional** search, spatial nearby lookup, itinerary planning, GPX/ICS export, and receipt auditing deterministically.

---

## 5. Security, Privacy & Safety

- **Zero Telemetry by Default:** All trip plans, GPS coordinates, voice notes, and receipt photos stay on-device unless the user explicitly exports or submits a *Labbaik* complaint.
- **PII Minimization:** Editorial content and training data are scanned to prevent personal mobile numbers or private addresses from leaking into model weights or public packs.
- **Safety-First Routing:** Planner and RAG outputs surface seasonal/access advisories (e.g., licensed local guide requirements for desert/border/mountain trails, cash-only reminders, solar-power stay filters).
