# Curation Task Brief: Comprehensive Syrian Tourism Lexicon, Spelling Variants & Dialect Alias Pack (`Batch P5 / Folder 44`)

> **Why this task matters:** Real travelers and locals do not type textbook Modern Standard Arabic (MSA). They type or speak **`الباطرش`** (instead of `البطرش`), **`قهوه النوفره`** (instead of `مقهى النوفرة`), **`كراج السومريه`** (instead of `السومرية`), **`سيران`** (picnic/outing), **`كزدورة`** (stroll), **`أمبيرات`** (generator power), or **`2ahwet el nawfara`**.
> Instead of patching one missed word at a time in code, this pack creates a **single, machine-readable, auto-loaded Syrian Lexicon (`syrian_lexicon_and_aliases_v1.yaml`)** that powers:
> 1. **Arabic & Voice-STT Normalization** (`search_geo/arabic_normalizer.py`)
> 2. **Intent & Entity Routing** (`core/nlu/lexicons.py`)
> 3. **Unified 20-Table Full-Text Search** (`catalog_fts` aliases)
> 4. **Whisper ASR Hotword Correction** (`audio/asr_whisper.py`)

---

## 1. Deliverable Target & Location
- **Drive Folder:** `SAWWAH-Syria-44-P5-Syrian-Lexicon-And-Aliases` (under `SAWWAH-Syria`, `1N0iLFQhszvMHf5nwjMdAvM0mV1w9x7fO`)
- **Primary Files:**
  1. `syrian_lexicon_and_aliases_v1.yaml` *(structured entries across all 9 categories below — target **600–1,000+ canonical terms** with **3,000–5,000+ aliases/variants**)*
  2. `INGEST_MANIFEST.md` *(counts by category & dialect cluster, sources used, hygiene check results)*

---

## 2. Recommended Open-Source & Public Reference Seeds
Use these open/public sources to harvest vocabulary systematically (**observe `link_only_no_rehost`, cite licenses, zero login-wall scraping, zero personal PII**):
1. **Food & Recipes (Primary Seed):**
   - **Syrian Zone / Wasfatna (`https://syrian.zone/recipes`)** — MIT-licensed Syrian recipe catalog (capture dish titles, regional names, ingredient slang, and alternate spellings!).
   - **Arabic Wikipedia** (`المطبخ السوري`, `المطبخ الحلبي`, `المطبخ الدمشقي`, `المطبخ الحموي`, `المطبخ الساحلي`, `المطبخ الحوراني`, `المطبخ الفراتي`).
   - **Our existing `dishes` (`186` records)** + **`culinary_districts` (`62` records)** to ensure 100% alignment with our database slugs.
2. **Transit, Places & Official Names:**
   - **Syrian Zone Transit (`https://syrian.zone/transit`)** — local bus/servis line names, neighborhood nicknames, and garage/terminal names across 14 cities.
   - **Syrian Zone Mishwar (`https://syrian.zone/mishwar`)** & **SyOfficial (`https://syrian.zone/syofficial`)** — category labels and official governorate/ministry phrasing.
   - **OpenStreetMap (`ODbL`)** `name:ar`, `alt_name:ar`, `loc_name:ar`, `old_name:ar` tags for Syrian cities, quarters, souqs, and landmarks.
3. **Syrian Dialect & Cultural Vocabulary:**
   - **MADAR / Shami / Levantine Arabic open dialect lexicons** (Damascus, Aleppo, Homs, Hama, Latakia, Tartus, Daraa, Suwayda, Deir ez-Zor, Hasakah) + **Wikivoyage Syria** (`CC-BY-SA`).

---

## 3. All 9 Required Lexical Categories (Be Comprehensive!)

