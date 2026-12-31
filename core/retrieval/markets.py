"""The recorded markets that are known for what somebody wants to buy."""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any, Dict, FrozenSet, List, NamedTuple, Sequence

from core.governorates import GOVERNORATE_NAMES
from core.nlu.shopping import GOODS
from core.retrieval.left_out import governorates_named_in
from core.retrieval.lexicon import split_words
from search_geo.arabic_normalizer import normalize_arabic

# "open", then "partly open", then the damaged ones, each with its note. A closed market is no answer
_OPEN_FIRST = ("open_to_visitors", "partly_open_needs_field_check", "partially_restored_needs_field_check", "damaged_needs_field_check")
# These goods passed through a khan centuries ago
_LONG_AGO = re.compile(r"caravan|imported|imports|trade goods|historical")
_NOT_FOR_TRAVELERS = ("quneitra", "as_suwayda")


class Market(NamedTuple):
    table: str
    slug: str
    governorate_id: str
    ranking: Dict[str, Any]


def markets_for(conn: sqlite3.Connection, goods: Sequence[str], governorates: Sequence[str]) -> List[Market]:
    """All markets for no goods. For the whole country, the first of each governorate comes before the second of any."""
    found: List[Market] = []
    names: Dict[str, List[FrozenSet[str]]] = {}
    for r in conn.execute("SELECT * FROM souqs_and_khans;").fetchall():
        sold = json.loads(r["traditional_goods_json"] or "[]")
        is_khan = r["archetype"] in ("historic_khan", "caravanserai")
        if r["conservation_access_status"] not in _OPEN_FIRST or not _is_asked_about(r, governorates) or is_khan and (not goods or any(_LONG_AGO.search(s) for s in sold)):
            continue
        known_for = [i for i, s in enumerate(sold) if any(GOODS[g].sold.search(s) for g in goods)]  # the main goods come first
        if not goods or known_for:
            found.append(Market("souqs_and_khans", r["slug"], r["governorate_id"], {"order": (_OPEN_FIRST.index(r["conservation_access_status"]), is_khan, min(known_for, default=0), r["id"])}))
            names.setdefault(r["governorate_id"], []).append(_key(r["name_ar"]))
    found.sort(key=lambda m: m.ranking["order"])
    called = [GOODS[g].market for g in goods if GOODS[g].market]
    rows = [r for r in conn.execute("SELECT * FROM evidence_rankings WHERE category_derived = 'shopping_products' AND list_id LIKE 'best_souq_%' ORDER BY score DESC, id;").fetchall() if _is_asked_about(r, governorates)]
    held = {(r["governorate_id"], _key(r["name_ar"])) for r in rows if r["surface_policy"] not in ("eligible_top5", "show_with_disclaimer_[تحقّق محلياً]")}
    for r in rows:
        key = _key(r["name_ar"])
        if any(p.search(_normalized(r["name_ar"])) for p in called) and (r["governorate_id"], key) not in held and not any(key <= other or other <= key for other in names.get(r["governorate_id"], [])):
            names.setdefault(r["governorate_id"], []).append(key)
            found.append(Market("evidence_rankings", f"{r['list_id']}_{r['rank']}", r["governorate_id"], dict(r)))
    turn: Dict[str, int] = {}
    order = []
    for m in found:
        turn[m.governorate_id] = turn.get(m.governorate_id, 0) + 1
        order.append((turn[m.governorate_id], list(GOVERNORATE_NAMES).index(m.governorate_id), len(order), m))
    return found if len(governorates) == 1 else [m for *_, m in sorted(order, key=lambda o: o[:3])]


def _is_asked_about(row: sqlite3.Row, governorates: Sequence[str]) -> bool:
    return row["governorate_id"] not in _NOT_FOR_TRAVELERS and (not governorates or row["governorate_id"] in governorates)


def _normalized(name: str) -> str:
    return normalize_arabic(name, unify_teh_marbuta=True).replace("ة", "ه")


def _key(name: str) -> FrozenSet[str]:
    """ "سوق العطارين بحلب" and "سوق العطارين (حلب)" are one."""
    return frozenset(w.removeprefix("ال") for w in split_words(re.sub(r"\(.*?\)|/", " ", name)) if not governorates_named_in(w))
