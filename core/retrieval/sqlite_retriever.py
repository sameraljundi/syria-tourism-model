"""Domain-routed multi-table SQLite retriever (`core.retrieval`).

Wires ALL offline SQLite tables (places, dishes, stays_guide, city_transit_routes,
initiatives, verified_contacts, transit_and_crossings) so food queries never dump
football stadiums and commute queries search actual city transit routes.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from datetime import date
from functools import partial
from itertools import zip_longest
from pathlib import Path
from typing import Any, Callable, Collection, Dict, Iterable, List, NamedTuple, Optional, Sequence, Set, Tuple

from pydantic import BaseModel, Field

from core.governorates import GOVERNORATE_NAMES, governorate_name
from core.ingress import process_ingress
from core.ingress.common_words import is_plain_english
from core.ingress.schemas import NormalizedTurn
from core.nlu.only_asks import words_left
from core.nlu.lexicons import PLACE_ADJECTIVES, PLACE_KINDS, PLACE_NOUNS, TOKEN_GOVERNORATE_ALIASES
from core.nlu.schemas import NearPlace, QueryFrame
from core.nlu.stay_wishes import find_wishes, meet, wish_called
from core.nlu.dishes import only_an_occasion, which_dishes
from core.nlu.exclusions import split_off_the_unwanted
from core.nlu.router import parse_query_frame
from core.nlu.visiting_rules import ABOUT_TRAVEL_PAPERS, PHOTO_FORBIDDEN, fact_topics
from core.nlu.plans import PLAN, WEATHER, TripQuestion, asks_about_a_trip, may_ask_for_a_plan
from core.nlu.where_here import FLIGHT, LANGUAGE, MAY_BE_IN_TROUBLE
from core.nlu.shopping import asks_for_a_price
from core.nlu.whole_country import leaves_nothing_of_the_list
from core.retrieval.markets import NOT_FOR_TRAVELERS, Market, markets_for
from core.retrieval.history import PlaceHistory, asks_about_history
from core.retrieval.kinds_of_sights import (
    KINDS, NATURE, Kind, Sight, denies, is_inside, is_no_visit, kinds_asked_about, nature_asked_about, one_asked_about,
    is_near_the_ceasefire_line, risk_at, says_where_somebody_is, sights_of, without_kinds,
)
from core.retrieval.left_out import LeftOut, governorates_named_in, is_one_word, kind_or_governorate, place
from core.retrieval.lexicon import (
    BRACKETS_RE,
    GENERIC_WORDS,
    IMPORTED_TRUST_TIERS,
    VERIFIED_TRUST_TIER,
    governorates_called,
    LexiconMatch,
    explain_word,
    find_name,
    match_place_and_dish_names,
    match_verified_places,
    record_names,
    split_words,
    unjoined_forms,
)
from core.retrieval.names import (
    SIGHT_TABLES,
    NameMatch,
    carries_name,
    find_named_records,
    find_shared_word,
    is_named,
    name_key,
    stems,
)
from core.retrieval.bus_lines import Line, area_of_the_lines, asks_for_all, asks_the_fare, asks_the_times, find_lines, lines_on_record, names_a_bus, says_something_else
from core.retrieval.around_a_city import DangersAround, add_dangers_around, asks_what_is_around, is_a_day_trip, is_in_one_of, may_not_be_a_question, sights_around, sights_in_town
from core.retrieval.food_places import IN_THE_QUARTER_KM, for_this, is_food_record, is_name_of_food, nearest_places, quarter_of
from core.retrieval.hotel_names import find_hotels, find_unknown_hotel
from core.retrieval.whole_name import ASKS_WHAT_TO_SEE_RE, ASKS_WHERE_IT_IS_RE, BESIDE_A_TOWN, TELL_ME_ABOUT_RE, is_about, place_asked_about, recorded_in
from core.retrieval.nearness import (
    IN_THE_PLACE_KM,
    Spot,
    SpotInQuestion,
    asks_for_something_near,
    cities_beside_another_stop,
    city_of,
    find_spots,
    is_governorate,
    names_a_town,
    in_the_city_first,
    km_outside_the_city,
    names_without_position,
    nearest_first,
    town_of_the_dictionary,
    town_in_name,
    where_it_is,
)
from core.retrieval.plans import TravelPlan, months_of, months_text, plan_called, plans_for, plans_through, stages_text
from core.retrieval.closed_areas import closed_areas_called, is_called_by_its_name, is_said_to_be_a_quarter, short_name_asked_about
from core.retrieval.crossings import BORDER_CROSSING, Crossing, CrossingQuestion, crossings_for, find_crossing_question
from core.retrieval.roads import (
    TRAVEL_RE,
    Place,
    RoadAnswer,
    RoadQuestion,
    asks_for_towns_near,
    departure_terminals,
    find_road_question,
    find_way,
    governorates_of_the_towns,
    name_of_the_goal,
    name_of_the_other_end,
    names_two_towns,
    one_end_of_the_way,
    places_with_a_road,
    roads_from,
    roads_to,
    says_more_than_the_way,
    says_something_else_too,
    town_beside,
    town_nearest_to,
    towns_near,
    without_joined_letters,
)
from core.retrieval.visit_facts import add_visit_facts
from core.retrieval.visiting_rules import PLACES_OF_WORSHIP, VISITING_RULES, visiting_rules
from core.safety import is_reference_only
from core.safety.emergency import asks_something
from planner.crowd_timing import format_crowd_advisory, lookup_crowd_overlay
from search_geo.arabic_normalizer import normalize_arabic, normalize_query, strip_proclitic_token
from search_geo.query_engine import DEFAULT_DB_PATH, SyriaOfflineSearchDB

# Map canonical governorate_id -> region_cluster used in `dishes` table
_GOV_TO_REGION_CLUSTER: Dict[str, str] = {
    "damascus": "damascene",
    "rif_dimashq": "damascene",
    "aleppo": "aleppine",
    "homs": "central",
    "hama": "central",
    "latakia": "coastal",
    "tartus": "coastal",
    "daraa": "southern",
    "as_suwayda": "southern",
    "quneitra": "southern",
    "deir_ez_zor": "eastern",
    "raqqa": "eastern",
    "al_hasakah": "eastern",
    "idlib": "aleppine",
}

_FOOD_CATEGORY_MARKERS = ("food", "restaurant", "cafe", "coffee", "dining", "sweet")
_OUTDOOR_CATEGORY_MARKERS = ("nature", "hiking", "camping", "mountain", "coastal", "island", "waterfall", "lake", "reserve")
_NON_DINING_CATEGORIES = frozenset({"other", "viewpoint", "historical", "archaeological_site", "castle_fortress", "palace_museum", "museum_palace", "governorate_hub", "religious", "religious_heritage"})

_FOOD_CAT_AR_TERMS: Dict[str, tuple[str, ...]] = {
    "shawarma": ("شاورما", "shawarma"),
    "falafel": ("فلافل", "falafel"),
    "kibbeh": ("كبة", "كبه", "kibbeh"),
    "kebab": ("كباب", "kebab"),
    "grilled_meat": ("مشاوي", "مشويات", "كباب"),
    "seafood": ("سمك", "صيادية", "بحر"),
    "sweets": ("بقلاوة", "شعيبيات", "حلاوة", "بلورية", "حلو"),
    "ice_cream": ("بوظة", "بكداش"),
    "breakfast": ("مامونية", "فطور", "فتة", "فول"),
    "fatteh_hummus": ("فتة", "فول", "مسبحة", "حمص"),
    "traditional_syrian": ("بطرش", "باطرش", "محمرة", "شاكرية", "حراق", "يبرق", "منسف", "مليحي", "ثريد"),
}


# Which `evidence_rankings` lists hold places to eat a given food
_RANKING_LISTS_BY_FOOD: Dict[str, tuple[str, ...]] = {
    "shawarma": ("shawarma",),
    "falafel": ("falafel",),
    "kibbeh": ("kibbeh",),
    "kebab": ("grill_kebab",),
    "grilled_meat": ("grill_kebab",),
    "seafood": ("seafood",),
    "sweets": ("sweets",),
    "ice_cream": ("ice_cream",),
    "breakfast": ("foul_fatteh", "bakery_manousheh"),
    "fatteh_hummus": ("foul_fatteh",),
}
_WHOLE_GOVERNORATE_NAMES: Dict[str, str] = {ar: gid for gid, (ar, _) in GOVERNORATE_NAMES.items()} | {"الشام": "damascus"}
_GOVERNORATE_NAME_KEYS = {normalize_arabic(name, unify_teh_marbuta=True) for name in _WHOLE_GOVERNORATE_NAMES}
_NO_NAME_MATCH = (0, 0, 0, 0)
_A_STREET_RE = re.compile(r"(?<!\S)(?:[وبلع]?(?:ال)?|عال)(?:شارع|شوارع|ساح[هة]|ساحات|دوار|حار[هة]|طريق)(?!\S)|\b(?:streets?|squares?|roundabouts?|roads?|avenues?|alleys?)\b", re.IGNORECASE)
_KINDS_OF_PLACES = {word for kind in PLACE_KINDS for word in split_words(kind)}
# Questions about a place itself; the others ask for food, a room, a bus or a contact near it
_ABOUT_A_PLACE_INTENTS = frozenset({
    "heritage_places", "religious_heritage", "outdoor_activity", "general_syria", "cultural_music_events", "visiting_rules",
})
# Answered with a list of places, so with some from each governorate of the question
_LISTS_PLACES_INTENTS = _ABOUT_A_PLACE_INTENTS | {"stays", "dining_discovery", "specialty_coffee", "evening_culture"}
_MAX_AREAS_IN_ONE_ANSWER = 4
_OUTINGS = {*SIGHT_TABLES, "evidence_rankings", "evening_zones", "nature_trails", "cultural_events", "activities"}
# "شو بشوف بحمص بيوم؟", "what can I see in Homs in a few hours?"
_ONE_DAY_RE = re.compile(
    r"(?<!\w)(?:(?:ب|في |خلال )?(?:يوم واحد|نص يوم|نصف يوم|نهار واحد)|ب(?:يوم|نهار)|اليوم|ساعتين|(?:كم|كام|[2-9]|تلات|ثلاث|اربع) ساع(?:ة|ه|ات))(?!\w)"
    r"|\b(?:in (?:a|one|1) day|one[- ]day|for (?:a|one|the) day|half (?:a )?day|today|(?:a few|two|three|four|[2-9]) hours)\b", re.I
)
_RECORD_KIND_ORDER = {"places": 0, "archaeological_sites": 1, "museums": 1, "faith_sites": 1, "souqs_and_khans": 1, "historic_hammams": 1}
_DIFFICULTY_AR = {"easy": "سهل", "moderate": "متوسط", "challenging": "صعب", "all_levels": "لكل المستويات"}
_MEAL_RANKING_LISTS = ("shawarma", "falafel", "kibbeh", "grill_kebab", "seafood", "foul_fatteh")


class RetrievedCandidate(BaseModel):
    """Normalized record returned by any SQLite domain table."""

    source_table: str
    slug: str
    name_ar: str
    name_en: str = ""
    governorate_id: str = ""
    governorate_label: str = Field(default="", description="Set from `governorate_id` for every record; never a dialect region.")
    governorate_label_ar: str = ""
    category: str = ""
    summary_ar: str = ""
    summary_en: str = ""
    lat: Optional[float] = None
    lon: Optional[float] = None
    unesco_status: str = "none"
    unesco_year: Optional[int] = None
    score: float = 0.0
    matched_subject_tokens: List[str] = Field(default_factory=list)
    aliases_ar: str = Field(default="", description="Other names of a `places` record, separated by `|`.")
    trust_tier: str = Field(default="", description="`places.trust_tier`; empty for records of other tables.")
    access_status: str = Field(default="", description="Closed, damaged, restricted... as recorded for the place; empty if unknown.")
    safety_advisory: str = Field(default="", description="Dangers of a walk or activity, in English as recorded.")
    site_advisory: str = Field(default="", description="Dangers of an archaeological site, in English as recorded.")
    described_by: tuple[str, str] = Field(default=("", ""), description="Table and slug of the record a ranked place takes its text from.")
    passes_through: List[str] = Field(default_factory=list, description="Governorates that a trip or a road between cities visits.")
    history: Optional[PlaceHistory] = Field(default=None, description="Dated events, for landmarks that have them.")
    named_in_question: bool = Field(default=False, description="The question calls this verified record by one of its names.")
    extra: Dict[str, Any] = Field(default_factory=dict)

    @property
    def is_imported(self) -> bool:
        return self.trust_tier in IMPORTED_TRUST_TIERS

    @property
    def other_names(self) -> List[str]:
        return self.aliases_ar.split("|") if self.trust_tier == VERIFIED_TRUST_TIER else []


def match_tokens(text_blob: str, tokens: List[str]) -> List[str]:
    """Tokens that begin a word of the text ("ولد" is not in "خالد بن الوليد"). Short ones must be the whole word."""
    norm_blob = normalize_arabic(text_blob, unify_teh_marbuta=True)
    hits: List[str] = []
    for tok in tokens:
        nt = normalize_arabic(tok, unify_teh_marbuta=True)
        bare = nt[2:] if nt.startswith("ال") and len(nt) >= 4 else nt
        if len(bare) < 2:
            continue
        end = r"(?!\w)" if len(bare) <= 3 else ""
        if re.search(rf"(?<!\w)[وف]?(?:بال|لل|ال|ب|ل)?{re.escape(bare)}{end}", norm_blob):
            hits.append(tok)
    return hits


_DOMAIN_BOOST_BY_INTENT: Dict[str, tuple[str, ...]] = {
    "evening_culture": ("evening_cafe", "culture_event"),
    "specialty_coffee": ("evening_cafe", "dining_food"),
    "dining_discovery": ("dining_food",),
    "religious_heritage": ("faith", "heritage_landmark"),
    "stays": ("stay",),
    "outdoor_activity": ("outdoor",),
    "cultural_music_events": ("culture_event", "evening_cafe"),
    "city_commute": ("transit",),
    "intercity_transit": ("transit",),
    "heritage_places": ("heritage_landmark", "faith"),
    "trip_planning": ("itinerary", "heritage_landmark"),
}


def _safe_fts_terms(query_text: str) -> List[str]:
    """Extract safe, quoted FTS5 OR-terms with normalized ة/ه and bare stems."""
    import re as _re

    nq = normalize_query(query_text)
    terms: List[str] = []
    seen: Set[str] = set()
    for raw_tok in nq["fts_tokens"]:
        for variant in (raw_tok, normalize_arabic(raw_tok, unify_teh_marbuta=True)):
            cleaned = _re.sub(r"[^\w\u0621-\u064A\u0671-\u06D3]+", "", variant, flags=_re.UNICODE)
            if len(cleaned) < 2:
                continue
            for cand in (cleaned, cleaned[2:] if cleaned.startswith("ال") and len(cleaned) >= 5 else ""):
                if len(cand) >= 2 and cand not in seen:
                    seen.add(cand)
                    terms.append(cand)
    return terms[:18]


def _catalog_candidate(row: Dict[str, Any], frame: QueryFrame, *, score: float) -> RetrievedCandidate:
    """A row of `catalog_index`, joined with `places` for `aliases_ar` and `trust_tier`."""
    text = f"{row['name_ar'] or ''} {row['name_en'] or ''} {row['aliases_ar'] or ''} {row['summary_ar'] or ''}"
    return RetrievedCandidate(
        source_table=str(row["source_table"]),
        slug=str(row["slug"] or ""),
        name_ar=str(row["name_ar"] or ""),
        name_en=str(row["name_en"] or ""),
        governorate_id=str(row["governorate_id"] or ""),
        category=str(row["category"] or ""),
        summary_ar=str(row["summary_ar"] or ""),
        summary_en=str(row["summary_en"] or ""),
        lat=row["lat"],
        lon=row["lon"],
        unesco_status=str(row["unesco_status"] or "none"),
        unesco_year=row["unesco_year"],
        score=round(score, 3),
        matched_subject_tokens=match_tokens(text, frame.subject_tokens),
        aliases_ar=str(row["aliases_ar"] or ""),
        trust_tier=str(row["trust_tier"] or ""),
    )


def _search_catalog_fts(
    conn: sqlite3.Connection,
    query_text: str,
    frame: QueryFrame,
    *,
    allowed_domains: Optional[tuple[str, ...]] = None,
    exclude_tables: tuple[str, ...] = (),
    question: str = "",
    limit: int = 8,
) -> List[RetrievedCandidate]:
    """Cross-table FTS5 search over `catalog_index` + `catalog_fts` (all 20 curated tables)."""
    terms = _safe_fts_terms(" ".join([*frame.canonical_names, query_text]))
    if not terms:
        return []
    match_expr = " OR ".join(f'"{t}"' for t in terms)
    clauses = ["catalog_fts MATCH ?"]
    params: List[Any] = [match_expr]
    if len(frame.governorate_ids) == 1:
        clauses.append("(c.governorate_id = ? OR c.governorate_id = 'nationwide' OR c.governorate_id = '')")
        params.append(frame.governorate_ids[0])
    if allowed_domains:
        ph = ", ".join("?" for _ in allowed_domains)
        clauses.append(f"c.domain_group IN ({ph})")
        params.extend(allowed_domains)
    if not (frame.road or TRAVEL_RE.search(" ".join(split_words(question or query_text)))):
        exclude_tables += ("inter_city_corridors",)  # "hot spring in Homs" is not the road to Ras al-Ayn
    if _A_STREET_RE.search(question or query_text):
        exclude_tables += ("dishes",)  # "شارع أرواد" is not the shrimps of Arwad
    if exclude_tables:
        ph = ", ".join("?" for _ in exclude_tables)
        clauses.append(f"c.source_table NOT IN ({ph})")
        params.extend(exclude_tables)
    sql = f"""
        SELECT c.*, p.aliases_ar, p.trust_tier, (-bm25(catalog_fts, 12.0, 6.0, 1.5)) AS bm25_score
        FROM catalog_fts
        JOIN catalog_index c ON c.id = catalog_fts.rowid
        LEFT JOIN places p ON c.source_table = 'places' AND p.slug = c.slug
        WHERE {' AND '.join(clauses)}
        ORDER BY c.source_table = 'city_transit_routes' AND NOT ?, bm25_score DESC
        LIMIT ?;
    """
    params += [_is_about_transport(query_text, frame), max(limit * 3, 20)]
    try:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    except sqlite3.OperationalError:
        return []

    preferred_domains = _DOMAIN_BOOST_BY_INTENT.get(frame.primary_intent, ())
    out: List[RetrievedCandidate] = []
    for r in rows:
        names = f"{r.get('name_ar','')} {r.get('name_en','')} {r.get('aliases_ar') or ''}"
        score = float(r.get("bm25_score") or 0.0)
        # Domain-aware tie-breaker & priority boost (e.g. قهوه النوفره -> evening_zones #1!)
        if r.get("domain_group") in preferred_domains:
            score += 8.0
            if preferred_domains and r.get("domain_group") == preferred_domains[0]:
                score += 4.0
        # Exact name match boost over summary-only mention
        name_matched = match_tokens(names, frame.subject_tokens)
        score += 5.0 * len(name_matched)
        # Keep governorate_hubs below specific landmarks when subject tokens exist
        if r.get("category") == "governorate_hub" and frame.subject_tokens:
            score -= 6.0
        out.append(_catalog_candidate(r, frame, score=score))
    out.sort(key=_relevance_order(frame, question or query_text))
    return out[:limit]


def _dedup_candidates(candidates: List[RetrievedCandidate]) -> List[RetrievedCandidate]:
    """Deduplicate identical landmarks across tables (e.g. `places` vs `souqs_and_khans` in same governorate)."""
    kept: List[RetrievedCandidate] = []
    for cand in candidates:
        c_norm = normalize_arabic(cand.name_ar, unify_teh_marbuta=True)
        c_toks = {t for t in c_norm.split() if len(t) >= 2}
        is_dup = False
        for prev in kept:
            if prev.governorate_id and cand.governorate_id and prev.governorate_id == cand.governorate_id:
                # Same coordinates within ~200m
                if (
                    prev.lat is not None and prev.lon is not None
                    and cand.lat is not None and cand.lon is not None
                    and abs(prev.lat - cand.lat) < 0.002 and abs(prev.lon - cand.lon) < 0.002
                ):
                    is_dup = True
                    break
                p_norm = normalize_arabic(prev.name_ar, unify_teh_marbuta=True)
                p_toks = {t for t in p_norm.split() if len(t) >= 2}
                if c_toks and p_toks and (c_toks <= p_toks or p_toks <= c_toks):
                    is_dup = True
                    break
        if not is_dup:
            kept.append(cand)
    return kept


def _attach_directions_if_asked(
    conn: sqlite3.Connection,
    turn: NormalizedTurn,
    candidates: List[RetrievedCandidate],
) -> List[RetrievedCandidate]:
    """When user asks 'كيف اروح / كيف اوصل', enrich top hit with access_notes_ar & city transit."""
    if not any(k in turn.normalized_ar for k in ("كيف اروح", "كيف اوصل", "وين صاير", "how do i get", "directions")):
        return candidates
    if not candidates:
        return candidates
    top = candidates[0]
    extras: List[str] = []
    if top.source_table == "places":
        try:
            row = conn.execute("SELECT access_notes_ar FROM places WHERE slug = ?", (top.slug,)).fetchone()
            if row and row[0]:
                extras.append(str(row[0]))
        except sqlite3.OperationalError:
            pass
    if top.lat is not None and top.lon is not None:
        extras.append(f"الإحداثيات: {top.lat:.4f}, {top.lon:.4f}")
    if top.governorate_id and top.governorate_id not in ("nationwide", "national"):
        try:
            routes = conn.execute(
                "SELECT name_ar FROM city_transit_routes WHERE governorate_id = ? AND stops_json <> '[]' LIMIT 2;",
                (top.governorate_id,),
            ).fetchall()
            if routes:
                extras.append("خطوط نقل قريبة: " + " | ".join(str(r[0]) for r in routes))
        except sqlite3.OperationalError:
            pass
    if extras:
        top.summary_ar = f"{top.summary_ar} — {' · '.join(extras)}".strip(" —")
    return candidates


def _attach_crowd_hints(
    conn: sqlite3.Connection,
    candidates: List[RetrievedCandidate],
    *,
    max_items: int = 3,
) -> List[RetrievedCandidate]:
    """Attach compact offline crowd-window timing metadata to top candidates."""
    for cand in candidates[:max_items]:
        if not cand.governorate_id or cand.governorate_id in ("nationwide", "national"):
            continue
        ov = lookup_crowd_overlay(
            conn,
            cand.governorate_id,
            cand.name_en,
            cand.name_ar,
            cand.category,
        )
        if not ov:
            continue
        c_ar, c_en = format_crowd_advisory(ov, weekday=None)
        if c_ar:
            cand.extra["crowd_hint_ar"] = c_ar
        if c_en:
            cand.extra["crowd_hint_en"] = c_en
    return candidates


def _retrieve_food_near(
    conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, match: Optional[NameMatch], *, limit: int
) -> List[RetrievedCandidate]:
    """Where to eat, drink coffee or spend the evening nearest to the town, quarter or sight in the question."""
    dictionary = match_place_and_dish_names(conn, turn.clean_text)
    spots = find_spots(conn, turn.clean_text, dictionary, frame.governorate_ids, frame.context_governorate, frame.neighborhoods)
    asked = [w for w in split_words(turn.clean_text) if w not in ("al", "el", "the", "a", "an")]
    if not spots and _is_in_a_known_town(conn, turn, frame, match, dictionary):
        return _food_of_the_governorate(conn, frame, limit=limit)
    if _asks_for_one_by_name(frame, match, [s.name for s in spots]) or (match and match.covered_words >= len(asked)):
        return []  # "مشتى حلو" is the name of a town and asks for nothing sweet
    spots = [s for s in spots if not _is_food(conn, s, dictionary)]
    if match and any(is_food_record(conn, r.table, r.slug) for r in match.records.values()):
        in_the_place = {stem for s in spots for word in s.name for stem in stems(word)}
        if any(stems(w).isdisjoint(in_the_place) and w not in GENERIC_WORDS for w in match.words):
            return []  # "بوظة بكداش بالحميدية" is not about any ice cream in the souk
    return _food_near(conn, frame, spots, limit=limit)


def _is_food(conn: sqlite3.Connection, spot: SpotInQuestion, dictionary: Sequence[LexiconMatch]) -> bool:
    """True for "كبة حلبية", which is no place, although Halabiye is one, and for "مطعم الروشة", which is the restaurant itself."""
    dishes = [m for m in dictionary if m.category == "food_dish" and not set(m.matched_words).isdisjoint(spot.name)]
    return bool(dishes) or is_name_of_food(conn, spot.spot.name_ar)


def _places_for_food(conn: sqlite3.Connection, frame: QueryFrame, governorates: Iterable[str]) -> List[RetrievedCandidate]:
    there = frame.model_copy(update={"governorate_ids": list(governorates), "neighborhoods": []})
    food = [*_retrieve_culinary_districts(conn, there, limit=None), *(r for r in _restaurants(conn) if r.governorate_id in there.governorate_ids)]
    return for_this(frame.primary_intent, _retrieve_evening_zones(conn, there, limit=None), food)


def _food_of_the_governorate(conn: sqlite3.Connection, frame: QueryFrame, *, limit: int) -> List[RetrievedCandidate]:
    """For a town without a position: first the places known for the food that is asked for."""
    records = _places_for_food(conn, frame, frame.governorate_ids)
    records.sort(key=lambda r: -len(set(r.matched_subject_tokens) & set(frame.food_categories)))
    ranked = _retrieve_ranked_food_places(conn, frame, limit=2) if frame.primary_intent == "dining_discovery" else []
    return [*records[:2], *ranked, *records[2:]][:limit]


def _food_near(conn: sqlite3.Connection, frame: QueryFrame, spots: List[SpotInQuestion], *, limit: int) -> List[RetrievedCandidate]:
    records = _places_for_food(conn, frame, GOVERNORATE_NAMES)
    lists: List[List[RetrievedCandidate]] = []
    near: List[NearPlace] = []
    for spot, *_ in spots:
        if found := nearest_places(conn, spot, records, frame.food_categories):
            near.append(NearPlace(name_ar=spot.name_ar, name_en=spot.name_en, nearest_km=found[0][0]))
            ranked = _ranked_with_quarter(conn, frame, spot) if frame.primary_intent == "dining_discovery" else []
            places = [_with_distance(record, spot, km) for km, record in found]
            lists.append([*places[:2], *ranked[:2], *places[2:]])
    if not lists:
        return []
    frame.near = near
    frame.governorate_ids = list(dict.fromkeys(s.spot.governorate_id for s in spots))
    if len(spots[0].governorates) > 1:
        frame.same_name_governorates = spots[0].governorates
    _is_a_list(frame)
    return list({c.slug: c for row in zip_longest(*lists) for c in row if c is not None}.values())[:limit]


def _with_distance(record: RetrievedCandidate, spot: Spot, km: float) -> RetrievedCandidate:
    if km == 0.0:
        return record
    arabic, english = spot.distance(km, is_en=False), spot.distance(km, is_en=True)
    return record.model_copy(update={
        "summary_ar": f"{arabic}. {record.summary_ar}",
        "summary_en": f"{english[:1].upper()}{english[1:]}. {record.summary_en}",
        "extra": {**record.extra, "says_how_far": True},
    })


def _ranked_with_quarter(conn: sqlite3.Connection, frame: QueryFrame, spot: Spot) -> List[RetrievedCandidate]:
    """Ranked restaurants whose quarter is the one asked about, or beside the sight."""
    ranked = _retrieve_ranked_food_places(conn, frame.model_copy(update={"governorate_ids": [spot.governorate_id]}), limit=100)
    found = [(quarter.km_to(spot.lat, spot.lon), r) for r in ranked if (quarter := quarter_of(conn, r.governorate_id, r.extra["neighborhood"]))]
    return [
        r.model_copy(update={"summary_ar": r.summary_ar.removeprefix(r.name_ar).removeprefix(" ").removeprefix("— "), "summary_en": f"{r.extra['neighborhood']}. {r.summary_en}"})
        for km, r in sorted(found, key=lambda f: f[0]) if km <= IN_THE_QUARTER_KM
    ]


def _restaurants(conn: sqlite3.Connection) -> List[RetrievedCandidate]:
    rows = conn.execute("SELECT * FROM places WHERE category = 'food' AND lat IS NOT NULL;").fetchall()
    return [
        RetrievedCandidate(
            source_table="places", slug=r["slug"], name_ar=r["name_ar"], name_en=r["name_en"] or "", governorate_id=r["governorate_id"],
            category="food", summary_ar=" ".join((r["summary_ar"] or "").split()), summary_en=r["summary_en"] or "", lat=r["lat"], lon=r["lon"], score=6.0,
        )
        for r in map(dict, rows)
    ]


def _retrieve_culinary_districts(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: Optional[int] = 4,
) -> List[RetrievedCandidate]:
    try:
        if frame.governorate_ids:
            ph = ", ".join("?" for _ in frame.governorate_ids)
            rows = [
                dict(r)
                for r in conn.execute(
                    f"SELECT * FROM culinary_districts WHERE governorate_id IN ({ph});",
                    frame.governorate_ids,
                ).fetchall()
            ]
        else:
            rows = [dict(r) for r in conn.execute("SELECT * FROM culinary_districts LIMIT 20;").fetchall()]
    except sqlite3.OperationalError:
        return []

    import json as _json

    scored: List[RetrievedCandidate] = []
    for r in rows:
        if frame.hard_constraints.get("smoke_free_required") and r.get("smoke_free_options") == 0:
            continue
        if frame.hard_constraints.get("family_kids") and r.get("family_friendly") == 0:
            continue
        specs = _json.loads(r.get("specialties_json") or "[]")
        score = 6.0
        matched: List[str] = []
        for fc in frame.food_categories:
            if fc in specs:
                score += 6.0
                matched.append(fc)
        if frame.neighborhoods:
            blob_n = normalize_arabic(f"{r.get('slug','')} {r.get('name_ar','')} {r.get('name_en','')}")
            for nb in frame.neighborhoods:
                if nb.replace("_", " ") in blob_n or nb in str(r.get("slug", "")):
                    score += 5.0
                    matched.append(nb)
        if frame.primary_intent == "specialty_coffee" and "specialty_coffee" in specs:
            score += 5.0
        scored.append(
            RetrievedCandidate(
                source_table="culinary_districts",
                slug=str(r.get("slug", "")),
                name_ar=str(r.get("name_ar", "")),
                name_en=str(r.get("name_en", "")),
                governorate_id=str(r.get("governorate_id", "")),
                category="culinary_district",
                summary_ar=str(r.get("summary_ar", "")),
                summary_en=str(r.get("summary_en", "")),
                lat=r.get("lat"),
                lon=r.get("lon"),
                score=round(score, 3),
                matched_subject_tokens=matched,
                extra={"specialties": specs, "live_directory_url": r.get("live_directory_url", "")},
            )
        )
    scored.sort(key=lambda c: (-c.score, c.slug))
    return scored[:limit]


def _retrieve_evening_zones(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: Optional[int] = 4,
) -> List[RetrievedCandidate]:
    try:
        if frame.governorate_ids:
            ph = ", ".join("?" for _ in frame.governorate_ids)
            rows = [
                dict(r)
                for r in conn.execute(
                    f"SELECT * FROM evening_zones WHERE governorate_id IN ({ph});",
                    frame.governorate_ids,
                ).fetchall()
            ]
        else:
            rows = [dict(r) for r in conn.execute("SELECT * FROM evening_zones LIMIT 100;").fetchall()]
    except sqlite3.OperationalError:
        return []

    scored: List[RetrievedCandidate] = []
    for r in rows:
        if frame.hard_constraints.get("smoke_free_required") and r.get("smoke_free_family_section") == 0:
            continue
        if frame.hard_constraints.get("family_kids") and r.get("family_friendly") == 0:
            continue
        subtype = str(r.get("record_subtype", "evening_zone"))
        name_blob = f"{r.get('name_ar','')} {r.get('name_en','')} {r.get('summary_ar','')}"
        subj_hits = match_tokens(name_blob, [t for t in frame.subject_tokens if t not in ("قهوه", "قهوة", "مقهى", "مقهي", "كافيه")])
        score = 6.0 + (12.0 * len(subj_hits))
        if frame.primary_intent == "specialty_coffee" and "coffee" in subtype:
            score += 7.0
        if frame.hard_constraints.get("smoke_free_required") and r.get("smoke_free_family_section") == 1:
            score += 4.0
        safe_ar = f" — النقل الآمن: {r['safe_return_transit_note_ar']}" if r.get("safe_return_transit_note_ar") else ""
        scored.append(
            RetrievedCandidate(
                source_table="evening_zones",
                slug=str(r.get("slug", "")),
                name_ar=str(r.get("name_ar", "")),
                name_en=str(r.get("name_en", "")),
                governorate_id=str(r.get("governorate_id", "")),
                category=subtype,
                summary_ar=f"{r.get('summary_ar','')}{safe_ar}",
                summary_en=str(r.get("summary_en", "")),
                lat=r.get("lat"),
                lon=r.get("lon"),
                score=round(score, 3),
                matched_subject_tokens=[subtype],
                extra={
                    "smoke_free_family_section": bool(r.get("smoke_free_family_section")),
                    "time_window": r.get("time_window", ""),
                },
            )
        )
    scored.sort(key=lambda c: (-c.score, c.slug))
    return scored[:limit]


def _retrieve_faith_sites(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: int = 5,
) -> List[RetrievedCandidate]:
    try:
        clauses: List[str] = []
        params: List[Any] = []
        if frame.governorate_ids:
            ph = ", ".join("?" for _ in frame.governorate_ids)
            clauses.append(f"governorate_id IN ({ph})")
            params.extend(frame.governorate_ids)
        if frame.faith_traditions:
            ph = ", ".join("?" for _ in frame.faith_traditions)
            clauses.append(f"faith_tradition IN ({ph})")
            params.extend(frame.faith_traditions)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = [dict(r) for r in conn.execute(f"SELECT * FROM faith_sites {where} LIMIT 25;", params).fetchall()]
    except sqlite3.OperationalError:
        return []

    scored: List[RetrievedCandidate] = []
    for r in rows:
        blob = f"{r.get('name_ar','')} {r.get('name_en','')} {r.get('sub_tradition','')} {r.get('summary_ar','')}"
        matched = match_tokens(blob, frame.subject_tokens)
        score = 6.0 + (3.0 * len(matched))
        if r.get("unesco_status") == "inscribed":
            score += 2.0
        etiquette = f" — آداب الزيارة: {r['etiquette_ar']}" if r.get("etiquette_ar") else ""
        scored.append(
            RetrievedCandidate(
                source_table="faith_sites",
                slug=str(r.get("slug", "")),
                name_ar=str(r.get("name_ar", "")),
                name_en=str(r.get("name_en", "")),
                governorate_id=str(r.get("governorate_id", "")),
                category=f"faith_{r.get('faith_tradition','')}",
                summary_ar=f"{r.get('summary_ar','')}{etiquette}",
                summary_en=str(r.get("summary_en", "")),
                lat=r.get("lat"),
                lon=r.get("lon"),
                unesco_status=str(r.get("unesco_status") or "none"),
                score=round(score, 3),
                matched_subject_tokens=matched or [str(r.get("faith_tradition", ""))],
                extra={
                    "faith_tradition": r.get("faith_tradition", ""),
                    "conservation_access_status": r.get("conservation_access_status", ""),
                },
            )
        )
    scored.sort(key=lambda c: (-c.score, c.slug))
    return scored[:limit]


def _stay_rows(conn: sqlite3.Connection, frame: QueryFrame, governorates: Sequence[str] = ()) -> List[Dict[str, Any]]:
    """Places to stay in `governorates`, or in the whole country."""
    where = f"WHERE governorate_id IN ({', '.join('?' for _ in governorates)})" if governorates else ""
    try:
        rows = [dict(r) for r in conn.execute(f"SELECT * FROM stays_v2 {where};", list(governorates)).fetchall()]
    except sqlite3.OperationalError:
        return []
    for_families = [r for r in rows if r["family_suitable"] != 0]
    return for_families if for_families and frame.hard_constraints.get("family_kids") else rows


def _retrieve_stays_v2(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, limit: int = 5) -> List[RetrievedCandidate]:
    if not frame.governorate_ids:
        frame.governorate_ids, frame.hard_constraints["where_not_understood"] = ["damascus"], True
    rows = meet(_stay_rows(conn, frame, frame.governorate_ids), frame.stay_wishes)
    return [_stay_candidate(row, distance, frame.stay_wishes) for row, distance in in_the_city_first(conn, turn.clean_text, rows)[:limit]]


def _stay_candidate(s: Dict[str, Any], distance: Tuple[str, str] = ("", ""), wishes: Sequence[str] = ()) -> RetrievedCandidate:
    solar_ar, solar_en = ("نعم", "yes") if s.get("power_24h_solar") == 1 else ("قيد التحقق", "not checked")
    cash_lbl = "نعم" if s.get("pay_on_arrival_cash") == 1 else "حسب المنصة"
    met = [wish.label for wish in map(wish_called, wishes) if wish.is_met and wish.is_met(s)]
    first_ar, first_en = ("".join(f"{text} | " for text in texts if text) for texts in zip(distance, *met))
    return RetrievedCandidate(
        source_table="stays_v2",
        slug=str(s.get("slug", "")),
        name_ar=str(s.get("name_ar", "")),
        name_en=str(s.get("name_en", "")),
        governorate_id=str(s.get("governorate_id", "")),
        category=str(s.get("stay_type", "stay")),
        summary_ar=f"{first_ar}طاقة شمسية: {solar_ar} | الدفع عند الوصول: {cash_lbl} | المنصة: {s.get('booking_platform','')}",
        summary_en=f"{first_en}Solar power: {solar_en} | Platform: {s.get('booking_platform','')}",
        lat=s.get("lat"),
        lon=s.get("lon"),
        score=8.2,
        matched_subject_tokens=["stay"],
        extra={
            "power_24h_solar": s.get("power_24h_solar"),
            "booking_platform": s.get("booking_platform", ""),
            "booking_url": s.get("booking_url", ""),
            "says_how_far": any(distance),
        },
    )


def _retrieve_stays_near(
    conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, match: Optional[NameMatch], *, limit: int
) -> List[RetrievedCandidate]:
    """The hotels nearest to the town, quarter or sight in the question, or none if it names only a governorate."""
    dictionary = match_place_and_dish_names(conn, turn.clean_text)
    spots = find_spots(conn, turn.clean_text, dictionary, frame.governorate_ids, frame.context_governorate, frame.neighborhoods)
    if not spots and _is_in_a_known_town(conn, turn, frame, match, dictionary):
        return []
    named_hotel = _asks_for_one_by_name(frame, match, [s.name for s in spots])
    if not spots and not named_hotel and (cities := cities_beside_another_stop(conn, turn.clean_text)):
        frame.governorate_ids = cities
        _is_a_list(frame)
        having = [in_the_city_first(conn, turn.clean_text, meet(_stay_rows(conn, frame, [city]), frame.stay_wishes)) for city in cities]
        return [_stay_candidate(*found, frame.stay_wishes) for each in zip_longest(*having) for found in each if found is not None][:limit]
    if not spots:
        names = names_without_position(turn.normalized_ar, frame.neighborhoods)
        frame.near = [NearPlace(name_ar=name, name_en=name.capitalize()) for name in names]
        if not names and asks_for_something_near(turn.clean_text):
            frame.near = [NearPlace(name_ar="المكان الذي ذكرته", name_en="the place that you named")]
    if not spots or named_hotel:
        return []
    lists: List[List[RetrievedCandidate]] = []
    for found in spots:
        hotels = nearest_first(_stay_rows(conn, frame), found.spot)
        # The place matters more than what a hotel has, and the answer says what is not known
        there = [row for km, row in hotels if km <= IN_THE_PLACE_KM]
        having = meet(there, frame.stay_wishes)
        if len(having) < len(there):
            hotels = [(km, row) for km, row in hotels if row in having]
        if hotels:
            frame.near.append(NearPlace(name_ar=found.spot.name_ar, name_en=found.spot.name_en, nearest_km=hotels[0][0]))
        lists.append([
            _stay_candidate(row, (found.spot.distance(km, is_en=False), found.spot.distance(km, is_en=True)), frame.stay_wishes) for km, row in hotels[:limit]
        ])
    frame.governorate_ids = list(dict.fromkeys(s.spot.governorate_id for s in spots))
    if len(spots[0].governorates) > 1:
        frame.same_name_governorates = spots[0].governorates
    _is_a_list(frame)
    # Two hotels can be neighbours, so only the same record counts as shown already
    return list({c.slug: c for row in zip_longest(*lists) for c in row if c is not None}.values())[:limit]


def _wishes_without_record(frame: QueryFrame, found: List[RetrievedCandidate], db_path: Path) -> List[str]:
    """What none of the hotels found has as far as the records say, also when the question is about one hotel."""
    with SyriaOfflineSearchDB(db_path) as db:
        rows = [r for r in _stay_rows(db._conn, frame) if r["slug"] in {c.slug for c in found}]  # noqa: SLF001
    return [w for w in frame.stay_wishes if not (is_met := wish_called(w).is_met) or not any(map(is_met, rows))]


def _is_a_list(frame: QueryFrame) -> None:
    frame.entity_resolution_type, frame.named_entity_candidate, frame.needs_clarification = "CATEGORY_QUERY", None, False


def _is_in_a_known_town(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, match: Optional[NameMatch], dictionary: Sequence[LexiconMatch]) -> bool:
    """True for "hotels in Al-Rastan". The places of its governorate are the answer, which says that the distance is not known."""
    town = town_of_the_dictionary(conn, turn.clean_text, dictionary)
    if town is None or _asks_for_one_by_name(frame, match, [town.matched_words]):
        return False
    here_ar, here = GOVERNORATE_NAMES[town.governorate_id]
    is_city = town.governorate_id == "damascus"
    frame.near = [NearPlace(
        name_ar=f"{town.canonical_ar} في {'' if is_city else 'محافظة '}{here_ar}", name_en=f"{town.canonical_en.split(',')[0]} in {'' if is_city else 'the governorate of '}{here}",
    )]
    frame.governorate_ids = frame.hard_constraints["governorate_ids"] = [town.governorate_id]
    _is_a_list(frame)
    return True


def _asks_for_one_by_name(frame: QueryFrame, match: Optional[NameMatch], places: Iterable[Sequence[str]]) -> bool:
    """True for "فندق النجمة بتدمر": without the place, a name is left. "Hotel in Kassab" is no name, although one hotel is called "… Hotel Kassab"."""
    place = {stem for name in places for word in name for stem in stems(word)} | _KINDS_OF_PLACES
    name = [*split_words(frame.named_entity_candidate or ""), *(match.words if match and match.names_a_hotel else ())]
    return any(stems(w).isdisjoint(place) and w not in GENERIC_WORDS for w in name)


def _length_and_difficulty(walk: Dict[str, Any]) -> Tuple[str, str]:
    """ "7.5 كم · الصعوبة: متوسط" and "7.5 km · difficulty: moderate"."""
    km, difficulty = walk.get("distance_km"), walk.get("difficulty")
    arabic = (f"{km} كم" if km else "", f"الصعوبة: {_DIFFICULTY_AR.get(difficulty, difficulty)}" if difficulty else "")
    english = (f"{km} km" if km else "", f"difficulty: {difficulty.replace('_', ' ')}" if difficulty else "")
    return " · ".join(filter(None, arabic)), " · ".join(filter(None, english))


def _retrieve_outdoor_v2(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: int = 4,
) -> List[RetrievedCandidate]:
    out: List[RetrievedCandidate] = []
    for tbl, cat_lbl in (("nature_trails", "nature_trail"), ("activities", "activity")):
        try:
            if frame.governorate_ids:
                ph = ", ".join("?" for _ in frame.governorate_ids)
                rows = [
                    dict(r)
                    for r in conn.execute(
                        f"SELECT * FROM {tbl} WHERE governorate_id IN ({ph}) LIMIT 10;",
                        frame.governorate_ids,
                    ).fetchall()
                ]
            else:
                rows = [dict(r) for r in conn.execute(f"SELECT * FROM {tbl} LIMIT 10;").fetchall()]
        except sqlite3.OperationalError:
            rows = []
        for r in rows[:limit]:
            details_ar, details_en = _length_and_difficulty(r)
            out.append(
                RetrievedCandidate(
                    source_table=tbl,
                    slug=str(r.get("slug", "")),
                    name_ar=str(r.get("name_ar", "")),
                    name_en=str(r.get("name_en", "")),
                    governorate_id=str(r.get("governorate_id", "")),
                    category=str(r.get("activity_type") or cat_lbl),
                    summary_ar=details_ar,
                    summary_en=details_en,
                    lat=r.get("lat"),
                    lon=r.get("lon"),
                    score=8.6,
                    matched_subject_tokens=["outdoor"],
                )
            )
    return out[:limit]


def _retrieve_cultural_events(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: int = 4,
) -> List[RetrievedCandidate]:
    try:
        if frame.governorate_ids:
            ph = ", ".join("?" for _ in frame.governorate_ids)
            rows = [
                dict(r)
                for r in conn.execute(
                    f"SELECT * FROM cultural_events WHERE governorate_id IN ({ph}) LIMIT 10;",
                    frame.governorate_ids,
                ).fetchall()
            ]
        else:
            rows = [dict(r) for r in conn.execute("SELECT * FROM cultural_events LIMIT 10;").fetchall()]
    except sqlite3.OperationalError:
        return []
    out: List[RetrievedCandidate] = []
    for r in rows[:limit]:
        note = r.get("live_schedule_note_ar") or "تحقق من البرنامج الحي قبل الزيارة."
        out.append(
            RetrievedCandidate(
                source_table="cultural_events",
                slug=str(r.get("slug", "")),
                name_ar=str(r.get("name_ar", "")),
                name_en=str(r.get("name_en", "")),
                governorate_id=str(r.get("governorate_id", "")),
                category=str(r.get("category") or "cultural_event"),
                summary_ar=f"{r.get('sub_genre') or ''} — {note}",
                summary_en=str(r.get("live_schedule_note_en") or ""),
                lat=r.get("lat"),
                lon=r.get("lon"),
                score=8.0,
                matched_subject_tokens=["cultural"],
            )
        )
    return out


def _retrieve_dishes(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: int = 5,
) -> List[RetrievedCandidate]:
    rows = [dict(r) for r in conn.execute("SELECT * FROM dishes;").fetchall()]
    target_clusters: Set[str] = {_GOV_TO_REGION_CLUSTER[g] for g in frame.governorate_ids if g in _GOV_TO_REGION_CLUSTER}
    food_terms: List[str] = []
    for fc in frame.food_categories:
        food_terms.extend(_FOOD_CAT_AR_TERMS.get(fc, (fc,)))
    if not food_terms:
        food_terms = [t for t in frame.subject_tokens if t not in ("مطاعم", "مطعم", "احسن", "افضل")]

    scored: List[RetrievedCandidate] = []
    for r in rows:
        cluster = str(r.get("region_cluster") or "")
        if target_clusters and cluster and cluster not in target_clusters and cluster != "nationwide":
            # Only allow cross-region dish if it directly matches an explicit requested food keyword
            blob_check = f"{r.get('name_ar','')} {r.get('description_ar','')} {r.get('name_en','')}"
            if not match_tokens(blob_check, food_terms):
                continue

        blob = f"{r.get('name_ar','')} {r.get('name_en','')} {r.get('description_ar','')} {r.get('description_en','')} {r.get('category','')}"
        matched = match_tokens(blob, food_terms) if food_terms else []
        score = 0.0
        if cluster in target_clusters:
            score += 4.0
        if matched:
            score += 6.0 * len(matched)
        # Prefer curated non-generic dishes over generic recipe dumps when no exact food term matched
        if not str(r.get("slug", "")).startswith("wasfatna_"):
            score += 1.5
        if score <= 0.0:
            continue

        scored.append(
            RetrievedCandidate(
                source_table="dishes",
                slug=str(r.get("slug", "")),
                name_ar=str(r.get("name_ar", "")),
                name_en=str(r.get("name_en", "")),
                governorate_id=frame.governorate_ids[0] if frame.governorate_ids else "",
                category=str(r.get("category", "dish")),
                summary_ar=str(r.get("description_ar", "")),
                summary_en=str(r.get("description_en", "")),
                score=round(score, 3),
                matched_subject_tokens=matched,
                extra={
                    "vegetarian_friendly": bool(r.get("vegetarian_friendly")),
                    "source": r.get("source", ""),
                    "source_url": r.get("source_url", ""),
                },
            )
        )
    scored.sort(key=lambda c: (-c.score, c.slug))
    return scored[:limit]


_ON_A_LANGUAGE_RE = re.compile(r"aramaic|language|[اآ]رامي|لغة", re.IGNORECASE)
# How the records name the place that a dish comes from. The Arabic for Homs is also the word for chickpeas, so in English
_DISH_FROM: Dict[str, re.Pattern[str]] = {
    governorate: re.compile(rf"\b(?:{names})", re.IGNORECASE)
    for governorate, names in {
        "damascus": "damas|shami\\b|shamiyeh", "rif_dimashq": "ghouta|qalamoun", "aleppo": "alepp|halabi", "idlib": "idlib", "homs": "homs", "hama": "hama\\b|hamaw",
        "latakia": "latakia", "tartus": "tart(?:o?us)|arwad", "deir_ez_zor": "deir", "raqqa": "raqqa", "al_hasakah": "jazira|jazraw|hasakah",
        "daraa": "hawran|hauran|daraa", "as_suwayda": "(?:as-)?suwayda|jabal al-arab", "quneitra": "golan|quneitra",
    }.items()
}
_MEALS_FIRST = ("main", "main_dish", "grilled_main", "seafood")


def _read_without_dishes(turn: NormalizedTurn, frame: QueryFrame) -> None:
    """No dish fits the other words: "مأكولات وائل" is a restaurant, and "I got hives after a dish" asks for no dishes."""
    _read_as(frame, parse_query_frame(turn, may_ask_for_dishes=False))


def _read_as(frame: QueryFrame, other: QueryFrame) -> None:
    other.governorate_ids = other.governorate_ids or ([frame.context_governorate] if frame.context_governorate else [])
    for field in (
        "primary_intent", "secondary_intents", "entity_resolution_type", "governorate_ids", "subject_tokens", "named_entity_candidate", "hard_constraints",
        "missing_required_slots", "needs_clarification", "confidence", "topic_recognised", "stay_wishes", "route_reason",
    ):
        setattr(frame, field, getattr(other, field))


_AT_THE_AIRPORT_RE = re.compile(r"(?<!\S)(?:(?:at|in|near|from|inside|around) )?(?:the )?(?:\S+ )?airport(?!\S)|(?<!\S)(?:(?:في|قرب|جنب|داخل|من) )?(?:بال|ال|عال|ب)?مطار(?!\S)")
# These say of a place where it is. Anything else is not read without its place: "help airport", "I am stuck at the airport"
_CAN_BE_AT_AN_AIRPORT = frozenset({"money_and_payment", "visiting_rules", "dining_discovery", "specialty_coffee", "stays"})


def _without_the_airport(turn: NormalizedTurn, frame: QueryFrame) -> Optional[NormalizedTurn]:
    """ "exchange money" of "exchange money at the airport". The answer says that nothing is on record about the airport itself."""
    text = " ".join(split_words(turn.clean_text))
    rest = _AT_THE_AIRPORT_RE.sub(" ", text).strip()
    if rest == text or not rest:
        return None
    read = process_ingress(rest)
    other = parse_query_frame(read)
    if other.entity_resolution_type == "ACTION_OR_SAFETY" or other.primary_intent not in _CAN_BE_AT_AN_AIRPORT and "service_not_on_record" not in other.hard_constraints:
        return None
    governorates = frame.governorate_ids
    _read_as(frame, other)
    frame.governorate_ids = governorates or frame.governorate_ids
    frame.hard_constraints["at_the_airport"] = True
    return read


def _retrieve_known_dishes(conn: sqlite3.Connection, frame: QueryFrame, *, limit: int) -> List[RetrievedCandidate]:
    """What the governorates in the question, or the whole country, are known for."""
    if frame.neighborhoods:
        return []
    wanted = which_dishes(frame.subject_tokens)
    return _one_of_each_in_turn([_dishes_of(conn, governorate, wanted) for governorate in frame.governorate_ids or [""]])[:limit]


def _one_of_each_in_turn(lists: List[List[RetrievedCandidate]]) -> List[RetrievedCandidate]:
    in_turn: Dict[str, RetrievedCandidate] = {}
    for row in zip_longest(*lists):
        for dish in filter(None, row):
            in_turn.setdefault(dish.slug, dish)
    return list(in_turn.values())


def retrieve_local_dishes(governorate_ids: List[str], *, db_path: Path | str = DEFAULT_DB_PATH, limit: int) -> List[RetrievedCandidate]:
    """Dishes that the records give to these governorates by name, not only to their part of the country."""
    with SyriaOfflineSearchDB(Path(db_path)) as db:
        conn = db._conn  # noqa: SLF001 - intentional internal read-only adapter reuse
        own = [[d for d in _dishes_of(conn, g, []) if d.governorate_id == g] for g in governorate_ids]
    return _one_of_each_in_turn([sorted(dishes, key=_is_no_meal) for dishes in own])[:limit]


def _is_no_meal(dish: RetrievedCandidate) -> bool:
    if dish.source_table == "dishes":
        return dish.category not in _MEALS_FIRST
    return "cuisine" not in dish.name_en.lower() and bool(re.search(r"\b(?:sweets?|desserts?|ice cream)\b", f"{dish.name_en} {dish.summary_en}", re.IGNORECASE))


def _dishes_of(conn: sqlite3.Connection, asked: str, wanted: List[str]) -> List[RetrievedCandidate]:
    """The cuisine of a governorate, then the dishes that carry its name, then others from that part of the country."""

    def fits(row: Dict[str, Any], *columns: str) -> bool:
        return not wanted or len(match_tokens(" ".join(str(row.get(c) or "") for c in columns), wanted)) == len(set(wanted))

    found: List[Tuple[int, RetrievedCandidate]] = []
    for row in map(dict, conn.execute("SELECT * FROM places WHERE category = 'food_heritage' ORDER BY id;")):
        its_own = row["governorate_id"] == asked
        # The cuisine of the coast is recorded at Latakia, and names Tartus
        if (not asked or its_own or GOVERNORATE_NAMES[asked][0] in str(row["city_ar"])) and fits(row, "name_ar", "name_en", "aliases_ar", "summary_ar", "summary_en"):
            order = ("cuisine" not in row["name_en"].lower()) + (bool(asked) and not its_own)
            found.append((order, RetrievedCandidate(  # without its position: a cuisine is nowhere on the map
                source_table="places", slug=row["slug"], name_ar=row["name_ar"], name_en=row["name_en"], category=row["category"], score=20.0,
                governorate_id=asked or row["governorate_id"], summary_ar=row["summary_ar"], summary_en=row["summary_en"],
            )))
    cuisines = [name_key(c.name_ar) for _, c in found]
    for row in map(dict, conn.execute("SELECT * FROM dishes WHERE category <> 'recipe_wasfatna' ORDER BY id;")):
        text = f"{row['name_en']} {row['description_en']}"
        origins = [g for g, names in _DISH_FROM.items() if names.search(text)]
        if asked and (row["region_cluster"] != _GOV_TO_REGION_CLUSTER[asked] or origins and asked not in origins):
            continue  # "شيش برك إدلبي" is not from Aleppo
        if not fits(row, "name_ar", "name_en", "description_ar", "description_en"):
            continue
        if any(set(name_key(row["name_ar"])) <= set(cuisine) for cuisine in cuisines):
            continue  # "حلاوة الجبن" is there already
        order = 2 + 2 * (not origins) + (row["category"] not in _MEALS_FIRST)
        found.append((order, RetrievedCandidate(
            source_table="dishes", slug=row["slug"], name_ar=row["name_ar"], name_en=row["name_en"], category=row["category"], score=20.0 - order,
            governorate_id=asked if asked in origins else origins[0] if len(origins) == 1 else "", summary_ar=row["description_ar"], summary_en=row["description_en"],
            extra={"source": row["source"], "source_url": row["source_url"]},
        )))
    return [candidate for _, candidate in sorted(found, key=lambda f: f[0])]


def _ranked_rows(
    conn: sqlite3.Connection,
    clauses: List[str],
    params: List[Any],
    limit: int,
) -> List[Dict[str, Any]]:
    """Rows of `evidence_rankings` that may be shown, best first, each place once."""
    where = " AND ".join(
        [
            *clauses,
            "confidence IN ('high', 'medium')",
            "governorate_id != 'quneitra'",
            "surface_policy IN ('eligible_top5', 'show_with_disclaimer_[تحقّق محلياً]')",
        ]
    )
    try:
        rows = conn.execute(
            f"SELECT * FROM evidence_rankings WHERE {where} ORDER BY CASE confidence WHEN 'high' THEN 0 ELSE 1 END, score DESC, rank ASC, id ASC;",
            params,
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    out: Dict[tuple[str, str], Dict[str, Any]] = {}
    for r in rows:
        # The same place is ranked in both the city list and the national list
        out.setdefault((normalize_arabic(str(r["name_ar"]), unify_teh_marbuta=True), str(r["governorate_id"])), dict(r))
    return list(out.values())[:limit]


def _ranking_note_ar(r: Dict[str, Any]) -> str:
    nb = f" ({r['neighborhood']})" if r.get("neighborhood") else ""
    rb = f" · تقييم تقديري {r['rating_bayes']:.1f}/5" if r.get("rating_bayes") else ""
    conf_lbl = "ثقة عالية" if r.get("confidence") == "high" else "ثقة متوسطة — تحقّق محلياً"
    return f"{nb} — نتيجة {r['score']:.0f}/100 ({conf_lbl}){rb}"


def _retrieve_ranked_food_places(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: int = 5,
) -> List[RetrievedCandidate]:
    """Ranked places to eat: the lists for the dish asked about, or all meal lists when none is named."""
    if frame.food_categories:
        lists = {kw for fc in frame.food_categories for kw in _RANKING_LISTS_BY_FOOD.get(fc, ())}
    else:
        lists = set(_MEAL_RANKING_LISTS)
    if not lists:
        return []
    clauses = ["category_derived = 'food_taste'", f"({' OR '.join('list_id LIKE ?' for _ in lists)})"]
    params: List[Any] = [f"%{kw}%" for kw in sorted(lists)]
    if frame.governorate_ids:
        clauses.append(f"governorate_id IN ({', '.join('?' for _ in frame.governorate_ids)})")
        params.extend(frame.governorate_ids)
    return [
        RetrievedCandidate(
            source_table="evidence_rankings",
            slug=f"{r['list_id']}_{r['rank']}",
            name_ar=str(r["name_ar"]),
            name_en=str(r.get("name_en") or ""),
            governorate_id=str(r["governorate_id"]),
            category="food_ranked",
            summary_ar=f"{r['name_ar']}{_ranking_note_ar(r)}",
            summary_en=f"Score {r['score']:.0f}/100 ({r['confidence']})",
            score=18.0 + (float(r["score"]) / 10.0),
            matched_subject_tokens=["food_ranked"],
            extra={"neighborhood": r.get("neighborhood") or ""},
        )
        for r in _ranked_rows(conn, clauses, params, limit)
    ]


def _description_for(name_ar: str, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """The record that best describes a ranked place: a verified one of that name, then any of ours, then an import."""
    wanted = normalize_arabic(name_ar, unify_teh_marbuta=True).split()
    choices = []
    for order, rec in enumerate(records):
        words = normalize_arabic(str(rec["name_ar"]), unify_teh_marbuta=True).split()
        if not set(wanted) <= set(words) and not carries_name(str(rec["name_ar"]), name_key(name_ar)):
            continue
        tier = rec["trust_tier"]
        same_name = tier == VERIFIED_TRUST_TIER and any(
            own and list(key) == wanted for key, own in record_names(str(rec["name_ar"]), str(rec["aliases_ar"] or "").split("|"))
        )
        choices.append((not same_name, tier in IMPORTED_TRUST_TIERS, len(words), order))
    return records[min(choices)[3]] if choices else {}


def _retrieve_governorate_overview(
    conn: sqlite3.Connection,
    governorate_id: str,
    limit: int = 6,
) -> List[RetrievedCandidate]:
    """The governorate's own ranked list, for "what is there in Tartus?", with descriptions where we have them."""
    rows = _ranked_rows(
        conn,
        ["(list_id = ? OR list_id LIKE ?)", "governorate_id = ?"],
        [f"gov_{governorate_id}", f"gov_{governorate_id}_top10%", governorate_id],
        2 * limit,
    )
    described = [
        dict(p)
        for p in conn.execute(
            "SELECT c.*, p.aliases_ar, p.trust_tier FROM catalog_index c "
            "LEFT JOIN places p ON c.source_table = 'places' AND p.slug = c.slug "
            "WHERE c.governorate_id = ? AND c.domain_group IN ('heritage_landmark', 'faith') AND c.summary_ar != '' "
            "ORDER BY c.source_table != 'places', c.id;",
            (governorate_id,),
        ).fetchall()
    ]
    out: List[RetrievedCandidate] = []
    for r, place in _each_place_once(conn, governorate_id, [(r, _description_for(str(r["name_ar"]), described)) for r in rows]):
        if not place and is_reference_only(governorate_id):
            # A bare score reads as a tip to go there
            continue
        out.append(
            RetrievedCandidate(
                source_table="evidence_rankings",
                slug=f"{r['list_id']}_{r['rank']}",
                name_ar=str(r["name_ar"]),
                name_en=str(r.get("name_en") or ""),
                governorate_id=governorate_id,
                category="top_place",
                summary_ar=str(place.get("summary_ar") or f"من أبرز ما في المحافظة{_ranking_note_ar(r)}"),
                summary_en=str(place.get("summary_en") or f"Among the top places here, score {r['score']:.0f}/100 ({r['confidence']})"),
                lat=place.get("lat"),
                lon=place.get("lon"),
                unesco_status=str(place.get("unesco_status") or "none"),
                unesco_year=place.get("unesco_year"),
                score=float(r["score"]) / 10.0,
                matched_subject_tokens=["top_place"],
                access_status=str(r.get("open_status") or ""),
                described_by=(str(place.get("source_table") or ""), str(place.get("slug") or "")),
            )
        )
    return out[:limit]


