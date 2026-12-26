# Cross-Governorate Parity Audit & Missing-Content Forecast (Batch P3 Curation Plan)

> **Core Method (Archetype Parity Forecasting):** Whenever a real Syrian tourism archetype exists in one governorate (e.g., *Hammam al-Suq / popular bathhouse* in Hama, *Pullman bus terminal* in Damascus, *covered souq & khan* in Aleppo, *mosaic museum* in Suwayda, *walking tour* in Tartus), we expect **geography- and history-appropriate equivalents across the other 13 governorates**.
> This audit was computed directly against the live 30-folder offline SQLite database (`syria_tourism_offline.sqlite`, `2.95 MB` / `476 KB zstd`) and `data/content/` YAML packs.

---

## 1. Live 14-Governorate Coverage Matrix (Current Baseline)

| Governorate | Places | Culinary Dist. | Coffee / Eve | Faith Sites | Med Logist. | Stays (v1+v2) | Transit Routes | Trails | Activities | Cult. Events | Rich Stories | Walking Tours |
| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| **Damascus** | 42 | 8 | 7 | 14 | 7 | 52 | 39 | 5 | 11 | 17 | 1 | 3 |
| **Aleppo** | 50 | 8 | 6 | 10 | 3 | 23 | 24 | 7 | 8 | 11 | 1 | 1 |
| **Homs** | 49 | 6 | 4 | 7 | 5 | 16 | 11 | 8 | 7 | 6 | 1 | 1 |
| **Hama** | 40 | 5 | 4 | 5 | 2 | 6 | 35 | 6 | 5 | 5 | **0** | 1 |
| **Latakia** | 41 | 6 | 4 | 4 | 3 | 22 | 10 | 10 | 10 | 5 | 1 | 1 |
| **Tartus** | 20 | 5 | 4 | 4 | 2 | 18 | 15 | 8 | 8 | 4 | **0** | 1 |
| **Rif Dimashq** | 13 | 4 | 5 | 8 | 2 | 14 | 6 | **0*** | **0*** | 6 | **0** | **0** |
| **Idlib** | 29 | 3 | 3 | 5 | 2 | 4 | 8 | 6 | 5 | 4 | **0** | **0** |
| **Daraa** | 18 | 3 | 3 | 5 | 2 | 2 | 8 | 5 | 5 | 4 | 1 | **0** |
| **As-Suwayda** | 23 | 3 | 3 | 6 | 1 | 2 | 6 | 6 | 5 | 4 | **0** | 1 |
| **Deir ez-Zor** | 19 | 3 | 3 | 4 | **0** | 3 | 4 | 5 | 5 | 4 | **0** | **0** |
| **Raqqa** | 25 | 3 | 2 | 3 | **0** | 3 | 7 | 5 | 5 | 3 | **0** | **0** |
| **Al-Hasakah** | 18 | 3 | 2 | 4 | 1 | 4 | 7 | 6 | 5 | 3 | **0** | **0** |
| **Quneitra** | 11 | 2 | 2 | 2 | **0** | 1 | 5 | 3 | 3 | 2 | **0** | **0** |

> **\*Engineering Bug Spotted During Audit (Not a Curation Gap):** `nature_trails` (`10` rows) and `activities` (`7` rows) actually exist for Rif Dimashq, but were stored under `governorate_id = 'rural damascus'` instead of canonical `'rif_dimashq'` (similarly `official_accounts` has `rural-damascus`, `deir-ez-zor`, `sweida`, `hasakah`). Normalizing `_gov_to_id` in `search_geo/sqlite_builder.py` unlocks all 17 Rif Dimashq records immediately.

---

## 2. Archetype Parity Forecast — 11 Confirmed Gaps to Curate (Batch P3)

