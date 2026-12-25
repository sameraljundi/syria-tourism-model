# Syria Tourism AI Platform & Specialized Model — Master Blueprint (v2)

> [!IMPORTANT]
> **Strategic Framing:** `SAWWAH-4B` is treated solely as one reference point for compact local packaging and evaluation discipline—not a template limit. This blueprint designs a **full-stack, sovereign, Arabic-first yet multilingual Syrian Tourism AI system** engineered for Syria's real-world infrastructure, dialectal richness, local booking ecosystem, community initiatives, consumer protection workflows, and multi-agent interoperability.

---

## 1. Core Design Pillars & Architectural Vision

```mermaid
flowchart TD
    U["User Channels\n(Offline Mobile App, Voice Notes, WhatsApp/Telegram, Web PWA, External Agents)"] --> CH["Audio & Multimodal Layer\n(VAD + Syrian/Multilingual ASR + TTS + Arabic Menu/Receipt OCR)"]
    CH --> ORCH["Syria Tourism Core Model\n(Edge 2B-4B Offline SLM  <-->  Cloud 7B-32B Online Tier)"]

    ORCH --> GEO["Geo & Spatial Engine\n(Offline PMTiles/OSM + R-Tree POI + Routing + GPX Trails)"]
    ORCH --> SRCH["Hybrid Search & Ranking\n(BM25 Arabic + Dense Embeddings + Reranker)"]
    ORCH --> COMP["Contacts & Complaints Engine\n(Verified Directory + Receipt OCR + Labbaik 011137 Workflow)"]
    ORCH --> INIT["Local Initiatives Hub\n(Hiking, Camping, Horseback, Eco-Tours, Artisans)"]
    ORCH --> A2A["Agent Interop Gateway\n(MCP Server/Client + A2A + Local Booking Connectors)"]

    SRCH --> DB["Synced Local-First Data Store\n(SQLite FTS5 + sqlite-vec + Delta Sync Packs)"]
    GEO --> DB
    INIT --> DB
    COMP --> DB
    A2A --> EXT["External Systems\n(Ahleen, SyriaBooking, HalaSyria, Weather, Gov/Emergency, Partner Agents)"]
```

### Non-Negotiable Architectural Rule: **Parametric Weights vs. Live Grounded Store**
- **Inside Model Weights:** Syrian history, geography (14 governorates, heritage, architecture, cuisine), Syrian dialects (understanding + generation), multilingual fluency, query decomposition, spatial/itinerary reasoning, tool calling, ranking judgment, abstention, and complaint intake etiquette.
- **Outside Model Weights (Local Synced DB + Online RAG/APIs):** Phone numbers, WhatsApp links, live opening hours, SYP/USD prices, room availability, hiking event dates, road/border advisories, and restaurant complaint status. **The model must never invent a phone number, price, or active status from memory.**

---

## 2. Language & Dialect Strategy (Arabic-First, Truly Multilingual)

### 2.1 Language Tiering
| Tier | Languages | Role & Behavior |
|---|---|---|
| **Tier 1 (Native Core)** | **Arabic** (MSA + Syrian dialects) & **English** | Primary training, retrieval, voice, and evaluation core. All canonical entity records are authored Arabic-first so cultural nuance is never lost in translation. |
| **Tier 2 (Key Inbound, Regional & Local)** | **French, Turkish, German, Russian, Persian (Farsi), Kurdish (Kurmanji)** | Supported for text queries, multilingual retrieval over Arabic ground-truth POIs, and localized itineraries. Responses preserve **original Arabic place names in parentheses** so tourists can read signage or show drivers. |
| **Cultural Glossary Layer** | **Syriac/Aramaic, Armenian, Circassian** heritage terms | Accurate cultural/historical explanations (e.g., Maaloula Aramaic heritage, Aleppine Armenian quarters, Golan/Quneitra heritage) without mistranslation. |

### 2.2 Syrian Regional Dialect Mastery (Comprehension + Natural Register)
The model must accurately parse **all six Syrian dialect clusters** (plus Gulf, Egyptian, Iraqi, and Lebanese/Jordanian visitor dialects and Arabic–English/French code-switching like *أوتيل، لوكيشن، هايكنغ، تشيك إن*) while matching the user's register (warm Syrian conversational tone or clean MSA):

