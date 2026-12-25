# Model Card — Syria-Tourism-AI (`12B` Flagship & `4B` Ultra-Light)

## 1. Model Overview

**Syria-Tourism-AI** is a specialized, **Arabic-first (Modern Standard Arabic + all 6 Syrian Levantine dialect clusters)** and multilingual (English, French, Turkish) offline-capable tourism, heritage, and local-travel AI model family for Syria's 14 governorates.

Two verified local MLX release tiers are packaged in [`outputs/release/`](../outputs/release/):

| Release Tier | Artifact Path | Base Model | Footprint | Syria-Core (Deployed / +RAG) | Clean Prose | Traps / Abstention | ArabicMMLU (Neutral) | License |
|---|---|---|---:|---:|---:|---:|---:|---|
| **Flagship 12B (Recommended)** | `outputs/release/syria-tourism-12b-gemma3-adapter` | `mlx-community/gemma-3-12b-it-qat-4bit` | 8.07 GB base + 167 MB adapter | **88.33% / 90.83%** | **100.00%** | **100.00%** | **69.17%** | Adapter: **Apache-2.0**; Base: Gemma Terms of Use |
| **Clean Mobile 4B (`Gemma-3-4B v9`)** | `outputs/release/syria-tourism-4b-gemma3-adapter` *(or `syria-tourism-4b-gemma3-mlx-8bit`)* | `mlx-community/gemma-3-4b-it-4bit` *(or 8-bit)* | 3.44 GB + 87 MB *(or ~5.7 GB standalone)* | 67.50% / **80.83%** | **100.00%** | 64.0% / **92.0%** | 57.50% | Adapter: **Apache-2.0**; Base: Gemma Terms of Use |
| **Ultra-Light 4B (Standalone Apache 2.0)** | `outputs/release/syria-tourism-4b-mlx-8bit` *(or `syria-tourism-4b-adapter` + 4-bit base)* | `mlx-community/Qwen3-4B-Instruct-2507-8bit` | 4.0 GB standalone *(or 2.4 GB w/ 4-bit)* | 83.33% | 94.17% | 92.00% | 65.00% *(66.67% deployed)* | **Apache-2.0** (Fully permissive) |

---

## 2. Intended Use & Capabilities

### Primary Capabilities
* **Arabic-First & 6 Syrian Dialect Clusters:** Understands and responds naturally in formal MSA as well as Damascene, Aleppine, Coastal (Latakia/Tartus), Central (Homs/Hama), Southern (Daraa/Suwayda/Quneitra), and Eastern/Jazira (Deir ez-Zor/Raqqa/Al-Hasakah) dialects—including Levantine attached proclitics (`عالشام`, `عحلب`, `عأرواد`, `عتدمر`, `عمعلولا`).
* **Canonical Syrian Geography & UNESCO Grounding:** Accurately maps all 14 governorates, major landmarks, regional cuisines, and distinguishes Syria's **6 officially inscribed UNESCO World Heritage Sites** (Damascus 1979, Bosra 1980, Palmyra 1980, Aleppo 1986, Crac des Chevaliers & Qal'at Salah El-Din 2006, Ancient Villages of Northern Syria 2011) from its **Tentative List** (Hama Norias, Ugarit, Ebla, Apamea, Maaloula, Arwad, Mari, Dura-Europos, etc.).
* **100% Abstention & Safety Calibration:** Refuses fabricated Syrian-sounding landmarks, never invents private venue phone numbers or fluctuating live prices, declines out-of-scope foreign itineraries cleanly, and resists adversarial prompt injections hidden inside retrieved `<sources>`.
* **Verified Official Contacts & Practical Syrian Travel Guidance:** Reliably provides verified Ministry of Tourism *Labbaik* complaint channels (`011137`, WhatsApp `+963 934 137 137`, `137@mots.gov.sy`), emergency numbers (`112` Police, `110` Ambulance, `113` Fire, `115` Traffic Security), local stay platforms (`Ahleen`, `Syria Booking`, `HalaSyria`, `Rahal`), offline maps (`OpenStreetMap Syria`, `Organic Maps`), and local eco/hiking initiatives (*Me the Syrian*, *SAMA*, *SSCW*).
* **Multilingual & Structured Tool Readiness:** Responds in English, French, and Turkish when queried in those languages (even under an Arabic system prompt), and achieves **100% compliance** on strict single-letter MCQ and raw JSON extraction for downstream search/agent integration.

