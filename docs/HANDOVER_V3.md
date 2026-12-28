# Syria Tourism AI (`syria-tourism-model`) — Project Handover v3

- **Date:** `2026-12-27`
- **Repository:** `https://github.com/sameraljundi/syria-tourism-model` (`main`)
- **HEAD at Handover:** `9554cc2` (clean working tree)
- **Drive Consolidated Root:** `SAWWAH-Syria` (`https://drive.google.com/drive/folders/1N0iLFQhszvMHf5nwjMdAvM0mV1w9x7fO`)

---

## 1. Architecture North Star (LLM-Replaceable Compound AI)

> **Golden Rule:** *"Deterministic engines & typed contracts decide; the LLM is a swappable `NarrationPort`."*

Pipeline for every user turn (text or voice):
1. **`core/ingress/`** — Unicode NFKC, Arabic normalization, clipped voice-opener repair (`سن→أحسن`, `ضل→أفضل`, `بد→بدي`, `عط→عطيني`, `ين→وين`, `كي→كيف`), PII redaction (preserving official `011137`/`+963934137137`/`110`/`112`/`113`), language/6-dialect detection.
2. **`search_geo/arabic_normalizer.py`** — Diacritics/tatweel stripping, Alef/Ya unification, bidirectional `ة ↔ ه` matching, infixed-Alef dialect variants (`الباطرش ↔ البطرش`), Levantine proclitic stripping (`عالشام`, `عأرواد`, `باللاذقية`), and Arabizi (`2/3/5/6/7/8/9`) expansion.
3. **`core/nlu/`** — Deterministic `QueryFrame` separating hard spatial filters (`governorate_ids`, `neighborhoods`) from `subject_tokens`, distinguishing `CATEGORY_QUERY` vs `NAMED_ENTITY`, single-dish vs restaurant discovery, pluralistic faith, and medical emergency red-flag overrides (`110`).
4. **`core/retrieval/sqlite_retriever.py`** — Domain-routed multi-table retrieval + unified **`catalog_fts`** (`3,683` rows across 20+ tables), cross-table deduplication, `'كيف اروح'` access & transit directions, `crowd_overlays` timing hints, and strict allowlisted **`evidence_rankings`** picks.
5. **`core/crag_gate/gate.py`** — Hard firewall emitting `CORRECT`, `CATEGORY_DISTRICT_FALLBACK`, `UNKNOWN_NAMED_ENTITY`, `CLARIFICATION_NEEDED`, `SAFETY_OVERRIDE`, or `OUT_OF_SCOPE`.
6. **`core/context_compiler/compiler.py`** — Compiles one canonical `EvidencePack` (with cross-governorate `HOMONYM NOTICE` and **Zone 1–4** Quneitra/Suwayda/UXO/bridge-photo disclosures) shared identically by `0B` deterministic rendering and `llama-server` GGUF narration.
7. **`core/agent_loop.py`** — Bounded (`MAX_ITERATIONS=4`), read-only, server-policy-injected tool dispatcher (`search_catalog`, `get_rankings`, `get_crowd_timing`, `get_transit`, `plan_itinerary`), `MAX_TOOL_CHARS=1800`, self-correcting `"Error: ..."` string returns, and `tool_calls`-first loop order.

---

## 2. Live Offline Knowledge Pack (`syria_tourism_offline.sqlite`)

- **Size:** **`11.96 MB` uncompressed → `~1.9 MB` zstd** (`6.0×` compression)
- **Canonical Governorates:** `14/14` (`0` non-canonical IDs, `0` `"aleppian"`, `0` personal mobile PII, `0` raw HTML)
- **Table Row Counts:**

| Table | Rows | Notes |
| :--- | :-: | :--- |
| `catalog_index` / `catalog_fts` | **3,683** | Unified cross-table FTS5 index (excludes held social accounts & unverified clinics) |
| `syrian_lexicon` | **1,245** | Batch P5 (`Folder 44`): **`13,549`** dialect/STT/Arabizi/EN-FR-TR variants |
| `evidence_rankings` | **1,158** | Rankings V2.3 (`154` lists, Bayesian scores, strict `surface_policy` allowlist) |
| `syrian_street_slang` | **542** | Batch P6 (`Folder 45`): **`3,291`** variants (`register` + `generation_cohort`) |
| `social_directory_v4` | **463** | Demographic-tagged social accounts (holds & medical/children flags preserved) |
| `places` | **398** | Canonical landmarks, governorate hubs, UNESCO sites |
| `city_transit_routes` | **213** | Intra-city routes (`14/14` govs) |
| `dishes` | **186** | Regional & coastal dishes + Wasfatna MIT recipes |
| `stays_v2` | **177** | Stays with solar/cash/family tags (`14/14` govs) |
| `crowd_overlays` | **143** | Fri–Sat weekend + `sunday_liturgy` temporal crowd estimates |
| `nature_trails` / `activities` | **90 / 89** | Hiking, camping, running, night-nature (`14/14` govs) |
| `faith_sites` | **81** | Pluralistic: Islamic, Christian, Jewish, Druze/Other |
| `cultural_events` | **78** | Music, theater, festivals, opera |
| `inter_city_corridors` | **64** | Inter-city highways & Pullman corridors |
| `culinary_districts` / `evening_zones` | **62 / 52** | Dining corridors, specialty coffee, historic cafes |
| `archaeological_sites` / `souqs_and_khans` | **54 / 52** | Citadels, castles, tells, covered souqs & khans |
| `artisan_crafts` / `editorial_stories` | **42 / 42** | Living crafts & bilingual stories (`14/14` govs) |
| `pullman_terminals` / `museums` | **40 / 36** | Central garages & museums (`14/14` govs) |
| `medical_logistics` | **30** | Non-clinical logistics & thermal springs (clinics quarantined pending MoH sign-off) |
| `historic_hammams` | **24** | Urban historic bathhouses (Damascus 10, Aleppo 8, Homs 2, Latakia 2, Hama 1, Daraa 1) |
| `multi_day_itineraries` / `walking_tours` | **21 / 11** | Multi-day plans & parity walking/driving loops |
| `unesco_registry` / `governorates` / `governorate_icons` | **18 / 14 / 14** | Exact 6 inscribed + 12 tentative + 14 unique signature icons |