def _each_place_once(
    conn: sqlite3.Connection, governorate_id: str, ranked: List[Tuple[Dict[str, Any], Dict[str, Any]]]
) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
    """Without a bare score for what another entry describes. Three lists gave Bosra three of the four sights of Daraa."""
    names = [set(split_words(str(r["name_ar"]))) for r, _ in ranked]
    towns = [town.name_ar if (town := town_in_name(conn, str(r["name_ar"]), governorate_id)) else None for r, _ in ranked]
    described = {town for town, (_, place) in zip(towns, ranked) if town and place}
    return [
        entry
        for entry, name, town in zip(ranked, names, towns)
        if entry[1] or (town not in described and not any(name < other for other in names))
    ]


def _retrieve_transit_routes(
    conn: sqlite3.Connection,
    frame: QueryFrame,
    limit: int = 6,
) -> List[RetrievedCandidate]:
    scored: List[RetrievedCandidate] = []
    for line in lines_on_record(conn, frame.governorate_ids):
        found = _line_candidate(conn, line, frame)
        found.matched_subject_tokens = match_tokens(f"{line.name_ar} {line.name_en} {found.summary_ar}", frame.subject_tokens + frame.neighborhoods)
        found.score = 3.0 + 5.0 * len(found.matched_subject_tokens)
        scored.append(found)
    scored.sort(key=lambda c: -c.score)
    return scored[:limit]


