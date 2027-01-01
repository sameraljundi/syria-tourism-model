"""Deterministic Offline SQLite + FTS5 + R-Tree Geospatial & Tourism Pack Builder.

Compiles `data/offline_pack/syria_tourism_offline.sqlite` from `data/registry/syria_entities.json`
and curated Syria-wide enrichment records covering all 14 governorates:
  - `governorates` (14 governorates with centroid lat/lon, multilingual names, sub-areas, summaries)
  - `unesco_registry` (exact 6 officially inscribed UNESCO sites + 11 Tentative List dossiers)
  - `places` (74+ canonical landmarks, UNESCO sites, Tentative sites, historic quarters, and regional culinary icons)
  - `places_fts` (SQLite FTS5 virtual table indexed over normalized Arabic + dialect aliases + EN/FR/TR)
  - `places_rtree` (SQLite R-Tree spatial index over `(id, min_lat, max_lat, min_lon, max_lon)`)
  - `stays_guide` (curated local booking platforms & representative stay profiles — ZERO fake private phones/prices)
  - `initiatives` (vetted local hiking, camping, horseback, eco-tourism, and artisan workshops)
  - `transit_and_crossings` (modeled on syrian.zone/transit, syrian.zone/crossings, YallaGo, Organic Maps, Masar)
  - `verified_contacts` (T1_OFFICIAL_VERIFIED Labbaik 011137, +963 934 137 137, 119, 112, 110, 113, 115)
"""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import urllib.parse
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.governorates import GOVERNORATE_NAMES
from search_geo.arabic_normalizer import normalize_for_fts
from search_geo.query_engine import DEFAULT_DB_PATH

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REGISTRY_PATH = REPO_ROOT / "data" / "registry" / "syria_entities.json"

# Regex guard to enforce ZERO private phone numbers or fake live USD/SYP prices in stays_guide & initiatives
_FORBIDDEN_PRIVATE_PHONE_RE = re.compile(r"(?:\+963|00963|09\d|011\d)\s*[\d\s\-]{5,}")
_FORBIDDEN_LIVE_PRICE_RE = re.compile(r"(?:\$\s*\d+|\d+\s*(?:دولار|USD|ل\.س|ليرة سورية)\s*/\s*ليلة)", re.IGNORECASE)

# Centroid coordinates + French/Turkish names for all 14 Syrian governorates
GOVERNORATE_GEO_META: Dict[str, Dict[str, Any]] = {
    "damascus": {"lat": 33.5138, "lon": 36.2765, "name_fr": "Damas", "name_tr": "Şam"},
    "rif_dimashq": {"lat": 33.5722, "lon": 36.4028, "name_fr": "Rif Dimashq (Damas-Campagne)", "name_tr": "Rif Şam"},
    "aleppo": {"lat": 36.2021, "lon": 37.1343, "name_fr": "Alep", "name_tr": "Halep"},
    "homs": {"lat": 34.7324, "lon": 36.7137, "name_fr": "Homs", "name_tr": "Humus"},
    "hama": {"lat": 35.1318, "lon": 36.7578, "name_fr": "Hama", "name_tr": "Hama"},
    "latakia": {"lat": 35.5317, "lon": 35.7918, "name_fr": "Lattaquié", "name_tr": "Lazkiye"},
    "tartus": {"lat": 34.8890, "lon": 35.8866, "name_fr": "Tartous", "name_tr": "Tartus"},
    "idlib": {"lat": 35.9306, "lon": 36.6339, "name_fr": "Idleb", "name_tr": "İdlib"},
    "daraa": {"lat": 32.6189, "lon": 36.1021, "name_fr": "Deraa", "name_tr": "Dera"},
    "as_suwayda": {"lat": 32.7090, "lon": 36.5695, "name_fr": "Soueïda", "name_tr": "Süveyda"},
    "quneitra": {"lat": 33.1259, "lon": 35.8246, "name_fr": "Kuneitra", "name_tr": "Kuneytra"},
    "deir_ez_zor": {"lat": 35.3359, "lon": 40.1408, "name_fr": "Deir ez-Zor", "name_tr": "Deyrizor"},
    "raqqa": {"lat": 35.9528, "lon": 39.0079, "name_fr": "Raqqa", "name_tr": "Rakka"},
    "al_hasakah": {"lat": 36.5024, "lon": 40.7477, "name_fr": "Hassaké", "name_tr": "Haseke"},
}


def make_organic_maps_uri(lat: float, lon: float, label: str) -> str:
    """Format an offline-ready `geo:` URI compatible with Organic Maps, OsmAnd, and Masar."""
    encoded = urllib.parse.quote(label, safe="")
    return f"geo:{lat:.4f},{lon:.4f}?q={lat:.4f},{lon:.4f}({encoded})"


def make_osm_url(lat: float, lon: float, zoom: int = 15) -> str:
    """Format a deterministic OpenStreetMap permalink."""
    return f"https://www.openstreetmap.org/?mlat={lat:.4f}&mlon={lon:.4f}#map={zoom}/{lat:.4f}/{lon:.4f}"


