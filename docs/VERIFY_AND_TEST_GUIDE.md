# Complete Verification, Testing & Try-It Guide (Syria Tourism AI)

Run all commands from `/Users/sam/Documents/GitHub/syria-tourism-model`.

For the automated checks (**Sections 1–2**), you can run everything in one command with:

```zsh
./scripts/verify_all.sh
```

---

## 1. Automated Health & Integrity Checks (~15 seconds)

```zsh
# 1. Full unit + E2E test suite (CPU-only, zero MLX imports)
.venv/bin/python -m pytest tests/ -q

# 2. Validate rich content YAML, 9 tours & 5 EXIF-stripped <=40KB WebP thumbnails
.venv/bin/python -m content.validate data/content

# 3. Verify all 17 MCP tools + Bosra/Labbaik sample calls
.venv/bin/python -m agents.mcp_server.server --self-test

# 4. Validate A2A Agent Card (1-to-1 parity with 17 MCP tools & 6 dialects)
.venv/bin/python -m agents.a2a_gateway.validate_card

# 5. Validate DPO core pairs (PR 2 CI gate)
.venv/bin/python -m training.v2_alignment.validate_dpo data/training/dpo_v2_core.jsonl

# 6. Check PWA JavaScript syntax
node --check web/pwa/app.js web/pwa/offline_sqlite.js web/pwa/offline_map.js web/pwa/sw.js
```

**Expected:**
- `pytest`: **`118 passed`** (`0` failed)
- `content.validate`: exit `0` (all `5` places + `9` tours + `5` WebP SHA-256 hashes valid)
  - *Note:* The `<frozen runpy>:128: RuntimeWarning` is harmless; it just means `content/__init__.py` imported `content.validate` before `-m` ran it.
- MCP `--self-test`: `"tool_count": 17`, `"status": "VERIFIED_UNESCO_INSCRIBED"`, `"sample_labbaik_short_code": "011137"`, `"self_test_passed": true`
- `validate_card`: `"valid": true`, `"skill_count": 17`, `"dialect_cluster_count": 6`, `"errors": []`
- `validate_dpo`: `"ok": true`, `"pairs_checked": 10`, `"errors": []`
- `node --check`: exit `0` (silent)

---

## 2. Check Offline Data Pack (`data/offline_pack/`)

```zsh
.venv/bin/python -m agents.mcp_server.server --call syria_get_pack_manifest --args '{}'
```

**Expected:**
- `live_table_counts`: **`places: 398`**, **`governorates: 14`**, **`unesco_registry: 18`** (`6` inscribed + `12` tentative), **`stays_guide: 33`**, **`stays_v2: 139`**, **`initiatives: 29`**, **`dishes: 122`** (`30` curated + `92` MIT Wasfatna), **`official_accounts: 264`**, **`city_transit_routes: 212`**, **`inter_city_corridors: 64`**, **`culinary_districts: 62`**, **`evening_zones: 52`**, **`faith_sites: 81`**, **`medical_logistics: 30`**, **`nature_trails: 90`**, **`activities: 89`**, **`cultural_events: 78`**, **`verified_contacts: 7`**
- `pmtiles_available: true` (`~44 MB` local `syria.pmtiles`)
- `syria_tourism_offline.sqlite` (`1.57 MB` raw) / `syria_pack_v1.sqlite.zst` (`324 KB` zstd)

---

## 3. Try the Offline-First PWA & Airplane Mode

Download Python for the phone page once (about 15 MB, Docker does it by itself), then start the backend:
```zsh
.venv/bin/python scripts/fetch_phone_python.py
.venv/bin/python -m uvicorn web.api:app --host 127.0.0.1 --port 8765
```

Open **`http://127.0.0.1:8765/`** in Chrome (press `Cmd+Option+I` → Device Toolbar → **Pixel 7 `412×915`** or **iPhone 14 `390×844`**).