### Gap 1 — Historic Public Hammams / Popular Bathhouses (`حمامات السوق / الحمامات التراثية`) · **PRIORITY P0**
- **Current state:** Only **1** standalone hammam across all of Syria (`حمام الدرويشية "حمام الشواف"` in Hama). **ZERO** in Damascus, Aleppo, Homs, Latakia, Tartus, Idlib, Daraa, or Suwayda (ancient Roman bath ruins in Serjilla/Shahba are ruins, not operating/historic urban bathhouses).
- **Forecasted Missing (`Target: 30–40 records` → Folder `31: historic_hammams_v1.yaml`):**
  - **Damascus (`8–12`):** حمام نور الدين الشهيد (البزورية)، حمام الملك الظاهر، حمام بكري (العمارة)، حمام القيشاني، حمام الورد، حمام أمونة، حمام السلسلة، حمام الناصري، حمام الخياطين.
  - **Aleppo (`6–8`):** حمام يلبغا الناصري (مقابل القلعة)، حمام النحاسين، حمام السلطان، حمام باب الأحمر، حمام الجوهري، حمام برم، حمام اللبابيدية.
  - **Homs (`3–4`):** حمام العثماني، حمام الباشا، حمام المسدي، حمام الصغير.
  - **Hama (`2–3`):** حمام الأسعدية، حمام السلطان (بجانب حمام الدرويشية).
  - **Latakia / Jableh / Tartus / Idlib / Daraa / Suwayda / Rif Dimashq:** Documented Ottoman/Mamluk bathhouses.
- **Required fields:** `operational_status` (`active_traditional | heritage_architecture_only | under_restoration | needs_field_check`), `gender_schedule_note_ar/en` (always `needs_field_check` — men's vs women's hours vary!), `architecture_era`, `etiquette_ar/en`, `contextual_header_ar/en`.

### Gap 2 — Intercity Pullman Terminals & Central Microbus Hubs (`الكراجات ومحطات البولمان`) · **PRIORITY P0**
- **Current state:** Only `Damascus (1)`, `Daraa (2)`, `Latakia (1)` have terminal records; **`11/14` governorates have `0` bus-terminal POIs!**
- **Forecasted Missing (`Target: 35–45 records`, `14/14` govs → Folder `32: transit_terminals_and_hubs_v1.yaml`):**
  - **Damascus:** كراج السومرية (الجنوب/الساحل/لبنان)، كراج القابون/حرستا (الشمال/حمص/حماة/حلب)، كراج العباسيين، كراج الست، موقف البرامكة، موقف جسر الرئيس.
  - **Aleppo:** كراج الراموسة، كراج هنانو، كراج سيف الدولة.
  - **All other 12 governorates:** Primary Pullman coach terminal(s) + rural microbus hubs (`destination_governorates[]`, `lat/lon`, `operating_window`, `ticket_booking_note_ar/en`, `needs_field_check` for fares).

### Gap 3 — National, Regional & Folk Museums (`المتاحف الوطنية والشعبية ومتاحف الفسيفساء`) · **PRIORITY P1**
- **Current state:** **`5/14` governorates at `0`** (**Al-Hasakah, Daraa, Quneitra, Raqqa, Rif Dimashq**) and thin (`1–2`) in **Latakia, Aleppo, Homs, Deir ez-Zor**.
- **Forecasted Missing (`Target: 25–35 records`, `14/14` govs → Folder `33: museums_and_heritage_houses_v1.yaml`):**
  - National/Archaeological Museums (Damascus National, Aleppo National, Daraa/Bosra, Hama Azm Palace, Homs, Latakia, Tartus Cathedral, Maarat al-Numan Mosaic Museum, Suwayda & Shahba Mosaic, Deir ez-Zor, Raqqa, Palmyra) + Folk/Specialty Museums (Calligraphy Museum, Al-Bimaristan al-Nuri Museum of Medicine & Science, Maktab Anbar, Beit Achiqbash).
  - **Must tag** `open_or_restoration_status` honestly (`needs_field_check`).