# Canonical curated places covering all 14 governorates, 6 inscribed UNESCO sites,
# 11 Tentative UNESCO sites, 53+ heritage landmarks, and regional culinary & craft icons.
CURATED_PLACES: List[Dict[str, Any]] = [
    # ==================== 1. DAMASCUS (دمشق) ====================
    {
        "slug": "ancient_city_of_damascus",
        "governorate_id": "damascus",
        "city_ar": "دمشق القديمة",
        "category": "unesco_heritage",
        "unesco_status": "inscribed",
        "unesco_year": 1979,
        "unesco_id": "unesco_damascus",
        "name_ar": "مدينة دمشق القديمة",
        "name_en": "Ancient City of Damascus",
        "name_fr": "Ancienne ville de Damas",
        "name_tr": "Şam Antik Kenti",
        "aliases_ar": "الشام القديمة | البلد القديم | دمشق التاريخية | سور دمشق | أول موقع يونسكو في سوريا",
        "lat": 33.5114,
        "lon": 36.3064,
        "summary_ar": "أول موقع سوري أُدرج رسميًا على لائحة التراث العالمي لليونسكو عام 1979، وتعد من أقدم المدن المأهولة باستمرار في العالم منذ الألفية الثالثة ق.م، وتضم الجامع الأموي وقلعة دمشق وسوق الحميدية وقصر العظم والشارع المستقيم وباب توما وباب شرقي.",
        "summary_en": "Syria's first officially inscribed UNESCO World Heritage Site (1979), encompassing the Umayyad Mosque, Damascus Citadel, Al-Hamidiyah Souq, Azm Palace, Straight Street, and Bab Touma.",
        "access_notes_ar": "معظم أزقة دمشق القديمة مخصصة للمشاة؛ يُنصح بالنزول عند مدخل سوق الحميدية أو ساحة باب توما.",
    },
    {
        "slug": "umayyad_mosque_damascus",
        "governorate_id": "damascus",
        "city_ar": "دمشق القديمة",
        "category": "heritage_religious",
        "unesco_status": "inscribed",
        "unesco_year": 1979,
        "unesco_id": "unesco_damascus",
        "name_ar": "الجامع الأموي الكبير بدمشق",
        "name_en": "Umayyad Mosque of Damascus",
        "name_fr": "Grande Mosquée des Omeyyades de Damas",
        "name_tr": "Şam Emevi Camii",
        "aliases_ar": "الجامع الأموي | جامع بني أمية الكبير | الأموي بالشام",
        "lat": 33.5119,
        "lon": 36.3066,
        "summary_ar": "بُني بين عامي 705 و715م في عهد الخليفة الأموي الوليد بن عبد الملك في قلب دمشق القديمة، ويضم ضريح النبي يحيى (يوحنا المعمدان) وفسيفساء أموية مذهّبة فريدة وثلاث مآذن تاريخية.",
        "summary_en": "Built between 705 and 715 CE under Caliph al-Walid I in the heart of Old Damascus, renowned for its golden Umayyad mosaics and the shrine of John the Baptist (Prophet Yahya).",
        "access_notes_ar": "يُراعى اللباس المحتشم عند الزيارة؛ يقع في نهاية سوق الحميدية.",
    },
    {
        "slug": "al_hamidiyah_souq",
        "governorate_id": "damascus",
        "city_ar": "دمشق القديمة",
        "category": "souq",
        "unesco_status": "inscribed",
        "unesco_year": 1979,
        "unesco_id": "unesco_damascus",
        "name_ar": "سوق الحميدية",
        "name_en": "Al-Hamidiyah Souq",
        "name_fr": "Souk Al-Hamidiyeh",
        "name_tr": "Hamidiye Çarşısı",
        "aliases_ar": "الحميدية | سوق الحميدية المسقوف | أعمدة جوبيتر",
        "lat": 33.5113,
        "lon": 36.3021,
        "summary_ar": "أشهر الأسواق المسقوفة في دمشق القديمة، يمتد نحو 600 متر من شارع النصر وقلعة دمشق حتى أعمدة معبد جوبيتر والجامع الأموي، ويشتهر بالحرف التقليدية والأقمشة وبوظة بكداش.",
        "summary_en": "Old Damascus's iconic 600-meter covered bazaar stretching from Damascus Citadel to the Temple of Jupiter columns and Umayyad Mosque.",
        "access_notes_ar": "سوق مشاة مسقوف ومبلط بالحجر البازلتي.",
    },
    {
        "slug": "bakdash_booza_hamidiyah",
        "governorate_id": "damascus",
        "city_ar": "دمشق القديمة (سوق الحميدية)",
        "category": "food_heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "بوظة بكداش في سوق الحميدية",
        "name_en": "Bakdash Arabic Ice Cream (Booza) in Al-Hamidiyah Souq",
        "name_fr": "Glace arabe Bakdash (Souk Al-Hamidiyeh)",
        "name_tr": "Hamidiye Çarşısı Bakdaş Dondurması",
        "aliases_ar": "بكداش | بوظة بكداش | البوظة العربية الدمشقية | بوظه بكداش بالحميدية",
        "lat": 33.5111,
        "lon": 36.3032,
        "summary_ar": "أشهر محل للبوظة العربية الدمشقية التقليدية منذ عام 1895 في قلب سوق الحميدية بدمشق القديمة؛ تُدقّ البوظة يدويًا بالمستكة والسحلب وتُغطى بالفستق الحلبي (تختلف عن حلويات حي الميدان).",
        "summary_en": "Historic Damascene pounded mastic-and-sahlab ice cream (booza) parlor operating since 1895 inside Al-Hamidiyah Souq, topped with crushed Aleppo pistachios.",
        "access_notes_ar": "يقع في منتصف سوق الحميدية بدمشق القديمة.",
    },
    {
        "slug": "azm_palace_damascus",
        "governorate_id": "damascus",
        "city_ar": "دمشق القديمة",
        "category": "museum_palace",
        "unesco_status": "inscribed",
        "unesco_year": 1979,
        "unesco_id": "unesco_damascus",
        "name_ar": "قصر العظم (متحف التقاليد الشعبية)",
        "name_en": "Azm Palace (Museum of Popular Traditions)",
        "name_fr": "Palais Azem",
        "name_tr": "Azm Sarayı",
        "aliases_ar": "قصر العظم | متحف التقاليد الشعبية والصناعات اليدوية",
        "lat": 33.5102,
        "lon": 36.3068,
        "summary_ar": "تحفة العمارة الدمشقية العثمانية بناه أسعد باشا العظم عام 1749م جنوب الجامع الأموي بالحجر الأبلق والبحرات وأشجار الياسمين والنارنج، ويؤدي اليوم وظيفة متحف التقاليد الشعبية.",
        "summary_en": "1749 Ottoman-Damascene ablaq courtyard palace built by As'ad Pasha al-Azm near the Umayyad Mosque, now serving as the Museum of Popular Traditions.",
        "access_notes_ar": "يقع جنوب الجامع الأموي قرب سوق البزورية.",
    },
    {
        "slug": "al_midan_sweets_quarter",
        "governorate_id": "damascus",
        "city_ar": "دمشق (حي الميدان)",
        "category": "food_neighborhood",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "حي الميدان وحلويات الميدان الدمشقية",
        "name_en": "Al-Midan Quarter & Traditional Damascene Sweets",
        "name_fr": "Quartier Al-Midan et pâtisseries damascènes",
        "name_tr": "Şam El-Meydan Mahallesi ve Tatlıcıları",
        "aliases_ar": "الميدان | حلويات الميدان | الجزماتية | كنافة ومعمول الميدان",
        "lat": 33.4922,
        "lon": 36.2981,
        "summary_ar": "حي دمشقي عريق يمتد جنوب السور القديم على طريق الحج الشامي، ويُعد عاصمة الحلويات الدمشقية والمأكولات الشعبية (الكنافة النابلسية والشامية، المعمول، البقلاوة، المبرومة، الهريسة، الفتات، والشاورما في شارع الجزماتية).",
        "summary_en": "Historic Damascus district south of the Old City famed as the capital of traditional Damascene sweets (ma'amoul, kunafa, baklava, harisseh) and Jazmatiyeh street food.",
        "access_notes_ar": "يمكن الوصول إليه بسهولة بسيارة أجرة أو عبر خطوط النقل من مركز المدينة.",
    },
    {
        "slug": "sulaymaniyah_takiyya",
        "governorate_id": "damascus",
        "city_ar": "دمشق",
        "category": "heritage_craft",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "التكية السليمانية وسوق المهن اليدوية",
        "name_en": "Sulaymaniyah Takiyya & Handicrafts Market",
        "name_fr": "Tekiyeh Souleymaniyeh et marché de l'artisanat",
        "name_tr": "Şam Süleymaniye Külliyesi ve El Sanatları Çarşısı",
        "aliases_ar": "التكية السليمانية | سوق المهن اليدوية | البروكار الدمشقي والموزاييك",
        "lat": 33.5126,
        "lon": 36.2914,
        "summary_ar": "مجمع معماري عثماني صممه المعمار سنان في القرن السادس عشر على ضفة نهر بردى بجوار المتحف الوطني بدمشق، ويحتضن سوق المهن اليدوية التراثية كحياكة البروكار الدمشقي وتطعيم الخشب بالموزاييك والصدف والزجاج المنفوخ والنحاسيات.",
        "summary_en": "16th-century Ottoman complex designed by Mimar Sinan along the Barada River, housing Damascus's premier traditional handicrafts market for Damascene brocade, wood mosaic, and blown glass.",
        "access_notes_ar": "تقع في وسط دمشق مقابل المتحف الوطني وجسر فكتوريا.",
    },
    {
        "slug": "mount_qasioun",
        "governorate_id": "damascus",
        "city_ar": "دمشق",
        "category": "nature_viewpoint",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "جبل قاسيون",
        "name_en": "Mount Qasioun",
        "name_fr": "Mont Qasioun",
        "name_tr": "Kasiyun Dağı",
        "aliases_ar": "قاسيون | مطل قاسيون | إطلالة الشام بالليل",
        "lat": 33.5322,
        "lon": 36.2789,
        "summary_ar": "الجبل المطل مباشرة على مدينة دمشق بارتفاع يقارب 1150م، ويشتهر بإطلالته الليلية البانورامية الساحرة على كامل العاصمة ومشروباته الساخنة ومغارة الدم التاريخية (ولا توجد فيه شلالات).",
        "summary_en": "The mountain overlooking Damascus (~1,150 m), famous for its panoramic nighttime city views and warm hillside cafés.",
        "access_notes_ar": "الوصول بالسيارة عبر طريق المهاجرين أو ركن الدين.",
    },
    {
        "slug": "khan_asad_pasha",
        "governorate_id": "damascus",
        "city_ar": "دمشق القديمة (البزورية)",
        "category": "heritage",
        "unesco_status": "inscribed",
        "unesco_year": 1979,
        "unesco_id": "unesco_damascus",
        "name_ar": "خان أسعد باشا العظم",
        "name_en": "Khan As'ad Pasha",
        "name_fr": "Khan Assad Pacha",
        "name_tr": "Esad Paşa Hanı",
        "aliases_ar": "خان أسعد باشا | سوق البزورية",
        "lat": 33.5094,
        "lon": 36.3069,
        "summary_ar": "أكبر وأفخم خانات دمشق القديمة، شُيّد عام 1752م في سوق البزورية بالحجر الأبلق الأسود والأبيض وتسع قباب مهيبة.",
        "summary_en": "The grandest caravanserai of Old Damascus, built in 1752 in Al-Buzuriyah Souq with black-and-white ablaq masonry and domes.",
        "access_notes_ar": "يقع داخل سوق البزورية جنوب قصر العظم.",
    },
    {
        "slug": "nur_al_din_bimaristan",
        "governorate_id": "damascus",
        "city_ar": "دمشق القديمة",
        "category": "museum",
        "unesco_status": "inscribed",
        "unesco_year": 1979,
        "unesco_id": "unesco_damascus",
        "name_ar": "البيمارستان النوري (متحف الطب والعلوم عند العرب)",
        "name_en": "Nur al-Din Bimaristan",
        "name_fr": "Bimaristan Nour al-Din",
        "name_tr": "Nureddin Bimaristanı",
        "aliases_ar": "البيمارستان النوري | متحف الطب والعلوم",
        "lat": 33.5101,
        "lon": 36.3027,
        "summary_ar": "مستشفى ومدرسة طبية تاريخية أنشأها نور الدين زنكي عام 1154م في دمشق القديمة، ويضم متحف الطب والعلوم عند العرب.",
        "summary_en": "Historic 1154 CE hospital and medical academy founded by Nur al-Din Zangi in Old Damascus, housing the Museum of Arabic Medicine and Science.",
        "access_notes_ar": "يقع قرب سوق الخياطين والحريقة جنوب سوق الحميدية.",
    },
    {
        "slug": "national_museum_damascus",
        "governorate_id": "damascus",
        "city_ar": "دمشق",
        "category": "museum",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "المتحف الوطني بدمشق",
        "name_en": "National Museum of Damascus",
        "name_fr": "Musée national de Damas",
        "name_tr": "Şam Ulusal Müzesi",
        "aliases_ar": "متحف دمشق الوطني | المتحف الوطني",
        "lat": 33.5126,
        "lon": 36.2900,
        "summary_ar": "أهم المتاحف الأثرية في سوريا، تأسس عام 1919م ويضم بوابة قصر الحير الغربي ورقيم أبجدية أوغاريت وكنوز ماري وإيبلا وتدمر ودورا أوروبوس.",
        "summary_en": "Syria's premier archaeological museum featuring the facade of Qasr al-Hayr al-Gharbi, the Ugarit cuneiform alphabet tablet, and treasures from Mari, Ebla, Palmyra, and Dura-Europos.",
        "access_notes_ar": "يقع غرب التكية السليمانية وسط دمشق.",
    },
    {
        "slug": "chapel_of_saint_ananias",
        "governorate_id": "damascus",
        "city_ar": "باب شرقي، دمشق القديمة",
        "category": "heritage_religious",
        "unesco_status": "inscribed",
        "unesco_year": 1979,
        "unesco_id": "unesco_damascus",
        "name_ar": "كنيسة القديس حنانيا",
        "name_en": "Chapel of Saint Ananias",
        "name_fr": "Chapelle Saint-Ananie",
        "name_tr": "Aziz Hananya Kilisesi",
        "aliases_ar": "كنيسة حنانيا | بيت حنانيا",
        "lat": 33.5111,
        "lon": 36.3168,
        "summary_ar": "كنيسة حجرية تاريخية تحت مستوى الأرض في حي باب شرقي بدمشق القديمة، تُعد من أقدم مواقع العبادة المسيحية المرتبطة بالقديس حنانيا وبولس الرسول.",
        "summary_en": "Ancient subterranean stone chapel near Bab Sharqi in Old Damascus associated with Saint Ananias and the Apostle Paul.",
        "access_notes_ar": "تقع على مسافة مشي قصيرة بين باب توما وباب شرقي.",
    },
    {
        "slug": "mausoleum_of_saladin_damascus",
        "governorate_id": "damascus",
        "city_ar": "دمشق القديمة (العمارة)",
        "category": "heritage",
        "unesco_status": "inscribed",
        "unesco_year": 1979,
        "unesco_id": "unesco_damascus",
        "name_ar": "ضريح صلاح الدين الأيوبي بدمشق",
        "name_en": "Mausoleum of Saladin in Damascus",
        "name_fr": "Mausolée de Saladin à Damas",
        "name_tr": "Şam Selahaddin Eyyubi Türbesi",
        "aliases_ar": "ضريح صلاح الدين | قبر صلاح الدين الأيوبي | المدرسة العزيزية",
        "lat": 33.5126,
        "lon": 36.3064,
        "summary_ar": "يقع عند الجدار الشمالي للجامع الأموي الكبير في حي الكلاسة/العمارة بدمشق القديمة ضمن حديقة المدرسة العزيزية، ويضم ضريح السلطان صلاح الدين الأيوبي المتوفى بدمشق عام 1193م.",
        "summary_en": "Located immediately north of the Umayyad Mosque in Old Damascus (Aziziyah Madrasa garden), housing the tomb of Sultan Saladin (d. 1193 CE).",
        "access_notes_ar": "بجوار البوابة الشمالية للجامع الأموي في دمشق القديمة.",
    },
    {
        "slug": "souq_midhat_pasha_straight_street",
        "governorate_id": "damascus",
        "city_ar": "دمشق القديمة",
        "category": "souq",
        "unesco_status": "inscribed",
        "unesco_year": 1979,
        "unesco_id": "unesco_damascus",
        "name_ar": "سوق مدحت باشا والشارع المستقيم",
        "name_en": "Souq Midhat Pasha & Roman Straight Street",
        "name_fr": "Souk Midhat Pacha et Rue Droite",
        "name_tr": "Midhat Paşa Çarşısı ve Doğru Sokak",
        "aliases_ar": "مدحت باشا | الشارع المستقيم | القوس الروماني | باب الجابية إلى باب شرقي",
        "lat": 33.5086,
        "lon": 36.3075,
        "summary_ar": "المحور الروماني التاريخي لدمشق القديمة الممتد من باب الجابية غربًا إلى باب شرقي شرقًا، ويضم سوق مدحت باشا المسقوف والقوس الروماني والكنيسة المريمية.",
        "summary_en": "Ancient Roman Via Recta axis crossing Old Damascus from Bab al-Jabiyah to Bab Sharqi, home to Souq Midhat Pasha, the Roman Arch, and the Mariamite Cathedral.",
        "access_notes_ar": "يمتد شرقًا حتى بوابة باب شرقي الرومانية.",
    },
    {
        "slug": "bab_touma_bab_sharqi",
        "governorate_id": "damascus",
        "city_ar": "دمشق القديمة",
        "category": "neighborhood",
        "unesco_status": "inscribed",
        "unesco_year": 1979,
        "unesco_id": "unesco_damascus",
        "name_ar": "حي باب توما وباب شرقي والقيمرية",
        "name_en": "Bab Touma, Bab Sharqi & Al-Qaymariya Quarters",
        "name_fr": "Quartiers Bab Touma, Bab Sharqi et Qaymariyeh",
        "name_tr": "Bab Tuma ve Bab Şarki Mahalleleri",
        "aliases_ar": "باب توما | باب شرقي | القيمرية | بيوت دمشق القديمة",
        "lat": 33.5129,
        "lon": 36.3156,
        "summary_ar": "أشهر أحياء دمشق القديمة الشرقية، تزخر بالبيوت العربية الدمشقية ذات الفناء الداخلي والفنادق البوتيكية والمقاهي التراثية والكنائس التاريخية.",
        "summary_en": "Vibrant eastern quarters of Old Damascus famed for traditional courtyard houses (Beit Arabi), boutique hotels, cafés, and historic churches.",
        "access_notes_ar": "ساحة باب توما وبوابة باب شرقي نقطتا الوصول الرئيسيتان للسيارات قبل الأزقة الحجرية.",
    },
    {
        "slug": "citadel_of_damascus",
        "governorate_id": "damascus",
        "city_ar": "دمشق القديمة",
        "category": "heritage",
        "unesco_status": "inscribed",
        "unesco_year": 1979,
        "unesco_id": "unesco_damascus",
        "name_ar": "قلعة دمشق",
        "name_en": "Citadel of Damascus",
        "name_fr": "Citadelle de Damas",
        "name_tr": "Şam Kalesi",
        "aliases_ar": "القلعة بدمشق | قلعه دمشق",
        "lat": 33.5119,
        "lon": 36.3000,
        "summary_ar": "قلعة سلجوقية وأيوبية ومملوكية محصّنة تقع في الركن الشمالي الغربي لأسوار دمشق القديمة عند مدخل سوق الحميدية، وتتميز ببنائها على أرض مستوية.",
        "summary_en": "Medieval fortified citadel built on flat ground at the northwestern corner of Old Damascus next to the entrance of Al-Hamidiyah Souq.",
        "access_notes_ar": "تقع مباشرة عند المدخل الغربي لسوق الحميدية.",
    },
    {
        "slug": "damascene_traditional_cuisine",
        "governorate_id": "damascus",
        "city_ar": "دمشق",
        "category": "food_heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "المطبخ الدمشقي التقليدي (الشاكرية والفتة الشامية وحراق بأصبعه واليبرق)",
        "name_en": "Traditional Damascene Cuisine (Shakriyeh, Fatteh, Harraq Osbao, Yabraq)",
        "name_fr": "Cuisine traditionnelle damascène",
        "name_tr": "Geleneksel Şam Mutfağı",
        "aliases_ar": "أكلات شامية | الشاكرية | الفتة الشامية | تسقية | حراق بأصبعه | اليبرق | شيخ المحشي | فطور شامي",
        "lat": 33.5098,
        "lon": 36.3082,
        "summary_ar": "يشتهر المطبخ الدمشقي بأطباق الشاكرية باللبن المطبوخ، والفتة الشامية (التسقية بالسمن والزيت والصنوبر)، وحراق بأصبعه بالعدس والتمر الهندي والعجين، واليبرق (ورق العنب)، وشيخ المحشي، بجانب بوظة بكداش وحلويات الميدان.",
        "summary_en": "Signature Damascene dishes include Shakriyeh (yogurt lamb stew), Shami Fatteh (chickpea-tahini breakfast), Harraq Osbao (lentil-tamarind pasta), Yabraq, Bakdash booza, and Al-Midan sweets.",
        "access_notes_ar": "تنتشر المطاعم التراثية في القيمرية وباب توما والميدان والربوة.",
    },

    # ==================== 2. RIF DIMASHQ (ريف دمشق) ====================
    {
        "slug": "maaloula_aramaic_town",
        "governorate_id": "rif_dimashq",
        "city_ar": "معلولا، القلمون (ريف دمشق)",
        "category": "heritage_religious",
        "unesco_status": "tentative",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "بلدة معلولا التاريخية (دير مار تقلا ودير مار سركيس)",
        "name_en": "Maaloula (Mar Takla & Mar Sarkis Monasteries)",
        "name_fr": "Maaloula (Monastères Mar Takla et Mar Sarkis)",
        "name_tr": "Malula Kasabası (Mar Takla ve Mar Sarkis Manastırları)",
        "aliases_ar": "معلولا | الآرامية الغربية | لغة السيد المسيح | الفج الصخري | دير مار تقلا | دير مار سركيس",
        "lat": 33.8453,
        "lon": 36.5458,
        "summary_ar": "بلدة جبلية صخرية فريدة في منطقة القلمون بمحافظة ريف دمشق (نحو 55 كم شمال شرق دمشق) ما زال أهلها يتحدثون الآرامية الغربية التاريخية، وتضم ديري مار تقلا ومار سركيس وباخوس والفج الصخري؛ مدرجة على القائمة المؤقتة لليونسكو وليست من المواقع الستة المسجلة رسميًا بعد.",
        "summary_en": "Cliffside town in Rif Dimashq Governorate (Qalamoun) where Western Aramaic is still spoken, home to Mar Takla and Mar Sarkis monasteries; on UNESCO's Tentative List (not yet officially inscribed).",
        "access_notes_ar": "تبعد نحو ساعة بالسيارة شمال دمشق عبر طريق دمشق–حمص ثم مفرق معلولا.",
    },
    {
        "slug": "convent_of_saidnaya",
        "governorate_id": "rif_dimashq",
        "city_ar": "صيدنايا، ريف دمشق",
        "category": "heritage_religious",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "دير سيدة صيدنايا البطريركي",
        "name_en": "Convent of Our Lady of Saidnaya",
        "name_fr": "Monastère Notre-Dame de Saidnaya",
        "name_tr": "Saydnaya Meryem Ana Manastırı",
        "aliases_ar": "صيدنايا | دير صيدنايا | دير الشيروبيم",
        "lat": 33.6947,
        "lon": 36.3736,
        "summary_ar": "أحد أقدم وأهم الأديرة المسيحية في الشرق الأوسط، يتربع على تلة صخرية في مدينة صيدنايا بريف دمشق ويعود تأسيسه إلى القرن السادس الميلادي في عهد الإمبراطور جستنيان.",
        "summary_en": "One of the Middle East's oldest Christian monasteries, founded in the 6th century CE atop a rocky hill in Saidnaya, Rif Dimashq.",
        "access_notes_ar": "يبعد نحو 30 كم شمال دمشق.",
    },
    {
        "slug": "deir_mar_musa_al_habashi",
        "governorate_id": "rif_dimashq",
        "city_ar": "النبك، جبال القلمون (ريف دمشق)",
        "category": "heritage_hiking",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "دير مار موسى الحبشي في القلمون",
        "name_en": "Deir Mar Musa al-Habashi (St. Moses the Abyssinian Monastery)",
        "name_fr": "Monastère de Mar Moussa al-Habachi",
        "name_tr": "Mar Musa el-Habeşi Manastırı",
        "aliases_ar": "مار موسى | دير مار موسى | النبك القلمون",
        "lat": 34.0419,
        "lon": 36.8350,
        "summary_ar": "دير حجري أثري منعزل في جبال القلمون شرق مدينة النبك بريف دمشق، يُصعد إليه عبر درج جبلي صخري ويشتهر بجدارياته الفريسكو من القرنين 11 و12م ومبادرات الحوار والسياحة البيئية والمشي الجبلي.",
        "summary_en": "Cliffside monastery in the Qalamoun mountains east of Al-Nabk (Rif Dimashq), reached by a mountain stone stairway and renowned for 11th–12th century frescoes, interfaith hospitality, and hiking.",
        "access_notes_ar": "يتطلب الصعود مشيًا على درج حجري جبلي لمدة 20–30 دقيقة؛ يُنصح بحذاء مريح.",
    },
    {
        "slug": "bloudan_and_zabadani",
        "governorate_id": "rif_dimashq",
        "city_ar": "بلودان والزبداني، ريف دمشق",
        "category": "mountain_resort",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "مصيف بلودان وسهل الزبداني",
        "name_en": "Bloudan & Zabadani Mountain Resorts",
        "name_fr": "Stations de montagne de Bloudan et Zabadani",
        "name_tr": "Bludan ve Zebedani Yaylaları",
        "aliases_ar": "بلودان | الزبداني | مضايا | بقين | مصايف ريف دمشق",
        "lat": 33.7267,
        "lon": 36.1269,
        "summary_ar": "أشهر مصايف محافظة ريف دمشق الجبلية على ارتفاع يقارب 1500م فوق سطح البحر (نحو 45 كم شمال غرب دمشق)، تشتهر بالهواء البارد صيفًا وبساتين التفاح والإطلالات العائلية ومسارات المشي وركوب الخيل وثلوج الشتاء.",
        "summary_en": "Rif Dimashq's premier 1,500-meter mountain summer resort overlooking the Zabadani valley, famous for cool summer breezes, apple orchards, family dining, horseback riding, and winter snow.",
        "access_notes_ar": "وجهة مثالية لمشوار نهاري عائلي قريب من دمشق مع ينابيع بقين ومضايا.",
    },

    # ==================== 3. ALEPPO (حلب) ====================
    {
        "slug": "ancient_city_of_aleppo",
        "governorate_id": "aleppo",
        "city_ar": "حلب القديمة",
        "category": "unesco_heritage",
        "unesco_status": "inscribed",
        "unesco_year": 1986,
        "unesco_id": "unesco_aleppo",
        "name_ar": "مدينة حلب القديمة",
        "name_en": "Ancient City of Aleppo",
        "name_fr": "Ancienne ville d'Alep",
        "name_tr": "Halep Antik Kenti",
        "aliases_ar": "حلب الشهباء | حلب القديمة | الشهباء",
        "lat": 36.1993,
        "lon": 37.1627,
        "summary_ar": "أُدرجت مدينة حلب القديمة رسميًا على قائمة التراث العالمي لليونسكو عام 1986، وتتمحور حول قلعة حلب وأسواقها المسقوفة التاريخية وخاناتها وجامعها الكبير وحي الجديدة، وتشهد مشاريع ترميم تدريجية بعد أضرار النزاع وزلزال 2023.",
        "summary_en": "Officially inscribed on the UNESCO World Heritage List in 1986, centered on the Citadel of Aleppo, covered souqs, historic khans, Great Mosque, and Al-Jdayde quarter, with gradual restoration after damage from the conflict and the 2023 earthquake.",
        "access_notes_ar": "قلب المدينة التاريخي مناسب للمشي بين محيط القلعة والأسواق المرممة.",
    },
    {
        "slug": "citadel_of_aleppo",
        "governorate_id": "aleppo",
        "city_ar": "حلب القديمة",
        "category": "heritage",
        "unesco_status": "inscribed",
        "unesco_year": 1986,
        "unesco_id": "unesco_aleppo",
        "name_ar": "قلعة حلب",
        "name_en": "Citadel of Aleppo",
        "name_fr": "Citadelle d'Alep",
        "name_tr": "Halep Kalesi",
        "aliases_ar": "القلعة بحلب | قلعه حلب | مدرج وبوابة قلعة حلب",
        "lat": 36.1992,
        "lon": 37.1627,
        "summary_ar": "من أضخم وأقدم القلاع المحصنة في العالم، تتربع على تل بيضوي وسط مدينة حلب القديمة (وهي معلم مستقل في محافظة حلب يختلف عن قلعة صلاح الدين الأيوبي في ريف اللاذقية)، وتشتهر بالبوابة الأيوبية المهيبة والجسر الحجري وقاعة العرش المملوكية ومعبد إله العاصفة حدد.",
        "summary_en": "Monumental medieval fortified palace complex rising atop a central mound in Old Aleppo (distinct from Latakia's Qal'at Salah El-Din), featuring the grand Ayyubid stepped entrance, Mamluk throne hall, and Bronze Age Temple of Hadad.",
        "access_notes_ar": "تحيط بها ساحة القلعة ومقاهيها التراثية في قلب حلب.",
    },
    {
        "slug": "great_mosque_of_aleppo",
        "governorate_id": "aleppo",
        "city_ar": "حلب القديمة",
        "category": "heritage_religious",
        "unesco_status": "inscribed",
        "unesco_year": 1986,
        "unesco_id": "unesco_aleppo",
        "name_ar": "الجامع الأموي الكبير بحلب",
        "name_en": "Great Mosque of Aleppo",
        "name_fr": "Grande Mosquée d'Alep",
        "name_tr": "Halep Ulu Camii",
        "aliases_ar": "الجامع الكبير بحلب | أموي حلب | جامع زكريا",
        "lat": 36.1994,
        "lon": 37.1569,
        "summary_ar": "يعود تأسيسه للعهد الأموي ويقع في قلب حلب القديمة بجوار أسواق المدينة المسقوفة، ويضم مقام النبي زكريا.",
        "summary_en": "Umayyad-era congregational mosque in Old Aleppo adjacent to the covered Al-Madina Souqs, housing the shrine of the Prophet Zechariah.",
        "access_notes_ar": "يتصل مباشرة بمداخل أسواق حلب المسقوفة.",
    },
    {
        "slug": "al_madina_covered_souqs_aleppo",
        "governorate_id": "aleppo",
        "city_ar": "حلب القديمة",
        "category": "souq",
        "unesco_status": "inscribed",
        "unesco_year": 1986,
        "unesco_id": "unesco_aleppo",
        "name_ar": "أسواق حلب المسقوفة (سوق المدينة وخان الوزير وخان الجمرك)",
        "name_en": "Al-Madina Covered Souqs & Historic Khans of Aleppo",
        "name_fr": "Souks couverts d'Al-Madina et Khans d'Alep",
        "name_tr": "Halep Kapalı Çarşıları (El-Medine Çarşısı)",
        "aliases_ar": "سوق المدينة بحلب | الأسواق المسقوفة | خان الجمرك | خان الوزير | سوق السقطية | سوق العطارين",
        "lat": 36.1986,
        "lon": 37.1583,
        "summary_ar": "أطول شبكة أسواق حجرية مسقوفة تاريخية في العالم (امتدت تاريخيًا لنحو 13 كم)، تضم أسواق السقطية والعطارين والحبال وخان الجمرك وخان الوزير.",
        "summary_en": "Historically the world's longest covered stone bazaar network (~13 km), encompassing Khan al-Wazir, Khan al-Jumruk, Souq al-Saqatiyya, and traditional spice and textile alleys.",
        "access_notes_ar": "تقع غرب قلعة حلب مباشرة.",
    },
    {
        "slug": "al_jdayde_quarter_aleppo",
        "governorate_id": "aleppo",
        "city_ar": "حلب (حي الجديدة)",
        "category": "neighborhood",
        "unesco_status": "inscribed",
        "unesco_year": 1986,
        "unesco_id": "unesco_aleppo",
        "name_ar": "حي الجديدة التاريخي بحلب",
        "name_en": "Al-Jdayde Historic Quarter in Aleppo",
        "name_fr": "Quartier historique d'Al-Jdaydé à Alep",
        "name_tr": "Halep El-Cüdeyde Tarihi Mahallesi",
        "aliases_ar": "حي الجديدة | الجديدة بحلب | ساحة فرحات | بيت أجقباش | بيت غزالي | زقاق الصليبة",
        "lat": 36.2064,
        "lon": 37.1572,
        "summary_ar": "حي تاريخي عريق خارج السور الشمالي الغربي لحلب القديمة، يشتهر بأزقته المبلطة وبيوته الحجرية المنحوتة بالزخارف البديعة (كبيت أجقباش وبيت غزالي ودار زمريا) وساحة فرحات وكنائسه التاريخية ومطاعمه التراثية.",
        "summary_en": "Historic quarter northwest of Old Aleppo's walls renowned for intricately carved stone courtyard mansions (Beit Achiqbash, Beit Ghazaleh), historic churches around Farhat Square, and heritage dining.",
        "access_notes_ar": "أزقة حجرية للمشاة؛ تنزل السيارات عند أطراف ساحة فرحات أو ساحة الحطب.",
    },
    {
        "slug": "aleppo_laurel_soap_khans",
        "governorate_id": "aleppo",
        "city_ar": "حلب القديمة",
        "category": "heritage_craft",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "صابون الغار الحلبي وخان الصابون",
        "name_en": "Aleppo Laurel Soap & Khan al-Saboun",
        "name_fr": "Savon d'Alep au laurier et Khan al-Saboun",
        "name_tr": "Halep Defne Sabunu ve Sabun Hanı",
        "aliases_ar": "صابون الغار | صابون حلبي | خان الصابون | مصابن حلب",
        "lat": 36.1998,
        "lon": 37.1591,
        "summary_ar": "حرفة حلبية عريقة تمتد لقرون يُصنع فيها صابون الغار التقليدي من زيت الزيتون وزيت الغار الطبيعي ويُجفف لأشهر في المصابن الحجرية، ويُقتنى كأشهر هدية تراثية من أسواق وخانات حلب القديمة.",
        "summary_en": "Centuries-old Aleppine craft producing traditional olive-and-laurel-oil bar soap aged in vaulted stone workshops and sold across Old Aleppo's khans and souqs.",
        "access_notes_ar": "يتوفر في خانات وأسواق حلب القديمة بدرجات تركيز مختلفة لزيت الغار.",
    },
    {
        "slug": "saint_simeon_stylites_qalat_samaan",
        "governorate_id": "aleppo",
        "city_ar": "دارة عزة، ريف حلب الغربي",
        "category": "unesco_heritage",
        "unesco_status": "inscribed",
        "unesco_year": 2011,
        "unesco_id": "unesco_dead_cities",
        "name_ar": "قلعة سمعان (كنيسة القديس سمعان العمودي)",
        "name_en": "Church of Saint Simeon Stylites (Qal'at Sim'an)",
        "name_fr": "Saint-Siméon-le-Stylite (Qalat Siman)",
        "name_tr": "Aziz Simeon Manastırı (Kal'at Sem'an)",
        "aliases_ar": "قلعة سمعان | مار سمعان العمودي | جبل سمعان | براد وخراب شمس",
        "lat": 36.3347,
        "lon": 36.8442,
        "summary_ar": "مجمع كنسي بيزنطي مهيب من القرن الخامس الميلادي في جبل سمعان بريف حلب الغربي (نحو 35 كم شمال غرب حلب)، ويُعد أقرب وأهم مواقع التراث العالمي ضمن «القرى الأثرية في شمال سوريا (المدن المنسية)» المدرجة في اليونسكو عام 2011.",
        "summary_en": "Monumental 5th-century Byzantine basilica complex northwest of Aleppo, a flagship component of the UNESCO-inscribed Ancient Villages of Northern Syria (2011).",
        "access_notes_ar": "أقرب موقع رئيسي للقرى المنسية انطلاقًا من مدينة حلب عبر دارة عزة.",
    },
    {
        "slug": "aleppine_cuisine_heritage",
        "governorate_id": "aleppo",
        "city_ar": "حلب",
        "category": "food_heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "المطبخ الحلبي العريق (الكبة الحلبية وكباب بالكرز والمحمرة والمامونية والشعيبيات)",
        "name_en": "Traditional Aleppine Cuisine (Aleppo Kibbeh, Cherry Kebab, Muhammara, Mamouniyeh)",
        "name_fr": "Gastronomie traditionnelle d'Alep",
        "name_tr": "Geleneksel Halep Mutfağı (İçli Köfte, Vişneli Kebap, Muhammara)",
        "aliases_ar": "أكل حلبي | الكبة الحلبية | كبة سفرجلية | كبة سماقية | كباب بالكرز | كباب خشخاش | المحمرة | المامونية | الشعيبيات | فستق حلبي",
        "lat": 36.2045,
        "lon": 37.1560,
        "summary_ar": "تُلقب حلب بعاصمة المطبخ الشامي، وتشتهر بأكثر من 40 نوعًا من الكبة الحلبية (السماقية، السفرجلية، المشوية عالسيخ، اللبنية)، وكباب بالكرز، وكباب خشخاش، والمحمرة بالجوز ودبس الفليفلة، وفطور المامونية مع الجبنة المشللة والقشطة، وحلوى الشعيبيات بالفستق الحلبي.",
        "summary_en": "Aleppo's celebrated culinary tradition features 40+ varieties of Kibbeh, Cherry Kebab (Kebab bil-Karaz), Khashkhash Kebab, Muhammara, Mamouniyeh breakfast with string cheese/clotted cream, and pistachio Shuaibiyat.",
        "access_notes_ar": "تشتهر مطاعم حلب التراثية في حي الجديدة والعزيزية ومحيط القلعة.",
    },

    # ==================== 4. HOMS (حمص) ====================
    {
        "slug": "site_of_palmyra",
        # Destroyed monuments: UN News 2016/04/527842, whc.unesco.org/en/soc/4659, Pleiades 628331928
        "governorate_id": "homs",
        "city_ar": "تدمر، بادية حمص",
        "category": "unesco_heritage",
        "unesco_status": "inscribed",
        "unesco_year": 1980,
        "unesco_id": "unesco_palmyra",
        "name_ar": "موقع تدمر الأثري (عروس البادية)",
        "name_en": "Site of Palmyra",
        "name_fr": "Site de Palmyre",
        "name_tr": "Palmira Antik Kenti",
        "aliases_ar": "تدمر | مملكة زنوبيا | معبد بل | شارع الأعمدة بتدمر | قوس النصر بتدمر",
        "lat": 34.5513,
        "lon": 38.2672,
        "summary_ar": "واحة ومملكة أثرية كبرى في البادية السورية ضمن محافظة حمص (تختلف كليًا عن البتراء النبطية في الأردن)، أُدرجت رسميًا في اليونسكو عام 1980 واشتهرت بالملكة زنوبيا والشارع المعمد والمدافن البرجية؛ دُمّر قوس النصر ومعبدا بل وبعلشمين عام 2015 خلال النزاع.",
        "summary_en": "Oasis caravan kingdom of Queen Zenobia in the Syrian Desert within Homs Governorate (distinct from Petra in Jordan), officially inscribed by UNESCO in 1980. The triumphal arch and the temples of Bel and Baalshamin were destroyed in 2015.",
        "access_notes_ar": "تقع شرق مدينة حمص بنحو 155 كم في البادية السورية؛ يُنصح بالتنسيق والانطلاق نهارًا.",
    },
    {
        "slug": "crac_des_chevaliers",
        "governorate_id": "homs",
        "city_ar": "الحصن، ريف حمص الغربي",
        "category": "unesco_heritage",
        "unesco_status": "inscribed",
        "unesco_year": 2006,
        "unesco_id": "unesco_crac_saladin",
        "name_ar": "قلعة الحصن",
        "name_en": "Crac des Chevaliers",
        "name_fr": "Krak des Chevaliers",
        "name_tr": "Krak des Chevaliers (Hısnü'l-Ekrad Kalesi)",
        "aliases_ar": "قلعه الحصن | حصن الأكراد | قلعة الحصن بحمص",
        "lat": 34.7569,
        "lon": 36.2944,
        "summary_ar": "تقع قلعة الحصن في بلدة الحصن بريف محافظة حمص الغربي قرب وادي النصارى (وليس في طرطوس)، وهي من أعظم قلاع العصور الوسطى المحفوظة في العالم وأُدرجت رسميًا في اليونسكو عام 2006 ضمن موقع مشترك مع قلعة صلاح الدين باللاذقية.",
        "summary_en": "World-renowned medieval crusader fortress in western Homs Governorate overlooking Wadi al-Nadara (not Tartus), officially inscribed on the UNESCO World Heritage List in 2006 alongside Qal'at Salah El-Din.",
        "access_notes_ar": "تبعد نحو 60 كم غرب مدينة حمص قرب أوتوستراد حمص–طرطوس ووادي النصارى.",
    },
    {
        "slug": "wadi_al_nadara_marmarita",
        "governorate_id": "homs",
        "city_ar": "وادي النصارى (مرمريتا والحواش والمشتاية)، ريف حمص الغربي",
        "category": "nature_resort",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "وادي النصارى ومرمريتا ودير مار جرجس الحميراء",
        "name_en": "Wadi al-Nadara, Marmarita & St. George Monastery",
        "name_fr": "Wadi al-Nadara et Marmarita",
        "name_tr": "Vadi en-Nadara ve Marmarita",
        "aliases_ar": "وادي النصارى | وادي النضارة | مرمريتا | الحواش | المشتاية | دير مار جرجس | كرنفال مرمريتا",
        "lat": 34.7731,
        "lon": 36.2597,
        "summary_ar": "منطقة ريفية جبلية خضراء غرب محافظة حمص بجوار قلعة الحصن، تضم بلدات مرمريتا والحواش والمشتاية وعين الباردة ودير مار جرجس الحميراء التاريخي، وتشتهر بالمصايف ومسارات المشي وركوب الخيل.",
        "summary_en": "Lush mountain valley in western Homs Governorate next to Crac des Chevaliers, encompassing Marmarita, Al-Hawash, Al-Mishtaya, and St. George Monastery, popular for summer stays, hiking, and horseback riding.",
        "access_notes_ar": "ترتبط بشبكة طرق جبلية مريحة بين حمص وطرطوس.",
    },
    {
        "slug": "khalid_ibn_al_walid_mosque",
        "governorate_id": "homs",
        "city_ar": "حمص",
        "category": "heritage_religious",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "جامع خالد بن الوليد بحمص",
        "name_en": "Khalid ibn al-Walid Mosque",
        "name_fr": "Mosquée Khalid ibn al-Walid de Homs",
        "name_tr": "Humus Halid bin Velid Camii",
        "aliases_ar": "جامع سيدنا خالد | مسجد خالد بن الوليد",
        "lat": 34.7369,
        "lon": 36.7156,
        "summary_ar": "أبرز المعالم المعمارية والدينية في مدينة حمص، يتميز بواجهاته الحجرية الأبلقية البيضاء والسوداء ومئذنتيه الرشيقتين وقبابه التسع ويضم ضريح الصحابي خالد بن الوليد.",
        "summary_en": "Homs's landmark Ottoman-style mosque distinguished by black-and-white ablaq stone, twin minarets, nine domes, and the mausoleum of Khalid ibn al-Walid.",
        "access_notes_ar": "يقع في حي الخالدية قرب وسط مدينة حمص وأسواقها القديمة.",
    },
    {
        "slug": "qasr_al_hayr_al_sharqi",
        "governorate_id": "homs",
        "city_ar": "السخنة، بادية حمص الشرقية",
        "category": "heritage",
        "unesco_status": "tentative",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "قصر الحير الشرقي",
        "name_en": "Qasr al-Hayr al-Sharqi",
        "name_fr": "Qasr al-Hayr al-Charqi",
        "name_tr": "Kasrü'l-Hayr eş-Şarki",
        "aliases_ar": "الحير الشرقي | قصور البادية الأموية | قصر الحير الغربي",
        "lat": 35.0742,
        "lon": 39.0711,
        "summary_ar": "مدينة وقصر أموي صحراوي شيده الخليفة هشام بن عبد الملك عام 728م في البادية السورية شرق محافظة حمص (شمال شرق تدمر)؛ مدرج على القائمة المؤقتة لليونسكو وليس ضمن المواقع الستة المسجلة رسميًا.",
        "summary_en": "Umayyad desert palace complex built in 728 CE by Caliph Hisham ibn Abd al-Malik in eastern Homs Badia; listed on UNESCO's Tentative List.",
        "access_notes_ar": "موقع صحراوي في البادية يتطلب سيارة مجهزة ودليلاً محليًا.",
    },
    {
        "slug": "halawat_al_jibn_homs_hama",
        "governorate_id": "homs",
        "city_ar": "حمص وحماة",
        "category": "food_heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "حلاوة الجبن الحمصية والحموية",
        "name_en": "Halawat al-Jibn (Homs & Hama Sweet Cheese Rolls)",
        "name_fr": "Halawat el-Jibn (douceur de Homs et Hama)",
        "name_tr": "Humus ve Hama Peynir Tatlısı (Halavetü'l-Cibn)",
        "aliases_ar": "حلاوة الجبن | الخبزية الحمصية | السمسمية | حلاوة بشمينا",
        "lat": 34.7308,
        "lon": 36.7094,
        "summary_ar": "أشهر الحلويات التقليدية الأصيلة في وسط سوريا (مدينتي حمص وحماة)، تُحضّر من عجينة السميد والجبن الحلو الممطوط وتُحشى بالقشطة العربية وتُزيّن بالفستق الحلبي وزهر الليمون.",
        "summary_en": "Central Syria's signature dessert originating in Homs and Hama, crafted from melted sweet cheese and semolina dough rolled around clotted cream (qishta) and pistachios.",
        "access_notes_ar": "تنتشر محلاتها العريقة في أسواق حمص وحماة وحول نهر العاصي.",
    },

    # ==================== 5. HAMA (حماة) ====================
    {
        "slug": "norias_of_hama",
        "governorate_id": "hama",
        "city_ar": "حماة",
        "category": "heritage",
        "unesco_status": "tentative",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "نواعير حماة على نهر العاصي",
        "name_en": "Norias of Hama on the Orontes River",
        "name_fr": "Norias de Hama sur l'Oronte",
        "name_tr": "Asi Nehri Hama Su Dolapları",
        "aliases_ar": "النواعير | نواعير حماه | الناعورة المحمدية | نهر العاصي بحماة | مدينة النواعير",
        "lat": 35.1347,
        "lon": 36.7519,
        "summary_ar": "دواليب مائية خشبية تاريخية عملاقة تدور بقوة جريان نهر العاصي في قلب مدينة حماة (وليس حمص) لرفع المياه إلى القناطر والبساتين، وأكبرها الناعورة المحمدية بقطر يقارب 21 مترًا؛ مدرجة على القائمة المؤقتة لليونسكو منذ 1999 وليست مسجلة رسميًا ضمن المواقع الستة بعد.",
        "summary_en": "Monumental historic wooden waterwheels along the Orontes River (Nahr al-Asi) in Hama (not Homs), led by the 21-meter Al-Muhammadiya Noria; on UNESCO's Tentative List since 1999 (not officially inscribed).",
        "access_notes_ar": "تتوزع في حدائق النواعير وقصر العظم بحماة وسط المدينة مع مقاهٍ مطلة على العاصي.",
    },
    {
        "slug": "apamea_colonnade",
        "governorate_id": "hama",
        "city_ar": "قلعة المضيق، ريف حماة الشمالي الغربي",
        "category": "heritage",
        "unesco_status": "tentative",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "مدينة أفاميا الأثرية والشارع المعمد الحلزوني",
        "name_en": "Apamea (Afamia) & Grand Spiral Colonnade",
        "name_fr": "Apamée et sa Grande Colonnade aux colonnes torsadées",
        "name_tr": "Apamea (Afamya) Antik Kenti ve Sütunlu Cadde",
        "aliases_ar": "أفاميا | افاميا | قلعة المضيق | الشارع المعمد ذو الأعمدة الحلزونية | سهل الغاب",
        "lat": 35.4181,
        "lon": 36.3986,
        "summary_ar": "مدينة سلوقية ورومانية وبيزنطية كبرى قرب قلعة المضيق شمال غرب محافظة حماة تطل على سهل الغاب، وتشتهر بشارعها المستقيم المعمد ذي الأعمدة الحلزونية الفريدة الممتد لنحو كيلومترين (2 كم)؛ مدرجة على القائمة المؤقتة لليونسكو وليست مسجلة رسميًا بعد.",
        "summary_en": "Major Hellenistic-Roman city near Qal'at al-Mudiq in northwestern Hama Governorate overlooking the Ghab Plain, famous for its nearly 2-kilometer grand colonnaded avenue of twisted spiral columns; on UNESCO's Tentative List.",
        "access_notes_ar": "تبعد نحو 55 كم شمال غرب مدينة حماة بجوار قلعة المضيق وخان أفاميا (المتحف).",
    },
    {
        "slug": "batrash_hamawi_cuisine",
        "governorate_id": "hama",
        "city_ar": "حماة",
        "category": "food_heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "البطرش الحموي التقليدي",
        "name_en": "Hamawi Batrash (Roasted Eggplant with Yogurt, Tahini & Spiced Lamb)",
        "name_fr": "Batrash de Hama (aubergine grillée, yaourt, tahini et viande)",
        "name_tr": "Hama Mutfağı Batraş Yemeği",
        "aliases_ar": "البطرش | بطرش حموي | أكلات حماة | باذنجان مشوي باللبن والطحينة واللحمة",
        "lat": 35.1332,
        "lon": 36.7510,
        "summary_ar": "أشهر الأطباق التقليدية التي تنفرد بها مدينة حماة في المطبخ السوري، ويُحضّر من باذنجان مشوي باللبن والطحينة والثوم يُفرش في طبق ويُغطى باللحمة المفرومة المقلية مع رب البندورة والسمن العربي والصنوبر أو اللوز.",
        "summary_en": "Hama's most iconic culinary specialty: smoky roasted eggplant blended with strained yogurt and tahini, topped with sautéed minced lamb, tomato reduction, clarified butter, and toasted pine nuts.",
        "access_notes_ar": "يُقدّم في المطاعم التراثية المطلة على نواعير العاصي في وسط حماة.",
    },
    {
        "slug": "masyaf_castle",
        "governorate_id": "hama",
        "city_ar": "مصياف، ريف حماة الغربي",
        "category": "heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "قلعة مصياف",
        "name_en": "Masyaf Castle",
        "name_fr": "Château de Masyaf",
        "name_tr": "Masyaf Kalesi",
        "aliases_ar": "مصياف | قلعه مصياف",
        "lat": 35.0653,
        "lon": 36.3431,
        "summary_ar": "قلعة صخرية تاريخية بارزة في مدينة مصياف غرب محافظة حماة عند السفوح الشرقية للجبال الساحلية، اشتهرت في العصور الوسطى وشهدت أعمال ترميم معماري واسعة وقربها مصايف وادي العيون.",
        "summary_en": "Prominent medieval rock-perched fortress in Masyaf in western Hama Governorate at the foothills of the Coastal Mountains, close to Wadi al-Uyoun.",
        "access_notes_ar": "تقع على بعد نحو 45 كم غرب مدينة حماة على طريق حماة–بانياس.",
    },
    {
        "slug": "shaizar_castle_and_qasr_ibn_wardan",
        "governorate_id": "hama",
        "city_ar": "شيزر وريف حماة",
        "category": "heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "قلعة شيزر وقصر ابن وردان",
        "name_en": "Shaizar Castle & Qasr Ibn Wardan",
        "name_fr": "Citadelle de Chaizar et Qasr Ibn Wardan",
        "name_tr": "Şeyzer Kalesi ve Kasr İbn Verdan",
        "aliases_ar": "قلعة شيزر | أسامة بن منقذ | قصر ابن وردان | أبو قبيس",
        "lat": 35.2672,
        "lon": 36.5578,
        "summary_ar": "تتربع قلعة شيزر على جرف صخري فوق نهر العاصي شمال غرب حماة وارتبطت بالأمير والأديب أسامة بن منقذ، بينما يشتهر قصر ابن وردان البيزنطي في ريف حماة الشرقي بعمارة الآجر والبازلت.",
        "summary_en": "Shaizar Castle overlooks the Orontes northwest of Hama (famed home of chronicler Usama ibn Munqidh), paired in Hama's heritage circuit with the 6th-century Byzantine Qasr Ibn Wardan.",
        "access_notes_ar": "تقع شيزر على مسار الرحلة بين مدينة حماة وأفاميا.",
    },
    {
        "slug": "wadi_al_uyoun_hama",
        "governorate_id": "hama",
        "city_ar": "وادي العيون، ريف حماة الغربي",
        "category": "nature_hiking",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "مصيف وادي العيون",
        "name_en": "Wadi al-Uyoun Mountain Resort",
        "name_fr": "Wadi al-Uyoun (Vallée des Sources)",
        "name_tr": "Vadi el-Uyun Yaylası",
        "aliases_ar": "وادي العيون | ينابيع وادي العيون",
        "lat": 35.0044,
        "lon": 36.2981,
        "summary_ar": "بلدة ومصيف جبلي أخضر في ريف محافظة حماة الغربي قرب مصياف، تشتهر بعشرات الينابيع العذبة والشلالات الموسمية ومناخها الصيفي البارد المعتدل ومسارات المشي.",
        "summary_en": "Lush mountain valley resort near Masyaf in western Hama Governorate renowned for its abundant natural springs, cool summer climate, and hiking trails.",
        "access_notes_ar": "تقع جنوب غرب مصياف على الطريق الجبلي نحو مشتى الحلو والساحل.",
    },

    # ==================== 6. LATAKIA (اللاذقية) ====================
    {
        "slug": "qalat_salah_el_din_latakia",
        "governorate_id": "latakia",
        "city_ar": "الحفة، ريف اللاذقية الشرقي",
        "category": "unesco_heritage",
        "unesco_status": "inscribed",
        "unesco_year": 2006,
        "unesco_id": "unesco_crac_saladin",
        "name_ar": "قلعة صلاح الدين الأيوبي باللاذقية",
        "name_en": "Qal'at Salah El-Din (Citadel of Saladin, Latakia)",
        "name_fr": "Citadelle de Saladin (Qal'at Salah El-Din, Lattaquié)",
        "name_tr": "Lazkiye Selahaddin Eyyubi Kalesi",
        "aliases_ar": "قلعة صلاح الدين | قلعة صهيون | الحفة ريف اللاذقية",
        "lat": 35.5961,
        "lon": 36.0575,
        "summary_ar": "قلعة جبلية مهيبة محاطة بغابات الصنوبر والسنديان في منطقة الحفة شرق محافظة اللاذقية (تختلف كليًا عن قلعة حلب وعن قلعة صلاح الدين في القاهرة بمصر)، وتشتهر بالخندق الصخري الهائل والمسلة الصخرية، وأُدرجت رسميًا في اليونسكو عام 2006 مع قلعة الحصن.",
        "summary_en": "Spectacular forest-ringed mountain fortress near Al-Haffah in Latakia Governorate (distinct from both Aleppo Citadel and Cairo's Saladin Citadel), famous for its rock-cut moat needle and inscribed by UNESCO in 2006.",
        "access_notes_ar": "تبعد نحو 30 كم شرق مدينة اللاذقية على الطريق نحو صلنفة.",
    },
    {
        "slug": "ugarit_ras_shamra",
        "governorate_id": "latakia",
        "city_ar": "رأس شمرا، شمال اللاذقية",
        "category": "heritage",
        "unesco_status": "tentative",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "مملكة أوغاريت الأثرية (رأس شمرا)",
        "name_en": "Ugarit (Ras Shamra)",
        "name_fr": "Ougarit (Ras Shamra)",
        "name_tr": "Ugarit Antik Kenti (Ras Şamra)",
        "aliases_ar": "أوغاريت | اوغاريت | رأس شمرا | أبجدية أوغاريت",
        "lat": 35.6019,
        "lon": 35.7856,
        "summary_ar": "مملكة كنعانية–فينيقية ساحلية كبرى تقع على بعد 11 كم شمال مدينة اللاذقية، اُكتشفت فيها أول أبجدية مسمارية في التاريخ (القرن 14 ق.م) وأقدم نوتة موسيقية متكاملة؛ مدرجة على القائمة المؤقتة لليونسكو وليست من المواقع الستة المسجلة رسميًا بعد.",
        "summary_en": "Bronze Age coastal kingdom 11 km north of Latakia where humanity's oldest cuneiform alphabet and earliest complete musical notation were discovered; on UNESCO's Tentative List (not yet officially inscribed).",
        "access_notes_ar": "يسهل الوصول إليها من مدينة اللاذقية والشاطئ الأزرق.",
    },
    {
        "slug": "kassab_and_furluq_forests",
        "governorate_id": "latakia",
        "city_ar": "كسب، ريف اللاذقية الشمالي",
        "category": "nature_hiking",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "مصيف كسب وغابات الفرلق وشاطئ السمرا",
        "name_en": "Kassab, Al-Furluq Pine Forests & Al-Samra Coast",
        "name_fr": "Kassab, forêts d'Al-Furluq et plage d'Al-Samra",
        "name_tr": "Keseb, Furluk Ormanları ve Samra Koyu",
        "aliases_ar": "كسب | غابات الفرلق | محمية الفرلق | السمرا | جبل الأقرع",
        "lat": 35.9264,
        "lon": 35.9869,
        "summary_ar": "بلدة جبلية خضراء في أقصى شمال محافظة اللاذقية محاطة بمحمية وغابات الفرلق الصنوبرية والسنديان وتلتقي فيها الجبال بالبحر عند خليج السمرا، وتُعد من أجمل وجهات المشي الجبلي والتخييم المنظم في سوريا.",
        "summary_en": "Verdant mountain town in northern Latakia Governorate surrounded by the Al-Furluq pine/oak reserve and descending to Al-Samra cove, prized for hiking and organized eco-camping.",
        "access_notes_ar": "تُمنع النيران المفتوحة داخل الغابات الصنوبرية منعًا باتًا لحمايتها من الحرائق.",
    },
    {
        "slug": "slenfeh_mountain_resort",
        "governorate_id": "latakia",
        "city_ar": "صلنفة، ريف اللاذقية الشرقي",
        "category": "mountain_resort",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "مصيف صلنفة وغابات الشوح والأرز",
        "name_en": "Slenfeh Mountain Resort & Cedar-Fir Reserve",
        "name_fr": "Station de montagne de Slenfeh",
        "name_tr": "Slenfe Yaylası",
        "aliases_ar": "صلنفة | صلنفه | قمة النبي يونس | محمية الشوح والأرز",
        "lat": 35.5986,
        "lon": 36.1836,
        "summary_ar": "مصيف جبلي عالي الارتفاع (~1200م) شرق اللاذقية تعلوه محمية الشوح والأرز قرب قمة النبي يونس، يشتهر بهوائه المنعش صيفًا وثلوج الشتاء ومسارات الهايكنغ.",
        "summary_en": "High-altitude (~1,200 m) mountain resort east of Latakia crowned by the Cedar-and-Fir Nature Reserve near Nabi Younes peak.",
        "access_notes_ar": "تقع شرق الحفة وقلعة صلاح الدين بنحو 20 كم عبر طريق جبلي متعرج.",
    },
    {
        "slug": "mashqita_seven_lakes",
        "governorate_id": "latakia",
        "city_ar": "مشقيتا، ريف اللاذقية الشمالي",
        "category": "nature_camping",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "بحيرات مشقيتا (البحيرات السبع)",
        "name_en": "Mashqita Lakes (The Seven Lakes)",
        "name_fr": "Lacs de Mashqita (Sept Lacs)",
        "name_tr": "Maşkita Yedi Göller Bölgesi",
        "aliases_ar": "مشقيتا | البحيرات السبع | بحيرة 16 تشرين | نهر الكبير الشمالي",
        "lat": 35.6708,
        "lon": 35.9231,
        "summary_ar": "منطقة البحيرات السبع المتداخلة مع تلال وغابات الصنوبر على بعد نحو 23 كم شمال شرق اللاذقية، وتُعد الوجهة الأولى في الساحل السوري لرحلات المشي الجبلي (الهايكنغ) والتخييم البيئي والجولات القاربية الهادئة.",
        "summary_en": "Emerald reservoir lakes winding through pine-covered hills 23 km northeast of Latakia, Syria's premier coastal destination for hiking, eco-camping, and lake views.",
        "access_notes_ar": "يُنصح بالمشي والتخييم برفقة مجموعات أو أدلاء محليين والالتزام التام بعدم إشعال النار بين الأشجار.",
    },
    {
        "slug": "roman_theatre_of_jableh",
        "governorate_id": "latakia",
        "city_ar": "جبلة، محافظة اللاذقية",
        "category": "heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "مسرح جبلة الروماني",
        "name_en": "Roman Theatre of Jableh",
        "name_fr": "Théâtre romain de Jableh",
        "name_tr": "Ceble Roma Tiyatrosu",
        "aliases_ar": "مدرج جبلة | جبلة الساحلية | رأس البسيط ووادي قنديل",
        "lat": 35.3622,
        "lon": 35.9242,
        "summary_ar": "مدرج روماني أثري من الحجر الكلسي يعود للقرن الثاني الميلادي في قلب مدينة جبلة الساحلية جنوب اللاذقية، يتسع تاريخيًا لنحو 7 آلاف متفرج قرب الكورنيش البحري وجامع السلطان إبراهيم.",
        "summary_en": "2nd-century CE limestone Roman amphitheatre preserved in the center of the coastal town of Jableh, south of Latakia.",
        "access_notes_ar": "يقع وسط مدينة جبلة على بعد 25 كم جنوب اللاذقية.",
    },
    {
        "slug": "wadi_qandil_ras_al_bassit",
        "governorate_id": "latakia",
        "city_ar": "وادي قنديل ورأس البسيط، شمال اللاذقية",
        "category": "nature_camping",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "شاطئ وادي قنديل وأم الطيور ورأس البسيط",
        "name_en": "Wadi Qandil, Umm al-Tuyour & Ras al-Bassit Beaches",
        "name_fr": "Plages de Wadi Qandil et Ras al-Bassit",
        "name_tr": "Vadi Kandil ve Ras el-Basit Kıyıları",
        "aliases_ar": "وادي قنديل | أم الطيور | رأس البسيط | الشاطئ الأزرق",
        "lat": 35.7244,
        "lon": 35.8347,
        "summary_ar": "شريط ساحلي بكر شمال اللاذقية يجمع بين الرمال الداكنة والخلجان الصخرية وغابات الصنوبر المنحدرة حتى البحر المتوسط في أم الطيور ووادي قنديل ورأس البسيط.",
        "summary_en": "Scenic northern Latakia coastline where pine-clad hills meet Mediterranean bays across Umm al-Tuyour, Wadi Qandil, and Ras al-Bassit.",
        "access_notes_ar": "يمتد بين 25 و45 كم شمال اللاذقية على الطريق الساحلي نحو كسب.",
    },
    {
        "slug": "coastal_syrian_cuisine",
        "governorate_id": "latakia",
        "city_ar": "اللاذقية وطرطوس (الساحل السوري)",
        "category": "food_heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "المطبخ الساحلي السوري (الصيادية والسمك المشوي والشنكليش والمكدوس والزعتر البري)",
        "name_en": "Syrian Coastal Cuisine (Sayadieh, Mediterranean Fish, Shanklish & Mountain Mouneh)",
        "name_fr": "Cuisine côtière syrienne (Sayadieh, poissons et Shanklish)",
        "name_tr": "Suriye Sahil Mutfağı (Sayadiye, Deniz Ürünleri ve Şankliş)",
        "aliases_ar": "أكلات ساحلية | الصيادية | سمك السلطان إبراهيم | سمك اللقز | الشنكليش | المكدوس | التبولة الجبلية | فطائر الصاج",
        "lat": 35.5220,
        "lon": 35.7760,
        "summary_ar": "يجمع مطبخ الساحل السوري (اللاذقية وطرطوس وجزيرة أرواد) بين المأكولات البحرية الطازجة كالصيادية وسمك السلطان إبراهيم واللقز المشوي، وبين مونة الجبل الساحلي كالشنكليش واللبنة المدعبلة بزيت الزيتون والمكدوس والتبولة الجبلية وفطائر الزعتر البري على الصاج.",
        "summary_en": "Syria's Mediterranean coast pairs fresh seafood (Sayadieh spiced fish rice, red mullet/Sultan Ibrahim, grouper/Luqqz) with coastal mountain mouneh (aged Shanklish cheese, olive-oil labneh, makdous, wild za'atar saj flatbreads).",
        "access_notes_ar": "تنتشر مطاعم السمك في موانئ طرطوس وأرواد واللاذقية وجبلة وبانياس، ومطاعم المونة في قرى الجبل.",
    },

    # ==================== 7. TARTUS (طرطوس) ====================
    {
        "slug": "arwad_island",
        "governorate_id": "tartus",
        "city_ar": "جزيرة أرواد، طرطوس",
        "category": "island_heritage",
        "unesco_status": "tentative",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "جزيرة أرواد التاريخية",
        "name_en": "Arwad Island",
        "name_fr": "Île d'Arouad (Arwad)",
        "name_tr": "Arvad Adası",
        "aliases_ar": "أرواد | ارواد | عأرواد | عجزيرة أرواد | الجزيرة المأهولة الوحيدة في سوريا",
        "lat": 34.8561,
        "lon": 35.8589,
        "summary_ar": "الجزيرة المأهولة الوحيدة في سوريا، تقع قبالة ساحل مدينة طرطوس بنحو 3 كم (وليس اللاذقية)، ويُوصل إليها حصريًا بالقوارب البحرية من مرفأ طرطوس إذ لا يوجد أي جسر بري يربطها بالشاطئ؛ تشتهر بسورها الفينيقي الضخم وقلعتها الأيوبية وصناعة القوارب الخشبية ومطاعم السمك، وهي على القائمة المؤقتة لليونسكو.",
        "summary_en": "Syria's ONLY inhabited island, lying ~3 km off the coast of Tartus (reached exclusively by boat/ferry from Tartus harbor — there is NO bridge); famed for its Phoenician seawall, Ayyubid citadel, wooden boatbuilding, and seafood, and listed on UNESCO's Tentative List.",
        "access_notes_ar": "تنطلق القوارب (اللنشات) المنتظمة يوميًا من مرفأ الزوار في كورنيش طرطوس (15–20 دقيقة بحرًا)؛ لا يوجد جسر بري.",
    },
    {
        "slug": "tartus_historic_city_and_cathedral",
        "governorate_id": "tartus",
        "city_ar": "طرطوس",
        "category": "heritage",
        "unesco_status": "tentative",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "طرطوس القديمة وكاتدرائية سيدة طرطوس (متحف طرطوس)",
        "name_en": "Tartus Historic Walled City & Cathedral of Our Lady of Tortosa",
        "name_fr": "Vieille ville et Cathédrale Notre-Dame de Tartous",
        "name_tr": "Tartus Tarihi Surları ve Tartus Katedrali",
        "aliases_ar": "كاتدرائية طرطوس | متحف طرطوس | أنطرادوس | المدينة القديمة بطرطوس",
        "lat": 34.8916,
        "lon": 35.8808,
        "summary_ar": "تضم الأسوار والأزقة التاريخية لمدينة طرطوس (أنطرادوس القديمة) وكاتدرائية سيدة طرطوس من القرن الثاني عشر التي تحتضن متحف طرطوس للآثار؛ مدرجة على القائمة المؤقتة لليونسكو وليست من المواقع الستة المسجلة رسميًا بعد.",
        "summary_en": "Historic seafront citadel quarter of Tartus and the remarkably preserved 12th-century Cathedral of Our Lady of Tartus (now Tartus Museum); on UNESCO's Tentative List.",
        "access_notes_ar": "تقع قرب الكورنيش البحري ومرفأ قوارب أرواد في وسط طرطوس.",
    },
    {
        "slug": "al_marqab_castle_baniyas",
        "governorate_id": "tartus",
        "city_ar": "بانياس، محافظة طرطوس",
        "category": "heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "قلعة المرقب في بانياس",
        "name_en": "Al-Marqab (Margat) Castle",
        "name_fr": "Château de Margat (Qal'at al-Marqab)",
        "name_tr": "Merkab Kalesi (Baniyas)",
        "aliases_ar": "قلعة المرقب | المرقب | بانياس طرطوس",
        "lat": 35.1508,
        "lon": 35.9497,
        "summary_ar": "قلعة بركانية بازلتية سوداء ضخمة تتربع على تلة مشرفة مباشرة على البحر المتوسط جنوب مدينة بانياس في محافظة طرطوس (وتختلف عن قلعة الحصن الواقعة في محافظة حمص).",
        "summary_en": "Massive black-basalt medieval fortress crowning a volcanic hill above Baniyas and the Mediterranean Sea in Tartus Governorate.",
        "access_notes_ar": "تقع على بعد نحو 5 كم جنوب شرق بانياس و35 كم شمال مدينة طرطوس.",
    },
    {
        "slug": "amrit_phoenician_site",
        "governorate_id": "tartus",
        "city_ar": "جنوب طرطوس",
        "category": "heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "آثار عمريت الفينيقية",
        "name_en": "Amrit Phoenician Archaeological Site",
        "name_fr": "Site phénicien d'Amrit",
        "name_tr": "Amrit Fenike Antik Kenti",
        "aliases_ar": "عمريت | معبد عمريت المائي | المغازل | ملعب عمريت",
        "lat": 34.8358,
        "lon": 35.9069,
        "summary_ar": "موقع فينيقي فريد يقع على بعد 7 كم جنوب مدينة طرطوس، يشتهر بالمعبد الفينيقي المائي المنحوت في الصخر، والمغازل الجنائزية الأسطوانية، والملعب الأولمبي الفينيقي القديم.",
        "summary_en": "Rare preserved Phoenician religious center 7 km south of Tartus featuring a rock-cut water temple (Ma'abed), monumental spindle-shaped tombs (Maghazil), and an ancient stadium.",
        "access_notes_ar": "يبعد دقائق معدودة بالسيارة جنوب مدينة طرطوس.",
    },
    {
        "slug": "mashta_al_helu_safita_kafroun",
        "governorate_id": "tartus",
        "city_ar": "مشتى الحلو وصافيتا والكفرون ودريكيش، ريف طرطوس",
        "category": "mountain_resort",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "مصايف مشتى الحلو وصافيتا والكفرون ودريكيش",
        "name_en": "Mashta al-Helu, Safita, Al-Kafroun & Dreikish Mountain Resorts",
        "name_fr": "Mashta al-Helou, Safita, Kafroun et Dreikich",
        "name_tr": "Meşta el-Helu, Safita, Kafrun ve Düreykiş Yaylaları",
        "aliases_ar": "مشتى الحلو | صافيتا | برج صافيتا | الكفرون | دريكيش | مغارة الضوايات | القدموس | قلعة الكهف",
        "lat": 34.8764,
        "lon": 36.2661,
        "summary_ar": "أشهر مصايف جبال محافظة طرطوس الخضراء، تجمع بين برج صافيتا التاريخي ومغارة الضوايات في مشتى الحلو وينابيع دريكيش المعدنية وجبل السيدة في الكفرون وقلعتي الكهف والخوابي قرب القدموس.",
        "summary_en": "Tartus Governorate's scenic mountain resort belt combining historic Safita Tower, Al-Dawayat karst cave in Mashta al-Helu, Dreikish mineral springs, and Al-Kafroun pine valleys.",
        "access_notes_ar": "تبعد ما بين 30 و55 كم شرق مدينة طرطوس.",
    },

    # ==================== 8. IDLIB (إدلب) ====================
    {
        "slug": "ancient_villages_northern_syria",
        "governorate_id": "idlib",
        "city_ar": "جبل الزاوية وريف إدلب وريف حلب الغربي",
        "category": "unesco_heritage",
        "unesco_status": "inscribed",
        "unesco_year": 2011,
        "unesco_id": "unesco_dead_cities",
        "name_ar": "القرى الأثرية في شمال سوريا (المدن المنسية — سرجيلا والبارة وقلب لوزة)",
        "name_en": "Ancient Villages of Northern Syria (Dead Cities: Serjilla, Al-Bara & Qalb Lozeh)",
        "name_fr": "Villages antiques du Nord de la Syrie (Villes mortes : Serjilla, Al-Bara, Qalb Lozeh)",
        "name_tr": "Kuzey Suriye Antik Köyleri (Ölü Şehirler: Sercilla, El-Bara, Kalb Loze)",
        "aliases_ar": "المدن المنسية | القرى الأثرية في شمال سوريا | سرجيلا | البارة | كنيسة قلب لوزة | جبل الزاوية",
        "lat": 35.6719,
        "lon": 36.5619,
        "summary_ar": "موقع تراث عالمي أُدرج رسميًا في اليونسكو عام 2011، يضم نحو 40 قرية حجرية كلسية من القرون الميلادية الأول حتى السابع موزعة بين محافظتي إدلب وحلب، ومن أبرزها سرجيلا بحمامها البيزنطي والبارة بأهراماتها الجنائزية وكنيسة قلب لوزة في جبل الأعلى.",
        "summary_en": "Officially inscribed by UNESCO in 2011, comprising ~40 Late Antique and Byzantine limestone villages across Idlib and Aleppo governorates including Serjilla, Al-Bara, and the Basilica of Qalb Lozeh.",
        "access_notes_ar": "تتوزع المتنزهات الأثرية في جبل الزاوية وجبل الأعلى وجبل باريشا وجبل سمعان.",
    },
    {
        "slug": "ebla_tell_mardikh",
        "governorate_id": "idlib",
        "city_ar": "سراقب (تل مرديخ)، ريف إدلب الشرقي",
        "category": "heritage",
        "unesco_status": "tentative",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "مملكة إيبلا الأثرية (تل مرديخ)",
        "name_en": "Kingdom of Ebla (Tell Mardikh)",
        "name_fr": "Royaume d'Ebla (Tell Mardikh)",
        "name_tr": "Ebla Krallığı (Tel Merdih)",
        "aliases_ar": "إيبلا | ايبلا | تل مرديخ | رقم إيبلا المسمارية",
        "lat": 35.7983,
        "lon": 36.7986,
        "summary_ar": "إحدى أعظم ممالك العصر البرونزي (الألفية الثالثة ق.م) وتقع في تل مرديخ بمحافظة إدلب، اشتُهرت عالميًا باكتشاف القصر الملكي وأرشيف يضم أكثر من 17 ألف لوح ورقيم مسماري؛ مدرجة على القائمة المؤقتة لليونسكو وليست مسجلة رسميًا بعد.",
        "summary_en": "Major 3rd-millennium BCE Bronze Age kingdom at Tell Mardikh in Idlib Governorate, world-famous for its Royal Archive of 17,000+ cuneiform clay tablets; on UNESCO's Tentative List (not yet officially inscribed).",
        "access_notes_ar": "تقع على بعد نحو 25 كم جنوب شرق مدينة إدلب قرب محور طريق حلب–حماة.",
    },
    {
        "slug": "maarrat_al_numan_mosaic_museum",
        "governorate_id": "idlib",
        "city_ar": "معرة النعمان، محافظة إدلب",
        "category": "museum",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "خان مراد باشا ومتحف فسيفساء معرة النعمان",
        "name_en": "Ma'arrat al-Nu'man Mosaic Museum & Khan Murad Pasha",
        "name_fr": "Musée des mosaïques de Maarat al-Numan",
        "name_tr": "Maarratü'n-Numan Mozaik Müzesi",
        "aliases_ar": "معرة النعمان | متحف المعرة | ضريح أبي العلاء المعري | قلعة حارم ودركوش",
        "lat": 35.6486,
        "lon": 36.6753,
        "summary_ar": "يقع داخل خان مراد باشا العثماني التاريخي في مدينة معرة النعمان بمحافظة إدلب (مدينة الشاعر الفيلسوف أبي العلاء المعري) واشتهر بمجموعته النادرة من لوحات الفسيفساء الرومانية والبيزنطية.",
        "summary_en": "Housed inside the 16th-century Ottoman Khan Murad Pasha in Ma'arrat al-Nu'man (Idlib Governorate, hometown of poet Abu al-Ala al-Ma'arri), famed for Roman and Byzantine mosaics.",
        "access_notes_ar": "تقع معرة النعمان جنوب مدينة إدلب قرب قرى جبل الزاوية الأثرية.",
    },

    # ==================== 9. DARAA (درعا) ====================
    {
        "slug": "ancient_city_of_bosra",
        "governorate_id": "daraa",
        "city_ar": "بصرى الشام، محافظة درعا",
        "category": "unesco_heritage",
        "unesco_status": "inscribed",
        "unesco_year": 1980,
        "unesco_id": "unesco_bosra",
        "name_ar": "مدينة بصرى الشام القديمة ومسرحها الروماني البازلتي",
        "name_en": "Ancient City of Bosra & Basalt Roman Theatre",
        "name_fr": "Ancienne ville de Bosra et Théâtre romain en basalte",
        "name_tr": "Bosra Antik Kenti ve Bazalt Roma Tiyatrosu",
        "aliases_ar": "بصرى | بصرى الشام | بصري الشام | عبصرى | مسرح بصرى الروماني | قلعة بصرى | الجامع العمري ببصرى",
        "lat": 32.5197,
        "lon": 36.4816,
        "summary_ar": "تقع مدينة بصرى الشام في سهل حوران بمحافظة درعا جنوب سوريا (ويجب عدم الخلط بينها وبين مدينة البصرة في العراق)، وأُدرجت رسميًا في اليونسكو عام 1980؛ وتضم أحد أكمل المسارح الرومانية المحفوظة في العالم من القرن الثاني الميلادي والمبني من الحجر البازلتي الأسود داخل قلعة أيوبية، بجانب الجامع العمري ودير الراهب بحيرا.",
        "summary_en": "Located in the Hauran plain of Daraa Governorate in southern Syria (distinct from Basra in Iraq), officially inscribed by UNESCO in 1980 and home to one of the world's best-preserved 2nd-century black-basalt Roman theatres enclosed by an Ayyubid citadel.",
        "access_notes_ar": "تقع على بعد نحو 40 كم شرق مدينة درعا ونحو 140 كم جنوب دمشق.",
    },
    {
        "slug": "tell_shihab_waterfalls",
        "governorate_id": "daraa",
        "city_ar": "تل شهاب وزيزون، ريف درعا الغربي",
        "category": "nature",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "شلالات تل شهاب وزيزون ووادي اليرموك",
        "name_en": "Tell Shihab & Zayzoun Waterfalls",
        "name_fr": "Cascades de Tell Shihab",
        "name_tr": "Tel Şihab Şelaleleri",
        "aliases_ar": "شلالات تل شهاب | زيزون | وادي اليرموك | كنيسة القديس جاورجيوس في إزرع",
        "lat": 32.6936,
        "lon": 35.9739,
        "summary_ar": "منطقة شلالات طبيعية وطواحين مائية بازلتية تاريخية تنحدر نحو وادي اليرموك على بعد 17 كم غرب مدينة درعا، وتكمل مع كنيسة القديس جاورجيوس التاريخية في إزرع معالم محافظة درعا.",
        "summary_en": "Natural waterfalls and historic basalt watermills overlooking the Yarmouk valley 17 km west of Daraa city.",
        "access_notes_ar": "أجمل أوقات تدفق الشلالات في أواخر الشتاء والربيع.",
    },
    {
        "slug": "hauran_mansaf_malihi_cuisine",
        "governorate_id": "daraa",
        "city_ar": "درعا والسويداء (سهل وجبل حوران)",
        "category": "food_heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "المطبخ الحوراني والجبلي (المنسف الحوراني المليحي والمغطوطة)",
        "name_en": "Hauran & Southern Syrian Cuisine (Haurani Malihi Mansaf)",
        "name_fr": "Cuisine du Hauran (Mansaf Malihi)",
        "name_tr": "Havran Mutfağı (Melîhî Mensef)",
        "aliases_ar": "المليحي | المنسف الحوراني | منسف مليحي | المغطوطة | الخبز المرقوق | الشنينة",
        "lat": 32.6200,
        "lon": 36.1050,
        "summary_ar": "الطبق التراثي الأشهر في ولائم ومناسبات حوران وجنوب سوريا هو «المنسف الحوراني (المليحي)» المُحضّر من برغل القمح الحوراني البلدي المطبوخ بمرق اللبن الجميد/المخيض ولحم الضأن والسمن البلدي فوق خبز الصاج المرقوق، بجانب المغطوطة ودبس العنب الجبلي.",
        "summary_en": "Southern Syria's celebratory Haurani feast dish: Malihi Mansaf made with coarse local Hauran bulgur wheat simmered in fermented yogurt broth with lamb and ghee over thin saj flatbread.",
        "access_notes_ar": "طبق الضيافة الأصيل في مضافات وقرى درعا والسويداء.",
    },

    # ==================== 10. AS-SUWAYDA (السويداء) ====================
    {
        "slug": "shahba_philippopolis",
        "governorate_id": "as_suwayda",
        "city_ar": "شهبا، محافظة السويداء",
        "category": "heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "مدينة شهبا الأثرية (فيليبوبوليس) ومتحف فسيفساء شهبا",
        "name_en": "Shahba (Philippopolis) & Shahba Mosaic Museum",
        "name_fr": "Shahba (Philippopolis) et Musée des mosaïques",
        "name_tr": "Şehba (Philippopolis) Antik Kenti",
        "aliases_ar": "شهبا | فيليبوبوليس | فيليب العربي | الإمبراطور فيليب العربي",
        "lat": 32.8542,
        "lon": 36.6289,
        "summary_ar": "مدينة رومانية بازلتية متكاملة في محافظة السويداء (جبل العرب) أعاد بناءها ابنها الإمبراطور الروماني فيليب العربي عام 244م تخليدًا لمسقط رأسه، وتضم المسرح والحمامات الرومانية والفيليبون وبواباتها البازلتية ومتحف لوحات الفسيفساء الشهير.",
        "summary_en": "Roman basalt imperial city in As-Suwayda Governorate founded in 244 CE by native-born Roman Emperor Philip the Arab, preserving its theatre, baths, tetrapylon streets, and exquisite mosaic museum.",
        "access_notes_ar": "تقع على بعد 18 كم شمال مدينة السويداء على طريق دمشق–السويداء.",
    },
    {
        "slug": "qanawat_canatha",
        "governorate_id": "as_suwayda",
        "city_ar": "قنوات، محافظة السويداء",
        "category": "heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "مدينة قنوات الأثرية (كاناثا) ومعبد سيع",
        "name_en": "Qanawat (Canatha) & Temple of Sia",
        "name_fr": "Qanawat (Canatha) et sanctuaire de Sia",
        "name_tr": "Kanavat (Canatha) Antik Kenti",
        "aliases_ar": "قنوات | كاناثا | معبد السرايا | معبد هيليوس | معبد سيع | حلف الديكابولس",
        "lat": 32.7556,
        "lon": 36.6181,
        "summary_ar": "إحدى مدن حلف الديكابولس التاريخي وسط غابات السنديان وبساتين التفاح والكروم شمال شرق مدينة السويداء، وتضم مجمع السرايا ومعبد رب الشمس (هيليوس) وبجوارها موقع معبد سيع النبطي–الروماني.",
        "summary_en": "Ancient Decapolis city set amid oak woods, vineyards, and apple orchards 7 km northeast of As-Suwayda, featuring the Seraya basilica complex, Temple of Helios, and nearby Nabataean-Roman Sia.",
        "access_notes_ar": "تعد محورًا رئيسيًا لمسارات المشي الهادئة في جبل العرب.",
    },
    {
        "slug": "salkhad_citadel",
        "governorate_id": "as_suwayda",
        "city_ar": "صلخد، جنوب السويداء",
        "category": "heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "قلعة صلخد البركانية",
        "name_en": "Salkhad Citadel",
        "name_fr": "Citadelle de Salkhad",
        "name_tr": "Salhad Kalesi",
        "aliases_ar": "صلخد | قلعه صلخد | مئذنة صلخد البازلتية",
        "lat": 32.4925,
        "lon": 36.7111,
        "summary_ar": "قلعة أيوبية ومملوكية مشيدة من الحجر البازلتي فوق فوهة بركان خامد في مدينة صلخد جنوب شرق محافظة السويداء، وتطل على سهول حوران والبادية.",
        "summary_en": "Ayyubid-Mamluk basalt fortress crowning an extinct volcanic cone in Salkhad in southeastern As-Suwayda Governorate.",
        "access_notes_ar": "تبعد نحو 32 كم جنوب شرق مدينة السويداء.",
    },

    # ==================== 11. QUNEITRA (القنيطرة) ====================
    {
        "slug": "jubata_al_khashab_quneitra",
        "governorate_id": "quneitra",
        "city_ar": "جباثا الخشب وحضر وخان أرنبة، محافظة القنيطرة",
        "category": "nature_hiking",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "محمية جباثا الخشب الحراجية وهضبة القنيطرة",
        "name_en": "Jubata al-Khashab Forest Reserve & Quneitra Highlands",
        "name_fr": "Réserve forestière de Joubata al-Khachab et Qouneitra",
        "name_tr": "Kuneytra ve Cubata el-Haşab Orman Koruma Alanı",
        "aliases_ar": "القنيطرة | جباثا الخشب | حضر | خان أرنبة | الجولان | سفوح جبل الشيخ",
        "lat": 33.2269,
        "lon": 35.8314,
        "summary_ar": "محمية طبيعية حراجية غنية بأشجار السنديان والبلوط البري وبساتين الكرز والتفاح في شمال محافظة القنيطرة عند السفوح الشرقية لجبل الشيخ وهضبة الجولان.",
        "summary_en": "Oak forest nature reserve and cherry-apple highland orchards at the eastern foothills of Mount Hermon in northern Quneitra Governorate.",
        "access_notes_ar": "يُشترط التقيد بالطرق الرئيسية المسموحة والتصاريح المحلية قبل التوجه إلى المناطق الحدودية.",
    },

    # ==================== 12. DEIR EZ-ZOR (دير الزور) ====================
    {
        "slug": "mari_tell_hariri",
        "governorate_id": "deir_ez_zor",
        "city_ar": "البوكمال (تل الحريري)، محافظة دير الزور",
        "category": "heritage",
        "unesco_status": "tentative",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "مملكة ماري الأثرية (تل الحريري)",
        "name_en": "Ancient Kingdom of Mari (Tell Hariri)",
        "name_fr": "Royaume antique de Mari (Tell Hariri)",
        "name_tr": "Mari Antik Krallığı (Tel Hariri)",
        "aliases_ar": "ماري | تل الحريري | قصر زمري ليم | إيبيح إيل | البوكمال",
        "lat": 34.5503,
        "lon": 40.8894,
        "summary_ar": "عاصمة مملكة ماري المزدهرة في العصر البرونزي (الألفية الثالثة والثانية ق.م) على الضفة الغربية لنهر الفرات قرب البوكمال في محافظة دير الزور، اشتُهرت بقصر الملك زمري ليم وألواحها المسمارية وتمثال إيبيح إيل؛ مدرجة على القائمة المؤقتة لليونسكو.",
        "summary_en": "Bronze Age Mesopotamian-Syrian metropolis on the Euphrates near Abu Kamal in Deir ez-Zor Governorate, famous for the Royal Palace of Zimri-Lim and 25,000 cuneiform tablets; on UNESCO's Tentative List.",
        "access_notes_ar": "تقع على بعد نحو 11 كم شمال غرب مدينة البوكمال في شرق سوريا.",
    },
    {
        "slug": "dura_europos_salihiyah",
        "governorate_id": "deir_ez_zor",
        "city_ar": "الصالحية، محافظة دير الزور",
        "category": "heritage",
        "unesco_status": "tentative",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "مدينة دورا أوروبوس الأثرية (الصالحية)",
        "name_en": "Dura-Europos (Pompeii of the Syrian Desert)",
        "name_fr": "Doura Europos",
        "name_tr": "Dura-Europos Antik Kenti",
        "aliases_ar": "دورا أوروبوس | دورا اوروبوس | الصالحية بدير الزور | بومبي الصحراء",
        "lat": 34.7475,
        "lon": 40.7300,
        "summary_ar": "مدينة هلنستية وفرثية ورومانية محصّنة تطل على جرف نهر الفرات في الصالحية بمحافظة دير الزور، عُرفت بلقب «بومبي الصحراء» لتعدد معابدها وأقدم كنيسة منزلية معروفة وكنيسها المزخرف؛ مدرجة على القائمة المؤقتة لليونسكو.",
        "summary_en": "Hellenistic-Roman cliffside fortress city on the Euphrates in Deir ez-Zor Governorate dubbed the 'Pompeii of the Desert' for its multicultural temples, house-church, and painted synagogue; on UNESCO's Tentative List.",
        "access_notes_ar": "تقع بين الميادين والبوكمال جنوب شرق مدينة دير الزور.",
    },
    {
        "slug": "al_rahba_castle_and_halabiye",
        "governorate_id": "deir_ez_zor",
        "city_ar": "الميادين ووادي الفرات، دير الزور",
        "category": "heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "قلعة الرحبة وموقعا حلبية وزلبية على الفرات",
        "name_en": "Al-Rahba Castle & Halabiye-Zalabiye Euphrates Ruins",
        "name_fr": "Citadelle d'Al-Rahba et Halabiyé-Zalabiyé",
        "name_tr": "Rahbe Kalesi ve Halebiye-Zalebiye",
        "aliases_ar": "قلعة الرحبة | حلبية وزلبية | الميادين | وادي الفرات | الجسر المعلق بدير الزور",
        "lat": 35.0028,
        "lon": 40.4233,
        "summary_ar": "تشرف قلعة الرحبة الأيوبية الإسلامية على سهول الفرات قرب الميادين جنوب شرق دير الزور، بينما تحرس أسوار حلبية وزلبية البيزنطية مضيق الفرات البازلتي شمال غرب دير الزور.",
        "summary_en": "Islamic-era Al-Rahba fortress near Al-Mayadin and the twin Byzantine basalt river fortifications of Halabiye and Zalabiye guarding the Euphrates gorge in Deir ez-Zor Governorate.",
        "access_notes_ar": "تمتد المواقع على طول وادي الفرات في محافظة دير الزور.",
    },
    {
        "slug": "deiri_euphrates_cuisine",
        "governorate_id": "deir_ez_zor",
        "city_ar": "دير الزور ووادي الفرات",
        "category": "food_heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "المطبخ الديري والفراتي (الثريد الديري والكليجة الفراتية والباميا والسمك الفراتي)",
        "name_en": "Deir ez-Zor & Euphrates Cuisine (Deiri Tharid, Kleija & Euphrates Fish)",
        "name_fr": "Cuisine de l'Euphrate et de Deir ez-Zor (Tharid et Kleija)",
        "name_tr": "Deyrizor ve Fırat Mutfağı (Tirit ve Kliçe)",
        "aliases_ar": "الثريد الديري | الثرود | الكليجة الديرية | الكليجة الفراتية | الباميا الديرية | السمك الفراتي المسقوف",
        "lat": 35.3370,
        "lon": 40.1450,
        "summary_ar": "يتميز مطبخ دير الزور ووادي الفرات بكرم الضيافة وأطباق الثريد الديري (الثرود بلحم الضأن والخبز المرقوق والدهن الحر)، والباميا الديرية باللحم، والسمك الفراتي المشوي، وحلوى الكليجة الفراتية المحشوة بالتمر والبهارات العطرية.",
        "summary_en": "Signature Euphrates valley dishes of Deir ez-Zor: Deiri Tharid (lamb broth over flatbread), Deiri okra stew, grilled Euphrates carp, and spiced date-filled Kleija pastries.",
        "access_notes_ar": "تعكس تقاليد وادي الفرات والجزيرة السورية.",
    },

    # ==================== 13. RAQQA (الرقة) ====================
    {
        "slug": "raqqa_rafiqa_bab_baghdad",
        "governorate_id": "raqqa",
        "city_ar": "الرقة",
        "category": "heritage",
        "unesco_status": "tentative",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "الرقة – الرافقة العباسية وباب بغداد",
        "name_en": "Raqqa-Rafiqa: Abbasid Walls & Baghdad Gate (Bab Baghdad)",
        "name_fr": "Raqqa-Rafiqa : Remparts abbassides et Porte de Bagdad",
        "name_tr": "Rakka-Rafika Abbasi Surları ve Bağdat Kapısı",
        "aliases_ar": "باب بغداد | أسوار الرافقة | الرقة العباسية | هارون الرشيد | الجامع العباسي بالرقة",
        "lat": 35.9469,
        "lon": 39.0197,
        "summary_ar": "حاضرة الخلافة العباسية على نهر الفرات التي اتخذها الخليفة هارون الرشيد مقرًا صيفيًا وعاصمة بين 796 و808م؛ تحتفظ بباب بغداد الآجري المزخرف وأسوار مدينة الرافقة ذات التخطيط النعلوي وجامع الرقة العباسي، وهي مدرجة على القائمة المؤقتة لليونسكو.",
        "summary_en": "Abbasid capital on the Euphrates favored by Caliph Harun al-Rashid (796–808 CE), preserving the iconic brick Baghdad Gate (Bab Baghdad), horseshoe walls of Al-Rafiqa, and Great Abbasid Mosque; on UNESCO's Tentative List.",
        "access_notes_ar": "يقع باب بغداد عند الركن الجنوبي الشرقي لأسوار الرافقة التاريخية وسط مدينة الرقة.",
    },
    {
        "slug": "qasr_al_banat_raqqa",
        "governorate_id": "raqqa",
        "city_ar": "الرقة",
        "category": "heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "قصر البنات الأثري بالرقة",
        "name_en": "Qasr al-Banat (Raqqa)",
        "name_fr": "Qasr al-Banat de Raqqa",
        "name_tr": "Rakka Kasrü'l-Benat",
        "aliases_ar": "قصر البنات | آثار الرقة الإسلامية",
        "lat": 35.9491,
        "lon": 39.0168,
        "summary_ar": "معلم أثري إسلامي مبني من الآجر المشوي بأواوين أربعة داخل أسوار الرافقة في مدينة الرقة، يعود للعصرين العباسي والزنكي–الأيوبي ويقع شمال غرب باب بغداد.",
        "summary_en": "Historic four-iwan baked-brick palace ruin inside the old walls of Al-Rafiqa in Raqqa, northwest of Bab Baghdad.",
        "access_notes_ar": "يقع داخل السور التاريخي لمدينة الرقة قرب باب بغداد.",
    },
    {
        "slug": "qalat_jabar_lake_euphrates",
        "governorate_id": "raqqa",
        "city_ar": "الطبقة، بحيرة الفرات (محافظة الرقة)",
        "category": "heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "قلعة جعبر على بحيرة الفرات",
        "name_en": "Qal'at Ja'bar on Lake Euphrates",
        "name_fr": "Citadelle de Qal'at Ja'bar sur le lac de l'Euphrate",
        "name_tr": "Fırat Gölü Caber Kalesi",
        "aliases_ar": "قلعة جعبر | بحيرة الفرات | الطبقة الرقة",
        "lat": 35.8975,
        "lon": 38.4811,
        "summary_ar": "قلعة تاريخية مبنية من الآجر واللبن ومئذنة سلجوقية شامخة تقف اليوم فوق شبه جزيرة/جزيرة تحيط بها مياه بحيرة الفرات قرب مدينة الطبقة غرب محافظة الرقة.",
        "summary_en": "Picturesque brick-built medieval fortress and cylindrical minaret rising on an island peninsula inside Lake Euphrates near Al-Tabqa in Raqqa Governorate.",
        "access_notes_ar": "تقع على بعد نحو 53 كم غرب مدينة الرقة ويربطها ممر بري بضفة البحيرة.",
    },
    {
        "slug": "resafa_sergiopolis",
        "governorate_id": "raqqa",
        "city_ar": "جنوب الطبقة، بادية الرقة",
        "category": "heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "مدينة الرصافة الأثرية (سرجيوبوليس)",
        "name_en": "Resafa (Sergiopolis)",
        "name_fr": "Resafa (Sergiopolis)",
        "name_tr": "Resafe (Sergiopolis) Antik Kenti",
        "aliases_ar": "الرصافة | سرجيوبوليس | رصافة هشام",
        "lat": 35.6283,
        "lon": 38.7569,
        "summary_ar": "مدينة بيزنطية وأموية مسوّرة بالكامل بالحجر الجصي المتلألئ في بادية محافظة الرقة جنوب الفرات، تشتهر ببازيليك القديس سرجيوس والصهاريج المائية الضخمة ورصافة الخليفة هشام بن عبد الملك.",
        "summary_en": "Glistening gypsum-walled Byzantine pilgrimage city and Umayyad caliphal residence of Hisham ibn Abd al-Malik in southern Raqqa Governorate.",
        "access_notes_ar": "تقع على بعد نحو 30 كم جنوب الفرات والطبقة.",
    },

    # ==================== 14. AL-HASAKAH (الحسكة) ====================
    {
        "slug": "tell_halaf_ras_al_ayn",
        "governorate_id": "al_hasakah",
        "city_ar": "رأس العين، محافظة الحسكة",
        "category": "heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "موقع تل حلف الأثري",
        "name_en": "Tell Halaf Archaeological Site",
        "name_fr": "Site archéologique de Tell Halaf",
        "name_tr": "Tel Halaf Arkeolojik Alanı",
        "aliases_ar": "تل حلف | حضارة حلف | جوزانا | رأس العين الحسكة",
        "lat": 36.8264,
        "lon": 40.0397,
        "summary_ar": "موقع أثري عالمي قرب منابع نهر الخابور في رأس العين بمحافظة الحسكة (الجزيرة السورية)، منح اسمه لحضارة «حلف» الفخارية الملونة من الألفية السادسة ق.م وضم مملكة جوزانا الآرامية.",
        "summary_en": "Type-site of the 6th-millennium BCE Neolithic Halaf painted-pottery culture and Iron Age Aramaean kingdom of Guzana near Ras al-Ayn in Al-Hasakah Governorate.",
        "access_notes_ar": "يقع في أقصى شمال غرب محافظة الحسكة.",
    },
    {
        "slug": "tell_mozan_urkesh_and_tell_brak",
        "governorate_id": "al_hasakah",
        "city_ar": "القامشلي والحسكة (الجزيرة السورية)",
        "category": "heritage",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "تل موزان (مملكة أوركيش) وتل براك في الجزيرة السورية",
        "name_en": "Tell Mozan (Hurrian Urkesh) & Tell Brak in Al-Hasakah",
        "name_fr": "Tell Mozan (Urkesh hourrite) et Tell Brak",
        "name_tr": "Tel Mozan (Urkeş) ve Tel Brak (Haseke)",
        "aliases_ar": "تل موزان | أوركيش | اوركيش | تل براك | معبد العيون | تل ليلان | القامشلي | الجزيرة السورية",
        "lat": 37.0572,
        "lon": 40.9969,
        "summary_ar": "من أعرق حواضر حضارات الجزيرة السورية في محافظة الحسكة: يضم تل موزان قرب القامشلي عاصمة مملكة أوركيش الحورية من الألفية الثالثة ق.م، بينما يشتهر تل براك على طريق الحسكة–القامشلي بكونه من أقدم المراكز الحضرية في العالم وبـ«معبد العيون».",
        "summary_en": "Major ancient Mesopotamian-Jazira tells in Al-Hasakah Governorate: Tell Mozan near Qamishli (3rd-millennium BCE Hurrian capital Urkesh) and Tell Brak (famous 4th-millennium BCE Eye Temple).",
        "access_notes_ar": "يقع تل موزان غرب القامشلي وتل براك بين مدينتي الحسكة والقامشلي.",
    },
    {
        "slug": "qamishli_khabur_cultural_hub",
        "governorate_id": "al_hasakah",
        "city_ar": "القامشلي والحسكة والمالكية",
        "category": "neighborhood",
        "unesco_status": "none",
        "unesco_year": None,
        "unesco_id": None,
        "name_ar": "القامشلي وحوض الخابور والمالكية (ديريك)",
        "name_en": "Qamishli, Khabur Basin & Al-Malikiyah (Derik)",
        "name_fr": "Qamichli, bassin du Khabour et Al-Malikiyah",
        "name_tr": "Kamışlı, Habur Havzası ve Malikiye",
        "aliases_ar": "القامشلي | نهر الخابور | المالكية | عين ديوار | جسر عين ديوار الروماني",
        "lat": 37.0503,
        "lon": 41.2294,
        "summary_ar": "تمثل مدن القامشلي والحسكة والمالكية قلب الجزيرة السورية شمال شرق البلاد، وتتميز بتنوعها الثقافي والمجتمعي الغني (العربي والكردي والسرياني/الآشوري والأرمني) وجسر عين ديوار التاريخي قرب دجلة.",
        "summary_en": "Cultural heart of Syria's northeastern Jazira region spanning Qamishli, Al-Hasakah, and Al-Malikiyah (Ain Diwar historic bridge near the Tigris), celebrated for its rich Arab, Kurdish, Syriac-Assyrian, and Armenian heritage.",
        "access_notes_ar": "ترتبط بشبكة طرق برية نحو الرقة ودير الزور وحلب.",
    },
]


