"""What a traveler must know before going to a retrieved place: closed, damaged, restricted, or dangerous.

Many places are stored twice: once with the text that answers questions, once with the condition of the site.
A place gets the facts of every record that carries its name in the same governorate, and the strictest status wins.
When none carries its Arabic name, the English name decides ("جامع حلب الكبير" and "الجامع الأموي الكبير في حلب" are both
"Great Mosque of Aleppo"), then a name with a word more or less ("متحف شهبا", "متحف شهبا للفسيفساء"), then the
archaeological site around it ("Monumental Arch of Palmyra").
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from functools import lru_cache
from math import cos, hypot, radians
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Dict, FrozenSet, Iterable, List, NamedTuple, Optional, Set, Tuple

from core.governorates import GOVERNORATE_NAMES
from core.retrieval.history import histories
from core.retrieval.lexicon import BRACKETS_RE, SITE_WORDS, record_names, site_names, split_words
from core.retrieval.names import Key, is_name_within, name_key, whole_names

if TYPE_CHECKING:
    from core.retrieval.sqlite_retriever import RetrievedCandidate

_SITE_TABLES = ("archaeological_sites", "museums", "faith_sites", "souqs_and_khans", "historic_hammams")
_WALK_TABLES = ("nature_trails", "activities")
_STAY_TABLES = ("stays_v2", "stays_guide")
_STATUS_STRICTEST_FIRST = (
    "closed_needs_field_check",
    "restricted_access",
    "unknown_needs_field_check",
    "damaged_needs_field_check",
    "exterior_only",
    "partially_restored_needs_field_check",
    "partly_open_needs_field_check",
)
_GROUNDS_METERS = 250  # Records of one site are up to this far apart


class _SiteRecord(NamedTuple):
    table: str
    slug: str
    status: str
    advisory: str
    governorate_id: str = ""
    arabic_names: FrozenSet[Key] = frozenset()
    english_names: FrozenSet[Key] = frozenset()
    site_words: Tuple[FrozenSet[str], ...] = ()  # Of an archaeological site: what makes its name, in Arabic and English
    lat: Optional[float] = None
    lon: Optional[float] = None


_SiteIndex = Dict[Tuple[str, Tuple[str, ...]], List[_SiteRecord]]  # by governorate and name


@lru_cache(maxsize=4)
def _site_index(db_file: str, _mtime: float) -> Tuple[_SiteIndex, Dict[Tuple[str, str], _SiteRecord]]:
    """The records by governorate and name, and by table and slug."""
    index: _SiteIndex = {}
    by_slug: Dict[Tuple[str, str], _SiteRecord] = {}
    with closing(sqlite3.connect(db_file)) as conn:
        for table in _SITE_TABLES:
            advisory = "safety_advisory" if table == "archaeological_sites" else "''"
            rows = conn.execute(
                f"SELECT governorate_id, name_ar, name_en, slug, conservation_access_status, {advisory}, lat, lon FROM {table};"
            )
            for governorate, name_ar, name_en, slug, status, text, lat, lon in rows.fetchall():
                record = by_slug[table, slug] = _SiteRecord(
                    table, slug, status or "", text or "", governorate, whole_names(name_ar), whole_names(name_en),
                    tuple(map(_naming_words, (name_ar, name_en))) if table == "archaeological_sites" else (), lat, lon,
                )
                # Brackets hold another name of a site, but the town of a bathhouse or market: "حمام منجك (بصرى الشام)"
                names = site_names(name_ar) if table == "archaeological_sites" else dict(record_names(name_ar))
                for key in {*names, *_cityless(name_ar)}:
                    index.setdefault((governorate, key), []).append(record)
        # A list of restaurants can still name a house that closed: "بيت وكيل" was a hotel with a restaurant
        for table in _STAY_TABLES:
            rows = conn.execute(
                f"SELECT governorate_id, name_ar, slug FROM {table} JOIN place_history_records r USING (slug) WHERE r.source_table = ?;", (table,)
            )
            for governorate, name_ar, slug in rows.fetchall():
                for key, _ in record_names(name_ar):
                    index.setdefault((governorate, key), []).append(_SiteRecord(table, slug, "", ""))
        rows = conn.execute(
            "SELECT governorate_id, name_ar, list_id || '_' || rank FROM evidence_rankings WHERE open_status = 'restricted_access' "
            "AND surface_policy IN ('eligible_top5', 'show_with_disclaimer_[تحقّق محلياً]');"
        )
        for governorate, name_ar, slug in rows.fetchall():
            for key, _ in record_names(name_ar):
                index.setdefault((governorate, key), []).append(_SiteRecord("evidence_rankings", slug, "restricted_access", ""))
    return index, by_slug


def _cityless(name_ar: str) -> List[Tuple[str, ...]]:
    """The name that "جامع حلب الكبير" and "الجامع الكبير بحلب" share. One word ("متحف") is not enough of a name."""
    key = name_key(name_ar)
    return [key] if len(key) >= 2 else []


def _naming_words(name: str) -> FrozenSet[str]:
    """ "Palmyra" for "Archaeological Site of Palmyra": without brackets and words that every site can have."""
    return frozenset(w for w in split_words(BRACKETS_RE.sub(" ", name)) if w not in SITE_WORDS and len(w) >= 4)


def _strictest(statuses: List[str]) -> str:
    known = [s for s in _STATUS_STRICTEST_FIRST if s in statuses]
    return known[0] if known else next(filter(None, statuses), "")


def add_visit_facts(candidates: List["RetrievedCandidate"], db_path: Path | str) -> None:
    """Fill `access_status`, `history`, `site_advisory`, `safety_advisory` and `passes_through` of the places, walks and trips."""
    path = Path(db_path)
    try:
        index, by_slug = _site_index(str(path), path.stat().st_mtime)
        by_record = histories(str(path), path.stat().st_mtime)
    except (OSError, sqlite3.OperationalError):
        return
    for cand in candidates:
        cand.history = by_record.get((cand.source_table, cand.slug))
        if cand.source_table == "multi_day_itineraries":
            cand.passes_through = _governorates_of_trip(path, cand.slug)
        elif cand.source_table in ("inter_city_corridors", "transit_and_crossings"):
            cand.passes_through = cand.passes_through or [
                gid for gid, (ar, en) in GOVERNORATE_NAMES.items() if ar in cand.name_ar or en in cand.name_en
            ]
        elif cand.source_table in _WALK_TABLES and not cand.safety_advisory:  # a list of lakes has looked at the walks around each
            with closing(sqlite3.connect(path)) as conn:
                row = conn.execute(f"SELECT safety_advisory FROM {cand.source_table} WHERE slug = ?;", (cand.slug,)).fetchone()
            cand.safety_advisory = str(row[0] or "") if row else ""
        elif cand.source_table in ("places", "evidence_rankings", *_SITE_TABLES):
            own_records = ((cand.source_table, cand.slug), cand.described_by)
            cand.history = cand.history or by_record.get(cand.described_by)
            itself = {by_slug[ref] for ref in own_records if ref in by_slug}
            same_place = _add_site_facts(cand, itself, index, by_slug.values())
            if cand.history is None and same_place:
                # A record that takes its condition from the site around it takes the dates too: the arch of Palmyra
                around = [by_record.get((r.table, r.slug)) for r in same_place if r.table in (*_SITE_TABLES, *_STAY_TABLES)]
                cand.history = around[0] if around and all(h is around[0] for h in around) else None


def _governorates_of_trip(path: Path, slug: str) -> List[str]:
    with closing(sqlite3.connect(path)) as conn:
        row = conn.execute("SELECT governorates_json FROM multi_day_itineraries WHERE slug = ?;", (slug,)).fetchone()
    names = json.loads(row[0] or "[]") if row else []
    return [gid for gid, (_, name_en) in GOVERNORATE_NAMES.items() if name_en in names]


def _same_place_by_other_name(cand: "RetrievedCandidate", records: Iterable[_SiteRecord]) -> Set[_SiteRecord]:
    """For a place without a record under its Arabic name. The first rule that finds records of one status decides."""
    nearby = [r for r in records if r.governorate_id == cand.governorate_id]
    english, arabic = whole_names(cand.name_en), whole_names(cand.name_ar)
    words = [frozenset(split_words(name)) for name in (cand.name_ar, cand.name_en)]
    same_by: Tuple[Callable[[_SiteRecord], bool], ...] = (
        lambda r: not english.isdisjoint(r.english_names),
        # Arabic names begin with what the place is, so "قلعة جزيرة أرواد" is not "جزيرة أرواد"
        lambda r: any(is_name_within(a, b) or is_name_within(b, a) for a in arabic for b in r.arabic_names),
        lambda r: any(w and w <= own for w, own in zip(r.site_words, words)) and _is_close(cand, r),
    )
    for is_same in same_by:
        found = [r for r in nearby if is_same(r)]
        if len({r.status for r in found}) == 1:
            return set(found)
    return set()


def _is_close(cand: "RetrievedCandidate", record: _SiteRecord) -> bool:
    if None in (cand.lat, cand.lon, record.lat, record.lon):
        return False
    north = (cand.lat - record.lat) * 111_320
    east = (cand.lon - record.lon) * 111_320 * cos(radians(cand.lat))
    return hypot(north, east) <= _GROUNDS_METERS


def _add_site_facts(
    cand: "RetrievedCandidate", itself: Set[_SiteRecord], index: _SiteIndex, records: Iterable[_SiteRecord]
) -> Set[_SiteRecord]:
    """Fill the condition and the dangers, and return the records of the same place that they come from."""
    same_place = set(itself)
    part_of_it: Set[_SiteRecord] = set()
    names = site_names(cand.name_ar, cand.other_names) | {key: True for key in _cityless(cand.name_ar)}
    for key, is_own_name in names.items():
        (same_place if is_own_name else part_of_it).update(index.get((cand.governorate_id, key), ()))
    if not same_place:
        same_place = _same_place_by_other_name(cand, records)
    # A closed part does not close the place, but its dangers count ("قلعة المضيق" for Apamea)
    cand.access_status = _strictest([cand.access_status, *sorted(r.status for r in same_place)])
    cand.site_advisory = " ".join(sorted({r.advisory for r in same_place | part_of_it if r.advisory} | {cand.site_advisory} - {""}))  # a list of places around a city knows the ground
    return same_place