def _line_candidate(conn: sqlite3.Connection, line: Line, frame: QueryFrame) -> RetrievedCandidate:
    said = {"summary_ar": line.summary(is_en=False), "summary_en": line.summary(is_en=True)}
    return _named_candidate(conn, "city_transit_routes", line.slug, frame).model_copy(update={"named_in_question": False, **said})


def _retrieve_bus_lines(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, *, limit: int, only_to_a_stop: bool = False, only_all_the_way: bool = False) -> List[RetrievedCandidate]:
    """The lines that stop where the question says, or those of the city."""
    found = find_lines(conn, turn.clean_text, frame.governorate_ids, frame.context_governorate)
    if found is None or not found.lines or only_to_a_stop and not found.asked_for or only_all_the_way and not found.is_direct:
        return []
    asks_for_a_line = bool(found.asked_for) or asks_for_all(turn.clean_text)
    frame.topic_recognised = frame.primary_intent == "city_commute" or asks_for_a_line or asks_something(turn.clean_text)
    frame.primary_intent, frame.entity_resolution_type, frame.needs_clarification = "city_commute", "CATEGORY_QUERY", False
    frame.missing_required_slots, frame.named_entity_candidate = [], None
    frame.hard_constraints["bus_lines"] = {
        "ar": [stop.name_ar for stop in found.asked_for], "en": [stop.name_en for stop in found.asked_for],
        "is_direct": found.is_direct, "on_record": len(found.lines), "names_another_place": found.names_another_place, "asks_the_fare": asks_the_fare(turn.clean_text), "asks_the_times": asks_the_times(turn.clean_text),
        "governorates": list(dict.fromkeys(line.governorate_id for line in found.lines)),
    }
    lines = [_line_candidate(conn, line, frame) for line in found.lines[:limit]]
    for line in lines:
        line.matched_subject_tokens = ["bus"]
    return lines


def _retrieve_contacts(
    db: SyriaOfflineSearchDB,
    turn: NormalizedTurn,
    frame: QueryFrame,
    limit: int = 5,
) -> List[RetrievedCandidate]:
    topic = "emergency" if frame.hard_constraints.get("emergency_service") else turn.clean_text
    rows = db.get_verified_contacts(topic=topic)
    if offices := frame.hard_constraints.get("offices"):
        rows = sorted((r for r in db.get_verified_contacts() if r["topic"] in offices), key=lambda r: offices.index(r["topic"]))
    out: List[RetrievedCandidate] = []
    for r in rows[:limit]:
        bits = [f"الرقم: {r.get('short_code','')}"]
        if r.get("whatsapp"):
            bits.append(f"واتساب: {r['whatsapp']}")
        if r.get("email"):
            bits.append(f"البريد: {r['email']}")
        out.append(
            RetrievedCandidate(
                source_table="verified_contacts",
                slug=str(r.get("slug", "")),
                name_ar=str(r.get("authority_ar", "")),
                name_en=str(r.get("authority_en", "")),
                governorate_id="nationwide",
                category="verified_contact",
                summary_ar=f"{' | '.join(bits)} — {r.get('instructions_ar','')}",
                summary_en=f"Code: {r.get('short_code','')} — {r.get('instructions_en','')}",
                score=10.0,
                matched_subject_tokens=["contact"],
                extra={"short_code": r.get("short_code", ""), "whatsapp": r.get("whatsapp", ""), "email": r.get("email", "")},
            )
        )
    return out


def _explain_word_candidates(conn: sqlite3.Connection, turn: NormalizedTurn) -> Optional[List[RetrievedCandidate]]:
    """Dictionary entries for a "what does X mean" question, or None for any other question."""
    meanings = explain_word(conn, turn.clean_text)
    if meanings is None:
        return None
    return [
        RetrievedCandidate(
            source_table=m.source_table,
            slug=m.slug,
            name_ar=m.canonical_ar,
            name_en=m.canonical_ar,
            governorate_id="nationwide",
            category="word_meaning",
            summary_ar=" — ".join(x for x in (m.meaning_en, m.note_ar) if x),
            summary_en=m.meaning_en or m.note_ar,
            score=10.0,
            matched_subject_tokens=["word_meaning"],
        )
        for m in meanings
    ]


def _retrieve_traveler_facts(
    conn: sqlite3.Connection, topics: List[str], *, about: Sequence[str] = ()
) -> List[RetrievedCandidate]:
    """Facts from `data/content/traveler_facts_v1.yaml`: those about the governorates in `about`, then those of the topics."""
    try:
        rows = {(r["topic"], r["governorate_id"]): r for r in map(dict, conn.execute("SELECT * FROM traveler_facts;"))}
    except (sqlite3.OperationalError, KeyError, IndexError):  # a pack from before there were such facts
        return []
    wanted = [*(("area_situation", g) for g in about), *((topic, "nationwide") for topic in topics)]
    return [
        RetrievedCandidate(
            source_table="traveler_facts",
            slug=fact["slug"],
            name_ar=fact["name_ar"],
            name_en=fact["name_en"],
            governorate_id=fact["governorate_id"],
            category="traveler_fact",
            summary_ar=fact["text_ar"],
            summary_en=fact["text_en"],
            score=10.0,
            matched_subject_tokens=[fact["topic"]],
            extra={
                "topic": fact["topic"],
                "checked_at": fact["checked_at"],
                "is_out_of_date": fact["expires_at"] < date.today().isoformat(),
                "source_urls": json.loads(fact["source_urls_json"]),
            },
        )
        for key in wanted
        if (fact := rows.get(key))
    ]


def _retrieve_visiting_rules(conn: sqlite3.Connection, frame: QueryFrame, named: List[RetrievedCandidate]) -> List[RetrievedCandidate]:
    """What the records say about clothes and manners there or in the whole country, and the place itself, which can be closed."""
    topics, places = frame.hard_constraints["visit_topics"], frame.hard_constraints["places_to_visit"]
    if ABOUT_TRAVEL_PAPERS.issuperset(topics):
        return _retrieve_traveler_facts(conn, topics)
    rules = visiting_rules(conn, places, [(n.governorate_id, n.name_ar) for n in named])
    # "can I take photos in the mosque and of the soldiers?"
    has_own_rules = bool(rules) and {"checkpoint", "official"}.isdisjoint(places)
    facts = _retrieve_traveler_facts(conn, fact_topics(topics, has_own_rules=has_own_rules))
    if not rules and PHOTO_FORBIDDEN.isdisjoint(places):
        frame.hard_constraints["unknown_rules"] = [t for t in topics if t != "packing" and t not in {f.extra["topic"] for f in facts}]
        rules = visiting_rules(conn, PLACES_OF_WORSHIP) if frame.hard_constraints["unknown_rules"] else []
    return [
        *facts,
        *(
            RetrievedCandidate(
                source_table="faith_sites", category=VISITING_RULES, score=10.0, slug=r.slug, name_ar=r.name_ar, name_en=r.name_en,
                summary_ar=" ".join(r.lines_ar), summary_en=" ".join(r.lines_en), extra={"lines_ar": r.lines_ar, "lines_en": r.lines_en},
            )
            for r in rules
        ),
        *named,
    ]


def _apply_governorate_spellings(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame) -> None:
    """Read the governorate from the dictionary, which knows more spellings than the router ("Swaida", "بديرالزور")."""
    for match in match_place_and_dish_names(conn, turn.clean_text):
        if (named := _WHOLE_GOVERNORATE_NAMES.get(match.canonical_ar)) is None:
            continue
        if "regions" in frame.hard_constraints and set() < set(match.matched_words) & _words_of_the_region(frame) < set(match.matched_words):
            # "عروس الساحل" is a name of Latakia
            frame.hard_constraints.pop("regions")
            frame.hard_constraints["governorate_ids"] = []
        # In "ريف الشام", the word "الشام" is not Damascus. In "Damascus and Rif Dimashq" another word is
        other_words = Counter(split_words(turn.clean_text)) - Counter(match.matched_words)
        elsewhere = {TOKEN_GOVERNORATE_ALIASES.get(form) for w in other_words for form in (w, strip_proclitic_token(w))}
        inside = {TOKEN_GOVERNORATE_ALIASES.get(w) for w in match.matched_words} - {named} - elsewhere
        # `hard_constraints` has what the question says, without the governorate that the conversation was about before
        said = [g for g in frame.hard_constraints.get("governorate_ids", []) if g not in inside]
        frame.hard_constraints["governorate_ids"] = frame.governorate_ids = said or [named]
        if said:
            continue
        frame.missing_required_slots = [s for s in frame.missing_required_slots if s != "city_or_governorate"]
        frame.needs_clarification = bool(frame.missing_required_slots)
        frame.subject_tokens = [t for t in frame.subject_tokens if not set(match.matched_words) & set(unjoined_forms(t))]
        _, *name = split_words(frame.named_entity_candidate or "") or [""]
        if name and all(set(match.matched_words) & set(unjoined_forms(w)) for w in name):
            frame.named_entity_candidate = None  # "فندق بسويدا" is any hotel there, not one called "بسويدا"
            frame.entity_resolution_type = "CATEGORY_QUERY"
        if frame.primary_intent == "general_syria" and not frame.subject_tokens:
            frame.entity_resolution_type = "LOCATION_OVERVIEW"
            frame.topic_recognised = True


def _words_of_the_region(frame: QueryFrame) -> Set[str]:
    """ "ساحل" and "الساحل" for "بالساحل"."""
    return {form for word in frame.hard_constraints.get("region_words", ()) for form in (*name_key(word), normalize_arabic(word, unify_teh_marbuta=True))}