# Curated local accommodation platforms & representative heritage stay profiles
# STRICT RULE: ZERO fabricated private phone numbers and ZERO fake live USD/SYP prices!
CURATED_STAYS_GUIDE: List[Dict[str, Any]] = [
    {
        "slug": "platform_ahleen",
        "name_ar": "منصة أهلين (Ahleen) — فنادق البيوت الدمشقية وبيوت الضيافة الموثقة",
        "name_en": "Ahleen Booking Platform (Vetted Courtyard Hotels & Guesthouses)",
        "governorate_id": "damascus",
        "locality_ar": "دمشق القديمة (باب توما والقيمرية) وحمص والمحافظات",
        "stay_type": "beit_arabi_boutique",
        "power_24h_solar": 1,
        "wifi_verified": 1,
        "pay_on_arrival": 1,
        "car_alley_access": "توضح المنصة بدقة مسافة المشي في أزقة المدينة القديمة أو إمكانية وصول السيارة للمدخل",
        "booking_platform": "Ahleen (أهلين)",
        "booking_url": "https://ahleenbooking.com/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "notes_ar": "منصة سورية محلية تفحص الفنادق والبيوت العربية شخصيًا وتعرض ساعات الطاقة الشمسية/المولدة والمياه الساخنة والواي فاي، مع تأكيد الحجز والدفع نقدًا عند الوصول دون الحاجة لبطاقة ائتمان دولية. يُراجع الموقع مباشرة للأسعار الحية المحدثة.",
    },
    {
        "slug": "platform_syria_booking",
        "name_ar": "منصة سوريا بوكينغ (Syria Booking) — الفنادق والمنتجعات والنُزل في المحافظات",
        "name_en": "Syria Booking Platform (Nationwide Hotels, Resorts & Guesthouses)",
        "governorate_id": "nationwide",
        "locality_ar": "دمشق وحلب واللاذقية وطرطوس وحمص وحماة",
        "stay_type": "city_hotel",
        "power_24h_solar": 1,
        "wifi_verified": 1,
        "pay_on_arrival": 1,
        "car_alley_access": "وصول مباشر للسيارة لمعظم فنادق المدن والمنتجعات أو إنزال قريب في الأحياء التاريخية",
        "booking_platform": "Syria Booking (سوريا بوكينغ)",
        "booking_url": "https://syriabooking.sy/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "notes_ar": "منصة حجز فندقي وسياحي سورية تغطي المدن الرئيسية والساحل والجبل مع خرائط تفاعلية وخيار الدفع نقدًا عند الوصول (Pay on Arrival). الأسعار والتوافر متغيرة وتُفحص مباشرة عبر المنصة.",
    },
    {
        "slug": "platform_halasyria",
        "name_ar": "منصة هلا سوريا (HalaSyria) — تصفح وحجز الفنادق عبر الخريطة",
        "name_en": "HalaSyria Hotel Booking Directory",
        "governorate_id": "nationwide",
        "locality_ar": "دمشق وحلب والساحل ووسط سوريا",
        "stay_type": "city_hotel",
        "power_24h_solar": 1,
        "wifi_verified": 1,
        "pay_on_arrival": 1,
        "car_alley_access": "حسب موقع الفندق الموضح على خريطة المنصة",
        "booking_platform": "HalaSyria (هلا سوريا)",
        "booking_url": "https://halasyria.com/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "notes_ar": "تتيح إرسال طلب حجز مجاني دون بطاقة بنكية مسبقة مع تأكيد خلال 24 ساعة والدفع عند الوصول.",
    },
    {
        "slug": "platform_rahal",
        "name_ar": "منصة رحال (Rahal) — فنادق وشقق مفروشة ومزارع ريفية للزوار والمغتربين",
        "name_en": "Rahal App (Hotels, Furnished Apartments & Rural Farms)",
        "governorate_id": "rif_dimashq",
        "locality_ar": "دمشق وريف دمشق (بلودان والزبداني ويعفور) والساحل",
        "stay_type": "rural_farm",
        "power_24h_solar": 1,
        "wifi_verified": 1,
        "pay_on_arrival": 1,
        "car_alley_access": "مواقف سيارات خاصة مباشرة للمزارع والشقق المفروشة",
        "booking_platform": "Rahal (رحال)",
        "booking_url": "https://rahalapp.com/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "notes_ar": "توفر حجوزات الفنادق والشقق المفروشة والمزارع العائلية والرحلات المنظمة مع خيارات دفع مرنة للمغتربين والقادمين إلى سوريا.",
    },
    {
        "slug": "profile_old_damascus_beit_arabi",
        "name_ar": "فئة فنادق البيوت العربية البوتيكية — باب توما والقيمرية بدمشق القديمة",
        "name_en": "Old Damascus Boutique Courtyard Houses (Bab Touma & Al-Qaymariya Profile)",
        "governorate_id": "damascus",
        "locality_ar": "باب توما والقيمرية ومئذنة الشحم، دمشق القديمة",
        "stay_type": "beit_arabi_boutique",
        "power_24h_solar": 1,
        "wifi_verified": 1,
        "pay_on_arrival": 1,
        "car_alley_access": "حارات مشاة تراثية (إنزال السيارة عند ساحة باب توما أو باب شرقي والمشي 100–250 مترًا)",
        "booking_platform": "Ahleen / Syria Booking",
        "booking_url": "https://ahleenbooking.com/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "notes_ar": "ملف إقامة إرشادي: تتميز بيوت دمشق القديمة بفناء الياسمين والبحرة، ويجب قبل الحجز التحقق من توفر طاقة شمسية أو مولدة 24 ساعة ومياه ساخنة وتدفئة شتاءً مع الدفع نقدًا عند الوصول عبر المنصات المحلية المعتمدة.",
    },
    {
        "slug": "profile_aleppo_jdayde_heritage_stay",
        "name_ar": "فئة الفنادق الحجرية التراثية وفنادق المدينة — حي الجديدة والعزيزية بحلب",
        "name_en": "Aleppo Heritage Stone Boutique & City Hotels (Al-Jdayde & Al-Aziziyah Profile)",
        "governorate_id": "aleppo",
        "locality_ar": "حي الجديدة والعزيزية ومحيط قلعة حلب",
        "stay_type": "beit_arabi_boutique",
        "power_24h_solar": 1,
        "wifi_verified": 1,
        "pay_on_arrival": 1,
        "car_alley_access": "وصول مباشر للسيارة في العزيزية والشهباء؛ أزقة مشاة قصيرة في حي الجديدة",
        "booking_platform": "Syria Booking / HalaSyria",
        "booking_url": "https://syriabooking.sy/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "notes_ar": "ملف إقامة إرشادي: تتوفر في حلب فنادق مدينة حديثة وبيوت حجرية تراثية تقدم الإفطار الحلبي، وتُحجز عبر المنصات السورية بخاصية الدفع عند الوصول بعد التأكد من تغطية الكهرباء 24/7.",
    },
    {
        "slug": "profile_latakia_coastal_mountain_stays",
        "name_ar": "فئة النُزل الجبلية والمنتجعات الساحلية — اللاذقية ومشقيتا وصلنفة وكسب",
        "name_en": "Latakia Coastal Resorts & Pine Mountain Lodges (Mashqita, Slenfeh & Kassab Profile)",
        "governorate_id": "latakia",
        "locality_ar": "الشاطئ الأزرق، مشقيتا، صلنفة، كسب",
        "stay_type": "mountain_guesthouse",
        "power_24h_solar": 1,
        "wifi_verified": 1,
        "pay_on_arrival": 1,
        "car_alley_access": "وصول مباشر للسيارة ومواقف متاحة",
        "booking_platform": "Syria Booking / Rahal",
        "booking_url": "https://syriabooking.sy/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "notes_ar": "ملف إقامة إرشادي: تشمل شاليهات الشاطئ الأزرق ونُزل صلنفة وكسب ومشقيتا؛ يُنصح بالحجز المبكر في موسم الصيف والتحقق من التغذية الشمسية والواي فاي عبر المنصة.",
    },
    {
        "slug": "profile_tartus_rural_guesthouses",
        "name_ar": "فئة بيوت الضيافة الريفية العائلية — صافيتا ومشتى الحلو والكفرون وطرطوس",
        "name_en": "Tartus & Coastal Mountain Family Guesthouses (Safita & Mashta al-Helu Profile)",
        "governorate_id": "tartus",
        "locality_ar": "كورنيش طرطوس، صافيتا، مشتى الحلو، الدريكيش",
        "stay_type": "mountain_guesthouse",
        "power_24h_solar": 1,
        "wifi_verified": 1,
        "pay_on_arrival": 1,
        "car_alley_access": "وصول مباشر للسيارة",
        "booking_platform": "Ahleen / Syria Booking",
        "booking_url": "https://ahleenbooking.com/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "notes_ar": "ملف إقامة إرشادي: تشتهر بيوت الضيافة في ريف طرطوس بالإفطار الريفي البلدي (زيتون، لبنة، زعتر بري) والطاقة الشمسية وإمكانية الدفع نقدًا عند الوصول.",
    },
    {
        "slug": "profile_wadi_al_nadara_homs_stays",
        "name_ar": "فئة فنادق ونُزل وادي النصارى وحمص — مرمريتا والحواش والمشتاية",
        "name_en": "Wadi al-Nadara & Homs Mountain Hotels (Marmarita & Crac View Profile)",
        "governorate_id": "homs",
        "locality_ar": "مرمريتا والحواش والمشتاية ووسط حمص",
        "stay_type": "mountain_guesthouse",
        "power_24h_solar": 1,
        "wifi_verified": 1,
        "pay_on_arrival": 1,
        "car_alley_access": "وصول مباشر للسيارة على الطرق الجبلية المعبدة",
        "booking_platform": "Ahleen / Syria Booking",
        "booking_url": "https://ahleenbooking.com/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "notes_ar": "ملف إقامة إرشادي: إقامات جبلية مطلة على قلعة الحصن ووادي النصارى مناسبة للعائلات ومجموعات المشي الجبلي مع الدفع عند الوصول.",
    },
    {
        "slug": "profile_hama_orontes_stays",
        "name_ar": "فئة فنادق ضفاف العاصي ومصايف وادي العيون — محافظة حماة",
        "name_en": "Hama Orontes Center & Wadi al-Uyoun Stays Profile",
        "governorate_id": "hama",
        "locality_ar": "وسط مدينة حماة (محيط النواعير) ومصياف ووادي العيون",
        "stay_type": "city_hotel",
        "power_24h_solar": 1,
        "wifi_verified": 1,
        "pay_on_arrival": 1,
        "car_alley_access": "وصول مباشر للسيارة قرب حدائق النواعير",
        "booking_platform": "Syria Booking / HalaSyria",
        "booking_url": "https://syriabooking.sy/",
        "trust_tier": "T2_PARTNER_SYNCED",
        "notes_ar": "ملف إقامة إرشادي: إقامة وسط مدينة حماة على مقربة من النواعير التاريخية أو في نُزل وادي العيون الصيفية مع خيار الدفع نقدًا عند الوصول.",
    },
]


