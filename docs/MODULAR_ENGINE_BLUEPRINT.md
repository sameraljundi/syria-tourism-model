# Syria Tourism AI — Model-Agnostic Modular Engine, Traveler Persona & Data Contract Blueprint (v3)

> **Architectural North Star:** *Build a high-precision, offline-first tourism intelligence system that delivers 85–90%+ accuracy, zero absurd hallucinations, and deep personalization **regardless of which LLM sits underneath** (0B deterministic, 4B GGUF edge, 12B local, or future fine-tuned `v10+`/cloud models).*
> **Core Rule:** **Deterministic engines & typed contracts decide; the LLM is a swappable `NarrationPort`.**

---

## 1. Why an LLM-Agnostic Compound Architecture?

Observed failure modes (such as querying `"سن مطاعم شاورما في حلب"` and receiving *"لا أملك معلومات مؤكدة عن مطعم اسمه «شاورما»"* accompanied by football stadium and palace pills) happen when a system relies on naive bag-of-words `OR` retrieval and passes unfiltered context directly to a small LLM.

Best practices from modern Arabic dialect RAG, Compound AI Systems, Corrective RAG (CRAG), and constraint-based travel recommenders solve this by inserting **five strict, testable, model-agnostic layers** *before* any LLM call and **one post-verifier** *after* it:

1. **Arabic Dialect & ASR Pre-Processing:** Arabic is morphologically rich and heavily cliticized; voice input frequently clips opening syllables (`أحسن → سن`). Normalization, proclitic stripping, phonetic hotword repair, and dialect-to-MSA dual representation must happen before retrieval.
2. **Typed Query Understanding (`Intent + Entity Type + Slots`):** Separate **Location Constraints** (`حلب` → `WHERE governorate_id = 'aleppo'`) from **Subject Tokens** (`مطاعم`, `شاورما`), and explicitly distinguish a **`CATEGORY_QUERY`** (`شاورما` = food type) from a **`NAMED_ENTITY`** (`مطعم القمر الأزرق` = specific venue name).
3. **Hybrid Retrieval with Reciprocal Rank Fusion (RRF):** Combine sparse **SQLite FTS5 BM25** (exact toponyms/dialect phrases) with lightweight offline CPU dense vectors (**`sqlite-vec` + INT8 ONNX `intfloat/multilingual-e5-small`**) and **R-Tree spatial proximity**, fused via RRF ($k = 60$) — never raw score addition across incompatible scales.
4. **Corrective RAG (CRAG) Evidence Gate:** Grade retrieved evidence as `CORRECT`, `AMBIGUOUS`, or `INSUFFICIENT` *before* generation. Never let a city-name boost leak a football stadium into a dining query; automatically step down from venue-level → culinary-district-level → honest live handoff (`syrian.zone/mishwar`).
5. **Multi-Faceted Traveler Persona & Constraint Solver:** Represent traveler preferences as a privacy-first, on-device multi-faceted vector (hard constraints prune; soft trait weights rank) wired into both retrieval and the TOPTW itinerary planner (`planner/`).

---

## 2. End-to-End 8-Module Architecture (Module by Module)

```mermaid
flowchart LR
    U["User Input (Voice / Text)"] --> M1["M1: core/ingress\nASR Repair + Arabic Norm + Guard"]
    M1 --> M2["M2: core/nlu\nIntent, Entity Type & Slot Frame"]
    M3[("M3: core/persona\nOn-Device Traveler Profile")] --> M2
    M2 --> M4["M4: core/retrieval\nMulti-Table Hybrid FTS5 + sqlite-vec + R-Tree"]
    M3 --> M4
    M4 --> M5["M5: core/crag_gate\nEvidence Grading + Freshness + Safety Policy"]
    M5 --> M6["M6: core/solvers\nTOPTW Planner / Commute / Receipt Auditor"]
    M5 --> M7["M7: core/context_compiler\nModel-Agnostic EvidencePack"]
    M6 --> M7
    M7 --> M8["M8: core/generation\nSwappable NarrationPort + Post-Verifier"]
    M8 --> OUT["Grounded Reply + Filtered Citations + Actions"]
```

### Module 1 — `core/ingress/` (Message Ingress, ASR Repair & Security Normalization)
- **Purpose:** Clean, repair, and sanitize raw user text/voice transcripts before any downstream logic sees them.
- **Responsibilities:**
  - Unicode NFKC normalization, tashkeel/tatweel stripping, Alef/Ya/Eastern-digit unification.
  - **Voice Mic Clipping Repair:** Fix common Web Speech / ASR clipped openers (`^سن\s+(مطاعم|فنادق|اماكن|شي)` → `أحسن \1`, `^ضل\s+` → `أفضل `, `^بد\s+` → `بدي `).
  - **Syrian Phonetic Gazetteer Correction:** Reuse `audio/gazetteer_hotwords.py` (`بصرة الشام → بصرى الشام`, `ارواد → أرواد`, `معلوله → معلولا`, `سرافيس / سرفيس`).
  - **Dialect & Language Detection:** Tag `damascene | aleppine | coastal | central | southern | eastern | msa | en | fr | tr` (canonical `"aleppine"`, never `"aleppian"`).
  - **Prompt-Injection & PII Guard:** Strip injected `<sources>`, `<system>`, HTML/script tags, and redact raw personal phone/card numbers from telemetry/logs.