### Category 1 — Syrian Food, Dishes, Sweets, Drinks & Street-Food Variants *(Target: 250–350+ entries)*
Cover every major dish, sweet, breakfast item, street food, and drink across **all 6 regional clusters** (`damascene`, `aleppine`, `coastal`, `central`, `southern`, `eastern`) with **every common spelling & regional synonym**:
- **Spelling / infixed-vowel variants:** `البطرش / الباطرش / بطرش حموي`, `شاورما / شاورمه / شاورمجي`, `كبة / كبه / كبة نيئة / كبة نية / كبة مشوية / كبة سفرجلية / كبة سماقية / كبة بالصينية / كبة لبنية`, `فتة / فته / تسقية / تسقيه`, `حراق بأصبعه / حراق اصبعو / حراق باصبعه`, `مامونية / مامونيه`, `شعيبيات / شعيبيه`, `حلاوة الجبن / حلاوه الجبن / حلاوة جبن`, `بوظة / بوظه / بوظة عربية / بكداش`, `مسبحة / مسبحه / حمص / فول مدمس`, `فلافل / طعمية`, `محمرة / محمره`, `شاكرية / شاكريه`, `يبرق / يبرأ / ورق عنب / يالنجي / يالانجي`, `شيخ المحشي`, `كباب بالكرز / كباب كرز / كباب خشخاش / كباب هندي / كباب حلبي`, `مليحي / منسف حوراني`, `ثريد ديري / كليجة / فورة / مسقوف فراتي`, `شنكليش / سركه / مكمور / سمكة حرة / جزرية / تمرية / كشك`, `قشة / فوارغ / سودة / نخاعات / مقادم`, `فطاير / معجنات / مناقيش / محمرة بقشقوان / صفيحة / لحم بعجين / عش البلبل`, `معمول / بقلاوة / مبرومة / بلورية / كنافة / نابلسية / هريسة / نمورة / غزل البنات / ناطف / كرابيج حلب / عوامة / مشبك`.
- **Drinks & café staples:** `قهوة عربية / قهوة مرة / قهوة عالفحم / قهوة وسط / قهوة سادة`, `متة / مته`, `عرق سوس / سوس`, `تمر هندي`, `جلاب`, `قمر الدين`, `توت شامي`, `سحلب`, `زهورات شامية`, `شاي خمر / شاي عالحطب`, `قهوة مختصة / فلات وايت / V60 / إسبريسو`.
- **Dining modifiers & dietary cues:** `أكل بيتي / طبخ بيتي`, `مشاوي / فحم`, `أكل شعبي / لقمة سريعة`, `سندويش / ساندويش / صندويش`, `نباتي / صيامي / بدون لحم`, `حلال`, `عائلي / قسم عائلات`, `بلا أرجيلة / بدون تدخين`.

### Category 2 — Venue, Landmark & Facility Head-Noun Synonyms *(Target: 60–90 entries)*
Map colloquial spoken words to canonical MSA & database categories:
- `قهوة / قهوه / قعدة / كافيه / كوفي شوب` → `مقهى` (`evening_zones`)
- `حمام السوق / حمام شعبي / حمام تركي / حمام عربي` → `حمام تراثي` (`historic_hammams`)
- `أوتيل / اوتيل / بيت عربي / دار / مضافة / نزل / شاليه / مزرعة` → `فندق / إقامة` (`stays_v2`)
- `كراج / كراجات / موقف / مفرق / ساحة انطلاق` → `محطة بولمان / نقل` (`pullman_terminals`)
- `سرفيس / سرافيس / ميكرو / ميكروباص / باص أخضر / باص نقل داخلي / تكسي / طلب` → `نقل داخلي` (`city_transit_routes`)
- `بزار / سوق مسقوف / سوق شعبي / قيسارية / خان / وكالة` → `سوق / خان` (`souqs_and_khans`)
- `جامع / مصلى / مقام / مزار / تكية / زاوية / بيمارستان / كنيسة / دير / كنيس / خلوة` → `تراث ديني / معالم` (`faith_sites` / `places`)
- `قلعة / حصن / برج / تل / خربة / آثار / مدرج / مسرح / معبد / قصر / بيت تراثي / متحف` → `معالم أثرية` (`places` / `archaeological_sites` / `museums`)
- `مغارة / شلال / نبع / عين / بحيرة / غابة / محمية / مصيف / جبل / ضيعة / ريف / بادية / كورنيش / شاطئ / جزيرة` → `طبيعة` (`nature_trails` / `places`)

