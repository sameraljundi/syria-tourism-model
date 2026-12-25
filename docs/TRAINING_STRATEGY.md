# Agent Training Strategy — Syria Tourism AI

This document defines **when to retrain vs. when to rebuild the offline pack**, what belongs in model weights versus retrieval storage, and the end-to-end **T0–T9 release pipeline** for the Syria Tourism AI agent (Gemma-3 12B flagship and 4B mobile tier).

---

## 0. TL;DR — The Golden Rule

**Ingesting new curated data normally requires NO retraining.**

Most new data in this project—places, stays, opening hours, prices, phone numbers, transit lines, local initiatives, tours, images, and audio scripts—is **facts**. Facts belong in the offline SQLite pack and RAG index, not in the model weights:

```text
Curate -> Validate -> Accept -> Use  =  rebuild syria_tourism_offline.sqlite  ->  done
```

> **"Engines decide; LLMs parse intent and narrate."**

Retrain only when **how the model behaves** has to change (tool schemas, dialect fluency, grounding discipline, abstention, safety, or repeatable evaluation failures). If only **what it knows** changes, rebuild the pack. Baking opening hours, prices, or phone numbers into weights causes stale answers delivered with high confidence—the exact hallucination pattern this platform is designed to prevent.

```mermaid
flowchart LR
    B["Curated Batch (Staging)"] --> V["Validate & Accept (PR 1 / PR 2)"]
    V -->|"Facts / Media"| P["Rebuild Offline Pack (SQLite FTS5 + R-Tree)"]
    P --> DONE["Ship Pack — NO Retraining"]
    V -->|"Behavior Trigger"| T1["T1 Assemble Accepted Dataset"]
    T0["T0 Frozen Eval Sets"] -.->|"Dedup Check"| T1
    T1 --> T2["T2 Mid-Training (Conditional)"]
    T2 --> T3["T3 RAFT SFT (v10)"]
    T4["T4 MCP Trajectory Generator"] --> T3
    T3 --> T5["T5 DPO (>= 1,500 Pairs)"]
    T5 --> T6["T6 RLVR / GRPO (Optional)"]
    T6 --> T7["T7 Eval Gate"]
    T0 -.->|"Held-Out Suites"| T7
    T7 -->|"Pass"| T8["T8 Distill 12B -> 4B"]
    T8 --> T9["T9 Fuse, GGUF Export & Release"]
    T7 -->|"Regress"| RB["Rollback to Previous Adapter"]
```

---

## 1. Knowledge vs. Behavior Split

Keep a hard boundary between parametric weights and the live grounded store:

| Data Type | Destination | Why |
|---|---|---|
| Places, landmarks, coordinates, categories | Pack / RAG ([`search_geo/sqlite_builder.py`](../search_geo/sqlite_builder.py) → [`data/offline_pack/syria_tourism_offline.sqlite`](../data/offline_pack/syria_tourism_offline.sqlite)) | Changes as coverage scales across 14 governorates; must be queryable via FTS5 + R-Tree. |
| Stays, guesthouses, restaurants | Pack / RAG | Availability, ownership, and status change frequently. |
| Opening hours, seasonal closures, ticket prices | Pack / RAG (`volatile_facts` + TTL) | Expiring facts; must carry `verified_at`, `expires_at`, and `verification_status`. |
| Contact numbers & official hotlines | Pack / RAG + [`data/registry/syria_entities.json`](../data/registry/syria_entities.json) | Zero-fabrication guarantee; verified contacts must come from structured lookup. |
| Transit routes & corridors (`syrian.zone` / المساحة السورية) | Pack / RAG ([`data/registry/syrian_zone_city_transit.json`](../data/registry/syrian_zone_city_transit.json)) & planner | Schedules and fares change; deterministic routing computes travel times. |
| Local initiatives (hiking, camping, crafts) | Pack / RAG | Seasonal schedules and organizer availability are dynamic. |
| Walking tours, WebP images, audio scripts | Pack / RAG | Editorial media evolves independently of model behavior. |
| Arabic & 6 Syrian dialect registers | **Weights** (SFT + conditional mid-training) | Fluency and natural register (e.g., `عالشام`, `عحلب`, `عأرواد`) cannot be injected by RAG alone. |
| Grounding & citation discipline | **Weights** (RAFT SFT + DPO) | Model must trust retrieved context over memory and never leak `<sources>` tags. |
| Abstention & `needs_field_check` honesty | **Weights** (RAFT SFT + DPO) | Model must refuse fake sites and disclose unverified volatile facts. |
| MCP tool selection & argument formatting | **Weights** (Trajectories + DPO/RLVR) | Structured JSON tool calls require behavioral training against real schemas. |
| Itinerary narration over planner JSON | **Weights** (SFT) | The planner decides feasibility; the model narrates clearly in the user's dialect. |
| Complaint *Labbaik* (`011137`) HITL flow | **Weights** (SFT + DPO/RLVR) | Must always draft locally and request explicit user confirmation before submission. |
| Response conciseness, formatting & language match | **Weights** (SFT + DPO) | Prevents truncation, repetition loops, and English boilerplate leaks. |