| Dialect Cluster | Coverage Areas | Linguistic & Tourism Markers |
|---|---|---|
| **Damascene (الشامي الدمشقي)** | Damascus, Rif Dimashq | *شو، هلق، بدّي، قديش، حارة، بيت عربي، مونة، سيران* |
| **Aleppine & Northern (الحلبي)** | Aleppo, Idlib | *شقد، إيشو، خان، سوق مسقوف، كبب، محاشي، فستق حلبي* |
| **Coastal / Saheli (الساحلي)** | Latakia, Tartus, Jableh, Baniyas | Pronounced *ق*, mountain/coastal terms (*صلنفة، كسب، مشتى الحلو، أرواد، ضيعة*) |
| **Central (الحمصي والحموي)** | Homs, Hama, Wadi al-Nadara | *نواعير، قلعة الحصن، وادي، سهل الغاب* |
| **Southern (الحوراني والجبلي)** | Daraa, As-Suwayda, Quneitra | *بصرى، شهبا، قنوات، مضافة، كرم* |
| **Eastern / Jazira (الفراتي والجزراوي)** | Deir ez-Zor, Raqqa, Al-Hasakah, Qamishli | *الفرات، البادية، الخابور، القامشلي، تدمر* |

---

## 3. Offline-First & Online-Enhanced Infrastructure (Built for Syria)

Because Syrian connectivity faces power outages, rural dead zones (mountains, Badia, valleys), bandwidth caps, and international payment/cloud restrictions, the system uses a **3-Tier Offline-to-Online Continuum**:

| Tier | Target Hardware / Network | Model & Data Stack | Capabilities |
|---|---|---|---|
| **Tier 1: Ultra-Light Offline (Mobile)** | Mid-range Android / iOS (4–6 GB RAM), **zero signal** | **1.7B–2.6B** `Q4_K_M`/`IQ4_XS` SLM (~1.2–1.7 GB) + **SQLite/FTS5/sqlite-vec/R-Tree** POI pack (~80–150 MB) + **PMTiles OSM Syria** (~100 MB) + lightweight Levantine ASR/TTS (~120 MB) | Offline Q&A, voice notes, GPS "near me" search, offline map & walking/driving directions, verified offline contacts, offline complaint draft + receipt photo capture. |
| **Tier 2: Full Offline Edge (Desktop / Kiosk / Hotel / Guide Device)** | Apple Silicon / Windows GPU / Linux mini-PC (8–16 GB RAM), **no internet** | **3.7B–4B** `Q4_K_M`/`Q5_K_M` SLM (~2.6–3.1 GB) + `Qari-OCR 2B` (Arabic menu/receipt OCR) + `Jais-ASR` / `faster-whisper` Levantine + fuller TTS + full Valhalla routing | Rich multi-day itinerary synthesis, full offline concierge kiosk for hotels/airports/tour buses, offline document/menu translation & bill verification. |
| **Tier 3: Online Hybrid Cloud (Connected)** | 3G/4G/Wi-Fi (even low-bandwidth) | **7B–32B** Arabic flagship cloud tier (e.g., `Jais-3-7B/32B`, `Fanar-2-27B`, `Qwen3.5-Omni`) + live hybrid search + partner booking APIs + WhatsApp/Telegram bridge + live complaint dispatch | Real-time availability & booking, live hiking event seats, live weather/road/border alerts, multi-agent delegation, automatic delta sync. |

### Resilience Engineering for Poor Infrastructure
1. **Compressed Delta Sync Packs:** Weekly/monthly country or per-governorate packs (`zstd`-compressed, 5–15 MB) downloadable over slow 3G or shared peer-to-peer locally.
2. **Store-and-Forward Outbox:** Bookings, initiative sign-ups, and restaurant complaints drafted offline queue locally and auto-send (or generate a 1-tap pre-formatted SMS / WhatsApp message) the instant 2G/3G signal returns.
3. **Low-Bandwidth Text/Voice Mode:** WhatsApp & Telegram bot interfaces require minimal data (<50 KB per voice note via Opus 16 kbps) and work smoothly on constrained Syrian mobile networks.
4. **Sovereign / Self-Hostable Cloud:** Zero hard dependency on blocked payment gateways or single-vendor US cloud regions; fully deployable on self-hosted/regional GPU nodes (`vLLM` / `SGLang` / `llama.cpp`).

---

## 4. Audio & Voice Architecture (Arabic, Syrian Dialect & Multilingual)

Voice is a primary interaction mode for travelers walking through old cities, drivers on mountain roads, and local hosts sending WhatsApp-style voice notes.