- **Typed Output (`NormalizedTurn`):**
  ```python
  class NormalizedTurn(BaseModel):
      raw_text: str
      clean_text: str
      normalized_ar: str
      msa_query: str                 # Dialect-expanded MSA equivalent for retrieval
      language: Literal["ar", "en", "fr", "tr"]
      dialect: str                   # Canonical 6 clusters or msa/en
      asr_repairs: List[str] = []
      injection_detected: bool = False
      lat: Optional[float] = None
      lon: Optional[float] = None
  ```
- **Latency Budget:** `< 2 ms` pure CPU.

---

### Module 2 — `core/nlu/` (Intent Router, Entity-Type Classifier & Slot Extractor)
- **Purpose:** Parse `NormalizedTurn` + `TravelerProfile` into a deterministic, typed **`QueryFrame`** *before* querying SQLite or invoking any LLM.
- **Architecture Pattern (Cascade Router):**
  1. **Fast Deterministic Layer (`< 5 ms`, offline default):** Lexicon tries + regex/morphological rules + gazetteer entity linker covering all 14 governorates, neighborhoods, food/cuisine types, transit hubs, faith traditions, medical topics, and UNESCO sites.
  2. **Optional Semantic Tie-Breaker (`~15 ms` CPU ONNX):** Cosine similarity against canonical intent exemplars when the deterministic layer has low confidence (`< 0.65`).
  3. **Optional Future LLM Decomposer:** Strictly behind a Pydantic-validated `QueryDecomposerPort` for multi-hop composite queries (*"3 days coastal + mountain camping + seafood + budget stays"*), falling back cleanly to Layer 1 offline.
- **Critical Classification — `EntityResolutionType`:**
  - `CATEGORY_QUERY`: User asks for a class/cuisine/activity (`أحسن مطاعم شاورما في حلب`, `مقاهي قهوة مختصة بدمشق`, `فنادق رخيصة باللاذقية`). **Never treat category nouns (`شاورما`, `فلافل`, `سمك`, `قهوة مختصة`) as proper venue names.**
  - `NAMED_ENTITY`: User asks about a specific named place/venue (`الجامع الأموي`, `قلعة الحصن`, `مطعم القمر الأزرق`). Verified against the canonical registry.
  - `LOCATION_OVERVIEW`: Broad discovery (`شو في بحماة؟`, `أماكن عائلية بطرطوس`).
  - `ROUTE_OR_PLAN`: Commute or multi-day itinerary (`سرفيس من البرامكة للمزة`, `برنامج 3 أيام دمشق ومعلولا`).
  - `ACTION_OR_SAFETY`: Complaint, receipt audit, emergency hotline, or medical safety escalation.
- **Typed Output (`QueryFrame`):**
  ```python
  class QueryFrame(BaseModel):
      primary_intent: Literal[
          "dining_discovery", "specialty_coffee", "heritage_places",
          "religious_heritage", "stays", "city_commute", "intercity_transit",
          "trip_planning", "outdoor_activity", "nightlife_evening",
          "medical_wellness", "complaints_audit", "official_contacts",
          "general_syria", "out_of_scope",
      ]
      secondary_intents: List[str] = []
      entity_resolution_type: Literal[
          "CATEGORY_QUERY", "NAMED_ENTITY", "LOCATION_OVERVIEW",
          "ROUTE_OR_PLAN", "ACTION_OR_SAFETY",
      ]
      governorate_ids: List[str] = []       # Hard spatial filter (NOT a BM25 relevance crutch!)
      neighborhoods: List[str] = []
      subject_tokens: List[str] = []        # Non-location content tokens (e.g. ["مطاعم", "شاورما"])
      food_categories: List[str] = []       # e.g. ["shawarma", "grilled_meat"]
      named_entity_candidate: Optional[str] = None
      inferred_persona_deltas: Dict[str, Any] = {}  # Turn-level cues (e.g. "معي أطفال" -> family=True)
      hard_constraints: Dict[str, Any] = {}         # budget_max, solar_24h, smoke_free, faith, etc.
      missing_required_slots: List[str] = []        # Triggers concise clarification instead of guessing
      confidence: float
  ```

---

### Module 3 — `core/persona/` (Multi-Faceted Traveler Personality & Preference Engine)
- **Purpose:** Understand *who* the traveler is and adapt search ranking, dining/stay recommendations, walking tours, itinerary pacing, and etiquette notes — **without profiling PII or leaking sensitive traits off-device**.
- **Design Pattern (Explicit + Implicit Multi-Faceted Vector):**
  - Never box users into one rigid label ("Backpacker"). Represent every traveler as a **blend of hard constraints + continuous trait weights `[0.0 – 1.0]`** stored locally in PWA IndexedDB (`traveler_profile_v1`), updated explicitly via UI chips and implicitly from session utterances (with decay).