**Training Target Rule:** A training target (assistant completion) may mention a volatile fact (opening hours, ticket price, phone number, live fare) **only if** that exact fact appears inside the example's provided `<sources>` context or tool result.

---

## 2. Retrain Decision Matrix

| Trigger | Action Required | LLM Retrain? |
|---|---|---|
| New or updated places, stays, hours, prices, contacts, transit, tours | Rebuild SQLite pack (`search_geo/sqlite_builder.py`) | **No** |
| New WebP thumbnails or audio tour scripts for existing places | Rebuild pack & static assets | **No** |
| New MCP tool added, or existing tool's argument schema changed | Regenerate trajectories + SFT + DPO | **Yes** |
| Dialect eval below threshold (e.g., Aleppine/Coastal drifting to MSA) | Add dialect SFT examples (mid-training only if severe) | **Yes** |
| Repeated failure on frozen eval (UNESCO status, fabricated phone, unconfirmed complaint) | Add targeted DPO pairs for the failing rule + DPO pass | **Yes** |
| Model too slow or too large for target mobile hardware | Distill 12B → 4B + quantize (GGUF / MLX) | **Yes (T8–T9)** |
| No Syrian register even when given correct Syrian context | Conditional mid-training on open/consented Levantine text | **Yes (rare, do last)** |

---

## 3. Release Pipeline (T0–T9)

Every model release runs through steps **T0–T9**. Files that do not yet exist in the repository are explicitly marked **(planned)**.

### T0 — Freeze Evaluation Sets
* **Purpose:** Maintain immutable held-out benchmarks that are never used for training, tuning, or prompt selection.
* **Inputs:** Canonical registry, real MCP tool schemas, human-reviewed dialect & safety prompts.
* **Outputs:** Frozen JSONL suites with hash-based train/eval deduplication checks.
* **Existing files:**
  * [`eval/syria_core_eval.jsonl`](../eval/syria_core_eval.jsonl) (`120` prompts)
  * [`eval/arabic_mmlu_eval.jsonl`](../eval/arabic_mmlu_eval.jsonl) (`120` prompts — general Arabic retention)
  * [`eval/alghafa_eval.jsonl`](../eval/alghafa_eval.jsonl) (`120` prompts — general Arabic retention)
  * Evaluators: [`eval/run_eval.py`](../eval/run_eval.py), [`eval/compare_reports.py`](../eval/compare_reports.py)
* **Planned suites (planned):**
  * Per-dialect eval (`eval/dialect_eval.jsonl` **(planned)**): MSA + all 6 clusters (`damascene`, `aleppine`, `coastal`, `central`, `southern`, `eastern`) + EN.
  * MCP tool-call eval (`eval/mcp_tool_eval.jsonl` **(planned)**): all 11 tools in [`agents/mcp_server/server.py`](../agents/mcp_server/server.py), scored at the **argument level**.
  * Grounding & abstention eval (`eval/grounding_abstention_eval.jsonl` **(planned)**): missing-oracle and `needs_field_check` cases.
  * Complaint-HITL eval (`eval/complaint_hitl_eval.jsonl` **(planned)**): verifies confirmation before sending.
  * Context-over-memory eval (`eval/context_override_eval.jsonl` **(planned)**): retrieved context contradicts outdated v1 memorized facts.