### Gap 4 — Living Artisan Workshops & Regional Crafts (`الحرف اليدوية وورشات التراث الحي`) · **PRIORITY P1**
- **Current state:** Strong in Damascus (`15`) & Aleppo (`12`), but **`0–1` in `8/14` governorates** (`Latakia: 0`, `Quneitra: 0`, `Hama: 1`, `Homs: 1`, `Daraa: 1`, `Deir ez-Zor: 1`, `Raqqa: 1`, `Al-Hasakah: 1`).
- **Forecasted Missing (`Target: 40–55 records`, `14/14` govs → Folder `34: crafts_souqs_and_khans_v1.yaml`):**
  - **Hama:** Noria wooden wheel carpentry, traditional cotton block-printing (*Al-Basma*), handloom textiles.
  - **Homs:** Silverwork, *ablaq* stonework, woodcraft, traditional *Halawat al-Jibn* making.
  - **Latakia / Tartus (Arwad):** Traditional wooden boatbuilding on Arwad Island, silk & olive-oil presses (Drekish/Qadmus/Kassab), maritime shellcraft.
  - **As-Suwayda / Daraa:** Black basalt stone carving, Haurani wool weaving/rugs, traditional grape molasses (*dibs*) & straw craft.
  - **Deir ez-Zor / Raqqa / Al-Hasakah:** Euphrates & Jazira *Sadu* weaving, pottery, traditional silver/leatherwork.