# Curated local eco-tourism, hiking, camping, horseback & artisan initiatives
# STRICT RULE: ZERO fabricated private phone numbers and ZERO fake live seat counts/prices!
CURATED_INITIATIVES: List[Dict[str, Any]] = [
    {
        "slug": "init_me_the_syrian",
        "name_ar": "جمعية «أنا السوري» (الجمعية السورية للاستكشاف والتوثيق)",
        "name_en": "Me the Syrian (Syrian Exploration & Documentation Society)",
        "governorate_id": "nationwide",
        "regions_ar": "مشقيتا وغابات اللاذقية، القلمون وبلودان، وادي النصارى، جبل العرب، البادية",
        "activity_type": "hiking",
        "difficulty": "moderate",
        "season_ar": "طوال العام بحسب المنطقة (الربيع والخريف للبادية والسهول؛ الصيف للجبال والساحل)",
        "guide_required": 1,
        "permit_required": 1,
        "trust_tier": "T2_PARTNER_SYNCED",
        "reference_url": "https://dalilsyria.net/",
        "safety_notes_ar": "يُمنع الخروج الفردي خارج المسارات الموثقة؛ الالتزام بقائد المسير المرخّص والحذاء الجبلي وكمية المياه الكافية والتحقق من نشرة الطقس والتصاريح المحلية.",
        "leave_no_trace_ar": "عدم ترك أي نفايات بلاستيكية في الطبيعة ومنع إشعال النيران نهائيًا في الغابات الحراجية.",
        "summary_ar": "مبادرة وجمعية سورية رائدة في توثيق المسارات الطبيعية والأثرية وتنظيم رحلات المشي الجبلي (الهايكنغ) والتخييم البيئي واستكشاف المغاور بإشراف أدلاء سوريين مختصين.",
    },
    {
        "slug": "init_sama_mountain_activities",
        "name_ar": "الجمعية السورية للأنشطة الجبلية (SAMA)",
        "name_en": "Syrian Association for Mountain Activities (SAMA)",
        "governorate_id": "nationwide",
        "regions_ar": "جبال الساحل السوري، القلمون، الحرمون/بلودان، جبل العرب",
        "activity_type": "hiking",
        "difficulty": "moderate_hard",
        "season_ar": "نيسان حتى تشرين الثاني للمسارات الصخرية، ومسارات ثلجية شتوية بإشراف تقني",
        "guide_required": 1,
        "permit_required": 1,
        "trust_tier": "T2_PARTNER_SYNCED",
        "reference_url": "https://syrian.zone/",
        "safety_notes_ar": "تعتمد معايير السلامة الجبلية الدولية (UIAA)؛ تتطلب المسارات التقنية والتسلق معدات حماية معتمدة ومرافقة مدرب جبلي مرخّص.",
        "leave_no_trace_ar": "احترام الغطاء النباتي الجبلي ومسارات الرعي المحلية وعدم تحريك الحجارة الأثرية.",
        "summary_ar": "مرجعية متخصصة في المسير الجبلي التقني والتسلق وتأهيل أدلاء الجبال في سوريا وفق معايير السلامة المعتمدة.",
    },
    {
        "slug": "init_sscw_wildlife_conservation",
        "name_ar": "الجمعية السورية لحماية الحياة البرية (SSCW)",
        "name_en": "Syrian Society for the Conservation of Wildlife (SSCW)",
        "governorate_id": "nationwide",
        "regions_ar": "محمية الشوح والأرز بصلنفة، غابات الفرلق، البادية السورية، البحيرات والمحميات الطبيعية",
        "activity_type": "ecotourism_conservation",
        "difficulty": "easy_moderate",
        "season_ar": "الربيع والخريف لمواسم هجرة الطيور والازدهار النباتي",
        "guide_required": 1,
        "permit_required": 1,
        "trust_tier": "T2_PARTNER_SYNCED",
        "reference_url": "https://syrian.zone/wild",
        "safety_notes_ar": "التقيد بحدود المحميات الطبيعية المعلنة وعدم إزعاج الطيور أو الكائنات البرية.",
        "leave_no_trace_ar": "تطبيق مبادئ «لا تترك أثرًا» وحظر الصيد وقطف النباتات النادرة وإشعال الحطب.",
        "summary_ar": "جمعية وطنية تُعنى بحماية التنوع الحيوي السوري ورصد الطيور وتطوير أخلاقيات السياحة البيئية المسؤولة في المحميات الطبيعية.",
    },
    {
        "slug": "trail_latakia_mashqita_furluq_slenfeh",
        "name_ar": "مسارات المشي والتخييم البيئي في بحيرات مشقيتا وغابات الفرلق وصلنفة",
        "name_en": "Mashqita Lakes, Al-Furluq & Slenfeh Hiking and Eco-Camping Trails",
        "governorate_id": "latakia",
        "regions_ar": "بحيرات مشقيتا، محمية الفرلق وكسب، غابات الشوح والأرز في صلنفة (اللاذقية)",
        "activity_type": "camping",
        "difficulty": "moderate",
        "season_ar": "أيار (مايو) حتى تشرين الأول (أكتوبر)",
        "guide_required": 1,
        "permit_required": 1,
        "trust_tier": "T2_PARTNER_SYNCED",
        "reference_url": "https://organicmaps.app/",
        "safety_notes_ar": "يُشترط الانضمام لمجموعة منظمة مع دليل محلي يعرف تضاريس الغابات ومخارج الطوارئ، وتجنب التخييم الفردي العشوائي.",
        "leave_no_trace_ar": "حظر صارم لإشعال النار المفتوحة أو الفحم بين أشجار الصنوبر والشوح منعًا لحرائق الغابات؛ استخدام مواقد غاز محمولة في نقاط التخييم المصرحة فقط.",
        "summary_ar": "شبكة المسارات الطبيعية الأشهر في الساحل السوري للمشي الجبلي والتخييم بين البحيرات السبع في مشقيتا وغابات الصنوبر في الفرلق وكسب وقمم صلنفة.",
    },
    {
        "slug": "trail_wadi_al_nadara_hiking_equestrian",
        "name_ar": "مسارات المشي الريفي والفروسية في وادي النصارى ومرمريتا",
        "name_en": "Wadi al-Nadara & Marmarita Countryside Trekking & Equestrian Trails",
        "governorate_id": "homs",
        "regions_ar": "مرمريتا، الحواش، المشتاية، محيط قلعة الحصن ودير مار جرجس (ريف حمص الغربي)",
        "activity_type": "horseback_riding",
        "difficulty": "easy_moderate",
        "season_ar": "نيسان (أبريل) حتى تشرين الأول (أكتوبر)",
        "guide_required": 1,
        "permit_required": 0,
        "trust_tier": "T2_PARTNER_SYNCED",
        "reference_url": "https://dalilsyria.net/",
        "safety_notes_ar": "ارتداء خوذة الركوب المخصصة والمرافقة الإلزامية من مدرب الإسطبل المحلي، والتنسيق المسبق قبل 24 ساعة.",
        "leave_no_trace_ar": "البقاء على الدروب الزراعية المحددة وعدم عبور البساتين الخاصة دون إذن أصحابها.",
        "summary_ar": "جولات ركوب خيل ريفية ومسارات مشي بين الينابيع والقرى الجبلية الخضراء المطلة على قلعة الحصن في غرب محافظة حمص.",
    },
    {
        "slug": "trail_qalamoun_mar_musa_camping",
        "name_ar": "مسار جبال القلمون ودير مار موسى ورصد النجوم",
        "name_en": "Qalamoun Mountains, Deir Mar Musa Hike & Stargazing Camp",
        "governorate_id": "rif_dimashq",
        "regions_ar": "النبك، دير مار موسى الحبشي، دير عطية، معلولا (ريف دمشق)",
        "activity_type": "camping",
        "difficulty": "moderate",
        "season_ar": "الربيع (آذار–أيار) والخريف (أيلول–تشرين الثاني) وليالي الصيف الصافية لرصد النجوم",
        "guide_required": 1,
        "permit_required": 1,
        "trust_tier": "T2_PARTNER_SYNCED",
        "reference_url": "https://dalilsyria.net/",
        "safety_notes_ar": "فوارق حرارية كبيرة ليلًا في القلمون تتطلب ملابس دافئة ومخيمًا مرخّصًا ومياه شرب كافية والانتباه من السيول المطرية المفاجئة في الأودية الصخرية.",
        "leave_no_trace_ar": "ممنوع إشعال النار خارج الحلقات الحجرية المخصصة في المخيمات المعتمدة وجمع كامل المخلفات.",
        "summary_ar": "تجربة تجمع المشي الجبلي في أودية القلمون الصخرية وزيارة دير مار موسى الحبشي مع أمسيات تخييم ورصد نجوم في سماء صافية قليلة التلوث الضوئي.",
    },
    {
        "slug": "init_bloudan_equestrian_highlands",
        "name_ar": "مبادرات الفروسية وركوب الخيل الجبلية في بلودان والزبداني",
        "name_en": "Bloudan & Zabadani Highland Horseback Riding Clubs",
        "governorate_id": "rif_dimashq",
        "regions_ar": "بلودان، سهل الزبداني، يعفور (ريف دمشق)",
        "activity_type": "horseback_riding",
        "difficulty": "easy_moderate",
        "season_ar": "أيار حتى تشرين الأول (ومسارات ربيعية في يعفور والزبداني)",
        "guide_required": 1,
        "permit_required": 0,
        "trust_tier": "T2_PARTNER_SYNCED",
        "reference_url": "https://rahalapp.com/",
        "safety_notes_ar": "التحقق من ترخيص النادي أو الإسطبل وملاءمة الخيل لمستوى المبتدئين أو الأطفال برفقة سايس/مدرب مختص.",
        "leave_no_trace_ar": "الحفاظ على نظافة المروج الجبلية وبساتين التفاح المحيطة ببلودان.",
        "summary_ar": "أندية وإسطبلات ريفية محلية في مصايف بلودان ومحيط دمشق تقدم جولات خيل عربية وتجارب فروسية عائلية في الهواء الجبلي المعتدل.",
    },
    {
        "slug": "trail_jabal_al_arab_suwayda",
        "name_ar": "مسار جبل العرب بين الكروم والقرى البازلتية (قنوات وشهبا)",
        "name_en": "Jabal al-Arab Vineyards & Roman Basalt Villages Trail (As-Suwayda)",
        "governorate_id": "as_suwayda",
        "regions_ar": "قنوات، شهبا، سيع، ظهر الجبل، الكفر (محافظة السويداء)",
        "activity_type": "hiking",
        "difficulty": "easy_moderate",
        "season_ar": "الربيع وموسم قطاف العنب والتفاح (أواخر الصيف والخريف)",
        "guide_required": 1,
        "permit_required": 0,
        "trust_tier": "T2_PARTNER_SYNCED",
        "reference_url": "https://dalilsyria.net/",
        "safety_notes_ar": "يشترط التنسيق المسبق مع دليل محلي من أبناء المنطقة وحمل قبعة ومياه كافية.",
        "leave_no_trace_ar": "احترام كروم العنب وبساتين التفاح الأهلية وعدم تسلق الجدران البازلتية الأثرية الهشة.",
        "summary_ar": "مسارات مشي ثقافية وطبيعية مناسبة للعائلات تربط غابات السنديان وكروم العنب بالمعالم الرومانية البازلتية في قنوات ومعبد سيع وشهبا.",
    },
    {
        "slug": "trail_tartus_mashta_safita_ecotrail",
        "name_ar": "مسارات ريف طرطوس البيئية (مشتى الحلو وصافيتا والكفرون ودريكيش)",
        "name_en": "Tartus Mountain Eco-Trails (Mashta al-Helu, Safita & Al-Kafroun)",
        "governorate_id": "tartus",
        "regions_ar": "مشتى الحلو، الكفرون، صافيتا، دريكيش، القدموس (ريف طرطوس)",
        "activity_type": "hiking",
        "difficulty": "easy_moderate",
        "season_ar": "نيسان حتى تشرين الثاني",
        "guide_required": 1,
        "permit_required": 0,
        "trust_tier": "T2_PARTNER_SYNCED",
        "reference_url": "https://organicmaps.app/",
        "safety_notes_ar": "استخدام أحذية مشي مانعة للانزلاق قرب الينابيع ومغارة الضوايات ومرافقة دليل ريفي محلي.",
        "leave_no_trace_ar": "حماية ينابيع المياه المعدنية والأحراج الجبلية من أي مخلفات.",
        "summary_ar": "مسارات مشي قروية وسياحة بطيئة بين الينابيع والغابات والبيوت الريفية في جبال محافظة طرطوس مع تذوق المونة الساحلية.",
    },
    {
        "slug": "workshop_damascus_brocade_mosaic",
        "name_ar": "ورشات الحرف الدمشقية التراثية (البروكار والموزاييك والزجاج المنفوخ)",
        "name_en": "Damascene Brocade, Wood Mosaic & Blown-Glass Artisan Workshops",
        "governorate_id": "damascus",
        "regions_ar": "التكية السليمانية (سوق المهن اليدوية) ودمشق القديمة",
        "activity_type": "artisan_workshop",
        "difficulty": "easy",
        "season_ar": "طوال العام",
        "guide_required": 0,
        "permit_required": 0,
        "trust_tier": "T1_OFFICIAL_VERIFIED",
        "reference_url": "https://dalilsyria.net/",
        "safety_notes_ar": "الالتزام بتعليمات الحرفيين عند الاقتراب من أفران الزجاج المنفوخ التقليدية.",
        "leave_no_trace_ar": "دعم الحرفيين المحليين بشراء القطع اليدوية الأصيلة الموثقة المنشأ.",
        "summary_ar": "تجارب حية لمشاهدة وتعلّم حياكة البروكار الدمشقي الحريري وتطعيم الخشب بالموزاييك والصدف ونفخ الزجاج اليدوي في التكية السليمانية ودمشق القديمة.",
    },
    {
        "slug": "workshop_aleppo_laurel_soap",
        "name_ar": "ورشات وتجارب صناعة صابون الغار الحلبي التقليدي",
        "name_en": "Traditional Aleppo Laurel Soap Crafting Workshops",
        "governorate_id": "aleppo",
        "regions_ar": "خانات ومصابن حلب القديمة (محافظة حلب)",
        "activity_type": "artisan_workshop",
        "difficulty": "easy",
        "season_ar": "طوال العام (وموسم الطبخ التقليدي الرئيسي في الخريف والشتاء بعد قطاف الزيتون)",
        "guide_required": 0,
        "permit_required": 0,
        "trust_tier": "T2_PARTNER_SYNCED",
        "reference_url": "https://syrian-heritage.org/",
        "safety_notes_ar": "ارتداء أحذية مريحة غير قابلة للانزلاق داخل أرضيات المصابن الحجرية التاريخية.",
        "leave_no_trace_ar": "الحفاظ على نظافة الخانات الأثرية ودعم المصابن التقليدية العائلية.",
        "summary_ar": "زيارات ثقافية وورشات تعريفية بمراحل طبخ وتقطيع وختم وتجفيف صابون الغار الحلبي الأصيل بزيت الزيتون وزيت الغار في مصابن وخانات حلب القديمة.",
    },
]


