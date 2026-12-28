"""Offline Hybrid Geo-Spatial & Arabic/Dialect Query Engine + Smart RAG Router.

Provides `SyriaOfflineSearchDB` and `retrieve_rag_sources` over the deterministic
SQLite FTS5 + R-Tree database (`data/offline_pack/syria_tourism_offline.sqlite`).
100% CPU + SQLite (zero GPU / MLX / network calls).
"""

from __future__ import annotations

import math
import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from search_geo.arabic_normalizer import (
    ARABIC_STOPWORDS,
    normalize_arabic,
    normalize_query,
    strip_proclitic_token,
)

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "offline_pack" / "syria_tourism_offline.sqlite"

EARTH_RADIUS_KM = 6371.0088

# Foreign out-of-scope destinations (only block when NO Syrian entity / "Syria" is mentioned)
_FOREIGN_OUT_OF_SCOPE_TERMS: Set[str] = {
    # Arabic
    "باريس", "فرنسا", "لوفر", "ايفل", "اسطنبول", "انقرة", "انطاليا", "طرابزون",
    "تركيا", "بوسفور", "طوكيو", "اليابان", "كيوتو", "روما", "ايطاليا", "ميلانو",
    "الفاتيكان", "دبي", "ابوظبي", "الامارات", "لندن", "بريطانيا", "برلين",
    "المانيا", "مدريد", "برشلونة", "اسبانيا", "امستردام", "بانكوك", "تايلاند",
    "بالي", "اندونيسيا", "نيويورك", "كوالالمبور", "ماليزيا", "اثينا", "اليونان",
    "فيينا", "زوريخ", "مراكش", "المغرب", "تونس", "الرياض", "جدة", "الدوحة",
    # English / French / Turkish
    "paris", "france", "eiffel", "louvre", "istanbul", "antalya", "ankara",
    "turkey", "türkiye", "tokyo", "japan", "kyoto", "rome", "italy", "milan",
    "vatican", "colosseum", "dubai", "abu dhabi", "uae", "london", "berlin",
    "germany", "madrid", "barcelona", "spain", "bangkok", "thailand", "bali",
    "new york", "athens", "greece", "vienna", "marrakech", "morocco",
}

_SYRIA_ANCHOR_TERMS: Set[str] = {
    "سوريا", "السورية", "سوري", "سورية", "بسوريا", "الشام", "دمشق", "حلب",
    "الشهباء", "الشهبا", "حمص", "حماة", "حماه", "اللاذقية", "لاذقية", "طرطوس",
    "ادلب", "درعا", "حوران", "السويداء", "سويداء", "القنيطرة", "دير الزور",
    "الرقة", "الرافقة", "الحسكة", "القامشلي", "بصري", "تدمر", "ارواد", "افاميا",
    "اوغاريت", "ايبلا", "معلولا", "صيدنايا", "بلودان", "الزبداني", "مشقيتا",
    "صلنفة", "كسب", "عمريت", "المرقب", "مصياف", "شهبا", "قنوات", "صلخد",
    "ماري", "دورا اوروبوس", "قلعة الحصن", "صلاح الدين", "نواعير",
    "syria", "syrian", "syrie", "syrien", "syrienne", "suriye",
    "damascus", "damas", "şam", "aleppo", "alep", "halep", "homs", "humus",
    "hama", "latakia", "lattaquié", "lazkiye", "tartus", "tartous", "idlib",
    "daraa", "bosra", "palmyra", "palmyre", "palmira", "arwad", "arouad",
    "maaloula", "ugarit", "ougarit", "ebla", "apamea", "apamée", "krak", "crac",
}

# Landmark head nouns used to verify specific named landmarks against the canonical registry
_AR_LANDMARK_HEADS: Set[str] = {
    "قصر", "قلعة", "قلعه", "شلال", "شلالات", "جزيرة", "جزيره", "متحف", "معبد",
    "جامع", "مسجد", "دير", "كنيسة", "كنيسه", "مغارة", "مغاره", "كهف",
    "بيمارستان", "تكية", "تكيه", "مسرح", "مدرج", "ضريح", "برج",
}

_AR_MODIFIER_BOUNDARIES: Set[str] = {
    "في", "من", "الي", "علي", "عن", "مع", "هل", "ما", "ماذا", "اين", "متي",
    "كيف", "كم", "اي", "شو", "وين", "لوين", "ليش", "قبالة", "قرب", "ضمن",
    "تحت", "فوق", "حول", "بين", "بمدينه", "بمدينة", "بريف", "بمحافظة",
    "محافظة", "مدينة", "تبع", "اللي", "التي", "الذي", "بسوريا", "سوريا",
    "السورية", "وهل", "وما", "ومتي", "وكيف", "وكم", "واين", "ولماذا",
    "المشهور", "المشهورة", "المعروف", "المعروفة", "تقع", "يقع", "موجود",
    "موجودة", "مسجل", "مسجلة", "مدرج", "مدرجة", "تفتح", "يفتح", "ابوابه",
    "ولا", "ام", "او", "هي", "هو", "نفسها", "نفسه", "مثل", "متل", "غير",
    "الفرق", "وليس", "وليست", "مقابل", "بمقابل", "مقارنة", "وبين",
}

_AR_GENERIC_MODIFIERS: Set[str] = {
    "اثري", "الاثري", "اثرية", "الاثرية", "تاريخي", "التاريخي", "تاريخية",
    "التاريخية", "قديم", "القديم", "قديمة", "القديمة", "مشهور", "المشهور",
    "مشهورة", "المشهورة", "كبير", "الكبير", "كبيرة", "الكبيرة", "وطني",
    "الوطني", "سوري", "السوري", "سورية", "السورية", "شعبي", "الشعبية",
    "تراثي", "التراثي", "تراثية", "التراثية", "روماني", "الروماني", "بيزنطي",
    "البيزنطي", "اموي", "الاموي", "عباسي", "العباسي", "ايوبي", "الايوبي",
    "فينيقي", "الفينيقي", "الساحلية", "الساحلي", "الجبلية", "الجبلي",
    "الماهولة", "الوحيدة",
}

_CLOSED_WATERFALL_MODS: Set[str] = {"تل", "شهاب", "زيزون", "اليرموك", "وادي", "العيون", "درعا"}
_CLOSED_ISLAND_MODS: Set[str] = {"ارواد", "طرطوس", "جعبر", "الماهولة", "الوحيدة", "سوريا", "السورية"}