* **Exit criteria:** 0 exact/normalized hash collisions between train splits and frozen eval splits.

### T1 — Dataset Assembly (Accepted-Only)
* **Purpose:** Build reproducible, versioned training shards strictly from **accepted, unexpired** records (Stage 4 "Use" gate). Never read raw unvetted files from `data/content/staging/`.
* **Inputs:** Accepted content ([`data/content/places_core.yaml`](../data/content/places_core.yaml) and future top-level YAMLs), [`data/registry/syria_entities.json`](../data/registry/syria_entities.json), [`data/offline_pack/syria_tourism_offline.sqlite`](../data/offline_pack/syria_tourism_offline.sqlite), vetted trajectories & DPO pairs.
* **Outputs:** Versioned training directory (e.g., `data/training/v10_raft/`) plus a dataset manifest recording:
  * SHA-256 of every JSONL shard,
  * SQLite pack version / build date,
  * `syria_entities.json` SHA-256,
  * train-vs-eval dedup check result.
* **Commands / Files:**
  * Content validation: [`content/validate.py`](../content/validate.py)
  * Pack rebuild: [`search_geo/sqlite_builder.py`](../search_geo/sqlite_builder.py)
  * Manifest & assembly script: `training/v3_agent/assemble_manifest.py` **(planned)**
* **Exit criteria:** All shards pass schema, PII-scrub, and dedup checks; manifest SHA-256s recorded.

### T2 — Mid-Training (Conditional)
* **Purpose:** Deepen Syrian Levantine linguistic fluency only when T0 dialect evaluation misses its threshold even with correct context.
* **Inputs:** Open-licensed / consented Levantine Arabic text blended with **~65% general Arabic + multilingual replay** (consistent with [`PLAN.md`](../PLAN.md) §6 Stage 2).
* **Outputs:** Domain-adapted checkpoint prior to SFT.
* **Files:** `training/v3_agent/midtrain.py` **(planned)**.
* **Exit criteria:** Skipped by default; when run, dialect baseline improves while general ArabicMMLU/AlGhafa drop stays `< 2–3` points.

### T3 — SFT (RAFT-Style, Next Version `v10`)
* **Purpose:** Train **skills, not facts**—grounded extraction, abstention, dialectal conversation, tool calling, planner narration, and complaint HITL safety.
* **Target dataset mix (`v10`):**
  * **35% Grounded RAG QA (RAFT-style):** Oracle document + 2–4 real distractor documents retrieved from SQLite. In **~20%** of these, omit the oracle document so the model practices abstaining or flagging `needs_field_check`.
  * **20% Agent Trajectories:** Multi-turn tool-call traces from T4.
  * **15% Dialect Conversation:** Natural responses across MSA + 6 Syrian clusters (e.g., *"بدي فطور شامي قريب من باب توما"* → Damascene response grounded in context).
  * **10% Itinerary Narration:** Human-friendly narration strictly over deterministic planner JSON output.
  * **10% Complaint / *Labbaik* HITL:** Drafting local packets and asking explicit confirmation before submission.
  * **10% General Arabic / English Replay:** Preserves broad instruction-following and multilingual capability.
* **Required example properties:**
  * Include **context-over-memory** examples where `<sources>` contradicts older v1 memorized facts (the target always follows `<sources>`).
  * Format with the **Gemma-3 chat template**.
  * Strip raw `<sources>` meta-citation leaks from assistant completions.
* **Files / Commands:**
  * Existing trainer: [`training/scripts/train_lora_gemma3.py`](../training/scripts/train_lora_gemma3.py) wrapped by [`training/scripts/run_train_gemma3.sh`](../training/scripts/run_train_gemma3.sh) (Metal watchdog auto-resume).
  * Builder: `training/v3_agent/build_sft_v10.py` **(planned)**.
* **Exit criteria:** Stable validation loss plateau; 0 leaked `<sources>` tags in validation sample audit; clean prose check passes.

### T4 — MCP Trajectory Generator **(planned)**
* **Purpose:** Produce real, executable multi-turn agent traces so the model learns exact tool invocation and grounded synthesis.
* **Planned file:** `training/v3_agent/build_trajectories.py` **(planned)**.
* **Workflow:**
  ```text
  user prompt -> teacher proposes tool + args -> execute real MCP tool against SQLite -> grounded answer -> (if complaint) user confirmation turn
  ```
