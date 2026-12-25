# Syrian Voice Actor Collection & Consent Protocol (Phase 4)

This guide standardizes how **consented Syrian voice actors** are recruited, consented, recorded, and audited for:
1. **`Whisper-Levantine` ASR fine-tuning** (robust to Syrian dialects, toponyms, and street/cafe noise).
2. **Compact Offline Syrian TTS (<50 MB Piper/VITS)** producing low-bandwidth `<50 KB` 16 kbps Opus `.ogg` clips.
3. **Geo-Fenced Walking Tour Narration** inside the Offline PWA.

---

## 1. Ethical & Legal Consent Rules (Hard Gates)
- **Zero scraping or unconsented audio:** Every recording must map to a `SpeakerConsent` entry verified by `audio/corpus/validator.py`.
- **Explicit Granular Scopes:** Speakers independently grant or withhold each scope:
  - `asr_training` — speech-to-text model training
  - `tts_training` — voice synthesis model training
  - `offline_audio_tour` — bundled audio tour playback in the PWA
  - `public_dataset` — optional public open-source release
- **Right to Revoke:** Setting `revoked: true` immediately excludes all of that speaker's clips from future training exports.
- **No PII in Public Manifests:** Public JSON/YAML manifests store only a `speaker_id`, `display_alias`, `dialect_group`, `governorate`, and `consent_file_sha256` (signed PDFs/audio consents stay in encrypted private storage, **never** committed to Git).

---

## 2. Target Dialect & Speaker Balance
| Dialect Group | Target Governorates | Min Speakers (ASR) | Target TTS Voice(s) |
| :--- | :--- | :---: | :---: |
| `damascene` | Damascus, Rif Dimashq | 4 | 1F + 1M |
| `aleppine` | Aleppo, Idlib | 4 | 1F + 1M |
| `coastal` | Latakia, Tartus | 3 | 1F |
| `central` | Homs, Hama | 3 | 1M |
| `southern` | Daraa, As-Suwayda, Quneitra | 2 | — |
| `eastern` | Deir ez-Zor, Raqqa, Al-Hasakah | 2 | — |
| `msa` | Cross-regional broadcast style | 2 | 1F + 1M |

---

## 3. Recording Technical Specifications
- **Master Capture:** `48 kHz`, `24-bit` mono PCM `.wav` (stored privately).
- **Training Export:**
  - **ASR (`Whisper-Levantine`):** `16 kHz`, `16-bit` mono `.wav`, `1.0–30.0s` segments.
  - **TTS (`Piper / VITS`):** `22.05 kHz`, `16-bit` mono `.wav`, clean studio room (`SNR >= 30 dB`), zero background music/reverb.
- **PWA Delivery:** `16 kbps` Opus `.ogg` (`< 50 KB` per 20-second clip).
- **Acoustic Diversity (ASR only):** Include a controlled subset recorded at realistic café/market noise levels to harden *Labbaik* and on-street voice-note transcription.

---

## 4. Bilingual Consent Statement Template (Arabic + English)

> **نموذج موافقة تسجيل صوتي (نموذج مرجعي):**
> أقرّ أنا الموقّع/ة أدناه (الاسم المستعار في النظام: `________`) بأني أوافق طواعيةً وبمقابل/دون مقابل متفق عليه على تسجيل صوتي للمشاركة في مشروع *دليل سوريا السياحي الذكي* وفق النطاقات المحددة:
> `[ ]` تدريب التعرف على الكلام (ASR)  `[ ]` تدريب النطق الآلي (TTS)  `[ ]` الجولات الصوتية دون إنترنت  `[ ]` مجموعة بيانات عامة
> وأحتفظ بحق سحب موافقتي للإصدارات التدريبية المستقبلية في أي وقت.
> التاريخ: `YYYY-MM-DD` — البصمة الرقمية للمستند: `SHA-256`

> **Voice Recording Consent Statement (Reference):**
> I, the undersigned (system alias: `________`), voluntarily consent to record my voice for the *Syria Tourism AI* project under the checked scopes:
> `[ ]` ASR training  `[ ]` TTS voice synthesis training  `[ ]` Offline audio-tour playback  `[ ]` Public open dataset
> I retain the right to revoke consent for future training exports at any time.
> Date: `YYYY-MM-DD` — Signed document hash: `SHA-256`