_EN_LANDMARK_HEAD_RE = re.compile(
    r"\b(?:the\s+)?([A-Z][a-zA-Z'\-]+(?:\s+[A-Z][a-zA-Z'\-]+){0,2})\s+"
    r"(Citadel|Castle|Palace|Temple|Museum|Waterfalls?|Island|Mosque|Monastery|Cave|Fortress|Tower)\b"
)
_EN_LANDMARK_OF_RE = re.compile(
    r"\b(Citadel|Castle|Palace|Temple|Museum|Waterfalls?|Island|Mosque|Monastery|Cave|Fortress|Tower)"
    r"\s+of\s+([A-Z][a-zA-Z'\-]+(?:\s+[A-Z][a-zA-Z'\-]+){0,2})\b"
)
_EN_GENERIC_MODIFIERS: Set[str] = {
    "ancient", "historic", "historical", "old", "great", "grand", "roman",
    "byzantine", "umayyad", "abbasid", "ayyubid", "ottoman", "phoenician",
    "national", "popular", "traditional", "syrian", "syria", "famous",
    "unesco", "covered", "basalt", "royal", "walled", "only", "inhabited",
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute exact great-circle distance in kilometers between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * (math.sin(dlambda / 2.0) ** 2)
    )
    return 2.0 * EARTH_RADIUS_KM * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


# Governorate names, governorate rows and known words of the database file opened last. Never changed after it is built.
_LEXICONS: Dict[Tuple[str, int, int], Tuple[Dict[str, str], Dict[str, Dict[str, Any]], Set[str], Set[str]]] = {}