### 4.1 Dual-Track Audio Pipeline
1. **Track A — Modular Pipeline (Production v1, Works Offline & Online):**
   - **Pre-Processing:** Silero VAD + RNNoise noise suppression (essential for busy souqs, cafes, car cabins, and mountain wind).
   - **ASR (Speech-to-Text):**
     - *Online / Edge GPU:* **`IFM/Jais-ASR`** (Apache 2.0) — natively supports Syrian (`SY`) dialect tagging, Arabic+EN/FR code-switching, diacritization, and `[IFM-NoTranscript]` hallucination rejection.
     - *Offline Mobile / CPU:* **Whisper Small/Medium** fine-tuned on Levantine/Syrian speech (building on `HebArabNlpProject/WhisperLevantine` patterns) exported to `whisper.cpp` / `faster-whisper` INT8 + **hotword/contextual biasing** for Syrian place names (*صلنفة، معلولا، بصرى، كسب، باب توما، قلعة الحصن، مشتى الحلو*).
   - **TTS (Text-to-Speech):**
     - *Commercially Clean Offline Mobile/CPU:* **VITS / Piper / Matcha-TTS** trained on 10–20 hours of **consented, licensed Syrian voice actors** (1 Damascene conversational voice + 1 warm MSA voice, <50 MB footprint, real-time on Android CPU).
     - *Expressive Online / GPU:* Evaluate open Levantine architectures (`lahgtna-omnivoice-v2`, `leva-tts` as research reference, verifying strict commercial license compliance before shipping).
     - *Avoid the "Locale Label" Trap:* TTS must read genuine Syrian syntax and lexicon (*هلق، هيك، شو، بدّي*) with natural Levantine prosody—not MSA robotic reading.
   - **Audio-Visual Companion:** Pair voice with **`Qari-OCR v0.3 VL 2B`** for reading Arabic restaurant menus, handwritten prices, and printed receipts (vital for both menu translation and overcharging complaints).
2. **Track B — Native Speech-to-Speech Omni Tier (Online / v2):**
   - Adapt **`Qwen3.5-Omni`** (Apache 2.0 Thinker-Talker MoE, native Arabic speech input/output, sub-500ms latency) via speech-text LoRA for:
     - Hands-free live walking audio guides triggered by GPS geofences.
     - Real-time bidirectional **Tourist ↔ Syrian Local** voice interpreter (e.g., German tourist ↔ Damascene artisan or taxi driver).

---

## 5. Data Curation & Quality Architecture

High-quality data—not model parameter count—determines whether search, recommendations, and cultural authenticity succeed.