# Transit, microbuses (سرافيس), border crossings, ride-hailing, and offline maps ecosystem
CURATED_TRANSIT_AND_CROSSINGS: List[Dict[str, Any]] = [
    {
        "slug": "syrian_zone_transit_microbus",
        "category": "urban_microbus",
        "name_ar": "خريطة خطوط السرافيس والنقل الداخلي — ترانزيت المساحة السورية",
        "name_en": "Syrian Zone Transit (Urban Microbus / Servis Routes Map)",
        "corridor_or_scope_ar": "دمشق وحلب وحمص واللاذقية والمدن السورية",
        "reference_url": "https://syrian.zone/transit",
        "offline_capable": 0,
        "trust_tier": "T2_PARTNER_SYNCED",
        "details_ar": "مرجع تفاعلي مفتوح المصدر لخطوط السرافيس (الميكروباص) وحافلات النقل الداخلي ونقاط التوقف والمسارات داخل المدن السورية.",
        "details_en": "Open-source interactive map of urban microbus ('servis' / سرافيس) and city bus lines, stops, and routes across Syrian cities.",
    },
    {
        "slug": "syrian_zone_border_crossings",
        "category": "border_crossings",
        "name_ar": "دليل المنافذ والمعابر الحدودية البرية والبحرية السورية",
        "name_en": "Syrian Zone Border Crossings Status & Official Channels",
        "corridor_or_scope_ar": "المنافذ الحدودية البرية والبحرية (لبنان، الأردن، تركيا، العراق، الموانئ)",
        "reference_url": "https://syrian.zone/crossings",
        "offline_capable": 0,
        "trust_tier": "T2_PARTNER_SYNCED",
        "details_ar": "يعرض مواقع المعابر الحدودية السورية وساعات العمل المحدثة والحسابات والقنوات الرسمية؛ يجب التحقق المباشر عبر الإنترنت قبل السفر لأن ساعات العمل والإجراءات قابلة للتغير.",
        "details_en": "Live status, map locations, and official contact links for Syria's land and sea border crossings; always verify live operating hours before departure.",
    },
    {
        "slug": "pullman_damascus_coastal_corridor",
        "category": "intercity_pullman",
        "name_ar": "حافلات البولمان بين دمشق وطرطوس واللاذقية",
        "name_en": "Intercity Pullman Coaches: Damascus ↔ Tartus ↔ Latakia",
        "corridor_or_scope_ar": "دمشق – حمص – طرطوس – بانياس – جبلة – اللاذقية",
        "reference_url": "https://syrian.zone/transit",
        "offline_capable": 1,
        "trust_tier": "T1_OFFICIAL_VERIFIED",
        "details_ar": "تربط حافلات البولمان المكيفة كراجات الانطلاق في دمشق بمدن الساحل السوري؛ تستغرق الرحلة التقريبية نحو 3 إلى 3.5 ساعات إلى طرطوس ونحو 4 إلى 5 ساعات إلى اللاذقية بحسب الخط وحالة الطريق.",
        "details_en": "Air-conditioned intercity Pullman coaches linking Damascus terminals with Tartus (~3–3.5 hours) and Latakia (~4–5 hours depending on route and traffic).",
    },
    {
        "slug": "pullman_damascus_central_aleppo_corridor",
        "category": "intercity_pullman",
        "name_ar": "حافلات البولمان على محور دمشق – حمص – حماة – حلب",
        "name_en": "Intercity Pullman Coaches: Damascus ↔ Homs ↔ Hama ↔ Aleppo (M5 Corridor)",
        "corridor_or_scope_ar": "دمشق – حمص – حماة – إدلب/سراقب – حلب",
        "reference_url": "https://syrian.zone/transit",
        "offline_capable": 1,
        "trust_tier": "T1_OFFICIAL_VERIFIED",
        "details_ar": "المحور البري الرئيسي شمال–جنوب؛ تستغرق الرحلة التقريبية من دمشق نحو ساعتين إلى حمص، و2.5–3 ساعات إلى حماة، ونحو 4.5 إلى 5.5 ساعات إلى حلب مع حجز التذاكر نقدًا في مكاتب الشركات المعتمدة.",
        "details_en": "Primary north-south intercity coach corridor connecting Damascus to Homs (~2h), Hama (~2.5–3h), and Aleppo (~4.5–5.5h); tickets booked in cash at terminal offices.",
    },
    {
        "slug": "pullman_southern_eastern_corridors",
        "category": "intercity_pullman",
        "name_ar": "خطوط النقل بين المحافظات الجنوبية (درعا والسويداء) والشرقية (الرقة ودير الزور والحسكة)",
        "name_en": "Southern (Daraa/Suwayda) & Eastern (Raqqa/Deir ez-Zor/Hasakah) Intercity Coaches",
        "corridor_or_scope_ar": "دمشق – درعا / السويداء؛ ومحاور الفرات والجزيرة السورية",
        "reference_url": "https://syrian.zone/transit",
        "offline_capable": 1,
        "trust_tier": "T2_PARTNER_SYNCED",
        "details_ar": "تستغرق الرحلة من دمشق إلى درعا أو السويداء نحو 1.5 إلى ساعتين، بينما تربط حافلات المسافات الطويلة مدن الفرات والجزيرة (دير الزور والرقة والحسكة والقامشلي) بدمشق وحلب مع ضرورة التحقق المسبق من مواعيد الانطلاق.",
        "details_en": "Southern intercity lines connect Damascus to Daraa and As-Suwayda (~1.5–2h), while long-distance Euphrates/Jazira coaches serve Raqqa, Deir ez-Zor, Al-Hasakah, and Qamishli.",
    },
    {
        "slug": "ride_hailing_yallago_zakinn",
        "category": "ride_hailing",
        "name_ar": "تطبيقات طلب التكسي الذكية (يلا غو YallaGo وZAKINN)",
        "name_en": "YallaGo! & ZAKINN Urban Ride-Hailing Apps",
        "corridor_or_scope_ar": "دمشق وحلب وحمص واللاذقية والمدن الكبرى",
        "reference_url": "https://yallago.net/",
        "offline_capable": 0,
        "trust_tier": "T2_PARTNER_SYNCED",
        "details_ar": "توفر تطبيقات طلب السيارات المحلية مثل YallaGo وZAKINN تسعيرة واضحة مسبقة وتتبع GPS والدفع نقدًا، مما يجنّب الزائر المساومة على أجرة التكسي في الشارع.",
        "details_en": "Syria's local ride-hailing apps (YallaGo! and ZAKINN) provide upfront fixed taxi fares, GPS tracking, and cash payment without street fare haggling.",
    },
    {
        "slug": "offline_maps_organic_osmand_masar",
        "category": "offline_navigation",
        "name_ar": "خرائط الملاحة بدون إنترنت (Organic Maps وOsmAnd ومسار Masar)",
        "name_en": "Offline Syria Navigation Maps (Organic Maps, OsmAnd & Masar)",
        "corridor_or_scope_ar": "جميع المحافظات السورية الـ14 والأحياء القديمة ومسارات الجبال",
        "reference_url": "https://organicmaps.app/",
        "offline_capable": 1,
        "trust_tier": "T1_OFFICIAL_VERIFIED",
        "details_ar": "يُنصح بتحميل خريطة سوريا كاملة مسبقًا على تطبيق Organic Maps (مجاني ومفتوح المصدر مع خطوط الارتفاع ومسارات المشي ويفتح روابط geo: مباشرة) أو تطبيق OsmAnd لملفات GPX أو تطبيق مسار (Masar: Offline Syria Maps).",
        "details_en": "Download the full OpenStreetMap Syria pack ahead of arrival in Organic Maps (opens `geo:` deep links offline with contour trails), OsmAnd (GPX tracks), or Masar Offline Syria Maps.",
    },
    {
        "slug": "syrian_zone_mishwar_atlas",
        "category": "civic_directory",
        "name_ar": "مشوار وأطلس المساحة السورية (Syrian Zone Mishwar & Atlas)",
        "name_en": "Syrian Zone Mishwar POI Map & 14-Governorate Atlas",
        "corridor_or_scope_ar": "جميع المحافظات السورية الـ14 و70 منطقة إدارية",
        "reference_url": "https://syrian.zone/mishwar",
        "offline_capable": 0,
        "trust_tier": "T2_PARTNER_SYNCED",
        "details_ar": "دليل مجتمعي مفتوح المصدر يضم خريطة الأماكن والمطاعم (مشوار)، وأطلس المحافظات والمناطق، ودليل الهواتف الرسمية.",
        "details_en": "Open-source Syrian civic & geographic hub providing Mishwar POI discovery, the 14-governorate/70-district Atlas, and verified official directories.",
    },
]


# Official T1_OFFICIAL_VERIFIED contact & emergency numbers
CURATED_VERIFIED_CONTACTS: List[Dict[str, Any]] = [
    {
        "slug": "labbaik_tourism_complaints",
        "topic": "tourism_complaints",
        "authority_ar": "مركز «لبيك» للشكاوى ودعم الزوار – وزارة السياحة السورية",
        "authority_en": "Labbaik Tourist Support & Complaints Center (Syrian Ministry of Tourism)",
        "short_code": "011137",
        "phone": "+963 11 2270001",
        "whatsapp": "+963 934 137 137",
        "email": "137@mots.gov.sy",
        "portal_url": "https://mots.gov.sy/",
        "trust_tier": "T1_OFFICIAL_VERIFIED",
        "instructions_ar": "لتقديم شكوى رسمية عن مبالغة في الأسعار أو فرض ضيافة/مقبلات غير مطلوبة في مطعم أو فندق: (1) وثّق اسم المنشأة وعنوانها وتاريخ ووقت الزيارة، (2) صوّر الفاتورة المفصّلة وقائمة الأسعار المعلنة، (3) أرسل الصور والتفاصيل إلى واتساب لبيك +963 934 137 137 أو البريد 137@mots.gov.sy أو اتصل على الرقم المختصر 011137. تمنع الأنظمة احتساب أي مواد لم يطلبها الزائر.",
        "instructions_en": "For official tourism complaints (restaurant overcharging, unrequested table items, hotel disputes): document venue name, location, date/time, and photograph both the itemized bill and posted menu, then send via WhatsApp to +963 934 137 137, email 137@mots.gov.sy, or dial 011137.",
    },
    {
        "slug": "consumer_protection_119",
        "topic": "consumer_protection",
        "authority_ar": "شكاوى التموين وحماية المستهلك",
        "authority_en": "Consumer Protection & Supply Complaints Hotline",
        "short_code": "119",
        "phone": "119",
        "whatsapp": "",
        "email": "",
        "portal_url": "https://syrian.zone/phonebook",
        "trust_tier": "T1_OFFICIAL_VERIFIED",
        "instructions_ar": "الرقم المختصر 119 مخصص لشكاوى الأسعار التجارية العامة وسلامة الأغذية ومخالفات البيع في الأسواق.",
        "instructions_en": "Dial 119 for general commercial pricing violations, retail overcharging, and food-safety complaints.",
    },
    {
        "slug": "emergency_police_112",
        "topic": "police",
        "authority_ar": "طوارئ الشرطة والنجدة",
        "authority_en": "National Police Emergency",
        "short_code": "112",
        "phone": "112",
        "whatsapp": "",
        "email": "",
        "portal_url": "https://syrian.zone/phonebook",
        "trust_tier": "T1_OFFICIAL_VERIFIED",
        "instructions_ar": "الرقم الوطني المجاني لطوارئ الشرطة والنجدة في جميع المحافظات السورية: 112.",
        "instructions_en": "Syria's national toll-free Police emergency hotline across all governorates: 112.",
    },
    {
        "slug": "emergency_ambulance_110",
        "topic": "ambulance",
        "authority_ar": "طوارئ الإسعاف السريع",
        "authority_en": "National Ambulance & Medical Emergency",
        "short_code": "110",
        "phone": "110",
        "whatsapp": "",
        "email": "",
        "portal_url": "https://syrian.zone/phonebook",
        "trust_tier": "T1_OFFICIAL_VERIFIED",
        "instructions_ar": "الرقم الوطني المجاني لطوارئ الإسعاف الطبي السريع في سوريا: 110.",
        "instructions_en": "Syria's national Ambulance & emergency medical response hotline: 110.",
    },
    {
        "slug": "emergency_fire_113",
        "topic": "fire",
        "authority_ar": "طوارئ الإطفاء والدفاع المدني",
        "authority_en": "Fire Brigade & Civil Defense Emergency",
        "short_code": "113",
        "phone": "113",
        "whatsapp": "",
        "email": "",
        "portal_url": "https://syrian.zone/phonebook",
        "trust_tier": "T1_OFFICIAL_VERIFIED",
        "instructions_ar": "الرقم الوطني لطوارئ فوج الإطفاء والحرائق (بما يشمل الإبلاغ الفوري عن أي حرائق حراجية): 113.",
        "instructions_en": "Syria's national Fire & Civil Defense emergency hotline (including forest fire alerts): 113.",
    },
    {
        "slug": "emergency_traffic_115",
        "topic": "traffic_highway",
        "authority_ar": "شرطة المرور وأمن الطرق العامة",
        "authority_en": "Traffic Police & Highway Assistance",
        "short_code": "115",
        "phone": "115",
        "whatsapp": "",
        "email": "",
        "portal_url": "https://syrian.zone/phonebook",
        "trust_tier": "T1_OFFICIAL_VERIFIED",
        "instructions_ar": "الرقم المختصر لشرطة المرور والحوادث على الطرق العامة والسريعة: 115.",
        "instructions_en": "Syria's Traffic Police & highway incident hotline: 115.",
    },
    {
        "slug": "ministry_of_tourism_portal",
        "topic": "ministry_portal",
        "authority_ar": "البوابة الرسمية لوزارة السياحة السورية",
        "authority_en": "Syrian Ministry of Tourism Official Portal",
        "short_code": "011137",
        "phone": "+963 11 2270001",
        "whatsapp": "+963 934 137 137",
        "email": "info@mots.gov.sy",
        "portal_url": "https://mots.gov.sy/",
        "trust_tier": "T1_OFFICIAL_VERIFIED",
        "instructions_ar": "الموقع الرسمي لوزارة السياحة السورية للتحقق من المكاتب السياحية والأدلاء المرخّصين والمسارات الرسمية.",
        "instructions_en": "Official portal of the Syrian Ministry of Tourism for licensed tour agencies, guides, and official advisories.",
    },
]


def _assert_zero_fake_phones_or_prices(records: List[Dict[str, Any]], table_label: str) -> None:
    """Deterministic CI-grade safety assertion blocking any private phone or live price leakage."""
    for rec in records:
        serialized = json.dumps(rec, ensure_ascii=False)
        if _FORBIDDEN_PRIVATE_PHONE_RE.search(serialized):
            raise ValueError(f"Forbidden private phone pattern detected in {table_label}: {rec.get('slug')}")
        if _FORBIDDEN_LIVE_PRICE_RE.search(serialized):
            raise ValueError(f"Forbidden live price figure detected in {table_label}: {rec.get('slug')}")


