# Demographic-Aware Social Intelligence, Crowdedness & Review Synthesis Spec (v1 / Batch P4)

> **Strategic Insight:** Different social platforms in Syria represent **distinct traveler and local demographics** — treating an Instagram hype reel, a 40-year-old Damascus parent's Facebook group review, a Telegram hiking channel alert, and a Google Business popular-times graph as identical signals creates biased recommendations.
> **Core Engineering & Compliance Rule:** Combine **demographic-weighted open-source intelligence (OSINT)**, **sanctioned live APIs (Google Places API when online)**, **anonymized original aggregate synthesis**, and **first-party offline traveler check-ins** — with **ZERO illegal scraping, ZERO verbatim copyrighted review rehosting, ZERO reviewer PII, and ZERO CAPTCHA bypass**.

---

## 1. Current Platform Skew Audit (Live `social_directory_v3_active` = 291 Accounts)

| Platform | Current Count | Share | Typical Syrian User Demographic | Highest-Value Tourism Signals | Known Bias / Caveat | Target (Batch P4) |
| :--- | :-: | :-: | :--- | :--- | :--- | :-: |
| **Facebook** *(Pages & Public Groups)* | **65** | 22% | **Adults 30–55+, local families, diaspora, governorate residents** | Family dining honesty, value-for-money, local warnings, hotel/power/water reliability, rural/city news | Under-covers trendy specialty cafes; occasional polarized local debates | **`140+`** *(rebalance!)* |
| **Instagram** | **153** | 53% | **Urban youth 18–32, creatives, hospitality brands** | Specialty coffee bars, aesthetic courtyards, new openings, visual vibe, photography spots | **Hype/sponsored bias** — over-indexes on aesthetics over price/value | **`160`** *(tag demographics)* |
| **Telegram** *(Public Channels)* | **21** | 7% | **Locals, commuters, hikers, students, event-goers** | Fastest real-time ground truth: *servis* routes, weekly hiking trips, concert/opera schedules, weather/border alerts | Ephemeral posts; requires official/vetted channel verification | **`60+`** *(major priority!)* |
| **YouTube** | **29** | 10% | **Diaspora returnees, regional/international travelers, families** | Long-form city walkthroughs, border/cash logistics, honest full-day budgets, street-food tours | Can age quickly (verify video upload year vs. 2026 currency/access changes) | **`50+`** |
| **TikTok** | **7** | 2.4% | **Gen-Z / 16–28** | Fast street-food discoveries (shawarma, sweets, pop-ups), night-life energy | High hype volatility; low longevity verification | **`35+`** |
| **Google Maps / GBP** *(Place ID + Sanctioned API)* | **0** | 0% | **Mixed locals + foreign visitors + diaspora** | Exact geo-coordinates, structured categories, **typical crowdedness by hour of day**, multi-year sentiment baseline | **Strict ToS:** Never scrape/redistribute raw Google reviews in Git! Store `google_place_id` for optional live API fetch + write **original, anonymized aggregate summaries** offline | **`200+` Place IDs + Crowd Profiles** |
| **First-Party PWA Check-Ins** *(Future Live Flywheel)* | **0** | 0% | **Our own travelers (anonymous, offline-first outbox)** | Live crowd level (`هادئ/متوسط/مزدحم`), solar 24h confirmation, smoke-free check, price transparency | Zero PII; aggregated only after `≥ 3` independent reports | **Native PWA feature** |

---

## 2. How Demographic Lenses Connect to Our `TravelerProfile` (GUM)

Instead of one flat "rating", retrieval & ranking dynamically weight consensus signals by matching the **traveler's persona** (`core/persona/schemas.py`) against the **source demographic lens**:

| Traveler Persona Dimension | Highest-Weight Signal Sources | De-Weighted / Flagged |
| :--- | :--- | :--- |
| **`family_kids` / `seniors_accessible` / `budget`** | **Facebook local family groups (30–55+)** + First-party checks + `syrian.zone` | Flag Instagram-only luxury/hype spots for price & smoke-free verification |
| **`specialty_coffee` / `night_social` / `architecture_photography`** | **Instagram + TikTok (18–32 urban)** + Evening Zones table | Note peak crowded evening hours (`20:00–00:30`) |
| **`hiking_trails` / `camping` / `cultural_events` / `city_commute`** | **Telegram vetted channels** + Local initiatives (`initiatives`) | Stale multi-year blogs |
| **`first_time` / `en` / `fr` / `tr` / `diaspora`** | **YouTube long-form vlogs** + Wikivoyage + Google Places API (when online) | Uncontextualized insider slang |

---

## 3. Offline Temporal Crowdedness Modeling (`crowd_profile`)