### Category 3 — Orthographic, Infixed-Alef & Voice-STT Error Patterns *(Target: 80–120 entries)*
Explicitly list high-frequency Arabic STT & typing variants for Syrian proper nouns and tourism words:
- **Infixed Alef / vowel drift:** `الباطرش ↔ البطرش`, `اللاذقية ↔ اللادقية ↔ اللادقيه`, `السويداء ↔ السويدا`, `الشهباء ↔ الشهبا`, `معلولا ↔ معلوله`, `بصرى ↔ بصرا ↔ بصره`, `صلنفة ↔ صلنفه`, `دريكيش ↔ دريكش`, `أوغاريت ↔ اوغاريت`, `أفاميا ↔ افاميا`, `إيبلا ↔ ايبلا`.
- **Colloquial phonetic STT shifts:** `ق ↔ ء/أ` (`القيمرية / الايمرية`, `قاسيون / آسيون`), `ث ↔ ت/س` (`تلات أيام / ثلاث أيام`, `كتير / كثير`), `ذ ↔ د/ز` (`اللادقية / اللاذقية`, `أستاذ / استاز`), `ة ↔ ه` (`النوفره / النوفرة`, `قلعه / قلعة`, `حماه / حماة`, `بوظه / بوظة`, `السومريه / السومرية`).
- **Clipped voice-mic openers (first 1–2 chars dropped on mic start):** `سن ← أحسن`, `ضل ← أفضل`, `بد ← بدي`, `عط ← عطيني`, `ين ← وين`, `كي ← كيف`, `ف ← في`, `شو قات ← شو أوقات`.
- **Levantine attached proclitics:** `عالشام`, `بالشام`, `عالشهبا`, `عأرواد`, `عبصرى`, `عتدمر`, `بحلب`, `بدمشق`, `بلاذقية`, `بطرطوس`, `للبيك`.

### Category 4 — City Nicknames, Old-vs-New Names & Local Micro-Neighborhoods *(Target: 150–200 entries across all 14 governorates)*
- **Governorate & city nicknames:** `الشام / الفيحاء / مدينة الياسمين → دمشق`, `الشهباء → حلب`, `أم النواعير / أبو الفداء → حماة`, `أم الحجارة السود / ابن الوليد → حمص`, `عروس الساحل → اللاذقية`, `حوران → درعا`, `جبل العرب / جبل حوران → السويداء`, `الجزيرة → الحسكة`, `ديريك → المالكية`, `الطبقة ↔ الثورة`, `مدينة السلام ↔ البعث (القنيطرة)`.
- **Micro-neighborhoods, squares & famous streets** (mapped to canonical `governorate_id` + `neighborhood_id`):
  - **Damascus:** `دمشق القديمة`, `باب توما`, `باب شرقي`, `القيمرية`, `ساروجة`, `الشاغور`, `الميدان`, `الجزماتية`, `الصالحية`, `المهاجرين`, `الشعلان`, `أبو رمانة`, `المالكي`, `الحمراء`, `الروضة`, `المزة`, `كفرسوسة`, `البرامكة`, `جسر الرئيس`, `الربوة`, `دمر`, `مشروع دمر`, `باب مصلى`, `الحريقة`, `البزورية`, `العصرونية`, `جوبر`.
  - **Aleppo:** `العزيزية`, `السليمانية`, `الموكامبو`, `شارع الإكسبريس`, `الجميلية`, `الجديدة`, `السبيل`, `الفرقان`, `حلب الجديدة`, `الحمدانية`, `ساحة سعد الله الجابري`, `ساحة فرحات`, `ساحة الحطب`, `الميريديان`, `شهباء الجديدة`.
  - **All other 12 governorates:** `شارع الحمرا`, `باب السباع`, `الوعر`, `وادي النضارى`, `الحاضر`, `السوق الطويل`, `العليليات`, `الكورنيش الغربي`, `الكورنيش الجنوبي`, `الزراعة`, `الأميركان`, `مشروع صليبة`, `أوغاريت`, `الشيخ ضاهر`, `مرفأ أرواد`, `البلدة القديمة بطرطوس`, `الكورنيش البحري`, `شارع التكايا (دير الزور)`, `القامشلي (الوسطى / الكورنيش / السياحي)`, `ساحة الكرامة (السويداء)`, `بصرى القديمة`, إلخ.