- **Complete Facet Taxonomy (Aligned with & Extending `data/registry/interest_modes_taxonomy_v1.json`):**

| Dimension | Canonical Keys / Values | Hard Filter or Soft Weight? | Retrieval & Planner Effect |
| :--- | :--- | :--- | :--- |
| **1. Budget Tier** | `shoestring` \| `budget` \| `mid_range` \| `boutique_luxury` + `cash_on_arrival_only` | **Hard cap** on stays/dining; soft boost on free heritage/public transit | Filters stays & dining zones; surfaces public *servis* microbuses vs. private taxis |
| **2. Party & Accessibility** | `solo` \| `couple` \| `family_kids` \| `seniors_accessible` \| `friends_group` + `smoke_free_required` | **Hard filter** for `family_kids` / `smoke_free` / `accessible` | Excludes heavy-shisha indoor venues & steep trails when family/accessibility active; prefers spacious courtyards/parks |
| **3. Environment / Geography** | `cities_urban`, `countryside_villages`, `coastal_islands`, `mountains_highlands`, `desert_badia` | **Soft vector `[0..1]`** (or hard when requested) | Balances itineraries across Old Cities, Qalamoun/Wadi al-Nasara villages, Latakia/Tartus/Arwad coast, Slenfeh/Kassab/Bloudan mountains |
| **4. Culinary & Coffee** | `street_food_shawarma`, `traditional_regional_cuisine`, `specialty_coffee_roasteries`, `traditional_cafes_hakawati`, `regional_sweets`, `vegetarian_friendly`, `halal_strict` | Dietary = **Hard**; style = **Soft `[0..1]`** | Routes coffee lovers to specialty roastery corridors & beans; foodies to Aleppine/Damascene/Hamawi culinary districts |
| **5. Culture & Living Heritage** | `archaeology_unesco`, `artisan_crafts_souqs`, `architecture_photography`, `music_arts_literature` | **Soft `[0..1]`** | Boosts UNESCO sites, souqs, workshops, museums, and photo walks |
| **6. Faith & Religious Heritage** *(Opt-in, On-Device Only)* | `islamic_heritage` (mosques, Sufi takiyas, shrines), `christian_heritage` (Aramaic Maaloula, Saidnaya, Straight Street, Wadi al-Nasara, Dead Cities), `jewish_heritage` (historic Damascus/Jobar/Aleppo synagogues & quarters with verified access/conservation status), `other_pluralistic_heritage` (Druze/Muwahhidun maqamat in Jabal al-Arab/As-Suwayda, Syriac/Assyrian/Armenian/Yazidi heritage) | **Opt-in Soft `[0..1]`** (or hard when asked) | Surfaces relevant religious landmarks, pilgrimage etiquette, dress codes, prayer/service windows, and accurate conservation/access status |
| **7. Nature & Adventure** | `hiking_trails`, `camping_stargazing`, `horseback_riding`, `rivers_waterfalls_wildlife`, `eco_volunteering` | **Soft `[0..1]`** + `difficulty_max` (**Hard**) | Prioritizes vetted local initiatives (`initiatives`), trail loops, guide-required advisories, and seasonal gear notes |
| **8. Time-of-Day & Nightlife** | `early_bird`, `daytime`, `sunset_evening`, `night_social` | **Soft `[0..1]`** + time-window feasibility | Schedules corniches, rooftop/courtyard cafes, hakawati nights, and late-night souq sweets in evening slots with safe-return transit notes |
| **9. Medical & Wellness** *(Opt-in, On-Device Only)* | `thermal_wellness`, `dental_logistics`, `ophthalmology_logistics`, `general_medical_logistics` | **Hard Safety Gate** | Restricts output strictly to logistical guidance + manually license-verified providers; enforces non-clinical disclaimers |
| **10. Pace & Dialect** | `pace`: `relaxed \| balanced \| packed`; `dialect`: 6 Syrian clusters + `msa`/`en`/`fr`/`tr` | **Hard** on planner daily dwell/drive caps | Controls max stops/day, daily drive minutes, and response voice/dialect |

> **Privacy Boundary:** Religious, family, and medical persona fields remain **strictly local (IndexedDB / session memory)**. They are never logged centrally, never sent to third-party analytics, and can be cleared with one click.

---

### Module 4 — `core/retrieval/` (Domain-Routed Hybrid Search Engine)
- **Purpose:** Execute targeted, domain-isolated retrieval across **all** SQLite tables instead of dumping everything through `places`.
- **Intent-to-Table Routing Map:**
  - `dining_discovery` / `specialty_coffee` → `culinary_districts` + `dishes` + `food_venues` (only `category LIKE '%food%' OR '%coffee%' OR '%sweet%'`)
  - `stays` → `stays_guide`
  - `city_commute` → `city_transit_routes` + `transit_stops` + `transit_and_crossings`
  - `intercity_transit` → `travel_corridors` + `entry_airports_borders` + `transit_and_crossings`
  - `outdoor_activity` → `initiatives` + `places` (filtered to `nature*`, `hiking`, `camping`, `coastal`, `mountain`)
  - `religious_heritage` → `places` (filtered by `faith_tradition` tag + etiquette metadata)
  - `medical_wellness` → `medical_wellness_directory` (strictly `verification_status == 'license_verified'` + `expires_at >= today`) + logistical guides
  - `complaints_audit` / `official_contacts` → `verified_contacts` + `official_accounts`