def load_accepted_content_places(
    content_dir: Optional[Path | str] = None,
    reference_date: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """Stage 4 ('Use') gate: load only accepted, unexpired places from top-level data/content/*.yaml.

    Strictly ignores `staging/` and skips any place whose `opening_hours.verification_status`
    is `needs_field_check` or `expired`, or whose `opening_hours.expires_at` is in the past.
    """
    target_dir = Path(content_dir) if content_dir else (REPO_ROOT / "data" / "content")
    if not target_dir.exists():
        return []

    ref = reference_date or date.today()
    try:
        from content.schema import VerificationStatus
        from content.validate import load_content_dir
    except Exception:
        return []

    places, _, errors = load_content_dir(target_dir)
    if errors:
        return []

    accepted: List[Dict[str, Any]] = []
    for p in places:
        oh = p.opening_hours
        if oh.verification_status in (
            VerificationStatus.NEEDS_FIELD_CHECK,
            VerificationStatus.EXPIRED,
        ):
            continue
        if oh.expires_at and oh.expires_at < ref:
            continue

        gov_id = p.governorate.lower().replace("-", "_").replace(" ", "_")
        unesco_status = "inscribed" if p.unesco_status.startswith("inscribed") else (
            "tentative" if p.unesco_status.startswith("tentative") else "none"
        )
        accepted.append(
            {
                "slug": p.id,
                "governorate_id": gov_id,
                "city_ar": p.governorate,
                "category": p.category,
                "unesco_status": unesco_status,
                "unesco_year": None,
                "unesco_id": p.unesco_id,
                "name_ar": p.name_ar,
                "name_en": p.name_en,
                "name_fr": p.name_en,
                "name_tr": p.name_en,
                "aliases_ar": " | ".join(p.tags),
                "lat": float(p.lat),
                "lon": float(p.lon),
                "trust_tier": "T1_ACCEPTED_CONTENT" if p.trust_tier.value == "canonical_t1" else "T2_VERIFIED_CONTENT",
                "summary_ar": p.stories.msa,
                "summary_en": p.stories.english,
                "access_notes_ar": p.etiquette_ar,
            }
        )
    return accepted


_STATUS_OF_ACCESS = {
    "open": "open_to_visitors",
    "partly_open": "partly_open_needs_field_check",
    "closed": "closed_needs_field_check",
    "unknown": "unknown_needs_field_check",  # The sources disagree, or none of them knows
}


def _english_of_imported_places() -> Dict[str, Tuple[str, str]]:
    """Name and text for the places that syrian.zone / Mishwar describes in Arabic only."""
    import yaml

    content = yaml.safe_load((REPO_ROOT / "data" / "content" / "english_of_imported_places_v1.yaml").read_text(encoding="utf-8"))
    return {slug: (name, text) for slug, (name, text) in content["english"].items()}


def _insert_place_histories(conn: sqlite3.Connection, path: Path, gov_to_id: Dict[str, str]) -> None:
    """Load the dated events of the landmarks, and stop when a record of the same place says something else."""
    import yaml

    for place in yaml.safe_load(path.read_text(encoding="utf-8"))["place_histories"]:
        gid = gov_to_id[place["governorate"]]
        conn.execute(
            "INSERT INTO place_histories (place_id, name_ar, name_en, governorate_id, checked_at, expires_at) VALUES (?, ?, ?, ?, ?, ?);",
            (place["id"], place["name_ar"], place["name_en"], gid, place["checked_at"], place["expires_at"]),
        )
        for position, event in enumerate(place["events"]):
            conn.execute(
                """
                INSERT INTO place_events (
                    place_id, position, date, condition, access, text_ar, text_en, source_urls_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    place["id"], position, event["date"], event.get("condition", ""), event.get("access", ""),
                    event["text_ar"], event["text_en"], json.dumps(event["source_urls"]),
                ),
            )
        access = next((e["access"] for e in reversed(place["events"]) if e.get("access")), "")
        for record in place["records"]:
            table, slug = record.split("/")
            row = conn.execute(f"SELECT * FROM {table} WHERE slug = ? AND governorate_id = ?;", (slug, gid)).fetchone()  # noqa: S608
            if row is None:
                raise ValueError(f"{place['id']}: there is no record {record} in {gid}")
            status = dict(row).get("conservation_access_status")
            if access and status and status != _STATUS_OF_ACCESS[access]:
                raise ValueError(f"{place['id']}: {record} says {status}, but its newest event says {access}")
            conn.execute(
                "INSERT INTO place_history_records (source_table, slug, place_id) VALUES (?, ?, ?);", (table, slug, place["id"])
            )


def _insert_traveler_facts(conn: sqlite3.Connection, path: Path) -> None:
    """Load the facts for the whole country or one governorate, such as which banknotes are valid."""
    import yaml

    for fact in yaml.safe_load(path.read_text(encoding="utf-8"))["traveler_facts"]:
        conn.execute(
            """
            INSERT INTO traveler_facts (
                slug, topic, governorate_id, name_ar, name_en, text_ar, text_en, checked_at, expires_at, source_urls_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                fact["id"], fact["topic"], fact.get("governorate_id", "nationwide"), fact["name_ar"], fact["name_en"],
                fact["text_ar"], fact["text_en"], fact["checked_at"], fact["expires_at"], json.dumps(fact["source_urls"]),
            ),
        )


def build_offline_sqlite_db(
    db_path: Path | str = DEFAULT_DB_PATH,
    registry_path: Path | str = DEFAULT_REGISTRY_PATH,
) -> Dict[str, Any]:
    """Deterministically build `syria_tourism_offline.sqlite` with FTS5 and R-Tree indices."""
    db_file = Path(db_path)
    reg_file = Path(registry_path)

    if not reg_file.exists():
        raise FileNotFoundError(f"Canonical Syria entity registry not found: {reg_file}")

    registry = json.loads(reg_file.read_text(encoding="utf-8"))

    # Safety check: guarantee zero fabricated phones or live prices in stays_guide & initiatives
    _assert_zero_fake_phones_or_prices(CURATED_STAYS_GUIDE, "stays_guide")
    _assert_zero_fake_phones_or_prices(CURATED_INITIATIVES, "initiatives")

    db_file.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm", "-journal"):
        candidate = Path(str(db_file) + suffix)
        if candidate.exists():
            candidate.unlink()

    conn = sqlite3.connect(str(db_file))
    try:
        conn.execute("PRAGMA page_size = 4096;")
        conn.execute("PRAGMA journal_mode = DELETE;")
        conn.execute("PRAGMA synchronous = FULL;")
        conn.execute("PRAGMA foreign_keys = ON;")

        conn.executescript(
            """
            CREATE TABLE pack_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE governorates (
                id TEXT PRIMARY KEY,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                name_fr TEXT NOT NULL,
                name_tr TEXT NOT NULL,
                aliases_ar TEXT NOT NULL,
                region TEXT NOT NULL,
                dialect_cluster TEXT NOT NULL,
                capital_ar TEXT NOT NULL,
                capital_en TEXT NOT NULL,
                lat REAL NOT NULL,
                lon REAL NOT NULL,
                organic_maps_uri TEXT NOT NULL,
                osm_url TEXT NOT NULL,
                sub_areas_ar TEXT NOT NULL,
                summary_ar TEXT NOT NULL,
                summary_en TEXT NOT NULL
            );

            CREATE TABLE unesco_registry (
                id TEXT PRIMARY KEY,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                governorate_id TEXT NOT NULL,
                city_ar TEXT NOT NULL,
                unesco_status TEXT NOT NULL CHECK (unesco_status IN ('inscribed', 'tentative')),
                unesco_year INTEGER,
                in_danger_since INTEGER,
                highlights_ar TEXT NOT NULL,
                summary_ar TEXT NOT NULL,
                summary_en TEXT NOT NULL
            );

            CREATE TABLE places (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL REFERENCES governorates(id),
                city_ar TEXT NOT NULL,
                category TEXT NOT NULL,
                unesco_status TEXT NOT NULL DEFAULT 'none' CHECK (unesco_status IN ('inscribed', 'tentative', 'none')),
                unesco_year INTEGER,
                unesco_id TEXT,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                name_fr TEXT NOT NULL,
                name_tr TEXT NOT NULL,
                aliases_ar TEXT NOT NULL,
                lat REAL NOT NULL,
                lon REAL NOT NULL,
                organic_maps_uri TEXT NOT NULL,
                osm_url TEXT NOT NULL,
                trust_tier TEXT NOT NULL,
                summary_ar TEXT NOT NULL,
                summary_en TEXT NOT NULL,
                access_notes_ar TEXT NOT NULL DEFAULT ''
            );

            CREATE INDEX idx_places_governorate ON places(governorate_id);
            CREATE INDEX idx_places_category ON places(category);
            CREATE INDEX idx_places_unesco_status ON places(unesco_status);

            CREATE VIRTUAL TABLE places_fts USING fts5(
                slug UNINDEXED,
                governorate_id UNINDEXED,
                name_norm,
                aliases_norm,
                multilang_text,
                summary_norm,
                tokenize='unicode61'
            );

            CREATE VIRTUAL TABLE places_rtree USING rtree(
                id,
                min_lat, max_lat,
                min_lon, max_lon
            );

            CREATE TABLE stays_guide (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                governorate_id TEXT NOT NULL,
                locality_ar TEXT NOT NULL,
                stay_type TEXT NOT NULL,
                power_24h_solar INTEGER NOT NULL CHECK (power_24h_solar IN (0, 1)),
                wifi_verified INTEGER NOT NULL CHECK (wifi_verified IN (0, 1)),
                pay_on_arrival INTEGER NOT NULL CHECK (pay_on_arrival IN (0, 1)),
                car_alley_access TEXT NOT NULL,
                booking_platform TEXT NOT NULL,
                booking_url TEXT NOT NULL,
                trust_tier TEXT NOT NULL,
                notes_ar TEXT NOT NULL
            );

            CREATE INDEX idx_stays_governorate ON stays_guide(governorate_id);
            CREATE INDEX idx_stays_type ON stays_guide(stay_type);

            CREATE TABLE initiatives (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                governorate_id TEXT NOT NULL,
                regions_ar TEXT NOT NULL,
                activity_type TEXT NOT NULL,
                difficulty TEXT NOT NULL,
                season_ar TEXT NOT NULL,
                guide_required INTEGER NOT NULL CHECK (guide_required IN (0, 1)),
                permit_required INTEGER NOT NULL CHECK (permit_required IN (0, 1)),
                trust_tier TEXT NOT NULL,
                reference_url TEXT NOT NULL,
                safety_notes_ar TEXT NOT NULL,
                leave_no_trace_ar TEXT NOT NULL,
                summary_ar TEXT NOT NULL
            );

            CREATE INDEX idx_initiatives_governorate ON initiatives(governorate_id);
            CREATE INDEX idx_initiatives_activity ON initiatives(activity_type);

            CREATE TABLE transit_and_crossings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                category TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                corridor_or_scope_ar TEXT NOT NULL,
                reference_url TEXT NOT NULL,
                offline_capable INTEGER NOT NULL CHECK (offline_capable IN (0, 1)),
                trust_tier TEXT NOT NULL,
                details_ar TEXT NOT NULL,
                details_en TEXT NOT NULL
            );

            CREATE TABLE verified_contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                topic TEXT NOT NULL,
                authority_ar TEXT NOT NULL,
                authority_en TEXT NOT NULL,
                short_code TEXT NOT NULL,
                phone TEXT NOT NULL,
                whatsapp TEXT NOT NULL,
                email TEXT NOT NULL,
                portal_url TEXT NOT NULL,
                trust_tier TEXT NOT NULL,
                instructions_ar TEXT NOT NULL,
                instructions_en TEXT NOT NULL
            );

            CREATE TABLE dishes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                category TEXT NOT NULL,
                vegetarian_friendly INTEGER,
                description_ar TEXT NOT NULL,
                description_en TEXT NOT NULL,
                author_credit TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL,
                source_url TEXT NOT NULL,
                license TEXT NOT NULL,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_dishes_region ON dishes(region_cluster);

            CREATE TABLE official_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_id TEXT UNIQUE NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                category_id TEXT NOT NULL,
                governorate_id TEXT NOT NULL,
                platforms_json TEXT NOT NULL,
                platforms_count INTEGER NOT NULL,
                source TEXT NOT NULL,
                source_url TEXT NOT NULL,
                license TEXT NOT NULL,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_official_cat ON official_accounts(category_id);

            CREATE TABLE city_transit_routes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                route_id TEXT UNIQUE NOT NULL,
                city_id TEXT NOT NULL,
                governorate_id TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                mode TEXT NOT NULL,
                stops_json TEXT NOT NULL,
                stops_count INTEGER NOT NULL,
                fare_syp_note TEXT,
                source TEXT NOT NULL,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_city_transit_city ON city_transit_routes(city_id);

            CREATE TABLE culinary_districts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                lat REAL,
                lon REAL,
                specialties_json TEXT NOT NULL,
                vibe_json TEXT NOT NULL,
                budget_tier_json TEXT NOT NULL,
                family_friendly INTEGER,
                smoke_free_options INTEGER,
                best_time_json TEXT NOT NULL,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                summary_ar TEXT NOT NULL,
                summary_en TEXT NOT NULL,
                local_food_tips_ar TEXT,
                live_directory_url TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_culinary_gov ON culinary_districts(governorate_id);

            CREATE TABLE evening_zones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                lat REAL,
                lon REAL,
                record_subtype TEXT NOT NULL,
                vibe_json TEXT NOT NULL,
                smoke_free_family_section INTEGER,
                family_friendly INTEGER,
                budget_tier_json TEXT NOT NULL,
                time_window TEXT,
                best_time_json TEXT NOT NULL,
                safe_return_transit_note_ar TEXT,
                safe_return_transit_note_en TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                summary_ar TEXT NOT NULL,
                summary_en TEXT NOT NULL,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_evening_gov ON evening_zones(governorate_id);

            CREATE TABLE faith_sites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                lat REAL,
                lon REAL,
                faith_tradition TEXT NOT NULL,
                sub_tradition TEXT,
                unesco_status TEXT,
                conservation_access_status TEXT,
                family_friendly INTEGER,
                accessible INTEGER,
                recommended_dwell_minutes INTEGER,
                etiquette_ar TEXT,
                etiquette_en TEXT,
                dress_code_note TEXT,
                dress_code_note_ar TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                summary_ar TEXT NOT NULL,
                summary_en TEXT NOT NULL,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_faith_gov ON faith_sites(governorate_id);
            CREATE INDEX idx_faith_trad ON faith_sites(faith_tradition);

            CREATE TABLE medical_logistics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                record_type TEXT NOT NULL,
                specialty TEXT,
                governorate_id TEXT NOT NULL,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                typical_stay_days INTEGER,
                disclaimer_required INTEGER NOT NULL DEFAULT 1,
                expires_at TEXT,
                summary_json TEXT NOT NULL,
                verification_status TEXT NOT NULL DEFAULT 'source_verified'
            );

            CREATE INDEX idx_med_gov ON medical_logistics(governorate_id);

            CREATE TABLE stays_v2 (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                lat REAL,
                lon REAL,
                stay_type TEXT NOT NULL,
                budget_tier TEXT,
                power_24h_solar INTEGER,
                hot_water_24h INTEGER,
                pay_on_arrival_cash INTEGER,
                car_alley_access INTEGER,
                family_suitable INTEGER,
                quiet_vs_night TEXT,
                booking_platform TEXT,
                booking_url TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_stays_v2_gov ON stays_v2(governorate_id);

            CREATE TABLE inter_city_corridors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                origin TEXT NOT NULL,
                destination TEXT NOT NULL,
                distance_km REAL,
                drive_min_typical INTEGER,
                pullman_terminal_ar TEXT,
                road_seasonality TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                route_note TEXT,
                expires_at TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE TABLE place_histories (
                place_id TEXT PRIMARY KEY,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                governorate_id TEXT NOT NULL,
                checked_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            );

            CREATE TABLE place_events (
                place_id TEXT NOT NULL REFERENCES place_histories(place_id),
                position INTEGER NOT NULL,
                date TEXT NOT NULL,
                condition TEXT NOT NULL DEFAULT '',
                access TEXT NOT NULL DEFAULT '',
                text_ar TEXT NOT NULL,
                text_en TEXT NOT NULL,
                source_urls_json TEXT NOT NULL,
                PRIMARY KEY (place_id, position)
            );

            CREATE TABLE place_history_records (
                source_table TEXT NOT NULL,
                slug TEXT NOT NULL,
                place_id TEXT NOT NULL REFERENCES place_histories(place_id),
                PRIMARY KEY (source_table, slug)
            );

            CREATE TABLE traveler_facts (
                slug TEXT PRIMARY KEY,
                topic TEXT NOT NULL,
                governorate_id TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                text_ar TEXT NOT NULL,
                text_en TEXT NOT NULL,
                checked_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                source_urls_json TEXT NOT NULL,
                UNIQUE (topic, governorate_id)
            );

            CREATE TABLE corridor_places (
                name TEXT PRIMARY KEY,
                place_id TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                governorate_id TEXT NOT NULL,
                lat REAL NOT NULL,
                lon REAL NOT NULL,
                other_names_json TEXT NOT NULL DEFAULT '[]'
            );

            CREATE TABLE nature_trails (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                lat REAL,
                lon REAL,
                setting TEXT,
                activity_type TEXT,
                distance_km REAL,
                elevation_m REAL,
                difficulty TEXT,
                water_source TEXT,
                cell_signal TEXT,
                guide_required INTEGER,
                season_months_json TEXT,
                safety_advisory TEXT,
                leave_no_trace_ar TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_trails_gov ON nature_trails(governorate_id);

            CREATE TABLE activities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                lat REAL,
                lon REAL,
                category TEXT,
                activity_type TEXT,
                setting TEXT,
                difficulty TEXT,
                distance_km REAL,
                lighting_at_night TEXT,
                safety_advisory TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                summary_ar TEXT,
                summary_en TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_activities_gov ON activities(governorate_id);

            CREATE TABLE cultural_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                lat REAL,
                lon REAL,
                category TEXT,
                sub_genre TEXT,
                seasonal_window TEXT,
                family_friendly INTEGER,
                smoke_free_options INTEGER,
                budget_tier_json TEXT,
                live_schedule_note_ar TEXT,
                live_schedule_note_en TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_events_gov ON cultural_events(governorate_id);

            CREATE TABLE historic_hammams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                lat REAL,
                lon REAL,
                era_founded TEXT,
                unesco_status TEXT,
                conservation_access_status TEXT,
                gender_schedule_note_ar TEXT,
                gender_schedule_note_en TEXT,
                etiquette_ar TEXT,
                etiquette_en TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                summary_ar TEXT,
                summary_en TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_hammams_gov ON historic_hammams(governorate_id);

            CREATE TABLE pullman_terminals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                lat REAL,
                lon REAL,
                terminal_type TEXT,
                corridors_served_json TEXT,
                dialect_aliases_json TEXT,
                operating_window TEXT,
                fare_status TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                notes TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_terminals_gov ON pullman_terminals(governorate_id);

            CREATE TABLE museums (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                lat REAL,
                lon REAL,
                museum_type TEXT,
                conservation_access_status TEXT,
                unesco_status TEXT,
                access_note_ar TEXT,
                access_note_en TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_museums_gov ON museums(governorate_id);

            CREATE TABLE artisan_crafts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                lat REAL,
                lon REAL,
                craft_category TEXT,
                archetype_type TEXT,
                unesco_ich_ref TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_crafts_gov ON artisan_crafts(governorate_id);

            CREATE TABLE souqs_and_khans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                lat REAL,
                lon REAL,
                archetype TEXT,
                era_founded TEXT,
                unesco_status TEXT,
                conservation_access_status TEXT,
                traditional_goods_json TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_souqs_gov ON souqs_and_khans(governorate_id);

            CREATE TABLE archaeological_sites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                lat REAL,
                lon REAL,
                archetype TEXT,
                era_period TEXT,
                unesco_status TEXT,
                conservation_access_status TEXT,
                safety_advisory TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_arch_gov ON archaeological_sites(governorate_id);

            CREATE TABLE governorate_icons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                signature_icon_ar TEXT NOT NULL,
                signature_icon_en TEXT NOT NULL,
                icon_key TEXT,
                motto_tagline_ar TEXT,
                motto_tagline_en TEXT,
                landmark_anchor_id TEXT,
                lat REAL,
                lon REAL,
                palette_hint_hex TEXT,
                unesco_status TEXT,
                disambiguation_note_ar TEXT,
                disambiguation_note_en TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT
            );

            CREATE INDEX idx_gov_icons_gov ON governorate_icons(governorate_id);

            CREATE TABLE editorial_stories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                category TEXT,
                title_ar TEXT NOT NULL,
                title_en TEXT NOT NULL,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                story_ar TEXT,
                story_en TEXT,
                read_time_minutes INTEGER,
                tags_json TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_stories_gov ON editorial_stories(governorate_id);

            CREATE TABLE walking_tours (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                region_cluster TEXT NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL,
                unesco_status TEXT,
                duration_hours REAL,
                distance_km REAL,
                difficulty TEXT,
                safety_advisory_ar TEXT,
                safety_advisory_en TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                stops_json TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_wtours_gov ON walking_tours(governorate_id);

            CREATE TABLE multi_day_itineraries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                title_ar TEXT NOT NULL,
                title_en TEXT NOT NULL,
                duration_days INTEGER,
                pace TEXT,
                theme TEXT,
                region_clusters_json TEXT,
                governorates_json TEXT,
                best_season_months_json TEXT,
                persona_tags_json TEXT,
                budget_tier TEXT,
                days_json TEXT,
                contextual_header_ar TEXT,
                contextual_header_en TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE TABLE social_directory_v4 (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL,
                handle TEXT,
                org_name TEXT,
                org_name_ar TEXT,
                profile_url TEXT,
                evidence_url TEXT,
                governorate_id TEXT,
                region_cluster TEXT,
                trust_tier TEXT,
                verdict TEXT,
                editorial_status TEXT,
                cohort TEXT,
                cohort_secondary TEXT,
                bias_warning_json TEXT,
                review_flags_json TEXT,
                media_policy TEXT
            );

            CREATE INDEX idx_soc4_gov ON social_directory_v4(governorate_id);
            CREATE INDEX idx_soc4_cohort ON social_directory_v4(cohort);

            CREATE TABLE crowd_overlays (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                governorate_id TEXT NOT NULL,
                dialect TEXT,
                place_name_or_archetype TEXT NOT NULL,
                archetype TEXT,
                day_crowd_windows_json TEXT,
                demographic_consensus_json TEXT,
                sentiment_signal TEXT,
                confidence TEXT,
                verification_status TEXT NOT NULL DEFAULT 'needs_field_check'
            );

            CREATE INDEX idx_crowd_gov ON crowd_overlays(governorate_id);
            CREATE INDEX idx_crowd_arch ON crowd_overlays(archetype);

            CREATE TABLE catalog_index (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain_group TEXT NOT NULL,
                source_table TEXT NOT NULL,
                slug TEXT NOT NULL,
                governorate_id TEXT NOT NULL,
                governorate_label TEXT NOT NULL DEFAULT '',
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT '',
                unesco_status TEXT NOT NULL DEFAULT 'none',
                unesco_year INTEGER,
                lat REAL,
                lon REAL,
                summary_ar TEXT NOT NULL DEFAULT '',
                summary_en TEXT NOT NULL DEFAULT '',
                UNIQUE(source_table, slug)
            );

            CREATE INDEX idx_catalog_domain ON catalog_index(domain_group);
            CREATE INDEX idx_catalog_gov ON catalog_index(governorate_id);
            CREATE INDEX idx_catalog_table ON catalog_index(source_table);

            CREATE TABLE syrian_lexicon (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                category TEXT NOT NULL,
                canonical_ar TEXT NOT NULL,
                canonical_en TEXT NOT NULL DEFAULT '',
                target_table TEXT NOT NULL DEFAULT '',
                governorate_id TEXT NOT NULL DEFAULT '',
                region_cluster TEXT NOT NULL DEFAULT '',
                variants_json TEXT NOT NULL DEFAULT '[]',
                intent_hint TEXT NOT NULL DEFAULT '',
                notes_ar TEXT NOT NULL DEFAULT '',
                verification_status TEXT NOT NULL DEFAULT 'source_verified'
            );

            CREATE INDEX idx_lexicon_cat ON syrian_lexicon(category);
            CREATE INDEX idx_lexicon_gov ON syrian_lexicon(governorate_id);

            CREATE TABLE syrian_street_slang (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT UNIQUE NOT NULL,
                category TEXT NOT NULL,
                canonical_ar TEXT NOT NULL,
                literal_gloss_en TEXT NOT NULL DEFAULT '',
                idiomatic_gloss_en TEXT NOT NULL DEFAULT '',
                register TEXT NOT NULL DEFAULT 'safe_tourist',
                generation_cohort TEXT NOT NULL DEFAULT 'all_ages',
                dialect_cluster TEXT NOT NULL DEFAULT 'nationwide',
                governorates_json TEXT NOT NULL DEFAULT '[]',
                example_utterance_ar TEXT NOT NULL DEFAULT '',
                example_utterance_en TEXT NOT NULL DEFAULT '',
                variants_json TEXT NOT NULL DEFAULT '[]',
                verification_status TEXT NOT NULL DEFAULT 'source_verified'
            );

            CREATE INDEX idx_slang_cat ON syrian_street_slang(category);
            CREATE INDEX idx_slang_reg ON syrian_street_slang(register);

            CREATE TABLE evidence_rankings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                list_id TEXT NOT NULL,
                category_derived TEXT NOT NULL DEFAULT '',
                governorate_id TEXT NOT NULL,
                rank INTEGER NOT NULL,
                name_ar TEXT NOT NULL,
                name_en TEXT NOT NULL DEFAULT '',
                neighborhood TEXT NOT NULL DEFAULT '',
                score REAL NOT NULL DEFAULT 0.0,
                rating_bayes REAL,
                n_reviews INTEGER,
                confidence TEXT NOT NULL DEFAULT 'low',
                surface_policy TEXT NOT NULL DEFAULT '',
                open_status TEXT NOT NULL DEFAULT '',
                double_check INTEGER NOT NULL DEFAULT 0,
                shawarma_substyle TEXT NOT NULL DEFAULT ''
            );

            CREATE INDEX idx_rank_gov_cat ON evidence_rankings(governorate_id, category_derived);
            CREATE INDEX idx_rank_list ON evidence_rankings(list_id);

            CREATE VIRTUAL TABLE catalog_fts USING fts5(
                domain_group UNINDEXED,
                source_table UNINDEXED,
                slug UNINDEXED,
                governorate_id UNINDEXED,
                name_norm,
                aliases_norm,
                summary_norm,
                tokenize='unicode61'
            );
            """
        )

        # 1. Insert pack_meta
        meta_rows: List[Tuple[str, str]] = [
            ("pack_id", "syria_pack_v1"),
            ("registry_version", str(registry.get("version", "1.0.0"))),
            ("country_ar", registry["country"]["name_ar"]),
            ("official_country_ar", registry["country"]["official_name_ar"]),
            ("governorate_count", str(registry["country"]["governorate_count"])),
            ("unesco_inscribed_count", str(registry["country"]["unesco_inscribed_count"])),
            ("payment_reality_ar", registry["local_platforms_and_logistics"]["payment_reality_ar"]),
        ]
        conn.executemany("INSERT INTO pack_meta (key, value) VALUES (?, ?);", meta_rows)

        # 2. Insert all 14 governorates
        gov_lookup: Dict[str, Dict[str, Any]] = {}
        for gov in registry["governorates"]:
            gid = gov["id"]
            gmeta = GOVERNORATE_GEO_META[gid]
            lat, lon = float(gmeta["lat"]), float(gmeta["lon"])
            aliases_str = " | ".join(gov.get("aliases_ar", []))
            sub_areas_str = "، ".join(gov.get("sub_areas_ar", []))
            geo_uri = make_organic_maps_uri(lat, lon, f"محافظة {gov['name_ar']}")
            osm_url = make_osm_url(lat, lon, zoom=11)
            gov_record = {
                **gov,
                "lat": lat,
                "lon": lon,
                "name_fr": gmeta["name_fr"],
                "name_tr": gmeta["name_tr"],
                "aliases_str": aliases_str,
                "sub_areas_str": sub_areas_str,
            }
            gov_lookup[gid] = gov_record
            conn.execute(
                """
                INSERT INTO governorates (
                    id, name_ar, name_en, name_fr, name_tr, aliases_ar, region,
                    dialect_cluster, capital_ar, capital_en, lat, lon,
                    organic_maps_uri, osm_url, sub_areas_ar, summary_ar, summary_en
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    gid,
                    gov["name_ar"],
                    gov["name_en"],
                    gmeta["name_fr"],
                    gmeta["name_tr"],
                    aliases_str,
                    gov["region"],
                    gov["dialect_cluster"],
                    gov["capital_ar"],
                    gov["capital_en"],
                    lat,
                    lon,
                    geo_uri,
                    osm_url,
                    sub_areas_str,
                    gov["summary_ar"],
                    gov["summary_en"],
                ),
            )

        # 3. Insert exact 6 inscribed + 11 tentative UNESCO dossiers into unesco_registry
        for u in registry["unesco_inscribed"]:
            conn.execute(
                """
                INSERT INTO unesco_registry (
                    id, name_ar, name_en, governorate_id, city_ar, unesco_status,
                    unesco_year, in_danger_since, highlights_ar, summary_ar, summary_en
                ) VALUES (?, ?, ?, ?, ?, 'inscribed', ?, ?, ?, ?, ?);
                """,
                (
                    u["id"],
                    u["name_ar"],
                    u["name_en"],
                    u["governorate_id"],
                    u["city_ar"],
                    int(u["year"]),
                    int(u.get("in_danger_since", 2013)),
                    " | ".join(u.get("highlights_ar", [])),
                    u["fact_ar"],
                    u["fact_en"],
                ),
            )
        for idx, t in enumerate(registry["unesco_tentative_not_inscribed"], start=1):
            tid = f"tentative_{idx:02d}_{t['governorate_id']}"
            conn.execute(
                """
                INSERT INTO unesco_registry (
                    id, name_ar, name_en, governorate_id, city_ar, unesco_status,
                    unesco_year, in_danger_since, highlights_ar, summary_ar, summary_en
                ) VALUES (?, ?, ?, ?, ?, 'tentative', NULL, NULL, '', ?, ?);
                """,
                (
                    tid,
                    t["name_ar"],
                    t["name_en"],
                    t["governorate_id"],
                    t["city_ar"],
                    t["note_ar"],
                    f"{t['name_en']} ({GOVERNORATE_NAMES[t['governorate_id']][1]}) — UNESCO Tentative List site (not yet officially inscribed).",
                ),
            )

        # 4. Build places = 14 governorate hub POIs + CURATED_PLACES (total 69+ canonical places!)
        all_places: List[Dict[str, Any]] = list(CURATED_PLACES)
        for gid, g in gov_lookup.items():
            all_places.append(
                {
                    "slug": f"gov_hub_{gid}",
                    "governorate_id": gid,
                    "city_ar": g["capital_ar"],
                    "category": "governorate_hub",
                    "unesco_status": "none",
                    "unesco_year": None,
                    "unesco_id": None,
                    "name_ar": f"محافظة {g['name_ar']} ({g['capital_ar']})",
                    "name_en": f"{g['name_en']} Governorate ({g['capital_en']})",
                    "name_fr": f"Gouvernorat de {g['name_fr']}",
                    "name_tr": f"{g['name_tr']} ili",
                    "aliases_ar": f"{g['name_ar']} | {g['aliases_str']} | {g['sub_areas_str']}",
                    "lat": g["lat"],
                    "lon": g["lon"],
                    "summary_ar": f"{g['summary_ar']} أبرز مناطقها: {g['sub_areas_str']}.",
                    "summary_en": g["summary_en"],
                    "access_notes_ar": f"مركز المحافظة: {g['capital_ar']} ({g['region']}).",
                }
            )

        # Merge accepted, unexpired places from data/content/*.yaml (Stage 4: 'Use')
        existing_slugs = {p["slug"] for p in all_places}
        for accepted in load_accepted_content_places():
            if accepted["slug"] not in existing_slugs and accepted["governorate_id"] in gov_lookup:
                all_places.append(accepted)
                existing_slugs.add(accepted["slug"])

        # Merge attributed nationwide places pack (curated_v2 + syrian.zone + Pleiades CC-BY)
        nw_path = REPO_ROOT / "data" / "registry" / "nationwide_places_pack.json"
        if nw_path.exists():
            nw_data = json.loads(nw_path.read_text(encoding="utf-8"))
            english = _english_of_imported_places()
            for np_rec in nw_data.get("places", []):
                slug = np_rec.get("slug", "")
                gid = np_rec.get("governorate_id", "")
                if not slug or slug in existing_slugs or gid not in gov_lookup or np_rec.get("not_offered"):
                    continue
                src_label = np_rec.get("source", "open_source")
                name_en, summary_en = english.get(slug) or (np_rec.get("name_en", ""), np_rec.get("summary_en", ""))
                all_places.append(
                    {
                        "slug": slug,
                        "governorate_id": gid,
                        "city_ar": np_rec.get("city_ar", gid),
                        "category": np_rec.get("category", "landmark"),
                        "unesco_status": np_rec.get("unesco_status", "none"),
                        "unesco_year": None,
                        "unesco_id": np_rec.get("unesco_id"),
                        "name_ar": np_rec.get("name_ar", ""),
                        "name_en": name_en,
                        "name_fr": name_en,
                        "name_tr": name_en,
                        "aliases_ar": f"{src_label}",
                        "lat": float(np_rec["lat"]),
                        "lon": float(np_rec["lon"]),
                        "trust_tier": f"SOURCE_{src_label.upper().replace('.', '_')}",
                        "summary_ar": np_rec.get("summary_ar", ""),
                        "summary_en": summary_en,
                        "access_notes_ar": f"المصدر: {src_label}" + (
                            f" ({np_rec['source_url']})" if np_rec.get("source_url") else ""
                        ),
                    }
                )
                existing_slugs.add(slug)

        # Merge Batch 3 regional places (coastal, southern, eastern, central, aleppine; needs_field_check)
        b3_path = REPO_ROOT / "data" / "registry" / "places_batch03_v3.json"
        if b3_path.exists():
            b3_data = json.loads(b3_path.read_text(encoding="utf-8"))
            for bp in b3_data.get("places", []):
                slug = bp.get("slug", "")
                gid = bp.get("governorate_id", "")
                if not slug or slug in existing_slugs or gid not in gov_lookup:
                    continue
                all_places.append(
                    {
                        "slug": slug,
                        "governorate_id": gid,
                        "city_ar": bp.get("city_ar", gid),
                        "category": bp.get("category", "landmark"),
                        "unesco_status": bp.get("unesco_status", "none"),
                        "unesco_year": None,
                        "unesco_id": bp.get("unesco_id"),
                        "name_ar": bp.get("name_ar", ""),
                        "name_en": bp.get("name_en", ""),
                        "name_fr": bp.get("name_en", ""),
                        "name_tr": bp.get("name_en", ""),
                        "aliases_ar": bp.get("dialect_key", ""),
                        "lat": float(bp["lat"]),
                        "lon": float(bp["lon"]),
                        "trust_tier": "T3_NEEDS_FIELD_CHECK",
                        "summary_ar": bp.get("summary_ar", ""),
                        "summary_en": bp.get("summary_en", ""),
                        "access_notes_ar": f"[needs_field_check] المصدر: {bp.get('source', 'curated_batch03')}",
                    }
                )
                existing_slugs.add(slug)

        # Deduplicate places by normalized (name_ar, governorate_id), keeping earlier higher-trust records
        seen_name_gov: set[tuple[str, str]] = set()
        deduped_places: List[Dict[str, Any]] = []
        for p in all_places:
            key = (normalize_for_fts(p.get("name_ar", ""), expand_dialect=False), p.get("governorate_id", ""))
            if key[0] and key in seen_name_gov:
                continue
            if key[0]:
                seen_name_gov.add(key)
            deduped_places.append(p)
        all_places = deduped_places

        for place in all_places:
            lat = float(place["lat"])
            lon = float(place["lon"])
            geo_uri = make_organic_maps_uri(lat, lon, place["name_ar"])
            osm_url = make_osm_url(lat, lon, zoom=15)
            trust_tier = place.get("trust_tier", "T1_OFFICIAL_VERIFIED")

            cur = conn.execute(
                """
                INSERT INTO places (
                    slug, governorate_id, city_ar, category, unesco_status, unesco_year,
                    unesco_id, name_ar, name_en, name_fr, name_tr, aliases_ar,
                    lat, lon, organic_maps_uri, osm_url, trust_tier,
                    summary_ar, summary_en, access_notes_ar
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    place["slug"],
                    place["governorate_id"],
                    place["city_ar"],
                    place["category"],
                    place["unesco_status"],
                    place["unesco_year"],
                    place["unesco_id"],
                    place["name_ar"],
                    place["name_en"],
                    place["name_fr"],
                    place["name_tr"],
                    place["aliases_ar"],
                    lat,
                    lon,
                    geo_uri,
                    osm_url,
                    trust_tier,
                    place["summary_ar"],
                    place["summary_en"],
                    place.get("access_notes_ar", ""),
                ),
            )
            rowid = int(cur.lastrowid)
            g = gov_lookup[place["governorate_id"]]

            unesco_tags = ""
            if place["unesco_status"] == "inscribed":
                unesco_tags = f"يونسكو التراث العالمي مسجل رسميا unesco world heritage inscribed {place['unesco_year']} patrimoine mondial dünya mirası"
            elif place["unesco_status"] == "tentative":
                unesco_tags = "القائمة المؤقتة لليونسكو غير مسجل رسميا tentative list liste indicative geçici liste"

            name_norm = normalize_for_fts(f"{place['name_ar']} {place['city_ar']}")
            aliases_norm = normalize_for_fts(f"{place['aliases_ar']} {g['name_ar']} {g['aliases_str']}")
            multilang_text = normalize_for_fts(
                f"{place['name_en']} {place['name_fr']} {place['name_tr']} "
                f"{g['name_en']} {g['name_fr']} {g['name_tr']} {place['category']} {unesco_tags}",
                expand_dialect=False,
            )
            summary_norm = normalize_for_fts(
                f"{place['summary_ar']} {place['summary_en']} {place.get('access_notes_ar', '')}"
            )

            conn.execute(
                """
                INSERT INTO places_fts (
                    rowid, slug, governorate_id, name_norm, aliases_norm, multilang_text, summary_norm
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (rowid, place["slug"], place["governorate_id"], name_norm, aliases_norm, multilang_text, summary_norm),
            )
            conn.execute(
                """
                INSERT INTO places_rtree (id, min_lat, max_lat, min_lon, max_lon)
                VALUES (?, ?, ?, ?, ?);
                """,
                (rowid, lat, lat, lon, lon),
            )

        # 5. Insert stays_guide (curated + promoted vetted leads without private phones/prices)
        stays_slugs = set()
        for stay in CURATED_STAYS_GUIDE:
            stays_slugs.add(stay["slug"])
            conn.execute(
                """
                INSERT INTO stays_guide (
                    slug, name_ar, name_en, governorate_id, locality_ar, stay_type,
                    power_24h_solar, wifi_verified, pay_on_arrival, car_alley_access,
                    booking_platform, booking_url, trust_tier, notes_ar
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    stay["slug"],
                    stay["name_ar"],
                    stay["name_en"],
                    stay["governorate_id"],
                    stay["locality_ar"],
                    stay["stay_type"],
                    int(stay["power_24h_solar"]),
                    int(stay["wifi_verified"]),
                    int(stay["pay_on_arrival"]),
                    stay["car_alley_access"],
                    stay["booking_platform"],
                    stay["booking_url"],
                    stay["trust_tier"],
                    stay["notes_ar"],
                ),
            )
        gov_en_to_id = {g["name_en"]: g["id"] for g in registry["governorates"]}
        stays_v2_path = REPO_ROOT / "data" / "registry" / "stays_catalog_v2.json"
        if stays_v2_path.exists():
            for st in json.loads(stays_v2_path.read_text(encoding="utf-8")).get("stays", []):
                slug = st.get("id", "")
                if not slug or slug in stays_slugs:
                    continue
                gid = gov_en_to_id.get(st.get("governorate", ""), "damascus")
                urls = st.get("source_urls") or []
                conn.execute(
                    """
                    INSERT INTO stays_guide (
                        slug, name_ar, name_en, governorate_id, locality_ar, stay_type,
                        power_24h_solar, wifi_verified, pay_on_arrival, car_alley_access,
                        booking_platform, booking_url, trust_tier, notes_ar
                    ) VALUES (?, ?, ?, ?, ?, ?, 0, 0, 1, 'verify_on_site', 'reference_only', ?, 'T3_NEEDS_FIELD_CHECK', ?);
                    """,
                    (
                        slug,
                        st.get("name_ar", ""),
                        st.get("name_en", ""),
                        gid,
                        st.get("approx_area") or st.get("governorate", ""),
                        st.get("category", "heritage_hotel"),
                        urls[0] if urls else "",
                        f"[needs_field_check] {st.get('notes', '')}",
                    ),
                )
                stays_slugs.add(slug)

        # 6. Insert initiatives (curated + promoted heritage/artisan/eco initiatives)
        init_slugs = set()
        for init_rec in CURATED_INITIATIVES:
            init_slugs.add(init_rec["slug"])
            conn.execute(
                """
                INSERT INTO initiatives (
                    slug, name_ar, name_en, governorate_id, regions_ar, activity_type,
                    difficulty, season_ar, guide_required, permit_required, trust_tier,
                    reference_url, safety_notes_ar, leave_no_trace_ar, summary_ar
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    init_rec["slug"],
                    init_rec["name_ar"],
                    init_rec["name_en"],
                    init_rec["governorate_id"],
                    init_rec["regions_ar"],
                    init_rec["activity_type"],
                    init_rec["difficulty"],
                    init_rec["season_ar"],
                    int(init_rec["guide_required"]),
                    int(init_rec["permit_required"]),
                    init_rec["trust_tier"],
                    init_rec["reference_url"],
                    init_rec["safety_notes_ar"],
                    init_rec["leave_no_trace_ar"],
                    init_rec["summary_ar"],
                ),
            )
        inits_v2_path = REPO_ROOT / "data" / "registry" / "initiatives_catalog_v2.json"
        if inits_v2_path.exists():
            for it in json.loads(inits_v2_path.read_text(encoding="utf-8")).get("initiatives", []):
                slug = it.get("id", "")
                if not slug or slug in init_slugs:
                    continue
                gid = gov_en_to_id.get(it.get("governorate", ""), "damascus")
                urls = it.get("source_urls") or []
                conn.execute(
                    """
                    INSERT INTO initiatives (
                        slug, name_ar, name_en, governorate_id, regions_ar, activity_type,
                        difficulty, season_ar, guide_required, permit_required, trust_tier,
                        reference_url, safety_notes_ar, leave_no_trace_ar, summary_ar
                    ) VALUES (?, ?, ?, ?, ?, ?, 'moderate', 'تحقق موسمياً', 0, 0, 'T3_NEEDS_FIELD_CHECK', ?, ?, 'لا تترك أثراً', ?);
                    """,
                    (
                        slug,
                        it.get("name_ar", ""),
                        it.get("name_en", ""),
                        gid,
                        it.get("governorate", ""),
                        it.get("category", "heritage"),
                        urls[0] if urls else "",
                        it.get("notes", ""),
                        it.get("description_short", ""),
                    ),
                )
                init_slugs.add(slug)

        # 7. Insert transit_and_crossings
        for tr in CURATED_TRANSIT_AND_CROSSINGS:
            conn.execute(
                """
                INSERT INTO transit_and_crossings (
                    slug, category, name_ar, name_en, corridor_or_scope_ar,
                    reference_url, offline_capable, trust_tier, details_ar, details_en
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    tr["slug"],
                    tr["category"],
                    tr["name_ar"],
                    tr["name_en"],
                    tr["corridor_or_scope_ar"],
                    tr["reference_url"],
                    int(tr["offline_capable"]),
                    tr["trust_tier"],
                    tr["details_ar"],
                    tr["details_en"],
                ),
            )

        # 8. Insert verified_contacts
        for vc in CURATED_VERIFIED_CONTACTS:
            conn.execute(
                """
                INSERT INTO verified_contacts (
                    slug, topic, authority_ar, authority_en, short_code, phone,
                    whatsapp, email, portal_url, trust_tier, instructions_ar, instructions_en
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    vc["slug"],
                    vc["topic"],
                    vc["authority_ar"],
                    vc["authority_en"],
                    vc["short_code"],
                    vc["phone"],
                    vc["whatsapp"],
                    vc["email"],
                    vc["portal_url"],
                    vc["trust_tier"],
                    vc["instructions_ar"],
                    vc["instructions_en"],
                ),
            )

        # 9. Insert dishes & MIT Wasfatna recipes (syrian.zone / وصفاتنا)
        dishes_path = REPO_ROOT / "data" / "registry" / "syrian_dishes_catalog_v2.json"
        if dishes_path.exists():
            ddata = json.loads(dishes_path.read_text(encoding="utf-8"))
            seen_dish = set()
            for d in ddata.get("dishes", []):
                slug = d.get("id", "")
                if not slug or slug in seen_dish:
                    continue
                urls = d.get("source_urls") or []
                conn.execute(
                    """
                    INSERT INTO dishes (
                        slug, name_ar, name_en, region_cluster, category, vegetarian_friendly,
                        description_ar, description_en, author_credit, source, source_url,
                        license, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?);
                    """,
                    (
                        slug,
                        d.get("name_ar", ""),
                        d.get("name_en", ""),
                        d.get("region_cluster") or "national",
                        d.get("category", "dish"),
                        1 if d.get("vegetarian_friendly") else 0,
                        d.get("brief_description_ar", ""),
                        d.get("brief_description_en", ""),
                        d.get("source", "SAWWAH culinary catalog"),
                        urls[0] if urls else "",
                        d.get("license", "CC-BY-4.0-Curated"),
                        d.get("verification_status", "needs_field_check"),
                    ),
                )
                seen_dish.add(slug)
            for r in ddata.get("wasfatna_recipes", []):
                slug = f"wasfatna_{r.get('slug', '')}"
                if not r.get("slug") or slug in seen_dish:
                    continue
                desc_ar = f"المنطقة: {r.get('region_ar') or 'غير محددة'} · الصعوبة: {r.get('difficulty_ar') or '—'} · الحصص: {r.get('servings') or '—'}"
                conn.execute(
                    """
                    INSERT INTO dishes (
                        slug, name_ar, name_en, region_cluster, category, vegetarian_friendly,
                        description_ar, description_en, author_credit, source, source_url,
                        license, verification_status
                    ) VALUES (?, ?, ?, ?, 'recipe_wasfatna', NULL, ?, '', ?, ?, ?, ?, 'needs_field_check');
                    """,
                    (
                        slug,
                        r.get("title_ar", ""),
                        r.get("title_en") or "",
                        r.get("dialect_key") or "national",
                        desc_ar,
                        str(r.get("author_credit") or ""),
                        "syrian.zone / وصفاتنا (wasfatna)",
                        str(r.get("source_url") or "https://syrian.zone/recipes"),
                        "MIT (github.com/hadealahmad/wasfatna)",
                    ),
                )
                seen_dish.add(slug)

        # 10. Insert SyOfficial verified official directory (syrian.zone/syofficial, MIT)
        syoff_path = REPO_ROOT / "data" / "registry" / "syofficial_directory_v2.json"
        if syoff_path.exists():
            sdata = json.loads(syoff_path.read_text(encoding="utf-8"))
            seen_ent = set()
            for ent in sdata.get("entities", []):
                eid = str(ent.get("id") or "")
                if not eid or eid in seen_ent:
                    continue
                socials = ent.get("socials") or {}
                _off_gov_map = {
                    "rural-damascus": "rif_dimashq",
                    "rural damascus": "rif_dimashq",
                    "deir-ez-zor": "deir_ez_zor",
                    "sweida": "as_suwayda",
                    "hasakah": "al_hasakah",
                }
                raw_ogov = str(ent.get("governorate_id") or "national")
                norm_ogov = _off_gov_map.get(raw_ogov.lower(), raw_ogov)
                conn.execute(
                    """
                    INSERT INTO official_accounts (
                        entity_id, name_ar, name_en, category_id, governorate_id,
                        platforms_json, platforms_count, source, source_url, license,
                        verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'needs_field_check');
                    """,
                    (
                        eid,
                        str(ent.get("name_ar") or ""),
                        str(ent.get("name_en") or ""),
                        str(ent.get("category_id") or ""),
                        norm_ogov,
                        json.dumps(socials, ensure_ascii=False),
                        int(ent.get("platforms_count") or len(socials)),
                        "syrian.zone/syofficial (المساحة السورية)",
                        str(ent.get("source_url") or "https://syrian.zone/syofficial"),
                        "MIT (syrian.zone/syofficial)",
                    ),
                )
                seen_ent.add(eid)

        _gov_to_id = {
            "Damascus": "damascus",
            "Rif Dimashq": "rif_dimashq",
            "Rural Damascus": "rif_dimashq",
            "rural-damascus": "rif_dimashq",
            "rural damascus": "rif_dimashq",
            "Aleppo": "aleppo",
            "Homs": "homs",
            "Hama": "hama",
            "Latakia": "latakia",
            "Tartus": "tartus",
            "Idlib": "idlib",
            "Deir ez-Zor": "deir_ez_zor",
            "deir-ez-zor": "deir_ez_zor",
            "Raqqa": "raqqa",
            "Al-Hasakah": "al_hasakah",
            "Hasakah": "al_hasakah",
            "hasakah": "al_hasakah",
            "Daraa": "daraa",
            "As-Suwayda": "as_suwayda",
            "Sweida": "as_suwayda",
            "sweida": "as_suwayda",
            "Quneitra": "quneitra",
        }

        # 11. Insert city_transit_routes (syrian.zone/transit — 14 cities, 138 routes)
        from search_geo.bus_lines import BusLineNames

        bus_lines = BusLineNames.read(REPO_ROOT)
        ct_path = REPO_ROOT / "data" / "registry" / "syrian_zone_city_transit.json"
        if ct_path.exists():
            tdata = json.loads(ct_path.read_text(encoding="utf-8"))
            seen_rt = set()
            for rt in tdata.get("routes", []):
                rid = str(rt.get("route_id") or "")
                if not rid or rid in seen_rt or bus_lines.is_of_another_city(rt):
                    continue
                name_ar, name_en, stops_json = bus_lines.of(str(rt.get("name_ar") or ""), str(rt.get("name_en") or ""))
                conn.execute(
                    """
                    INSERT INTO city_transit_routes (
                        route_id, city_id, governorate_id, name_ar, name_en, mode, stops_json,
                        stops_count, fare_syp_note, source, verification_status
                    ) VALUES (?, ?, ?, ?, ?, 'microbus', ?, ?, ?, 'syrian.zone', 'needs_field_check');
                    """,
                    (
                        rid,
                        str(rt.get("city_id") or ""),
                        _gov_to_id.get(str(rt.get("governorate_id") or ""), str(rt.get("governorate_id") or "")),
                        name_ar,
                        name_en,
                        stops_json,
                        int(rt.get("stops_count") or 0),
                        None if rt.get("fare_syp_note") is None else str(rt.get("fare_syp_note")),
                    ),
                )
                seen_rt.add(rid)

        # 12. Insert Batch P0 curated YAML packs (culinary_districts, evening_zones, faith_sites)
        import yaml as _yaml

        cd_path = REPO_ROOT / "data" / "content" / "culinary_districts_v1.yaml"
        if cd_path.exists():
            cd_data = _yaml.safe_load(cd_path.read_text(encoding="utf-8")) or {}
            for r in cd_data.get("districts", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO culinary_districts (
                        slug, governorate_id, region_cluster, name_ar, name_en, lat, lon,
                        specialties_json, vibe_json, budget_tier_json, family_friendly,
                        smoke_free_options, best_time_json, contextual_header_ar,
                        contextual_header_en, summary_ar, summary_en, local_food_tips_ar,
                        live_directory_url, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")),
                        gid,
                        str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")),
                        str(r.get("name_en", "")),
                        r.get("lat"),
                        r.get("lon"),
                        json.dumps(r.get("specialties", []), ensure_ascii=False),
                        json.dumps(r.get("vibe", []), ensure_ascii=False),
                        json.dumps(r.get("budget_tier", []), ensure_ascii=False),
                        None if r.get("family_friendly") is None else (1 if r.get("family_friendly") else 0),
                        None if r.get("smoke_free_options") is None else (1 if r.get("smoke_free_options") else 0),
                        json.dumps(r.get("best_time_of_day", []), ensure_ascii=False),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("summary_ar", "")),
                        str(r.get("summary_en", "")),
                        str(r.get("local_food_tips_ar") or ""),
                        str(r.get("live_directory_url") or "https://syrian.zone/mishwar"),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        ez_path = REPO_ROOT / "data" / "content" / "specialty_coffee_and_evening_v1.yaml"
        if ez_path.exists():
            ez_data = _yaml.safe_load(ez_path.read_text(encoding="utf-8")) or {}
            for r in ez_data.get("evening_zones", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO evening_zones (
                        slug, governorate_id, region_cluster, name_ar, name_en, lat, lon,
                        record_subtype, vibe_json, smoke_free_family_section, family_friendly,
                        budget_tier_json, time_window, best_time_json,
                        safe_return_transit_note_ar, safe_return_transit_note_en,
                        contextual_header_ar, contextual_header_en, summary_ar, summary_en,
                        verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")),
                        gid,
                        str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")),
                        str(r.get("name_en", "")),
                        r.get("lat"),
                        r.get("lon"),
                        str(r.get("record_subtype", "evening_zone")),
                        json.dumps(r.get("vibe", []), ensure_ascii=False),
                        None if r.get("smoke_free_family_section") is None else (1 if r.get("smoke_free_family_section") else 0),
                        None if r.get("family_friendly") is None else (1 if r.get("family_friendly") else 0),
                        json.dumps(r.get("budget_tier", []), ensure_ascii=False),
                        str(r.get("time_window") or ""),
                        json.dumps(r.get("best_time_of_day", []), ensure_ascii=False),
                        str(r.get("safe_return_transit_note_ar") or ""),
                        str(r.get("safe_return_transit_note_en") or ""),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("summary_ar", "")),
                        str(r.get("summary_en", "")),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        fs_path = REPO_ROOT / "data" / "content" / "faith_heritage_pluralistic_v1.yaml"
        if fs_path.exists():
            fs_data = _yaml.safe_load(fs_path.read_text(encoding="utf-8")) or {}
            for r in fs_data.get("faith_sites", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO faith_sites (
                        slug, governorate_id, region_cluster, name_ar, name_en, lat, lon,
                        faith_tradition, sub_tradition, unesco_status, conservation_access_status,
                        family_friendly, accessible, recommended_dwell_minutes, etiquette_ar,
                        etiquette_en, dress_code_note, dress_code_note_ar, contextual_header_ar,
                        contextual_header_en, summary_ar, summary_en, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")),
                        gid,
                        str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")),
                        str(r.get("name_en", "")),
                        r.get("lat"),
                        r.get("lon"),
                        str(r.get("faith_tradition", "")),
                        str(r.get("sub_tradition") or ""),
                        str(r.get("unesco_status") or "none"),
                        str(r.get("conservation_access_status") or "needs_field_check"),
                        None if r.get("family_friendly") is None else (1 if r.get("family_friendly") else 0),
                        None if r.get("accessible") is None else (1 if r.get("accessible") else 0),
                        r.get("recommended_dwell_minutes"),
                        str(r.get("etiquette_ar") or ""),
                        str(r.get("etiquette_en") or ""),
                        str(r.get("dress_code_note") or ""),
                        str(r.get("dress_code_note_ar") or ""),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("summary_ar", "")),
                        str(r.get("summary_en", "")),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        # 13. Insert Batch P1 curated YAML packs (medical_logistics, stays_v2, commute & corridors v2)
        med_path = REPO_ROOT / "data" / "content" / "medical_wellness_logistics_v1.yaml"
        if med_path.exists():
            mdata = _yaml.safe_load(med_path.read_text(encoding="utf-8")) or {}
            for r in mdata.get("medical_records", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO medical_logistics (
                        slug, record_type, specialty, governorate_id,
                        contextual_header_ar, contextual_header_en, typical_stay_days,
                        disclaimer_required, expires_at, summary_json, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")),
                        str(r.get("record_type", "medical_logistics_guide")),
                        str(r.get("specialty") or ""),
                        gid,
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        r.get("typical_stay_days"),
                        1 if r.get("disclaimer_required", True) else 0,
                        str(r.get("expires_at") or ""),
                        json.dumps(r, ensure_ascii=False),
                        str(r.get("verification_status", "source_verified")),
                    ),
                )

        sv2_path = REPO_ROOT / "data" / "content" / "stays_expansion_v2.yaml"
        if sv2_path.exists():
            sdata = _yaml.safe_load(sv2_path.read_text(encoding="utf-8")) or {}
            for r in sdata.get("stays", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO stays_v2 (
                        slug, governorate_id, region_cluster, name_ar, name_en, lat, lon,
                        stay_type, budget_tier, power_24h_solar, hot_water_24h,
                        pay_on_arrival_cash, car_alley_access, family_suitable, quiet_vs_night,
                        booking_platform, booking_url, contextual_header_ar, contextual_header_en,
                        verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")),
                        gid,
                        str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")),
                        str(r.get("name_en", "")),
                        r.get("lat"),
                        r.get("lon"),
                        str(r.get("stay_type", "stay")),
                        str(r.get("budget_tier") or ""),
                        None if r.get("power_24h_solar") is None else (1 if r.get("power_24h_solar") else 0),
                        None if r.get("hot_water_24h") is None else (1 if r.get("hot_water_24h") else 0),
                        None if r.get("pay_on_arrival_cash") is None else (1 if r.get("pay_on_arrival_cash") else 0),
                        None if r.get("car_alley_access") is None else (1 if r.get("car_alley_access") else 0),
                        None if r.get("family_suitable") is None else (1 if r.get("family_suitable") else 0),
                        str(r.get("quiet_vs_night") or ""),
                        str(r.get("booking_platform") or ""),
                        str(r.get("booking_url") or ""),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        cc_path = REPO_ROOT / "data" / "content" / "commute_hubs_and_corridors_v2.yaml"
        if cc_path.exists():
            cc_data = _yaml.safe_load(cc_path.read_text(encoding="utf-8")) or {}
            for r in cc_data.get("intra_city_routes", []):
                rid = str(r.get("id") or "")
                if not rid or r.get("source_attribution") == "syrian.zone":
                    continue  # the lines of the other list, which are in the table
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                name_ar = f"{r.get('origin_hub_ar','')} ← {r.get('dest_hub_ar','')}"
                name_en = f"{r.get('origin_hub_en','')} -> {r.get('dest_hub_en','')}"
                stops = r.get("major_stops_ar") or []
                conn.execute(
                    """
                    INSERT OR IGNORE INTO city_transit_routes (
                        route_id, city_id, governorate_id, name_ar, name_en, mode, stops_json,
                        stops_count, fare_syp_note, source, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'syrian.zone/p1', 'needs_field_check');
                    """,
                    (
                        rid,
                        str(r.get("city_en") or gid).lower().replace(" ", "_"),
                        gid,
                        name_ar,
                        name_en,
                        str(r.get("transport_mode") or "microbus"),
                        bus_lines.in_both_languages(stops),
                        len(stops),
                        None,
                    ),
                )
            for r in cc_data.get("corridor_places", []):
                conn.execute(
                    """
                    INSERT INTO corridor_places (
                        name, place_id, name_ar, name_en, governorate_id, lat, lon, other_names_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        r["name"], r["id"], r["name_ar"], r["name_en"], _gov_to_id[r["governorate"]], r["lat"], r["lon"],
                        json.dumps(r.get("other_names", []), ensure_ascii=False),
                    ),
                )
            for c in cc_data.get("inter_city_corridors", []):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO inter_city_corridors (
                        slug, origin, destination, distance_km, drive_min_typical,
                        pullman_terminal_ar, road_seasonality, contextual_header_ar,
                        contextual_header_en, route_note, expires_at, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(c.get("id", "")),
                        str(c.get("origin", "")),
                        str(c.get("destination", "")),
                        c.get("distance_km"),
                        c.get("drive_min_typical"),
                        str(c.get("pullman_terminal_ar") or ""),
                        str(c.get("road_seasonality") or ""),
                        str(c.get("contextual_header_ar") or ""),
                        str(c.get("contextual_header_en") or ""),
                        str(c.get("route_note") or ""),
                        str(c.get("expires_at") or ""),
                        str(c.get("verification_status", "needs_field_check")),
                    ),
                )

        # 14. Insert Batch P2 curated YAML packs (nature_trails, activities, cultural_events)
        trails_path = REPO_ROOT / "data" / "content" / "nature_trails_camping_v2.yaml"
        if trails_path.exists():
            tdata = _yaml.safe_load(trails_path.read_text(encoding="utf-8")) or {}
            for r in tdata.get("trails", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO nature_trails (
                        slug, governorate_id, region_cluster, name_ar, name_en, lat, lon,
                        setting, activity_type, distance_km, elevation_m, difficulty,
                        water_source, cell_signal, guide_required, season_months_json,
                        safety_advisory, leave_no_trace_ar, contextual_header_ar,
                        contextual_header_en, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")),
                        gid,
                        str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")),
                        str(r.get("name_en", "")),
                        r.get("lat"),
                        r.get("lon"),
                        str(r.get("setting") or ""),
                        str(r.get("activity_type") or ""),
                        r.get("distance_km"),
                        r.get("elevation_m"),
                        str(r.get("difficulty") or ""),
                        str(r.get("water_source") or ""),
                        str(r.get("cell_signal") or ""),
                        1 if r.get("guide_required") else 0,
                        json.dumps(r.get("season_months", []), ensure_ascii=False),
                        str(r.get("safety_uxo_border_advisory") or ""),
                        str(r.get("leave_no_trace_ar") or ""),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        act_path = REPO_ROOT / "data" / "content" / "activities_sports_running_night_nature_v1.yaml"
        if act_path.exists():
            adata = _yaml.safe_load(act_path.read_text(encoding="utf-8")) or {}
            for r in adata.get("activities", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO activities (
                        slug, governorate_id, region_cluster, name_ar, name_en, lat, lon,
                        category, activity_type, setting, difficulty, distance_km,
                        lighting_at_night, safety_advisory, contextual_header_ar,
                        contextual_header_en, summary_ar, summary_en, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")),
                        gid,
                        str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")),
                        str(r.get("name_en", "")),
                        r.get("lat"),
                        r.get("lon"),
                        str(r.get("category") or ""),
                        str(r.get("activity_type") or ""),
                        str(r.get("setting") or ""),
                        str(r.get("difficulty") or ""),
                        r.get("distance_km"),
                        str(r.get("lighting_at_night") or ""),
                        str(r.get("safety_uxo_border_advisory") or ""),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("summary_ar") or ""),
                        str(r.get("summary_en") or ""),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        ev_path = REPO_ROOT / "data" / "content" / "music_and_cultural_events_v1.yaml"
        if ev_path.exists():
            edata = _yaml.safe_load(ev_path.read_text(encoding="utf-8")) or {}
            for r in edata.get("cultural_events", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO cultural_events (
                        slug, governorate_id, region_cluster, name_ar, name_en, lat, lon,
                        category, sub_genre, seasonal_window, family_friendly,
                        smoke_free_options, budget_tier_json, live_schedule_note_ar,
                        live_schedule_note_en, contextual_header_ar, contextual_header_en,
                        verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")),
                        gid,
                        str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")),
                        str(r.get("name_en", "")),
                        r.get("lat"),
                        r.get("lon"),
                        str(r.get("category") or ""),
                        str(r.get("sub_genre") or ""),
                        str(r.get("seasonal_window") or ""),
                        None if r.get("family_friendly") is None else (1 if r.get("family_friendly") else 0),
                        None if r.get("smoke_free_options") is None else (1 if r.get("smoke_free_options") else 0),
                        json.dumps(r.get("budget_tier", []), ensure_ascii=False),
                        str(r.get("live_schedule_note_ar") or ""),
                        str(r.get("live_schedule_note_en") or ""),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        # 15. Insert Batch P3 (Folders 31-40) & Batch P4 (Folder 43) packs
        ham_path = REPO_ROOT / "data" / "content" / "historic_hammams_v1.yaml"
        if ham_path.exists():
            hdata = _yaml.safe_load(ham_path.read_text(encoding="utf-8")) or {}
            for r in hdata.get("historic_hammams", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO historic_hammams (
                        slug, governorate_id, region_cluster, name_ar, name_en, lat, lon,
                        era_founded, unesco_status, conservation_access_status,
                        gender_schedule_note_ar, gender_schedule_note_en, etiquette_ar,
                        etiquette_en, contextual_header_ar, contextual_header_en,
                        summary_ar, summary_en, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")), gid, str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")), str(r.get("name_en", "")),
                        r.get("lat"), r.get("lon"), str(r.get("era_founded") or ""),
                        str(r.get("unesco_status") or "none"),
                        str(r.get("conservation_access_status") or ""),
                        str(r.get("gender_schedule_note_ar") or ""),
                        str(r.get("gender_schedule_note_en") or ""),
                        str(r.get("etiquette_ar") or ""), str(r.get("etiquette_en") or ""),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("summary_ar") or ""), str(r.get("summary_en") or ""),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        pt_path = REPO_ROOT / "data" / "content" / "pullman_terminals_and_garages_v1.yaml"
        if pt_path.exists():
            ptdata = _yaml.safe_load(pt_path.read_text(encoding="utf-8")) or {}
            for r in ptdata.get("terminals", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO pullman_terminals (
                        slug, governorate_id, region_cluster, name_ar, name_en, lat, lon,
                        terminal_type, corridors_served_json, dialect_aliases_json,
                        operating_window, fare_status, contextual_header_ar,
                        contextual_header_en, notes, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")), gid, str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")), str(r.get("name_en", "")),
                        r.get("lat"), r.get("lon"), str(r.get("terminal_type") or ""),
                        json.dumps(r.get("corridors_served", []), ensure_ascii=False),
                        json.dumps(r.get("dialect_aliases", []), ensure_ascii=False),
                        str(r.get("operating_window") or ""),
                        str(r.get("fare_status") or ""),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("notes") or ""),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        mus_path = REPO_ROOT / "data" / "content" / "museums_archetype_parity_v1.yaml"
        if mus_path.exists():
            msdata = _yaml.safe_load(mus_path.read_text(encoding="utf-8")) or {}
            for r in msdata.get("museums", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO museums (
                        slug, governorate_id, region_cluster, name_ar, name_en, lat, lon,
                        museum_type, conservation_access_status, unesco_status,
                        access_note_ar, access_note_en, contextual_header_ar,
                        contextual_header_en, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")), gid, str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")), str(r.get("name_en", "")),
                        r.get("lat"), r.get("lon"), str(r.get("museum_type") or ""),
                        str(r.get("conservation_access_status") or ""),
                        str(r.get("unesco_status") or "none"),
                        str(r.get("access_note_ar") or ""), str(r.get("access_note_en") or ""),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        crf_path = REPO_ROOT / "data" / "content" / "artisan_crafts_parity_v1.yaml"
        if crf_path.exists():
            crdata = _yaml.safe_load(crf_path.read_text(encoding="utf-8")) or {}
            for r in crdata.get("artisan_crafts", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO artisan_crafts (
                        slug, governorate_id, region_cluster, name_ar, name_en, lat, lon,
                        craft_category, archetype_type, unesco_ich_ref,
                        contextual_header_ar, contextual_header_en, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")), gid, str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")), str(r.get("name_en", "")),
                        r.get("lat"), r.get("lon"), str(r.get("craft_category") or ""),
                        str(r.get("archetype_type") or ""),
                        str(r.get("unesco_ich_ref") or "none"),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        crd_path = REPO_ROOT / "data" / "content" / "coastal_and_regional_dishes_v1.yaml"
        if crd_path.exists():
            cddata = _yaml.safe_load(crd_path.read_text(encoding="utf-8")) or {}
            for r in cddata.get("dishes", []):
                slug = str(r.get("id", ""))
                if not slug:
                    continue
                dtags = r.get("dietary_tags") or []
                veg = 1 if ("vegetarian" in dtags or "vegan" in dtags) else 0
                urls = r.get("source_urls") or []
                ing_ar = "، ".join(r.get("key_ingredients_ar") or [])
                desc_ar = f"{r.get('serving_context_ar') or ''} — المكونات: {ing_ar}".strip(" —")
                desc_en = str(r.get("serving_context_en") or r.get("contextual_header_en") or "")
                conn.execute(
                    """
                    INSERT OR IGNORE INTO dishes (
                        slug, name_ar, name_en, region_cluster, category, vegetarian_friendly,
                        description_ar, description_en, author_credit, source, source_url,
                        license, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?, 'CC-BY-4.0-Curated', ?);
                    """,
                    (
                        slug, str(r.get("name_ar", "")), str(r.get("name_en", "")),
                        str(r.get("region_cluster") or "national"),
                        str(r.get("dish_category") or "dish"),
                        veg, desc_ar, desc_en,
                        str(r.get("source_attribution") or "SAWWAH Batch P3"),
                        str(urls[0]) if urls else "",
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        sgp_path = REPO_ROOT / "data" / "content" / "stays_gap_parity_v1.yaml"
        if sgp_path.exists():
            spdata = _yaml.safe_load(sgp_path.read_text(encoding="utf-8")) or {}
            for r in spdata.get("stays", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO stays_v2 (
                        slug, governorate_id, region_cluster, name_ar, name_en, lat, lon,
                        stay_type, budget_tier, power_24h_solar, hot_water_24h,
                        pay_on_arrival_cash, car_alley_access, family_suitable, quiet_vs_night,
                        booking_platform, booking_url, contextual_header_ar, contextual_header_en,
                        verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")), gid, str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")), str(r.get("name_en", "")),
                        r.get("lat"), r.get("lon"), str(r.get("stay_type", "stay")),
                        str(r.get("budget_tier") or ""),
                        None if r.get("power_24h_solar") is None else (1 if r.get("power_24h_solar") else 0),
                        None if r.get("hot_water_24h") is None else (1 if r.get("hot_water_24h") else 0),
                        None if r.get("pay_on_arrival_cash") is None else (1 if r.get("pay_on_arrival_cash") else 0),
                        None if r.get("car_alley_access") is None else (1 if r.get("car_alley_access") else 0),
                        None if r.get("family_suitable") is None else (1 if r.get("family_suitable") else 0),
                        str(r.get("quiet_vs_night") or ""),
                        str(r.get("booking_platform") or ""),
                        str(r.get("booking_url") or ""),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        sk_path = REPO_ROOT / "data" / "content" / "souqs_and_khans_v1.yaml"
        if sk_path.exists():
            skdata = _yaml.safe_load(sk_path.read_text(encoding="utf-8")) or {}
            for r in skdata.get("souqs_and_khans", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO souqs_and_khans (
                        slug, governorate_id, region_cluster, name_ar, name_en, lat, lon,
                        archetype, era_founded, unesco_status, conservation_access_status,
                        traditional_goods_json, contextual_header_ar, contextual_header_en,
                        verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")), gid, str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")), str(r.get("name_en", "")),
                        r.get("lat"), r.get("lon"), str(r.get("archetype") or ""),
                        str(r.get("era_founded") or ""),
                        str(r.get("unesco_status") or "none"),
                        str(r.get("conservation_access_status") or ""),
                        json.dumps(r.get("traditional_goods", []), ensure_ascii=False),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        arch_path = REPO_ROOT / "data" / "content" / "citadels_castles_tells_v1.yaml"
        if arch_path.exists():
            ardata = _yaml.safe_load(arch_path.read_text(encoding="utf-8")) or {}
            for r in ardata.get("archaeological_sites", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO archaeological_sites (
                        slug, governorate_id, region_cluster, name_ar, name_en, lat, lon,
                        archetype, era_period, unesco_status, conservation_access_status,
                        safety_advisory, contextual_header_ar, contextual_header_en,
                        verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")), gid, str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")), str(r.get("name_en", "")),
                        r.get("lat"), r.get("lon"), str(r.get("archetype") or ""),
                        str(r.get("era_period") or ""),
                        str(r.get("unesco_status") or "none"),
                        str(r.get("conservation_access_status") or ""),
                        str(r.get("safety_uxo_border_advisory") or ""),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        gi_path = REPO_ROOT / "data" / "content" / "governorate_signature_icons_v1.yaml"
        if gi_path.exists():
            gidata = _yaml.safe_load(gi_path.read_text(encoding="utf-8")) or {}
            for r in gidata.get("governorate_icons", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO governorate_icons (
                        slug, governorate_id, region_cluster, signature_icon_ar,
                        signature_icon_en, icon_key, motto_tagline_ar, motto_tagline_en,
                        landmark_anchor_id, lat, lon, palette_hint_hex, unesco_status,
                        disambiguation_note_ar, disambiguation_note_en,
                        contextual_header_ar, contextual_header_en
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")), gid, str(r.get("region_cluster", "")),
                        str(r.get("signature_icon_ar", "")),
                        str(r.get("signature_icon_en", "")),
                        str(r.get("icon_key") or ""),
                        str(r.get("motto_tagline_ar") or ""),
                        str(r.get("motto_tagline_en") or ""),
                        str(r.get("landmark_anchor_id") or ""),
                        r.get("lat"), r.get("lon"),
                        str(r.get("palette_hint_hex") or ""),
                        str(r.get("unesco_status") or "none"),
                        str(r.get("disambiguation_note_ar") or ""),
                        str(r.get("disambiguation_note_en") or ""),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                    ),
                )

        es_path = REPO_ROOT / "data" / "content" / "editorial_stories_v1.yaml"
        if es_path.exists():
            esdata = _yaml.safe_load(es_path.read_text(encoding="utf-8")) or {}
            for r in esdata.get("editorial_stories", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO editorial_stories (
                        slug, governorate_id, region_cluster, category, title_ar, title_en,
                        contextual_header_ar, contextual_header_en, story_ar, story_en,
                        read_time_minutes, tags_json, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")), gid, str(r.get("region_cluster", "")),
                        str(r.get("category") or ""), str(r.get("title_ar", "")),
                        str(r.get("title_en", "")),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("story_ar") or ""), str(r.get("story_en") or ""),
                        r.get("read_time_minutes"),
                        json.dumps(r.get("tags", []), ensure_ascii=False),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        wt_path = REPO_ROOT / "data" / "content" / "walking_tours_parity_v1.yaml"
        if wt_path.exists():
            wtdata = _yaml.safe_load(wt_path.read_text(encoding="utf-8")) or {}
            for r in wtdata.get("walking_tours", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO walking_tours (
                        slug, governorate_id, region_cluster, name_ar, name_en,
                        unesco_status, duration_hours, distance_km, difficulty,
                        safety_advisory_ar, safety_advisory_en, contextual_header_ar,
                        contextual_header_en, stops_json, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")), gid, str(r.get("region_cluster", "")),
                        str(r.get("name_ar", "")), str(r.get("name_en", "")),
                        str(r.get("unesco_status") or "none"),
                        r.get("duration_hours"), r.get("distance_km"),
                        str(r.get("difficulty") or ""),
                        str(r.get("safety_advisory_ar") or ""),
                        str(r.get("safety_advisory_en") or ""),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        json.dumps(r.get("stops", []), ensure_ascii=False),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        itn_path = REPO_ROOT / "data" / "content" / "multi_day_itineraries_v1.yaml"
        if itn_path.exists():
            itndata = _yaml.safe_load(itn_path.read_text(encoding="utf-8")) or {}
            places_of = _yaml.safe_load((itn_path.parent / "plan_days_v1.yaml").read_text(encoding="utf-8"))["plan_days"]
            for r in itndata.get("itineraries", []):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO multi_day_itineraries (
                        slug, title_ar, title_en, duration_days, pace, theme,
                        region_clusters_json, governorates_json, best_season_months_json,
                        persona_tags_json, budget_tier, days_json, contextual_header_ar,
                        contextual_header_en, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")), str(r.get("title_ar", "")),
                        str(r.get("title_en", "")), r.get("duration_days"),
                        str(r.get("pace") or ""), str(r.get("theme") or ""),
                        json.dumps(r.get("region_clusters", []), ensure_ascii=False),
                        json.dumps(r.get("governorates", []), ensure_ascii=False),
                        json.dumps(r.get("best_season_months", []), ensure_ascii=False),
                        json.dumps(r.get("persona_tags", []), ensure_ascii=False),
                        str(r.get("budget_tier") or ""),
                        json.dumps([{**day, "places": places_of.get(r["id"], {}).get(day["day_number"], {})} for day in r.get("days", [])], ensure_ascii=False),
                        str(r.get("contextual_header_ar") or ""),
                        str(r.get("contextual_header_en") or ""),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        soc4_path = REPO_ROOT / "data" / "registry" / "social_directory_v4_normalized.json"
        if soc4_path.exists():
            s4data = json.loads(soc4_path.read_text(encoding="utf-8"))
            for r in s4data.get("records", []):
                raw_g = str(r.get("governorate") or "")
                gid = _gov_to_id.get(raw_g, raw_g.lower() if raw_g else "")
                conn.execute(
                    """
                    INSERT INTO social_directory_v4 (
                        platform, handle, org_name, org_name_ar, profile_url, evidence_url,
                        governorate_id, region_cluster, trust_tier, verdict, editorial_status,
                        cohort, cohort_secondary, bias_warning_json, review_flags_json, media_policy
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("platform") or ""), r.get("handle"),
                        r.get("org_name"), r.get("org_name_ar"),
                        r.get("profile_url"), r.get("evidence_url"),
                        gid, str(r.get("region_cluster") or ""),
                        str(r.get("trust_tier") or ""), str(r.get("verdict") or ""),
                        str(r.get("editorial_status") or ""),
                        str(r.get("cohort") or ""), str(r.get("cohort_secondary") or ""),
                        json.dumps(r.get("bias_warning") or [], ensure_ascii=False),
                        json.dumps(r.get("review_flags") or [], ensure_ascii=False),
                        str(r.get("media_policy") or "link_only_no_rehost"),
                    ),
                )

        crowd_path = REPO_ROOT / "data" / "registry" / "crowd_sentiment_overlays_v1_normalized.json"
        if crowd_path.exists():
            cwdata = json.loads(crowd_path.read_text(encoding="utf-8"))
            for r in cwdata.get("records", []):
                gid = _gov_to_id.get(str(r.get("governorate", "")), str(r.get("governorate", "")).lower())
                conn.execute(
                    """
                    INSERT OR IGNORE INTO crowd_overlays (
                        slug, governorate_id, dialect, place_name_or_archetype, archetype,
                        day_crowd_windows_json, demographic_consensus_json,
                        sentiment_signal, confidence, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(r.get("id", "")), gid, str(r.get("dialect") or ""),
                        str(r.get("place_name_or_archetype") or ""),
                        str(r.get("archetype") or ""),
                        json.dumps(r.get("day_crowd_windows") or [], ensure_ascii=False),
                        json.dumps(r.get("demographic_consensus") or [], ensure_ascii=False),
                        str(r.get("sentiment_signal") or ""),
                        str(r.get("confidence") or ""),
                        str(r.get("verification_status", "needs_field_check")),
                    ),
                )

        # 15b. Insert Batch P5 Syrian Lexicon & Dialect Aliases (964 entries, 6,529 variants)
        lex_path = REPO_ROOT / "data" / "registry" / "syrian_lexicon_and_aliases_v1.yaml"
        if lex_path.exists():
            lex_data = _yaml.safe_load(lex_path.read_text(encoding="utf-8")) or {}
            for e in lex_data.get("entries", []):
                raw_g = str(e.get("governorate") or "National")
                gid = "nationwide" if raw_g.lower() in ("national", "nationwide", "") else _gov_to_id.get(raw_g, raw_g.lower())
                all_vars = (
                    list(e.get("dialect_variants_ar") or [])
                    + list(e.get("stt_variants_ar") or [])
                    + list(e.get("arabizi_variants") or [])
                    + list(e.get("en_fr_tr_variants") or [])
                )
                conn.execute(
                    """
                    INSERT OR IGNORE INTO syrian_lexicon (
                        slug, category, canonical_ar, canonical_en, target_table,
                        governorate_id, region_cluster, variants_json, intent_hint,
                        notes_ar, verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(e.get("id", "")),
                        str(e.get("category", "")),
                        str(e.get("canonical_ar", "")),
                        str(e.get("canonical_en") or ""),
                        str(e.get("target_table") or ""),
                        gid,
                        str(e.get("region_cluster") or ""),
                        json.dumps(all_vars, ensure_ascii=False),
                        str(e.get("intent_hint") or ""),
                        str(e.get("notes_ar") or ""),
                        str(e.get("verification_status") or "source_verified"),
                    ),
                )

        # 15c. Insert Batch P6 Syrian Street Slang & Colloquialisms (542 entries, 3,291 variants)
        slang_path = REPO_ROOT / "data" / "registry" / "syrian_street_slang_v1.yaml"
        if slang_path.exists():
            slang_data = _yaml.safe_load(slang_path.read_text(encoding="utf-8")) or {}
            for e in slang_data.get("entries", []):
                all_vars = (
                    list(e.get("dialect_variants_ar") or [])
                    + list(e.get("arabizi_variants") or [])
                    + list(e.get("stt_error_variants") or [])
                )
                conn.execute(
                    """
                    INSERT OR IGNORE INTO syrian_street_slang (
                        slug, category, canonical_ar, literal_gloss_en, idiomatic_gloss_en,
                        register, generation_cohort, dialect_cluster, governorates_json,
                        example_utterance_ar, example_utterance_en, variants_json,
                        verification_status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        str(e.get("id", "")),
                        str(e.get("category", "")),
                        str(e.get("canonical_ar", "")),
                        str(e.get("literal_gloss_en") or ""),
                        str(e.get("idiomatic_gloss_en") or ""),
                        str(e.get("register") or "safe_tourist"),
                        str(e.get("generation_cohort") or "all_ages"),
                        str(e.get("dialect_cluster") or "nationwide"),
                        json.dumps(e.get("governorates") or [], ensure_ascii=False),
                        str(e.get("example_utterance_ar") or ""),
                        str(e.get("example_utterance_en") or ""),
                        json.dumps(all_vars, ensure_ascii=False),
                        str(e.get("verification_status") or "source_verified"),
                    ),
                )

        # 15d. Insert Rankings V2.3 Evidence-Based Lists (154 lists, 1,158 entries)
        rk_path = REPO_ROOT / "data" / "registry" / "rankings_v2_3_merged.json"
        if rk_path.exists():
            rk_data = json.loads(rk_path.read_text(encoding="utf-8"))
            for lst in rk_data.get("lists", []):
                lid = str(lst.get("list_id") or "")
                cat_d = str(lst.get("category_derived") or "")
                for e in lst.get("entries", []):
                    raw_g = str(e.get("governorate") or "")
                    gid = _gov_to_id.get(raw_g, raw_g.lower().replace("-", "_").replace(" ", "_"))
                    conf_raw = e.get("confidence")
                    conf_level = str(conf_raw.get("level") if isinstance(conf_raw, dict) else (conf_raw or "low"))
                    conn.execute(
                        """
                        INSERT INTO evidence_rankings (
                            list_id, category_derived, governorate_id, rank, name_ar, name_en,
                            neighborhood, score, rating_bayes, n_reviews, confidence,
                            surface_policy, open_status, double_check, shawarma_substyle
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """,
                        (
                            lid,
                            cat_d,
                            gid,
                            int(e.get("rank") or 99),
                            str(e.get("name_ar") or ""),
                            str(e.get("name_en") or ""),
                            str(e.get("neighborhood") or ""),
                            float(e.get("score") or 0.0),
                            e.get("rating_bayes"),
                            e.get("n_reviews"),
                            conf_level,
                            str(e.get("surface_policy") or ""),
                            str(e.get("open_status") or ""),
                            1 if e.get("double_check") else 0,
                            str(e.get("shawarma_substyle") or ""),
                        ),
                    )

        # 16. Build unified cross-table catalog_index + catalog_fts across all 20 curated tables
        #     (strictly excludes held social accounts & unverified medical clinics!)
        conn.row_factory = sqlite3.Row
        _insert_place_histories(conn, REPO_ROOT / "data" / "content" / "place_histories_v1.yaml", _gov_to_id)
        _insert_traveler_facts(conn, REPO_ROOT / "data" / "content" / "traveler_facts_v1.yaml")
        gov_en_map = {gid: g["name_en"] for gid, g in gov_lookup.items()}

        def _index_catalog_row(
            domain_group: str,
            source_table: str,
            slug: str,
            gov_id: str,
            name_ar: str,
            name_en: str = "",
            category: str = "",
            unesco_status: str = "none",
            unesco_year: Optional[int] = None,
            lat: Optional[float] = None,
            lon: Optional[float] = None,
            aliases: str = "",
            summary_ar: str = "",
            summary_en: str = "",
            gov_label: str = "",
        ) -> None:
            if not slug or not (name_ar or name_en):
                return
            gl = gov_label or gov_en_map.get(gov_id, gov_id)
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO catalog_index (
                    domain_group, source_table, slug, governorate_id, governorate_label,
                    name_ar, name_en, category, unesco_status, unesco_year,
                    lat, lon, summary_ar, summary_en
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    domain_group, source_table, slug, gov_id, gl,
                    name_ar, name_en, category, unesco_status or "none", unesco_year,
                    lat, lon, summary_ar, summary_en,
                ),
            )
            if cur.rowcount == 0:
                return
            rid = cur.lastrowid
            conn.execute(
                """
                INSERT INTO catalog_fts (
                    rowid, domain_group, source_table, slug, governorate_id,
                    name_norm, aliases_norm, summary_norm
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    rid,
                    domain_group,
                    source_table,
                    slug,
                    gov_id,
                    normalize_for_fts(f"{name_ar} {name_en}", expand_dialect=True),
                    normalize_for_fts(f"{aliases} {gl} {category}", expand_dialect=True),
                    normalize_for_fts(f"{summary_ar} {summary_en}", expand_dialect=False),
                ),
            )

        # places (keep governorate_hub out of default name boosts? keep tagged cleanly)
        for r in conn.execute("SELECT * FROM places;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "heritage_landmark", "places", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["name_ar"]), str(rd["name_en"]), str(rd["category"]),
                str(rd["unesco_status"]), rd["unesco_year"], rd["lat"], rd["lon"],
                aliases=f"{rd.get('aliases_ar','')} {rd.get('city_ar','')}",
                summary_ar=str(rd.get("summary_ar") or ""), summary_en=str(rd.get("summary_en") or ""),
            )

        # historic_hammams
        for r in conn.execute("SELECT * FROM historic_hammams;").fetchall():
            rd = dict(r)
            st_note = f" [{rd['conservation_access_status']}]" if rd.get("conservation_access_status") else ""
            sc_note = f" — {rd['gender_schedule_note_ar']}" if rd.get("gender_schedule_note_ar") else ""
            _index_catalog_row(
                "heritage_landmark", "historic_hammams", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["name_ar"]), str(rd["name_en"]), "historic_hammam",
                "inscribed" if rd.get("unesco_status") == "inscribed" else "none", None,
                rd["lat"], rd["lon"],
                aliases=f"حمام حمامات السوق hammam bathhouse {rd.get('era_founded','')}",
                summary_ar=f"{rd.get('summary_ar') or rd.get('contextual_header_ar') or ''}{st_note}{sc_note}",
                summary_en=str(rd.get("summary_en") or rd.get("contextual_header_en") or ""),
            )

        # evening_zones (historic cafes like مقهى النوفرة التراثي + specialty coffee + evening spots!)
        for r in conn.execute("SELECT * FROM evening_zones;").fetchall():
            rd = dict(r)
            safe_ar = f" — النقل الآمن: {rd['safe_return_transit_note_ar']}" if rd.get("safe_return_transit_note_ar") else ""
            _index_catalog_row(
                "evening_cafe", "evening_zones", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["name_ar"]), str(rd["name_en"]), str(rd.get("record_subtype") or "evening_zone"),
                "none", None, rd["lat"], rd["lon"],
                aliases=f"قهوة قهوه مقهى كافيه {rd.get('record_subtype','')} {rd.get('region_cluster','')}",
                summary_ar=f"{rd.get('summary_ar') or rd.get('contextual_header_ar') or ''}{safe_ar}",
                summary_en=str(rd.get("summary_en") or rd.get("contextual_header_en") or ""),
            )

        # culinary_districts & dishes
        for r in conn.execute("SELECT * FROM culinary_districts;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "dining_food", "culinary_districts", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["name_ar"]), str(rd["name_en"]), "culinary_district",
                "none", None, rd["lat"], rd["lon"],
                aliases=f"{rd.get('specialties_json','')} {rd.get('region_cluster','')}",
                summary_ar=str(rd.get("summary_ar") or rd.get("contextual_header_ar") or ""),
                summary_en=str(rd.get("summary_en") or rd.get("contextual_header_en") or ""),
            )
        for r in conn.execute("SELECT * FROM dishes;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "dining_food", "dishes", str(rd["slug"]), "",
                str(rd["name_ar"]), str(rd["name_en"]), str(rd.get("category") or "dish"),
                "none", None, None, None,
                aliases=str(rd.get("region_cluster") or ""),
                summary_ar=str(rd.get("description_ar") or ""),
                summary_en=str(rd.get("description_en") or ""),
                gov_label="Syria",
            )

        # faith_sites
        for r in conn.execute("SELECT * FROM faith_sites;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "faith", "faith_sites", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["name_ar"]), str(rd["name_en"]), f"faith_{rd.get('faith_tradition','')}",
                str(rd.get("unesco_status") or "none"), None, rd["lat"], rd["lon"],
                aliases=f"{rd.get('faith_tradition','')} {rd.get('sub_tradition','')}",
                summary_ar=str(rd.get("summary_ar") or rd.get("contextual_header_ar") or ""),
                summary_en=str(rd.get("summary_en") or rd.get("contextual_header_en") or ""),
            )

        # museums, artisan_crafts, souqs_and_khans, archaeological_sites
        for tbl, cat, extra_aliases in (
            ("museums", "museum", "متحف متاحف museum"),
            ("artisan_crafts", "artisan_craft", "حرفة حرف craft artisan"),
            ("souqs_and_khans", "souq_or_khan", "سوق اسواق خان خانات souq khan"),
            ("archaeological_sites", "archaeological_site", "قلعة قلاع حصن تل اثار آثار citadel castle tell"),
        ):
            for r in conn.execute(f"SELECT * FROM {tbl};").fetchall():
                rd = dict(r)
                _index_catalog_row(
                    "heritage_landmark", tbl, str(rd["slug"]), str(rd["governorate_id"]),
                    str(rd["name_ar"]), str(rd["name_en"]), cat,
                    str(rd.get("unesco_status") or "none"), None, rd["lat"], rd["lon"],
                    aliases=extra_aliases,
                    summary_ar=str(rd.get("contextual_header_ar") or rd.get("access_note_ar") or ""),
                    summary_en=str(rd.get("contextual_header_en") or rd.get("access_note_en") or ""),
                )

        # governorate_icons, editorial_stories, walking_tours, multi_day_itineraries
        for r in conn.execute("SELECT * FROM governorate_icons;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "heritage_landmark", "governorate_icons", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["signature_icon_ar"]), str(rd["signature_icon_en"]), "governorate_icon",
                str(rd.get("unesco_status") or "none"), None, rd["lat"], rd["lon"],
                aliases=f"أيقونة معلم signature icon {rd.get('icon_key','')}",
                summary_ar=f"{rd.get('motto_tagline_ar') or ''} {rd.get('disambiguation_note_ar') or ''}".strip(),
                summary_en=f"{rd.get('motto_tagline_en') or ''} {rd.get('disambiguation_note_en') or ''}".strip(),
            )
        for r in conn.execute("SELECT * FROM editorial_stories;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "heritage_landmark", "editorial_stories", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["title_ar"]), str(rd["title_en"]), f"story_{rd.get('category','')}",
                "none", None, None, None,
                aliases=f"قصة حكاية {rd.get('tags_json','')}",
                summary_ar=str(rd.get("contextual_header_ar") or rd.get("story_ar") or "")[:360],
                summary_en=str(rd.get("contextual_header_en") or rd.get("story_en") or "")[:360],
            )
        for r in conn.execute("SELECT * FROM walking_tours;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "heritage_landmark", "walking_tours", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["name_ar"]), str(rd["name_en"]), "walking_tour",
                str(rd.get("unesco_status") or "none"), None, None, None,
                aliases="جولة مشي walking tour",
                summary_ar=str(rd.get("contextual_header_ar") or rd.get("safety_advisory_ar") or ""),
                summary_en=str(rd.get("contextual_header_en") or rd.get("safety_advisory_en") or ""),
            )
        for r in conn.execute("SELECT * FROM multi_day_itineraries;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "itinerary", "multi_day_itineraries", str(rd["slug"]), "nationwide",
                str(rd["title_ar"]), str(rd["title_en"]), "multi_day_itinerary",
                "none", None, None, None,
                aliases=f"برنامج خطة رحلة itinerary {rd.get('theme','')} {rd.get('governorates_json','')}",
                summary_ar=str(rd.get("contextual_header_ar") or ""),
                summary_en=str(rd.get("contextual_header_en") or ""),
                gov_label="Syria",
            )

        # stays_v2 & stays_guide
        for r in conn.execute("SELECT * FROM stays_v2;").fetchall():
            rd = dict(r)
            solar_lbl = "نعم" if rd.get("power_24h_solar") == 1 else "قيد التحقق"
            cash_lbl = "نعم" if rd.get("pay_on_arrival_cash") == 1 else "حسب المنصة"
            _index_catalog_row(
                "stay", "stays_v2", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["name_ar"]), str(rd["name_en"]), str(rd.get("stay_type") or "stay"),
                "none", None, rd["lat"], rd["lon"],
                aliases=f"فندق اوتيل بيت عربي نزل {rd.get('stay_type','')}",
                summary_ar=f"طاقة شمسية: {solar_lbl} | الدفع عند الوصول: {cash_lbl} | {rd.get('contextual_header_ar') or ''}",
                summary_en=str(rd.get("contextual_header_en") or ""),
            )
        for r in conn.execute("SELECT * FROM stays_guide;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "stay", "stays_guide", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["name_ar"]), str(rd["name_en"]), str(rd.get("stay_type") or "stay"),
                "none", None, None, None,
                aliases=f"فندق اوتيل إقامة {rd.get('locality_ar','')}",
                summary_ar=str(rd.get("notes_ar") or ""),
                summary_en=str(rd.get("booking_platform") or ""),
            )

        # nature_trails, activities, initiatives, cultural_events
        for r in conn.execute("SELECT * FROM nature_trails;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "outdoor", "nature_trails", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["name_ar"]), str(rd["name_en"]), str(rd.get("activity_type") or "nature_trail"),
                "none", None, rd["lat"], rd["lon"],
                aliases=f"مسار هايكنغ تخييم طبيعة {rd.get('setting','')} {rd.get('activity_type','')}",
                summary_ar=str(rd.get("contextual_header_ar") or rd.get("safety_advisory") or ""),
                summary_en=str(rd.get("contextual_header_en") or ""),
            )
        for r in conn.execute("SELECT * FROM activities;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "outdoor", "activities", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["name_ar"]), str(rd["name_en"]), str(rd.get("activity_type") or "activity"),
                "none", None, rd["lat"], rd["lon"],
                aliases=f"نشاط رياضة جري تخييم {rd.get('category','')} {rd.get('activity_type','')}",
                summary_ar=str(rd.get("summary_ar") or rd.get("contextual_header_ar") or ""),
                summary_en=str(rd.get("summary_en") or rd.get("contextual_header_en") or ""),
            )
        for r in conn.execute("SELECT * FROM initiatives;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "outdoor", "initiatives", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["name_ar"]), str(rd["name_en"]), str(rd.get("activity_type") or "initiative"),
                "none", None, None, None,
                aliases=f"مبادرة {rd.get('regions_ar','')} {rd.get('activity_type','')}",
                summary_ar=str(rd.get("summary_ar") or ""),
                summary_en="",
            )
        for r in conn.execute("SELECT * FROM cultural_events;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "culture_event", "cultural_events", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["name_ar"]), str(rd["name_en"]), str(rd.get("category") or "cultural_event"),
                "none", None, rd["lat"], rd["lon"],
                aliases=f"موسيقى مسرح مهرجان اوبرا {rd.get('sub_genre','')}",
                summary_ar=str(rd.get("live_schedule_note_ar") or rd.get("contextual_header_ar") or ""),
                summary_en=str(rd.get("live_schedule_note_en") or rd.get("contextual_header_en") or ""),
            )

        # pullman_terminals, city_transit_routes, inter_city_corridors, transit_and_crossings
        for r in conn.execute("SELECT * FROM pullman_terminals;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "transit", "pullman_terminals", str(rd["slug"]), str(rd["governorate_id"]),
                str(rd["name_ar"]), str(rd["name_en"]), str(rd.get("terminal_type") or "pullman_terminal"),
                "none", None, rd["lat"], rd["lon"],
                aliases=f"كراج بولمان محطة {rd.get('dialect_aliases_json','')}",
                summary_ar=str(rd.get("contextual_header_ar") or rd.get("notes") or ""),
                summary_en=str(rd.get("contextual_header_en") or ""),
            )
        for r in conn.execute("SELECT * FROM city_transit_routes WHERE stops_json <> '[]';").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "transit", "city_transit_routes", str(rd["route_id"]), str(rd["governorate_id"]),
                str(rd["name_ar"]), str(rd["name_en"]), "city_transit_route",
                "none", None, None, None,
                aliases=f"سرفيس نقل داخلي باص {rd.get('city_id','')}",
                summary_ar=bus_lines.stops_of(rd, is_en=False),
                summary_en=bus_lines.stops_of(rd, is_en=True),
            )
        for r in conn.execute(
            "SELECT c.*, a.name_ar AS origin_ar, b.name_ar AS destination_ar FROM inter_city_corridors c "
            "JOIN corridor_places a ON a.name = c.origin JOIN corridor_places b ON b.name = c.destination;"
        ).fetchall():
            rd = dict(r)
            _index_catalog_row(
                "transit", "inter_city_corridors", str(rd["slug"]), "nationwide",
                f"{rd['origin_ar']} ↔ {rd['destination_ar']}", f"{rd['origin']} <-> {rd['destination']}",
                "inter_city_corridor", "none", None, None, None,
                aliases=f"بولمان سفر {rd.get('pullman_terminal_ar','')}",
                summary_ar=str(rd.get("contextual_header_ar") or rd.get("route_note") or ""),
                summary_en=str(rd.get("contextual_header_en") or ""),
                gov_label="Syria",
            )
        for r in conn.execute("SELECT * FROM transit_and_crossings;").fetchall():
            rd = dict(r)
            _index_catalog_row(
                "transit", "transit_and_crossings", str(rd["slug"]), "nationwide",
                str(rd["name_ar"]), str(rd["name_en"]), str(rd.get("category") or "transit"),
                "none", None, None, None,
                aliases=str(rd.get("corridor_or_scope_ar") or ""),
                summary_ar=str(rd.get("details_ar") or ""),
                summary_en=str(rd.get("details_en") or ""),
                gov_label="Syria",
            )

        # syrian_lexicon and syrian_street_slang are not indexed here: they explain words, so they are
        # looked up by core/retrieval/lexicon.py and never returned as places.

        # Optimize FTS5 & compact single-file database deterministically
        conn.execute("INSERT INTO places_fts(places_fts) VALUES('optimize');")
        conn.execute("INSERT INTO catalog_fts(catalog_fts) VALUES('optimize');")
        conn.commit()
        conn.execute("VACUUM;")
        conn.commit()

        tables = [
            "governorates",
            "unesco_registry",
            "places",
            "places_fts",
            "places_rtree",
            "stays_guide",
            "initiatives",
            "transit_and_crossings",
            "verified_contacts",
            "dishes",
            "official_accounts",
            "city_transit_routes",
            "culinary_districts",
            "evening_zones",
            "faith_sites",
            "medical_logistics",
            "stays_v2",
            "inter_city_corridors",
            "corridor_places",
            "place_histories",
            "place_events",
            "traveler_facts",
            "nature_trails",
            "activities",
            "cultural_events",
            "historic_hammams",
            "pullman_terminals",
            "museums",
            "artisan_crafts",
            "souqs_and_khans",
            "archaeological_sites",
            "governorate_icons",
            "editorial_stories",
            "walking_tours",
            "multi_day_itineraries",
            "social_directory_v4",
            "crowd_overlays",
            "catalog_index",
            "catalog_fts",
            "syrian_lexicon",
            "syrian_street_slang",
            "evidence_rankings",
        ]
        row_counts = {
            tbl: int(conn.execute(f"SELECT COUNT(*) FROM {tbl};").fetchone()[0])
            for tbl in tables
        }
    finally:
        conn.close()

    return {
        "db_path": str(db_file),
        "size_bytes": db_file.stat().st_size,
        "row_counts": row_counts,
    }


if __name__ == "__main__":
    from search_geo.delta_sync import DEFAULT_PACK_PATH, build_delta_pack

    stats = build_offline_sqlite_db()
    # The compressed copies always hold the database that was just built
    build_delta_pack()
    shutil.copyfile(DEFAULT_PACK_PATH, f"{DEFAULT_DB_PATH}.zst")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