def _apply_dictionary_names(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame) -> None:
    """Add the canonical names behind spelling variants to the frame, so search and the evidence gate use them."""
    known = {normalize_arabic(t, unify_teh_marbuta=True) for t in frame.subject_tokens}
    # The dictionary has names in Latin letters too, also those that no rule could write in Arabic
    in_latin = match_place_and_dish_names(conn, turn.latin_text) if turn.latin_text else []
    for match in [*match_place_and_dish_names(conn, turn.clean_text), *in_latin]:
        if match.canonical_ar in _WHOLE_GOVERNORATE_NAMES:
            continue  # A governorate is a filter, not the name of the place to look for
        if set(match.matched_words) <= _words_of_the_region(frame):
            continue  # "المنطقة الوسطى" is not the quarter "الوسطى"
        if PLACE_ADJECTIVES.issuperset(match.matched_words) and not PLACE_NOUNS.isdisjoint(frame.subject_tokens):
            continue  # "في فندق منيح؟": the word is in the dictionary of street words, but nobody looks for it
        frame.canonical_names.append(match.canonical_ar)
        if not frame.subject_tokens:
            continue
        for tok in normalize_arabic(match.canonical_ar).split():
            key = normalize_arabic(tok, unify_teh_marbuta=True)
            # Governorate names are already a hard filter, not a subject
            if key in known or key in _GOVERNORATE_NAME_KEYS:
                continue
            known.add(key)
            frame.subject_tokens.append(tok)


def _retrieve_named_places(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame) -> List[RetrievedCandidate]:
    """Verified `places` records that the question calls by name, so that search ranking cannot lose them."""
    slugs: List[str] = []
    for text in (turn.clean_text, *frame.canonical_names):
        slugs.extend(s for s in match_verified_places(conn, text) if s not in slugs)
    return _place_candidates(conn, slugs, frame)


def _place_candidates(conn: sqlite3.Connection, slugs: List[str], frame: QueryFrame) -> List[RetrievedCandidate]:
    out: List[RetrievedCandidate] = []
    for slug in slugs[:4]:
        r = dict(conn.execute("SELECT * FROM places WHERE slug = ?;", (slug,)).fetchone())
        if frame.governorate_ids and r["governorate_id"] not in frame.governorate_ids:
            continue
        blob = f"{r['name_ar']} {r['name_en']} {r['aliases_ar'] or ''} {r['summary_ar']}"
        out.append(
            RetrievedCandidate(
                source_table="places",
                slug=slug,
                name_ar=str(r["name_ar"] or ""),
                name_en=str(r["name_en"] or ""),
                governorate_id=str(r["governorate_id"] or ""),
                category=str(r["category"] or ""),
                summary_ar=str(r["summary_ar"] or ""),
                summary_en=str(r["summary_en"] or ""),
                lat=r["lat"],
                lon=r["lon"],
                unesco_status=str(r["unesco_status"] or "none"),
                unesco_year=r["unesco_year"],
                score=30.0,
                matched_subject_tokens=match_tokens(blob, frame.subject_tokens),
                aliases_ar=str(r["aliases_ar"] or ""),
                trust_tier=str(r["trust_tier"] or ""),
                named_in_question=True,
            )
        )
    return out


def _name_in(cand: RetrievedCandidate, texts: List[str]) -> tuple[int, bool]:
    """Words of the longest name of this record that one of the texts contains, and whether it is its own name."""
    names = record_names(cand.name_ar, cand.other_names)
    return max(((len(key), own) for key, own in names if any(find_name(key, t) for t in texts)), default=(0, False))


def _named_first(
    named: List[RetrievedCandidate], others: List[RetrievedCandidate], frame: QueryFrame, query_text: str
) -> List[RetrievedCandidate]:
    """Put the named places first, after any record that is closer to the question.

    "متحف أفاميا" and "نجارة النواعير" ask for the museum and the craft, not for the site they also name.
    """
    if not named:
        return others
    asked = [query_text, *frame.canonical_names]
    # Two letters are an article ("el", "al"), not a word of a name
    asked_words = [w for w in match_tokens(query_text, frame.subject_tokens) if len(w) >= 3]

    def words_in_name(c: RetrievedCandidate) -> int:
        return len(match_tokens(" ".join([c.name_ar, c.name_en, *c.other_names]), asked_words))

    best_name = max(_name_in(c, asked) for c in named)
    most_words = max(map(words_in_name, named))
    closer = [
        c for c in others
        if _name_in(c, asked) > best_name or (words_in_name(c) > most_words and not c.is_imported)
    ]
    return _dedup_candidates([*closer, *named, *(c for c in others if c not in closer)])


def _name_rank(cand: RetrievedCandidate, frame: QueryFrame, query_text: str) -> tuple[int, int, int, int]:
    """Lower is closer to the name asked for.

    In order: the longest name found; a record's own name, then an alias, then a name that only contains it
    ("مسجد كذا في بصرى" for "بصرى"); our own records before imported ones; the fewest other words around it.
    """
    length, is_own = _name_in(cand, [query_text, *frame.canonical_names])
    ranks = [(-length, 0 if is_own else 1, int(cand.is_imported), 0)] if length else []
    words = normalize_arabic(cand.name_ar, unify_teh_marbuta=True).split()
    name_text = " ".join(words)
    for canonical in frame.canonical_names:
        wanted = normalize_arabic(canonical, unify_teh_marbuta=True).split()
        if all(w in name_text for w in wanted):
            ranks.append((-len(wanted), 2, int(cand.is_imported), max(0, len(words) - len(wanted))))
    return min(ranks, default=_NO_NAME_MATCH)


def _is_about_transport(question: str, frame: QueryFrame) -> bool:
    """Otherwise the bus lines come after every other record: "is the museum open?" is not about the line to a museum."""
    return frame.primary_intent in ("city_commute", "intercity_transit") or names_a_bus(question)


def _relevance_order(frame: QueryFrame, query_text: str):
    """Sort key: the exact name asked for (sights before other records), then matched words, then score."""

    def key(c: RetrievedCandidate) -> tuple[Any, ...]:
        name_rank = _name_rank(c, frame, query_text)
        kind = _RECORD_KIND_ORDER.get(c.source_table, 2) if name_rank != _NO_NAME_MATCH else 0
        is_beside_the_point = c.source_table == "city_transit_routes" and not _is_about_transport(query_text, frame)
        return (is_beside_the_point, name_rank, kind, -len(c.matched_subject_tokens), c.is_imported, -c.score, c.slug)

    return key


def _find_name(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame) -> Optional[NameMatch]:
    """The record name in the question. Emergencies, complaints, money and questions about a word are not about a place."""
    if frame.entity_resolution_type == "ACTION_OR_SAFETY" or frame.primary_intent == "money_and_payment" or explain_word(conn, turn.clean_text) is not None:
        return None
    find = partial(
        find_named_records, conn, turn.clean_text, match_place_and_dish_names(conn, turn.clean_text), frame.subject_tokens
    )
    stays = frame.primary_intent in ("stays", "medical_wellness")
    match = find(stays=stays)
    if match is None or not match.is_whole_question:
        # A hotel whose name does not sound like one, or the reverse ("Big 5")
        other = find(stays=not stays)
        if other and other.is_whole_question and other.is_exact:
            return other
        middle = find(stays=stays, inner=True) if frame.subject_tokens else None
        if middle and middle.is_whole_question:
            return middle
    shared = find_shared_word(conn, turn.clean_text, frame.subject_tokens)
    # "سوق الشهبا" is a market in Aleppo, "سوق شهبا" one in the town of Shahba
    if shared and (match is None or match.covered_words == 1 or match.spells_differently(shared.words[0])):
        return shared
    return match


def _settle_governorate(frame: QueryFrame, match: NameMatch) -> List[str]:
    """Set the governorate the question means, and give the governorates of the name to answer with.

    The rest of the question decides, then the conversation. If both are silent, every governorate with that name counts.
    `frame.same_name_governorates` lists them all, so that the answer never picks one silently.
    """
    known = match.governorates
    if match.named_governorates:
        chosen = [g for g in match.named_governorates if g in known]
        if chosen:
            # Drops a governorate that only the name suggested: "قصر العظم بحماة" is not about Damascus
            frame.governorate_ids = list(match.named_governorates)
        return [g for g in chosen if g in match.records]
    suggested = [g for g in known if g in frame.governorate_ids]
    if len(match.words) == 1 and not match.is_whole_question and not (suggested and len(known) > 1):
        return []  # "أكلات حلبية" is about food from Aleppo, not about the site Halabiye
    if frame.context_governorate in known:
        chosen = [frame.context_governorate]
    elif match.covered_words == 1:
        chosen = [g for g in match.likeliest if g in suggested] or [g for g in match.likeliest if g in match.records]
    elif match.is_exact or not frame.governorate_ids:
        chosen = known
    else:
        # A part of the name can suggest another place: "شاطئ الحميدية" is not the souq in Damascus
        chosen = suggested or (known if match.is_whole_question else [])
    is_that_hotel = frame.primary_intent == "stays" and match.names_a_hotel and match.is_exact  # "price of Park Hotel"
    about_a_place = match.is_whole_question or is_that_hotel or frame.primary_intent in _ABOUT_A_PLACE_INTENTS
    if len(chosen) > 1 and not about_a_place:
        # Food, a room or a bus near the place: one city, and the answer says that there are others
        chosen = [g for g in chosen if g in suggested] or chosen[:1]
    if chosen:
        frame.governorate_ids = list(chosen)
        frame.same_name_governorates = known if len(known) > 1 else []
    return [g for g in chosen if g in match.records] if about_a_place else []


def _named_record(conn: sqlite3.Connection, match: NameMatch, governorate: str, frame: QueryFrame) -> RetrievedCandidate:
    record = match.records[governorate]
    return _named_candidate(conn, record.table, record.slug, frame)


def _named_candidate(conn: sqlite3.Connection, table: str, slug: str, frame: QueryFrame) -> RetrievedCandidate:
    row = conn.execute(
        "SELECT c.*, p.aliases_ar, p.trust_tier FROM catalog_index c "
        "LEFT JOIN places p ON c.source_table = 'places' AND p.slug = c.slug WHERE c.source_table = ? AND c.slug = ?;",
        (table, slug),
    ).fetchone()
    candidate = _catalog_candidate(dict(row), frame, score=30.0)
    candidate.named_in_question = True
    return candidate


_PLACES_TO_EAT_INTENTS = ("dining_discovery", "specialty_coffee", "evening_culture")
_SPA = {"spa", "سبا", "وسبا"}
_PLACES_NEAR_A_HOTEL = (*_PLACES_TO_EAT_INTENTS, "city_commute", "intercity_transit")
# A question about food, a room or a plan stays one, also when it says where the trip begins and ends
_NOT_ABOUT_A_ROAD = (
    "dining_discovery", "specialty_coffee", "evening_culture", "stays", "trip_planning", "cultural_music_events",
    "medical_wellness", "complaints_audit", "official_contacts", "money_and_payment", "out_of_scope",
)


def _retrieve_road(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, *, limit: int) -> List[RetrievedCandidate]:
    """The recorded road between the two places of the question, and the bus stations where it begins."""
    if frame.primary_intent in _NOT_ABOUT_A_ROAD or frame.entity_resolution_type == "ACTION_OR_SAFETY":
        return []
    crossing = find_crossing_question(conn, turn.clean_text)
    question = crossing or find_road_question(conn, turn.clean_text)
    if frame.primary_intent == "is_it_safe" and (crossing and crossing.is_unknown or isinstance(question, RoadQuestion) and question.abroad):
        return []  # "safest crossing", "is it safe from Turkey to Aleppo"
    beside = None
    if question is None or isinstance(question, RoadQuestion) and not (question.start and question.end or question.abroad or question.region):
        if off_the_roads := _place_off_the_roads(conn, turn, frame):
            question, beside = _road_to_the_town_beside(conn, off_the_roads) or (question, None)
            if question is None:
                return _place_without_a_road(conn, off_the_roads, frame)
        elif question is None and (goal := name_of_the_goal(turn.clean_text)):
            as_typed = name_of_the_goal(turn.misspelled_text or "")  # "Hadar" was read as "Hader"
            homes = _governorates_with_a(conn, as_typed or goal, frame) or _closed_areas_with_a_village_like(conn, goal, frame)
            if any(is_reference_only(g) for g in homes | set(frame.governorate_ids)):
                return []  # Hadar is a village in Quneitra, not only Al-Hader in Hama
            question, beside = _roads_to_the_town_nearest_to(conn, goal, frame, homes) or (None, None)
            if question is None or beside:
                lines, asked = _lines_to_the_goal(conn, turn, goal, frame, homes, beside, limit=limit)
                if lines and (question is None or beside["is_in_town"] and question.end.id == beside["governorate_id"]):  # "how do I get to Mezzeh?"
                    for field in type(frame).model_fields:
                        setattr(frame, field, getattr(asked, field))
                    return [*lines[: limit - 1], *_record_of_the_place(conn, split_words(asked.hard_constraints["bus_lines"]["ar"][0]) if beside is None else goal, beside, [line.governorate_id for line in lines], frame)[:1]]
                if lines:  # the line from Al-Zabadani to Bloudan
                    beside["lines"] = [(line.name_ar, line.name_en) for line in lines[:_MAX_LINES_NAMED]]
                    beside["stop_ar"], beside["stop_en"] = (asked.hard_constraints["bus_lines"][key][0] for key in ("ar", "en"))  # not on Arwad, but at the ferry
        elif question and question.may_be_a_line and (buses := _retrieve_bus_lines(conn, turn, frame, limit=limit, only_to_a_stop=True)):
            return buses
    if question is None:
        return []
    if isinstance(question, RoadQuestion) and question.abroad:
        crossing = CrossingQuestion(question.start, question.end, question.abroad)
    if crossing:
        kind = "abroad"
        guide = conn.execute("SELECT * FROM transit_and_crossings WHERE category = 'border_crossings';").fetchall()
        here = next((p for p in places_with_a_road(conn) if p.id == frame.context_governorate), None)
        found = [_crossing_candidate(conn, c) for c in crossings_for(conn, crossing, here)]
        found += [
            RetrievedCandidate(
                source_table="transit_and_crossings", slug=r["slug"], name_ar=r["name_ar"], name_en=r["name_en"],
                governorate_id="nationwide", category=r["category"], score=9.0,
                summary_ar=f"{r['details_ar']} {r['reference_url']}", summary_en=f"{r['details_en']} {r['reference_url']}",
            )
            for r in guide
        ]
        asked = [p.governorate_id for p in (question.start, question.end) if p] or (frame.governorate_ids if crossing.is_unknown else [])
        frame.hard_constraints["crossings"] = {
            "called": len(crossing.called), "country": crossing.country, "may_come_by_air": crossing.may_come_by_air, "leaves_syria": crossing.leaves_syria, "is_unknown": crossing.is_unknown,
        }
    elif question.region:
        kind = "to" if not (question.start or question.end) else "region"
        found = [_road_candidate(way) for way in _roads_of_a_region(conn, question)]
        asked = [p.governorate_id for p in (*question.region, question.start, question.end) if p]
    elif question.end is None:
        kind = "towns" if question.asks_for_towns else "from"
        found = [_road_candidate(way) for way in (towns_near if question.asks_for_towns else roads_from)(conn, question.start)]
        asked = [question.start.governorate_id]
    elif question.start and (way := find_way(conn, question.start, question.end)):
        kind = "between"
        found = [_road_candidate(way), *(_station_candidate(conn, t["slug"]) for t in departure_terminals(conn, way))]
        asked = way.governorates
    elif (question.start or question.names_a_start) and (buses := _retrieve_bus_lines(conn, turn, frame, limit=limit, only_to_a_stop=True, only_all_the_way=True)):
        return buses  # "from Jaramana to Damascus" is no road between two cities
    else:
        kind = "unrecorded" if question.start or question.names_a_start else "to"
        found = [_road_candidate(way) for way in roads_to(conn, question.end)]
        asked = [p.governorate_id for p in (question.start, question.end) if p]
        if question.start:
            frame.hard_constraints["straight_km"] = round(question.start.straight_km(question.end))
    if not found:
        return []
    if question.end:
        # Its closure, damage and dangers belong on the answer about the way there
        found[1:1] = _record_of_the_place(conn, beside["called"], beside, [beside["governorate_id"]], frame) if beside and not beside["is_start"] else _place_candidates(conn, match_verified_places(conn, question.end.name_ar)[:1], _without_governorates(frame) if beside else frame)
    frame.road = kind
    frame.primary_intent = "intercity_transit"
    frame.entity_resolution_type = "ROUTE_OR_PLAN"
    frame.governorate_ids = list(dict.fromkeys(asked))
    frame.neighborhoods = []
    frame.named_entity_candidate = None
    frame.missing_required_slots = []
    frame.needs_clarification = False
    if crossing:
        frame.topic_recognised = not crossing.is_unknown and (crossing is question or not says_something_else_too(conn, turn.clean_text))
    else:
        frame.topic_recognised = not says_something_else_too(conn, turn.clean_text, beside.pop("called") if beside else ())
    frame.route_reason = f"road:{kind}"
    if beside:
        frame.hard_constraints["beside_the_road"] = beside
        frame.governorate_ids = list(dict.fromkeys([*frame.governorate_ids, beside.pop("governorate_id")]))
    return found


class _OffTheRoads(NamedTuple):
    """Jaramana, which no road on record leads to, in "from Homs to Jaramana"."""

    city: Place  # the other end
    begins_in_the_city: bool
    spot: Spot
    called: List[str]  # the words of the question for the spot


def _place_without_a_road(conn: sqlite3.Connection, off_the_roads: _OffTheRoads, frame: QueryFrame) -> List[RetrievedCandidate]:
    """What is on record about Serjilla, for "from Damascus to Serjilla"."""
    spot = off_the_roads.spot
    found = _place_candidates(conn, match_verified_places(conn, spot.name_ar)[:1], _without_governorates(frame))
    if not found or not off_the_roads.begins_in_the_city:
        return []
    frame.hard_constraints["no_road_to"] = {"ar": spot.name_ar, "en": spot.name_en}
    frame.primary_intent, frame.entity_resolution_type, frame.topic_recognised = "general_syria", "NAMED_ENTITY", True
    frame.governorate_ids, frame.needs_clarification, frame.missing_required_slots = [spot.governorate_id], False, []
    return found


def _roads_of_a_region(conn: sqlite3.Connection, question: RoadQuestion) -> List[RoadAnswer]:
    """One to each of its cities, or from each, or the two best-known to each when the other end is not said."""
    if question.start:
        ways = [find_way(conn, question.start, city) for city in question.region]
    elif question.end:
        ways = [find_way(conn, city, question.end) for city in question.region]
    else:
        ways = [way for city in question.region for way in roads_to(conn, city)[:2]]
    return [way for way in ways if way]


def _without_governorates(frame: QueryFrame) -> QueryFrame:
    """The question names where the way begins, and the other end is somewhere else."""
    return frame.model_copy(update={"governorate_ids": []})


def _place_off_the_roads(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame) -> Optional[_OffTheRoads]:
    one = one_end_of_the_way(conn, turn.clean_text)
    name = name_of_the_other_end(turn.clean_text, one.place) if one else []
    if name:
        _governorates_with_a(conn, name, frame)
    def is_far_enough(lat: float, lon: float) -> bool:
        return one.place.straight_km(one.place._replace(lat=lat, lon=lon)) > IN_THE_PLACE_KM  # "from Damascus to Mount Qasioun" stays in the city

    spot = _spot_called(conn, frame, name, is_far_enough) if name else None
    return _OffTheRoads(one.place, one.role == "start", spot, name) if spot else None


def _governorates_with_a(conn: sqlite3.Connection, name: List[str], frame: QueryFrame) -> Set[str]:
    """Where the dictionary knows a town or quarter of this name. An answer about Umm Batna begins with the warning for Quneitra."""
    written = [["في", *name]] if not name[0].isascii() else [["in", *name], ["in", "al", *name]]  # "the way to Al-Nahda" left only "nahda"
    places = [place for words in written for place in match_place_and_dish_names(conn, " ".join(words))]
    others = set(name) - _STREET_OR_QUARTER - {"island", "town", "جزيره", "بلده"}
    homes = {g for place in places if place.is_place and others <= set(place.matched_words) for g in governorates_called(conn, place, with_what_it_is_not=False)}
    if homes and all(is_reference_only(g) for g in homes):
        frame.hard_constraints["areas"] = sorted(homes.union(frame.hard_constraints.get("areas", ())))
    return homes


def _closed_areas_with_a_village_like(conn: sqlite3.Connection, name: List[str], frame: QueryFrame) -> Set[str]:
    """Quneitra for "Hader" and "Hadr", which are also ways to write Hadar."""
    called = _without_vowels(" ".join(name))
    villages = conn.execute("SELECT canonical_en, governorate_id FROM syrian_lexicon WHERE target_table = 'places' AND category = 'neighborhood_nickname';")
    areas = {g for name_en, g in villages if len(called.strip()) >= 3 and is_reference_only(g) and _without_vowels(name_en) == called}
    if areas:
        frame.hard_constraints["areas"] = sorted(areas.union(frame.hard_constraints.get("areas", ())))
    return areas


def _lines_to_the_goal(
    conn: sqlite3.Connection, turn: NormalizedTurn, name: List[str], frame: QueryFrame, homes: Set[str], beside: Optional[Dict[str, Any]], *, limit: int
) -> Tuple[List[RetrievedCandidate], QueryFrame]:
    """The bus lines that stop there, but not those of Al-Karama in Hama for Akrama, which is in Homs.

    The answer says in which other governorates the name exists.
    """
    a_ride = turn.model_copy(update={"clean_text": f"{'bus to' if name[0].isascii() else 'باص على'} {' '.join(name)}"})
    asked = frame.model_copy(deep=True)
    lines = _retrieve_bus_lines(conn, a_ride, asked, limit=limit, only_to_a_stop=True, only_all_the_way=True)
    cities, areas = {area_of_the_lines(line.governorate_id) for line in lines}, {area_of_the_lines(g) for g in homes}
    is_elsewhere = areas and len(cities) == 1 and not cities & areas  # with lines in several cities the answer asks for the city
    if not lines or is_elsewhere or beside and _is_the_city_itself(name, asked.hard_constraints["bus_lines"]["ar"][0]):
        return [], asked
    if not beside:
        same = find_named_records(conn, " ".join(name), match_place_and_dish_names(conn, " ".join(name)), name, stays=False)
        stop = [w for w in split_words(asked.hard_constraints["bus_lines"]["ar"][0]) if w not in _STREET_OR_QUARTER]
        also = {*homes, *_governorates_with_a(conn, stop, frame.model_copy(deep=True)), *(same.governorates if same else ()), *(g for _, (_, _, g) in _sights_called(conn, [stop], GOVERNORATE_NAMES))} if stop else homes
        asked.same_name_governorates = list(dict.fromkeys([*(line.governorate_id for line in lines), *(g for g in GOVERNORATE_NAMES if g in also)]))
    return lines, asked


def _is_the_city_itself(name: List[str], stop: str) -> bool:
    """True when the stop is "حلب الجديدة", the new part of the city, for the quarter "الجديدة بحلب"."""
    said = [w[1:] for w in name[1:] if w.startswith("ب") and is_governorate([w[1:]])]
    return any(w in split_words(stop) and w not in split_words(" ".join(name)) for w in said)


def _record_of_the_place(conn: sqlite3.Connection, name: List[str], beside: Optional[Dict[str, Any]], governorates: Collection[str], frame: QueryFrame) -> List[RetrievedCandidate]:
    """What is known about the sight itself, best record first: that the temple of Ain Dara was destroyed, that a castle is closed."""
    around = {g for g in GOVERNORATE_NAMES if area_of_the_lines(g) in {area_of_the_lines(x) for x in governorates}}
    frame = _without_governorates(frame)
    verified = [r for r in _place_candidates(conn, match_verified_places(conn, beside["name_ar"]), frame) if r.governorate_id in around] if beside else []
    for record in verified:
        record.named_in_question = True
    names = [split_words(BRACKETS_RE.sub("", beside[key])) for key in ("name_ar", "name_en")] if beside else []
    exact, others = ([_named_candidate(conn, table, slug, frame) for is_exact, (table, slug, _) in _sights_called(conn, called, around) if is_exact == wanted] for called, wanted in (([name], True), ([name, *names], False)))
    shared = [r for r in verified if _is_one_of_its_places(name, r)]  # "Tell Mozan & Tell Brak"
    found = {r.slug: r for r in (*exact[:1], *(r for r in verified if r not in shared), *exact, *others, *shared)}
    return list(found.values())[:_MAX_RECORDS_OF_A_PLACE]


