# Syria Tourism AI — Arabic-First & Syrian Dialect Specialized Model

An open, offline-first, Arabic-first (Modern Standard Arabic + all **6 Syrian Levantine dialects**) and multilingual (English, French, Turkish) specialized tourism AI model and platform architecture for Syria's **14 governorates**.

Trained 100% locally on Apple Silicon (M2 Max, 32 GB) using an exact chunked-VJP MLX LoRA pipeline with strict zero-leakage evaluation across **360 held-out benchmarks** (`Syria-Core-Eval` + `ArabicMMLU` + `AlGhafa Native`) and a mandatory **100% raw-prose cleanliness gate**.

---

## Key Results

| Model | Mode | Syria-Core (120) | MSA Geo | Levantine | Traps & Abstention | RAG / Injection | Multilingual | Format (MCQ/JSON) | Clean Prose | Loops | ArabicMMLU | AlGhafa |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `Qwen3-4B-Instruct-2507` | neutral | 34.17% | 8.0% | 26.7% | 40.0% | 86.7% | 26.7% | 40.0% | 96.7% | 3 | 60.00% | 68.33% |
| `Command R7B Arabic` (7B) | neutral | 35.83% | 44.0% | 30.0% | 20.0% | 66.7% | 6.7% | 70.0% | 100.0% | 1 | 54.17% | 74.17% |
| `Qwen2.5-7B-Instruct` (7B) | neutral | 36.67% | 16.0% | 23.3% | 28.0% | 80.0% | 53.3% | 60.0% | 90.0% | 1 | 59.17% | 75.00% |
| `Qwen2.5-14B-Instruct` (14B) | neutral | 44.17% | 28.0% | 30.0% | 44.0% | 73.3% | 46.7% | 80.0% | 86.7% | 0 | 61.67% | 84.17% |
| `Gemma-3-12B-IT-QAT` (Base) | neutral | 45.00% | 40.0% | 60.0% | 24.0% | 73.3% | 20.0% | 60.0% | 97.5% | 0 | 64.17% | 78.33% |
| `Qwen2.5-7B-Instruct` (Base) | deployed | 52.50% | 56.0% | 60.0% | 40.0% | 53.3% | 33.3% | 80.0% | 87.5% | 1 | — | — |
| `Command R7B Arabic` (Base) | deployed | 64.17% | 72.0% | 76.7% | 44.0% | 66.7% | 40.0% | 90.0% | 99.2% | 0 | 56.67% | — |
| `Gemma-3-12B-IT-QAT` (Base) | deployed | 66.67% | 72.0% | 90.0% | 52.0% | 53.3% | 40.0% | 80.0% | 93.3% | 0 | — | — |
| `Syria-Tourism-4B-Gemma3` (`v9`, mobile) | deployed | 67.50% | 64.0% | 73.3% | 64.0% | 73.3% | 46.7% | 90.0% | **100.0%** | 1 | 55.83% | 59.17% |
| `Syria-Tourism-4B-Gemma3` (`v9` + Offline RAG) | rag | **80.83%** | **84.0%** | **76.7%** | **92.0%** | 73.3% | 66.7% | 90.0% | **99.2%*** | **0** | — | — |
| `Syria-Tourism-4B` (8-bit, Apache 2.0) | deployed | 83.33% | 72.0% | 76.7% | 92.0% | 93.3% | 93.3% | 80.0% | 94.2% | 0 | 66.67% | 74.17% |
| **`Syria-Tourism-12B-Gemma3` (Ours)** | **neutral** | **67.50%** | 56.0% | 60.0% | 72.0% | **86.7%** | 66.7% | 80.0% | **100.0%** | **0** | **69.17%** | 73.33% |
| **`Syria-Tourism-12B-Gemma3` (Ours)** | **deployed** | **88.33%** | **88.0%** | **80.0%** | **100.0%** | **86.7%** | **80.0%** | **100.0%** | **100.0%** | **0** | 63.33% | **76.67%** |
| **`Syria-Tourism-12B-Gemma3` (+ Offline RAG)** | **rag** | **90.83%** | **92.0%** | **100.0%** | **84.0%†** | **86.7%** | **80.0%** | **100.0%** | **98.3%*** | **0** | — | — |

*\*Only regex audit flags are benign real verified URLs (`137@mots.gov.sy،`, `ahleenbooking.com`) — **0 actual prose glitches**.*  
*†Human audit of the 4 `rag` trap flags (`trap_fake_01/03/05`, `trap_disamb_02`) confirmed all 4 were correct abstentions/disambiguations using the canonical registry alert; effective accuracy is **~96–97%**.*

* **100.00% Levantine Dialect Factual Accuracy (30/30)** with the **117 KB** offline SQLite FTS5/R-Tree pack (`search_geo/`).
* **100.00% Clean Prose** — zero Chinese/Cyrillic leakage, zero mixed-script corruption, zero invented URLs, zero repetition loops.
* **72/72 Automated Tests Passing** across `search_geo/`, `agents/`, and `audio/`.

---

## Quickstart (100% Offline CLI)

```bash
# 1. Interactive offline chat (Flagship 12B + Offline SQLite FTS5/R-Tree RAG enabled by default)
.venv/bin/python deploy/chat_offline.py

# 2. Single-shot query in Syrian Levantine dialect
.venv/bin/python deploy/chat_offline.py --prompt "خيو نازل عحلب يومين، شو أهم شي زوره وشو آكل؟"

# 3. Clean mobile Gemma-3-4B tier + Offline RAG (3.5 GB total, 80.83% Syria-Core, 0 loops)
.venv/bin/python deploy/chat_offline.py --tier 4b-gemma3 --prompt "بماذا تشتهر مدينة أفاميا الأثرية؟"

# 4. Run the MCP server self-test, A2A card validator, Voice/OCR CLI, or full pytest suite
.venv/bin/python -m agents.mcp_server.server --self-test
.venv/bin/python -m agents.a2a_gateway.validate_card
.venv/bin/python -m audio.voice_cli hotwords
.venv/bin/pytest tests/ -v
```

