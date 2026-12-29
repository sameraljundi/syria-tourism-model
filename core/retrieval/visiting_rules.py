"""How to dress and behave at a mosque, a church, a synagogue, a shrine or a bathhouse, as its records say."""

from __future__ import annotations

import sqlite3
from functools import lru_cache
from typing import Dict, Iterable, List, NamedTuple, Tuple

from core.nlu.visiting_rules import places_to_visit
from core.retrieval.lexicon import index_for
from search_geo.arabic_normalizer import normalize_arabic

VISITING_RULES = "visiting_rules"  # the category of such a record in an answer

_NAMES = {  # by the tradition in the records
    "islamic": ("في الجوامع", "In mosques"),
    "christian": ("في الكنائس والأديرة", "In churches and monasteries"),
    "jewish": ("في الكنس", "In synagogues"),
    "druze_other": ("في المقامات", "In shrines"),
    "hammam": ("في الحمامات القديمة", "In old bathhouses"),
}
_TRADITIONS = {
    "mosque": ("islamic",),
    "church": ("christian",),
    "synagogue": ("jewish",),
    "shrine": ("druze_other", "islamic"),
    "hammam": ("hammam",),
    "bridge": (),  # a travel warning says that one
    "checkpoint": (),
    "official": (),
}
PLACES_OF_WORSHIP = ("mosque", "church")


class VisitingRules(NamedTuple):
    slug: str
    name_ar: str
    name_en: str
    lines_ar: List[str]
    lines_en: List[str]


def visiting_rules(conn: sqlite3.Connection, places: Iterable[str], named: Iterable[Tuple[str, str]] = ()) -> List[VisitingRules]:
    """The rules for these kinds of places (`PlaceToVisit`), or for the `named` records (governorate and Arabic name)."""
    rules, sites = index_for(conn, _rules_and_sites) or ({}, [])
    of_the_named = [t for governorate, name in named for t in _of_a_record(sites, governorate, name)]
    traditions = of_the_named or [t for place in places for t in _TRADITIONS[place]]
    return [rules[t] for t in dict.fromkeys(traditions) if t in rules]


def _of_a_record(sites: List[Tuple[str, str, str]], governorate: str, name: str) -> Iterable[str]:
    """What the place is, and else what its record says: the Armenian churches are recorded as "other" traditions."""
    kinds = places_to_visit(normalize_arabic(name))
    if kinds and kinds != ["shrine"]:
        return [t for kind in kinds for t in _TRADITIONS[kind]]
    # "التكية السليمانية وسوق المهن اليدوية" is also in the table of the places of worship
    return [tradition for g, site, tradition in sites if g == governorate and normalize_arabic(name).startswith(site)][:1]


@lru_cache(maxsize=4)
def _rules_and_sites(db_file: str, _mtime: float) -> Tuple[Dict[str, VisitingRules], List[Tuple[str, str, str]]]:
    """The rules of each tradition, whose sites all have the same text, and the tradition of each site."""
    rules: Dict[str, VisitingRules] = {}
    sites: List[Tuple[str, str, str]] = []
    with sqlite3.connect(db_file) as conn:
        try:
            rows = conn.execute(
                """SELECT governorate_id, name_ar, faith_tradition, etiquette_ar, etiquette_en, dress_code_note_ar, dress_code_note FROM faith_sites
                UNION ALL SELECT governorate_id, name_ar, 'hammam', etiquette_ar, etiquette_en, '', '' FROM historic_hammams;"""
            ).fetchall()
        except sqlite3.OperationalError:  # a pack from before the Arabic text about clothes
            return {}, []
    for governorate, name, tradition, manners_ar, manners_en, clothes_ar, clothes_en in rows:
        sites.append((governorate, normalize_arabic(name), tradition))
        if tradition not in rules:
            lines_ar = [*([f"اللباس: {clothes_ar}"] if clothes_ar else []), f"آداب الزيارة: {manners_ar}"]
            lines_en = [*([f"Clothes: {clothes_en}"] if clothes_en else []), f"Manners: {manners_en}"]
            rules[tradition] = VisitingRules(f"{VISITING_RULES}_{tradition}", *_NAMES[tradition], lines_ar, lines_en)
    return rules, sites