def _sights_called(conn: sqlite3.Connection, names: List[List[str]], governorates: Collection[str]) -> List[Tuple[bool, Tuple[str, str, str]]]:
    """Table, slug and governorate of the sights with one of these names, and if it is the whole name: "the citadel" is the one of Aleppo, of Damascus, of Homs and of Hama."""
    marks, tables = ",".join("?" * len(governorates)), ",".join("?" * len(SIGHT_TABLES))
    rows = conn.execute(f"SELECT source_table, slug, governorate_id, name_ar, name_en FROM catalog_index WHERE governorate_id IN ({marks}) AND source_table IN ({tables}) ORDER BY source_table != 'places', slug;", [*governorates, *SIGHT_TABLES]).fetchall()
    called = [{w.removeprefix("ال") for w in name} for name in names if name]
    found: List[Tuple[bool, Tuple[str, str, str]]] = []
    for table, slug, governorate, *its_names in rows:
        city = {w.removeprefix("ال") for w in split_words(" ".join(GOVERNORATE_NAMES[governorate]))} | {"of"}
        for own in ({w.removeprefix("ال") for w in split_words(BRACKETS_RE.sub("", text or ""))} for text in its_names):
            if any(words <= own and (len(words) > 1 and len(own) <= len(words) + 1 or city >= own - words) for words in called):
                found.append((own in called, (table, slug, governorate)))
                break
    return found


def _roads_to_the_town_nearest_to(conn: sqlite3.Connection, name: List[str], frame: QueryFrame, homes: Set[str]) -> Optional[Tuple[RoadQuestion, Optional[Dict[str, Any]]]]:
    """The roads to Al-Zabadani, for "how do I get to Bloudan?"."""
    readings = [name, *([rest, *name[1:]] for _, rest in without_joined_letters(name[0]))]  # "عالمزة"
    name, spot = next(((words, found) for words in readings if (found := _spot_called(conn, frame, words, lambda lat, lon: True))), (name, None))
    if spot is None or homes and {area_of_the_lines(g) for g in homes} != {area_of_the_lines(spot.governorate_id)}:
        return None  # Al-Jdeideh is a quarter of Aleppo and a town near Damascus
    same = find_named_records(conn, " ".join(name), match_place_and_dish_names(conn, " ".join(name)), name, stays=False)
    if same and len({area_of_the_lines(g) for g in same.governorates}) > 1 and spot.governorate_id not in (*same.named_governorates, frame.context_governorate):
        return None  # Azm Palace is in Damascus and in Hama
    if (town := town_nearest_to(conn, spot.lat, spot.lon, spot.governorate_id)) is None:
        return None
    if spot.is_town and town[1] < 1.0:
        return RoadQuestion(None, town[0]), None  # "directions to Maaloula"
    return RoadQuestion(None, town[0]), _beside_the_town(spot, *town, is_start=False, called=name)


def _spot_called(conn: sqlite3.Connection, frame: QueryFrame, name: List[str], is_far_enough: Callable[[float, float], bool]) -> Optional[Spot]:
    """The town or sight with this whole name, when only one place has it and the guide may send travelers there."""
    other_end = f"{'in' if name[0].isascii() else 'في'} {' '.join(name)}"  # "from Homs to …" would read as a place in Homs
    places = match_place_and_dish_names(conn, other_end)
    for found in find_spots(conn, other_end, places, (), None, []):
        if not is_far_enough(found.spot.lat, found.spot.lon) or found.spot.is_town and not _STREET_OR_QUARTER.isdisjoint(name):
            return None  # "شارع تل أبيض" is in Raqqa
        if set(name) <= set(found.name) and not found.governorates[1:] and not is_reference_only(found.spot.governorate_id) and not _is_elsewhere_too(conn, found.spot):
            return found.spot
    records = [r for r in _place_candidates(conn, match_verified_places(conn, " ".join(name)), _without_governorates(frame)) if r.lat is not None and r.lon is not None]
    if records and (not _are_all_of_its_name(conn, name, records[0]) or _is_one_of_its_places(name, records[0])):
        return None
    if records and not is_reference_only(records[0].governorate_id) and is_far_enough(records[0].lat, records[0].lon):  # "صيدنايا" is the convent, and stands for its governorate too
        r = records[0]
        return Spot(r.name_ar, r.name_en, r.governorate_id, r.lat, r.lon)
    return None


def _groups_of_places(name: str) -> List[List[str]]:
    """[["Dead Cities"], ["Serjilla", "Al-Bara"]] for "Dead Cities (Serjilla & Al-Bara)", but "Al-Malikiyah (Derik)" is one place."""
    groups: List[List[str]] = []
    for i, text in enumerate(re.split(r"[()]", name)):
        parts = [part for side in re.split(r"\s[–—-]\s", text) for part in [_AND_ANOTHER_PLACE_RE.split(side)]]
        if i % 2 and len(parts) == len(parts[0]) == 1:
            groups[-1][-1] += f" {text}"
        else:
            groups += parts
    return groups


def _is_one_of_its_places(words: List[str], record: RetrievedCandidate) -> bool:
    """Al-Malikiyah in "Qamishli, Khabur Basin & Al-Malikiyah": the position of the record is that of Qamishli."""
    readings = [{w.removeprefix("ال") for w in (first, *words[1:])} for first in (words[0], *(rest for _, rest in without_joined_letters(words[0])))]  # "للمالكية"
    places = [[{w.removeprefix("ال") for w in split_words(part)} for part in parts] for name in (record.name_ar, record.name_en) for parts in _groups_of_places(name)]
    return any(asked <= part for asked in readings for _, *others in places for part in others) and not any(asked <= first for asked in readings for first, *_ in places)


def _are_all_of_its_name(conn: sqlite3.Connection, words: List[str], record: RetrievedCandidate) -> bool:
    """Not "اخدوه" of "اخدوه من حمص لصيدنايا"."""
    aliases = conn.execute("SELECT aliases_ar FROM places WHERE slug = ?;", (record.slug,)).fetchone()
    its_words = {w.removeprefix("ال") for w in split_words(f"{record.name_ar} {record.name_en} {aliases[0] if aliases else ''}")}
    return all(w.removeprefix("ال") in its_words or any(rest.removeprefix("ال") in its_words for _, rest in without_joined_letters(w)) or w.isascii() and not is_plain_english(w) for w in words)


def _is_elsewhere_too(conn: sqlite3.Connection, spot: Spot) -> bool:
    """Al-Qusour is a quarter of Idlib and one of Deir ez-Zor, where the records write "Al-Qusur"."""
    names = conn.execute("SELECT name_ar, name_en FROM catalog_index WHERE governorate_id NOT IN (?, 'nationwide') AND source_table != 'city_transit_routes';", (spot.governorate_id,))
    if not spot.name_ar.isascii():
        return any(spot.name_ar.removeprefix("حي ") in name_ar for name_ar, _ in names)
    called = _without_vowels(spot.name_en)
    return any(called in _without_vowels(name_en) for _, name_en in names)


def _without_vowels(name: str) -> str:
    return " ".join(["", *filter(None, (re.sub(r"[aeiou]", "", w) for w in split_words(name))), ""])


_IN_TOWN_KM = 4.0
_MAX_LINES_NAMED = 3
_MAX_SHOWN = 4  # an answer names no more records than this
_MAX_RECORDS_OF_A_PLACE = 3
_MAX_HOMES_OF_A_TOWN = 2  # Al-Qusour is a quarter of three cities, and the facts of each are long
_STREET_OR_QUARTER = set(split_words("شارع حي ساحة دوار street quarter square roundabout neighborhood neighbourhood"))
_AND_ANOTHER_PLACE_RE = re.compile(r"\s*[,،&/]\s*|\s+and\s+|\s+و(?=\w)")


def _road_to_the_town_beside(conn: sqlite3.Connection, off_the_roads: _OffTheRoads) -> Optional[Tuple[RoadQuestion, Dict[str, Any]]]:
    """The road from Homs to Damascus, for Jaramana."""
    city, is_start, spot, called = off_the_roads
    if (town := town_beside(conn, spot.lat, spot.lon, other_end=city)) is None:
        return None
    place, km = town
    return RoadQuestion(city, place) if is_start else RoadQuestion(place, city), _beside_the_town(spot, place, km, is_start=not is_start, called=called)


def _beside_the_town(spot: Spot, town: Place, km: float, *, is_start: bool, called: List[str]) -> Dict[str, Any]:
    return {
        "name_ar": spot.name_ar, "name_en": spot.name_en, "governorate_id": spot.governorate_id, "town_ar": town.name_ar, "town_en": town.name_en, "km": round(km), "is_start": is_start, "called": called,
        "is_in_town": km < (_IN_TOWN_KM if spot.governorate_id == town.id else 1.0),
    }


def _road_candidate(way: RoadAnswer) -> RetrievedCandidate:
    return RetrievedCandidate(
        source_table="inter_city_corridors",
        slug=way.roads[0].slug if way.roads else "-".join(p.id for p in way.stops),
        name_ar=way.name(is_en=False),
        name_en=way.name(is_en=True),
        governorate_id="nationwide",
        category="road",
        summary_ar=way.text(is_en=False),
        summary_en=way.text(is_en=True),
        score=20.0,
        passes_through=way.governorates,
        # The stations are those of the first corridor, which can end before the place that was asked for
        extra={"first_leg_ar": f"إلى {way.stops[1].name_ar}", "first_leg_en": f"to {way.stops[1].name_en}"},
    )


_RESTRICTED = (
    "⚠️ هذا المعبر مقيّد بحسب سجلاتي، فلا تبنِ رحلتك عليه قبل أن تؤكّد جهة رسمية أنه مفتوح للمسافرين.",
    "⚠️ My records mark this crossing as restricted. Do not plan your trip through it before an official source confirms that it is open to travelers.",
)


def _crossing_candidate(conn: sqlite3.Connection, crossing: Crossing) -> RetrievedCandidate:
    if crossing.place is None:
        station = _station_candidate(conn, crossing.slug)
        if crossing.is_restricted:
            station.summary_ar, station.summary_en = f"{_RESTRICTED[0]} {station.summary_ar}", f"{_RESTRICTED[1]} {station.summary_en}"
        return station
    name_ar, name_en, summary_ar, summary_en = crossing.place
    return RetrievedCandidate(
        source_table="places", slug=crossing.slug, name_ar=name_ar, name_en=name_en, governorate_id=crossing.governorate_id, category=BORDER_CROSSING,
        summary_ar=summary_ar, summary_en=summary_en, lat=crossing.lat, lon=crossing.lon, score=9.5,
    )


def _station_candidate(conn: sqlite3.Connection, slug: str) -> RetrievedCandidate:
    row = dict(conn.execute("SELECT * FROM pullman_terminals WHERE slug = ?;", (slug,)).fetchone())
    return RetrievedCandidate(
        source_table="pullman_terminals",
        slug=slug,
        name_ar=str(row["name_ar"]),
        name_en=str(row["name_en"]),
        governorate_id=str(row["governorate_id"]),
        category=str(row["terminal_type"]),
        summary_ar=str(row["contextual_header_ar"] or ""),
        summary_en=str(row["contextual_header_en"] or ""),
        lat=row["lat"],
        lon=row["lon"],
        score=10.0,
    )




class DayOfPlan(BaseModel):
    """One day of a travel plan with the places to see, "morning" to "evening", and where to eat."""

    number: int
    governorate_id: str
    parts: Dict[str, List[RetrievedCandidate]]
    back_in_daylight: bool


def retrieve_days_of_plan(slug: str, frame: QueryFrame, *, db_path: Path | str = DEFAULT_DB_PATH) -> List[DayOfPlan]:
    """The places of each day with their condition and dangers."""
    with SyriaOfflineSearchDB(Path(db_path)) as db:
        conn = db._conn  # noqa: SLF001 - intentional internal read-only adapter reuse
        days = [
            DayOfPlan(number=day.number, governorate_id=day.governorate, parts={part: [_catalog_record(conn, place, frame) for place in places] for part, places in day.parts.items()}, back_in_daylight=day.back_in_daylight)
            for plan in plans_for(conn, []) if plan.slug == slug for day in plan.each_day
        ]
        places = [place for day in days for part in day.parts.values() for place in part]
        _mark_what_is_outside_the_city(conn, places)
        for day in days:
            _say_how_far_from_the_city_of_the_day(conn, day)
        add_dangers_around(conn, places)
    _with_facts(places, db_path)
    return days


def _say_how_far_from_the_city_of_the_day(conn: sqlite3.Connection, day: DayOfPlan) -> None:
    """Bosra on a day in Damascus, and the corniche of Latakia in the evening of a day in Homs."""
    city, (arabic, english) = city_of(conn, day.governorate_id), GOVERNORATE_NAMES[day.governorate_id]
    for stop in (stop for part in day.parts.values() for stop in part if stop.governorate_id != day.governorate_id):
        there_ar, there_en = GOVERNORATE_NAMES[stop.governorate_id]
        if city is not None and stop.lat is not None and stop.lon is not None:
            km = round(city.km_to(stop.lat, stop.lon))
            there_ar, there_en = f"{there_ar}، نحو {km} كم من مدينة {arabic}", f"{there_en}, about {km} km from {english} city"
            stop.extra["says_how_far"] = True
        stop.extra |= {"outside_ar": there_ar, "outside_en": there_en}


def _catalog_record(conn: sqlite3.Connection, slug: str, frame: QueryFrame) -> RetrievedCandidate:
    (table,) = conn.execute("SELECT source_table FROM catalog_index WHERE slug = ?;", (slug,)).fetchone()
    return _named_candidate(conn, table, slug, frame)


def _the_plan_of_this_name(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame) -> List[RetrievedCandidate]:
    """ "Express Inland Spine", which a list of plans has named before."""
    plan = plan_called(conn, turn.clean_text)
    if plan is None:
        return []
    trip = TripQuestion(PLAN, days=plan.days, day_by_day=True)
    frame.hard_constraints["trip"] = {**trip._asdict(), "where": [], "goes_to_all": True, "of_a_region": False, "recorded_months": plan.months, "days_of": plan.slug}
    frame.entity_resolution_type, frame.topic_recognised = "ROUTE_OR_PLAN", True
    return [_plan_candidate(plan)]


def _plan_candidate(p: TravelPlan) -> RetrievedCandidate:
    return RetrievedCandidate(
        source_table="multi_day_itineraries", slug=p.slug, name_ar=p.name_ar, name_en=p.name_en, governorate_id="nationwide", category="travel_plan", score=9.5,
        summary_ar=f"{stages_text(p, is_en=False)}. أشهرها في السجل: {months_text(p.months, is_en=False)}.",
        summary_en=f"{stages_text(p, is_en=True)}. Its months on record: {months_text(p.months, is_en=True)}.",
    )


def _retrieve_plans(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame) -> List[RetrievedCandidate]:
    """The travel plans for "3 days in Aleppo", and the best-known places there. None for a town, or where no plan goes."""
    trip = frame.hard_constraints.pop("trip")
    _apply_governorate_spellings(conn, turn, frame)
    named, of_a_region = frame.hard_constraints.get("governorate_ids") or [], "regions" in frame.hard_constraints
    if named and not of_a_region and (
        names_a_town(conn, turn.clean_text) or find_spots(conn, turn.clean_text, match_place_and_dish_names(conn, turn.clean_text), named, None, [])
    ):
        return []  # "ليلة وحدة بتدمر" is not about a trip to Homs
    # "الشام والسويداء ٣ أيام" gets the warning, and plans for Damascus
    where = [g for g in named if not is_reference_only(g)]
    if named and not where:
        return []
    where = where or ([] if _SYRIA_RE.search(turn.normalized_ar) or not frame.context_governorate else [frame.context_governorate])
    wanted = {"days": trip["days"], "with_children": bool(frame.hard_constraints.get("family_kids"))}
    plans = plans_for(conn, where, of_a_region=of_a_region, **wanted)
    goes_to_all = bool(plans)
    if not plans:  # no plan has both Raqqa and Deir ez-Zor
        plans = list({p.slug: p for g in where for p in plans_for(conn, [g], **wanted)[:1]}.values())
    if not plans:
        return []
    is_plan, is_short = trip["kind"] == PLAN, trip["days"] == 1
    frame.hard_constraints["trip"] = {**trip, "where": where, "goes_to_all": goes_to_all, "of_a_region": of_a_region, "recorded_months": months_of(plans)}
    # Also those that only get a warning
    frame.governorate_ids, frame.entity_resolution_type, frame.needs_clarification = named or where, "ROUTE_OR_PLAN", False
    frame.topic_recognised = trip["kind"] != WEATHER  # somebody can be out in the cold
    shown = [] if is_plan and is_short and where else plans[: 2 if where or not is_plan else 4]
    if is_plan and shown and not is_short and (trip["day_by_day"] or not trip["how_long"] and (trip["days"] or where)):  # a plan for the whole country needs a number of days
        frame.hard_constraints["trip"]["days_of"] = shown[0].slug
    found = [_plan_candidate(p) for p in shown]
    if is_plan and len(where) == 1:
        sights = _retrieve_governorate_overview(conn, where[0], limit=4)
        _mark_what_is_outside_the_city(conn, sights)
        found += _city_first_in_one_day(turn.clean_text, sights)[: 3 if found else 4]
    return found


_A_STOP_THERE_KM = 2.0  # the monastery of Saint George is 3 km from Krak des Chevaliers, and no stop there
_HOW_LONG_TO_GET_THERE_RE = re.compile(r"(?<!\S)how long to (?!stay|spend|visit|see)")
_MAY_BE_A_PLAN = ("trip_planning", "general_syria", "heritage_places", "religious_heritage", "outdoor_activity")


def _retrieve_plans_through_a_town(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame) -> List[RetrievedCandidate]:
    """ "2 days in Palmyra": the recorded plans that stop there, and the places in the town. Nothing when the message says anything else."""
    if frame.primary_intent not in _MAY_BE_A_PLAN or frame.entity_resolution_type == "ACTION_OR_SAFETY" or frame.in_other_language or not may_ask_for_a_plan(turn.normalized_ar) or _HOW_LONG_TO_GET_THERE_RE.search(turn.clean_text.lower()) or find_road_question(conn, turn.clean_text):
        return []  # "مدة رحلة تدمر" asks for the road
    spots = find_spots(conn, turn.clean_text, match_place_and_dish_names(conn, turn.clean_text), frame.governorate_ids, None, [])
    # A quarter or a sight is too close to others to say which plan stops there
    if len(spots) != 1 or not spots[0].spot.is_town or len(spots[0].governorates) > 1 or is_reference_only(spots[0].spot.governorate_id):
        return []  # "Shahba" is a town in As-Suwayda, and a name for Aleppo
    town = spots[0].spot
    trip = asks_about_a_trip(" ".join(split_words(turn.clean_text)), [form for w in spots[0].name for form in (w, *unjoined_forms(w))], says_where=True)
    if trip is None or trip.kind != PLAN:
        return []
    stops = plans_through(conn, town.name_ar, town.lat, town.lon, within_km=_A_STOP_THERE_KM, days=trip.days)[:3]
    sights = sights_in_town(conn, town)
    dangers = DangersAround(conn, sights)
    match = _find_name(conn, turn, frame)
    # The record of Maaloula itself says since when its monasteries are open again
    own = [_named_record(conn, match, g, frame) for g, r in match.records.items() if g == town.governorate_id and not r.is_stay] if match else []
    own = [r for r in own if r.source_table in ("places", "unesco_registry", "faith_sites", "museums", "archaeological_sites")]
    places = _as_answers(conn, frame.model_copy(update={"subject_tokens": []}, deep=True), sights, in_nature=False)
    for place_there, sight in zip(places, sights):
        dangers.add_to(place_there, sight.lat or 0.0, sight.lon or 0.0)
    places = [*own, *places]
    if not stops and not places:
        return []
    frame.hard_constraints["trip"] = {
        **trip._asdict(), "where": [], "goes_to_all": True, "of_a_region": False, "recorded_months": (), "town": (town.name_ar, town.name_en), "days_there": {s.plan.slug: s.days for s in stops},
    }
    frame.governorate_ids, frame.entity_resolution_type, frame.needs_clarification, frame.topic_recognised = [town.governorate_id], "ROUTE_OR_PLAN", False, True
    frame.primary_intent, frame.subject_tokens = "trip_planning", []
    once = list({p.name_ar.split(" (")[0]: p for p in reversed(places)}.values())[::-1]  # the forests of Kassab are a sight and a walk
    return [*(_plan_candidate(s.plan) for s in stops), *once[:4]]


_NOT_FAR_FROM_THE_TOWN_KM = 60.0


def _town_whose_place_is_asked(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame) -> Optional[Spot]:
    """Azaz for "where is Azaz?" and "in which governorate is Azaz?", and for nothing that says more."""
    words = " ".join(split_words(turn.clean_text))
    if frame.primary_intent not in _MAY_BE_A_PLAN or frame.entity_resolution_type == "ACTION_OR_SAFETY" or frame.in_other_language or not ASKS_WHERE_IT_IS_RE.search(words):
        return None
    spots = find_spots(conn, turn.clean_text, match_place_and_dish_names(conn, turn.clean_text), frame.governorate_ids, None, [])
    if len(spots) != 1 or not spots[0].spot.is_town or len(spots[0].governorates) > 1:
        return None
    return spots[0].spot if BESIDE_A_TOWN.issuperset(set(ASKS_WHERE_IT_IS_RE.sub(" ", words).split()) - set(spots[0].name)) else None


def _retrieve_nearest_to_a_town_without_places(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, *, nothing_has_its_name: bool = False) -> List[RetrievedCandidate]:
    """ "What to see in Al-Sukhnah?": no record is there, and a park in Al-Hasakah with a similar name is no answer. The nearest places are, with their distance."""
    if frame.primary_intent not in _MAY_BE_A_PLAN or frame.entity_resolution_type == "ACTION_OR_SAFETY" or frame.in_other_language:
        return []
    spots = find_spots(conn, turn.clean_text, match_place_and_dish_names(conn, turn.clean_text), frame.governorate_ids, None, [])
    if len(spots) != 1 or not spots[0].spot.is_town or len(spots[0].governorates) > 1 or is_reference_only(spots[0].spot.governorate_id):
        return []
    town, name = spots[0].spot, [form for w in spots[0].name for form in (w, *unjoined_forms(w))]
    words = " ".join(split_words(turn.clean_text))
    asks_to_see = asks_about_a_trip(words, name, says_where=True) or ASKS_WHAT_TO_SEE_RE.search(words) and not words_left(ASKS_WHAT_TO_SEE_RE.sub(" ", words), name)
    asks_about_it = "where_it_is" in frame.hard_constraints or len(TELL_ME_ABOUT_RE.sub("", words).split()) == len(spots[0].name)
    if not (asks_to_see or asks_about_it) or sights_in_town(conn, town):
        return []
    has_its_name = f"SELECT 1 FROM catalog_index WHERE governorate_id = ? AND instr(name_ar, ?) AND source_table != 'city_transit_routes' AND category NOT IN {_GARAGES} LIMIT 1;"
    if asks_about_it and not nothing_has_its_name and conn.execute(has_its_name, (town.governorate_id, town.name_ar)).fetchone():
        return []  # "Nasib" is also the border crossing
    sights = sorted((s for s in sights_around(conn, town, [town.governorate_id]) if town.km_to(s.lat or 0.0, s.lon or 0.0) <= _NOT_FAR_FROM_THE_TOWN_KM), key=lambda s: town.km_to(s.lat or 0.0, s.lon or 0.0))[:3]
    if not sights:
        return []
    dangers = DangersAround(conn, sights)
    places = _as_answers(conn, frame.model_copy(update={"subject_tokens": []}, deep=True), sights, in_nature=False)
    for place_there, sight in zip(places, sights):
        km = round(town.km_to(sight.lat or 0.0, sight.lon or 0.0))
        dangers.add_to(place_there, sight.lat or 0.0, sight.lon or 0.0)
        place_there.extra |= {"says_how_far": True, "outside_ar": f"، نحو {km} كم من {town.name_ar}", "outside_en": f", about {km} km from {town.name_en}"}
    frame.hard_constraints.pop("trip", None)
    # Hierapolis is the ancient city of Manbij. An atlas that is not sure of a place writes "Seleukobelos?"
    ancient = [
        _catalog_record(conn, slug, frame)
        for slug, *there in conn.execute("SELECT slug, lat, lon FROM catalog_index WHERE source_table = 'places' AND category = 'archaeological_site' AND lat IS NOT NULL AND lon IS NOT NULL AND instr(name_en, '?') = 0;")
        if town.km_to(*there) <= IN_THE_PLACE_KM / 2
    ]
    if ancient:
        places = [*ancient[:1], *places]
    else:
        frame.hard_constraints["no_places_in"] = (town.name_ar, town.name_en)
    frame.governorate_ids, frame.entity_resolution_type, frame.needs_clarification, frame.subject_tokens = [town.governorate_id], "CATEGORY_QUERY", False, []
    # "What should we do in Azaz?" can be a cry for help
    frame.primary_intent, frame.topic_recognised = "heritage_places", asks_something(turn.clean_text) and not re.search(r"\b(?:should|can|could) (?:i|we) do\b", words)
    return places