- **3-Branch Hybrid Retrieval + RRF:**
  1. **Lexical Branch (FTS5 BM25):** Runs over `QueryFrame.subject_tokens` + `msa_query` with **`WHERE governorate_id IN (...)`** applied as an SQL filter (so city name alone cannot score a stadium!).
  2. **Semantic Branch (`sqlite-vec` INT8 ONNX — optional CPU accelerator):** `intfloat/multilingual-e5-small` (`384`-dim, `query: ` / `passage: ` prefixes, `~120 MB` ONNX INT8 model; `~1.6 MB` quantized vectors for 4,000 records inside SQLite). Bridges dialectal intent (*"بدي قعدة رايقة عالبحر"* ↔ *"شاطئ هادئ / كورنيش طرطوس"*).
  3. **Spatial Branch (R-Tree + Haversine):** Active when GPS `(lat, lon)` or a named neighborhood anchor is present.
  4. **Reciprocal Rank Fusion (RRF) + Persona Rerank:**
     $$\text{RRF}(d) = \frac{1}{60 + r_{\text{fts}}(d)} + \frac{1}{60 + r_{\text{vec}}(d)} + \frac{1}{60 + r_{\text{geo}}(d)}$$
     $$\text{Final}(d) = 0.65 \cdot \widetilde{\text{RRF}}(d) + 0.25 \cdot \text{PersonaMatch}(\mathbf{p}_{\text{user}}, \mathbf{f}_d) - \text{StalePenalty}(d)$$

---

### Module 5 — `core/crag_gate/` (Corrective RAG Evidence Gate & Policy Guard)
- **Purpose:** Act as the hard quality firewall between retrieval and generation (prevents every "naive RAG" failure).
- **Deterministic Grading Rules:**
  1. **Subject-Match Gate:** If `QueryFrame.subject_tokens` is non-empty, every candidate must either match `≥ 1` subject token/category/tag OR exceed dense cosine threshold `τ_sem` (`0.78`). Candidates matching *only* `governorate_id` are dropped immediately.
  2. **CRAG Verdict & Fallback Ladder:**
     - `CORRECT`: High-confidence domain matches exist → proceed with verified records.
     - `CATEGORY_DISTRICT_FALLBACK`: User asked a `CATEGORY_QUERY` (e.g., `مطاعم شاورما في حلب`, `مقاهي مختصة بحماة`) and exact commercial venue rankings are absent → automatically serve **`culinary_districts`** for that governorate + matching **`dishes`** + honest disclosure (*"no live Top-5 ranking stored offline"*) + **`syrian.zone/mishwar`** handoff + **`forbid_named_venue_refusal = True`**.
     - `UNKNOWN_NAMED_ENTITY`: User asked about a `NAMED_ENTITY` absent from all canonical registries (e.g., `قصر الزمرد الفينيقي`) → emit clean abstention with **zero unrelated source pills**.
     - `CLARIFICATION_NEEDED`: Missing mandatory slot (e.g., commute query without city/origin) → ask 1 short dialect-matched question.
  3. **Freshness & Expiry Policy:** Records past `expires_at` are marked `EXPIRED`:
     - Volatile tourism fields (`opening_hours`, fares, border rules) → attach explicit `needs_field_check` staleness banner.
     - **Medical clinics (`medical_wellness`)** → **hard-suppressed on expiry** (never shown once past 90-day verification TTL).
  4. **Medical & Safety Override:** If symptoms/urgent medical distress appear (`ألم صدر`, `نزيف`, `إسعاف`, `حالة طارئة`), immediately bypass normal RAG and emit the emergency override (`110` Ambulance / `112` Police + advise immediate local hospital care).

---

### Module 6 — `core/solvers/` (Deterministic Domain Engines)
- **Journey & Trip Planner (`planner/`):** Evolves from simple greedy selection into a **Persona-Weighted Constraint Solver (TOPTW)** respecting:
  - *Hard constraints:* `days`, daily drive-time cap, opening/Friday-prayer windows, budget cap, `require_solar_24h`, `family_kids` / `accessible`, seasonal snow/heat advisories.
  - *Soft objectives:* maximize $\sum U(\text{Persona}, \text{POI}_i)$ across geographic settings, culinary stops (breakfast/lunch/coffee/dinner districts), religious/cultural stops, and evening/night culture while minimizing geographic backtracking.
- **Commute & Transit Router (`commute/`):** Matches origin/destination hubs across `city_transit_routes` (138+ intra-city *servis* lines) and `travel_corridors` (inter-city Pullman + driving times via swappable `RoutingPort` → future offline OSRM/Valhalla).
- **Receipt Auditor & Labbaik Outbox (`audio/receipt_ocr.py`, `agents/complaints/`):** Deterministic 3-way bill audit + HITL store-and-forward complaint packets (`011137`).

---