### Category 5 — Traveler Intent & Colloquial Phrasing Across All 6 Syrian Dialects *(Target: 80–120 phrases)*
Map how Syrians naturally phrase each core intent across **Damascene, Aleppine, Coastal, Central, Southern, and Eastern** dialects:
- **Directions / Access:** `كيف بروح ع...`, `كيف بطلع ل...`, `وين صاير...`, `من وين باخد سرفيس...`, `قديش / شقد بعيد عن...`, `بيمشي حالها مشي؟`
- **Dining / Hangout:** `وين بقدر آكل...`, `شو أطيب / أزكى...`, `بدي قعدة حلوة / رايقة`, `في سيران قريب؟`, `بدي كزدورة مسائية`, `مكان للعيلة بلا أرجيلة`
- **Stays & Utilities:** `في كهربا 24 / طاقة شمسية / أمبيرات / مولدة؟`, `في مي سخنة؟`, `الدفع كاش عند الوصول؟`, `السيارة بتفوت عالزقاق ولا مشي؟`
- **Crowds & Timing:** `إيمتى / أيمتى أخف زحمة؟`, `بيفتح الجمعة؟`, `مفتوح اليوم ولا مرمم / مسكر؟`
- **Complaints & Pricing:** `زاد عليي الفاتورة`, `غالي كتير / استغلال`, `وين بشتكي / رقم لبيك`, `بالقديم ولا بالجديد (الليرة)؟`

### Category 6 — Activities, Leisure, Crafts & Cultural Vocabulary *(Target: 60–90 entries)*
- Outdoor & leisure: `سيران` (Syrian family picnic!), `كزدورة` (evening stroll), `مشوار`, `طلعة جبل / طلعة بحر`, `هايكنغ / مسير جبلي`, `تخييم / كامبنغ`, `رصد نجوم`, `ركوب خيل / إسطبل`, `سباحة / شاليه / قارب لأرواد`, `دراجات`, `ركض / ماراثون`.
- Culture & crafts: `حكواتي`, `قدود حلبية`, `موشحات`, `طرب`, `عود`, `دار الأوبرا`, `مسرح`, `معرض`, `صابون الغار`, `البروكار الدمشقي`, `الموزاييك والصدف`, `الزجاج المنفوخ`, `النحاسيات / التطريق`, `نجارة النواعير`, `الطباعة بالقوالب (البصمة)`, `السدو`, `حفر البازلت`, `الكاراكوز والعواظ (خيال الظل)`, `الوردة الشامية (المراح)`.

### Category 7 — Practical Logistics, Currency (2026 SYP Redenomination), Telecom & Safety Terms *(Target: 50–70 entries)*
- Currency & payments: `ليرة قديمة / ليرة جديدة / حذف صفرين`, `مصاري`, `كاش / نقدي`, `فراطة`, `صرافة / تصريف`, `حوالة`, `بطاقة ما بتشتغل`.
- Telecom & power: `سيرياتيل`, `MTN`, `شريحة / خط`, `نت / واي فاي`, `طاقة شمسية`, `أمبيرات`, `مولدة`, `ليدات`.
- Borders, visas & safety: `معبر نصيب`, `معبر المصنع`, `فيزا عند الوصول`, `مطار دمشق`, `مطار حلب`, `لبيك 011137`, `إسعاف 110`, `شرطة 112`, `إطفاء 113`, `مخلفات حرب / ألغام`.

### Category 8 — Arabizi (`2/3/5/6/7/8/9`) & EN/FR/TR Transliteration Variants *(Target: 100–150 entries)*
Pair canonical Syrian places, dishes, and venue nouns with real diaspora/WhatsApp Arabizi spellings:
- Places: `7alab`, `dimashq / sham`, `7oms`, `7ama`, `ma3lula`, `3afrin`, `qal3et el 7osn`, `qal3et sala7 el din`, `bab tuma`, `bab shar2i`, `al 7amidiyeh`, `2asiyun`, `arwad`, `bosra`, `sweida / suwayda`, `latakia / lad2iyeh`, `tartus / tartous`, `deir el zor`, `qamishli`.
- Food & venues: `2ahwet el nawfara / nofara`, `bakdash`, `batrosh / batrash`, `kibbeh / kebbe`, `shawarma`, `falafel`, `fatteh / tas2iyeh`, `ma2dous`, `7alawet el jeben`, `sh3aybiyat`, `mamouniyeh`, `m7ammara`, `shakriyeh`, `yabra2`, `7ammam`, `sou2 / souq`, `otil / hotel`, `servis`, `sayran`, `kazdura`.