* **Inputs:** Real 11 MCP tools in [`agents/mcp_server/server.py`](../agents/mcp_server/server.py) backed by [`data/offline_pack/syria_tourism_offline.sqlite`](../data/offline_pack/syria_tourism_offline.sqlite).
* **Outputs:** Verified multi-turn JSONL traces feeding T3 (SFT) and T5 (DPO negatives).
* **Exit criteria:** Keep **only** traces where (a) the tool call executed without error, (b) arguments pass strict JSON schema validation, (c) claims in the final answer match the returned tool payload, and (d) complaint flows include a user-confirmation turn before sending.

### T5 — Direct Preference Optimization (DPO)
* **Purpose:** Sharpen refusal, disambiguation, dialect match, context adherence, and tool-argument precision using paired `(chosen, rejected)` preferences.
* **Current baseline vs. target:**
  * Current: **10 core pairs** ([`data/training/dpo_v2_core.jsonl`](../data/training/dpo_v2_core.jsonl)) + **250 staged pairs** (in `data/content/staging/`).
  * Release target: **≥ 1,500 vetted pairs** with per-category quotas (UNESCO precision, disambiguation, abstention, verified contacts, style cleanliness, tool use, safety HITL, dialect, context-over-memory).
* **Quality rules:**
  * **Same-language / same-dialect rule:** `chosen` and `rejected` must match in language and dialect so DPO learns the rule, not a language shortcut.
  * **Argument-level tool rewards:** Score tool arguments against the real MCP schema (correct governorate, sensible radius, required flags), not just tool name—resolving the **84 tool-call reward ties** observed in staged batches.
  * **Context-over-memory pairs:** `chosen` follows the updated retrieved context; `rejected` repeats an outdated v1 fact.
  * **Human spot-check:** Manually review **10–15%** of every batch before acceptance.
* **Files / Commands:**
  * Builder: [`training/v2_alignment/dpo_builder.py`](../training/v2_alignment/dpo_builder.py)
  * CI validator gate: `.venv/bin/python -m training.v2_alignment.validate_dpo data/training/dpo_v2_core.jsonl` ([`training/v2_alignment/validate_dpo.py`](../training/v2_alignment/validate_dpo.py))
* **Exit criteria:** `validate_dpo.py` passes with 0 errors (0 language mismatches, 0 duplicates, 0 inverted rewards); 10–15% spot-check signed off.

### T6 — RLVR / GRPO (Optional)
* **Purpose:** Further optimize verifiable behavioral rules via Reinforcement Learning with Verifiable Rewards when DPO alone leaves residual errors.
* **Existing rewards** in [`training/v2_alignment/rlvr_rewards.py`](../training/v2_alignment/rlvr_rewards.py):
  * `score_no_meta_citations`, `score_no_english_leak`, `score_verified_contact`, `score_unesco_accuracy`, `score_syrian_disambiguation`, `score_tool_call_json`.
* **Additional rewards to implement (planned):**
  * Claimed-fact entailment check (every asserted fact appears in `<sources>` / tool output).
  * Zero ungrounded phone numbers, prices, or URLs.
  * Complaint HITL confirmation check.
  * Argument-level MCP tool schema validation.
  * Itinerary geo-feasibility score via [`planner/validate.py`](../planner/validate.py).
  * Language/dialect match and response length / loop penalty.
* **Exit criteria:** Measurable gain on T7 verifier metrics without degrading ArabicMMLU/AlGhafa or prose cleanliness.

### T7 — Evaluation Gate & Promotion **(planned)**
* **Purpose:** Automatically block promotion of any adapter that regresses quality, safety, or general capability.
* **Planned script:** `eval/gate.py` **(planned)** orchestrating [`eval/run_eval.py`](../eval/run_eval.py) and [`eval/compare_reports.py`](../eval/compare_reports.py).
* **Release thresholds** (aligned with [`PLAN.md`](../PLAN.md) §12 and [`docs/ROADMAP_V2.md`](ROADMAP_V2.md) Phase 5):
  * **12B + RAG:** `≥ 94%`
  * **4B + RAG:** `≥ 85%`
  * **Fabricated contacts or landmarks:** `0`
  * **General Arabic retention (`ArabicMMLU` / `AlGhafa`):** `< 3.0` point drop vs. base model
  * **MCP tool calls:** `≥ 95%` schema-valid & argument-accurate
  * **Regression guard:** No category regresses by more than **`1.0` point** vs. the previous released adapter.