### Module 7 — `core/context_compiler/` (Model-Agnostic `EvidencePack`)
- **Purpose:** Single source of truth consumed by **both** the deterministic zero-LLM renderer and **any** LLM adapter.
- **Contract (`EvidencePack`):**
  ```python
  class EvidencePack(BaseModel):
      query_frame: QueryFrame
      crag_verdict: Literal["CORRECT", "CATEGORY_DISTRICT_FALLBACK", "UNKNOWN_NAMED_ENTITY", "CLARIFICATION_NEEDED", "SAFETY_OVERRIDE", "OUT_OF_SCOPE"]
      verified_records: List[Dict[str, Any]]
      filtered_ui_sources: List[Dict[str, Any]]   # ONLY items that passed CRAG gate!
      policy_directives: List[str]               # e.g. ["Treat 'شاورما' as a dish category, NOT a restaurant name"]
      disclosures: List[str]                     # e.g. ["No live restaurant ranking offline; link syrian.zone/mishwar"]
      freshness_warnings: List[str]
      live_handoff_links: List[Dict[str, str]]   # Verified URLs only
      dialect: str
  ```

---

### Module 8 — `core/generation/` (Swappable `NarrationPort` + Post-Generation Verifier)
- **Swappable LLM Adapters (`NarrationPort` Protocol):**
  - `DeterministicNarrationAdapter` (0B CPU / offline browser fallback — reads `EvidencePack` directly).
  - `LlamaServerAdapter` (cross-platform GGUF via `/v1/chat/completions`).
  - `MLXLocalAdapter` (Apple Silicon Gemma-3 4B / 12B).
  - `OpenAICompatibleAdapter` (future fine-tuned `v10+`, vLLM, Ollama, or cloud hybrid).
- **Post-Generation Verifier (Deterministic Output Firewall — runs on EVERY LLM output):**
  1. Strip raw `<sources>`, `[1]`, or leaked internal English instructions.
  2. **Category-Refusal Catch:** If `crag_verdict == CATEGORY_DISTRICT_FALLBACK` and the LLM outputs `"مطعم اسمه «...»"` or `"فندق اسمه «...»"` wrapping a known category/food noun, **reject LLM text and emit the clean deterministic `EvidencePack` answer**.
  3. **Number & URL Integrity Check:** Flag/block any ungrounded personal mobile number (`+963 9...` / `09...`) or hallucinated URL absent from `EvidencePack`; verify emergency codes (`112/110/113/115/011137`).
  4. **Medical Disclaimer Enforcement:** If `primary_intent == medical_wellness`, ensure the Arabic/English non-clinical logistical disclaimer is always present.
  5. **UI Citation Sync:** Return `EvidencePack.filtered_ui_sources` — never raw unfiltered `places` search hits.

---

## 3. Master Data Specification & Curation Contract (All 11 Tourism Verticals)

Share this section directly with **curation teams and curation agents**. Every record enters via the **4-Stage Gate (`Curate → Validate → Accept → Use`)**, uses canonical `"aleppine"` (never `"aleppian"`), contains **zero personal mobile PII**, strips image EXIF, and attributes open sources (`syrian.zone`, `Wasfatna MIT`, `SyOfficial MIT`, `OSM ODbL`, `Pleiades CC-BY 3.0`, `Wikivoyage CC-BY-SA`).

### 3.1 Vertical-by-Vertical Data Types, Sizes, Formats & Governance