_SAYS_NOTHING_ELSE = frozenset({"anything", "something", "please", "things", "places", "visit", "nice", "شي", "شيء", "مكان", "مطرح", "اماكن", "محل", "حلو", "حلوين", "حلوة"})
# The six inscriptions in the order of `unesco_registry`. The two castles are one of them
_WORLD_HERITAGE = (
    "ancient_city_of_damascus", "ancient_city_of_bosra", "site_of_palmyra", "ancient_city_of_aleppo", "crac_des_chevaliers", "qalat_salah_el_din_latakia", "ancient_villages_northern_syria",
)
_SIGHTS_OR_HOW_TO_GET_THERE = _ABOUT_A_PLACE_INTENTS - {"visiting_rules"} | {"intercity_transit", "city_commute"}


def _retrieve_all_but_the_unwanted(
    conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, *, db_path: Path, limit: int
) -> Optional[List[RetrievedCandidate]]:
    """ "شو في بحلب غير القلعة؟" without the citadel. None when the message excludes no sight, no kind of sight and no governorate."""
    if frame.primary_intent not in _SIGHTS_OR_HOW_TO_GET_THERE or frame.entity_resolution_type == "ACTION_OR_SAFETY" or frame.in_other_language:
        return None
    phrases, rest = split_off_the_unwanted(turn.clean_text)
    unwanted = [(phrase, found) for phrase in phrases if (found := _what_is_unwanted(conn, phrase))]
    nothing_left = any(leaves_nothing_of_the_list(process_ingress(phrase).normalized_ar) for phrase in phrases)
    if not unwanted:
        if nothing_left and frame.hard_constraints.pop("sights_of_syria", None):
            frame.needs_clarification, frame.missing_required_slots = True, ["city_or_governorate"]
            return []
        return None
    rest_turn = process_ingress(rest).model_copy(update={"lat": turn.lat, "lon": turn.lon})
    other = parse_query_frame(rest_turn)
    if other.primary_intent not in _SIGHTS_OR_HOW_TO_GET_THERE - {"intercity_transit", "city_commute"}:
        return None  # "كيف بروح على حلب من غير دمشق؟" is about the road
    before = frame.hard_constraints.get("governorate_ids") or []
    _read_as(frame, other)
    frame.hard_constraints["left_out"] = [" ".join(w for w in phrase.split() if not (w.startswith("ب") and governorates_named_in(w))) for phrase, _ in unwanted]
    kinds_wanted = {kind for kind, _ in kinds_asked_about(rest)}
    says_nothing_else = frame.primary_intent == "general_syria" and _SAYS_NOTHING_ELSE.issuperset(frame.subject_tokens)
    unwanted_governorates = {g for _, found in unwanted for g in found.governorates}
    if not frame.hard_constraints.get("governorate_ids") and not _SYRIA_RE.search(rest_turn.normalized_ar):
        # "زرنا تدمر، شو في غيرها؟" means the same part of the country, "مواقع اليونسكو غير تدمر" all of it
        said = list(dict.fromkeys(g for phrase in phrases for g in governorates_named_in(phrase))) or (before if says_nothing_else else [])
        if said := [g for g in said if g not in unwanted_governorates]:
            frame.governorate_ids = frame.hard_constraints["governorate_ids"] = said
    frame.governorate_ids = [g for g in frame.governorate_ids if g not in unwanted_governorates]
    # "ابني ما بدو يطلع من القلعة" asks nothing, and keeps the emergency numbers
    frame.topic_recognised = frame.topic_recognised or asks_something(turn.clean_text)
    if says_nothing_else:
        frame.entity_resolution_type, frame.named_entity_candidate, frame.subject_tokens = "LOCATION_OVERVIEW", None, []
    if frame.context_governorate in unwanted_governorates:
        frame.hard_constraints.pop("names_no_place", None)  # "وين روح غير حلب؟", asked in Aleppo
    if nothing_left:
        frame.hard_constraints.pop("sights_of_syria", None)
        frame.hard_constraints.pop("names_no_place", None)
    of_syria = "sights_of_syria" in frame.hard_constraints
    if not frame.governorate_ids and not kinds_wanted and says_nothing_else and not of_syria:
        frame.needs_clarification, frame.missing_required_slots = True, ["city_or_governorate"]
        return []

    def is_unwanted(c: RetrievedCandidate) -> bool:
        return any(found.is_about(c.name_ar, c.name_en, c.governorate_id, kinds_wanted) for _, found in unwanted)

    more = limit + 12
    found = [c for c in _retrieve_by_name_and_intent(rest_turn, frame, db_path=db_path, limit=more) if not is_unwanted(c)]
    if of_syria:
        return found
    if len(found) < 2 and not kinds_wanted and len(frame.governorate_ids) == 1:
        known = {c.slug for c in found}
        found += [c for c in _retrieve_governorate_overview(conn, frame.governorate_ids[0], limit=more) if c.slug not in known and not is_unwanted(c)]
    return found[:limit]


def _what_is_unwanted(conn: sqlite3.Connection, phrase: str) -> Optional[LeftOut]:
    turn = process_ingress(phrase)
    frame = parse_query_frame(turn)
    named = place(conn, phrase, _find_name(conn, turn, frame))
    # "قلعة الحصن" is one castle, "القلاع" are all of them
    return named if named and not is_one_word(phrase) else kind_or_governorate(phrase, frame.subject_tokens) or named


_GARAGES = ("regional_microbus_garage", "pullman_intercity")  # a border crossing is a place that people ask about
_NAMES_A_GARAGE_RE = re.compile(r"كراج|بولمان|محطه|موقف|garage|station|terminal|pullman|karaj", re.IGNORECASE)


def _without_lines_and_stations(turn: NormalizedTurn, frame: QueryFrame, found: List[RetrievedCandidate]) -> List[RetrievedCandidate]:
    """ "What to see in Jaramana?": the line "As-Suwayda – Jaramana" is no place to see, and the warning about As-Suwayda would come with it."""
    if _is_about_transport(turn.clean_text, frame) or _NAMES_A_GARAGE_RE.search(" ".join(split_words(turn.clean_text))):
        return found
    words = " ".join(split_words(turn.clean_text))
    asks_to_see = frame.primary_intent in _MAY_BE_A_PLAN and ASKS_WHAT_TO_SEE_RE.search(words)
    asks_about_it = "where_it_is" in frame.hard_constraints or TELL_ME_ABOUT_RE.search(words)
    left_out = [
        c for c in found
        if c.source_table == "city_transit_routes" or (asks_to_see or asks_about_it) and c.category in _GARAGES or asks_to_see and c.source_table in ("stays_v2", "stays_guide")
    ]
    lines = {c.governorate_id for c in left_out if c.source_table == "city_transit_routes"}
    if lines and all(is_reference_only(g) for g in lines):
        frame.hard_constraints["areas"] = [*frame.hard_constraints.get("areas", ()), *sorted(lines)]  # Hader is known only from a line in Quneitra
    # The line to Kafr Sousa has the whole name, Al-Kafroun a part of it
    words_of_it = max((len(c.matched_subject_tokens) for c in left_out), default=0)
    places = [c for c in found if c not in left_out]
    if any(c.named_in_question or len(c.matched_subject_tokens) >= words_of_it and (asks_to_see or len(match_tokens(f"{c.name_ar} {c.name_en}", frame.subject_tokens)) >= words_of_it) for c in places):
        return places
    return [] if asks_to_see or asks_about_it else found


def _without_namesakes(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, found: List[RetrievedCandidate]) -> List[RetrievedCandidate]:
    """ "What to see in Deir Hafir?": the stadium of Deir ez-Zor has one word of that name, and is no answer."""
    if frame.primary_intent not in _MAY_BE_A_PLAN or frame.entity_resolution_type == "ACTION_OR_SAFETY" or frame.in_other_language or "regions" in frame.hard_constraints:
        return found
    asked = place_asked_about(conn, turn.clean_text, frame.subject_tokens)
    if asked is None or not asked.known_as and frame.primary_intent != "general_syria":
        return found  # "a tidy footpath in Aleppo" is no name
    kept = [c for c in found if is_about(c, asked) or c.named_in_question and not asked.known_as]
    if not kept and found:
        # Nothing is known in Al-Tall. The best-known places of its governorate are the next best. Where Deir Hafir is nobody knows
        # as long as it is not on a bus line in As-Suwayda, where the warning is the answer
        governorates = asked.governorates or recorded_in(conn, asked, NOT_FOR_TRAVELERS)
        frame.governorate_ids = frame.hard_constraints["governorate_ids"] = governorates if len(governorates) == 1 else []
    return kept


def _retrieve_by_name_and_intent(
    turn: NormalizedTurn, frame: QueryFrame, *, db_path: Path, limit: int
) -> List[RetrievedCandidate]:
    """The records that the question calls by name, one for each governorate it may mean, then what the intent finds."""
    if not db_path.exists() or frame.primary_intent == "out_of_scope":
        return []
    with SyriaOfflineSearchDB(db_path) as db:
        conn = db._conn  # noqa: SLF001 - intentional internal read-only adapter reuse
        if (others := _retrieve_all_but_the_unwanted(conn, turn, frame, db_path=db_path, limit=limit)) is not None:
            return others
        if frame.hard_constraints.get("service_not_on_record") == FLIGHT and names_two_towns(conn, turn.clean_text):
            del frame.hard_constraints["service_not_on_record"]  # "طيارة من حلب للشام": there is a road
        elif frame.hard_constraints.get("service_not_on_record") == FLIGHT and (buses := _retrieve_bus_lines(conn, turn, frame, limit=limit, only_to_a_stop=True)):
            del frame.hard_constraints["service_not_on_record"]  # "كيف بروح من المطار عالشام": there is a bus line
            return buses
        elif frame.hard_constraints.get("service_not_on_record") == LANGUAGE and (spot := _find_name(conn, turn, frame)) and any(
            _ON_A_LANGUAGE_RE.search(f"{c.name_en} {c.summary_en} {c.summary_ar}") for c in (_named_record(conn, spot, g, frame) for g in spot.governorates)
        ):
            del frame.hard_constraints["service_not_on_record"]  # the records of Maaloula speak of Aramaic
        if "service_not_on_record" in frame.hard_constraints:
            asked = frame.hard_constraints["service_not_on_record"]
            # "ما بيحكوا عربي" and "they speak Kurdish" tell something, and can go on with what happened
            frame.topic_recognised = asked not in MAY_BE_IN_TROUBLE and (asked != LANGUAGE or asks_something(turn.clean_text) or turn.clean_text.lower().startswith(("do ", "does ", "is ", "are ")))
            return []
        if frame.hard_constraints.get("asks_where_to_pray") and frame.governorate_ids:
            governorates, prayer_houses = frame.governorate_ids, process_ingress("جوامع وكنائس")
            _read_as(frame, parse_query_frame(prayer_houses))
            frame.governorate_ids = frame.hard_constraints["governorate_ids"] = governorates
            return _retrieve_by_name_and_intent(prayer_houses, frame, db_path=db_path, limit=limit)
        in_nature = nature_asked_about(turn.clean_text)
        if in_nature and is_no_visit(turn.clean_text):
            frame.hard_constraints["is_no_visit"], frame.topic_recognised = True, False
            return []
        is_anywhere = in_nature and _SYRIA_RE.search(turn.normalized_ar) and not words_left(turn.clean_text, [word for _, word in in_nature])  # "وين في بحر بسوريا؟"
        if not {"asks_what_is_near", "asks_where_to_pray"}.isdisjoint(frame.hard_constraints) and not frame.governorate_ids and turn.lat is None and not is_anywhere:
            frame.needs_clarification, frame.missing_required_slots, frame.topic_recognised = True, ["city_or_governorate"], True
            return []
        if asks_what_is_around(conn, turn.clean_text, frame.governorate_ids) and not asks_for_towns_near(conn, turn.clean_text) and (around := _what_is_around(conn, turn, frame)):
            return around
        if town := _town_whose_place_is_asked(conn, turn, frame):
            frame.hard_constraints |= {"where_it_is": where_it_is(conn, town), "areas": [town.governorate_id]}
        if stops := _retrieve_plans_through_a_town(conn, turn, frame):
            return stops
        if nearest := _retrieve_nearest_to_a_town_without_places(conn, turn, frame):
            return nearest
        if "trip" in frame.hard_constraints and (plans := _retrieve_plans(conn, turn, frame)):
            return plans
        if frame.entity_resolution_type != "ACTION_OR_SAFETY" and (plan := _the_plan_of_this_name(conn, turn, frame)):
            return plan
        if frame.hard_constraints.get("names_no_place") and frame.context_governorate:
            del frame.hard_constraints["sights_of_syria"], frame.hard_constraints["names_no_place"]
            frame.entity_resolution_type, frame.topic_recognised = "LOCATION_OVERVIEW", True
        elif "sights_of_syria" in frame.hard_constraints:
            frame.governorate_ids, frame.topic_recognised = [], True  # not only where the conversation was before
            return [_named_candidate(conn, "places", slug, frame) for slug in _WORLD_HERITAGE]
        if road := _retrieve_road(conn, turn, frame, limit=limit):
            return road
        if buses := _retrieve_bus_lines(conn, turn, frame, limit=limit):
            return buses
        if frame.topic_recognised and frame.primary_intent in ("city_commute", "intercity_transit") and says_something_else(conn, turn.clean_text):
            frame.topic_recognised = False  # "السرفيس عالمزة عمل حادث": the emergency numbers go with the answer
        if frame.hard_constraints.get("asks_for_dishes"):
            _apply_governorate_spellings(conn, turn, frame)
            if dishes := _retrieve_known_dishes(conn, frame, limit=limit):
                return dishes
            if only_an_occasion(which_dishes(frame.subject_tokens)):  # "أكلات العرس": no dish says so
                frame.needs_clarification, frame.missing_required_slots = True, ["city_or_governorate"]
                return []
            _read_without_dishes(turn, frame)
        if hotels := _retrieve_hotels_by_name(conn, turn, frame, limit=limit):
            return hotels[:limit]
        match = _find_name(conn, turn, frame)
        if match and set(match.words) <= _words_of_the_region(frame):
            match = None  # "شو في بالساحل؟" is not about the dish "كشك الساحل"
        elif match and match.is_exact and match.is_whole_question and frame.hard_constraints.pop("regions", None):
            frame.governorate_ids = []  # "كشك الساحل" is, and "Ancient Villages of Northern Syria" is one place
            del frame.hard_constraints["governorate_ids"]
        if "goods" in frame.hard_constraints and (markets := _retrieve_markets(conn, turn, frame, match, limit=limit)) is not None:
            return markets
        if (asked := _asks_for_a_kind_of_sight(conn, turn, frame, match)) and (sights := _retrieve_sights_of_a_kind(conn, turn, frame, asked, match, limit=limit)) is not None:
            return sights
        if match and match.names_a_hotel and frame.primary_intent in _PLACES_NEAR_A_HOTEL:
            match = None  # "مطعم جنب فندق تاليسمان" asks for a restaurant
        if match and frame.primary_intent == "dining_discovery" and _is_part_of_a_dish(conn, turn, match):
            match = None
        chosen = _settle_governorate(frame, match) if match else []
        named = [_named_record(conn, match, g, frame) for g in chosen]
        if frame.primary_intent == "visiting_rules":
            # "شو آخد معي عالسويدا", "what should I wear in Shahba": the warnings of the area go with the clothes
            frame.hard_constraints["areas"] = list(dict.fromkeys([*governorates_of_the_towns(conn, turn.clean_text), *(match.governorates if match else ())]))
            return _retrieve_visiting_rules(conn, frame, named)
        if frame.primary_intent == "stays" and not (match and match.is_exact and (match.names_a_hotel or match.is_whole_question)):
            near = _retrieve_stays_near(conn, turn, frame, match, limit=limit)
            if near:
                return near
        elif frame.primary_intent in _PLACES_TO_EAT_INTENTS and (near := _retrieve_food_near(conn, turn, frame, match, limit=limit)):
            return near
        elif frame.primary_intent == "stays" and named and match.covered_words > 1 and all(n.source_table in ("stays_v2", "stays_guide") for n in named):
            return named  # "price of Park Hotel" is not about the other hotels in Aleppo
        if len(named) < 2 and _is_a_place_to_go_to(conn, turn, frame, match if named else None):
            frame.primary_intent, frame.topic_recognised = "is_it_safe", True
            frame.hard_constraints |= {"asks_whether_to_go": True, "asks_for_news": False, "whole_country": False}
        if frame.primary_intent == "is_it_safe":
            named = _place_that_is_asked_about(conn, turn, frame, match, named)
            if named and frame.hard_constraints["asks_for_news"]:
                frame.primary_intent = "general_syria"  # "شو صار بتدمر؟": the place has dated events of its own
            if named and not frame.hard_constraints.get("governorate_ids"):
                frame.governorate_ids = list(dict.fromkeys(n.governorate_id for n in named))
            elif not named:
                _look_up_the_town_that_may_be_unsafe(conn, turn, frame)
        if len(named) > 1 and frame.primary_intent != "is_it_safe":
            return _attach_crowd_hints(conn, named[:limit])
        if match is None and frame.primary_intent == "general_syria" and _AT_THE_AIRPORT_RE.search(" ".join(split_words(turn.clean_text))):
            frame.topic_recognised = False  # "اعتقلوني بالمطار" asks for no sights
            return []
    found = _retrieve_by_intent(turn, frame, db_path=db_path, limit=limit)
    named_places, candidates = named and _without_lines_and_stations(turn, frame, named), _without_lines_and_stations(turn, frame, found)
    if not named_places and not candidates and ("where_it_is" in frame.hard_constraints or TELL_ME_ABOUT_RE.search(" ".join(split_words(turn.clean_text)))):
        with SyriaOfflineSearchDB(db_path) as db:
            if nearest := _retrieve_nearest_to_a_town_without_places(db._conn, turn, frame, nothing_has_its_name=True):  # noqa: SLF001
                return nearest
        named_places, candidates = named, found  # "tell me about Sahnaya": only the line is known
    with SyriaOfflineSearchDB(db_path) as db:
        whole = _without_namesakes(db._conn, turn, frame, [*named_places, *candidates])  # noqa: SLF001
    named, candidates = [c for c in named_places if c in whole], [c for c in candidates if c in whole]
    if not named or frame.primary_intent == "is_it_safe":
        return [*named, *candidates]
    has_name = [
        carries_name(c.name_ar, match.words) or carries_name(c.name_en, match.words)
        or (c.named_in_question and _name_in(c, [turn.clean_text])[0] >= len(match.words))
        for c in candidates
    ]
    if any(has_name) and not _names_another_first(match, candidates[0]) and (len(match.governorates) == 1 or not match.is_whole_question):
        return candidates
    if match.covered_words > 1:
        # Many places have a record in several tables. The best one answers, the others would repeat it
        same_place = {(name_key(n.name_ar), n.governorate_id) for n in named}
        candidates = [c for c in candidates if (name_key(c.name_ar), c.governorate_id) not in same_place]
    else:
        # The other records with this word can be about its namesake: a trip to Shahba after a question about Aleppo
        candidates = [c for c in candidates if c.governorate_id == named[0].governorate_id and c.slug != named[0].slug]
    candidates.sort(key=lambda c: not (carries_name(c.name_ar, match.words) or carries_name(c.name_en, match.words)))
    if match.is_whole_question and match.is_exact:
        # The message is the name of this record, whatever topic its words suggest ("معبر كسب", "Big 5")
        frame.entity_resolution_type = "NAMED_ENTITY"
        frame.named_entity_candidate = " ".join(match.words)
        frame.needs_clarification = False
        if frame.primary_intent == "medical_wellness" and named[0].source_table == "stays_v2":
            frame.primary_intent = "stays"  # A hotel with "Spa" in its name
    return [*named, *candidates]


_A_SHORT_TRIP_KM = 60.0
_SYRIA_RE = re.compile(r"(?<!\w)[وبلع]{0,2}(?:سوري[اهة]|syria)(?!\w)")
_SEVERAL_DAYS_RE = re.compile(r"(?<!\w)(?:(?:[2-9]|\d\d) ?-?(?:days?|weeks?|ايام|يوم|اسابيع)|(?:تلت|تلات|ثلاث|اربع|خمس|ست|سبع|عشر)\w* (?:ايام|تيام)|ب?يومين|ب?اسبوع(?:ين)?|(?:a|one|two) weeks?)(?!\w)")


def _retrieve_markets(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, match: Optional[NameMatch], *, limit: int) -> Optional[List[RetrievedCandidate]]:
    """Where to buy what the question asks for, or the markets of the governorate if none is known for it. None when that is not the answer."""
    goods = frame.hard_constraints["goods"]
    _apply_governorate_spellings(conn, turn, frame)
    if match and match.is_exact and match.covered_words > 1 and (not frame.governorate_ids or set(match.governorates) & set(frame.governorate_ids)):
        return None  # "سوق الحرير بحمص" is one market. "سوق العطارين باللاذقية" is not the one in Aleppo
    frame.topic_recognised = True
    if not frame.hard_constraints.get("governorate_ids") and _SYRIA_RE.search(turn.normalized_ar):
        frame.governorate_ids = []
    elif not frame.governorate_ids and not asks_for_a_price(turn.normalized_ar):
        frame.needs_clarification, frame.missing_required_slots = True, ["city_or_governorate"]
        return []
    found = markets_for(conn, goods, frame.governorate_ids)
    if not found and goods:
        found = markets_for(conn, [], frame.governorate_ids)
        frame.hard_constraints["no_market_for_these_goods"] = bool(found)
    if not found:
        return None
    frame.entity_resolution_type, frame.hard_constraints["lists_markets"] = "LOCATION_OVERVIEW", True
    return [_market_candidate(conn, market, frame) for market in found[:limit]]


_WHERE_AR = {"Old City": "المدينة القديمة", "Branch of Tawil": "متفرّع من السوق الطويل", "North of Bazar / Hanano": "شمال البازار / هنانو"}


def _market_candidate(conn: sqlite3.Connection, market: Market, frame: QueryFrame) -> RetrievedCandidate:
    if market.table == "souqs_and_khans":
        return _named_candidate(conn, market.table, market.slug, frame).model_copy(update={"named_in_question": False})
    where = market.ranking.get("neighborhood")
    where_ar = _WHERE_AR.get(where, where)
    return RetrievedCandidate(
        source_table=market.table, slug=market.slug, name_ar=market.ranking["name_ar"], name_en=market.ranking["name_en"], governorate_id=market.governorate_id, category="market_ranked",
        summary_ar=f"{where_ar}. تحقّق محلياً قبل الذهاب." if where else "تحقّق محلياً قبل الذهاب.", summary_en=f"{where}. Check locally before you go." if where else "Check locally before you go.",
        score=20.0, matched_subject_tokens=["market"],
    )


def _spots_in_question(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame) -> List[SpotInQuestion]:
    return find_spots(conn, turn.clean_text, match_place_and_dish_names(conn, turn.clean_text), frame.governorate_ids, frame.context_governorate, frame.neighborhoods)


def _asks_for_a_kind_of_sight(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, match: Optional[NameMatch]) -> List[Tuple[Kind, str]]:
    """ "قصور حماة" and "في قصر بحماة؟", but not "أسواق حلب المسقوفة", which is the name of one record, or what happened to the churches."""
    if frame.primary_intent not in _ABOUT_A_PLACE_INTENTS - {"visiting_rules"} or asks_about_history(turn.normalized_ar):
        return []
    if len(frame.governorate_ids) != 1 and _SEVERAL_DAYS_RE.search(turn.normalized_ar):
        return []  # "رحلة 5 أيام على القلاع" asks for a route
    is_outdoors, in_nature = frame.primary_intent == "outdoor_activity", _asks_for_nature(conn, turn, frame, match)
    if is_outdoors and not in_nature:
        return []  # "hiking near the castles"
    asked = [*in_nature, *((kind, word) for kind, word in kinds_asked_about(turn.clean_text) if kind.name not in NATURE)]
    if asked and not frame.hard_constraints.get("governorate_ids") and _SYRIA_RE.search(turn.normalized_ar):
        frame.governorate_ids = []  # not only in the governorate that the conversation was about before
    if not asked and frame.governorate_ids:
        asked = [(kind, word) for kind, word in one_asked_about([*frame.subject_tokens, *(match.words if match else ())]) if kind.name not in NATURE]  # not "متحف أفاميا"
    is_elsewhere = match and in_nature and match.is_whole_question and frame.governorate_ids and set(match.governorates).isdisjoint(frame.governorate_ids)  # "شاطئ الحميدية" is not in Damascus
    is_a_name = match and (match.is_exact or is_elsewhere) and match.covered_words > 1 and any(match.holds(word) for _, word in asked)
    return [] if is_a_name else asked