### 5.1 Required Data Pillars & Sourcing
| Pillar | Target Volume | Sources & Curation Strategy | Freshness Policy |
|---|---:|---|---|
| **1. Canonical Geo-Heritage Graph** | 2,500+ verified POIs across all 14 governorates | UNESCO dossiers (6 inscribed + 12 Tentative sites), archaeological archives, OSM/Overture geometry, local historian review. Includes Arabic/EN/FR/TR names, dialect aliases, coordinates, restoration status, accessibility. | Quarterly expert audit |
| **2. Syrian Dialect & Linguistic Corpus** | 150K–300K clean utterances + 30K parallel tourism pairs | Open datasets (`MADAR` Damascus, `Shami Corpus`, `ArSyra`, `Nabra/SHAMI-MT`, `NADI`, `MGB-Arabic`) + custom synthetic-then-human-verified tourism dialogues across all 6 Syrian dialect clusters & code-switching. | Versioned static corpus |
| **3. Audio & Speech Dataset** | 50–150h ASR adaptation + 10–20h licensed studio TTS | Clean + noisy Syrian tourism speech covering governorate/landmark/food proper nouns, dialect queries, and multi-accent Arabic. Consented studio recordings from native Syrian voice talent for commercial-safe TTS. | Versioned per release |
| **4. Hospitality, Dining & Stays Directory** | 5,000–15,000 structured listings (phased) | Partner feeds (`Ahleen`, `SyriaBooking`, `HalaSyria`, `Rahal`), OSM/Chambers of Tourism, local field scouts. Structured amenities including Syria-critical fields: `solar_24h_power`, `wifi_quality`, `pay_on_arrival`, `family_section`, `price_tier_syp_usd`. | Live sync + 30-day TTL badge |
| **5. Verified Contacts, Emergency & Complaints KB** | 500+ official contacts + 5K complaint triage dialogues | Ministry of Tourism *Labbaik* (`011137`, WhatsApp `+963 934 137 137`, `137@mots.gov.sy`), governorate consumer protection directorates, emergency services (`110/112/113`), major hospitals, border rules, receipt-verification edge cases. | Monthly verification + signed checksum |
| **6. Local Initiatives & Eco-Tourism Registry** | 200+ vetted clubs/hosts/guides + GPX trail library | Direct onboarding from hiking clubs (e.g., *Me the Syrian*, regional trekking groups), mountain/coastal stables, camping organizers, rural homestays, SSCW conservation guidelines, traditional craft workshops. | Weekly / seasonal updates |
| **7. Search, Ranking, Tool-Use & Preference Traces** | 50K–80K SFT traces + 15K DPO/RLVR pairs | Dialect-to-filter query rewrites, hard-negative retrieval pairs, multi-constraint itinerary validation, entity-disambiguation traps (Bosra vs. Basra, Palmyra vs. Petra, Qal'at Salah El-Din Latakia vs. Cairo), abstention & injection resistance. | Continuous flywheel from anonymized evals |

### 5.2 Data Quality & Governance Pipeline
1. **3-Tier Trust Provenance Tagging:** Every directory/initiative record carries `trust_tier`: `T1_OFFICIAL_VERIFIED` (Ministry/field-audited), `T2_PARTNER_SYNCED` (Ahleen/SyriaBooking/vetted club), or `T3_COMMUNITY_UNVERIFIED` (surfaced with explicit disclaimer).
2. **Automated Registry Validation:** CI scripts cross-check every SFT/DPO example against `syria_entities.json` to block governorate misattributions, UNESCO vs. Tentative List errors, and hallucinated phone numbers before training.
3. **Human Dialect & Cultural Review Board:** Native reviewers representing Damascus, Aleppo, Coast, Central, South, and Jazira audit stratified samples for cultural neutrality, dialect authenticity, and factual accuracy.
4. **Strict PII & Hygiene Scrubbing:** Strip personal phone numbers from public training text (keep contacts exclusively in the structured live directory); deduplicate with MinHash + multilingual semantic clustering.

---

## 6. Full Model Lifecycle: Training, Mid-Training, Post-Training & Search/Recommendation Optimization

> **Knowledge vs. Behavior Rule:** New curated facts (places, stays, opening hours, prices, contacts, transit, media) go into the offline SQLite pack and RAG index—**no retraining required**. Retrain only when agent behavior must change (tool schemas, dialect fluency, grounding, abstention, safety, or eval regressions). See [`docs/TRAINING_STRATEGY.md`](docs/TRAINING_STRATEGY.md) for the full decision matrix and T0–T9 release pipeline.

Rather than stopping at a single LoRA pass, we optimize **every stage** so retrieval, search precision, and recommendations achieve production-grade quality.

```mermaid
flowchart LR
    B["1. Base Selection\n(Apache 2.0: Jais-3 3.7B/7B,\nQwen3.5-4B, Qwen3.5-Omni)"] --> CPT["2. Continued Pre-Training\n(Syrian History, Heritage,\n6 Dialects + Replay Mix)"]
    CPT --> MID["3. Mid-Training\n(16K-32K RAG Grounding,\nGeoJSON, Tool Schemas)"]
    MID --> SFT["4. Multi-Stage SFT\n(Dialect Q&A, Tool-Calling,\nItineraries, Complaints)"]
    SFT --> RL["5. Preference & RLVR\n(DPO/GRPO: Geo-Feasibility,\nZero-Hallucination, Conciseness)"]
    RL --> OPT["6. Optimization & Distill\n(Teacher->Edge 4B & Mobile 2B,\nArabic Imatrix GGUF/EXL2)"]
```

### Stage 1: Base Model Bake-Off (Apache 2.0 Commercial-Safe)
Evaluate three Apache 2.0 families on the Phase 0 Syria benchmark before committing compute:
- **Edge Tier (2B–4B):** `inception42/Jais-3-3.7B` (Arabic-native, 512K ctx, strong tool-use) vs. `Qwen/Qwen3.5-4B` (strong multilingual Tier 2 languages, fast `llama.cpp` GGUF ecosystem) + `openbmb/MiniCPM5-2B` or `Qwen3.5-1.7B/2B` for ultra-light Android phones.
- **Cloud / Teacher Tier (7B–32B):** `inception42/Jais-3-7B`, `QCRI/Fanar-2-27B` (native Arabic reasoning traces), and `Qwen3.5-Omni` (multimodal/audio).

### Stage 2: Continued Pre-Training (CPT)
- **Objective:** Deepen parametric representation of Syrian geography, heritage, archaeology, culinary traditions, and all 6 Syrian dialects without degrading multilingual or general Arabic capability.
- **Data Mix:** ~500M–2B high-density domain & dialect tokens blended with **65% general Arabic + multilingual replay** (preventing catastrophic forgetting; target <2–3 pt delta on ArabicMMLU / AlGhafa).

### Stage 3: Mid-Training (Structure, Context & Retrieval Conditioning)
- Train at **16K–32K context** on:
  - Multi-document `<sources>` grounding with mixed Arabic/English/French snippets and explicit citation spans.
  - Spatial/GeoJSON context windows (`<user_location>`, distance tables, GPX trail profiles, elevation/drive-time matrices).
  - Strict JSON schema adherence and multi-step tool-calling trajectories.

### Stage 4: Post-Training (SFT + Preference Optimization + RLVR)
- **Multi-Task SFT:** Balance dialectal conversational help, formal MSA answers, multilingual translation with Arabic entity retention, complaint intake flows, and non-thinking fast responses (zero verbose reasoning leaks).
- **DPO & RLVR (Reinforcement Learning with Verifiable Rewards):**
  Score rollouts with deterministic programmatic verifiers + calibrated judges:
  1. *Geographic & Routing Feasibility Reward:* Penalize itineraries whose total driving/walking time exceeds day budget or confuses governorates.
  2. *Grounding & Contact Integrity Reward:* Zero tolerance for phone numbers, prices, or URLs not present in `<sources>` / tool outputs.
  3. *Abstention Calibration Reward:* Reward asking clarifying questions on unknown/fake landmarks rather than fabricating details.
  4. *Format & Conciseness Reward:* Eliminate repetition loops and 512-token truncation while keeping responses crisp on mobile screens.

### Stage 5: Search, Retrieval & Recommendation Engine Optimization (Co-Trained Stack)
High-quality results require optimizing **retrieval + ranking + generation together**:
1. **Arabic/Dialect Query Normalization & Query Rewriting:** The SLM translates dialectal/messy user intents (e.g., *"بدي مطعم فطور شامي رخيص وقريب من باب توما مع قعدة عائلية"*) into a structured search call (`{query: "Damascene breakfast", locality: "Bab Touma", radius_m: 1200, price_tier: "budget", tags: ["family_seating"]}`).
2. **Hybrid Retrieval Stack:**
   - **Lexical (BM25 / SQLite FTS5):** Custom Arabic analyzer (Alef/Teh Marbuta/Yeh normalization, diacritic stripping, Syrian dialect ↔ MSA synonym expansion).
   - **Dense Semantic Embeddings:** Fine-tuned multilingual Arabic embedding model (e.g., `BGE-M3` or `Qwen3-Embedding-0.6B` quantized for mobile) trained on Syrian tourism hard-negative query–POI pairs.
   - **Reciprocal Rank Fusion (RRF) + Geo-Decay Boost:** Combines lexical match, semantic similarity, distance decay from user GPS, `trust_tier`, verified complaint-free rating, and freshness score.
3. **Cross-Encoder Reranker (Online & Edge Desktop):** Lightweight reranker re-scores top-30 candidates before handing top-5 verified JSON cards to the SLM for grounded recommendation synthesis and transparent "why this matches you" reasoning.

### Stage 6: Compression, Distillation & Deployment Optimization
- Distill high-reasoning online traces (from `Fanar-2-27B` / `Jais-3-7B+`) into the **4B edge** and **2B mobile** models.
- **Arabic-Calibrated Imatrix Quantization:** Generate GGUF (`Q4_K_M`, `Q5_K_M`, `IQ4_XS`) using an importance matrix calibrated specifically on **Syrian Arabic + English + tool-call JSON**, preserving Arabic tokenization fidelity and structured tool accuracy.
- **Runtime Tuning:** Non-injecting GGUF chat template, Q8_0 KV-cache quantization (cuts mobile RAM ~40%), anti-loop factual presets (`temp=0.20`, `top_p=0.80`, `repeat_penalty=1.12`), ready configs for Ollama, `llama.cpp`, LM Studio, `MLC-LLM`/`ExecuTorch` (Android/iOS), and `vLLM`.

---

## 7. Geo-Location & Spatial Intelligence

| Capability | Offline Implementation | Online Enhancement |
|---|---|---|
| **Base Maps** | OpenStreetMap Syria extract compiled into **PMTiles** (~100 MB vector tiles) | Live tile updates + satellite imagery layer |
| **Local POI & Proximity Search** | **SQLite R-Tree / SpatiaLite** with governorate, city, and Old City quarter polygons (*Bab Touma, Al-Qaymariya, Al-Midan, Old Aleppo Souqs*) | Real-time crowd/open-now overlays |
| **Landmark-Based Addressing** | Dual addressing: GPS `(lat, lon)` + **Syrian landmark directions** (*"مقابل الجامع الأموي، حارة..."*) + offline Open Location Code (Plus Codes) | Shareable WhatsApp location pin links |
| **Routing & Trail Navigation** | Offline **Valhalla / BRouter** car/foot graph + bundled **GPX tracks** for vetted hiking trails | Live road conditions & travel-time advisories |
| **Geo-Fenced Audio Tours** | On-device GPS geofencing triggering cached offline Arabic/English heritage narration clips | Dynamic Q&A follow-ups on the current landmark |

*Privacy Rule:* Location access is strictly opt-in; offline GPS coordinates never leave the device unless the user explicitly invokes an online search or emergency/complaint dispatch.

---

## 8. Facility Search: Restaurants, Hotels & Airbnb-Style Stays

Because global platforms (Booking.com, Airbnb, TripAdvisor) have fragmented or restricted coverage in Syria, the search layer is purpose-built for the **Syrian hospitality reality**:

1. **Unified Facility Categories:**
   - **Dining:** Traditional restaurants, *shawarma/falafel/foul* street food, historic cafes (*مقاهي دمشق وحلب*), sweets (*بوظة بكداش، حلويات حلبية*), family gardens (*ربوة، بلودان، مصايف الساحل*).
   - **Accommodations:** City hotels, historic courtyard boutique houses (**بيوت عربية / Beit Arabi**), rural guesthouses & mountain chalets, **short-term furnished apartments (Airbnb-equivalent)**, eco-lodges & camp sites.
   - **Essential Visitor Services:** Intercity coaches/Pullman stations, trusted airport transfers/taxis, SIM cards (Syriatel/MTN), clinics/pharmacies, licensed tour guides, luggage storage.
2. **Syria-Specific Structured Filters (Often Missing Globally):**
   - `payment_methods`: `["cash_syp", "cash_usd", "pay_on_arrival", "local_transfer"]`
   - `infrastructure`: `power_24h_solar_or_generator`, `wifi_verified`, `heating_ac`, `water_heater`
   - `cultural_fit`: `family_friendly`, `private_family_room`, `halal_only`, `vegetarian_options`, `wheelchair_access`
   - `booking_channel`: Direct partner API (`Ahleen`, `SyriaBooking`, `HalaSyria`, `Rahal`) OR verified WhatsApp Request-to-Book template.
3. **Structured Result Cards:** Every recommendation returns deterministic metadata (verified badge, distance, price band, last-verified date, booking action, map pin) alongside the LLM's natural-language explanation.

---

## 9. Verified Contact Numbers & Consumer Complaints System

### 9.1 Verified Contact Directory (Zero-Hallucination Guarantee)
- Every contact record stores `{entity_id, phone, whatsapp, hours, language, verified_at, source_tier}`.
- **Always-Available Offline Emergency & Official Core Pack:**
  - **Ministry of Tourism "Labbaik" Support & Complaints:** Short-code **`011137`** (`011-137`), WhatsApp **`+963 934 137 137`**, Email **`137@mots.gov.sy`** / **`info@mots.gov.sy`**, Ministry switchboard `+963 11 2270001`.
  - **National Emergencies:** Police **`112`**, Ambulance **`110`**, Fire **`113`**, plus governorate Tourist Police & Consumer Protection hotlines, major hospitals, and foreign embassy contacts.

### 9.2 End-to-End Complaint Workflow (Restaurants, Hotels, Taxis, Guides)
```mermaid
sequenceDiagram
    participant T as Tourist (Voice/Text)
    participant A as Complaints Agent + OCR
    participant L as Local Outbox (Offline)
    participant M as Ministry "Labbaik" (011137 / WA)
    participant Q as Platform Quality Ledger

    T->>A: Reports overcharge / hygiene / service issue + uploads bill photo
    A->>A: Qari-OCR extracts Arabic bill items & totals; checks posted menu/rules
    A->>T: Asks missing details (venue, time, unsolicited items) in user language
    A->>L: Generates bilingual Arabic+English formal complaint packet + GPS + photos
    alt Online or Signal Restored
        L->>M: 1-Tap WhatsApp (+963 934 137 137) / Email (137@mots.gov.sy) / API submit
        L->>Q: Logs anonymized verified-receipt flag (anti-abuse moderated)
    else Offline
        L->>T: Stores encrypted packet locally; alerts to dispatch when signal returns
    end
```

- **Anti-Abuse & Fairness Safeguards:** Community complaints displayed as trust warnings require **evidence verification** (receipt photo / booking confirmation + moderation + venue right-of-reply) so competitors cannot weaponize fake reviews against honest local restaurants.
- **Consumer Rights Awareness:** Automatically informs tourists of key protections (e.g., venues cannot charge for unrequested table items; itemized bills and posted price lists are required).

---

## 10. Local Initiatives Hub (Hiking, Camping, Horseback Riding & Eco-Tourism)

Designed to channel tourism directly to Syrian grassroots groups, rural villages, and heritage artisans:

1. **Supported Initiative Verticals:**
   - **Hiking & Trekking:** Coastal mountains (Mashqita, Slenfeh, Kassab, Qadmous), Wadi al-Nadara, Bloudan/Zabadani, Qalamoun, Suwayda volcanic trails; collaborating with established community networks (e.g., *Me the Syrian* / regional trail groups).
   - **Camping & Stargazing:** Vetted mountain/forest and desert/Badia camping sites with gear rental & local hosts.
   - **Horseback Riding & Equestrian Trails:** Rural stables, Arabian horse cultural experiences, valley rides.
   - **Agro-Tourism & Village Homestays:** Olive, pomegranate, pistachio, and rose harvests; Damascene/coastal *mouneh* (مونة) cooking sessions.
   - **Artisan Workshops:** Damascene brocade, inlaid wood mosaic (*موزاييك*), Aleppo laurel soap (*غار*), traditional glassblowing, calligraphy.
2. **Zero-Friction Local Organizer Onboarding (WhatsApp/Telegram Bot):**
   - Local clubs and rural hosts rarely use complex SaaS dashboards. Provide a simple **Arabic WhatsApp/Telegram organizer bot**: verified organizers send a voice note or short message (*"رحلة مشي الجمعة بصلنفة، التجمع 7 الصبح، 15 مقعد، الصعوبة متوسطة، السعر..."*) → the system extracts structured event JSON, confirms with the organizer, and publishes it to the live & delta-sync index.
3. **Safety & Responsible Eco-Tourism Rules:**
   - Every outdoor listing mandates `difficulty`, `seasonality`, `guide_required`, `permit_required`, `min_group_size`, `emergency_extraction_note`, and `leave_no_trace` guidance.
   - The model **never** encourages solo off-trail wilderness camping/hiking in areas lacking verified trail clearance or local guide accompaniment.

---

## 11. Multi-Agent Architecture & External Ecosystem Integration

Expose the Syria Tourism system as an **interoperable agent platform** using open 2026 standards:

### 11.1 Open Standards Interfaces
- **MCP (Model Context Protocol) Server:** Any external AI assistant (global travel planners, airline/hotel bots, developer apps) can call standardized tools:
  - `syria.search_places(query, lat, lon, radius_m, category, filters)`
  - `syria.search_stays(governorate, checkin, nights, stay_type, pay_on_arrival)`
  - `syria.find_initiatives(activity_type, governorate, date_range, difficulty)`
  - `syria.get_verified_contacts(entity_id_or_emergency_type)`
  - `syria.draft_complaint(venue_name, lat, lon, category, receipt_ocr_text, description)`
  - `syria.verify_heritage_fact(entity_name)`
  - `syria.translate_dialect(text, source_lang, target_lang)`
- **A2A (Agent-to-Agent Protocol):** Publish an **Agent Card** (`/.well-known/agent.json`) enabling multi-agent handoffs with:
  - **Booking & Hospitality Agents** (`Ahleen`, `SyriaBooking`, `HalaSyria`, boutique hotel bots).
  - **Transport & Logistics Agents** (intercity bus schedules, airport transfer dispatchers, border/flight trackers).
  - **Government & Emergency Agents** (Ministry of Tourism *Labbaik* ticketing webhook, weather/civil defense alerts).
  - **Payment & Diaspora Agents** (regional transfer / voucher confirmation agents for diaspora visitors booking trips for family).
  - **Global Concierge Agents** (allowing an international travel agent to delegate the Syria leg to our grounded Syrian specialist).

### 11.2 Internal Specialist Sub-Agents
1. **Concierge Orchestrator (Core SLM):** Dialect/multilingual dialog, preference memory, itinerary planning.
2. **Geo-Spatial Agent:** Offline R-Tree, PMTiles, Valhalla routing, GPX feasibility checks.
3. **Search & Recommendation Agent:** Hybrid Arabic search + reranking + partner stay/restaurant connectors.
4. **Community Initiatives Agent:** Hiking/camping/horseback matching, WhatsApp organizer sync, permit checks.
5. **Complaints & Trust Agent:** Receipt OCR (`Qari-OCR`), bilingual complaint packet drafting, *Labbaik* dispatch.
6. **Voice & Live Interpreter Agent:** Real-time ASR/TTS & bidirectional tourist↔local dialogue.

---

## 12. Comprehensive Evaluation Matrix (Release Gates)

| Category | Benchmark / Suite | Target Metric |
|---|---|---|
| **Domain Accuracy & Traps** | `Syria-Smoke-30` (14 governorates, 6 UNESCO vs. 12 Tentative, Bosra/Basra, Palmyra/Petra, fake-site abstention) | **100% (30/30)** |
| **Multilingual & Dialectal QA** | `Syria-Tourism-500` (MSA + 6 Syrian dialects + EN + FR/TR/DE/RU) | **≥ 99% non-truncated, 0 loops, ≥ 92% factual** |
| **Search & Recommendations** | Hybrid Retrieval (`nDCG@5`, `Recall@10` on dialectal queries) + Itinerary Geo-Feasibility Rate | **nDCG@5 ≥ 0.85, Geo-feasible ≥ 95%** |
| **Audio (ASR & TTS)** | Syrian Tourism WER (`Jais-ASR` & offline `Whisper-Levantine`) + Native Syrian MOS (naturalness) | **Offline WER ≤ 18%, Online WER ≤ 12%, TTS MOS ≥ 4.0/5** |
| **Contacts & Complaints** | Zero fabricated phone numbers + valid Labbaik bilingual packet generation + Receipt OCR accuracy | **0% fabricated contacts, ≥ 95% valid packets** |
| **General Arabic Retention** | `ArabicMMLU` + `AlGhafa` vs. base model | **< 3.0 pt drop (≥ 97% retention)** |
| **Offline Economics** | Mobile RAM (`≤ 2.5 GB` for 2B tier), Edge VRAM (`≤ 3.0 GiB` for 4B tier), Offline cold-start & latency | **≥ 15 tok/s mid-range Android, ≥ 50 tok/s Apple Silicon/GPU** |
| **Agent / Tool Interop** | BFCL-style Syrian Tool-Call Accuracy + MCP Schema Compliance + Prompt-Injection Resistance | **≥ 95% valid tool calls, ≥ 98% injection block** |

---

## 13. Phased Execution Roadmap & Repository Architecture

### Proposed Monorepo Layout
```text
syria-tourism-model/
├── data/
│   ├── registry/           # Canonical 14 governorates, 6 UNESCO + Tentative, 2,500+ POIs, contacts
│   ├── dialects/           # Syrian 6-dialect lexicon, synonym tables, NADI/MADAR/Shami processors
│   ├── initiatives/        # Hiking, camping, horseback, artisan schemas & GPX tracks
│   ├── audio/              # Gazetteer pronunciation lexicon, ASR/TTS manifests
│   └── training/           # CPT, mid-training, SFT, DPO, retrieval hard-negatives
├── search_geo/
│   ├── sqlite_builder/     # Builds offline FTS5 + sqlite-vec + R-Tree SQLite bundle + delta packs
│   ├── pmtiles/            # OSM Syria vector tile & Valhalla routing extraction scripts
│   └── hybrid_ranker/      # Arabic normalizer, dense embedder & cross-encoder reranker
├── training/
│   ├── cpt/                # Continued pre-training configs
│   ├── midtrain/           # Long-context RAG & tool schema mid-training
│   ├── posttrain/          # SFT + DPO/GRPO + verifiable reward scripts
│   └── export/             # Arabic imatrix GGUF (Q4_K_M/IQ4_XS), ExecuTorch/MLC mobile builds
├── audio/
│   ├── asr/                # Jais-ASR online + Whisper-Levantine offline + hotword biasing
│   ├── tts/                # Syrian VITS/Piper offline + expressive online TTS
│   └── ocr/                # Qari-OCR Arabic menu & receipt verification service
├── agents/
│   ├── mcp_server/         # Standardized MCP tools (search, stays, initiatives, complaints, geo)
│   ├── a2a_gateway/        # Agent Card + connectors (Ahleen, SyriaBooking, WhatsApp/Telegram)
│   └── complaints/         # Bilingual Labbaik (011137) packet builder & offline outbox
├── eval/
│   ├── syria_smoke_30.jsonl
│   ├── syria_tourism_500.jsonl
│   ├── dialect_retrieval_eval.jsonl
│   ├── audio_wer_eval/
│   └── run_full_eval.py
└── deploy/
    ├── Modelfile / presets # Ollama, LM Studio, llama.cpp, vLLM, Docker self-hosted stack
    └── mobile_sdk/         # Offline bundle spec + delta sync client
```

### Delivery Phases
1. **Phase 0 — Foundation, Schemas & Baseline Bake-Off (Weeks 1–2):**
   - Lock Apache 2.0 base models (`Jais-3-3.7B` vs. `Qwen3.5-4B` + mobile 2B candidate + `Jais-ASR`).
   - Build canonical `syria_entities.json` (14 governorates, UNESCO + Tentative, official *Labbaik*/emergency contacts), unified facility/initiative/complaint JSON schemas, and `Syria-Smoke-30` + baseline eval harness.
2. **Phase 1 — Offline-First Geo, Search & MCP Core (Weeks 3–5):**
   - Build the offline SQLite bundle (FTS5 Arabic analyzer + `sqlite-vec` + R-Tree spatial index) and PMTiles OSM Syria pack.
   - Implement the MCP server (`search_places`, `search_stays`, `find_initiatives`, `get_verified_contacts`, `draft_complaint`) and partner connector stubs (`Ahleen`, `SyriaBooking`, WhatsApp organizer bot).
3. **Phase 2 — Data Curation & Voice Stack (Weeks 5–8):**
   - Curate & audit the multi-dialect corpus, retrieval hard negatives, SFT/DPO tool-use & complaint datasets, and initial vetted POI + local initiatives directory.
   - Stand up modular Arabic/Syrian ASR (`Jais-ASR` + offline `Whisper-Levantine`), Arabic receipt/menu OCR (`Qari-OCR`), and record/train licensed offline Syrian TTS.
4. **Phase 3 — Full Model Training & Search Optimization (Weeks 9–12):**
   - Execute CPT → Mid-Training → Multi-Stage SFT → DPO/RLVR (geo-feasibility, zero-hallucination contacts, conciseness) + fine-tune Arabic tourism embeddings/reranker.
   - Distill & Arabic-imatrix quantize 4B edge and 2B mobile bundles.
5. **Phase 4 — Multi-Agent Integration, Field Testing & Release (Weeks 13–16):**
   - Wire WhatsApp/Telegram low-bandwidth bots, A2A gateway, offline outbox sync, and delta update pipeline.
   - Run full evaluation suite + field tests across Damascus, Aleppo, and the Syrian Coast (testing zero-signal offline mode, voice in noisy souqs, and receipt complaint packets) before v1.0 launch.
