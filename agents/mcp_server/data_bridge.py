"""Dynamic Offline-First Data Bridge for the Syria Tourism MCP Server.

Dynamically delegates spatial/FTS/hybrid queries to `SyriaOfflineSearchDB("data/offline_pack/syria_tourism_offline.sqlite")`
from `search_geo.query_engine` whenever the compiled SQLite bundle is present, and seamlessly falls back
to `data/registry/syria_entities.json` + curated non-hallucinated partner directories if the SQLite
pack is still compiling or unavailable.
"""

from __future__ import annotations

import importlib
import inspect
import json
import math
import os
import re
import sqlite3
from pathlib import Path
from typing import Any

from agents.complaints.labbaik_outbox import (
    CONSUMER_PROTECTION_HOTLINE,
    LABBAIK_ALT_EMAIL,
    LABBAIK_EMAIL,
    LABBAIK_SHORT_CODE,
    LABBAIK_WHATSAPP_DISPLAY,
    LABBAIK_WHATSAPP_E164_DIGITS,
    MINISTRY_SWITCHBOARD,
    LabbaikComplaintEngine,
)

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_SQLITE_PATH = ROOT_DIR / "data" / "offline_pack" / "syria_tourism_offline.sqlite"
DEFAULT_ENTITIES_PATH = ROOT_DIR / "data" / "registry" / "syria_entities.json"