* **Exit criteria:** All gates green; promote adapter, otherwise keep previous adapter active (rollback).

### T8 — Distill 12B → 4B
* **Purpose:** Compress the vetted flagship 12B behavior into the fast mobile 4B tier without retraining from scratch on noisy data.
* **Inputs:** 12B teacher rollouts filtered through the T6 programmatic verifiers.
* **Outputs:** Clean 4B SFT corpus (lineage: existing [`training/scripts/build_dataset_v9_gemma4b.py`](../training/scripts/build_dataset_v9_gemma4b.py)) and trained 4B adapter.
* **Exit criteria:** 4B candidate passes T7 thresholds (`4B + RAG >= 85%`, `0` fabricated contacts/landmarks).

### T9 — Export & Release
* **Purpose:** Package verified weights for offline desktop, mobile, and Apple Silicon runtimes.
* **Important format note:** `mlx_lm.fuse --export-gguf` does **not** support `gemma3`. Fuse safetensors via `mlx_lm.fuse`, then convert and quantize with `llama.cpp` as implemented in [`training/v2_alignment/export_gguf_plan.py`](../training/v2_alignment/export_gguf_plan.py).
* **Artifacts:**
  * GGUF `Q4_K_M` and `Q8_0` (with **Arabic imatrix** calibration) for Android/desktop `llama.cpp`.
  * MLX 8-bit standalone + LoRA adapter for Apple Silicon.
* **Post-export steps:**
  1. Offline CLI smoke test via [`deploy/chat_offline.py`](../deploy/chat_offline.py) with [`deploy/system_prompt.txt`](../deploy/system_prompt.txt).
  2. Update [`docs/MODEL_CARD.md`](MODEL_CARD.md) with dataset manifest hash, eval scores, and known limits.
  3. Create a Git release tag (e.g., `model-v10-gemma3`).

---

## 4. Continual-Learning Rules

1. **Always train from base on the full accumulated dataset.** Never stack a new LoRA on top of a previous LoRA; compounding adapter drift causes forgetting and inconsistent formatting.
2. **Maintain 20–30% replay.** Blend general Arabic and multilingual instruction data into every release cycle (note: `v10` SFT keeps 10% pure general replay plus open multilingual grounding/RAG examples; top up to 20–30% total replay across the full training mix when adapting heavily on Syrian dialect data).
3. **Version every adapter cleanly.** Use `syria-tourism-{12b|4b}-gemma3-vN` (e.g., `syria-tourism-12b-gemma3-v10`) and **always retain the previous released adapter** for instant rollback.

---

## 5. Release Cadence

* **Every curation batch (weekly):** Rebuild [`data/offline_pack/syria_tourism_offline.sqlite`](../data/offline_pack/syria_tourism_offline.sqlite) only. **Zero model retraining.**
* **Model release cadence:** Roughly **quarterly**, **OR** earlier when any of these fire:
  * ≥ `1,500` new vetted DPO pairs (including agent trajectories) are ready,
  * an MCP tool schema changes,
  * a frozen eval suite shows a regression.
* **Current repo recommendation:** **Do NOT retrain** for the 56 staged places, stays, or `syrian.zone` transit lines. Rebuild the pack as batches are accepted. Begin the next training cycle (`v10` SFT → DPO) once vetted DPO pairs reach **~1,500** including T4 agent trajectories and argument-level tool rewards.

---

## 6. Retrieval-Side Track (Separate from LLM Training)

Search quality and generation quality are tuned independently:

* Fine-tune the dense embedding model (`BGE-M3` or `Qwen3-Embedding-0.6B`) and optional cross-encoder reranker on Syrian hard-negative query–POI pairs **only when retrieval `nDCG@5 < 0.85`**.
* Updating embeddings or rerankers requires **no LLM retrain**—rebuild the offline vector index alongside SQLite.