class SyriaOfflineSearchDB:
    """Deterministic offline hybrid search engine over `syria_tourism_offline.sqlite`."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        if not self.db_path.exists():
            raise FileNotFoundError(
                f"Offline SQLite database not found at {self.db_path}. "
                "Run `search_geo/sqlite_builder.py` first."
            )
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._gov_map: Dict[str, str] = {}
        self._gov_rows: Dict[str, Dict[str, Any]] = {}
        self._canonical_ar_tokens: Set[str] = set()
        self._canonical_en_tokens: Set[str] = set()
        # Reading every word of the database takes most of the time of an answer, so it is done once per database file
        stat = self.db_path.stat()
        key = (str(self.db_path.resolve()), stat.st_mtime_ns, stat.st_size)
        lexicons = _LEXICONS.get(key)
        if lexicons is None:
            self._build_in_memory_lexicons()
            lexicons = (self._gov_map, self._gov_rows, self._canonical_ar_tokens, self._canonical_en_tokens)
            _LEXICONS.clear()
            _LEXICONS[key] = lexicons
        self._gov_map, self._gov_rows, self._canonical_ar_tokens, self._canonical_en_tokens = lexicons

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()

    def __enter__(self) -> "SyriaOfflineSearchDB":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _add_ar_vocab(self, text: str) -> None:
        norm = normalize_arabic(text)
        for tok in re.split(r"[^\w\u0621-\u064A\u0660-\u0669\u0671-\u06D3]+", norm):
            if not tok:
                continue
            self._canonical_ar_tokens.add(tok)
            self._canonical_ar_tokens.add(tok.replace("ة", "ه"))
            if tok.startswith("ال") and len(tok) >= 4:
                bare = tok[2:]
                self._canonical_ar_tokens.add(bare)
                self._canonical_ar_tokens.add(bare.replace("ة", "ه"))

    def _add_en_vocab(self, text: str) -> None:
        for tok in re.split(r"[^a-zA-Z0-9]+", text.lower()):
            if tok:
                self._canonical_en_tokens.add(tok)

    def _build_in_memory_lexicons(self) -> None:
        """Cache governorate aliases and canonical Syrian entity tokens for fast validation."""
        for row in self._conn.execute("SELECT * FROM governorates;").fetchall():
            d = dict(row)
            gid = d["id"]
            self._gov_rows[gid] = d
            for alias in (
                gid,
                d["name_ar"],
                d["name_en"],
                d["name_fr"],
                d["name_tr"],
                d["capital_ar"],
                d["capital_en"],
                *d["aliases_ar"].split("|"),
            ):
                key = normalize_arabic(alias.strip())
                if key:
                    self._gov_map[key] = gid
                    self._gov_map[key.replace("ة", "ه")] = gid
                    if key.startswith("ال") and len(key) >= 4:
                        self._gov_map[key[2:]] = gid
            self._add_ar_vocab(f"{d['name_ar']} {d['aliases_ar']} {d['sub_areas_ar']} {d['summary_ar']}")
            self._add_en_vocab(f"{d['name_en']} {d['name_fr']} {d['name_tr']} {d['summary_en']}")

        # Extra helpful governorate nicknames
        extra_gov_aliases = {
            "الشام": "damascus",
            "شام": "damascus",
            "دمشق القديمة": "damascus",
            "ريف الشام": "rif_dimashq",
            "القلمون": "rif_dimashq",
            "الشهباء": "aleppo",
            "الشهبا": "aleppo",
            "حوران": "daraa",
            "جبل العرب": "as_suwayda",
            "الجولان": "quneitra",
            "الرافقة": "raqqa",
            "الجزيرة السورية": "al_hasakah",
            "القامشلي": "al_hasakah",
        }
        for k, gid in extra_gov_aliases.items():
            nk = normalize_arabic(k)
            self._gov_map[nk] = gid

        for row in self._conn.execute("SELECT * FROM places;").fetchall():
            self._add_ar_vocab(
                f"{row['name_ar']} {row['city_ar']} {row['aliases_ar']} {row['summary_ar']}"
            )
            self._add_en_vocab(
                f"{row['name_en']} {row['name_fr']} {row['name_tr']} {row['summary_en']}"
            )

        for row in self._conn.execute("SELECT * FROM unesco_registry;").fetchall():
            self._add_ar_vocab(f"{row['name_ar']} {row['highlights_ar']} {row['summary_ar']}")
            self._add_en_vocab(f"{row['name_en']} {row['summary_en']}")

        # Disambiguation comparators so "بصرى والبصرة" or "قلعة صلاح الدين بالقاهرة" don't look like fake landmarks
        for extra_ar in (
            "القاهرة مصر البتراء الاردن البصرة العراق فخر الدين المعني نجم الكهف الخوابي حارم "
            "المريمية جاورجيوس بحيرا السرايا هيليوس الدم الضوايات اجقباش غزالي زمريا مراد باشا"
        ).split():
            self._add_ar_vocab(extra_ar)
        for extra_en in ("cairo", "egypt", "petra", "jordan", "basra", "iraq", "jupiter", "saladin"):
            self._add_en_vocab(extra_en)

    def resolve_governorate(self, governorate: Optional[str]) -> Optional[str]:
        """Resolve an Arabic, dialectal, English, French, Turkish, or slug governorate name."""
        if not governorate:
            return None
        norm = normalize_arabic(governorate.strip())
        if norm in self._gov_map:
            return self._gov_map[norm]
        stripped = strip_proclitic_token(norm)
        if stripped in self._gov_map:
            return self._gov_map[stripped]
        if stripped.startswith("ال") and stripped[2:] in self._gov_map:
            return self._gov_map[stripped[2:]]
        return None

    def detect_governorates_in_query(self, query: str) -> List[str]:
        """Detect canonical governorate IDs mentioned in a free-text query."""
        norm = normalize_arabic(query)
        # Mask multi-word entities that contain 'الشام' or 'دمشق' so they map to the right governorate
        masked = norm
        found: List[str] = []

        if "بصري الشام" in masked or "بصري" in masked or "bosra" in masked:
            found.append("daraa")
            masked = masked.replace("بصري الشام", " ")

        if "ريف دمشق" in masked or "rif dimashq" in masked:
            if "rif_dimashq" not in found:
                found.append("rif_dimashq")
            masked = masked.replace("ريف دمشق", " ")

        if "دير الزور" in masked or "عدير الزور" in masked or "deir ez-zor" in masked:
            if "deir_ez_zor" not in found:
                found.append("deir_ez_zor")
            masked = masked.replace("عدير الزور", " ").replace("دير الزور", " ")

        if "جبل العرب" in masked:
            if "as_suwayda" not in found:
                found.append("as_suwayda")

        for raw_tok in re.split(r"[^\w\u0621-\u064A\u0660-\u0669\u0671-\u06D3]+", masked):
            if not raw_tok:
                continue
            st = strip_proclitic_token(raw_tok)
            # Guard: 'شهبا' inside As-Suwayda vs 'الشهبا' nickname for Aleppo
            if raw_tok == "شهبا" and ("سويداء" in norm or "فيليب" in norm):
                gid = "as_suwayda"
            else:
                gid = self._gov_map.get(st) or self._gov_map.get(raw_tok)
            if gid and gid not in found:
                found.append(gid)

        return found

    # ------------------------------------------------------------------
    # 1. Hybrid Place Search (FTS5 BM25 + Dialect Expansion + Geo Boost)
    # ------------------------------------------------------------------
    def search_places(
        self,
        query: str,
        governorate: Optional[str] = None,
        unesco_filter: Optional[str] = None,
        limit: int = 5,
    ) -> List[Dict[str, Any]]:
        """Search Syrian landmarks, cities, UNESCO sites, and regional dishes."""
        gov_id = self.resolve_governorate(governorate) if governorate else None
        uf = (unesco_filter or "").strip().lower() or None

        nq = normalize_query(query or "")
        clean_tokens: List[str] = []
        for tok in nq["fts_tokens"]:
            cleaned = re.sub(r"[^\w\u0621-\u064A\u0660-\u0669\u0671-\u06D3]", "", tok)
            if len(cleaned) >= 2 and cleaned not in clean_tokens:
                clean_tokens.append(cleaned)

        # Filter-only fallback when query has no content tokens
        if not clean_tokens:
            sql = """
                SELECT p.*, g.name_ar AS governorate_ar, g.name_en AS governorate_en
                FROM places p
                JOIN governorates g ON g.id = p.governorate_id
                WHERE 1=1
            """
            params: List[Any] = []
            if gov_id:
                sql += " AND p.governorate_id = ?"
                params.append(gov_id)
            if uf in ("inscribed", "tentative"):
                sql += " AND p.unesco_status = ?"
                params.append(uf)
            elif uf in ("any", "unesco"):
                sql += " AND p.unesco_status IN ('inscribed', 'tentative')"
            sql += " ORDER BY CASE p.unesco_status WHEN 'inscribed' THEN 0 WHEN 'tentative' THEN 1 ELSE 2 END, p.id LIMIT ?;"
            params.append(int(limit))
            rows = self._conn.execute(sql, params).fetchall()
            return [{**dict(r), "score": 1.0} for r in rows]

        # Build safe FTS5 query with prefix matching for >=4-char tokens
        fts_clauses: List[str] = []
        for tok in clean_tokens[:18]:
            fts_clauses.append(f'"{tok}"*' if len(tok) >= 4 else f'"{tok}"')
            if "ة" in tok:
                soft = tok.replace("ة", "ه")
                fts_clauses.append(f'"{soft}"*' if len(soft) >= 4 else f'"{soft}"')
        fts_expr = " OR ".join(fts_clauses)

        sql = """
            SELECT
                p.*,
                g.name_ar AS governorate_ar,
                g.name_en AS governorate_en,
                (-bm25(places_fts, 10.0, 7.0, 5.0, 1.5)) AS bm25_score
            FROM places_fts
            JOIN places p ON p.id = places_fts.rowid
            JOIN governorates g ON g.id = p.governorate_id
            WHERE places_fts MATCH ?
        """
        params = [fts_expr]
        if gov_id:
            sql += " AND p.governorate_id = ?"
            params.append(gov_id)
        if uf in ("inscribed", "tentative"):
            sql += " AND p.unesco_status = ?"
            params.append(uf)
        elif uf in ("any", "unesco"):
            sql += " AND p.unesco_status IN ('inscribed', 'tentative')"
        sql += " ORDER BY bm25_score DESC LIMIT 45;"

        candidates = [dict(r) for r in self._conn.execute(sql, params).fetchall()]
        if not candidates:
            return []

        query_govs = self.detect_governorates_in_query(query)
        q_norm = nq["normalized"]
        q_stripped = nq["proclitic_stripped"]
        asks_unesco = any(
            w in q_norm
            for w in ("يونسكو", "unesco", "التراث العالمي", "patrimoine", "dünya mirası", "مؤقتة", "tentative")
        )

        scored: List[Dict[str, Any]] = []
        for cand in candidates:
            score = float(cand["bm25_score"])
            name_ar_n = normalize_arabic(cand["name_ar"])
            name_en_n = cand["name_en"].lower()
            name_fr_n = cand["name_fr"].lower()
            name_tr_n = cand["name_tr"].lower()
            aliases_n = normalize_arabic(cand["aliases_ar"])
            city_n = normalize_arabic(cand["city_ar"])
            header_blob = f"{name_ar_n} {aliases_n} {city_n} {name_en_n} {name_fr_n} {name_tr_n}"

            # 1. Token coverage in primary entity fields
            matched_toks = sum(1 for t in clean_tokens if t in header_blob)
            coverage = matched_toks / max(1, len(clean_tokens))
            score += 14.0 * coverage

            # 2. Exact / phrase match boost
            for q_variant in (q_norm, q_stripped):
                if len(q_variant) >= 3 and (
                    q_variant in name_ar_n
                    or q_variant in name_en_n
                    or q_variant in name_fr_n
                    or q_variant in name_tr_n
                ):
                    score += 24.0
                    break
                if len(q_variant) >= 3 and q_variant in aliases_n:
                    score += 18.0
                    break

            for alias_part in aliases_n.split("|"):
                ap = alias_part.strip()
                if len(ap) >= 4 and (ap in q_norm or ap in q_stripped):
                    score += 16.0
                    break

            # 3. Governorate alignment boost
            if cand["governorate_id"] in query_govs:
                score += 10.0
            elif query_govs and cand["governorate_id"] not in query_govs:
                # Slight demotion if user explicitly specified another governorate
                score -= 3.0

            # 4. UNESCO boost when query asks about UNESCO
            if asks_unesco:
                if cand["unesco_status"] == "inscribed":
                    score += 7.0
                elif cand["unesco_status"] == "tentative":
                    score += 6.0

            # 5. Disambiguation boosts (Saladin mausoleum vs Latakia castle, Umayyad Damascus vs Aleppo)
            if "ضريح" in q_norm and cand["slug"] == "mausoleum_of_saladin_damascus":
                score += 25.0
            if "قلعة صلاح الدين" in q_norm and cand["slug"] == "qalat_salah_el_din_latakia":
                score += 25.0
            if ("ارواد" in q_stripped or "arwad" in q_norm or "arouad" in q_norm) and cand["slug"] == "arwad_island":
                score += 24.0
            if ("بطرش" in q_stripped or "batrash" in q_norm) and cand["slug"] == "batrash_hamawi_cuisine":
                score += 26.0
            if ("بكداش" in q_stripped or "bakdash" in q_norm) and cand["slug"] == "bakdash_booza_hamidiyah":
                score += 26.0
            if ("افاميا" in q_stripped or "apamea" in q_norm or "حلزونية" in q_norm) and cand["slug"] == "apamea_colonnade":
                score += 24.0

            # 6. Prefer specific landmarks/resorts over generic governorate hub summaries unless hub directly requested
            if cand["category"] == "governorate_hub" and "محافظة" not in q_norm:
                score -= 12.0
            if any(k in q_norm for k in ("مصايف", "مصيف", "جبلي", "جبلية")) and cand["slug"] in (
                "mashta_al_helu_safita_kafroun", "slenfeh_mountain_resort", "kassab_furluq_forests", "bloudan_zabadani"
            ):
                score += 22.0
            if any(k in q_norm for k in ("مصايف", "مصيف", "جبلي", "جبلية")) and cand["slug"] == "arwad_island":
                score -= 15.0

            cand["score"] = round(score, 4)
            cand.pop("bm25_score", None)
            scored.append(cand)

        scored.sort(key=lambda x: (-x["score"], x["id"]))
        return scored[: int(limit)]

    # ------------------------------------------------------------------
    # 2. R-Tree Spatial Proximity Search + Exact Haversine + `geo:` URI
    # ------------------------------------------------------------------
    def search_nearby(
        self,
        lat: float,
        lon: float,
        radius_km: float = 25.0,
        category: Optional[str] = None,
        limit: int = 5,
    ) -> List[Dict[str, Any]]:
        """Query `places_rtree` within a bounding box and rank by exact Haversine distance."""
        lat_f = float(lat)
        lon_f = float(lon)
        rad_f = max(0.1, float(radius_km))

        # Bounding box with small buffer for float32 R-Tree coordinate bounds
        dlat = (rad_f / 110.574) + 0.015
        cos_lat = max(0.1, math.cos(math.radians(lat_f)))
        dlon = (rad_f / (111.320 * cos_lat)) + 0.015

        sql = """
            SELECT p.*, g.name_ar AS governorate_ar, g.name_en AS governorate_en
            FROM places_rtree r
            JOIN places p ON p.id = r.id
            JOIN governorates g ON g.id = p.governorate_id
            WHERE r.max_lat >= ? AND r.min_lat <= ?
              AND r.max_lon >= ? AND r.min_lon <= ?
        """
        params: List[Any] = [lat_f - dlat, lat_f + dlat, lon_f - dlon, lon_f + dlon]
        if category:
            sql += " AND p.category LIKE ?"
            params.append(f"%{category.strip()}%")

        rows = self._conn.execute(sql, params).fetchall()
        results: List[Dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            dist = haversine_km(lat_f, lon_f, float(item["lat"]), float(item["lon"]))
            if dist <= rad_f:
                item["distance_km"] = round(dist, 3)
                results.append(item)

        results.sort(
            key=lambda x: (
                x["distance_km"],
                1 if x["category"] == "governorate_hub" else 0,
                x["id"],
            )
        )
        return results[: int(limit)]

    # ------------------------------------------------------------------
    # 3. Stays & Local Booking Platforms Search
    # ------------------------------------------------------------------
    def search_stays(
        self,
        governorate: Optional[str] = None,
        stay_type: Optional[str] = None,
        require_solar_24h: bool = False,
        pay_on_arrival: bool = True,
        limit: int = 5,
    ) -> List[Dict[str, Any]]:
        """Search verified local accommodation platforms & stay profiles (Ahleen, SyriaBooking, etc.)."""
        gov_id = self.resolve_governorate(governorate) if governorate else None

        type_filter: Optional[str] = None
        if stay_type:
            st_norm = normalize_arabic(stay_type)
            if any(k in st_norm for k in ("بيت عربي", "beit", "courtyard", "boutique", "بوتيك")):
                type_filter = "beit_arabi_boutique"
            elif any(k in st_norm for k in ("مزرعة", "مزارع", "farm", "شقق")):
                type_filter = "rural_farm"
            elif any(k in st_norm for k in ("جبلي", "ريفي", "ضيافة", "guesthouse", "mountain", "نزل")):
                type_filter = "mountain_guesthouse"
            elif any(k in st_norm for k in ("فندق", "اوتيل", "hotel", "city")):
                type_filter = "city_hotel"
            else:
                type_filter = stay_type.strip()

        sql = "SELECT * FROM stays_guide WHERE 1=1"
        params: List[Any] = []
        if gov_id:
            sql += " AND governorate_id IN (?, 'nationwide')"
            params.append(gov_id)
        if type_filter:
            sql += " AND stay_type = ?"
            params.append(type_filter)
        if require_solar_24h:
            sql += " AND power_24h_solar = 1"
        if pay_on_arrival:
            sql += " AND pay_on_arrival = 1"

        rows = [dict(r) for r in self._conn.execute(sql, params).fetchall()]
        if gov_id:
            rows.sort(key=lambda r: (0 if r["governorate_id"] == gov_id else 1, r["id"]))
        return rows[: int(limit)]

    # ------------------------------------------------------------------
    # 4. Local Eco-Tourism, Hiking, Camping, Horseback & Artisan Hub
    # ------------------------------------------------------------------
    def find_initiatives(
        self,
        activity_type: Optional[str] = None,
        governorate: Optional[str] = None,
        difficulty: Optional[str] = None,
        limit: int = 5,
    ) -> List[Dict[str, Any]]:
        """Find vetted Syrian hiking, camping, horseback riding, conservation & craft initiatives."""
        gov_id = self.resolve_governorate(governorate) if governorate else None

        act_clauses: List[str] = []
        params: List[Any] = []
        if activity_type:
            an = normalize_arabic(activity_type)
            if any(w in an for w in ("هايكنغ", "مشي", "hiking", "trek")):
                act_clauses = ["hiking", "camping"]
            elif any(w in an for w in ("تخييم", "مخيم", "camp", "نجوم")):
                act_clauses = ["camping", "hiking"]
            elif any(w in an for w in ("خيل", "فروسية", "horse", "equestrian", "اسطبل")):
                act_clauses = ["horseback_riding"]
            elif any(w in an for w in ("حرف", "ورشة", "ورشات", "صابون", "بروكار", "موزاييك", "artisan", "craft", "soap")):
                act_clauses = ["artisan_workshop"]
            elif any(w in an for w in ("بيئية", "محمية", "طيور", "eco", "wildlife", "conservation")):
                act_clauses = ["ecotourism_conservation", "hiking"]
            else:
                act_clauses = [activity_type.strip()]

        sql = "SELECT * FROM initiatives WHERE 1=1"
        if act_clauses:
            placeholders = ", ".join("?" for _ in act_clauses)
            sql += f" AND activity_type IN ({placeholders})"
            params.extend(act_clauses)
        if gov_id:
            sql += " AND governorate_id IN (?, 'nationwide')"
            params.append(gov_id)
        if difficulty:
            sql += " AND difficulty LIKE ?"
            params.append(f"%{difficulty.strip().lower()}%")

        rows = [dict(r) for r in self._conn.execute(sql, params).fetchall()]
        primary_act = act_clauses[0] if act_clauses else None
        rows.sort(
            key=lambda r: (
                0 if (gov_id and r["governorate_id"] == gov_id) else 1,
                0 if (primary_act and r["activity_type"] == primary_act) else 1,
                r["id"],
            )
        )
        return rows[: int(limit)]

    # ------------------------------------------------------------------
    # 5. Verified Official Contacts & Emergencies (T1_OFFICIAL_VERIFIED)
    # ------------------------------------------------------------------
    def get_verified_contacts(self, topic: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieve zero-hallucination T1_OFFICIAL_VERIFIED contact & emergency channels."""
        rows = [
            dict(r)
            for r in self._conn.execute("SELECT * FROM verified_contacts ORDER BY id;").fetchall()
        ]
        if not topic:
            return rows

        tn = normalize_arabic(topic)
        matched_topics: List[str] = []
        if any(w in tn for w in ("لبيك", "labbaik", "011137", "شكوي", "شكاوي", "مطعم", "فاتورة", "فندق", "overcharge", "complaint", "şikayet")):
            matched_topics.extend(["tourism_complaints", "consumer_protection"])
        if any(w in tn for w in ("تموين", "مستهلك", "119", "consumer")):
            matched_topics.append("consumer_protection")
        if any(w in tn for w in ("طوارئ", "emergency", "شرطة", "نجدة", "112", "police")):
            matched_topics.append("police")
        if any(w in tn for w in ("طوارئ", "emergency", "اسعاف", "طبي", "110", "ambulance")):
            matched_topics.append("ambulance")
        if any(w in tn for w in ("طوارئ", "emergency", "اطفاء", "حريق", "113", "fire")):
            matched_topics.append("fire")
        if any(w in tn for w in ("مرور", "طرق", "115", "traffic")):
            matched_topics.append("traffic_highway")

        if matched_topics:
            topic_set = set(matched_topics)
            filtered = [r for r in rows if r["topic"] in topic_set]
            if filtered:
                return filtered

        # Substring fallback on topic column or authority text
        fallback = [
            r
            for r in rows
            if tn in normalize_arabic(f"{r['topic']} {r['authority_ar']} {r['authority_en']} {r['short_code']}")
        ]
        return fallback or rows

    # ------------------------------------------------------------------
    # 6. Transit, Microbuses (سرافيس), Crossings & Offline Maps Ecosystem
    # ------------------------------------------------------------------
    def get_transit_and_ecosystem(self, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieve curated ground-transport, border-crossing, ride-hailing, and offline map tools."""
        rows = [
            dict(r)
            for r in self._conn.execute("SELECT * FROM transit_and_crossings ORDER BY id;").fetchall()
        ]
        if not category:
            return rows

        cn = normalize_arabic(category)
        target_cats: List[str] = []
        if any(w in cn for w in ("سرفيس", "سرافيس", "ميكروباص", "ترانزيت", "microbus", "servis")):
            target_cats.append("urban_microbus")
        if any(w in cn for w in ("حدود", "معبر", "معابر", "منافذ", "border", "crossing")):
            target_cats.append("border_crossings")
        if any(w in cn for w in ("بولمان", "كراج", "سفر", "pullman", "bus", "coach", "حافلات")):
            target_cats.append("intercity_pullman")
        if any(w in cn for w in ("تاكسي", "تكسي", "يلا غو", "yallago", "zakinn", "ride", "taxi")):
            target_cats.append("ride_hailing")
        if any(w in cn for w in ("خريطة", "خرائط", "اوفلاين", "organic", "osmand", "masar", "مسار", "map", "navigation")):
            target_cats.append("offline_navigation")

        if target_cats:
            cat_set = set(target_cats)
            return [r for r in rows if r["category"] in cat_set]

        return [
            r
            for r in rows
            if cn in normalize_arabic(f"{r['category']} {r['name_ar']} {r['name_en']} {r['details_ar']}")
        ]

    # ------------------------------------------------------------------
    # Helpers for Out-of-Scope & Fake-Landmark Registry Detection
    # ------------------------------------------------------------------
    def _is_foreign_out_of_scope(self, user_query: str) -> bool:
        """Return True if the query clearly targets a foreign destination with zero Syrian tie-in."""
        norm = normalize_arabic(user_query)
        tokens = set(re.split(r"[^\w\u0621-\u064A\u0660-\u0669\u0671-\u06D3]+", norm))
        has_foreign = any(term in tokens or (len(term) >= 5 and term in norm) for term in _FOREIGN_OUT_OF_SCOPE_TERMS)
        if not has_foreign:
            return False

        # Check if any Syrian governorate/landmark/country anchor is also mentioned
        if self.detect_governorates_in_query(user_query):
            return False
        for anchor in _SYRIA_ANCHOR_TERMS:
            an = normalize_arabic(anchor)
            if an in tokens or (len(an) >= 4 and re.search(r"(?:^|\W)" + re.escape(an) + r"(?:$|\W)", norm)):
                return False
        return True

    def _detect_unverified_landmark(self, user_query: str) -> Optional[str]:
        """Detect named landmark phrases (e.g. 'قصر الزمرد الفينيقي', 'شلالات قاسيون الزرقاء')
        that do NOT exist in the canonical Syria heritage registry."""
        # 1. Arabic clause-aware head-noun + modifier inspection
        cleaned_ar = re.sub(r"[\u0610-\u061A\u064B-\u065F\u0670\u0640]", "", user_query)
        clauses = re.split(r"[،؛؟?!.,:\-\(\)\[\]«»\"'\n/]+", cleaned_ar)

        for clause in clauses:
            raw_words = [w for w in re.split(r"[^\w\u0621-\u064A\u0660-\u0669\u0671-\u06D3]+", clause) if w]
            norm_words = [normalize_arabic(w) for w in raw_words]

            for i, nw in enumerate(norm_words):
                head = strip_proclitic_token(nw)
                has_definite_head = head.startswith("ال")
                if has_definite_head and head[2:] in _AR_LANDMARK_HEADS:
                    head = head[2:]
                if head not in _AR_LANDMARK_HEADS:
                    continue

                # Skip governorate name "دير الزور" / "عدير الزور"
                if head == "دير" and i + 1 < len(norm_words) and norm_words[i + 1] in ("الزور", "زور"):
                    continue

                # Collect up to 3 modifier tokens immediately following the landmark head noun
                mods_raw: List[str] = []
                mods_norm: List[str] = []
                for j in range(i + 1, min(i + 4, len(norm_words))):
                    cand_norm = norm_words[j]
                    cand_stripped = strip_proclitic_token(cand_norm)
                    # Stop at prepositions, verbs, question words, or conjunctions (و + ال... / و + verb/question)
                    if (
                        cand_norm in _AR_MODIFIER_BOUNDARIES
                        or cand_stripped in _AR_MODIFIER_BOUNDARIES
                        or cand_norm.startswith(("وال", "وب", "وع", "وف", "ول", "وم", "وش", "وا", "وي", "وت"))
                        or (has_definite_head and not cand_norm.startswith("ال"))
                        or (cand_norm != cand_stripped and cand_norm[0] in ("ب", "ع") and cand_stripped in self._gov_map)
                    ):
                        break
                    mods_raw.append(raw_words[j])
                    mods_norm.append(cand_norm)

                if not mods_norm:
                    continue

                candidate_phrase = f"{raw_words[i]} {' '.join(mods_raw)}"

                # Closed-set guard for Syrian waterfalls & islands (e.g. شلالات قاسيون الزرقاء, جزيرة اللؤلؤة)
                if head in ("شلال", "شلالات"):
                    meaningful = [m for m in mods_norm if m not in _AR_GENERIC_MODIFIERS]
                    if meaningful and not any(
                        m in _CLOSED_WATERFALL_MODS or m.lstrip("ال") in _CLOSED_WATERFALL_MODS
                        for m in meaningful
                    ):
                        return candidate_phrase

                if head in ("جزيرة", "جزيره"):
                    meaningful = [m for m in mods_norm if m not in _AR_GENERIC_MODIFIERS]
                    if meaningful and not any(
                        m in _CLOSED_ISLAND_MODS or m.lstrip("ال") in _CLOSED_ISLAND_MODS
                        for m in meaningful
                    ):
                        return candidate_phrase

                # General vocabulary check: any proper modifier completely absent from canonical Syrian registry
                for m in mods_norm:
                    if m in _AR_GENERIC_MODIFIERS or m in ARABIC_STOPWORDS or len(m) < 3:
                        continue
                    m_soft = m.replace("ة", "ه")
                    m_bare = m[2:] if (m.startswith("ال") and len(m) >= 4) else m
                    if (
                        m not in self._canonical_ar_tokens
                        and m_soft not in self._canonical_ar_tokens
                        and m_bare not in self._canonical_ar_tokens
                    ):
                        return candidate_phrase

        # 2. English Title-Cased Landmark Phrase Check (e.g. "Sapphire Citadel of Hama")
        for m_en in _EN_LANDMARK_HEAD_RE.finditer(user_query):
            mod_phrase, head_en = m_en.group(1), m_en.group(2)
            for mw in re.split(r"[^a-zA-Z]+", mod_phrase.lower()):
                if (
                    len(mw) >= 3
                    and mw not in _EN_GENERIC_MODIFIERS
                    and mw not in ARABIC_STOPWORDS
                    and mw not in self._canonical_en_tokens
                ):
                    return f"{mod_phrase} {head_en}"

        for m_of in _EN_LANDMARK_OF_RE.finditer(user_query):
            head_en, mod_phrase = m_of.group(1), m_of.group(2)
            for mw in re.split(r"[^a-zA-Z]+", mod_phrase.lower()):
                if (
                    len(mw) >= 3
                    and mw not in _EN_GENERIC_MODIFIERS
                    and mw not in ARABIC_STOPWORDS
                    and mw not in self._canonical_en_tokens
                ):
                    return f"{head_en} of {mod_phrase}"

        return None

    # ------------------------------------------------------------------
    # 7. Smart Multi-Intent RAG Source Router (`<sources>...</sources>`)
    # ------------------------------------------------------------------
    def retrieve_rag_sources(
        self,
        user_query: str,
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        top_k: int = 4,
    ) -> str:
        """Route `user_query` across places, UNESCO, stays, initiatives, contacts, transit,
        and R-Tree GPS proximity, returning a grounded `<sources>...</sources>` block."""
        q_raw = (user_query or "").strip()
        if not q_raw and (lat is None or lon is None):
            return ""

        # 1. Foreign out-of-scope travel request -> return "" cleanly
        if q_raw and self._is_foreign_out_of_scope(q_raw):
            return ""

        snippets: List[str] = []
        seen_keys: Set[str] = set()

        def add_snippet(key: str, text: str) -> None:
            if key not in seen_keys and len(snippets) < max(1, int(top_k)):
                seen_keys.add(key)
                snippets.append(text.strip())

        # 2. Fake / unverified landmark check -> clean Arabic-only factual alert (no raw English boilerplate)
        if q_raw:
            fake_candidate = self._detect_unverified_landmark(q_raw)
            if fake_candidate:
                add_snippet(
                    f"alert_unverified:{fake_candidate}",
                    (
                        f"تنبيه السجل الموثق: لا يوجد في سجل المعالم السياحية والأثرية والطبيعية في سوريا "
                        f"أي معلم مؤكد باسم «{fake_candidate}». لا تؤكد وجوده ولا تخترع له موقعًا أو تاريخًا أو ساعات عمل، "
                        f"واطلب من المستخدم رابط خريطة أو اسم أقرب بلدة للتحقق."
                    ),
                )
                return self._format_sources_block(snippets)

        q_norm = normalize_arabic(q_raw)
        query_govs = self.detect_governorates_in_query(q_raw) if q_raw else []
        primary_gov = query_govs[0] if query_govs else None

        # 2b. High-precision disambiguation cards (prevents cross-country / cross-citadel confusion)
        if any(k in q_norm for k in ("بتراء", "petra")) and any(k in q_norm for k in ("تدمر", "palmyra")):
            add_snippet(
                "disamb:palmyra_petra",
                "تدمر (Palmyra) مدينة أثرية في البادية السورية بمحافظة حمص (مسجلة رسميًا في اليونسكو عام 1980)، وتختلف تمامًا عن مدينة البتراء التي تقع في جنوب الأردن.",
            )
        if any(k in q_norm for k in ("قلعة حلب", "aleppo citadel")) and any(k in q_norm for k in ("صلاح الدين", "salah el-din", "salah ad-din")):
            add_snippet(
                "disamb:aleppo_saladin",
                "قلعة حلب وقلعة صلاح الدين الأيوبي قلعتان مختلفتان تمامًا: قلعة حلب تقع وسط مدينة حلب القديمة (يونسكو 1986)، بينما تقع قلعة صلاح الدين الأيوبي في منطقة الحفة بريف محافظة اللاذقية الجبلي (يونسكو 2006 ضمن موقع مشترك مع قلعة الحصن بحمص).",
            )
        if any(k in q_norm for k in ("بصرة", "basra", "عراق", "iraq")) and any(k in q_norm for k in ("بصري", "bosra")):
            add_snippet(
                "disamb:bosra_basra",
                "بصرى الشام (Bosra) تقع في جنوب سوريا بمحافظة درعا (سهل حوران، مسجلة رسميًا في اليونسكو عام 1980)، وتختلف تمامًا عن مدينة البصرة في جنوب العراق.",
            )

        # 3. GPS Proximity cards if (lat, lon) provided
        if lat is not None and lon is not None:
            nearby = self.search_nearby(lat=lat, lon=lon, radius_km=25.0, limit=min(2, top_k))
            for nb in nearby:
                add_snippet(
                    f"place:{nb['slug']}",
                    (
                        f"{nb['name_ar']} ({nb['name_en']}) — {nb['city_ar']}، محافظة {nb['governorate_ar']} "
                        f"[المسافة: {nb['distance_km']} كم | خريطة أوفلاين: {nb['organic_maps_uri']}] | {nb['summary_ar']}"
                    ),
                )

        # 4. Private phone / live price abstention guard when user asks for private venue phone or today's price
        asks_private_live = any(
            kw in q_norm
            for kw in (
                "رقم تلفون", "رقم هاتف", "رقم الواتساب المباشر", "رقم موبايل",
                "direct mobile", "phone number of a private",
                "سعر وجبة", "سعر الليلة", "سعر تذكرة الدخول اليوم", "exact fare",
            )
        ) and not any(kw in q_norm for kw in ("شكوي", "شكاوي", "لبيك", "labbaik", "طوارئ", "شرطة", "اسعاف", "complaint"))
        if asks_private_live:
            add_snippet(
                "alert_live_volatile",
                (
                    "[تنبيه البيانات الحية والأرقام الخاصة]: الأرقام الهاتفية الخاصة للمطاعم والفنادق وسائقي التكسي "
                    "وأسعار الوجبات والغرف وتذاكر الدخول اليومية متغيرة ولا تُخزّن أوفلاين منعًا للاختلاق؛ "
                    "يُتحقق من الحجوزات والأسعار المحدثة عبر المنصات المحلية الموثقة (أهلين ahleenbooking.com، سوريا بوكينغ syriabooking.sy، هلا سوريا halasyria.com)."
                ),
            )

        # 5. Complaints & Emergency Contacts intent
        if any(
            kw in q_norm
            for kw in (
                "شكوي", "شكاوي", "لبيك", "labbaik", "011137", "119", "فاتورة",
                "مبالغ فيه", "ما طلبتها", "لم اطلبها", "overcharg", "complaint", "şikayet",
                "طوارئ", "شرطة", "اسعاف", "اطفاء", "مرور", "امن الطرق", "112", "110", "113", "115",
                "emergency", "police", "ambulance", "hotline",
            )
        ):
            is_emergency_list = any(
                kw in q_norm for kw in ("طوارئ", "emergency", "امن الطرق", "115", "الارقام", "ارقام")
            )
            contact_cap = max(4, int(top_k)) if is_emergency_list else 2
            for c in self.get_verified_contacts(topic=q_raw)[:contact_cap]:
                contact_bits = [f"الرقم المختصر: {c['short_code']}"]
                if c["whatsapp"]:
                    contact_bits.append(f"واتساب: {c['whatsapp']}")
                if c["email"]:
                    contact_bits.append(f"البريد: {c['email']}")
                if c["portal_url"]:
                    contact_bits.append(f"البوابة: {c['portal_url']}")
                key = f"contact:{c['slug']}"
                line = f"{c['authority_ar']} — {' | '.join(contact_bits)} | {c['instructions_ar']}"
                if key not in seen_keys and (len(snippets) < max(1, int(top_k)) or is_emergency_list):
                    seen_keys.add(key)
                    snippets.append(line.strip())

        # 6. Stays, Hotels, Beit Arabi & Payment Reality intent
        if any(
            kw in q_norm
            for kw in (
                "فندق", "فنادق", "اوتيل", "بيت عربي", "بيوت عربية", "بيت ضيافة",
                "اقامة", "حجز", "بوكينغ", "booking", "hotel", "guesthouse", "boutique",
                "اهلين", "ahleen", "syriabooking", "halasyria", "رحال", "فيزا",
                "بطاقة ائتمان", "credit card", "الدفع عند الوصول", "طاقة شمسية",
            )
        ):
            pay_note_row = self._conn.execute(
                "SELECT value FROM pack_meta WHERE key = 'payment_reality_ar';"
            ).fetchone()
            if pay_note_row:
                add_snippet("meta:payment_reality", f"[واقع الحجز والدفع في سوريا]: {pay_note_row[0]}")
            for st in self.search_stays(governorate=primary_gov, stay_type=q_raw, limit=2):
                add_snippet(
                    f"stay:{st['slug']}",
                    (
                        f"[{st['trust_tier']}] {st['name_ar']} — {st['locality_ar']} | "
                        f"طاقة شمسية/مولدة 24 ساعة: {'نعم' if st['power_24h_solar'] else 'حسب المنشأة'} | "
                        f"الدفع عند الوصول: {'متاح نقداً' if st['pay_on_arrival'] else 'حسب المنصة'} | "
                        f"وصول السيارة: {st['car_alley_access']} | المنصة: {st['booking_platform']} ({st['booking_url']}) | {st['notes_ar']}"
                    ),
                )

        # 7. Hiking, Camping, Horseback & Artisan Workshops intent
        if any(
            kw in q_norm
            for kw in (
                "هايكنغ", "هايكنج", "hiking", "trek", "مشي جبلي", "مسار", "مسارات",
                "تخييم", "مخيم", "camping", "خيل", "فروسية", "اسطبل", "horse",
                "مبادرة", "مبادرات", "انا السوري", "sama", "sscw", "ورشة", "ورشات",
            )
        ):
            for ini in self.find_initiatives(activity_type=q_raw, governorate=primary_gov, limit=2):
                add_snippet(
                    f"init:{ini['slug']}",
                    (
                        f"[{ini['trust_tier']}] {ini['name_ar']} ({ini['name_en']}) — المناطق: {ini['regions_ar']} | "
                        f"النشاط: {ini['activity_type']} | الصعوبة: {ini['difficulty']} | الموسم: {ini['season_ar']} | "
                        f"يشترط دليل محلي: {'نعم' if ini['guide_required'] else 'اختياري'} | "
                        f"السلامة: {ini['safety_notes_ar']} | البيئة: {ini['leave_no_trace_ar']}"
                    ),
                )

        # 8. Transit, Microbuses (سرافيس), Border Crossings & Offline Maps intent
        if any(
            kw in q_norm
            for kw in (
                "سرفيس", "سرافيس", "ميكروباص", "بولمان", "pullman", "مواصلات",
                "ترانزيت", "transit", "معبر", "معابر", "منافذ", "حدود", "border",
                "crossing", "يلا غو", "yallago", "zakinn", "خريطة", "خرائط",
                "organic maps", "osmand", "masar", "اوفلاين", "offline map",
            )
        ):
            transit_cat = q_raw
            if any(w in q_norm for w in ("خريطة", "خرائط", "اوفلاين", "organic", "osmand", "masar", "offline map")):
                transit_cat = "offline_navigation"
            for tr in self.get_transit_and_ecosystem(category=transit_cat)[:2]:
                add_snippet(
                    f"transit:{tr['slug']}",
                    f"{tr['name_ar']} ({tr['corridor_or_scope_ar']}) — المرجع: {tr['reference_url']} | {tr['details_ar']}",
                )

        # 9. National Governorate Count / UNESCO Overview card when asked
        if any(kw in q_norm for kw in ("عدد المحافظات", "كم محافظة", "14 محافظة", "how many governorates")):
            gov_names = "، ".join(g["name_ar"] for g in self._gov_rows.values())
            add_snippet(
                "meta:governorates_14",
                f"[السجل الرسمي]: تضم الجمهورية العربية السورية 14 محافظة إدارية رسمية هي: {gov_names}.",
            )

        if any(
            kw in q_norm
            for kw in ("يونسكو", "unesco", "التراث العالمي", "patrimoine mondial", "dünya mirası", "القائمة المؤقتة", "tentative")
        ):
            add_snippet(
                "meta:unesco_6_vs_tentative",
                (
                    "[سجل اليونسكو الرسمي لسوريا]: لدى سوريا 6 مواقع فقط مسجلة رسميًا على لائحة التراث العالمي لليونسكو: "
                    "(1) مدينة دمشق القديمة 1979 [أول موقع سوري]، (2) مدينة بصرى القديمة بدرعا 1980، (3) موقع تدمر الأثري بحمص 1980، "
                    "(4) مدينة حلب القديمة 1986، (5) قلعة الحصن بحمص وقلعة صلاح الدين باللاذقية 2006، (6) القرى الأثرية في شمال سوريا (المدن المنسية) 2011. "
                    "أما المواقع الـ11 على القائمة المؤقتة (Tentative List — غير مسجلة رسميًا بعد) فتشمل: نواعير حماة، أوغاريت، إيبلا، أفاميا، معلولا، جزيرة أرواد، ماري، دورا أوروبوس، قصر الحير الشرقي، الرقة–الرافقة، وطرطوس القديمة وكاتدرائيتها."
                ),
            )

        # 10. Hybrid Place / Landmark / Cuisine search
        if q_raw and len(snippets) < int(top_k):
            place_hits = self.search_places(q_raw, limit=int(top_k))
            for pl in place_hits:
                # Require meaningful score unless a Syrian governorate/anchor was explicitly detected
                if pl["score"] < 4.0 and not query_govs:
                    continue
                unesco_badge = ""
                if pl["unesco_status"] == "inscribed":
                    unesco_badge = f" | [يونسكو مسجل رسميًا عام {pl['unesco_year']}]"
                elif pl["unesco_status"] == "tentative":
                    unesco_badge = " | [على القائمة المؤقتة لليونسكو Tentative List — غير مسجل رسميًا بعد]"

                access_part = f" | الوصول: {pl['access_notes_ar']}" if pl.get("access_notes_ar") else ""
                add_snippet(
                    f"place:{pl['slug']}",
                    (
                        f"{pl['name_ar']} ({pl['name_en']}) — {pl['city_ar']}، محافظة {pl['governorate_ar']}"
                        f"{unesco_badge} | الإحداثيات: ({pl['lat']:.4f}, {pl['lon']:.4f}) | "
                        f"خريطة أوفلاين: {pl['organic_maps_uri']} | {pl['summary_ar']}{access_part}"
                    ),
                )

        if not snippets:
            return ""
        return self._format_sources_block(snippets)

    @staticmethod
    def _format_sources_block(snippets: List[str]) -> str:
        numbered = "\n".join(f"[{idx}] {line}" for idx, line in enumerate(snippets, start=1))
        return f"<sources>\n{numbered}\n</sources>"


# Singleton-cached convenience function for clean functional invocation
_DEFAULT_ENGINE_CACHE: Dict[str, SyriaOfflineSearchDB] = {}


def retrieve_rag_sources(
    user_query: str,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    top_k: int = 4,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> str:
    """Functional interface to `SyriaOfflineSearchDB.retrieve_rag_sources`."""
    key = str(Path(db_path).resolve())
    engine = _DEFAULT_ENGINE_CACHE.get(key)
    if engine is None:
        engine = SyriaOfflineSearchDB(db_path=db_path)
        _DEFAULT_ENGINE_CACHE[key] = engine
    return engine.retrieve_rag_sources(user_query=user_query, lat=lat, lon=lon, top_k=top_k)