def _asks_for_nature(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, match: Optional[NameMatch]) -> List[Tuple[Kind, str]]:
    """ "Beaches in Syria", "beach near Jableh", but not "شاطئ جبلة", which can be a name.

    "Where are my children in the caves?" says more than that. The answer can list the caves, but the emergency numbers come first.
    """
    asked = nature_asked_about(turn.clean_text)
    if not asked:
        return []
    words, text, is_near = [word for _, word in asked], turn.clean_text, asks_for_something_near(turn.clean_text)
    spots = {word for spot in _spots_in_question(conn, turn, frame) for word in spot.name}
    name = [word for word in split_words(text) if match.holds(word)] if match else []
    if set(words).isdisjoint(name):
        name = []
    if words_left(" ".join(name), words) and not (is_near and spots) and not words_left(text, [*words, *name]):
        return []  # "Tell Shihab waterfalls"
    asks_for_several = any(kind in asked for kind in kinds_asked_about(text))
    says_more = words_left(text, [*words, *(spots if asks_for_several or is_near else [])])
    if not is_inside(text, asked, begins_so=True):
        if not says_more:
            frame.topic_recognised = True
            return asked
        if not words_left(text, [*words, *spots, *name]):
            return []
    asks_about_rules = not {"asks_for_unknown_rules", "asks_if_safe"}.isdisjoint(frame.hard_constraints)
    if frame.primary_intent in ("general_syria", "outdoor_activity"):  # not "castle in the sea"
        where = "inside" if is_inside(text, asked) else "said_before" if says_where_somebody_is(text, asked) else ""
        frame.hard_constraints["tells_where_somebody_is"] = "" if asks_about_rules else where
    if says_more and not asks_for_several and (frame.primary_intent != "outdoor_activity" or denies(text)):
        return []  # "ما عم اقدر اطلع من المغارة"
    frame.topic_recognised = False
    return asked


def _retrieve_sights_of_a_kind(
    conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, asked: List[Tuple[Kind, str]], match: Optional[NameMatch], *, limit: int
) -> Optional[List[RetrievedCandidate]]:
    """The sights of these kinds, or of a related one if the governorate has none. None when the records have nothing to say."""
    kinds, words = [kind for kind, _ in asked], {word for _, word in asked}
    in_nature = all(kind.name in NATURE for kind in kinds)
    _apply_governorate_spellings(conn, turn, frame)
    spots = _spots_in_question(conn, turn, frame)
    if (others := [s for s in spots if words.isdisjoint(s.name)]) != spots and not kinds_asked_about(turn.clean_text):
        return None  # "حميدية الدير" is a name with الدير in it
    if spots := others:  # "أسواق حلب القديمة" is no question about what is beside سوق المدينة
        if (near := _sights_near(conn, turn, frame, kinds, spots, limit=limit)) or not in_nature:
            return near
        frame.governorate_ids = [spots[0].spot.governorate_id]
    if frame.governorate_ids:
        found = {(kind.name, g): _near_ones_first(conn, sights_of(conn, kind, [g]), in_nature=in_nature) for g in frame.governorate_ids[:_MAX_AREAS_IN_ONE_ANSWER] for kind in kinds}
    else:
        found = {(kind.name, ""): _first_of_each_governorate(sights_of(conn, kind, [g for g in GOVERNORATE_NAMES if not is_reference_only(g)]), in_nature=in_nature) for kind in kinds}
    if not any(found.values()) and match and not words.isdisjoint(match.words) and not set(match.governorates).isdisjoint(frame.governorate_ids):
        return None  # "وين القصور بإدلب؟" asks for a quarter
    if missing := [key for key, sights in found.items() if not sights]:
        frame.unknown_kind, frame.unknown_kind_in = missing[0][0], [g for kind, g in missing if kind == missing[0][0]]
    if not any(found.values()):
        if nearest := _sights_near_the_city(conn, frame, kinds[0], limit=limit):
            return nearest
        frame.shown_kind = next((k for k in kinds[0].related if sights_of(conn, KINDS[k], frame.governorate_ids)), "")
        found = {(frame.shown_kind, g): sights_of(conn, KINDS[frame.shown_kind], [g]) for g in frame.governorate_ids} if frame.shown_kind else {}
    in_turn = dict.fromkeys(s for row in zip_longest(*found.values()) for s in row if s is not None)
    answers = _as_answers(conn, frame, list(in_turn), in_nature=in_nature)
    if in_nature and (named := _named_by_the_other_words(turn, frame, words, list(in_turn))):  # "lakes near Afrin", "غابات الفرلق"
        return [answer for sight, answer in zip(in_turn, answers) if sight in named][:limit]
    answers = sorted(zip(in_turn, answers), key=lambda pair: (in_nature and risk_at(pair[0]), -len(pair[1].matched_subject_tokens)))  # "museums of war in Damascus"
    return [answer for _, answer in answers[:limit]]


def _named_by_the_other_words(turn: NormalizedTurn, frame: QueryFrame, kind_words: Set[str], sights: List[Sight]) -> List[Sight]:
    """Those whose names have every word that is not known as a word for asking."""
    others = [{word, word.removeprefix("ال"), *unjoined_forms(word)} for word in words_left(turn.clean_text, kind_words)]
    named = [s for s in sights if all(not forms.isdisjoint(s.names) for forms in others)] if others else []
    if named and not frame.hard_constraints.get("tells_where_somebody_is"):
        frame.hard_constraints.pop("tells_where_somebody_is", None)
        frame.topic_recognised = True
    return named


def _sights_near(
    conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, kinds: List[Kind], spots: List[SpotInQuestion], *, limit: int
) -> Optional[List[RetrievedCandidate]]:
    """ "كنائس معلولا", "museums near the Umayyad Mosque". None if there is none in that town."""
    spot, _, same_name = spots[0]
    in_nature = all(kind.name in NATURE for kind in kinds)
    near = _around(spot, [s for kind in kinds for s in sights_of(conn, kind, [spot.governorate_id])], _A_SHORT_TRIP_KM if in_nature else IN_THE_PLACE_KM, in_nature=in_nature)[:limit]
    if not near:
        return None
    frame.governorate_ids = [spot.governorate_id]
    if len(same_name) > 1:
        frame.same_name_governorates = same_name
    return [_with_distance(sight, spot, km) for (km, _), sight in zip(near, _as_answers(conn, frame, [s for _, s in near], in_nature=in_nature))]


def _what_is_around(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, *, limit: int = 4) -> List[RetrievedCandidate]:
    """One place in each town: the ranked ones of the governorate, a world heritage site in the next one, then any other sight.

    Each says what is known of war remnants and borders around it. Of the other sights, those without come first.
    """
    asked = frame.governorate_ids[0]
    city = city_of(conn, asked) or city_of(conn, "damascus")
    if city is None or is_reference_only(asked):
        return []
    of_damascus = city.governorate_id == "damascus"
    here = ["rif_dimashq", "damascus"] if of_damascus else [asked]
    sights = sights_around(conn, city, here)
    dangers = DangersAround(conn, sights)
    ranked: List[Tuple[RetrievedCandidate, float, float]] = []
    for record in _retrieve_governorate_overview(conn, here[0], limit=12):
        town = town_in_name(conn, record.name_ar, here[0]) if record.lat is None or record.lon is None else None
        lat, lon = (town.lat, town.lon) if town else (record.lat or 0.0, record.lon or 0.0)
        # A bare score says nothing about a place, and the falls of Tell Shihab come after Izra
        if (town or record.lat is not None) and "نتيجة" not in record.summary_ar and not is_near_the_ceasefire_line(asked, lon):
            dangers.add_to(record, lat, lon)
            ranked.append((record, lat, lon))
    frame.subject_tokens = []
    others = [(answer, sight.lat or 0.0, sight.lon or 0.0) for sight, answer in zip(sights, _as_answers(conn, frame, sights, in_nature=False))]
    others.sort(key=lambda o: (o[0].governorate_id not in here, dangers.add_to(*o)))
    heritage = [o for o in others if o[0].governorate_id not in here and o[0].unesco_status.startswith("inscribed")]
    chosen: List[Tuple[RetrievedCandidate, float, float]] = []
    for group, most in ((ranked, limit - 1), (heritage, 1), (ranked, limit), (others, limit)):
        for found in group:
            if most and len(chosen) < limit and is_a_day_trip(city.km_to(*found[1:])) and not is_in_one_of([c[1:] for c in chosen], *found[1:]):
                chosen.append(found)
                most -= 1
    for asked_for in ("trip", "asks_for_dishes", "asks_what_to_eat", "regions"):
        frame.hard_constraints.pop(asked_for, None)
    frame.topic_recognised = asks_something(turn.clean_text)
    if may_not_be_a_question(turn.clean_text):
        frame.hard_constraints["tells_where_somebody_is"] = "inside"  # the numbers come first
    arabic, english = GOVERNORATE_NAMES[city.governorate_id]
    for record, *where in chosen:
        km = round(city.km_to(*where))
        record.extra |= {"says_how_far": True, "outside_ar": f"، نحو {km} كم من مدينة {arabic}", "outside_en": f", about {km} km from {english} city"}
    return [record for record, *_ in chosen]


def _sights_near_the_city(conn: sqlite3.Connection, frame: QueryFrame, kind: Kind, *, limit: int) -> List[RetrievedCandidate]:
    """ "أديرة دمشق": Damascus has none, Saidnaya and Maaloula are less than an hour away."""
    city = city_of(conn, frame.governorate_ids[0])
    if city is None:
        return []
    near = _around(city, sights_of(conn, kind, [g for g in GOVERNORATE_NAMES if not is_reference_only(g)]), _A_SHORT_TRIP_KM, in_nature=kind.name in NATURE)[:limit]
    frame.shown_kind = kind.name if near else ""
    return [_with_distance(sight, city, km) for (km, _), sight in zip(near, _as_answers(conn, frame, [s for _, s in near], in_nature=kind.name in NATURE))]


def _around(spot: Spot, sights: List[Sight], within_km: float, *, in_nature: bool) -> List[Tuple[float, Sight]]:
    """The nearest first, and the best-known one of those less than 1 km away. A lake with war remnants or a border around it comes last."""
    found = {s: spot.km_to(s.lat, s.lon) for s in sights if s.lat is not None and s.lon is not None}
    return sorted(((km, s) for s, km in found.items() if km <= within_km), key=lambda near: (in_nature and risk_at(near[1]), int(near[0]), near[1].order, near[0]))


def _as_answers(conn: sqlite3.Connection, frame: QueryFrame, sights: List[Sight], *, in_nature: bool) -> List[RetrievedCandidate]:
    other_words = without_kinds(frame.subject_tokens)
    if in_nature:
        frame.primary_intent = "outdoor_activity"
    else:
        frame.primary_intent = "religious_heritage" if frame.primary_intent == "religious_heritage" else "heritage_places"
        frame.topic_recognised = True
    _is_a_list(frame)
    answers = [_named_candidate(conn, s.table, s.slug, frame) for s in sights]
    for answer, sight in zip(answers, sights):
        answer.named_in_question, answer.safety_advisory = False, sight.danger
        if sight.table == "nature_trails":
            row = conn.execute("SELECT * FROM nature_trails WHERE slug = ?;", (sight.slug,)).fetchone()
            answer.summary_ar, answer.summary_en = _length_and_difficulty(dict(row))
        answer.matched_subject_tokens = [
            *match_tokens(f"{answer.name_ar} {answer.name_en} {answer.summary_ar} {answer.summary_en}", other_words),
            *frame.subject_tokens[:1],
        ]
    return answers


def _near_ones_first(conn: sqlite3.Connection, sights: List[Sight], *, in_nature: bool) -> List[Sight]:
    """Palmyra is in the governorate of Homs and two hours from the city: its mosque comes behind those of Homs."""
    return sorted(sights, key=lambda s: (in_nature and risk_at(s), s.order[0], (km_outside_the_city(conn, s.governorate_id, "", s.lat, s.lon) or ("", 0.0))[1] > _A_SHORT_TRIP_KM))


def _first_of_each_governorate(sights: List[Sight], *, in_nature: bool) -> List[Sight]:
    """The best-known castle of each governorate before the second one of any. Imported names, which say nothing of damage, last.

    An imported lake is as good as another, but one with war remnants around it comes last.
    """
    seen: Counter[Tuple[str, int]] = Counter()
    order = {}
    for sight in sights:
        comes_last = risk_at(sight) if in_nature else int(sight.is_imported)
        order[sight] = (comes_last, seen[sight.governorate_id, comes_last])
        seen[sight.governorate_id, comes_last] += 1
    return sorted(sights, key=order.__getitem__)


def _is_part_of_a_dish(conn: sqlite3.Connection, turn: NormalizedTurn, match: NameMatch) -> bool:
    """True for Halabiye, a ruin on the Euphrates, in "كبة حلبية"."""
    dishes = [m.matched_words for m in match_place_and_dish_names(conn, turn.clean_text) if m.category == "food_dish"]
    return any(len(dish) > len(match.words) and all(any(match.holds(w) and w.endswith(m) for w in dish) for m in match.words) for dish in dishes)


def _spot_of_hotel(conn: sqlite3.Connection, slug: str) -> Optional[Spot]:
    row = conn.execute("SELECT name_ar, name_en, governorate_id, lat, lon FROM stays_v2 WHERE slug = ? AND lat IS NOT NULL;", (slug,)).fetchone()
    return Spot(*row) if row else None


def _retrieve_hotels_by_name(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, *, limit: int) -> List[RetrievedCandidate]:
    """The hotel in "أوتيل بولمان الشهباء فيه مسبح؟", and all of them if several have this name."""
    if frame.entity_resolution_type == "ACTION_OR_SAFETY" or frame.in_other_language:
        return []
    name, hotels = find_hotels(conn, turn.clean_text, frame.subject_tokens)
    is_beside_it = frame.primary_intent not in ("stays", "general_syria", "medical_wellness") or (
        frame.primary_intent == "medical_wellness" and _SPA.isdisjoint(split_words(turn.clean_text))
    )
    if hotels and is_beside_it:  # "restaurant near Talisman hotel"
        _is_a_list(frame)
        # What the question says comes before the conversation: `hard_constraints` has only the question
        if not frame.hard_constraints.get("governorate_ids") and len({h.governorate_id for h in hotels}) == 1:
            frame.governorate_ids, frame.missing_required_slots = [hotels[0].governorate_id], []
        if frame.primary_intent in _PLACES_TO_EAT_INTENTS and len(hotels) == 1:
            where = _spot_of_hotel(conn, hotels[0].slug)
            return _food_near(conn, frame, [SpotInQuestion(where, name, [])], limit=limit) if where else []
    if not hotels and frame.primary_intent == "stays" and not turn.latin_text:
        if unknown := find_unknown_hotel(conn, turn.clean_text, frame.subject_tokens):
            frame.entity_resolution_type, frame.named_entity_candidate = "NAMED_ENTITY", f"{unknown.capitalize()} hotel"
    if not hotels or is_beside_it:
        return []
    governorates = sorted({h.governorate_id for h in hotels}, key=lambda g: (is_reference_only(g), list(GOVERNORATE_NAMES).index(g)))
    if frame.context_governorate in governorates:
        governorates, hotels = [frame.context_governorate], [h for h in hotels if h.governorate_id == frame.context_governorate]
    if frame.primary_intent != "stays":
        frame.primary_intent, frame.stay_wishes = "stays", find_wishes(" ".join(split_words(turn.clean_text)))
    frame.governorate_ids, frame.same_name_governorates = governorates, governorates if len(governorates) > 1 else []
    frame.entity_resolution_type, frame.named_entity_candidate, frame.needs_clarification = "NAMED_ENTITY", " ".join(name), False
    hotels.sort(key=lambda h: governorates.index(h.governorate_id))
    return [_named_candidate(conn, h.table, h.slug, frame) for h in hotels]


def _is_a_place_to_go_to(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, match: Optional[NameMatch]) -> bool:
    """True when the unknown words of "بتنصحني روح على قلعة المرقب هلق؟" are the name of a place, or another spelling of a governorate."""
    asked = [w for w in frame.hard_constraints.get("asks_whether_to_go_to", []) if len(w) > 2]
    if not asked:
        return False
    if match:
        return all(match.holds(w) for w in asked)
    before = frame.hard_constraints.get("governorate_ids")
    _apply_governorate_spellings(conn, turn, frame)
    return not before and bool(frame.hard_constraints.get("governorate_ids"))


def _place_that_is_asked_about(
    conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame, match: Optional[NameMatch], named: List[RetrievedCandidate]
) -> List[RetrievedCandidate]:
    """The place in "هل تدمر آمنة؟". "السفر لدير الزور آمن؟" is about the governorate, not about "السوق المقبّى (دير الزور)"."""
    words = split_words(turn.clean_text)
    everyday = [m for m in match_place_and_dish_names(conn, turn.clean_text) if m.is_place and not is_called_by_its_name(m, words)]
    if any(match is None or match.covered_words <= len(m.matched_words) for m in everyday):
        frame.governorate_ids = frame.hard_constraints.get("governorate_ids") or [g for g in (frame.context_governorate,) if g]
        return []  # "هل البلد آمنة؟" is not about Daraa al-Balad
    if named and match:
        area = GOVERNORATE_NAMES.get(named[0].governorate_id, ("", ""))
        if not any(is_named(*area, words) for words in (match.words, tuple(map(strip_proclitic_token, match.words)))):
            return named
    _apply_dictionary_names(conn, turn, frame)
    return _retrieve_named_places(conn, turn, frame)[:1]


def _look_up_the_town_that_may_be_unsafe(conn: sqlite3.Connection, turn: NormalizedTurn, frame: QueryFrame) -> None:
    """ "Is Manbij safe?": no record has that name, but the dictionary knows that it is in Aleppo Governorate, which has facts of its own."""
    asks = frame.hard_constraints
    words = split_words(turn.clean_text)
    called = match_place_and_dish_names(conn, turn.clean_text) or short_name_asked_about(conn, words)
    towns = [
        m for m in called
        if m.is_place and m.governorate_id in GOVERNORATE_NAMES and is_called_by_its_name(m, words)
        # "Al-Ghouta, Homs" is a quarter. Who asks about "الغوطة" means the one around Damascus
        and ("," not in m.canonical_en or is_reference_only(m.governorate_id) or is_said_to_be_a_quarter(m, words))
    ]
    if asks.get("governorate_ids") or asks["whole_country"]:
        return
    if not towns and (areas := closed_areas_called(conn, turn.clean_text).named):
        frame.governorate_ids = sorted(areas)  # "هل عتيل آمنة؟": the dictionary does not have that village
    if len(towns) != 1:
        return
    homes = governorates_called(conn, towns[0], with_what_it_is_not=False)
    if len(homes) <= _MAX_HOMES_OF_A_TOWN:
        frame.governorate_ids = [g for g in GOVERNORATE_NAMES if g in homes]
        asks["town_that_may_be_unsafe"] = (towns[0].canonical_ar, towns[0].canonical_en.split(",")[0])


def _names_another_first(match: NameMatch, first: RetrievedCandidate) -> bool:
    """True when the message is the name of a record, but `first` is something else there: a camp site, a market or a road."""
    is_sight = any(r.table in SIGHT_TABLES for r in match.records.values())
    if not (match.is_whole_question and (match.is_exact or (is_sight and len(match.words) >= 2))):
        return False
    if (first.source_table, first.slug) in {(r.table, r.slug) for r in match.records.values()}:
        return False
    if first.source_table not in SIGHT_TABLES:
        return True
    if match.is_exact:  # "تل براك" is a place of its own, not only a part of "تل موزان وتل براك"
        return not is_named(first.name_ar, first.name_en, match.words)
    return not (carries_name(first.name_ar, match.words) or carries_name(first.name_en, match.words))


def retrieve_for_frame(
    turn: NormalizedTurn,
    frame: QueryFrame,
    *,
    db_path: Path | str = DEFAULT_DB_PATH,
    limit: int = 6,
) -> List[RetrievedCandidate]:
    """Retrieve candidates for `QueryFrame.primary_intent`, labelled with canonical governorate names."""
    found = _with_facts(_retrieve_by_name_and_intent(turn, frame, db_path=Path(db_path), limit=limit), db_path)
    found = _warn_of_the_areas_named(turn, frame, found, Path(db_path))
    if not frame.near and frame.road != "abroad" and frame.entity_resolution_type != "NAMED_ENTITY" and any(c.source_table in _OUTINGS for c in found):
        found = _say_what_is_outside_the_city(turn, frame, found, Path(db_path))
    if frame.stay_wishes and found:
        frame.unknown_wishes = _wishes_without_record(frame, found, Path(db_path))
    # "مشروع دمر" is a quarter of Damascus, and the word also means "destroyed"
    return _whose_past_is_asked(turn, frame, found) if asks_about_history(turn.normalized_ar) and frame.primary_intent != "is_it_safe" else found


def _warn_of_the_areas_named(turn: NormalizedTurn, frame: QueryFrame, found: List[RetrievedCandidate], db_path: Path) -> List[RetrievedCandidate]:
    """The warning for Quneitra goes with every answer to a question that names Umm Batna, whatever was found or not."""
    if not db_path.exists():
        return found
    said = frame.hard_constraints.get("governorate_ids") or ()
    with SyriaOfflineSearchDB(db_path) as db:
        conn = db._conn  # noqa: SLF001 - intentional internal read-only adapter reuse
        areas, also_in = closed_areas_called(conn, turn.clean_text, says_where=bool(said))
        if turn.latin_text and not areas:
            areas = closed_areas_called(conn, turn.latin_text).named  # "7adar aman?"
    beside = {word for place in frame.near for word in split_words(f"{place.name_ar} {place.name_en}")}
    if areas and frame.governorate_ids and not any(map(is_reference_only, frame.governorate_ids)) and all(beside.issuperset(name) for name in areas.values()):
        also_in, areas = set(areas), {}  # "hotels in Qanawat" are those of the quarter in Damascus, which the dictionary does not have
    if areas:
        also_in = set()
        frame.hard_constraints["warned_by_a_name"] = set(areas).isdisjoint([*said, *frame.hard_constraints.get("areas", ())])
        frame.hard_constraints["areas"] = sorted({*areas, *frame.hard_constraints.get("areas", ())})
    if also_in.difference(c.governorate_id for c in found[:_MAX_SHOWN]) and not frame.same_name_governorates:
        frame.same_name_governorates = [*frame.governorate_ids, *sorted(also_in.difference(frame.governorate_ids))]
    if areas and not said and not frame.road and frame.primary_intent in _ABOUT_A_PLACE_INTENTS and all(c.governorate_id not in areas and not c.named_in_question for c in found):
        return []  # a beach in Latakia called Umm al-Tuyour is no answer to "can I go to Umm Batna?"
    return found


def _say_what_is_outside_the_city(turn: NormalizedTurn, frame: QueryFrame, found: List[RetrievedCandidate], db_path: Path) -> List[RetrievedCandidate]:
    """ "شو بشوف بحمص؟" lists Palmyra, which is in the same governorate but 144 km from the city. In one day, the city comes first."""
    with SyriaOfflineSearchDB(db_path) as db:
        conn = db._conn  # noqa: SLF001 - intentional internal read-only adapter reuse
        if find_spots(conn, turn.clean_text, match_place_and_dish_names(conn, turn.clean_text), frame.governorate_ids, frame.context_governorate, frame.neighborhoods):
            return found  # "متحف تدمر" is not about the city of Homs
        _mark_what_is_outside_the_city(conn, [c for c in found if c.governorate_id in frame.governorate_ids])
    return _city_first_in_one_day(turn.clean_text, found)


def _city_first_in_one_day(question: str, found: List[RetrievedCandidate]) -> List[RetrievedCandidate]:
    return sorted(found, key=lambda c: "outside_ar" in c.extra) if _ONE_DAY_RE.search(question) else found