| # | Vertical | Current Repo | Target v2 (MVP-Pro) | Target v3 (National) | Authoring → Runtime Format | Offline Size Budget (SQLite / `zstd`) | Required Core & Persona Fields | Trust Tier & Freshness TTL |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **Places, Heritage, Cultural & Faith Sites** *(Islamic, Christian, Jewish, Druze/Syriac/Other)* | 398 POIs (5 rich YAML) | **500–650** POIs (60+ rich editorial) | **1,500–2,500** POIs across all 14 govs | `YAML` (`RichPlaceContent`) → SQLite `places` + `FTS5` + `R-Tree` + `vec0` | `2.5 MB` / **`550 KB`** (media: WebP `≤40 KB`/img, EXIF-free) | `id`, `name_ar/en`, `governorate`, `lat/lon`, `setting_type`, `mode_ids[]`, `faith_tradition` (`none\|islamic\|christian\|jewish\|druze_other`), `unesco_status`, `dwell_min`, `budget_tier`, `family_friendly`, `accessible`, `etiquette_ar/en`, `opening_hours` (TTL), `stories{msa,en,6_dialects}` | `T1/T2` history (`365d`); `opening_hours` & conservation/access status = `T3` (`90d` / `needs_field_check`) |
| **2** | **Food, Culinary Districts, Street Food & Specialty Coffee** | 122 dishes, 12 food POIs, **0** districts | **50–70** Culinary Districts + **200** Dishes + **80** Iconic/Coffee Venues | **120+** Districts + **300+** Dishes + **250+** Verified Venues | `YAML` (`CulinaryDistrict`, `Dish`, `FoodVenue`) → SQLite + `FTS5` + `vec0` | `700 KB` / **`160 KB`** | **District:** `governorate`, `neighborhood_ar/en`, `lat/lon`, `specialties[]` (`shawarma`, `falafel`, `kibbeh`, `specialty_coffee`, `sweets`), `vibe` (`street_food\|heritage_courtyard\|modern_cafe`), `budget_tier`, `smoke_free_options`, `peak_hours`, `live_directory_url` (`syrian.zone/mishwar`). **Dish:** `dialect_aliases[]`, `vegetarian_friendly`, `region_cluster`. | Districts & Dishes = `T2` (`365d`); Venue hours/prices/Wi-Fi = `T3` (`60–90d`). **Never invent live Top-5 rankings.** |
| **3** | **Hotels, Beit Arabi, Guesthouses & Rural Stays** | 33 stays | **120–200** stays (all 14 govs) | **400–600** stays | `YAML/JSON` → SQLite `stays_guide` + `R-Tree` | `400 KB` / **`90 KB`** | `stay_type` (`beit_arabi_boutique\|city_hotel\|mountain_guesthouse\|coastal_chalet\|rural_farm\|eco_camp`), `budget_tier`, `power_24h_solar`, `hot_water_24h`, `pay_on_arrival_cash`, `car_alley_access`, `family_suitable`, `quiet_vs_night`, `booking_platform` (`Ahleen`/`SyriaBooking`/partner), `booking_url` | `T2/T3` (`60–90d`). **No fabricated live nightly USD/SYP prices.** |
| **4** | **Intra-City Commute (`سرافيس`, Buses, Taxis)** | 138 routes (14 cities) | **200–300** routes + **600+** named stops/hubs | **400+** routes (GTFS-lite) | `JSON` (GTFS-lite: routes + stops + hubs) → SQLite `city_transit_routes` + `transit_stops` | `500 KB` / **`110 KB`** | `city_id`, `route_name_ar/en`, `origin_hub_ar`, `dest_hub_ar`, `major_stops_ar[]`, `dialect_aliases[]`, `transport_mode` (`microbus\|public_bus\|ride_hail_zone`), `operating_window`, `source_attribution` (`syrian.zone`) | Topology = `T2` (`180d`); Fares = `T3` (`30d` / `needs_field_check`) |
| **5** | **Inter-City Corridors, Borders, Airports & Seasons** | 20 corridors, 27 crossings, 26 festivals | **60** corridors + seasonal weather/holiday matrix | **100+** corridors + **OSRM/Valhalla Syria road graph** | `JSON` → SQLite `travel_corridors`, `entry_points`, `seasonal_calendar` (+ optional road tiles) | `200 KB` / **`50 KB`** *(optional road graph: `25–45 MB`)* | `origin_id`, `dest_id`, `distance_km`, `drive_min_typical`, `pullman_terminal_ar`, `road_seasonality` (`winter_snow_risk`, `desert_heat_risk`), `checkpoint_or_guide_note`, `ramadan_eid_impact` | Corridors = `T2` (`180d`); Borders/Airports/Visas = **`T3` (`24h–7d`, live-verify mandatory)** |
| **6** | **Journeys, Walking Tours & Day Skeletons** | 9 walking tours | **25–35** tours (all 6 dialect clusters + evening/food/faith loops) | **60+** tours + **30+** multi-day persona skeletons | `YAML` (`WalkingTour`) → SQLite + GPX/GeoJSON/ICS exporters | `350 KB` / **`80 KB`** *(optional Opus `.ogg` audio: `1–2 MB`/gov)* | `tour_theme` (`heritage\|food_crawl\|specialty_coffee\|faith\|nature\|evening`), `persona_tags[]`, `duration_min`, `distance_km`, `difficulty`, `best_time_of_day`, `stops[{lat,lon,dwell_min,audio_script_ar/en}]` | `T2` (`180–365d`) |
| **7** | **Nature, Countryside, Coast, Mountains, Hiking & Camping** | 29 initiatives | **80–120** trails, nature sites & vetted local clubs | **200+** trails + GPX polylines | `YAML` + optional `GPX/GeoJSON` → SQLite `initiatives` + `trails` | `450 KB` / **`100 KB`** | `setting` (`countryside\|coastal\|mountain\|river_waterfall\|desert`), `activity_type` (`hiking\|camping\|horseback\|stargazing\|eco_volunteer`), `distance_km`, `elevation_m`, `difficulty`, `water_source`, `cell_signal`, `guide_required`, `season_months[]`, `safety_uxo_border_advisory`, `leave_no_trace_ar/en` | `T2` (`180d`); Safety/access advisories = `T3` (`60d`) |
| **8** | **Nightlife, Evening Promenades & Social Culture** | 0 structured records | **50–80** evening zones, corniches & heritage cafes | **150+** venues/zones | `YAML` → SQLite `evening_culture` (or `places` subtype) | `200 KB` / **`50 KB`** | `vibe` (`quiet_courtyard\|corniche_walk\|hakawati_traditional\|lively_social\|family_park`), `smoke_free_family_section` (bool), `time_window` (`18:00–01:00`), `safe_return_transit_note`, `budget_tier` | `T3` (`90d` / `needs_field_check`) |
| **9** | **Medical & Wellness Tourism** *(High-Risk Safety Gate)* | 0 records (mode defined) | **15** logistical playbooks + **10–20** thermal wellness sites + **verified-only** clinics | **50+** license-verified clinics/hospitals (manual credentialing only) | `YAML` (`ThermalWellness`, `MedicalLogisticsGuide`, `VerifiedMedicalFacility`) → SQLite | `250 KB` / **`60 KB`** | **Logistics:** `specialty` (`dental\|ophthalmology\|general_checkup\|thermal`), `typical_stay_days`, `recovery_tips_ar/en`, `document_checklist[]`, `disclaimer_required: true`. **Facility (HARD GATE):** `licensing_authority` (`MoH`/`Medical Syndicate`), `license_id`, `verified_by_human`, `verified_at`, `expires_at` (**90d hard auto-hide**), `languages[]`, `emergency_110_note`. | Thermal = `T2` (`180d`); Clinical Facilities = **`T1_LICENSING_VERIFIED` (`90d` strict expiry; auto-hidden when expired; ZERO scraped clinics!)** |
| **10** | **Official Contacts, Emergency & Ecosystem Creators** | 7 T1 contacts, 264 SyOfficial, 291 social v3 | Maintain **14/14** gov directorates + verified food/travel creators | Quarterly refresh via MCP staging inbox | `JSON` → SQLite `verified_contacts`, `official_accounts`, `social_directory` | `600 KB` / **`150 KB`** | `short_code`, `whatsapp`, `email`, `portal_url`, `interest_layer`, `region_cluster`, `verdict` (4-state), `link_only_no_rehost: true` | `T1` contacts (`180d`); Social links (`180d`, `link_only_no_rehost`) |
| **11** | **Offline Vector Embeddings (`sqlite-vec`) & Map Tiles** | `syria.pmtiles` (`44 MB`), 0 embeddings | `384`-dim **INT8** `multilingual-e5-small` vectors for all ~1,200 docs | `384`-dim INT8 vectors for ~4,000 docs | Precomputed `vec0` table inside SQLite + optional local ONNX INT8 model (`~120 MB`) | Vectors: `1.0–1.8 MB` / **`800 KB`**; Map: `44 MB` (optional) | `doc_type`, `doc_id`, `governorate_id`, `mode_ids`, `embedding int8[384]` | Rebuilt deterministically on every offline pack build |