### Category 9 — Homonym & Disambiguation Traps *(Target: 20–30 entries)*
Explicit pairs the system must **never confuse** (with clear bilingual disambiguation notes):
- `بصرى الشام (درعا، سوريا)` ≠ `البصرة (العراق)`
- `جزيرة أرواد (طرطوس)` ≠ `اللاذقية`
- `نواعير حماة (حماة)` ≠ `حمص`
- `قلعة الحصن (حمص)` ≠ `حماة`
- `قلعة صلاح الدين (اللاذقية)` ≠ `قلعة حلب` ≠ `قلعة القاهرة`
- `خان أسعد باشا (دمشق القديمة)` ≠ `خان أسعد باشا (حماة)`
- `قصر العظم (دمشق)` ≠ `قصر العظم / متحف حماة (حماة)`
- `الجامع الأموي الكبير (دمشق)` ≠ `الجامع الأموي الكبير (حلب)`
- `تدمر (حمص، سوريا)` ≠ `البتراء (الأردن)`
- `حمص (المحافظة/المدينة)` ≠ `حمص (الطعام / مسبحة / فتة)`
- `دير الزور (محافظة)` ≠ `دير (دير مسيحي)`
- `معلولا / نواعير حماة / أرواد / أوغاريت / إيبلا / أفاميا` = **قائمة مؤقتة لليونسكو** (ليست ضمن المواقع الستة المسجلة نهائياً بعد)

---

## 4. Machine-Readable YAML Schema (`syrian_lexicon_and_aliases_v1.yaml`)

Use this exact structure so our engineering pipeline can **validate and auto-load 100% of your entries directly into `arabic_normalizer.py`, `lexicons.py`, and `catalog_fts`**:

```yaml
schema_version: "1.0.0"
dataset_name: "syrian_lexicon_and_aliases_v1"
generated_at: "2026-12-26"
expires_at: "2027-12-26"
media_policy: "link_only_no_rehost"

entries:
  - id: lex_food_batrash
    category: food_dish # food_dish | venue_head_noun | stt_orthographic | neighborhood_nickname | intent_phrase | activity_craft | logistics_currency | arabizi | homonym_trap
    canonical_ar: "البطرش الحموي"
    canonical_en: "Hama Batrash"
    target_table: dishes # places | dishes | historic_hammams | evening_zones | pullman_terminals | souqs_and_khans | stays_v2 | city_transit_routes | nationwide
    target_slug: null # optional exact DB slug if 1-to-1
    governorate: Hama # canonical 14 governorates or "National"
    region_cluster: central # damascene | aleppine | coastal | central | southern | eastern | msa | nationwide
    dialect_variants_ar:
      - "الباطرش"
      - "باطرش"
      - "بطرش"
      - "البطرش"
      - "باطرش حموي"
    stt_variants_ar:
      - "الباطرش الحموي"
      - "بطرش حماه"
    arabizi_variants:
      - "batrash"
      - "batrosh"
      - "al batrash"
    en_fr_tr_variants:
      - "Batrash"
      - "Hama Batrosh"
    intent_hint: dining_discovery # optional NLU hint
    do_not_confuse_with: null # populated for homonym_trap entries
    notes_ar: "طبق حموي تقليدي من الباذنجان المشوي واللبن والطحينة واللحم المفروم."
    source_urls:
      - "https://syrian.zone/recipes"
    source_attribution: "syrian.zone / Wasfatna (MIT); Arabic Wikipedia"
    trust_tier: verified_t2
    verification_status: source_verified
```

---

## 5. Mandatory Hygiene Gate (Must Pass Before Delivery)
1. **Canonical spelling:** Strictly `"aleppine"` (zero `"aleppian"`).
2. **Canonical governorates:** Exactly the 14 canonical names (`Damascus`, `Rif Dimashq`, `Aleppo`, `Homs`, `Hama`, `Latakia`, `Tartus`, `Idlib`, `Daraa`, `As-Suwayda`, `Quneitra`, `Deir ez-Zor`, `Raqqa`, `Al-Hasakah`) or `"National"`.
3. **Zero PII:** Zero personal Syrian mobile numbers (`+963 9...`, `09...`) except official verified hotlines (`011137`, `+963934137137`).
4. **Zero raw HTML / script tags** and **`yaml.safe_load` clean**.
5. **Open-source compliance:** `link_only_no_rehost`, cite `syrian.zone` / `Wasfatna (MIT)` / `OSM (ODbL)` / `Wikipedia (CC-BY-SA)` cleanly.
6. **Bonus deliverable (high value):** Include `50` new spoken/slang test queries in `voice_recall_p5_additions.jsonl` (using words from your pack like `الباطرش`, `سيران`, `كزدورة`, `أمبيرات`, `شعيبيات`, `تسقية`, `2ahwet el rawda`) so we can immediately test our engine's recall jump!