### Gap 5 — Specialized Heritage Souqs & Historic Khans (`الأسواق المتخصصة والخانات التراثية`) · **PRIORITY P1**
- **Current state:** Thin (`1–2`) in **Deir ez-Zor (`1`), Rif Dimashq (`1`), Tartus (`1`), As-Suwayda (`2`), Daraa (`2`)**.
- **Forecasted Missing (`Target: 30–40 records` inside Folder `34`):** Covered trade souqs (*Souq al-Sagha, al-Attarin, al-Buzuriyah, al-Nahhasin, al-Muqabba* in Homs, *Souq al-Tawil* in Hama, Old Souqs of Latakia/Jableh/Tartus/Deir ez-Zor/Qamishli) + Ottoman/Mamluk *khans* (Khan As'ad Pasha, Khan Sulayman Pasha, Khan Rustum Pasha in Hama, Khan al-Wazir/al-Jumruk in Aleppo, Khan al-Dakakin in Tartus).

### Gap 6 — Vernacular Heritage Houses & Regional Architecture (`البيوت التراثية والعمارة الإقليمية`) · **PRIORITY P1**
- **Current state:** `0–1` in **Al-Hasakah, Daraa, Quneitra, Idlib, As-Suwayda, Rif Dimashq, Tartus**.
- **Forecasted Missing (`Target: 25–35 records` inside Folder `33`):** Showcasing Syria's distinct architectural archetypes — Damascene courtyard houses (*Beit Nizam, Maktab Anbar*), Aleppine carved-stone mansions (*Beit Ghazaleh, Beit Wakil*), Homs *ablaq* mansions (*Qasr al-Zahrawi*), Hama riverfront palaces (*Beit al-Kilani*), Hauran/Suwayda **black-basalt corbelled homes**, and northern/central **beehive mudbrick dome villages (`بيوت القباب الطينية`)** (Aleppo/Hama/Homs/Idlib countryside).

### Gap 7 — Regional Dishes, Sweets & Iconic Historic Cafes Parity (`المطبخ الساحلي والفراتي والمقاهي العريقة`) · **PRIORITY P1**
- **Current imbalance in `dishes` (`122` total):** `southern: 26`, `damascene: 17`, `aleppine: 10`, `central: 9`, `eastern: 8`, **`coastal: 5` (severely under-represented!)**.
- **Current imbalance in historic cafes/sweets:** `0` traditional cafes in **Deir ez-Zor, Quneitra, Raqqa**; `0` sweets entries in **As-Suwayda, Quneitra** (`1` in Tartus).
- **Forecasted Missing (`Target: 40–50 dishes + 25–30 iconic cafes/sweets` → Folder `35: regional_dishes_cafes_sweets_v2.yaml`):**
  - **Coastal (`+15` dishes):** مكمور، شنكليش ساحلي، كشك، سمكة حرة، فطاير بقلة، جزرية، تمرية، ملوخية ساحلية، عجة، مكدوس ساحلي.
  - **Eastern / Jazira (`+12` dishes):** ثريد ديري، كليجة فراتية، فورة، سمك فراتي مشوي، مقلوبة جزرية، قلية، خبز التنور.
  - **Aleppine / Central / Southern sweets & breakfast staples** + historic multi-decade coffeehouses (Al-Nofara, Al-Rawda, Citadel/Khan cafes, Orontes/Euphrates/Corniche traditional tea houses).

### Gap 8 — Curated Walking & Driving Micro-Tours (`جولات المشي والقيادة`) · **PRIORITY P1**
- **Current state:** Only `9` tours across `6` governorates — **`0` tours in `8` governorates!**
- **Forecasted Missing (`Target: +14–18 tours` → Folder `36: walking_and_driving_tours_v4.yaml`):**
  - Fill all `8` missing governorates first: **Rif Dimashq** (Maaloula–Saidnaya–Bloudan), **Daraa** (Bosra Roman basalt loop), **Idlib** (Dead Cities loop), **Deir ez-Zor** (Euphrates heritage loop), **Raqqa** (Abbasid walls & Bab Baghdad), **Al-Hasakah / Qamishli** (Jazira multicultural walk), **Quneitra** (Golan scenic loop), plus **thematic loops** in Damascus & Aleppo (Food Crawl, Specialty Coffee Walk, Hammam & Souq Heritage Walk, Pluralistic Faith Walk).

### Gap 9 — Under-Represented Stays & Rural/Eco-Guesthouses (`الإقامة الريفية والبيئية`) · **PRIORITY P2**
- **Current imbalance in `stays_v2`:** Strong in Damascus (`39`), Latakia (`20`), Aleppo (`17`), Tartus (`16`), Homs (`12`), Rif Dimashq (`12`), but **severely thin in `8` governorates:** **Quneitra (`1`), Daraa (`2`), As-Suwayda (`2`), Deir ez-Zor (`3`), Raqqa (`3`), Hama (`4`), Idlib (`4`), Al-Hasakah (`4`)**.
- **Forecasted Missing (`Target: +45–60 stays` → Folder `37: stays_rural_and_regional_v3.yaml`):** Focus strictly on those 8 thin governorates (guesthouses, rural farm stays, eco-camps, modest budget hotels) with `power_24h_solar`, `pay_on_arrival_cash`, `family_suitable`, and `needs_field_check`.

### Gap 10 — Practical Traveler Services & Rural Health Logistics (`الصرافة والاتصالات والطوارئ الصحية`) · **PRIORITY P2**
- **Current gaps:**
  - `medical_logistics` has **`0` records** in **Deir ez-Zor, Raqqa, Quneitra** (missing desert heat-stroke, rural travel-health, and regional public-hospital logistics playbooks!).
  - Zero structured records for **licensed currency-exchange hubs (`شركات الصرافة المرخصة`)** (specifically failed `sb_adv_011`!), **mobile SIM/data kiosks (`Syriatel / MTN`)**, and **24h public emergency hospital references** per governorate.
- **Forecasted Missing (`Target: 35–45 records`, `14/14` govs → Folder `38: traveler_practical_services_v1.yaml`):** Strictly `T1/T2` reference-only (no live exchange rates, no personal mobile numbers, `needs_field_check` on hours).

### Gap 11 — Rich Multi-Dialect Stories (`places_core.yaml`) + Faith Parity Nuances · **PRIORITY P2**
- **Current state:** Only **`5` rich editorial places** (`9/14` governorates have `0` multi-dialect stories + EXIF-free WebP thumbnails!).
- **Faith parity gaps to enrich in `faith_sites`:** Add **Ismaili heritage** (Salamiyah in Hama, Masyaf, Qadmus in Tartus), **Armenian heritage** (Kassab in Latakia, Al-Jdeideh in Aleppo), and **Islamic heritage in As-Suwayda** (currently `0` Islamic entries in `faith_sites` for As-Suwayda).
- **Forecasted Missing (`Target: +35–45 rich places` across all 14 govs → Folder `39: rich_places_multidialect_v2.yaml`)** with `msa` + local dialect cluster + `english` narratives and `≤40 KB` CC/PD WebP images.

---

## 3. Recommended Curation Execution Order (Batch P3)

| Sub-Batch | Drive Folder | File | Target Records | Fixes Immediately |
| :---: | :---: | :--- | :---: | :--- |
| **P3a** | `31` | `historic_hammams_v1.yaml` | `30–40` | *"حمامات السوق بالشام"* + Aleppo/Homs/Hama/Coastal bathhouses |
| **P3b** | `32` | `transit_terminals_and_hubs_v1.yaml` | `35–45` | `11/14` governorates currently missing Pullman/microbus terminals |
| **P3c** | `33` | `museums_and_heritage_houses_v1.yaml` | `50–70` | `5/14` govs missing museums + vernacular houses (basalt, ablaq, beehive domes) |
| **P3d** | `34` | `crafts_souqs_and_khans_v1.yaml` | `70–95` | `8/14` govs missing living crafts + covered souqs & historic khans |
| **P3e** | `35` | `regional_dishes_cafes_sweets_v2.yaml` | `65–80` | Coastal (`5` dishes!) & Eastern dish deficit + iconic traditional cafes |
| **P3f** | `36` | `walking_and_driving_tours_v4.yaml` | `14–18` tours | `8/14` governorates currently at `0` walking/driving tours |
| **P3g** | `37`–`39` | Stays thin-govs + Practical Services + Rich Multi-Dialect Stories | `120–150` | Thin stays (`1–4` in 8 govs), SIM/exchange/rural health, rich dialect stories + WebP |
| **P3h** | `40` | `unique_governorate_icons_v1.yaml` | `45–60` | **Signature / Unique-to-Here landmarks per governorate** + explicit disambiguation against minor claims & look-alikes |

*(All standard Batch P0–P2 hygiene rules remain mandatory: canonical `"aleppine"`, zero personal mobile PII, zero invented hours/prices/schedules, contextual AR/EN headers on 100% of records, `needs_field_check` on volatile fields, and `link_only_no_rehost`.)*

---

## 4. Half 2 of Parity — Governorate-Signature "Unique-to-Here" Icons (`Folder 40: unique_governorate_icons_v1.yaml`)

Complementing shared national archetypes (Section 2), every Syrian governorate holds **signature landmarks or cultural phenomena that are uniquely iconic to that area** — even when smaller secondary examples exist elsewhere (e.g., **Hama's monumental wooden Norias** vs. smaller Orontes wheels in rural Idlib/Homs). Curating these explicitly prevents cross-governorate confusion and enriches storytelling.

### 4.1 All 14 Governorates — Signature Icons & Mandatory Disambiguation

| Governorate | Signature "Unique-to-Here" Icons (`أيقونات متفردة`) | Secondary Claims / Mandatory Disambiguation |
| :--- | :--- | :--- |
| **Damascus** | **Umayyad Mosque (705–715 CE)**, **Straight Street (`الشارع المستقيم`)**, **Souq al-Hamidiyah + Bakdash pounded Arabic ice cream (1895)**, **Al-Bimaristan al-Nuri (1154 CE)**, **Damask Brocade (`البروكار الدمشقي`)** | Umayyad Mosque of Damascus ≠ Great Mosque of Aleppo |
| **Rif Dimashq** | **Maaloula** (living Western Neo-Aramaic language & cliff gorge), **Deir Mar Mousa al-Habashi** (desert cliff frescoes), **Bloudan/Zabadani** highland plateau, **Ain al-Fijah / Wadi Barada** | Maaloula is UNESCO **Tentative List** (not yet inscribed) |
| **Aleppo** | **Citadel of Aleppo**, **Al-Madina Covered Stone Souqs** (historically world's longest ~13 km covered bazaar), **Aleppo Laurel Soap (`صابون الغار`)**, **Qudud Halabiyah (`القدود الحلبية` UNESCO ICH)**, **St. Simeon Stylites (`قلعة سمعان`)** | Citadel of Aleppo ≠ Qal'at Salah al-Din (Latakia) |
| **Homs** | **Palmyra / Tadmur** (Queen Zenobia desert oasis metropolis), **Krak des Chevaliers (`قلعة الحصن`)**, **Um al-Zinnar Church**, **Qasr al-Hayr al-Sharqi** | Palmyra (Syria) ≠ Petra (Jordan); Krak des Chevaliers is in **Homs**, NOT Hama |
| **Hama** | **Monumental Wooden Norias on the Orontes (`نواعير حماة` — Al-Muhammadiya ~21m)**, **Apamea (`أفاميا` — 1.85 km spiral-fluted colonnade)**, **Masyaf** (historic Ismaili castle), **Shaizar Castle**, **Al-Batrash (`البطرش الحموي`)** | Smaller historical/modern waterwheels exist along the Orontes into rural Idlib/Homs, **but monumental wooden norias are uniquely Hama's signature (never Homs)**; Norias & Apamea are UNESCO Tentative List |
| **Latakia** | **Ugarit (`أوغاريت`)** — world's oldest cuneiform alphabet (~1400 BCE) & oldest surviving musical notation (Hurrian Hymn #6), **Qal'at Salah al-Din** (rock-cut needle trench), **Kassab & Al-Furluq forests**, **Slenfeh** | Qal'at Salah al-Din (Latakia) ≠ Cairo Citadel; **Arwad Island is Tartus, NOT Latakia** |
| **Tartus** | **Arwad Island (`جزيرة أرواد`)** — **Syria's ONLY inhabited Mediterranean island** + wooden boatbuilding, **Amrit (`عمريت`)** sunken Phoenician temple & rock-cut stadium, **Al-Marqab** black-basalt Hospitaller fortress, **Safita White Tower** | Arwad is **Tartus** (never Latakia); UNESCO Tentative List |
| **Idlib** | **Ebla (`إيبلا`)** (~17,000 Bronze Age royal tablets), **Dead Cities** flagship basilicas (**Qalb Lozeh** proto-Romanesque twin towers, **Serjilla**, **Al-Bara**), **Maarat al-Numan Mosaic Museum** | Dead Cities span **Idlib & Aleppo**; Ebla is UNESCO Tentative List; verify museum conservation status (`needs_field_check`) |
| **Daraa** | **Bosra al-Sham (`بصرى الشام`)** — world's best-preserved 2nd-c. black-basalt Roman Theater inside an Ayyubid fortress, **Al-Omari Mosque**, **Tell Shihab basalt waterfalls & Yarmouk canyon** | **Bosra al-Sham (Daraa, Syria) ≠ Basra (Iraq)** |
| **As-Suwayda** | **Shahba (`فيليبوبوليس`)** planned Roman city & myth mosaics, **Qanawat** basalt acropolis, **Salkhad Volcanic Crater Castle**, **Jabal al-Arab black-basalt corbelled architecture**, **Al-Qrayya Sultan Pasha al-Atrash heritage** | Volcanic basalt highlands; verify museum/site hours (`needs_field_check`) |
| **Quneitra** | **Golan volcanic basalt plateau viewpoints**, **Jubata al-Khashab forest reserve**, **Historic Quneitra heritage** | Always include clear buffer-zone / permit / access advisory (`needs_field_check`) |
| **Deir ez-Zor** | **Dura-Europos (`دورا أوروبوس`)** (*"Pompeii of the Syrian Desert"* — earliest house-church & painted ancient synagogue side by side), **Mari (`ماري`)** Bronze Age kingdom, **Halabiya & Zalabiya** Euphrates fortresses, **Historic Suspension Bridge (`الجسر المعلق`)** heritage icon | Mari & Dura-Europos are UNESCO Tentative List; mark bridge/site conservation status honestly (`needs_field_check`) |
| **Raqqa** | **Abbasid Capital of Harun al-Rashid (`الرافقة` & Bab Baghdad)**, **Qal'at Ja'bar (`قلعة جعبر`)** dramatic island-peninsula fortress in Lake Assad, **Resafa (`الرصافة / سيرجيوبوليس`)** shimmering gypsum-stone steppe city, **Qasr al-Banat** | Raqqa-Rafiqah is UNESCO Tentative List; verify site access (`needs_field_check`) |
| **Al-Hasakah** | **Tell Mozan (`أوركيش`)** Hurrian royal capital & unique subterranean *Abi* ritual shaft, **Tell Halaf** (namesake of Halaf culture), **Tell Brak** (Eye Temple), **Qamishli** multicultural Syriac/Kurdish/Arab/Armenian heritage | Mark archaeological dig/access status honestly (`needs_field_check`) |

### 4.2 Copy-Paste Schema Template (`unique_governorate_icons_v1.yaml`)
```yaml
id: icon_hama_norias_orontes
name_ar: "نواعير حماة على نهر العاصي"
name_en: "Monumental Wooden Norias of Hama on the Orontes"
governorate: Hama
region_cluster: central
lat: 35.1342
lon: 36.7519
uniqueness_scope: governorate_signature # syria_unique | governorate_signature | regional_archetype
icon_category: hydraulic_engineering_landmark # archaeological | living_language | island | hydraulic_engineering_landmark | fortress | culinary_icon | craft_ich | geological
unesco_status: tentative # inscribed | tentative | ich | none
why_unique_ar: "تُعدّ حماة الموطن الأيقوني الوحيد في سوريا لشبكة الدواليب المائية الخشبية العملاقة (أكبرها الناعورة المحمدية بقطر نحو 21 متراً) التي تدور بقوة جريان نهر العاصي."
why_unique_en: "Hama is Syria's signature home of monumental wooden waterwheels (up to ~21 m diameter at Al-Muhammadiya) driven purely by the Orontes River current."
secondary_claims_note_ar: "توجد نواعير أو دواليب مائية أصغر تاريخياً أو حديثاً على امتداد العاصي نحو ريف إدلب (جسر الشغور/دركوش) أو ريف حمص، لكنها لا تضاهي حجم وشبكة وهوية نواعير حماة التراثية."
secondary_claims_note_en: "Smaller historical or modern wheels exist elsewhere along the Orontes (e.g., rural Idlib/Jisr al-Shughur or Homs countryside), but Hama alone holds the monumental heritage noria network."
do_not_confuse_with_ar: "ليست في حمص، وليست مسجلة نهائياً بعد ضمن مواقع اليونسكو الستة (مدرجة على القائمة المؤقتة منذ 1999)."
do_not_confuse_with_en: "Located in Hama (never Homs); on the UNESCO Tentative List since 1999 (not yet inscribed)."
contextual_header_ar: "أيقونة متفردة لمحافظة حماة: نواعير حماة الخشبية على نهر العاصي — معلم هندسي وتراثي فريد بحماة (وليس حمص)."
contextual_header_en: "Signature unique icon of Hama Governorate: Monumental wooden Norias on the Orontes River (in Hama, never Homs)."
trust_tier: canonical_t1
verification_status: source_verified
verified_at: "2026-12-25"
expires_at: "2027-12-25"
source_urls: ["https://whc.unesco.org/en/tentativelists/1291/"]
```