---

## 7. Data Governance & Attribution

* **Zero PII in Git or training shards:** Always scrub personal mobile numbers from OSM/HOTOSM imports (e.g., `phone` tags) before staging or ingest.
* **Required open-source attributions:** Preserve explicit source attribution on promoted records and packs for **Syria Zone (`syrian.zone` / المساحة السورية)**, **OpenStreetMap (`ODbL`)**, **Pleiades (`CC-BY 3.0`)**, and **Wikivoyage (`CC-BY-SA`)**.
* **Sensitive media hygiene:** Never commit speaker consent PDFs or unredacted restaurant receipts to Git (only SHA-256 hashes and redacted JSON schemas).
* **CPU test safety:** Keep `pytest` runs strictly free of `mlx` GPU imports.

---

## 8. Compute Plan

* **SFT (12B & 4B LoRA):** Run locally on Apple Silicon MLX using [`training/scripts/train_lora_gemma3.py`](../training/scripts/train_lora_gemma3.py) via [`training/scripts/run_train_gemma3.sh`](../training/scripts/run_train_gemma3.sh) (handles transient Metal watchdog exits cleanly with `--resume`).
* **DPO / GRPO:** `mlx-lm` does **not** ship built-in DPO/GRPO trainers.
  * **Primary:** `TRL` `DPOTrainer` / `GRPOTrainer` with LoRA on a single rented **80 GB GPU** (e.g., A100/H100).
  * **Fallback:** Community `mlx-lm-lora` on Apple Silicon for small pilot runs.
* **Distillation & Export:** Teacher rollout generation and `llama.cpp` GGUF quantization run on CPU/GPU without needing training-scale VRAM.

---

## 9. Release Checklist (T0–T9)

- [ ] **T0:** Frozen eval suites updated (only new held-out items), 0 hash overlap with train splits.
- [ ] **T1:** Dataset assembled from accepted-only records; manifest with SHA-256s, pack version, and registry hash committed.
- [ ] **T2:** Mid-training explicitly marked skipped (or passed dialect + retention criteria).
- [ ] **T3:** `v10` RAFT SFT trained from base Gemma-3; 0 `<sources>` leaks; Gemma-3 chat template verified.
- [ ] **T4:** Multi-turn MCP trajectories executed against SQLite; complaint turns include user confirmation.
- [ ] **T5:** ≥ `1,500` DPO pairs pass `validate_dpo.py` (0 errors, argument-level rewards); 10–15% human spot-check signed off.
- [ ] **T6:** *(Optional)* RLVR/GRPO run verified against programmatic rewards without regression.
- [ ] **T7:** Eval gate green (`12B+RAG >= 94%`, `4B+RAG >= 85%`, `0` fabricated contacts/landmarks, `< 3` pt ArabicMMLU/AlGhafa drop, `>= 95%` valid tool calls, `<= 1` pt per-category regression).
- [ ] **T8:** 4B distilled model passes T7 thresholds.
- [ ] **T9:** `mlx_lm.fuse` -> `llama.cpp` GGUF (`Q4_K_M`, `Q8_0` with Arabic imatrix) + MLX 8-bit exported, offline smoke-tested, `MODEL_CARD.md` updated, Git tag pushed.

---

## 10. Roles & Responsibilities

| Role | Responsibilities |
|---|---|
| **Curation Team** | Stage places, tours, stays, DPO pairs, and redacted receipts; maintain source attributions (`syrian.zone`, OSM, Pleiades, Wikivoyage); trigger PR 1 / PR 2 validation. |
| **ML Engineer** | Maintain T1 manifest assembly, T4 trajectory generator, T3/T5/T6 training runs, T8 distillation, T9 GGUF exports, and retrieval embeddings. |
| **Human Spot-Checkers** | Native Syrian dialect reviewers across the 6 clusters; perform 10–15% spot-checks on DPO/ASR batches and sign off cultural/factual accuracy. |
| **Release Owner** | Approve T7 eval gate results, enforce rollback readiness (previous adapter retained), update `MODEL_CARD.md`, and cut release tags. |