def _mark_what_is_outside_the_city(conn: sqlite3.Connection, candidates: List[RetrievedCandidate]) -> None:
    for cand in candidates:
        if cand.source_table in _OUTINGS and (far := km_outside_the_city(conn, cand.governorate_id, cand.name_ar, cand.lat, cand.lon)):
            arabic, english = GOVERNORATE_NAMES[far[0]]
            km = round(far[1])
            cand.extra |= {"says_how_far": True, "outside_ar": f"، نحو {km} كم من مدينة {arabic}", "outside_en": f", about {km} km from {english} city"}


def _whose_past_is_asked(turn: NormalizedTurn, frame: QueryFrame, found: List[RetrievedCandidate]) -> List[RetrievedCandidate]:
    """Only the sights that a question about the past names, one record each: not others of their kind or the road there."""
    asked = [turn.clean_text, *frame.canonical_names]
    named: List[RetrievedCandidate] = []
    for cand in found:
        if (cand.source_table not in SIGHT_TABLES and cand.history is None) or not (cand.named_in_question or _name_in(cand, asked)[0]):
            continue
        if cand.history is None or all(cand.history is not c.history for c in named):
            named.append(cand)
    return named or found


def retrieve_top_places(governorate_id: str, *, question: str = "", db_path: Path | str = DEFAULT_DB_PATH, limit: int = 4) -> List[RetrievedCandidate]:
    """The ranked places of one governorate, for a question about it that no record answers."""
    with SyriaOfflineSearchDB(Path(db_path)) as db:
        overview = _retrieve_governorate_overview(db._conn, governorate_id, limit=limit)  # noqa: SLF001
        _mark_what_is_outside_the_city(db._conn, overview)  # noqa: SLF001
    return _with_facts(_city_first_in_one_day(question, overview), db_path)


def _with_facts(candidates: List[RetrievedCandidate], db_path: Path | str) -> List[RetrievedCandidate]:
    add_visit_facts(candidates, db_path)
    for cand in candidates:
        cand.governorate_label = governorate_name(cand.governorate_id, is_en=True)
        cand.governorate_label_ar = governorate_name(cand.governorate_id)
    return candidates


def _retrieve_by_intent(
    turn: NormalizedTurn, frame: QueryFrame, *, db_path: Path | str = DEFAULT_DB_PATH, limit: int = 6
) -> List[RetrievedCandidate]:
    """What the intent finds. "قلاع حمص وحماة" gets the best of each governorate in turn, so that none is left out."""
    if frame.primary_intent in _LISTS_PLACES_INTENTS and not frame.needs_clarification and Path(db_path).exists():
        with SyriaOfflineSearchDB(Path(db_path)) as db:
            _apply_governorate_spellings(db._conn, turn, frame)  # noqa: SLF001 - intentional internal read-only adapter reuse
        if 1 < len(frame.governorate_ids) <= _MAX_AREAS_IN_ONE_ANSWER:
            return _retrieve_from_each_governorate(turn, frame, db_path=db_path, limit=limit)
    return _retrieve_for_intent(turn, frame, db_path=db_path, limit=limit)


def _retrieve_from_each_governorate(
    turn: NormalizedTurn, frame: QueryFrame, *, db_path: Path | str, limit: int
) -> List[RetrievedCandidate]:
    lists: List[List[RetrievedCandidate]] = []
    for governorate in frame.governorate_ids:
        part = frame.model_copy(deep=True, update={"governorate_ids": [governorate]})
        part.hard_constraints["governorate_ids"] = [governorate]
        lists.append(_retrieve_for_intent(turn, part, db_path=db_path, limit=limit))
        # The evidence gate also needs the names that the search found behind other spellings
        frame.canonical_names += [n for n in part.canonical_names if n not in frame.canonical_names]
        frame.subject_tokens += [t for t in part.subject_tokens if t not in frame.subject_tokens]
    # A dish of the whole country is in the list of each governorate
    in_turn: Dict[Tuple[str, str], RetrievedCandidate] = {}
    for cand in (c for row in zip_longest(*lists) for c in row if c is not None):
        in_turn.setdefault((cand.source_table, cand.slug), cand)
    return _dedup_candidates(list(in_turn.values()))[:limit]


def _retrieve_for_intent(
    turn: NormalizedTurn,
    frame: QueryFrame,
    *,
    db_path: Path | str = DEFAULT_DB_PATH,
    limit: int = 6,
) -> List[RetrievedCandidate]:
    """Retrieve domain-appropriate candidates strictly matched to `QueryFrame.primary_intent`."""
    path = Path(db_path)
    if not path.exists():
        return []

    intent = frame.primary_intent
    if intent == "out_of_scope":
        return []

    candidates: List[RetrievedCandidate] = []
    with SyriaOfflineSearchDB(path) as db:
        conn = db._conn  # noqa: SLF001 - intentional internal read-only adapter reuse

        _apply_governorate_spellings(conn, turn, frame)
        if frame.needs_clarification:
            return []
        if intent in ("complaints_audit", "official_contacts"):
            return _retrieve_contacts(db, turn, frame, limit=limit)

        explained = _explain_word_candidates(conn, turn)
        if explained is not None:
            return explained
        if intent == "money_and_payment":
            return _retrieve_traveler_facts(conn, frame.hard_constraints["money_topics"])
        if intent == "is_it_safe":
            about = [] if frame.hard_constraints["whole_country"] else frame.governorate_ids
            return _retrieve_traveler_facts(conn, frame.hard_constraints["safety_topics"], about=about)  # never leave one out in silence
        _apply_dictionary_names(conn, turn, frame)
        named = _retrieve_named_places(conn, turn, frame) if intent in _ABOUT_A_PLACE_INTENTS else []
        search_text = turn.clean_text

        if (
            frame.entity_resolution_type == "LOCATION_OVERVIEW"
            and len(frame.governorate_ids) == 1
            and not frame.neighborhoods
            and not frame.canonical_names
            and not named
        ):
            overview = _retrieve_governorate_overview(conn, frame.governorate_ids[0], limit=limit)
            if overview:
                return overview
            # Every spelling of the governorate finds the same records
            search_text = GOVERNORATE_NAMES[frame.governorate_ids[0]][0]

        # Cross-table NAMED_ENTITY resolution via unified catalog_fts (all 20 curated tables!)
        if frame.entity_resolution_type == "NAMED_ENTITY" and frame.named_entity_candidate:
            exclude: tuple[str, ...] = ("dishes",) if intent in ("dining_discovery", "specialty_coffee", "evening_culture", "stays") else ()
            named_hits = _search_catalog_fts(
                conn,
                frame.named_entity_candidate,
                frame,
                exclude_tables=exclude,
                question=turn.clean_text,
                limit=limit,
            )
            if named_hits:
                deduped = _named_first(named, _dedup_candidates(named_hits), frame, turn.clean_text)
                return _attach_crowd_hints(conn, _attach_directions_if_asked(conn, turn, deduped), max_items=3)

        if intent == "stays":
            v2_stays = _retrieve_stays_v2(conn, turn, frame, limit=limit)
            if v2_stays:
                return v2_stays
            gov = frame.governorate_ids[0] if frame.governorate_ids else None
            stays = db.search_stays(
                governorate=gov,
                stay_type=turn.clean_text,
                require_solar_24h=bool(frame.hard_constraints.get("solar_24h")),
                limit=limit,
            )
            for s in stays:
                candidates.append(
                    RetrievedCandidate(
                        source_table="stays_guide",
                        slug=str(s.get("slug", "")),
                        name_ar=str(s.get("name_ar", "")),
                        name_en=str(s.get("name_en", "")),
                        governorate_id=str(s.get("governorate_id", "")),
                        category=str(s.get("stay_type", "stay")),
                        summary_ar=str(s.get("notes_ar", "")),
                        summary_en=f"Platform: {s.get('booking_platform','')} | Solar 24h: {bool(s.get('power_24h_solar'))}",
                        score=8.0,
                        matched_subject_tokens=["stay"],
                        extra={
                            "power_24h_solar": bool(s.get("power_24h_solar")),
                            "pay_on_arrival": bool(s.get("pay_on_arrival")),
                            "booking_platform": s.get("booking_platform", ""),
                            "booking_url": s.get("booking_url", ""),
                        },
                    )
                )
            return candidates

        if intent == "city_commute":
            commute_hits = _retrieve_transit_routes(conn, frame, limit=limit)
            if any(k in turn.normalized_ar for k in ("كراج", "بولمان", "محطة", "terminal", "garage")):
                term_hits = _search_catalog_fts(
                    conn,
                    turn.clean_text,
                    frame,
                    allowed_domains=("transit",),
                    limit=limit,
                )
                seen_s = {c.slug for c in term_hits}
                return (term_hits + [c for c in commute_hits if c.slug not in seen_s])[:limit]
            return commute_hits

        if intent == "cultural_music_events":
            ev_hits = _retrieve_cultural_events(conn, frame, limit=limit)
            if ev_hits:
                return ev_hits

        if intent == "intercity_transit":
            stations: List[RetrievedCandidate] = []
            # Batch P3b: Pullman terminals & central microbus hubs (40 records, 14/14 govs)
            if any(k in turn.normalized_ar for k in ("كراج", "بولمان", "محطة", "انطلاق", "pullman", "terminal", "garage")):
                try:
                    if frame.governorate_ids:
                        ph = ", ".join("?" for _ in frame.governorate_ids)
                        t_rows = [
                            dict(r)
                            for r in conn.execute(
                                f"SELECT * FROM pullman_terminals WHERE governorate_id IN ({ph}) LIMIT 6;",
                                frame.governorate_ids,
                            ).fetchall()
                        ]
                    else:
                        t_rows = [dict(r) for r in conn.execute("SELECT * FROM pullman_terminals LIMIT 8;").fetchall()]
                    for t in t_rows:
                        stations.append(
                            RetrievedCandidate(
                                source_table="pullman_terminals",
                                slug=str(t.get("slug", "")),
                                name_ar=str(t.get("name_ar", "")),
                                name_en=str(t.get("name_en", "")),
                                governorate_id=str(t.get("governorate_id", "")),
                                category=str(t.get("terminal_type") or "pullman_terminal"),
                                summary_ar=str(t.get("contextual_header_ar") or t.get("notes") or ""),
                                summary_en=str(t.get("contextual_header_en") or ""),
                                lat=t.get("lat"),
                                lon=t.get("lon"),
                                score=9.2,
                                matched_subject_tokens=["terminal"],
                            )
                        )
                except sqlite3.OperationalError:
                    pass
            if stations:
                return stations[:limit]
            if _AT_THE_AIRPORT_RE.search(" ".join(split_words(turn.clean_text))):
                if (at_the_airport := _without_the_airport(turn, frame)) is not None:
                    return _retrieve_by_name_and_intent(at_the_airport, frame, db_path=db_path, limit=limit)
                if not says_more_than_the_way(turn.clean_text, [p for p in places_with_a_road(conn) if p.id in frame.governorate_ids], ("airport", "مطار")):
                    frame.hard_constraints["service_not_on_record"], frame.topic_recognised = FLIGHT, False  # "كيف بوصل على مطار حلب"
                return []
            for tr in db.get_transit_and_ecosystem(category=turn.clean_text)[:limit]:
                candidates.append(
                    RetrievedCandidate(
                        source_table="transit_and_crossings",
                        slug=str(tr.get("slug", "")),
                        name_ar=str(tr.get("name_ar", "")),
                        name_en=str(tr.get("name_en", "")),
                        governorate_id="nationwide",
                        category=str(tr.get("category", "transit")),
                        summary_ar=str(tr.get("details_ar", "")),
                        summary_en=str(tr.get("details_en", "")),
                        score=7.5,
                        matched_subject_tokens=["transit"],
                        extra={"reference_url": tr.get("reference_url", "")},
                    )
                )
            return candidates

        if intent in ("specialty_coffee", "evening_culture"):
            candidates.extend(_retrieve_evening_zones(conn, frame, limit=limit))
            if intent == "specialty_coffee":
                candidates.extend(_retrieve_culinary_districts(conn, frame, limit=2))
            candidates.sort(key=lambda c: (-c.score, c.slug))
            return candidates[:limit]

        if intent == "religious_heritage":
            faith_hits = _retrieve_faith_sites(conn, frame, limit=limit)
            if faith_hits:
                return _named_first(named, faith_hits, frame, turn.clean_text)

        if intent == "dining_discovery":
            # 0. Evidence-based V2.3 ranked food places
            candidates.extend(_retrieve_ranked_food_places(conn, frame, limit=5))
            # 1. Real curated culinary districts across all 14 governorates (Batch P0 / Folder 22)
            candidates.extend(_retrieve_culinary_districts(conn, frame, limit=3))
            # 2. Dishes matched by region_cluster & food keywords
            candidates.extend(_retrieve_dishes(conn, frame, limit=2))
            # 3. Strictly food/sweet/coffee places ONLY (never stadiums/palaces/viewpoints!)
            gov_filter = frame.governorate_ids[0] if len(frame.governorate_ids) == 1 else None
            place_hits = db.search_places(search_text, governorate=gov_filter, limit=15)
            for p in place_hits:
                cat = str(p.get("category", "")).lower()
                if not any(m in cat for m in _FOOD_CATEGORY_MARKERS) or cat in _NON_DINING_CATEGORIES:
                    continue
                blob = f"{p.get('name_ar','')} {p.get('name_en','')} {p.get('summary_ar','')}"
                matched = match_tokens(blob, frame.subject_tokens)
                candidates.append(
                    RetrievedCandidate(
                        source_table="places",
                        slug=str(p.get("slug", "")),
                        name_ar=str(p.get("name_ar", "")),
                        name_en=str(p.get("name_en", "")),
                        governorate_id=str(p.get("governorate_id", "")),
                        category=cat,
                        summary_ar=str(p.get("summary_ar", "")),
                        summary_en=str(p.get("summary_en", "")),
                        lat=p.get("lat"),
                        lon=p.get("lon"),
                        unesco_status=str(p.get("unesco_status", "none")),
                        unesco_year=p.get("unesco_year"),
                        score=round(float(p.get("score", 0.0)), 3),
                        matched_subject_tokens=matched,
                    )
                )
            candidates.sort(key=lambda c: (-c.score, c.slug))
            return candidates[:limit]

        if intent == "outdoor_activity":
            if named and not frame.governorate_ids:
                # Walks near the place asked about, not anywhere in the country
                frame.governorate_ids = [named[0].governorate_id]
            v2_outdoor = _retrieve_outdoor_v2(conn, frame, limit=limit)
            if v2_outdoor:
                return _named_first(named, v2_outdoor, frame, turn.clean_text)[:limit]
            gov = frame.governorate_ids[0] if frame.governorate_ids else None
            for ini in db.find_initiatives(activity_type=turn.clean_text, governorate=gov, limit=3):
                candidates.append(
                    RetrievedCandidate(
                        source_table="initiatives",
                        slug=str(ini.get("slug", "")),
                        name_ar=str(ini.get("name_ar", "")),
                        name_en=str(ini.get("name_en", "")),
                        governorate_id=str(ini.get("governorate_id", "")),
                        category=str(ini.get("activity_type", "initiative")),
                        summary_ar=str(ini.get("summary_ar", "")),
                        summary_en="",
                        score=8.5,
                        matched_subject_tokens=["outdoor"],
                        extra={"difficulty": ini.get("difficulty", ""), "reference_url": ini.get("reference_url", "")},
                    )
                )
            for p in db.search_places(turn.clean_text, governorate=gov, limit=8):
                cat = str(p.get("category", "")).lower()
                if not any(m in cat for m in _OUTDOOR_CATEGORY_MARKERS):
                    continue
                candidates.append(
                    RetrievedCandidate(
                        source_table="places",
                        slug=str(p.get("slug", "")),
                        name_ar=str(p.get("name_ar", "")),
                        name_en=str(p.get("name_en", "")),
                        governorate_id=str(p.get("governorate_id", "")),
                        category=cat,
                        summary_ar=str(p.get("summary_ar", "")),
                        summary_en=str(p.get("summary_en", "")),
                        lat=p.get("lat"),
                        lon=p.get("lon"),
                        unesco_status=str(p.get("unesco_status", "none")),
                        score=round(float(p.get("score", 0.0)), 3),
                        matched_subject_tokens=match_tokens(f"{p.get('name_ar','')} {p.get('summary_ar','')}", frame.subject_tokens),
                    )
                )
            return candidates[:limit]

        # Medical tourism: NEVER return unverified scraped clinics
        if intent == "medical_wellness":
            return []

        # Default: heritage / religious / general places with hard governorate constraint when unambiguous
        gov_filter = frame.governorate_ids[0] if len(frame.governorate_ids) == 1 else None
        place_hits = db.search_places(search_text, governorate=gov_filter, limit=max(limit, 12))
        for p in place_hits:
            blob = f"{p.get('name_ar','')} {p.get('name_en','')} {p.get('aliases_ar','')} {p.get('summary_ar','')}"
            matched = match_tokens(blob, frame.subject_tokens)
            candidates.append(
                RetrievedCandidate(
                    source_table="places",
                    slug=str(p.get("slug", "")),
                    name_ar=str(p.get("name_ar", "")),
                    name_en=str(p.get("name_en", "")),
                    governorate_id=str(p.get("governorate_id", "")),
                    category=str(p.get("category", "")),
                    summary_ar=str(p.get("summary_ar", "")),
                    summary_en=str(p.get("summary_en", "")),
                    lat=p.get("lat"),
                    lon=p.get("lon"),
                    unesco_status=str(p.get("unesco_status", "none")),
                    unesco_year=p.get("unesco_year"),
                    score=round(float(p.get("score", 0.0)), 3),
                    matched_subject_tokens=matched,
                    aliases_ar=str(p.get("aliases_ar") or ""),
                    trust_tier=str(p.get("trust_tier") or ""),
                )
            )
        # Batch P3a: Query historic_hammams table directly when user asks about hammams/bathhouses
        hammam_tok = next((t for t in frame.subject_tokens if t in ("حمامات", "حمام", "الحمامات", "الحمام", "hammam", "hammams", "bathhouse")), None)
        if hammam_tok:
            try:
                sql = "SELECT h.*, g.name_en AS governorate_en, g.name_ar AS governorate_ar FROM historic_hammams h LEFT JOIN governorates g ON g.id = h.governorate_id"
                params_h: List[Any] = []
                if gov_filter:
                    sql += " WHERE h.governorate_id = ?"
                    params_h.append(gov_filter)
                sql += " ORDER BY CASE h.conservation_access_status WHEN 'operating_bathhouse' THEN 0 WHEN 'museum_or_cultural_venue' THEN 1 ELSE 2 END LIMIT 8;"
                for row in conn.execute(sql, params_h).fetchall():
                    hr = dict(row)
                    status_note = f" [{hr['conservation_access_status']}]" if hr.get("conservation_access_status") else ""
                    sched_note = f" — {hr['gender_schedule_note_ar']}" if hr.get("gender_schedule_note_ar") else ""
                    candidates.append(
                        RetrievedCandidate(
                            source_table="historic_hammams",
                            slug=str(hr.get("slug", "")),
                            name_ar=str(hr.get("name_ar", "")),
                            name_en=str(hr.get("name_en", "")),
                            governorate_id=str(hr.get("governorate_id", "")),
                            category="historic_hammam",
                            summary_ar=f"{hr.get('summary_ar') or hr.get('contextual_header_ar') or ''}{status_note}{sched_note}",
                            summary_en=str(hr.get("summary_en") or hr.get("contextual_header_en") or ""),
                            lat=hr.get("lat"),
                            lon=hr.get("lon"),
                            unesco_status="inscribed" if hr.get("unesco_status") == "inscribed" else "none",
                            score=24.0,
                            matched_subject_tokens=[hammam_tok],
                        )
                    )
            except sqlite3.OperationalError:
                pass
            # Also match singular stem "حمام" inside places when user asks plural "حمامات"
            try:
                sql = "SELECT p.*, g.name_en AS governorate_en, g.name_ar AS governorate_ar FROM places p JOIN governorates g ON g.id = p.governorate_id WHERE (p.name_ar LIKE '%حمام%' OR p.name_en LIKE '%hammam%' OR p.name_en LIKE '%bath%')"
                params_p: List[Any] = []
                if gov_filter:
                    sql += " AND p.governorate_id = ?"
                    params_p.append(gov_filter)
                for row in conn.execute(sql + " LIMIT 4;", params_p).fetchall():
                    pr = dict(row)
                    if not any(c.slug == pr.get("slug") for c in candidates):
                        candidates.append(
                            RetrievedCandidate(
                                source_table="places",
                                slug=str(pr.get("slug", "")),
                                name_ar=str(pr.get("name_ar", "")),
                                name_en=str(pr.get("name_en", "")),
                                governorate_id=str(pr.get("governorate_id", "")),
                                category=str(pr.get("category", "")),
                                summary_ar=str(pr.get("summary_ar", "")),
                                summary_en=str(pr.get("summary_en", "")),
                                lat=pr.get("lat"),
                                lon=pr.get("lon"),
                                unesco_status=str(pr.get("unesco_status", "none")),
                                score=20.0,
                                matched_subject_tokens=[hammam_tok],
                            )
                        )
            except sqlite3.OperationalError:
                pass

        # Batch P3c/d/e: Direct lookup across museums, artisan_crafts, souqs_and_khans, archaeological_sites
        _p3_table_triggers = (
            ("museums", ("متحف", "متاحف", "museum", "museums"), "museum", 21.0),
            ("artisan_crafts", ("حرف", "حرفة", "صناعة", "صابون", "بروكار", "نحاس", "فسيفساء", "craft", "artisan", "soap", "brocade"), "artisan_craft", 20.5),
            ("souqs_and_khans", ("سوق", "اسواق", "أسواق", "خان", "خانات", "بازار", "souq", "souk", "khan", "bazaar"), "souq_or_khan", 20.5),
            ("archaeological_sites", ("قلعة", "قلاع", "حصن", "تل", "اثار", "آثار", "citadel", "castle", "fortress", "archaeological"), "archaeological_site", 20.0),
        )
        for tbl_name, triggers, cat_label, base_score in _p3_table_triggers:
            hit_tok = next((t for t in frame.subject_tokens if any(tr in t for tr in triggers)), None)
            if not hit_tok:
                continue
            try:
                sql = f"SELECT t.*, g.name_en AS governorate_en, g.name_ar AS governorate_ar FROM {tbl_name} t LEFT JOIN governorates g ON g.id = t.governorate_id"
                params_t: List[Any] = []
                if gov_filter:
                    sql += " WHERE t.governorate_id = ?"
                    params_t.append(gov_filter)
                for row in conn.execute(sql + " LIMIT 6;", params_t).fetchall():
                    tr = dict(row)
                    if any(c.slug == tr.get("slug") for c in candidates):
                        continue
                    blob = f"{tr.get('name_ar','')} {tr.get('name_en','')} {tr.get('contextual_header_ar','')}"
                    matched = match_tokens(blob, frame.subject_tokens) or [hit_tok]
                    candidates.append(
                        RetrievedCandidate(
                            source_table=tbl_name,
                            slug=str(tr.get("slug", "")),
                            name_ar=str(tr.get("name_ar", "")),
                            name_en=str(tr.get("name_en", "")),
                            governorate_id=str(tr.get("governorate_id", "")),
                            category=cat_label,
                            summary_ar=str(tr.get("contextual_header_ar") or tr.get("access_note_ar") or ""),
                            summary_en=str(tr.get("contextual_header_en") or tr.get("access_note_en") or ""),
                            lat=tr.get("lat"),
                            lon=tr.get("lon"),
                            unesco_status="inscribed" if tr.get("unesco_status") == "inscribed" else ("tentative" if tr.get("unesco_status") == "tentative" else "none"),
                            score=base_score,
                            matched_subject_tokens=matched,
                        )
                    )
            except sqlite3.OperationalError:
                pass
        candidates.sort(key=_relevance_order(frame, turn.clean_text))
        # Merge cross-table catalog_fts hits so any entity in any of the 20 curated tables is discoverable!
        existing_keys = {(c.source_table, c.slug) for c in candidates}
        for fc in _search_catalog_fts(conn, search_text, frame, limit=limit):
            if (fc.source_table, fc.slug) not in existing_keys:
                candidates.append(fc)
                existing_keys.add((fc.source_table, fc.slug))
        candidates.sort(key=_relevance_order(frame, turn.clean_text))
        deduped = _named_first(named, _dedup_candidates(candidates), frame, turn.clean_text)
        return _attach_crowd_hints(conn, _attach_directions_if_asked(conn, turn, deduped[:limit]), max_items=3)