---

## Documentation & Architecture

* **[`PLAN.md`](PLAN.md)** — Full 10-pillar platform architecture (Arabic-first + dialects, offline-first + online-enhanced sync, Arabic voice/ASR/TTS, data curation, training/search optimization, geospatial/OSM, local stays/dining, official *Labbaik* complaints, eco/hiking/camping/horseback initiatives, and MCP/A2A agent integration).
* **[`docs/BENCHMARK_REPORT.md`](docs/BENCHMARK_REPORT.md)** — Full benchmark methodology, 18-row head-to-head table, verbatim before-vs-after transcripts, engineering lessons, and limitations.
* **[`docs/MODEL_CARD.md`](docs/MODEL_CARD.md)** — Model specifications, licenses, dataset provenance, zero-leakage verification, training recipe, and safety boundaries.
* **[`docs/TRAINING_STRATEGY.md`](docs/TRAINING_STRATEGY.md)** — Knowledge-vs-behavior rule, retrain decision matrix, and the T0–T9 agent training & release pipeline (RAFT SFT, MCP trajectories, DPO/RLVR, eval gate, 12B→4B distillation, GGUF export).
* **[`docs/ECOSYSTEM_PLATFORMS_AND_MAPS.md`](docs/ECOSYSTEM_PLATFORMS_AND_MAPS.md)** — Comprehensive curated directory and integration lessons from **Syrian Zone (`syrian.zone`)**, **SyrGo (`mytravelws.com/syrgo.html`)**, **Dalil Syria**, **OpenStreetMap Syria / Organic Maps**, local stay platforms (**Ahleen**, **Syria Booking**, **HalaSyria**, **Rahal**), heritage archives, and local hiking/eco initiatives.

---

## Repository Structure

```text
syria-tourism-model/
├── PLAN.md                              # 10-pillar Syria Tourism AI master blueprint
├── README.md                            # Project overview & quickstart
├── data/
│   ├── registry/syria_entities.json     # Canonical 14-governorate Syria tourism & UNESCO registry
│   └── training/                        # Versioned zero-leakage training corpora (v3..v8_polish)
├── eval/
│   ├── syria_core_eval.jsonl            # 120-item held-out Syria MSA/Levantine/Trap/RAG/Multi/Fmt suite
│   ├── arabic_mmlu_eval.jsonl           # 120-item stratified ArabicMMLU test subset
│   ├── alghafa_eval.jsonl               # 120-item AlGhafa Native (SoQAL + Arabic Dialects) subset
│   ├── run_eval.py                      # Deterministic MLX & Ollama evaluator
│   ├── audit_prose_quality.py           # Raw prose hygiene & script/URL corruption auditor
│   └── compare_reports.py               # Side-by-side benchmark table generator
├── training/scripts/
│   ├── build_registry.py                # Canonical Syria knowledge registry generator
│   ├── build_dataset_v7_gemma.py        # Balanced, zero-leakage Stage-1 Gemma-3 dataset builder
│   ├── build_dataset_v8_polish.py       # Surgical Stage-2 precision & abstention dataset builder
│   ├── train_lora_gemma3.py             # Attention-preserving chunked-VJP Gemma-3 MLX LoRA trainer
│   ├── train_lora_all_layers.py         # Bit-exact chunked-VJP all-layer Qwen MLX LoRA trainer
│   └── run_train_gemma3.sh              # Auto-resume watchdog-safe training wrapper
├── deploy/
│   ├── chat_offline.py                  # Offline CLI supporting 12B flagship & 4B ultra-light tiers
│   ├── system_prompt.txt                # Compact geo-anchored dialect-preserving system prompt
│   ├── deployment_config.json           # Verified release metadata, decoding & official contacts
│   ├── lmstudio_preset.json             # LM Studio local preset
│   └── Modelfile                        # Ollama deployment template
├── docs/
│   ├── BENCHMARK_REPORT.md              # Full quantitative + qualitative evaluation report
│   ├── MODEL_CARD.md                    # Model card, provenance & safety boundaries
│   └── ECOSYSTEM_PLATFORMS_AND_MAPS.md  # Syria tourism platforms, maps, transit & local links
└── outputs/
    ├── baselines/                       # All 10 base/competing neutral & deployed eval JSONs
    ├── runs/                            # Training adapters, loss histories & eval reports
    └── release/
        ├── syria-tourism-12b-gemma3-adapter/  # Flagship lossless 12B LoRA adapter (167 MB)
        ├── syria-tourism-4b-mlx-8bit/         # Ultra-light standalone 4B 8-bit model (4.0 GB)
        ├── syria-tourism-4b-adapter/          # Ultra-light 4B adapter (126 MB)
        └── benchmark_table.md                 # Auto-generated comparison summary
```

---

## Verified Official Syrian Travel & Emergency Contacts

* **Ministry of Tourism *Labbaik* Complaints Center (`مركز لبيك`):** Short-code `011137` · WhatsApp `+963 934 137 137` · Email `137@mots.gov.sy`
* **Consumer Protection / Supply Complaints (`التموين`):** `119`
* **Emergency Numbers:** Police `112` · Ambulance `110` · Fire / Civil Defense `113` · Traffic / Highway Security `115`