| Step | What to Do | What to Expect |
|---|---|---|
| **Sync offline** | Click **«تحميل أوفلاين»** in the top bar | Status pill changes to **«دون إنترنت: أجوبة كاملة»**; IndexedDB stores `city_transit`, `map_geojson`, `syria_sqlite` and `phone_engine`. Then stop the backend, reload, and ask «شو في بتدمر؟»: the answer is the server's own, made on the device |
| **Rate and share answers** | Start the backend with `SYRIA_PWA_ANSWER_LOG_DIR=outputs/shared_answers` (Docker: `/app/shared_answers`), ask «حلبية وزلبية», then tap 👍 or 👎 | The page asks for permission first. After a yes, `python scripts/review_answers.py --dir outputs/shared_answers` lists the question. Without that variable there are no buttons and nothing is collected |
| **Same name in several places** | Ask «قصر العظم», then «شهبا» | «قصر العظم» shows Damascus and Hama with a button for each; a tap answers about that one. «شهبا» answers about the town in As-Suwayda with its ⛔ warning, and offers Aleppo. `pytest tests/test_every_name.py` asks for every place and hotel by its own name |
| **Conditions and plain questions** | Ask «شو بشوف بحلب بيوم واحد؟» and "Things to do in Damascus" | Each place that is closed, damaged or restricted says so, also «جامع حلب الكبير». `pytest tests/test_every_condition.py tests/test_plain_questions.py` checks every such place and 24 plain questions about each governorate |
| **Roads between places** | Ask «كيف بروح من دمشق لحلب؟», then «هل الطريق من حمص لتدمر آمن؟» | Distance, time and the bus station from the records. The second answer starts with what the guide does not know, and says that access to Palmyra is restricted. `pytest tests/test_roads.py` asks for all 64 recorded roads in both directions |
| **History of a landmark** | Ask «شو صار بالجامع الكبير بحلب؟» | Every dated event, newest first, and the date of the last check. The events and their sources are in `data/content/place_histories_v1.yaml`; the newest event about access must agree with the site record, or the pack is not built. `pytest tests/test_place_history.py` |
| **Danger in a whole governorate** | Ask «شو في بالسويداء؟», then «شو في بالرقة؟» | The ⛔ warning about the clashes with its date, and the ⚠️ warning about remnants of war. The text and its sources are in `core/safety/area_advisories.json`. `pytest tests/test_area_warnings.py` compares the warnings with every danger in the records and the histories |
| **Money** | Ask «شو الفرق بين الليرة القديمة والجديدة؟» and "Can I pay by card?" | One fact for the whole country, with the date of the last check. The facts and their sources are in `data/content/traveler_facts_v1.yaml`. «معي ألف ليرة جديدة، وين بتغدى بحمص؟» still finds places to eat |
| **Is it safe?** | Ask «هل دمشق آمنة؟», «شو صار بالشام؟», «هل تدمر آمنة؟» and "Is it safe to travel to Syria?" | The answer begins with «لا أعرف الوضع الأمني اليوم» (or «لا أتابع أخبار اليوم»), then dated facts about the governorate, the official travel advice and where to check. No list of sights. «بدي فندق آمن بدمشق» still finds hotels, under a line that the guide does not know whether they are safe. The facts are in `data/content/traveler_facts_v1.yaml` and end after 30 days. `pytest tests/test_safety_questions.py` asks the same questions about all 14 governorates |
| **Should I go there?** | Ask «بتنصحني سافر لدمشق هالأيام؟», «فيني روح عالرقة؟» and "Should I cancel my trip to Syria?" | The same answer as "Is it safe?", with «فلا أستطيع أن أقول لك هل تذهب أم لا». The sights are one question away: «شو في بدمشق؟». Every word of the message has to be about the trip (`core/nlu/going_there.py`), so «فيني روح عحلب بالقطار؟» and «شو بتنصحني زور بحلب؟» stay ordinary questions. `pytest tests/test_going_there.py` |
| **A trip that is booked** | Ask «عندي رحلة على حلب، أروح ولا أأجل؟» and "I booked a flight to Damascus, should I cancel?" | The same answer as "Should I go there?". «عندي رحلة على حلب، وين بنام؟» still finds hotels. `pytest tests/test_going_there.py` |
| **Arabic in Latin letters** | Ask "halab amne hal2?", "baddi mat3am b 7alab" and "fi nar bl fondo2" | The same answers as for «حلب آمنة هلق؟», «بدي مطعم بحلب» and «في نار بالفندق». `core/ingress/latin_letters.py` compares every word with the Arabic words that the rules know, so no spelling is listed. Names and other languages stay as typed. `pytest tests/test_latin_letters.py`; the 220 messages are in `eval/syria_bench/latin_letters_v1.jsonl` |
| **Other languages and calls for help** | Ask "Mein Hotel brennt", "Мой сын не дышит", «ساعدوني» and "Où manger à Alep ?" | The first line has 110, 112 and 113, also when no rule knows the language. A question in another language is told that the guide knows only English and Arabic. No language is listed: most words of the message are in no English list, no dictionary and no record (`core/ingress/other_languages.py`). "help me find a hotel in Aleppo" still finds hotels, and "best hotels in Aleppo" gets an English answer with the menu on «شامي». `pytest tests/test_other_languages.py` asks 575 messages in 47 languages |
| **English with typing mistakes** | Ask "cheep hotell in damascos", "there is a fier in my hotel" and "is palmyra opne" | The same answer as for "cheap hotel in damascus", "there is a fire in my hotel" and "is palmyra open". No mistake is listed: a word that no list and no record has is compared, letter by letter, with the words that the rules look for (`core/ingress/english_spelling.py`). Names in the records and correct words stay as typed ("ambiance" is not "ambulance"). `pytest tests/test_misspelled_english.py` asks 160 misspelled messages and 129 correct ones with rare words. Nine of the 160 still get another answer, among them "someone stol my passport" and "he fell of the roof" |
| **The same question in other words** | Ask «انصحني بفندق بحلب», «بتنصحني بفندق بدمشق؟» and «أفضل قلاع بطرطوس» | The same hotels as for «فندق بحلب» and «فندق بدمشق», and the closed Baron Hotel is not first. قلعة المرقب, closed since October 2026, stands behind the open castles and is still in the answer. `pytest tests/test_ways_of_asking.py` asks for 20 kinds of places in 14 ways in four governorates, and checks nine kinds of lists in all 14 governorates |
| **Hotels near a place** | Ask «فندق بتدمر», "hotel in Jableh", «فندق جنب قلعة الحصن», «فندق بالبرامكة» and «بدي فندق» | The nearest hotels first, each with its distance in a straight line. If the nearest one is more than 8 km away, the answer says that it knows no place to stay there. It says so too when no record tells where the quarter is, or when the question names no place. `pytest tests/test_hotel_near_a_place.py` asks about every town in the guide in Arabic and in English, and works out the distances again from the records |
| **Language of the answer** | Leave the menu on Arabic and ask "hotel in Homs", "bus to Aleppo", "ambulance", then "hotel b homs" and "Bab Touma" | English for the first three. Arabic for Arabic in Latin letters and for a name alone. `pytest tests/test_answer_language.py` asks 13 short questions about each governorate |
| **Short emergency messages** | Write "fire in Aleppo", "shooting in Homs", «انفجار بحمص», "accident on the road to Palmyra" and "Hotel in Brand", then "theft insurance" and «ألغام بتدمر» | The emergency answer with 113, 112 or 110 and no places for the first five. No such answer for the last two: mines as a topic get the answer about safety, which says which paths in Palmyra are cleared. The phone page gives the same with no connection. `pytest tests/test_safety.py` tries 13 kinds of news in each governorate |
| **Hotels by name** | Ask «أوتيل بولمان الشهباء», "Razzouk hotel in Latakia", "price of Park Hotel", «فندق شيراتون», "Hilton hotel in Aleppo" and "restaurant near Talisman hotel" | That hotel alone, also with a shorter name. Both hotels when two share a name. "No verified information" for a hotel that the guide does not know in that city. Restaurants, not hotels, for the last one. `pytest tests/test_hotel_names.py` asks for all 177 hotels in eight ways |
| **Places to eat near a place** | Ask «مطعم بمعلولا», «مطعم بباب توما», "restaurant near Aleppo citadel", «مطاعم جرمانا», «وين منسهر بحمص» and «مطعم بتدمر» | Places to eat in that town, in that quarter or beside that sight, with a distance when they are not in it. Restaurants of the ranked list come with the name of their quarter, because their exact position is not recorded. For the last one, the answer says that it knows no place to eat in Palmyra and that the nearest are about 143 km away. No answer sends anybody to Quneitra or As-Suwayda from outside. `pytest tests/test_food_near_a_place.py` asks about every town in the guide and measures the distances again |
| **Sights outside the city** | Ask «شو بشوف بحمص؟», «شو بشوف بحمص بيوم؟», "things to do in Daraa" and «معالم ريف دمشق» | The best-known sights of the governorate, and each one more than 15 km from the city says how far it is, for example about 144 km for Palmyra. With only one day or a few hours, the sights in the city come first. Bosra is listed once. A few sights have no position in the records, and then no distance is given. `pytest tests/test_sights_outside_the_city.py` asks about all 14 governorates and measures from another table than the answers do |
| **Kinds of sights** | Ask «قصور حماة», "markets in Aleppo", «في قلعة بإدلب؟», «كنائس معلولا», «أديرة دمشق», "is there a castle in Al-Hasakah?" and «قلاع سوريا» | The recorded sights of that kind, the same ones in both languages; in a town or near a sight the nearest first; for the whole country one of each governorate, without As-Suwayda and Quneitra. When the records have none, the answer says "I know no castles in Al-Hasakah" and gives the nearest within 60 km, a related kind, or the best-known places. `pytest tests/test_kinds_of_sights.py` asks for 10 kinds in all 14 governorates and compares with the names in the records |
| **What to wear and how to behave** | Ask «شو لازم البس بالجامع الأموي؟», "do I need a headscarf in a mosque?", «فيني صور جوا الكنيسة؟», «فيني صور الجسر بدير الزور؟» and "can I take pictures at the Aleppo citadel?" | The recorded rules for mosques, churches, synagogues, shrines or old bathhouses, in the language of the question. Photos of bridges and checkpoints get the travel warning first. For photos in a castle or a museum, the answer says that it does not know the rules there. `pytest tests/test_visiting_rules.py` asks about all 105 recorded places of worship and bathhouses by name, in both languages |
| **Rules for the whole country** | Ask «شو البس بسوريا؟», «فيني صور الحواجز؟», «بيسمحوا بالبكيني بطرطوس؟», «بقدر اكل بالشارع برمضان؟» and "do I need to carry my passport?" | One fact each, with the day of the last check. The five facts (`clothes`, `photos`, `swimwear`, `ramadan`, `papers`) and their sources are in `data/content/traveler_facts_v1.yaml`. The one about Ramadan ends on 9 March 2027. «مطعم للافطار برمضان بدمشق» still finds restaurants. `pytest tests/test_visiting_rules.py` |
| **Visas and lost papers** | Ask «شو الأوراق المطلوبة للفيزا؟», "can Americans enter Syria?", «ضيعت جواز سفري» and "I left my passport at the hotel" | No road and no hotel. The guide says that it has no verified information, and whom to ask: a Syrian embassy, or the police on 112 and the own embassy. An accepted fact with the topic `entry` or `lost_papers` in `data/content/traveler_facts_v1.yaml` takes the place of that text. «بيقبلوا فيزا؟» is about bank cards. `pytest tests/test_travel_papers.py` |
| **Known dishes** | Ask «شو أشهر أكلات حلب؟», "what food is Homs famous for?", «الأكلات الحموية» and «أكلات رمضان» | The recorded cuisine of the city, then dishes that carry its name in the records, and no sight or restaurant. A dish that names another governorate is left out: «شيش برك إدلبي» is not in the list for Aleppo. «وين باكل أكلات شعبية؟» still lists places to eat. The words are in `core/nlu/dishes.py`; `pytest tests/test_known_dishes.py` |
| **What to eat** | Ask «شو ناكل بحلب؟», "what should I eat in Damascus?" and «شو آكل بحلب وأنا حامل؟» | Two local dishes, then the places to eat. The third question gets no dishes, because a list would read as "yes, eat this". `pytest tests/test_what_to_eat.py`. |
| **Left out** | Ask «شو في بحلب غير القلعة؟», "I don't like museums, what else is there in Damascus?" and «وين روح غير الشام؟» | The first line says what the list leaves out («هذا ما عندي، من دون «القلعة»»), and no line shows it. The third question lists the world heritage sites outside Damascus. «ليش ما في متاحف بحمص؟» excludes nothing. `pytest tests/test_left_out.py`. |
| **The whole country** | Ask «وين روح بسوريا؟», "UNESCO sites" and «شو في صاير بسوريا؟» | The first two list the six world heritage sites (seven lines, because Crac des Chevaliers and Qal'at Salah El-Din count as one), with what is closed or dangerous. The first says that the app does not rank the country. The third gets no list. `pytest tests/test_sights_of_syria.py`. |
| **Shopping** | Ask «وين بشتري دهب بحمص؟», "souvenirs in Damascus", «سوق الذهب بحلب» and "the gold shop in Aleppo cheated me" | The first two list the markets that the records know for these goods, and say that there are no verified shops or prices. The third says that no gold market is on record there, then lists the markets of Aleppo. The fourth is no shopping question and keeps the emergency numbers. The goods are in `core/nlu/shopping.py`; `pytest tests/test_shopping.py`. |
| **What is near** | Ask «وين أقرب جامع؟», «وين الحمام؟», "nearest pharmacy" and «وين بصلي بحلب؟» | The app never knows where the traveler is, so the first asks for the city. The second and third say that there is no such record, and the third keeps the emergency numbers. The fourth lists mosques and churches. The services without a record are in `core/nlu/where_here.py`; `pytest tests/test_what_is_near.py`. |
| **Borders, embassies and airports** | Ask «كيف فوت على سوريا من لبنان؟», "is the border with Jordan open?", «معبر المصنع», «وين السفارة الألمانية بدمشق؟», «ضاع جوازي وين السفارة؟» and «مطار حلب» | The recorded crossings of that country, or the one that was named, with the link to their live status, and that the guide does not know which one is open today. For the embassy that there is no such record, with the emergency numbers. The steps for lost papers. For the airport that there is no record of airports and flights |
| **Travel plans, seasons and weather** | Ask "one week in Syria", «بدي برنامج رحلة ٣ أيام بالشام», "best time to visit Aleppo", "Syria in December" and «كيف الطقس بالشام؟» | The recorded plans of that length with the days in each city, and the best-known places of a single city. The months that most plans are for. For the weather that there are no records, with the emergency numbers. No plan leads to As-Suwayda or Quneitra. `pytest tests/test_travel_plans.py` also sends messages of people in trouble that use the same words |
| **Beaches, lakes, caves, parks and other nature** | Ask "beaches in Syria", «وين فيني اسبح؟», «بحيرات اللاذقية», "caves in Syria", "parks in Damascus" and "beaches in Aleppo" | A list of that kind only, each place once, with the dangers of the walks around it: strong currents at Wadi Qandil, war remnants and the border at Lake Maydanki. In a list for all of Syria the places with war remnants or a closed border come last, and Quneitra and As-Suwayda are left out. Where there is none it says so. "Hiking in the mountains" still lists walks. `pytest tests/test_nature_and_first_visits.py` also sends messages of people in trouble in caves, mountains and water |
| **Names that are not on record** | Ask «سوق الجمعة بدمشق», «خان الورد بحماة», "museum of cars in Damascus", "I lost my gold ring in Damascus" and «رز ببزاليا وجزر» | The first two are not known, and no cake or rose drink is shown. The third begins with "I did not find exactly that" above the other museums, and "Azem Palace in Damascus" does not. The ring gives no cookies, and the emergency numbers are there. The last is a dish and shows its recipe first. «وين كراج أعزاز؟» shows the road there with its war remnants warning. `pytest tests/test_names_not_on_record.py` makes up names from the words of the recipes |
| **Official numbers** | Ask «رقم الشرطة», «وين أقرب مخفر؟», «شو رقم الدفاع المدني؟», «رقم المرور» and "Red Crescent number", then write «الشرطة أخدت جوازي» | 112, 112, 113 and 115 in the first line. For the Red Crescent it says that it has no record. The last one tells what happened, and all the emergency numbers are there. `pytest tests/test_official_numbers_and_around_a_city.py` |
| **Bus lines** | Ask «سرفيس ع صحنايا», "is there a bus from Bab Touma to Mezzeh?", "how do I get from the airport to Damascus?", «كم أجرة السرفيس بدمشق؟» and "last bus to Jaramana" | The lines that stop there, each with its stops in the language of the question. For the second it says that it knows no line that stops at both. The fourth begins with "I do not know the current fare", and the last with "I do not know when the buses run". Under every list: not checked on site, ask the driver. `pytest tests/test_bus_lines.py` |
| **Around a city** | Ask "what is near Homs?", «شو في حوالين دمشق؟», "day trips from Aleppo" and "places near Quneitra" | Up to four places in different towns, 5 to 60 km from the city, each with the distance and its dangers: Krak des Chevaliers, Bloudan and Saint Simeon come first. No hotel. For Quneitra only the warning. "Where can I swim near Latakia?" lists beaches instead, and "where should we go outside Homs" begins with the emergency numbers, because it can come from somebody who has to leave. The same test file asks this for every city |
| **A first visit** | Ask «ما زرت سوريا من قبل، شو بشوف؟» and "never been to Aleppo, what should I see?" | The same answer as for "first time in Syria" and "what to see in Aleppo" |
| **English names of imported places** | Ask in English "mosques in Hama", "where is Maktab Anbar?", "Hama clock tower" and "border crossings" | English names with a short text, no Arabic words. `pytest tests/test_english_of_imported_places.py` checks that every imported place has its English in `data/content/english_of_imported_places_v1.yaml`, without praise and without numbers that the Arabic record does not have |
| **Names behind a letter** | Ask «شو في بمقام السيدة زينب؟», «بدي روح لدركوش», «دلني عجوامع حلب» and «بدي روح عفندق بادية الشام» | The same place or list as without «ب», «ع» or «ل». `pytest tests/test_names_after_a_preposition.py` asks for one recorded name with each first word, and for every kind of place, also in the plural |
| **Parts of the country** | Ask «شو في بالساحل السوري؟», «شو في بالمنطقة الشرقية؟», "castles in central Syria" and «هل الساحل السوري آمن؟» | The answer first names the governorates that it takes the region to be, then shows places from each of them, with the warnings of all. As-Suwayda and Quneitra stay out of the lists of the south, and their warning stays in. The regions are in `core/nlu/regions.py`; `pytest tests/test_regions.py`. |
| **Hotels outside the city** | Ask «فندق بالحسكة», "hotel in Idlib" and «فنادق محافظة حمص» | Hotels in the city first. Each one that is more than 15 km outside says how far it is from the city, for example 74 km for Qamishli. A question about the whole governorate keeps the order of the records. `pytest tests/test_hotel_in_the_city.py` asks about 13 cities and measures from another table than the answers do |
| **What a hotel has** | Ask «فندق فيه مسبح بحلب», "hotel with solar power in Aleppo", «فندق رخيص بحلب» and "taxi from the hotel to the bus station in Homs" | Hotels whose records say that they have it come alone. If no record speaks about it, the answer says so and lists the hotels of the city. Cheap or luxury hotels come with their price class, and the answer says that it does not know the prices of today. A hotel as the start of a ride lists no hotels. `pytest tests/test_what_a_hotel_has.py` compares the answers for all 14 governorates with the records |
| **Two governorates in one question** | Ask «قلاع حمص وحماة» and "hotels in Damascus and Aleppo" | Places from both, in turn, and from no other governorate. `pytest tests/test_two_governorates.py` asks for all 91 pairs, and for every name with «ب»، «ع»، «ل» and «و» in front |
| **Spellings of a governorate** | Ask «شو في بديرالزور؟» and "What can I see in Swaida?" | Places in Deir ez-Zor, and As-Suwayda with its ⛔ warning. `pytest tests/test_governorate_spellings.py` asks for every spelling in the dictionary |
| **AI Guide tab** | Ask *"هل معلولا على لائحة اليونسكو الدائمة؟"* or *"شو رقم لبيك؟"* | Instant grounded reply in the chosen dialect (`شامي/حلبي/ساحلي/...`), zero `<sources>` tag leaks; `011137` + `+963934137137` |
| **Explore & Map** | Check map, `#searchGov` dropdown, and story cards | **Live MapLibre GL map** rendered from local `syria.pmtiles` (zero external CDN), all **14 governorates**, **5 WebP thumbnails** visible |
| **Walking Tours** | Open **«جولات مشي»** | **9 validated tours** (Old Damascus, Aleppo, Hama, Tartus, Latakia/Jableh, Bosra/Qanawat, Homs/Krak) with AR/EN audio scripts |
| **City Transit** | Open **«المواصلات»**, pick **Damascus (`دمشق`)** | **35 of 138 routes**, attributed to **`syrian.zone / المساحة السورية`**, fares marked `needs_field_check` |
| **Trip Planner** | Click **«أنشئ الخطة»** → **«حفظ دون إنترنت»** | Geo-feasible itinerary with GPX/ICS/KML/MD exports, saved in IndexedDB |
| **Airplane Mode test** | DevTools → **Network → Offline**, then search `"بصرى"`, filter Transit to `damascus`, and draft a *Labbaik* complaint | Search still returns **Bosra/Daraa** locally; Transit still shows **35 routes**; Complaint queues in **«صندوق لبيك: 1» (`بانتظار الاتصال`)**; **0 Service Worker errors** |

*(Optional: to enable local **MLX Gemma-3** answers inside the PWA chat instead of deterministic SQLite RAG, prefix the server command with `SYRIA_PWA_ENABLE_LLM=1 SYRIA_PWA_LLM_TIER=4b-gemma3` — or `12b`.)*

---

## 4. Try the Local AI Models (MLX & Exported GGUF)

```zsh
# Option A: Flagship 12B offline CLI (Apple Silicon MLX + SQLite RAG)
.venv/bin/python deploy/chat_offline.py --prompt "خيو نازل عحلب يومين، شو أهم شي زوره وشو آكل؟"

# Option B: Cross-platform 4B Q4_K_M GGUF via llama.cpp (2.7 GiB)
llama-cli -m outputs/gguf_build/syria-tourism-4b-gemma3-Q4_K_M.gguf \
  -sys "$(cat deploy/system_prompt.txt)" \
  --single-turn \
  -p "أين تقع جزيرة أرواد وما هو رقم لبيك للشكاوى؟" \
  -n 120 --temp 0.1
```

**Expected:**
- Natural Arabic/dialect reply mentioning **Aleppo Citadel / Old Souq / regional food**, **Arwad = Tartus** (Syria's only inhabited island), and **Labbaik `011137`**.
- GGUF speed on M2 Max: **`~50 tok/s` generation**.
- *Important:* Always pair the 4B GGUF with `deploy/system_prompt.txt` + RAG `<sources>` for zero hallucination.

---

## 5. Try Voice Notes & Restaurant Receipt Auditor

```zsh
# Show Syrian toponym Whisper hotwords & phonetic corrections
.venv/bin/python -m audio.voice_cli hotwords

# Synthesize an offline <50 KB Arabic Opus voice note
.venv/bin/python -m audio.voice_cli speak "أهلاً بكم في دمشق، رقم لبيك للشكاوى 011137" -o /tmp/test_damascus.ogg

# Audit a sample bill with unrequested hospitality charge + math mismatch
.venv/bin/python -m audio.voice_cli audit-receipt --text "شاورما 25000
ماء 5000
ضيافة طاولة 15000
المجموع 50000"
```

**Expected:**
- `.ogg` generated under **`50 KB`** (uses macOS `say -v Majed` locally; on Linux uses `PIPER_MODEL_PATH` `ar_JO-kareem-medium.onnx` or `espeak-ng`).
- Receipt audit flags **unrequested hospitality fee** (`ضيافة طاولة`) + **arithmetic mismatch** (`45,000` vs `50,000`) and prepares a bilingual *Labbaik* (`011137`) complaint summary.

---

## 6. Try the Live MCP & A2A Data Exchange Gateway (Dual-Token)

Start the gateway in **Terminal 1**:
```zsh
MCP_API_KEY="read-dev" MCP_CURATION_WRITE_KEY="write-dev" \
  .venv/bin/python -m uvicorn agents.mcp_server.http_transport:app --host 127.0.0.1 --port 8770
```

Test it in **Terminal 2**:
```zsh
# Public health & A2A Agent Card
curl -s http://127.0.0.1:8770/mcp/health
curl -s http://127.0.0.1:8770/.well-known/agent.json | head -c 300; echo

# Standard MCP Streamable-HTTP tool call (read token)
curl -s -X POST http://127.0.0.1:8770/mcp \
  -H "Authorization: Bearer read-dev" -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"syria_get_city_transit","arguments":{"city_id":"damascus","limit":3}}}'

# Live A2A JSON-RPC dry-run curation validator (catches 'aleppian', trackers, PII)
curl -s -X POST http://127.0.0.1:8770/a2a \
  -H "Authorization: Bearer read-dev" -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":2,"method":"message/send","params":{"message":{"role":"user","parts":[{"kind":"data","data":{"skill":"syria_validate_staging_record","arguments":{"batch_type":"social","payload":{"platform":"instagram","handle":"@bad","verdict":"curate","dialect":"aleppian"}}}}]}}}'

# Dual-token check: read token MUST return HTTP 403 on staging write
curl -s -o /dev/null -w "HTTP %{http_code}\n" -X POST http://127.0.0.1:8770/mcp/call \
  -H "Authorization: Bearer read-dev" -H "Content-Type: application/json" \
  -d '{"name":"syria_submit_staging_batch","arguments":{"batch_id":"t1","batch_type":"social","records":[{"platform":"instagram","handle":"@ok","verdict":"link_or_reference_only"}]}}'
```

**Expected:**
- `/mcp/health`: `"tool_count": 17`, `"auth_enabled": true`, `"curation_write_key_configured": true`
- `/mcp` transit call: returns `3` Damascus routes attributed to `syrian.zone`
- `/a2a` validator: `"status": {"state": "completed"}` with `"valid": false` flagging **`aleppian`** and **invalid verdict**
- Write attempt with `read-dev`: **`HTTP 403`** *(switching to `Bearer write-dev` writes safely only to `data/content/staging/inbox/t1.json`)*

---

## 7. Optional: Try Full Docker Stack

```zsh
MCP_API_KEY="$(openssl rand -hex 16)" MCP_CURATION_WRITE_KEY="$(openssl rand -hex 16)" \
  docker compose up --build -d
# Add `--profile llm` to also launch the GGUF llama-server sidecar on port 8080
```

**Expected:**
- `syria-pwa` healthy on `:8765`
- `exchange-gateway` healthy on `:8770` (production data mounted **`:ro`**, only `./data/content/staging/inbox` mounted `:rw`)

---

## Related Docs & Scripts
- Automated runner (Sections 1–2): [`scripts/verify_all.sh`](../scripts/verify_all.sh)
- Exchange gateway guide: [`deploy/README_EXCHANGE_GATEWAY.md`](../deploy/README_EXCHANGE_GATEWAY.md)
- Training strategy: [`docs/TRAINING_STRATEGY.md`](TRAINING_STRATEGY.md)