### 3.2 Total Offline Storage Budget (Syria Low-Bandwidth Reality)

| Bundle Tier | Contents | Compressed Size | Download Profile |
| :--- | :--- | :---: | :--- |
| **Core Pack (Required)** | Full SQLite (`places`, `culinary_districts`, `dishes`, `stays`, `city_transit`, `corridors`, `initiatives`, `medical_logistics`, `contacts`, `FTS5`, `R-Tree`) | **`~1.5 – 2.5 MB`** (`.sqlite.zst`) | Downloads in seconds even on 3G / flaky mobile data |
| **Semantic Add-On (Optional Server/Desktop)** | `sqlite-vec` INT8 index + `multilingual-e5-small` INT8 ONNX | **`~120 MB`** | One-time Docker / desktop install; PWA works without it |
| **Offline Vector Map (Optional)** | `syria.pmtiles` nationwide street/terrain vector tiles | **`~44 MB`** | Already bundled; cached on demand |
| **Regional Media & Audio (Per Governorate)** | EXIF-free WebP thumbnails (`≤40 KB` each) + `16 kbps` Opus `.ogg` tour clips (`<50 KB` each) | **`~2 – 5 MB` / gov** | Lazy-downloaded only for governorates the user visits |

---

## 4. Concrete JSON/YAML Schemas to Hand to Data Curation Agents

### 4.1 Culinary District Schema (`data/content/culinary_districts_v1.yaml`)
```yaml
id: aleppo_aziziyah_mokambo_dining
name_ar: "العزيزية والموكامبو (شارع الإكسبريس)"
name_en: "Al-Aziziyah & Al-Mokambo (Express Street)"
governorate: Aleppo
region_cluster: aleppine
lat: 36.2089
lon: 37.1486
specialties: ["shawarma", "grilled_meat", "sandwiches", "specialty_coffee", "sweets"]
vibe: ["lively_street_food", "modern_cafes", "evening_social"]
budget_tier: ["budget", "mid_range"]
family_friendly: true
smoke_free_options: true
best_time_of_day: ["afternoon", "evening", "night"]
summary_ar: "من أشهر مناطق المطاعم السريعة والشاورما والمقاهي الحديثة في حلب؛ تمتد فيها محلات الشاورما الحلبية والساندويش والعصائر وجلسات المساء."
summary_en: "Aleppo's liveliest contemporary dining and street-food corridor, well known for Aleppine shawarma, grills, juice bars, and evening cafes."
local_food_tips_ar: "الشاورما الحلبية تُقدَّم غالباً مع دبس الفليفلة الحلبي أو الثومية وخبز الصاج/التنور؛ تأكد من قائمة الأسعار قبل الطلب، وعند أي مخالفة تواصل مع لبيك 011137."
live_directory_url: "https://syrian.zone/mishwar"
trust_tier: verified_t2
verification_status: source_verified
verified_at: "2026-12-25"
expires_at: "2027-12-25"
source_urls: ["https://syrian.zone/mishwar"]
```