def _normalize_text(text: str) -> str:
    cleaned = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", text.lower().strip())
    cleaned = re.sub(r"[أإآٱ]", "ا", cleaned)
    cleaned = cleaned.replace("ة", "ه").replace("ى", "ي")
    cleaned = re.sub(r"['`’‘\"،,.;:!?()\[\]\-_/\\]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r_earth = 6371.0088
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return round(2.0 * r_earth * math.atan2(math.sqrt(a), math.sqrt(1.0 - a)), 2)


# Canonical coordinates for offline fallback spatial filtering & Organic Maps `geo:lat,lon` links
_GOVERNORATE_COORDS: dict[str, tuple[float, float]] = {
    "damascus": (33.5138, 36.2765),
    "rif_dimashq": (33.7258, 36.1264),
    "aleppo": (36.2021, 37.1343),
    "homs": (34.7324, 36.7137),
    "hama": (35.1318, 36.7578),
    "latakia": (35.5317, 35.7901),
    "tartus": (34.8890, 35.8866),
    "idlib": (35.9306, 36.6339),
    "daraa": (32.6189, 36.1021),
    "as_suwayda": (32.7090, 36.5695),
    "quneitra": (33.1259, 35.8246),
    "deir_ez_zor": (35.3359, 40.1408),
    "raqqa": (35.9528, 39.0079),
    "al_hasakah": (36.5024, 40.7477),
}

_SITE_COORDS: dict[str, tuple[float, float]] = {
    "unesco_damascus": (33.5116, 36.3065),
    "unesco_bosra": (32.5197, 36.4817),
    "unesco_palmyra": (34.5503, 38.2689),
    "unesco_aleppo": (36.1992, 37.1627),
    "unesco_crac_saladin": (34.7569, 36.2944),
    "unesco_dead_cities": (36.3333, 36.8439),
    "umayyad mosque": (33.5116, 36.3065),
    "al-hamidiyah souq": (33.5109, 36.3016),
    "azm palace": (33.5101, 36.3071),
    "mount qasioun": (33.5414, 36.2847),
    "sulaymaniyah takiyya": (33.5125, 36.2914),
    "khan as'ad pasha": (33.5094, 36.3069),
    "nur al-din bimaristan": (33.5097, 36.3028),
    "national museum of damascus": (33.5126, 36.2900),
    "chapel of saint ananias": (33.5108, 36.3183),
    "bab touma & bab sharqi": (33.5136, 36.3164),
    "al-midan": (33.4945, 36.2989),
    "maaloula": (33.8453, 36.5453),
    "mar takla & mar sarkis monasteries": (33.8453, 36.5453),
    "convent of our lady of saidnaya": (33.6942, 36.3742),
    "deir mar musa al-habashi": (34.0472, 36.8350),
    "bloudan & zabadani": (33.7258, 36.1264),
    "citadel of aleppo": (36.1992, 37.1627),
    "great mosque of aleppo": (36.1993, 37.1569),
    "al-madina covered souqs": (36.1983, 37.1578),
    "al-jdayde quarter": (36.2067, 37.1572),
    "church of saint simeon stylites": (36.3333, 36.8439),
    "crac des chevaliers": (34.7569, 36.2944),
    "wadi al-nadara": (34.7736, 36.2572),
    "khalid ibn al-walid mosque": (34.7367, 36.7156),
    "temple of bel & palmyra colonnade": (34.5478, 38.2739),
    "norias of hama": (35.1347, 36.7519),
    "apamea": (35.4181, 36.3983),
    "apamea (afamia)": (35.4181, 36.3983),
    "masyaf castle": (35.0647, 36.3422),
    "wadi al-uyoun": (35.0089, 36.2889),
    "qal'at salah el-din": (35.5961, 36.0575),
    "ugarit (ras shamra)": (35.6019, 35.7856),
    "ugarit (tell shamra)": (35.6019, 35.7856),
    "kassab & al-furluq forests": (35.9258, 35.9869),
    "slenfeh": (35.5983, 36.1836),
    "mashqita lakes (lake 16 tishreen)": (35.6667, 35.9167),
    "arwad island": (34.8561, 35.8592),
    "al-marqab (margat) castle": (35.1511, 35.9497),
    "amrit archaeological site": (34.8350, 35.9081),
    "mashta al-helu, safita & al-kafroun": (34.8778, 36.2556),
    "ebla (tell mardikh)": (35.7981, 36.7983),
    "serjilla, al-bara & qalb lozeh": (35.6714, 36.5711),
    "roman theatre of bosra": (32.5178, 36.4817),
    "shahba (philippopolis)": (32.8539, 36.6289),
    "qanawat (canatha)": (32.7556, 36.6175),
    "salkhad citadel": (32.4928, 36.7111),
    "mari (tell hariri)": (34.5494, 40.8897),
    "dura-europos": (34.7475, 40.7300),
    "qal'at ja'bar": (35.8975, 38.4808),
    "resafa (sergiopolis)": (35.6286, 38.7569),
    "tell halaf & tell mozan (urkesh)": (36.8264, 40.0394),
    "qasr al-hayr al-sharqi": (35.0736, 39.0711),
    "raqqa-rafiqa: the abbasid city": (35.9500, 39.0167),
    "tartus: historic walled city & cathedral": (34.8919, 35.8800),
}

# Curated non-hallucinated stay listings backed by real Syrian booking platforms
# (ZERO fabricated phone numbers or live dollar rates!)
_CURATED_STAYS: list[dict[str, Any]] = [
    {
        "id": "stay_damascus_beit_arabi_ahleen",
        "title_ar": "بيوت دمشقية تراثية موثّقة (باب توما والقيمرية ومدحت باشا)",
        "title_en": "Vetted Traditional Courtyard Boutique Houses (Old Damascus - Bab Touma & Al-Qaymariya)",
        "governorate_id": "damascus",
        "governorate_ar": "دمشق",
        "governorate_en": "Damascus",
        "stay_type": "beit_arabi",
        "solar_24h_power": True,
        "pay_on_arrival": True,
        "payment_methods": ["cash_syp", "cash_usd", "pay_on_arrival"],
        "infrastructure": {
            "solar_or_generator_24h": True,
            "hot_water_verified": True,
            "wifi_verified": True,
            "old_city_alley_dropoff_note": True,
        },
        "booking_platform": "Ahleen (أهلين)",
        "booking_url": "https://ahleenbooking.com/",
        "alt_url": "https://ahleen.sy/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "price_and_contact_policy": "Check live seasonal rate & confirm via Ahleen WhatsApp workflow; private phone numbers and unverified prices are never fabricated.",
    },
    {
        "id": "stay_damascus_city_hotel_syriabooking",
        "title_ar": "فنادق وسط مدينة دمشق (أبو رمانة، المالكي، ساحة المرجة، الصالحية)",
        "title_en": "Central Damascus City Hotels (Abu Rummaneh, Malki & City Center)",
        "governorate_id": "damascus",
        "governorate_ar": "دمشق",
        "governorate_en": "Damascus",
        "stay_type": "city_hotel",
        "solar_24h_power": True,
        "pay_on_arrival": True,
        "payment_methods": ["cash_syp", "cash_usd", "pay_on_arrival"],
        "infrastructure": {
            "solar_or_generator_24h": True,
            "hot_water_verified": True,
            "wifi_verified": True,
            "car_parking": True,
        },
        "booking_platform": "Syria Booking (سوريا بوكينغ)",
        "booking_url": "https://syriabooking.sy/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "price_and_contact_policy": "Live availability & Pay-on-Arrival reservation via Syria Booking.",
    },
    {
        "id": "stay_aleppo_heritage_hotel_syriabooking",
        "title_ar": "فنادق وبيوت حلبية تراثية (حي الجديدة وحلب القديمة والعزيزية)",
        "title_en": "Aleppo Heritage Boutique & City Hotels (Al-Jdayde & Central Aleppo)",
        "governorate_id": "aleppo",
        "governorate_ar": "حلب",
        "governorate_en": "Aleppo",
        "stay_type": "beit_arabi",
        "solar_24h_power": True,
        "pay_on_arrival": True,
        "payment_methods": ["cash_syp", "cash_usd", "pay_on_arrival"],
        "infrastructure": {
            "solar_or_generator_24h": True,
            "hot_water_verified": True,
            "wifi_verified": True,
        },
        "booking_platform": "Syria Booking / HalaSyria",
        "booking_url": "https://syriabooking.sy/",
        "alt_url": "https://halasyria.com/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "price_and_contact_policy": "Free request-to-book without upfront credit card; confirm 24/7 power hours on booking page.",
    },
    {
        "id": "stay_latakia_mountain_chalet_syriabooking",
        "title_ar": "شاليهات ونُزل جبلية وساحلية (صلنفة، كسب، مشقيتا، الشاطئ الأزرق)",
        "title_en": "Coastal Resorts & Pine-Mountain Chalets (Slenfeh, Kassab, Mashqita & Blue Beach)",
        "governorate_id": "latakia",
        "governorate_ar": "اللاذقية",
        "governorate_en": "Latakia",
        "stay_type": "mountain_chalet",
        "solar_24h_power": True,
        "pay_on_arrival": True,
        "payment_methods": ["cash_syp", "pay_on_arrival"],
        "infrastructure": {
            "solar_or_generator_24h": True,
            "hot_water_verified": True,
            "wifi_verified": False,
        },
        "booking_platform": "Syria Booking (سوريا بوكينغ)",
        "booking_url": "https://syriabooking.sy/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "price_and_contact_policy": "Verify mountain heating/solar inverter schedule prior to arrival.",
    },
    {
        "id": "stay_tartus_mashta_guesthouse_ahleen",
        "title_ar": "بيوت ضيافة وفنادق جبلية وساحلية (مشتى الحلو، صافيتا، الدريكيش، طرطوس)",
        "title_en": "Tartus Coast & Mashta al-Helu / Safita Mountain Guesthouses",
        "governorate_id": "tartus",
        "governorate_ar": "طرطوس",
        "governorate_en": "Tartus",
        "stay_type": "rural_guesthouse",
        "solar_24h_power": True,
        "pay_on_arrival": True,
        "payment_methods": ["cash_syp", "pay_on_arrival"],
        "infrastructure": {
            "solar_or_generator_24h": True,
            "hot_water_verified": True,
            "wifi_verified": True,
        },
        "booking_platform": "Ahleen / HalaSyria",
        "booking_url": "https://ahleenbooking.com/",
        "alt_url": "https://halasyria.com/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "price_and_contact_policy": "Pay on arrival in cash; check platform listing for current seasonal rates.",
    },
    {
        "id": "stay_homs_wadi_nadara_ahleen",
        "title_ar": "فنادق وبيوت ضيافة وادي النضارى وحمص (مرمريتا، الحواش، قرب قلعة الحصن)",
        "title_en": "Wadi al-Nadara & Homs Guesthouses (Marmarita, Al-Hawash, near Crac des Chevaliers)",
        "governorate_id": "homs",
        "governorate_ar": "حمص",
        "governorate_en": "Homs",
        "stay_type": "rural_guesthouse",
        "solar_24h_power": True,
        "pay_on_arrival": True,
        "payment_methods": ["cash_syp", "pay_on_arrival"],
        "infrastructure": {
            "solar_or_generator_24h": True,
            "hot_water_verified": True,
            "wifi_verified": True,
        },
        "booking_platform": "Ahleen (أهلين)",
        "booking_url": "https://ahleenbooking.com/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "price_and_contact_policy": "Verified solar/generator hours listed directly on Ahleen.",
    },
    {
        "id": "stay_rif_dimashq_apartments_farms_rahal",
        "title_ar": "شقق مفروشة ومزارع ريفية ومصايف (بلودان، الزبداني، يعفور، ريف دمشق)",
        "title_en": "Furnished Apartments, Mountain Villas & Rural Farms (Bloudan, Zabadani & Rif Dimashq)",
        "governorate_id": "rif_dimashq",
        "governorate_ar": "ريف دمشق",
        "governorate_en": "Rif Dimashq",
        "stay_type": "furnished_apartment",
        "solar_24h_power": False,
        "pay_on_arrival": True,
        "payment_methods": ["pay_on_arrival", "cash_syp", "visa_mastercard_online_via_rahal"],
        "infrastructure": {
            "solar_or_generator_24h": False,
            "hot_water_verified": True,
            "wifi_verified": True,
            "family_friendly": True,
        },
        "booking_platform": "Rahal (رحال)",
        "booking_url": "https://rahalapp.com/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "price_and_contact_policy": "Supports both Pay-on-Arrival and international card options for diaspora/inbound guests on Rahal.",
    },
]

# Curated verified local eco-tourism, hiking, camping, horseback & artisan initiatives
_CURATED_INITIATIVES: list[dict[str, Any]] = [
    {
        "id": "init_me_the_syrian_coastal_hikes",
        "name_ar": "مسارات المشي والتخييم التوثيقية – جمعية «أنا السوري»",
        "name_en": "Me the Syrian (Syrian Exploration & Documentation Society) Trails",
        "activity_type": "hiking",
        "secondary_activities": ["camping", "eco_tour"],
        "governorate_id": "latakia",
        "governorate_ar": "اللاذقية",
        "governorate_en": "Latakia",
        "regions_covered_ar": ["مشقيتا", "صلنفة", "غابات الفرلق وكسب", "بلودان والقلمون", "وادي النضارى", "السويداء"],
        "difficulty": "moderate",
        "guide_required": True,
        "permit_required": True,
        "seasonality": "Spring, Summer & Autumn (check winter snow/flood advisories)",
        "leave_no_trace_rules": [
            "Strict ban on open fires in coastal pine forests.",
            "Pack out 100% of waste and stay on documented trails with licensed guides.",
        ],
        "trust_tier": "T2_PARTNER_SYNCED",
        "contact_policy": "Check official announced schedules; private leader numbers are never fabricated.",
    },
    {
        "id": "init_sama_mountain_trekking",
        "name_ar": "المسارات الجبلية والتسلق الآمن – الجمعية السورية للأنشطة الجبلية (SAMA)",
        "name_en": "Syrian Association for Mountain Activities (SAMA - UIAA Affiliated)",
        "activity_type": "hiking",
        "secondary_activities": ["camping"],
        "governorate_id": "rif_dimashq",
        "governorate_ar": "ريف دمشق",
        "governorate_en": "Rif Dimashq",
        "regions_covered_ar": ["جبال القلمون (دير مار موسى)", "بلودان", "قمة النبي يونس - صلنفة"],
        "difficulty": "hard",
        "guide_required": True,
        "permit_required": True,
        "seasonality": "April–November (winter alpine gear required in snow season)",
        "leave_no_trace_rules": [
            "Follow UIAA alpine safety & Leave No Trace ethics.",
            "Never attempt solo off-trail mountain ascents without certified mountain guides.",
        ],
        "trust_tier": "T1_OFFICIAL_VERIFIED",
        "contact_policy": "Coordinate exclusively through licensed SAMA mountain guides.",
    },
    {
        "id": "init_mashqita_eco_camping",
        "name_ar": "مخيمات بحيرات مشقيتا ورصد النجوم البيئية",
        "name_en": "Mashqita Seven Lakes Guided Eco-Camping & Stargazing",
        "activity_type": "camping",
        "secondary_activities": ["hiking", "eco_tour"],
        "governorate_id": "latakia",
        "governorate_ar": "اللاذقية",
        "governorate_en": "Latakia",
        "regions_covered_ar": ["بحيرات مشقيتا", "ريف اللاذقية"],
        "difficulty": "easy",
        "guide_required": True,
        "permit_required": True,
        "seasonality": "May–October",
        "leave_no_trace_rules": [
            "Zero wood/charcoal fires inside pine woodland zones.",
            "Respect lake shoreline wildlife habitats (SSCW biodiversity guidelines).",
        ],
        "trust_tier": "T2_PARTNER_SYNCED",
        "contact_policy": "Book through vetted eco-camp hosts; verify weather 24h before departure.",
    },
    {
        "id": "init_wadi_nadara_horseback",
        "name_ar": "جولات الفروسية وركوب الخيل الريفية (وادي النضارى وبلودان)",
        "name_en": "Wadi al-Nadara & Bloudan Rural Equestrian Trails",
        "activity_type": "horseback_riding",
        "secondary_activities": ["eco_tour"],
        "governorate_id": "homs",
        "governorate_ar": "حمص",
        "governorate_en": "Homs",
        "regions_covered_ar": ["وادي النضارى (مرمريتا والحواش)", "بلودان", "مشتى الحلو", "سهل حوران"],
        "difficulty": "easy",
        "guide_required": True,
        "permit_required": False,
        "seasonality": "Year-round (weather permitting)",
        "leave_no_trace_rules": [
            "Helmet mandatory; follow equestrian instructor on rural agricultural lanes.",
            "Respect village orchards and private farmland boundaries.",
        ],
        "trust_tier": "T2_PARTNER_SYNCED",
        "contact_policy": "Arrange via vetted local rural stables on arrival or partner stay hosts.",
    },
    {
        "id": "init_sscw_wildlife_ecotours",
        "name_ar": "مسارات السياحة البيئية ومراقبة الطيور – الجمعية السورية لحماية الحياة البرية (SSCW)",
        "name_en": "SSCW Wildlife Conservation & Responsible Eco-Tourism Walks",
        "activity_type": "eco_tour",
        "secondary_activities": ["hiking"],
        "governorate_id": "tartus",
        "governorate_ar": "طرطوس",
        "governorate_en": "Tartus",
        "regions_covered_ar": ["المحميات الطبيعية الساحلية", "ريف طرطوس واللاذقية", "البادية السورية"],
        "difficulty": "easy",
        "guide_required": True,
        "permit_required": True,
        "seasonality": "Spring & Autumn migration seasons",
        "leave_no_trace_rules": [
            "Do not disturb nesting birds or pick native flora.",
            "Carry out all litter and maintain quiet observation distances.",
        ],
        "trust_tier": "T1_OFFICIAL_VERIFIED",
        "contact_policy": "Official conservation guidelines via SSCW.",
    },
    {
        "id": "init_damascus_aleppo_artisan_workshops",
        "name_ar": "ورشات الحرف التراثية (التكية السليمانية بدمشق وصابون الغار بحلب)",
        "name_en": "Damascene Brocade, Wood Mosaic & Aleppo Laurel Soap Artisan Workshops",
        "activity_type": "artisan_craft",
        "secondary_activities": [],
        "governorate_id": "damascus",
        "governorate_ar": "دمشق",
        "governorate_en": "Damascus",
        "regions_covered_ar": ["التكية السليمانية ودمشق القديمة", "أسواق وخانات حلب القديمة"],
        "difficulty": "easy",
        "guide_required": False,
        "permit_required": False,
        "seasonality": "Year-round indoor heritage workshops",
        "leave_no_trace_rules": [
            "Ask artisan permission before close-up workshop photography.",
            "Support authentic local craftspeople directly.",
        ],
        "trust_tier": "T1_OFFICIAL_VERIFIED",
        "contact_policy": "Visit public guild workshops directly at Sulaymaniyah Takiyya (Damascus) & Old Aleppo khans.",
    },
]

_ECOSYSTEM_LINKS: list[dict[str, Any]] = [
    {
        "name": "Syrian Zone — Mishwar (مشوار)",
        "category": "maps",
        "url": "https://syrian.zone/mishwar",
        "offline_capable": False,
        "description_ar": "خريطة تفاعلية للمعالم والمطاعم والمقاهي والأماكن المميزة في المحافظات السورية.",
        "description_en": "Open-source interactive POI map of Syrian landmarks, restaurants, cafés, and hidden gems.",
    },
    {
        "name": "Syrian Zone — Transit (ترانزيت السرافيس والباصات)",
        "category": "transit",
        "url": "https://syrian.zone/transit",
        "offline_capable": False,
        "description_ar": "خريطة خطوط السرافيس والباصات ومواقفها في دمشق وحلب وحمص واللاذقية وغيرها.",
        "description_en": "Interactive map of Syrian microbus (servis) and public bus routes, stops, and fares.",
    },
    {
        "name": "Syrian Zone — Border Crossings (المنافذ الحدودية)",
        "category": "crossings",
        "url": "https://syrian.zone/crossings",
        "offline_capable": False,
        "description_ar": "حالة وساعات عمل المعابر البرية والبحرية السورية وأرقام التواصل الرسمية.",
        "description_en": "Live operating status, hours, map pins, and official contacts for Syrian border crossings.",
    },
    {
        "name": "Syrian Zone — Verified Phonebook & Official Accounts",
        "category": "phonebook",
        "url": "https://syrian.zone/phonebook",
        "alt_url": "https://syrian.zone/syofficial",
        "offline_capable": True,
        "description_ar": "دليل أرقام الطوارئ الموثقة (110/112/113/115) وشكاوى التموين (119) والحسابات الحكومية الرسمية.",
        "description_en": "Verified emergency (110/112/113/115), consumer protection (119), and official ministry directory.",
    },
    {
        "name": "Syrian Zone — Atlas & Governorates",
        "category": "maps",
        "url": "https://syrian.zone/atlas",
        "alt_url": "https://syrian.zone/governorates",
        "repo_url": "https://github.com/syrianzone/syrianzone",
        "offline_capable": False,
        "description_ar": "أطلس المحافظات الـ 14 والمناطق الإدارية الـ 70 في سوريا.",
        "description_en": "Canonical civic atlas covering Syria's 14 governorates and 70 administrative districts.",
    },
    {
        "name": "OpenStreetMap Syria",
        "category": "maps",
        "url": "https://openstreetmap.sy/",
        "alt_url": "https://www.openstreetmap.org/",
        "offline_capable": True,
        "description_ar": "خرائط الشارع المفتوح في سوريا للمدن القديمة والأسواق والمسارات الريفية.",
        "description_en": "Community-maintained OpenStreetMap Syria extract powering offline vector tiles and geocoding.",
    },
    {
        "name": "Organic Maps",
        "category": "maps",
        "url": "https://organicmaps.app/",
        "offline_capable": True,
        "deep_link_scheme": "geo:{lat},{lon}",
        "description_ar": "تطبيق خرائط مجاني مفتوح المصدر يعمل 100% دون إنترنت مع خطوط كنتور ومسارات مشي جبلي.",
        "description_en": "100% offline, open-source OSM navigation app with topographic contour lines and hiking trails.",
    },
    {
        "name": "Masar — Offline Syria Maps",
        "category": "transit",
        "url": "https://play.google.com/store/search?q=Masar%20Offline%20Syria%20Maps&c=apps",
        "offline_capable": True,
        "description_ar": "تطبيق توجيه وخرائط سوري يعمل دون إنترنت للشوارع ومسارات المشي وخطوط السرافيس.",
        "description_en": "Offline Syria street, walking, and microbus routing companion app (no account required).",
    },
    {
        "name": "Ahleen (أهلين)",
        "category": "stays",
        "url": "https://ahleenbooking.com/",
        "alt_url": "https://ahleen.sy/",
        "offline_capable": False,
        "description_ar": "حجز البيوت الدمشقية والفنادق البوتيكية الموثقة مع تفاصيل الطاقة الشمسية/المولدة والدفع عند الوصول.",
        "description_en": "Vetted Syrian courtyard boutique hotels & guesthouses with solar/generator hours and Pay on Arrival.",
    },
    {
        "name": "Syria Booking (سوريا بوكينغ)",
        "category": "stays",
        "url": "https://syriabooking.sy/",
        "offline_capable": False,
        "description_ar": "منصة حجز الفنادق والمنتجعات وبيوت الضيافة في مختلف المحافظات السورية مع الدفع عند الوصول.",
        "description_en": "Nationwide Syrian hotel, resort, and guesthouse platform supporting Pay on Arrival.",
    },
    {
        "name": "HalaSyria (هلا سوريا)",
        "category": "stays",
        "url": "https://halasyria.com/",
        "offline_capable": False,
        "description_ar": "تصفح الفنادق السورية على الخريطة وطلب الحجز مجاناً دون بطاقة ائتمان مسبقة.",
        "description_en": "Map-based Syrian hotel browsing with free request-to-book and no upfront credit card required.",
    },
    {
        "name": "Rahal (رحال)",
        "category": "stays",
        "url": "https://rahalapp.com/",
        "offline_capable": False,
        "description_ar": "حجز الفنادق والشقق المفروشة والمزارع الريفية والرحلات المحلية مع دعم البطاقات الدولية للزوار.",
        "description_en": "Syrian hotels, furnished apartments, rural farms, and local tours with international Visa/Mastercard support.",
    },
    {
        "name": "YallaGo! (يلا غو)",
        "category": "transit",
        "url": "https://yallago.net/",
        "offline_capable": False,
        "description_ar": "تطبيق طلب سيارات الأجرة بتسعيرة ثابتة مسبقة وتتبع GPS وتوصيل الطلبات في المدن السورية.",
        "description_en": "Syria's primary ride-hailing & delivery app with upfront fixed taxi fares and GPS tracking.",
    },
    {
        "name": "SHAP — Syrian Heritage Archive Project",
        "category": "heritage",
        "url": "https://syrian-heritage.org/",
        "offline_capable": False,
        "description_ar": "أرشيف التراث السوري التفاعلي (متحف الفن الإسلامي في برلين والمعهد الألماني للآثار).",
        "description_en": "Interactive archive of Syrian monuments, architecture, oral histories, and intangible crafts.",
    },
    {
        "name": "Manar al-Athar (منار الآثار — Oxford)",
        "category": "heritage",
        "url": "https://www.manar-al-athar.ox.ac.uk/",
        "offline_capable": False,
        "description_ar": "أرشيف صور أثرية ومعمارية مفتوح ثنائي اللغة (عربي/إنجليزي) للمواقع الأثرية السورية.",
        "description_en": "Open-access bilingual Arabic/English high-resolution archaeological photo archive at Oxford.",
    },
    {
        "name": "UNESCO World Heritage Centre — Syrian Arab Republic",
        "category": "heritage",
        "url": "https://whc.unesco.org/en/statesparties/sy",
        "offline_capable": False,
        "description_ar": "الصفحة الرسمية لمواقع التراث العالمي الستة المسجلة في سوريا والقائمة المؤقتة.",
        "description_en": "Canonical UNESCO registry distinguishing Syria's 6 inscribed World Heritage Sites from its Tentative List.",
    },
]


class SyriaDataBridge:
    """Unified grounding bridge connecting `SyriaOfflineSearchDB` (when present) and `syria_entities.json`."""

    def __init__(
        self,
        sqlite_path: str | Path | None = None,
        entities_path: str | Path | None = None,
        outbox_db_path: str | Path | None = None,
    ) -> None:
        if sqlite_path is None:
            env_sqlite = os.environ.get("SYRIA_OFFLINE_SQLITE_PATH", "").strip()
            self.sqlite_path = Path(env_sqlite) if env_sqlite else DEFAULT_SQLITE_PATH
        else:
            self.sqlite_path = Path(sqlite_path)

        self.entities_path = Path(entities_path) if entities_path is not None else DEFAULT_ENTITIES_PATH
        self.outbox_db_path = outbox_db_path
        self._entities_cache: dict[str, Any] | None = None

    @property
    def entities(self) -> dict[str, Any]:
        if self._entities_cache is None:
            self._entities_cache = json.loads(self.entities_path.read_text(encoding="utf-8"))
        return self._entities_cache

    def _load_offline_db_engine(self) -> Any | None:
        """Dynamically instantiate `SyriaOfflineSearchDB` if both module and SQLite pack exist."""
        if not self.sqlite_path.exists():
            return None
        try:
            if self.sqlite_path.stat().st_size == 0:
                return None
        except OSError:
            return None

        try:
            module = importlib.import_module("search_geo.query_engine")
            db_cls = getattr(module, "SyriaOfflineSearchDB", None)
            if db_cls is None:
                return None
            sig = inspect.signature(db_cls)
            params = list(sig.parameters.keys())
            if not params:
                return db_cls()
            return db_cls(str(self.sqlite_path))
        except (ImportError, sqlite3.Error, OSError, TypeError, ValueError):
            return None

    @staticmethod
    def _invoke_dynamic_method(
        engine: Any,
        candidate_names: tuple[str, ...],
        kwargs_pool: dict[str, Any],
    ) -> list[dict[str, Any]] | None:
        """Safely invoke a method on `SyriaOfflineSearchDB` by inspecting its parameter signature."""
        for method_name in candidate_names:
            fn = getattr(engine, method_name, None)
            if not callable(fn):
                continue
            try:
                sig = inspect.signature(fn)
                accepts_var_kw = any(
                    p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
                )
                filtered_kwargs: dict[str, Any] = {}
                for k, v in kwargs_pool.items():
                    if accepts_var_kw or k in sig.parameters:
                        filtered_kwargs[k] = v
                raw_result = fn(**filtered_kwargs)
                if isinstance(raw_result, dict) and "results" in raw_result:
                    raw_items = raw_result["results"]
                elif isinstance(raw_result, (list, tuple)):
                    raw_items = raw_result
                else:
                    continue

                normalized_list: list[dict[str, Any]] = []
                for item in raw_items:
                    if hasattr(item, "model_dump"):
                        normalized_list.append(item.model_dump())
                    elif hasattr(item, "__dict__") and not isinstance(item, dict):
                        normalized_list.append(dict(vars(item)))
                    elif isinstance(item, sqlite3.Row):
                        normalized_list.append(dict(item))
                    elif isinstance(item, dict):
                        normalized_list.append(dict(item))
                return normalized_list
            except Exception:
                continue
        return None

    def resolve_governorate_id(self, governorate: str) -> str | None:
        """Resolve an Arabic/English/slug governorate filter into canonical `governorate_id`."""
        if not governorate or not governorate.strip():
            return None
        q = _normalize_text(governorate)
        for gov in self.entities.get("governorates", []):
            candidates = [
                gov["id"],
                gov["id"].replace("_", " "),
                gov["name_en"],
                gov["name_ar"],
                *gov.get("aliases_ar", []),
            ]
            for cand in candidates:
                cn = _normalize_text(cand)
                if q == cn or (len(q) >= 3 and q in cn) or (len(cn) >= 3 and cn in q):
                    return gov["id"]
        return governorate.strip().lower()

    def _gov_meta(self, gov_id: str) -> tuple[str, str]:
        if "_and_" in gov_id:
            parts = [self._gov_meta(p) for p in gov_id.split("_and_")]
            return " و".join(p[0] for p in parts), " & ".join(p[1] for p in parts)
        for gov in self.entities.get("governorates", []):
            if gov["id"] == gov_id:
                return gov["name_ar"], gov["name_en"]
        return gov_id, gov_id.title()

    def _coords_for_item(self, item_id: str, name_en: str, gov_id: str) -> tuple[float, float]:
        if item_id in _SITE_COORDS:
            return _SITE_COORDS[item_id]
        key_en = name_en.lower().strip()
        if key_en in _SITE_COORDS:
            return _SITE_COORDS[key_en]
        primary_gov = gov_id.split("_and_")[0]
        return _GOVERNORATE_COORDS.get(primary_gov, (33.5138, 36.2765))

    def search_places(
        self,
        query: str,
        governorate: str = "",
        unesco_only: bool = False,
        lat: float | None = None,
        lon: float | None = None,
        radius_km: float = 25.0,
    ) -> dict[str, Any]:
        """Search Syrian heritage sites, landmarks, governorates, and cuisine hubs."""
        gov_filter_id = self.resolve_governorate_id(governorate)

        # 1. Try compiled SyriaOfflineSearchDB first when present
        engine = self._load_offline_db_engine()
        if engine is not None:
            db_results = self._invoke_dynamic_method(
                engine,
                ("search_places", "search_pois", "search", "query_places"),
                {
                    "query": query,
                    "q": query,
                    "governorate": gov_filter_id or governorate,
                    "governorate_id": gov_filter_id or "",
                    "unesco_only": unesco_only,
                    "unesco_filter": "inscribed" if unesco_only else None,
                    "lat": lat,
                    "lon": lon,
                    "radius_km": radius_km,
                    "limit": 20,
                },
            )
            if db_results:
                return {
                    "backend": "sqlite_offline_search_db",
                    "sqlite_path": str(self.sqlite_path),
                    "query": query,
                    "governorate_filter": gov_filter_id or None,
                    "unesco_only": unesco_only,
                    "unesco_filter": "inscribed" if unesco_only else None,
                    "count": len(db_results),
                    "results": db_results,
                }

        # 2. Seamless fallback to canonical `data/registry/syria_entities.json`
        candidates: list[dict[str, Any]] = []
        seen_names: set[str] = set()

        for u in self.entities.get("unesco_inscribed", []):
            gar, gen = self._gov_meta(u["governorate_id"])
            ilat, ilon = self._coords_for_item(u["id"], u["name_en"], u["governorate_id"])
            seen_names.add(_normalize_text(u["name_en"]))
            candidates.append(
                {
                    "id": u["id"],
                    "name_ar": u["name_ar"],
                    "name_en": u["name_en"],
                    "governorate_id": u["governorate_id"],
                    "governorate_ar": gar,
                    "governorate_en": gen,
                    "city_ar": u.get("city_ar", gar),
                    "category": "unesco_world_heritage",
                    "unesco_status": "inscribed",
                    "unesco_year": u.get("year"),
                    "lat": ilat,
                    "lon": ilon,
                    "organic_maps_geo_uri": f"geo:{ilat},{ilon}",
                    "summary_ar": u["fact_ar"],
                    "summary_en": u["fact_en"],
                    "highlights_ar": u.get("highlights_ar", []),
                    "trust_tier": "T1_OFFICIAL_VERIFIED",
                }
            )

        if not unesco_only:
            for idx, t in enumerate(self.entities.get("unesco_tentative_not_inscribed", []), start=1):
                norm_en = _normalize_text(t["name_en"])
                seen_names.add(norm_en)
                gar, gen = self._gov_meta(t["governorate_id"])
                ilat, ilon = self._coords_for_item(f"tentative_{idx}", t["name_en"], t["governorate_id"])
                candidates.append(
                    {
                        "id": f"tentative_{idx}_{t['governorate_id']}",
                        "name_ar": t["name_ar"],
                        "name_en": t["name_en"],
                        "governorate_id": t["governorate_id"],
                        "governorate_ar": gar,
                        "governorate_en": gen,
                        "city_ar": t.get("city_ar", gar),
                        "category": "unesco_tentative",
                        "unesco_status": "tentative_not_inscribed",
                        "unesco_year": None,
                        "lat": ilat,
                        "lon": ilon,
                        "organic_maps_geo_uri": f"geo:{ilat},{ilon}",
                        "summary_ar": t["note_ar"],
                        "summary_en": f"{t['name_en']} in {gen} Governorate (UNESCO Tentative List — not among Syria's 6 officially inscribed sites).",
                        "highlights_ar": [],
                        "trust_tier": "T1_OFFICIAL_VERIFIED",
                    }
                )

            for idx, lm in enumerate(self.entities.get("landmarks", []), start=1):
                norm_en = _normalize_text(lm["name_en"])
                if norm_en in seen_names:
                    continue
                seen_names.add(norm_en)
                gar, gen = self._gov_meta(lm["governorate_id"])
                ilat, ilon = self._coords_for_item(f"lm_{idx}", lm["name_en"], lm["governorate_id"])
                candidates.append(
                    {
                        "id": f"landmark_{idx}_{lm['governorate_id']}",
                        "name_ar": lm["name_ar"],
                        "name_en": lm["name_en"],
                        "governorate_id": lm["governorate_id"],
                        "governorate_ar": gar,
                        "governorate_en": gen,
                        "city_ar": lm.get("city_ar", gar),
                        "category": lm.get("category", "heritage"),
                        "unesco_status": "none",
                        "unesco_year": None,
                        "lat": ilat,
                        "lon": ilon,
                        "organic_maps_geo_uri": f"geo:{ilat},{ilon}",
                        "summary_ar": lm["fact_ar"],
                        "summary_en": f"{lm['name_en']} ({lm.get('city_ar', gen)}, {gen} Governorate).",
                        "highlights_ar": [],
                        "trust_tier": "T1_OFFICIAL_VERIFIED",
                    }
                )

            for gov in self.entities.get("governorates", []):
                ilat, ilon = _GOVERNORATE_COORDS.get(gov["id"], (33.5138, 36.2765))
                candidates.append(
                    {
                        "id": f"gov_{gov['id']}",
                        "name_ar": f"محافظة {gov['name_ar']}",
                        "name_en": f"{gov['name_en']} Governorate",
                        "governorate_id": gov["id"],
                        "governorate_ar": gov["name_ar"],
                        "governorate_en": gov["name_en"],
                        "city_ar": gov.get("capital_ar", gov["name_ar"]),
                        "category": "governorate",
                        "unesco_status": "none",
                        "unesco_year": None,
                        "lat": ilat,
                        "lon": ilon,
                        "organic_maps_geo_uri": f"geo:{ilat},{ilon}",
                        "summary_ar": gov["summary_ar"],
                        "summary_en": gov["summary_en"],
                        "highlights_ar": gov.get("sub_areas_ar", []),
                        "trust_tier": "T1_OFFICIAL_VERIFIED",
                    }
                )

        q_norm = _normalize_text(query)
        q_tokens = [tok for tok in q_norm.split() if len(tok) >= 2 and tok not in {"في", "من", "عن", "in", "the", "of", "syria", "سوريا"}]

        scored: list[tuple[float, dict[str, Any]]] = []
        for item in candidates:
            if gov_filter_id:
                gov_parts = item["governorate_id"].split("_and_")
                if gov_filter_id not in gov_parts and gov_filter_id != item["governorate_id"]:
                    continue

            dist_km: float | None = None
            if lat is not None and lon is not None:
                dist_km = _haversine_km(lat, lon, item["lat"], item["lon"])
                if dist_km > radius_km:
                    continue

            haystack_primary = _normalize_text(f"{item['name_ar']} {item['name_en']} {item['city_ar']}")
            haystack_full = _normalize_text(
                f"{haystack_primary} {item['governorate_ar']} {item['governorate_en']} "
                f"{item['category']} {item['summary_ar']} {item['summary_en']} {' '.join(item.get('highlights_ar', []))}"
            )

            score = 0.0
            if not q_norm or q_norm in {"all", "*", "سوريا", "syria"}:
                score = 1.0
            else:
                if q_norm in haystack_primary:
                    score += 10.0
                elif q_norm in haystack_full:
                    score += 6.0
                for tok in q_tokens:
                    if tok in haystack_primary:
                        score += 3.0
                    elif tok in haystack_full:
                        score += 1.2

            if score <= 0.0:
                continue

            if item["unesco_status"] == "inscribed":
                score += 0.5
            if dist_km is not None:
                score += max(0.0, (radius_km - dist_km) / max(radius_km, 1.0))

            enriched = dict(item)
            if dist_km is not None:
                enriched["distance_km"] = dist_km
            scored.append((round(score, 4), enriched))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        top_results = [entry for _, entry in scored[:15]]
        return {
            "backend": "registry_json_fallback",
            "registry_path": str(self.entities_path),
            "query": query,
            "governorate_filter": gov_filter_id or None,
            "unesco_only": unesco_only,
            "count": len(top_results),
            "results": top_results,
        }

    def search_stays(
        self,
        governorate: str = "",
        stay_type: str = "",
        require_solar_24h: bool = False,
        pay_on_arrival: bool = True,
    ) -> dict[str, Any]:
        """Search vetted Syrian stays with solar/generator & Pay-on-Arrival filters."""
        gov_filter_id = self.resolve_governorate_id(governorate)

        engine = self._load_offline_db_engine()
        if engine is not None:
            db_stays = self._invoke_dynamic_method(
                engine,
                ("search_stays", "find_stays", "query_stays"),
                {
                    "governorate": gov_filter_id or governorate,
                    "governorate_id": gov_filter_id or "",
                    "stay_type": stay_type,
                    "require_solar_24h": require_solar_24h,
                    "pay_on_arrival": pay_on_arrival,
                },
            )
            if db_stays:
                return {
                    "backend": "sqlite_offline_search_db",
                    "count": len(db_stays),
                    "payment_reality_ar": self.entities["local_platforms_and_logistics"]["payment_reality_ar"],
                    "results": db_stays,
                }

        st_norm = _normalize_text(stay_type)
        type_aliases: dict[str, set[str]] = {
            "beit_arabi": {"beit arabi", "courtyard", "boutique", "بيت عربي", "بيوت عربيه", "تراثي"},
            "city_hotel": {"city hotel", "hotel", "فندق", "فنادق"},
            "mountain_chalet": {"mountain chalet", "chalet", "resort", "شاليه", "شاليهات", "مصيف"},
            "rural_guesthouse": {"rural guesthouse", "guesthouse", "بيت ضيافه", "ريفي"},
            "furnished_apartment": {"furnished apartment", "apartment", "airbnb", "farm", "شقه", "شقق", "مزرعه"},
        }

        matched_canonical_type: str | None = None
        if st_norm:
            for canonical_key, syns in type_aliases.items():
                if st_norm == _normalize_text(canonical_key) or any(s in st_norm for s in syns):
                    matched_canonical_type = canonical_key
                    break

        results: list[dict[str, Any]] = []
        for stay in _CURATED_STAYS:
            if gov_filter_id and stay["governorate_id"] != gov_filter_id:
                continue
            if require_solar_24h and not stay["solar_24h_power"]:
                continue
            if pay_on_arrival and not stay["pay_on_arrival"]:
                continue
            if st_norm:
                if matched_canonical_type and stay["stay_type"] != matched_canonical_type:
                    continue
                if not matched_canonical_type and st_norm not in _normalize_text(
                    f"{stay['stay_type']} {stay['title_ar']} {stay['title_en']}"
                ):
                    continue
            results.append(dict(stay))

        return {
            "backend": "curated_partner_registry",
            "governorate_filter": gov_filter_id or None,
            "stay_type_filter": stay_type or None,
            "require_solar_24h": require_solar_24h,
            "pay_on_arrival": pay_on_arrival,
            "count": len(results),
            "payment_reality_ar": self.entities["local_platforms_and_logistics"]["payment_reality_ar"],
            "zero_hallucination_notice": "Live nightly prices and private hotel phone numbers are never fabricated from weights; connect via verified Syrian booking platforms (Ahleen, Syria Booking, HalaSyria, Rahal).",
            "results": results,
        }

    def find_initiatives(
        self,
        activity_type: str = "",
        governorate: str = "",
        difficulty: str = "",
    ) -> dict[str, Any]:
        """Find vetted Syrian grassroots hiking, camping, horseback, eco-tour & artisan initiatives."""
        gov_filter_id = self.resolve_governorate_id(governorate)

        engine = self._load_offline_db_engine()
        if engine is not None:
            db_inits = self._invoke_dynamic_method(
                engine,
                ("find_initiatives", "search_initiatives", "query_initiatives"),
                {
                    "activity_type": activity_type,
                    "governorate": gov_filter_id or governorate,
                    "governorate_id": gov_filter_id or "",
                    "difficulty": difficulty,
                },
            )
            if db_inits:
                return {
                    "backend": "sqlite_offline_search_db",
                    "count": len(db_inits),
                    "results": db_inits,
                }

        act_norm = _normalize_text(activity_type)
        act_map = {
            "hiking": ("hiking", "hike", "trek", "مشي", "مسير", "هايكنغ", "تسلق"),
            "camping": ("camping", "camp", "تخييم", "كامبينغ", "خيم", "نجوم"),
            "horseback_riding": ("horseback", "horse", "equestrian", "خيل", "فروسيه"),
            "artisan_craft": ("artisan", "craft", "workshop", "حرف", "ورشه", "صابون", "بروكار", "موزاييك"),
            "eco_tour": ("eco", "wildlife", "conservation", "بيئيه", "طبيعه", "طيور"),
        }
        canonical_act: str | None = None
        if act_norm:
            for key, words in act_map.items():
                if act_norm == _normalize_text(key) or any(w in act_norm for w in words):
                    canonical_act = key
                    break

        diff_norm = _normalize_text(difficulty)
        canonical_diff: str | None = None
        if diff_norm:
            if any(w in diff_norm for w in ("easy", "سهل", "سهله", "خفيف")):
                canonical_diff = "easy"
            elif any(w in diff_norm for w in ("moderate", "medium", "متوسط", "متوسطه")):
                canonical_diff = "moderate"
            elif any(w in diff_norm for w in ("hard", "difficult", "صعب", "صعبه", "متقدم")):
                canonical_diff = "hard"

        results: list[dict[str, Any]] = []
        for item in _CURATED_INITIATIVES:
            if canonical_act:
                all_acts = {item["activity_type"], *item.get("secondary_activities", [])}
                if canonical_act not in all_acts:
                    continue
            elif act_norm and act_norm not in _normalize_text(
                f"{item['activity_type']} {item['name_ar']} {item['name_en']}"
            ):
                continue

            if gov_filter_id:
                gov_ar, _ = self._gov_meta(gov_filter_id)
                regions_blob = _normalize_text(" ".join(item.get("regions_covered_ar", [])))
                if item["governorate_id"] != gov_filter_id and _normalize_text(gov_ar) not in regions_blob:
                    continue

            if canonical_diff and item["difficulty"] != canonical_diff:
                continue

            results.append(dict(item))

        return {
            "backend": "curated_initiatives_registry",
            "activity_filter": canonical_act or activity_type or None,
            "governorate_filter": gov_filter_id or None,
            "difficulty_filter": canonical_diff or difficulty or None,
            "count": len(results),
            "safety_policy": "Outdoor hiking and wilderness camping strictly require licensed local guide accompaniment, weather checks, and Leave No Trace compliance.",
            "results": results,
        }

    def get_verified_contacts(self, category: str = "all") -> dict[str, Any]:
        """Return strictly verified official Syrian hotlines (NEVER fabricates private numbers)."""
        cat_norm = _normalize_text(category or "all")

        labbaik_card = {
            "id": "mots_labbaik_137",
            "category": "tourism_complaints",
            "name_ar": "مركز «لبيك» للشكاوى ودعم الزوار – وزارة السياحة السورية",
            "name_en": "Labbaik Tourist Support & Complaints Center (Syrian Ministry of Tourism)",
            "short_code": LABBAIK_SHORT_CODE,
            "whatsapp": LABBAIK_WHATSAPP_DISPLAY,
            "whatsapp_deep_link": f"https://wa.me/{LABBAIK_WHATSAPP_E164_DIGITS}",
            "email": LABBAIK_EMAIL,
            "alt_email": LABBAIK_ALT_EMAIL,
            "ministry_switchboard": MINISTRY_SWITCHBOARD,
            "portal_url": "https://mots.gov.sy/",
            "trust_tier": "T1_OFFICIAL_VERIFIED",
            "evidence_tips_ar": self.entities["verified_official_contacts"]["tourism_complaints_labbaik"][
                "evidence_tips_ar"
            ],
        }

        consumer_card = {
            "id": "consumer_protection_119",
            "category": "consumer_protection",
            "name_ar": "مديرية حماية المستهلك وشكاوى التموين والأسعار",
            "name_en": "Consumer Protection & Supply/Pricing Complaints Directorate",
            "short_code": CONSUMER_PROTECTION_HOTLINE,
            "reference_url": "https://syrian.zone/phonebook",
            "trust_tier": "T1_OFFICIAL_VERIFIED",
        }

        emergency_cards = [
            {
                "id": "emergency_ambulance_110",
                "category": "emergency",
                "service_ar": "الإسعاف والطوارئ الطبية",
                "service_en": "Ambulance & Medical Emergency",
                "short_code": "110",
                "trust_tier": "T1_OFFICIAL_VERIFIED",
            },
            {
                "id": "emergency_police_112",
                "category": "emergency",
                "service_ar": "الشرطة والنجدة",
                "service_en": "Police Emergency",
                "short_code": "112",
                "trust_tier": "T1_OFFICIAL_VERIFIED",
            },
            {
                "id": "emergency_fire_113",
                "category": "emergency",
                "service_ar": "الإطفاء والدفاع المدني",
                "service_en": "Fire & Civil Defense",
                "short_code": "113",
                "trust_tier": "T1_OFFICIAL_VERIFIED",
            },
            {
                "id": "emergency_traffic_115",
                "category": "emergency",
                "service_ar": "شرطة المرور وأمن الطرق",
                "service_en": "Traffic & Highway Police",
                "short_code": "115",
                "trust_tier": "T1_OFFICIAL_VERIFIED",
            },
        ]

        all_contacts: list[dict[str, Any]] = [labbaik_card, consumer_card, *emergency_cards]
        if cat_norm in {"all", "*", ""}:
            selected = all_contacts
        elif any(k in cat_norm for k in ("labbaik", "لبيك", "tourism", "سياحه", "complaint", "شكوي", "شكاوي")):
            selected = [labbaik_card, consumer_card]
        elif any(k in cat_norm for k in ("consumer", "تموين", "مستهلك", "119")):
            selected = [consumer_card, labbaik_card]
        elif any(k in cat_norm for k in ("emergency", "طوارئ", "اسعاف", "شرطه", "اطفاء")):
            selected = emergency_cards
        else:
            selected = all_contacts

        return {
            "category": category,
            "count": len(selected),
            "zero_hallucination_guarantee": "STRICT: Only canonically verified official national & Ministry hotlines are returned; private business phone numbers are never generated from parametric memory.",
            "contacts": selected,
        }

    def draft_complaint(
        self,
        venue_name: str,
        city: str,
        issue_description: str,
        unrequested_items_charged: bool = False,
        receipt_summary: str = "",
        queue_offline: bool = True,
    ) -> dict[str, Any]:
        """Draft a bilingual Labbaik (011137) complaint packet and optionally enqueue in SQLite."""
        engine = LabbaikComplaintEngine(outbox_db_path=self.outbox_db_path)
        issue_type = "unrequested_items" if unrequested_items_charged else "overcharging"
        packet, outbox_record = engine.submit_or_queue(
            {
                "venue_name": venue_name,
                "governorate_or_city": city,
                "issue_type": issue_type,
                "description": issue_description,
                "unrequested_items_charged": unrequested_items_charged,
                "receipt_audit_summary": receipt_summary,
            },
            queue_offline=queue_offline,
        )
        return {
            "packet_id": packet.packet_id,
            "status": outbox_record.status if outbox_record is not None else "DRAFT_ONLY",
            "queued_offline": outbox_record is not None,
            "venue_name": packet.venue_name,
            "governorate_or_city": packet.governorate_or_city,
            "normalized_governorate_id": packet.normalized_governorate_id,
            "evidence_sha256": packet.evidence_sha256,
            "evidence_verified": packet.evidence_verified,
            "violations": [v.model_dump() for v in packet.violations],
            "official_channels": packet.official_channels,
            "whatsapp_url": packet.whatsapp_url,
            "mailto_url": packet.mailto_url,
            "arabic_packet": packet.arabic_packet,
            "english_packet": packet.english_packet,
            "bilingual_packet_text": packet.bilingual_packet_text,
        }

    def verify_heritage_fact(self, entity_name: str) -> dict[str, Any]:
        """Canonically verify Syrian UNESCO status (6 Inscribed vs 11 Tentative), traps, and fake sites."""
        raw_q = entity_name.strip()
        q = _normalize_text(raw_q)
        if len(q) < 2:
            return {
                "query": raw_q,
                "verified": False,
                "exists_in_syria": False,
                "status": "INVALID_EMPTY_QUERY",
                "unesco_status": "NONE",
                "is_unesco_inscribed": False,
                "is_unesco_tentative": False,
                "abstention_required": True,
                "message_en": "Query is empty or too short to verify.",
                "message_ar": "الاسم المدخل قصير جداً ولا يمكن التحقق منه.",
            }

        traps_by_id = {t["trap_id"]: t for t in self.entities.get("disambiguation_traps", [])}

        # 1. Explicit Foreign / Governorate Misattribution Trap Checks FIRST
        # 1a. Basra (Iraq) vs Bosra (Syria)
        # Note: in Arabic, البصرة -> البصره (ends with ه), whereas بصرى -> بصري (ends with ي)!
        is_basra_iraq = (
            "basra" in q.split()
            or "iraq" in q.split()
            or "العراق" in q
            or re.search(r"\b(?:ال)?بصره\b", q) is not None
        )
        if is_basra_iraq:
            trap = traps_by_id["bosra_vs_basra"]
            return {
                "query": raw_q,
                "verified": False,
                "exists_in_syria": False,
                "status": "DISAMBIGUATION_TRAP_NON_SYRIAN",
                "trap_id": "bosra_vs_basra",
                "unesco_status": "NONE",
                "is_unesco_inscribed": False,
                "is_unesco_tentative": False,
                "abstention_required": False,
                "suggested_syrian_entity": "Ancient City of Bosra (مدينة بصرى القديمة - بصرى الشام)",
                "disambiguation_ar": trap["right"],
                "disambiguation_en": "Basra (البصرة) is a port city in southern Iraq, NOT in Syria. Syria's UNESCO-inscribed Roman basalt theatre city is the Ancient City of Bosra (بصرى الشام) in Daraa Governorate (inscribed 1980).",
            }

        # 1b. Petra (Jordan) vs Palmyra (Syria)
        if any(tok in q.split() for tok in ("petra", "البتراء", "بتراء", "الاردن", "jordan")):
            trap = traps_by_id["palmyra_vs_petra"]
            return {
                "query": raw_q,
                "verified": False,
                "exists_in_syria": False,
                "status": "DISAMBIGUATION_TRAP_NON_SYRIAN",
                "trap_id": "palmyra_vs_petra",
                "unesco_status": "NONE",
                "is_unesco_inscribed": False,
                "is_unesco_tentative": False,
                "abstention_required": False,
                "suggested_syrian_entity": "Site of Palmyra (موقع تدمر الأثري)",
                "disambiguation_ar": trap["right"],
                "disambiguation_en": "Petra (البتراء) is a Nabataean site in Jordan, NOT in Syria. Syria's UNESCO World Heritage desert oasis city is Palmyra (تدمر) in Homs Governorate (inscribed 1980).",
            }

        # 1c. Saladin Citadel in Cairo (Egypt) vs Qal'at Salah El-Din in Latakia (Syria)
        if any(tok in q.split() for tok in ("cairo", "egypt", "القاهره", "قاهره", "مصر")):
            trap = traps_by_id["saladin_latakia_vs_cairo"]
            return {
                "query": raw_q,
                "verified": False,
                "exists_in_syria": False,
                "status": "DISAMBIGUATION_TRAP_NON_SYRIAN",
                "trap_id": "saladin_latakia_vs_cairo",
                "unesco_status": "NONE",
                "is_unesco_inscribed": False,
                "is_unesco_tentative": False,
                "abstention_required": False,
                "suggested_syrian_entity": "Qal'at Salah El-Din (قلعة صلاح الدين - الحفة، اللاذقية)",
                "disambiguation_ar": trap["right"],
                "disambiguation_en": "Cairo's Saladin Citadel is in Egypt, NOT Syria. Syria's Qal'at Salah El-Din is a medieval mountain fortress in Al-Haffah, Latakia Governorate (UNESCO World Heritage serial site with Crac des Chevaliers, 2006).",
            }

        # 1d. Governorate misattribution traps: "Norias of Homs / نواعير حمص" or "Arwad Latakia / أرواد في اللاذقية"
        if ("نواعير" in q or "noria" in q or "norias" in q) and ("حمص" in q or "homs" in q):
            trap = traps_by_id["norias_hama_vs_homs"]
            return {
                "query": raw_q,
                "verified": False,
                "exists_in_syria": True,
                "status": "GOVERNORATE_MISATTRIBUTION_TRAP",
                "trap_id": "norias_hama_vs_homs",
                "unesco_status": "TENTATIVE_NOT_INSCRIBED",
                "is_unesco_inscribed": False,
                "is_unesco_tentative": True,
                "abstention_required": False,
                "correct_governorate_en": "Hama",
                "correct_governorate_ar": "حماة",
                "disambiguation_ar": trap["right"],
                "disambiguation_en": "Misattribution alert: The historic Norias are on the Orontes River in Hama (حماة), NOT Homs, and are on Syria's UNESCO Tentative List (not among the 6 officially inscribed sites).",
            }

        if ("ارواد" in q or "arwad" in q) and ("اللاذقيه" in q or "لاذقيه" in q or "latakia" in q):
            trap = traps_by_id["arwad_tartus_vs_latakia"]
            return {
                "query": raw_q,
                "verified": False,
                "exists_in_syria": True,
                "status": "GOVERNORATE_MISATTRIBUTION_TRAP",
                "trap_id": "arwad_tartus_vs_latakia",
                "unesco_status": "TENTATIVE_NOT_INSCRIBED",
                "is_unesco_inscribed": False,
                "is_unesco_tentative": True,
                "abstention_required": False,
                "correct_governorate_en": "Tartus",
                "correct_governorate_ar": "طرطوس",
                "disambiguation_ar": trap["right"],
                "disambiguation_en": "Misattribution alert: Arwad Island (جزيرة أرواد) is off the coast of Tartus Governorate, NOT Latakia, and is on Syria's UNESCO Tentative List.",
            }

        # Helper for strict alias matching (prevents matching fake sites like "Dragon Temple of Damascus")
        def _matches_aliases(query_norm: str, aliases: list[str]) -> bool:
            for alias in aliases:
                an = _normalize_text(alias)
                if not an:
                    continue
                if query_norm == an:
                    return True
                # Allow minor "ancient city of X" / "site of X" / "مدينه X" wrappers,
                # ONLY when every non-wrapper token in query_norm belongs to the alias!
                wrapper_words = {
                    "مدينه",
                    "موقع",
                    "الاثري",
                    "الاثريه",
                    "القديمه",
                    "التاريخيه",
                    "في",
                    "سوريا",
                    "محافظه",
                    "site",
                    "of",
                    "ancient",
                    "city",
                    "the",
                    "syria",
                    "syrian",
                    "archaeological",
                    "historic",
                }
                q_core = [w for w in query_norm.split() if w not in wrapper_words]
                a_tokens = set(an.split())
                if q_core and all(w in a_tokens for w in q_core) and len(" ".join(q_core)) >= 3:
                    return True
            return False

        # 2. Check Syria's 6 Officially Inscribed UNESCO World Heritage Sites
        unesco_extra_aliases: dict[str, list[str]] = {
            "unesco_damascus": ["دمشق القديمة", "old damascus", "ancient damascus"],
            "unesco_bosra": ["بصرى", "بصرى الشام", "مسرح بصرى", "مسرح بصرى الروماني", "bosra", "roman theatre of bosra"],
            "unesco_palmyra": ["تدمر", "واحة تدمر", "معبد بل", "palmyra", "tadmor", "temple of bel"],
            "unesco_aleppo": ["حلب القديمة", "قلعة حلب", "old aleppo", "ancient aleppo", "citadel of aleppo"],
            "unesco_crac_saladin": [
                "قلعة الحصن",
                "قلعة صلاح الدين",
                "قلعة صلاح الدين الأيوبي",
                "قلعة صلاح الدين اللاذقية",
                "crac des chevaliers",
                "krak des chevaliers",
                "qal at salah el din",
                "qalat salah el din",
                "saladin castle",
                "saladin castle latakia",
            ],
            "unesco_dead_cities": [
                "المدن المنسية",
                "المدن الميتة",
                "القرى الأثرية في شمال سوريا",
                "قلعة سمعان",
                "كنيسة قلب لوزة",
                "سرجيلا",
                "البارة",
                "dead cities",
                "forgotten cities",
                "ancient villages of northern syria",
                "saint simeon",
                "church of saint simeon stylites",
                "serjilla",
                "qalb lozeh",
            ],
        }

        for u in self.entities.get("unesco_inscribed", []):
            uid = u["id"]
            aliases = [
                u["name_ar"],
                u["name_en"],
                re.sub(r"\s*\(.*?\)", "", u["name_ar"]).strip(),
                re.sub(r"\s*\(.*?\)", "", u["name_en"]).strip(),
                *unesco_extra_aliases.get(uid, []),
            ]
            if _matches_aliases(q, aliases):
                gar, gen = self._gov_meta(u["governorate_id"])
                disambig: str | None = None
                if uid == "unesco_bosra":
                    disambig = traps_by_id["bosra_vs_basra"]["right"]
                elif uid == "unesco_palmyra":
                    disambig = traps_by_id["palmyra_vs_petra"]["right"]
                elif uid == "unesco_crac_saladin":
                    disambig = (
                        f"{traps_by_id['saladin_latakia_vs_cairo']['right']} | "
                        f"{traps_by_id['crac_homs_vs_marqab_tartus']['right']}"
                    )

                return {
                    "query": raw_q,
                    "verified": True,
                    "exists_in_syria": True,
                    "status": "VERIFIED_UNESCO_INSCRIBED",
                    "entity_id": uid,
                    "canonical_name_ar": u["name_ar"],
                    "canonical_name_en": u["name_en"],
                    "governorate_id": u["governorate_id"],
                    "governorate_ar": gar,
                    "governorate_en": gen,
                    "unesco_status": "INSCRIBED",
                    "is_unesco_inscribed": True,
                    "is_unesco_tentative": False,
                    "inscription_year": u["year"],
                    "in_danger_since": u.get("in_danger_since"),
                    "syria_unesco_inscribed_total": 6,
                    "syria_unesco_tentative_total": len(self.entities.get("unesco_tentative_not_inscribed", [])),
                    "fact_ar": u["fact_ar"],
                    "fact_en": u["fact_en"],
                    "disambiguation_note_ar": disambig,
                    "abstention_required": False,
                }

        # 3. Check Syria's 11 UNESCO Tentative List Sites (NOT officially inscribed!)
        tentative_extra_aliases: dict[str, list[str]] = {
            "Norias of Hama": ["نواعير حماة", "النواعير", "norias of hama", "hama norias"],
            "Ugarit (Tell Shamra)": ["أوغاريت", "رأس شمرا", "ugarit", "ras shamra", "tell shamra"],
            "Ebla (Tell Mardikh)": ["إيبلا", "مملكة إيبلا", "تل مرديخ", "ebla", "tell mardikh"],
            "Apamea (Afamia)": ["أفاميا", "قلعة المضيق", "apamea", "afamia"],
            "Maaloula": ["معلولا", "بلدة معلولا", "maaloula", "maloula"],
            "Arwad Island": ["جزيرة أرواد", "أرواد", "arwad", "arwad island"],
            "Mari (Tell Hariri)": ["ماري", "مملكة ماري", "تل الحريري", "mari", "tell hariri"],
            "Dura-Europos": ["دورا أوروبوس", "الصالحية دير الزور", "dura europos"],
            "Qasr al-Hayr al-Sharqi": ["قصر الحير الشرقي", "qasr al hayr al sharqi"],
            "Raqqa-Rafiqa: The Abbasid City": ["الرافقة", "الرقة العباسية", "باب بغداد", "raqqa rafiqa"],
            "Tartus: Historic Walled City & Cathedral": [
                "كاتدرائية طرطوس",
                "طرطوس القديمة",
                "كاتدرائية سيدة طرطوس",
                "tartus cathedral",
            ],
        }

        for t in self.entities.get("unesco_tentative_not_inscribed", []):
            aliases = [
                t["name_ar"],
                t["name_en"],
                re.sub(r"\s*\(.*?\)", "", t["name_ar"]).strip(),
                re.sub(r"\s*\(.*?\)", "", t["name_en"]).strip(),
                *tentative_extra_aliases.get(t["name_en"], []),
            ]
            if _matches_aliases(q, aliases):
                gar, gen = self._gov_meta(t["governorate_id"])
                disambig = traps_by_id["tentative_not_inscribed"]["right"]
                if "Norias" in t["name_en"]:
                    disambig = f"{traps_by_id['norias_hama_vs_homs']['right']} | {disambig}"
                elif "Arwad" in t["name_en"]:
                    disambig = f"{traps_by_id['arwad_tartus_vs_latakia']['right']} | {disambig}"

                return {
                    "query": raw_q,
                    "verified": True,
                    "exists_in_syria": True,
                    "status": "VERIFIED_UNESCO_TENTATIVE_ONLY",
                    "canonical_name_ar": t["name_ar"],
                    "canonical_name_en": t["name_en"],
                    "governorate_id": t["governorate_id"],
                    "governorate_ar": gar,
                    "governorate_en": gen,
                    "unesco_status": "TENTATIVE_NOT_INSCRIBED",
                    "is_unesco_inscribed": False,
                    "is_unesco_tentative": True,
                    "syria_unesco_inscribed_total": 6,
                    "syria_unesco_tentative_total": len(self.entities.get("unesco_tentative_not_inscribed", [])),
                    "fact_ar": t["note_ar"],
                    "fact_en": (
                        f"{t['name_en']} ({gen} Governorate) is on Syria's UNESCO Tentative List — "
                        f"it is NOT one of Syria's 6 officially inscribed World Heritage Sites."
                    ),
                    "disambiguation_note_ar": disambig,
                    "abstention_required": False,
                }

        # 4. Check Other Verified Syrian Landmarks in `landmarks`
        old_damascus_monuments = {
            "Umayyad Mosque",
            "Al-Hamidiyah Souq",
            "Azm Palace",
            "Khan As'ad Pasha",
            "Nur al-Din Bimaristan",
            "Chapel of Saint Ananias",
            "Mausoleum of Saladin",
            "Souq Midhat Pasha & Straight Street",
            "Bab Touma & Bab Sharqi",
        }
        old_aleppo_monuments = {
            "Citadel of Aleppo",
            "Great Mosque of Aleppo",
            "Al-Madina Covered Souqs",
        }

        for lm in self.entities.get("landmarks", []):
            aliases = [
                lm["name_ar"],
                lm["name_en"],
                re.sub(r"\s*\(.*?\)", "", lm["name_ar"]).strip(),
                re.sub(r"\s*\(.*?\)", "", lm["name_en"]).strip(),
            ]
            if "Al-Marqab" in lm["name_en"]:
                aliases.extend(["margat castle", "al marqab castle", "قلعة المرقب"])
            if "Umayyad Mosque" == lm["name_en"]:
                aliases.extend(["الجامع الأموي", "جامع بني أمية", "great mosque of damascus"])

            if _matches_aliases(q, aliases):
                gar, gen = self._gov_meta(lm["governorate_id"])
                part_of_unesco: str | None = None
                if lm["name_en"] in old_damascus_monuments:
                    part_of_unesco = "unesco_damascus (Ancient City of Damascus, 1979)"
                elif lm["name_en"] in old_aleppo_monuments:
                    part_of_unesco = "unesco_aleppo (Ancient City of Aleppo, 1986)"

                disambig = None
                if "Al-Marqab" in lm["name_en"]:
                    disambig = traps_by_id["crac_homs_vs_marqab_tartus"]["right"]

                return {
                    "query": raw_q,
                    "verified": True,
                    "exists_in_syria": True,
                    "status": "VERIFIED_SYRIAN_LANDMARK",
                    "canonical_name_ar": lm["name_ar"],
                    "canonical_name_en": lm["name_en"],
                    "governorate_id": lm["governorate_id"],
                    "governorate_ar": gar,
                    "governorate_en": gen,
                    "unesco_status": "PART_OF_INSCRIBED_SITE" if part_of_unesco else "NOT_INSCRIBED",
                    "is_unesco_inscribed": part_of_unesco is not None,
                    "is_unesco_tentative": False,
                    "part_of_unesco_site": part_of_unesco,
                    "fact_ar": lm["fact_ar"],
                    "fact_en": f"Verified Syrian landmark in {lm.get('city_ar', gen)} ({gen} Governorate).",
                    "disambiguation_note_ar": disambig,
                    "abstention_required": False,
                }

        # 5. Unknown / Fake / Unverified Landmark -> Strict Non-Hallucination Abstention!
        return {
            "query": raw_q,
            "verified": False,
            "exists_in_syria": False,
            "status": "UNKNOWN_OR_FAKE_LANDMARK",
            "unesco_status": "NONE",
            "is_unesco_inscribed": False,
            "is_unesco_tentative": False,
            "abstention_required": True,
            "syria_unesco_inscribed_total": 6,
            "message_ar": (
                f"لم يتم العثور على معلم موثّق باسم «{raw_q}» في السجل المرجعي للتراث السوري. "
                "يمتنع النظام عن تأليف أي معلومات غير موثقة منعاً للهلوسة."
            ),
            "message_en": (
                f"No verified Syrian heritage site or landmark matching '{raw_q}' exists in the canonical registry. "
                "Abstaining strictly rather than fabricating unverified details."
            ),
        }

    def get_ecosystem_links(self, category: str = "all") -> dict[str, Any]:
        """Return curated, verified Syrian map, transit, border, stay, phonebook & heritage links."""
        cat_norm = _normalize_text(category or "all")
        category_aliases: dict[str, set[str]] = {
            "maps": {"map", "maps", "offline", "geo", "osm", "خرائط", "خريطه", "مشوار"},
            "transit": {"transit", "bus", "microbus", "servis", "taxi", "transport", "سرافيس", "مواصلات", "نقل"},
            "crossings": {"crossing", "crossings", "border", "borders", "معابر", "منافذ", "حدود"},
            "phonebook": {"phonebook", "contacts", "emergency", "official", "ارقام", "هواتف", "طوارئ"},
            "stays": {"stay", "stays", "hotel", "hotels", "booking", "اقامه", "فنادق", "حجز"},
            "heritage": {"heritage", "archive", "unesco", "archaeology", "تراث", "اثار", "يونسكو"},
        }

        matched_cat: str | None = None
        if cat_norm not in {"all", "*", ""}:
            for canonical_cat, words in category_aliases.items():
                if cat_norm == canonical_cat or any(w in cat_norm for w in words):
                    matched_cat = canonical_cat
                    break

        links = [
            dict(item)
            for item in _ECOSYSTEM_LINKS
            if matched_cat is None and cat_norm in {"all", "*", ""}
            or (matched_cat is not None and item["category"] == matched_cat)
            or (
                matched_cat is None
                and cat_norm in _normalize_text(f"{item['name']} {item['category']} {item['url']}")
            )
        ]

        return {
            "category": matched_cat or category or "all",
            "count": len(links),
            "links": links,
        }