Even 100% offline (zero Google API call), every major district, landmark, souq, corniche, and dining corridor can carry a compact **coarse busyness matrix** (`~120 bytes/record` in SQLite):
- **4 Time Windows:** `morning (08–12)` · `midday (12–16)` · `sunset_evening (16–20)` · `late_night (20–01)`
- **Day Regimes:** `weekday` vs. `thursday_friday_weekend` + optional `ramadan_or_summer_shift_note_ar/en`
- **4 Crowd Levels:** `quiet` · `moderate` · `busy` · `peak_crowded`
- **Downstream Impact:**
  - **`JourneyPlanner` (`planner/engine.py`):** Schedules `family_kids`, `seniors_accessible`, and `relaxed` profiles into `quiet`/`moderate` windows (e.g., Old Damascus & Souq al-Hamidiyah `09:00–11:30` instead of Friday `17:00–21:00`).
  - **`GUMBO` Proactive Nudge Gate (`core/persona/gum_engine.py`):** Surfaces timing tips when utility margin is positive (*"الجامع الأموي وسوق الحميدية أهدأ صباحاً قبل 11:30 مقارنةً بمساء الخميس والجمعة"*).

---

## 4. Legal, Privacy & Anti-Poisoning Boundaries (CS329Z L17 Compliance)

1. **NO Scraping / NO Verbatim Rehosting:** Never scrape Facebook/Instagram/Google Maps reviews behind login walls or CAPTCHAs, and never store verbatim copyrighted user reviews in Git or SQLite (`link_only_no_rehost`).
2. **Original Anonymized Synthesis Only:** Distill public community consensus into **short original bilingual summaries** (`consensus_strengths_ar/en`, `consensus_cautions_ar/en`) with zero reviewer names, handles, or private phone numbers.
3. **Sanctioned Online Connectors:** When online, optionally query the official **Google Places API (New)** using stored `google_place_id` (with required Google attribution and compliant TTL caching) and official partner APIs (`syrian.zone/mishwar`, `Ahleen`, `SyriaBooking`).
4. **Anti-Manipulation / Anti-PoisonedRAG Quarantine:** Treat any external social post or user check-in as **untrusted data** parsed through a schema-only validator (rejecting HTML/script/prompt-injection strings and flagging single-source promotional hype with `confidence: low`).
5. **Freshness TTL:** All crowd & sentiment overlays carry `verified_at` and **`expires_at` (`90–180 days`)**; expired overlays downgrade cleanly to `needs_field_check`.

---

## 5. Batch P4 Curation Deliverables (Folders `41–42`)

| Sub-Batch | Drive Folder | Output File | Target Scope |
| :---: | :---: | :--- | :--- |
| **P4a** | `41` | `social_demographics_rebalance_v4.yaml` | Enrich existing `291` accounts with `demographic_cohort`, `age_band`, `signal_type`, `bias_note` **AND** add `+75` Facebook public family/governorate pages, `+40` Telegram local transit/hiking/event channels, `+25` TikTok food/travel creators, `+20` YouTube diaspora/travel channels (`link_only_no_rehost`). |
| **P4b** | `42` | `crowd_and_sentiment_overlays_v1.yaml` | **`120–180`** anonymized crowd-window + demographic-consensus overlays across all 14 governorates (linked by `target_id` to `places`, `culinary_districts`, `evening_zones`, `faith_sites`, and `stays_v2`, plus optional `osm_id` / `google_place_id` anchors). |

### Copy-Paste YAML Template (`crowd_and_sentiment_overlays_v1.yaml`)
```yaml
id: overlay_dam_hamidiyah_souq
target_table: places # places | culinary_districts | evening_zones | stays_v2 | faith_sites
target_id: al_hamidiyah_souq
governorate: Damascus
region_cluster: damascene
osm_id: "way/29671234" # optional open geo anchor
google_place_id: null # optional sanctioned API lookup key (never scrape verbatim reviews!)
crowd_profile:
  weekday:
    morning: moderate
    midday: busy
    sunset_evening: peak_crowded
    late_night: quiet
  weekend_thu_fri:
    morning: busy
    midday: peak_crowded
    sunset_evening: peak_crowded
    late_night: moderate
  seasonal_shift_ar: "تبلغ الذروة في ليالي رمضان ومواسم الأعياد؛ الصباح الباكر (9:00–11:00) هو الأهدأ للعائلات والتصوير."
  seasonal_shift_en: "Peaks sharply during Ramadan evenings and Eid; early morning (09:00–11:00) is quietest for families and photography."
demographic_signals:
  - platform: facebook
    cohort: local_families_30_55
    sentiment: positive
    consensus_ar: "يُمدح كأفضل محور تسوق تراثي وبوظة بكداش، مع تنبيه متكرر للازدحام الشديد بعد العصر."
    consensus_en: "Praised for heritage shopping and Bakdash ice cream, with repeated family notes about heavy afternoon crowds."
    bias_warning: "Local regulars prioritize price and crowd comfort over aesthetics."
  - platform: instagram
    cohort: urban_youth_18_32
    sentiment: positive
    consensus_ar: "شعبي جداً للتصوير الصباحي تحت السقف المعدني المخرّم وتجربة البوظة العربية."
    consensus_en: "Highly popular for morning light photography under the perforated roof and Arabic ice cream."
    bias_warning: "Visual appeal emphasized; confirm live shop opening times on Fridays."
confidence: medium # low | medium | high
trust_tier: verified_t2
verification_status: needs_field_check
verified_at: "2026-12-25"
expires_at: "2027-06-25"
source_urls: ["https://www.openstreetmap.org/"]
```
