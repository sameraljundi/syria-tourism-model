"""What happened to a landmark, one dated event after another (`data/content/place_histories_v1.yaml`).

The newest event about access tells whether a place can be visited. It takes the place of the undated condition of
its records, so an old "damaged" cannot outlive the day that the place reopened.
"""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from functools import lru_cache
from typing import Dict, List, NamedTuple, Optional, Tuple

from pydantic import BaseModel, Field

_MONTHS_AR = (
    "كانون الثاني", "شباط", "آذار", "نيسان", "أيار", "حزيران", "تموز", "آب", "أيلول", "تشرين الأول", "تشرين الثاني", "كانون الأول",
)
_MONTHS_EN = (
    "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December",
)
# "شو صار بالجامع الكبير؟", "رمموا القلعة؟", "history of". On normalized text, where "تدمر" is always the city
_ASKS_WHAT_HAPPENED_RE = re.compile(
    r"(?<!\w)(?:و|ال)?(?:(?:شو|ماذا|ايش|شنو) (?:صار|جري|حصل|حدث)|(?:ت|ان|ات)?هدم\w*|دمرو?ا?|تضرر\w*|متضرر\w*|اضرار|دمار|"
    r"رمم\w*|ترميم\w*|ترممت?|اعاده (?:ال)?(?:افتتاح|اعمار|بناء)|"
    r"happened|destroy\w*|damage\w*|restor\w*|rebuil\w*|reopen\w*)(?!\w)"
)
_ASKS_HISTORY_RE = re.compile(r"(?<!\w)(?:ال)?(?:تاريخ|قصه|history|timeline)(?!\w)")  # the description answers this too


class PlaceEvent(BaseModel):
    date: str = Field(description="As exact as the source: 2018, 2025-03 or 2026-10-08.")
    text_ar: str
    text_en: str
    access: str = ""
    source_urls: List[str] = Field(default_factory=list)

    def line(self, is_en: bool) -> str:
        return f"{date_text(self.date, is_en=is_en)}: {self.text_en if is_en else self.text_ar}"


class PlaceHistory(BaseModel):
    events: List[PlaceEvent]
    checked_at: str

    @property
    def last_about_access(self) -> Optional[PlaceEvent]:
        return next((e for e in reversed(self.events) if e.access), None)


class _Record(NamedTuple):
    table: str
    slug: str


def asks_what_happened(normalized_text: str) -> bool:
    return bool(_ASKS_WHAT_HAPPENED_RE.search(normalized_text.replace("ة", "ه")))


def asks_about_history(normalized_text: str) -> bool:
    return asks_what_happened(normalized_text) or bool(_ASKS_HISTORY_RE.search(normalized_text.replace("ة", "ه")))


def date_text(date: str, *, is_en: bool = False) -> str:
    """ "8 تشرين الأول 2026", "March 2025", "2018"."""
    year, *rest = date.split("-")
    month = (_MONTHS_EN if is_en else _MONTHS_AR)[int(rest[0]) - 1] if rest else ""
    day = str(int(rest[1])) if len(rest) > 1 else ""
    return " ".join(filter(None, (day, month, year)))


@lru_cache(maxsize=4)
def histories(db_file: str, _mtime: float) -> Dict[Tuple[str, str], PlaceHistory]:
    """The history of a place, by table and slug of each of its records."""
    found: Dict[str, PlaceHistory] = {}
    with closing(sqlite3.connect(db_file)) as conn:
        try:
            for place, checked_at in conn.execute("SELECT place_id, checked_at FROM place_histories;"):
                found[place] = PlaceHistory(events=[], checked_at=checked_at)
            for place, date, access, text_ar, text_en, urls in conn.execute(
                "SELECT place_id, date, access, text_ar, text_en, source_urls_json FROM place_events ORDER BY place_id, position;"
            ):
                found[place].events.append(
                    PlaceEvent(date=date, access=access, text_ar=text_ar, text_en=text_en, source_urls=json.loads(urls))
                )
            records = conn.execute("SELECT source_table, slug, place_id FROM place_history_records;").fetchall()
        except sqlite3.OperationalError:  # a pack from before there were histories
            return {}
    return {_Record(table, slug): found[place] for table, slug, place in records}