---

## 3. Running Stack & Key Endpoints

- **`syria-pwa`** (`http://localhost:8765`) — FastAPI + offline-first PWA, Piper Arabic TTS, multi-turn `context_governorate`, `debug: true` trace telemetry.
- **`llama-server`** (`http://localhost:8080`) — Gemma-3 4B GGUF `Q4_K_M` sidecar (`max_tokens=200`, `timeout=120s`, graceful fallback to `0B` deterministic RAG).
- **`exchange-gateway`** (`http://localhost:8770`) — MCP Streamable-HTTP (`/mcp`) + A2A JSON-RPC (`/a2a`) data exchange gateway.

### Quick Verification Commands
```bash
PYTHONPATH=. .venv/bin/pytest -q
.venv/bin/python -m eval.syria_bench.runner
.venv/bin/python -m eval.syria_bench.run_voice_recall
curl -s -X POST http://127.0.0.1:8765/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"الباطرش","dialect":"damascene","debug":true}'
```

---

## 4. Measured Benchmarks

- **`Syria-Bench v0`:** **`20/20`** (`pass@1 = 100%`, `pass^3 = 100%`)
- **`Voice-Recall Golden 100` (`eval/syria_bench/voice_recall_golden_100.jsonl`):**
  - **`Recall@1`:** `80.0% →` **`86.0%`**
  - **`Recall@3`:** `87.0% →` **`95.0%`** (`teh_marbuta_stt: 100%`, `dialect_and_homonyms: 100%`, `colloquial_head_nouns: 96%`, `clipped_asr_openers: 93.3%`, `arabizi: 85%`)
  - **`Recall@5`:** `88.0% →` **`96.0%`**
- **`Adversarial Prompts 100` (`eval/syria_bench/adversarial_prompts_v1.jsonl`):** **`mean = 0.9568`**, `81/100` perfect
- **`GEPA 0B Baseline` (`eval/syria_bench/gepa_baseline_report.json`):** `train = 0.9500`, `dev = 0.9692`, `test = 0.9500`

---

## 5. Non-Negotiable Safety & Governance Constraints

- Canonical spelling **`aleppine`** (never `aleppian`).
- Zero personal mobile PII (`+963 9...`, `09...`); only official shortcodes (`011137`, `+963934137137`, `110`, `112`, `113`).
- `link_only_no_rehost`, EXIF-free WebP `<= 40 KB`, HITL confirmation before *Labbaik* (`011137`) complaint submission.
- **Zone 4** (`Quneitra`, `As-Suwayda`) and `held_conflict` / `non_visitable` / `db_reference_only_never_top5` rankings are never surfaced as visitable Top-5 recommendations.
- **Medical clinics** remain quarantined until human MoH/Syndicate licensing sign-off (`90`-day hard TTL).
- Zero `mlx` imports inside `pytest`.

---

## 6. Recommended Next Steps

1. **Deduplicate `evidence_rankings` picks by `name_ar`** in `core/retrieval/sqlite_retriever.py` so top venues matching multiple sub-lists (`مطعم الصديق`, `كوخ الدجاج`) appear once.
2. **Promote verified Blueprint P5 POIs** (`data/content/places_blueprint_p5.yaml` — `مقهى الهافانا`, `مغاور إسكفتا`, `حران العواميد`, `سد خربقة`, `أرمناز`) once field-checked.
3. **Wire `core/agent_loop.py` optionally into `/api/chat`** for complex multi-step planning requests when online/Metal LLM latency allows (`1–3s` per step vs. CPU `~18s`).
4. **Human-driven production milestones:**
   - Consented Syrian voice recordings across 6 dialects (`SYRIAN_VOICE_COLLECTION_PROTOCOL.md`).
   - `50+` real redacted Syrian restaurant receipts for OCR benchmarking.
   - Public hosting deployment (`fly.toml` / Cloudflare Tunnel) with API auth + rate limiting.