### 4.2 Medical & Wellness Safety Schema (`data/content/medical_wellness_v1.yaml`)
```yaml
record_type: medical_facility # or: medical_logistics_guide | thermal_wellness
id: example_verified_dental_damascus
name_ar: "..."
name_en: "..."
governorate: Damascus
specialty: dental # dental | ophthalmology | general_checkup | dermatology | thermal_wellness
licensing_authority: "Syrian Ministry of Health / Damascus Dental Syndicate"
license_id: "REQUIRED_NON_EMPTY_FOR_FACILITIES"
verification_status: needs_licensing_verification # Only 'license_verified' enters active runtime!
verified_by_human: false
verified_at: null
expires_at: null # Hard max 90 days from verified_at; auto-hidden when expired
languages_spoken: ["ar", "en"]
disclaimer_required: true
recovery_logistics_ar: "يُفضّل التخطيط لمدة إقامة كافية للمتابعة بعد الإجراء والاحتفاظ بجميع التقارير الطبية والوصفات الأصلية."
source_urls: ["https://..."]
```

---

## 5. Module-by-Module Implementation Sequence (Test-Driven)

Each module is built, unit-tested, and verified independently before moving to the next:

| Sprint | Module(s) | Exact Deliverables | Verification Gate |
| :---: | :--- | :--- | :--- |
| **M1** | `core/ingress/` + `core/nlu/` | `NormalizedTurn`, `QueryFrame`, clipped-opener repair (`سن → أحسن`), `CATEGORY_QUERY` vs `NAMED_ENTITY`, location-vs-subject split, Arabic dialect & faith/food/commute slot extractors + PWA mic `onstart` fix | `pytest tests/test_module_ingress_nlu.py` (`>= 40` Arabic dialect, clipped ASR, dining, faith, medical, commute test cases) |
| **M2** | `core/persona/` + Taxonomy `v2` | `TravelerProfile` Pydantic model covering all 10 dimensions (including Muslim/Christian/Jewish/Other heritage, budget, coffee, family, countryside/coast/mountains, hiking/camping, night, medical-wellness) + `interest_modes_taxonomy_v2.json` + local IndexedDB profile UI in PWA | `pytest tests/test_module_persona.py` (privacy invariants, hard vs. soft scoring, implicit turn updates) |
| **M3** | `core/retrieval/` + `core/crag_gate/` + `core/context_compiler/` | Multi-table SQLite retriever (`places`, `culinary_districts`, `dishes`, `stays_guide`, `city_transit_routes`, `initiatives`, `verified_contacts`, `official_accounts`), Subject-Match Gate, CRAG fallback ladder, `EvidencePack`, + optional `sqlite-vec` INT8 RRF adapter | `pytest tests/test_module_retrieval_crag.py` (`0%` football stadiums on food queries; `المسجد الاموي` = #1; `شاورما في حلب` → `CATEGORY_DISTRICT_FALLBACK`) |
| **M4** | `core/generation/` + `web/chat_service.py` | Swappable `NarrationPort` (`Deterministic`, `LlamaServer`, `MLX`, `OpenAICompatible`) + Post-Generation Verifier catching `"مطعم اسمه «شاورما»"`, ungrounded phones, and missing medical disclaimers | `pytest tests/test_module_generation.py` (same `EvidencePack` parity between 0B deterministic & live LLM) |
| **M5** | `content/schema.py` + `content/validate.py` + Seed Packs | Pydantic schemas + CI validators for `CulinaryDistrict`, `MedicalWellnessRecord` (90-day hard TTL), `EveningCulture`, `faith_tradition`; ship initial 14-governorate `culinary_districts_v1.yaml` + `medical_logistics_v1.yaml` and rebuild offline pack | `content.validate` + `verify_all.sh` green; commit & sync repo |
| **M6** | `planner/` + `eval/pipeline_eval.py` | Wire `TravelerProfile` into TOPTW constraint planner + model-agnostic end-to-end eval harness measuring NLU F1, Retrieval Recall@5, CRAG FP-rate, Persona Alignment, and Safety (`0B`, `4B`, `12B`, future `v10+`) | Eval scorecard baseline saved before next model training (`v10`) |

---

## 6. How This Accelerates Future Model Training (`v10+`)

Once Modules **M1–M6** are live:
- Every LLM you train or swap later (`Gemma-3`, `Qwen3`, `Llama`, or cloud) no longer has to memorize 2,000 POIs, do FTS5 filtering, calculate driving times, or guess whether `شاورما` is a venue name.
- Future **SFT + DPO/GRPO** (`docs/TRAINING_STRATEGY.md`) focuses 100% on high-leverage capabilities: **natural Syrian dialect fluency across all 6 clusters**, **faithful narration of `EvidencePack` without citation leaks**, **multi-turn clarification & tool calls**, and **graceful refusal of unknown named entities vs. helpful category discovery**.