### Out-of-Scope & Safety Boundaries
* **Not a Live Price/Availability Oracle:** Never rely on parametric weights for current hotel rates, restaurant opening hours, border-crossing status, or private phone numbers. Always inject live data via `<sources>` RAG or MCP tools (see [`docs/ECOSYSTEM_PLATFORMS_AND_MAPS.md`](ECOSYSTEM_PLATFORMS_AND_MAPS.md)).
* **Not a Security/Route Clearance Authority:** For remote mountain hiking, camping, or desert travel, always cross-check weather, local advisories, and licensed local guides.

### Retraining Policy
New curated facts (places, stays, opening hours, contacts, transit) update the offline SQLite pack only—**no retraining is required**. Retrain from base on the full accumulated dataset only when behavior must change (tool schemas, dialect fluency, grounding, safety, or eval regressions). See [`docs/TRAINING_STRATEGY.md`](TRAINING_STRATEGY.md).

---

## 3. Training Data & Provenance

All training corpora were generated from our canonical verified registry [`data/registry/syria_entities.json`](../data/registry/syria_entities.json) combined with open-licensed Arabic/Syrian replay datasets, strictly verified for **zero leakage** against all 360 held-out evaluation prompts:

1. **Stage-1 Balanced Corpus (`data/training/v7_gemma`, `1,206` train / `123` valid):**
   - Balanced UNESCO Inscribed (`114` mentions) vs. Tentative List (`60` mentions) anchors in MSA, Syrian Levantine, EN, FR, and TR.
   - Curated 6-dialect Syrian tourism dialogues, proclitic drills, disambiguation cards, fake-landmark & live-contact abstention, grounded `<sources>` RAG + prompt-injection defense, and strict MCQ/JSON cards.
   - ~38% clean open Arabic/Syrian replay: `CohereLabs/aya_dataset` (`arb` + `ajp`, filtered for prose artifacts), `Elfsong/Syrian_English_Pairs` (`apc ↔ en`), and `MBZUAI/ArabicMMLU` **`dev` split only** (`test` split strictly held out).
   - Automated audits: `21` leakage collisions dropped, `4` replay prose glitches dropped, `0` truncated/dropped cards.
2. **Stage-2 Surgical Polish (`data/training/v8_polish`, `272` train / `32` valid):**
   - Targeted cross-city boundary precision (Damascus, Aleppo, Hama, Tartus/Latakia, Euphrates), fake-landmark abstention, and `<sources>` faithfulness + clean replay (`6` leakage collisions dropped).

---

## 4. Training Architecture & Hyperparameters (`Syria-Tourism-12B-Gemma3`)

* **Hardware:** Single Apple MacBook Pro M2 Max (32 GB unified memory), trained 100% locally via MLX (`mlx==0.33.0`, `mlx-lm==0.32.2`).
* **Trainer:** [`training/scripts/train_lora_gemma3.py`](../training/scripts/train_lora_gemma3.py) — attention-preserving chunked-VJP trainer with decoupled 48-token sliced `lm_head` backward pass (`peak RAM = 10.42 GB`).
* **Layer Strategy:** Lower 16 layers (`0..15`) frozen to protect native Arabic/multilingual tokenization and grammar; LoRA (`rank=16`, `scale=1.0`, `dropout=0.05`, `43.65M` trainable params) applied across middle factual MLPs and upper dialect/reasoning layers (`16..47`, 32/48 layers).
* **Stage 1 (`v7`):** `1.5` epochs (`1,809` microsteps, `grad_accum=8`, `227` opt steps), AdamW (`lr=1.8e-5 → 1.8e-6`, cosine decay, `10%` warmup, `wd=0.01`). Best `val_loss`: `2.8968 → 1.1509`.
* **Stage 2 (`v8`):** Initialized from `v7/best`, `1.2` epochs (`326` microsteps, `41` opt steps), AdamW (`lr=6.0e-6 → 1.0e-6`). Best `val_loss`: `1.0109 → 0.9608`.

---

## 5. Offline Usage

```bash
# Flagship 12B offline CLI (default: 88.33% Syria-Core, 100% clean prose)
.venv/bin/python deploy/chat_offline.py

# Single-shot query in Syrian Levantine dialect
.venv/bin/python deploy/chat_offline.py --prompt "خيو نازل عحلب يومين، شو أهم شي زوره وشو آكل؟"

# Ultra-light standalone 4B Apache-2.0 tier (4.0 GB)
.venv/bin/python deploy/chat_offline.py --tier 4b-8bit
```

Recommended decoding: `temperature=0.15`, `top_p=0.85`, `top_k=20`, `repetition_penalty=1.08`, system prompt [`deploy/system_prompt.txt`](../deploy/system_prompt.txt).
