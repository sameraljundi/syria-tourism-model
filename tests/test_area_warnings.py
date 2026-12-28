"""The warning of a governorate must know every danger that the guide has on record there.

The history of Salkhad castle said that As-Suwayda is in an armed conflict, while the warning for the whole governorate
only spoke of road restrictions. Raqqa had a mine that killed three people and no warning about mines at all. These
checks read the records and the histories themselves, so a danger that is added tomorrow is compared on the same day.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import date, timedelta
from typing import Dict, Iterator, List, NamedTuple, Set, Tuple

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.safety import advisories_for
from core.safety.areas import ADVISORIES_PATH, AreaAdvisory
from core.safety.emergency import normalize_for_emergency
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

ADVISORIES = [AreaAdvisory(**a) for a in json.loads(ADVISORIES_PATH.read_text(encoding="utf-8"))["advisories"]]
RECENT = timedelta(days=2 * 365)


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


class Danger(NamedTuple):
    in_history: str
    in_warning_ar: str
    in_warning_en: str


DANGERS: Dict[str, Danger] = {
    "armed conflict": Danger(r"نزاع مسلح|اشتباك", r"نزاع مسلح|اشتباك", r"armed c(?:onflict|lashes)"),
    "mines": Danger(r"لغم|ألغام|مخلفات حرب|ذخائر", r"ألغام|مخلفات حرب", r"mines|unexploded|remnants of war"),
    "military area": Danger(r"عسكري", r"عسكري", r"military"),
}
# A single record with this danger carries its own note, two or more make it a danger of the governorate
RECORDS_WITH_MINES = re.compile(r"(?<!no active )(?<!low )\b(?:uxo|erw)\b|ordnance|landmine|remnants of war", re.IGNORECASE)
TABLES_WITH_DANGERS = ("nature_trails", "activities", "archaeological_sites")


def _dangers_on_record() -> Iterator[Tuple[str, str, str]]:
    """Governorate, danger and where the guide says it."""
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        events = conn.execute(
            "SELECT h.governorate_id, h.place_id, h.checked_at, e.date, e.text_ar FROM place_events e JOIN place_histories h USING (place_id);"
        ).fetchall()
        records = [
            (gid, slug)
            for table in TABLES_WITH_DANGERS
            for gid, slug, advisory in conn.execute(f"SELECT governorate_id, slug, safety_advisory FROM {table};")  # noqa: S608
            if RECORDS_WITH_MINES.search(advisory or "")
        ]
    for gid, place, checked_at, happened, text in events:
        if happened[:4] < str((date.fromisoformat(checked_at) - RECENT).year):
            continue
        for danger, words in DANGERS.items():
            if re.search(words.in_history, text):
                yield gid, danger, f"{place} {happened}"
    count = Counter(gid for gid, _ in records)
    for gid, slug in records:
        if count[gid] >= 2:
            yield gid, "mines", slug


def test_the_warning_of_a_governorate_names_every_danger_on_record() -> None:
    found = list(_dangers_on_record())
    assert {danger for _, danger, _ in found} == set(DANGERS), "the check must find each kind of danger somewhere"
    missing: Dict[str, List[str]] = {}
    for gid, danger, where in found:
        warnings = advisories_for([gid])
        in_ar = any(re.search(DANGERS[danger].in_warning_ar, a.ar) for a in warnings)
        in_en = any(re.search(DANGERS[danger].in_warning_en, a.en, re.IGNORECASE) for a in warnings)
        if not (in_ar and in_en):
            missing.setdefault(f"{gid}: {danger}", []).append(where)
    assert missing == {}


def test_a_warning_with_a_date_has_sources_and_a_day_to_check_again() -> None:
    dated = [a for a in ADVISORIES if re.search(r"\b20\d\d\b", a.ar + a.en)]
    assert dated
    for advisory in dated:
        assert advisory.source_urls and all(u.startswith("https://") for u in advisory.source_urls), advisory.id
        checked, expires = date.fromisoformat(advisory.checked_at), date.fromisoformat(advisory.expires_at)
        assert timedelta(0) < expires - checked <= timedelta(days=90), advisory.id
        assert set(re.findall(r"\b20\d\d\b", advisory.ar)) == set(re.findall(r"\b20\d\d\b", advisory.en)), advisory.id


@pytest.mark.parametrize("gid", GOVERNORATE_NAMES)
def test_the_phone_page_finds_the_warning_by_the_name_of_the_governorate(gid: str) -> None:
    """Without the downloaded engine, the phone page only has the words of the question."""
    name_ar, name_en = GOVERNORATE_NAMES[gid]
    without_article = name_ar.removeprefix("ال")
    questions = [name_ar, f"شو في ب{name_ar}؟", f"What can I see in {name_en}?"]
    if without_article != name_ar:
        questions.append(f"شو في لل{without_article}؟")
    for question in questions:
        words = normalize_for_emergency(question)
        found: Set[str] = {a.id for a in ADVISORIES if any(m in words for m in a.mentions)}
        assert found >= {a.id for a in advisories_for([gid])}, question


@pytest.mark.parametrize("gid", GOVERNORATE_NAMES)
def test_an_answer_about_a_governorate_carries_its_warnings(service: SyriaChatService, gid: str) -> None:
    name_ar, name_en = GOVERNORATE_NAMES[gid]
    in_arabic = service.reply(f"شو في ب{name_ar}؟", dialect="damascene")["reply"]
    in_english = service.reply(f"What can I see in {name_en}?", dialect="en")["reply"]
    for advisory in advisories_for([gid]):
        assert advisory.ar in in_arabic and advisory.en in in_english, advisory.id
