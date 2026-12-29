"""The same place with a letter joined to its name: "بمقام السيدة زينب", "عبحيرة زرزر", "لسيرجيلا".

"ب", "ع", "ل" and "و" were only taken off words from a short list. "مقام", "بحيرة" and "ملعب" were not in it, nor the plurals, and
165 of 2,583 questions with a letter before a recorded name were answered with another place or with none.
"""

from __future__ import annotations

import math
import re
import sqlite3
from contextlib import closing
from typing import Dict, List, NamedTuple, Optional

import pytest

from core.nlu.lexicons import PLACE_KINDS
from core.retrieval.names import SIGHT_TABLES, name_key
from search_geo.arabic_normalizer import PROTECTED_INITIAL_WORDS, normalize_arabic, strip_proclitic_token
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

TABLES = (*SIGHT_TABLES, "nature_trails", "evening_zones", "stays_v2", "stays_guide")
FORMS = (("بدي روح على {}", "بدي روح ع{}"), ("بدي روح على {}", "بدي روح ل{}"), ("شو في في {}؟", "شو في ب{}؟"))
NEARBY_KM = 2.5  # one place can have records in several tables, at slightly different positions


class Place(NamedTuple):
    name: str
    lat: Optional[float]
    lon: Optional[float]


def _places() -> Dict[str, Place]:
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        rows = conn.execute(
            f"SELECT slug, name_ar, lat, lon FROM catalog_index WHERE category != 'governorate_hub' AND source_table IN ({', '.join('?' for _ in TABLES)}) ORDER BY id",
            TABLES,
        ).fetchall()
    return {slug: Place(*rest) for slug, *rest in rows if re.match("[\u0621-\u064a]", rest[0] or "")}


PLACES = _places()


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _first(service: SyriaChatService, question: str) -> Optional[str]:
    sources = service.reply(question, dialect="damascene")["sources"]
    return sources[0]["slug"] if sources else None


def _joined(form: str, name: str) -> str:
    """"ع" and "الميدان" are "عالميدان", "ل" and "الميدان" are "للميدان"."""
    if name.startswith("ال"):
        return form.replace("ل{}", "لل{}").format(name[2:]) if "ل{}" in form else form.replace("{}", "ال{}").format(name[2:])
    return form.format(name)


def _is_same_place(first: Optional[str], other: Optional[str], name: str) -> bool:
    if first == other or first is None:
        return True  # what the question without the letter does not find is not a matter of the letter
    a, b = PLACES.get(first), PLACES.get(other or "")
    if b is None:
        return False
    if a and a.lat and b.lat and math.hypot((a.lat - b.lat) * 111, (a.lon - b.lon) * 91) < NEARBY_KM:  # type: ignore[operator]
        return True
    return set(name_key(name)[:2]) <= set(name_key(b.name))


def test_a_name_with_each_first_word_is_found_behind_a_letter(service: SyriaChatService) -> None:
    by_first_word: Dict[str, str] = {}
    for name in sorted({p.name for p in PLACES.values()}, key=lambda n: (len(n), n)):
        by_first_word.setdefault(name.split()[0], name)
    lost: List[str] = []
    for i, name in enumerate(by_first_word.values()):
        plain, joined = FORMS[i % len(FORMS)]
        question = _joined(joined, name)
        if not _is_same_place(_first(service, plain.format(name)), _first(service, question), name):
            lost.append(question)
    assert len(by_first_word) > 180
    assert not lost, f"{len(lost)} of {len(by_first_word)}: {lost[:10]}"


@pytest.mark.parametrize("question, slug", [
    ("شو في بمقام السيدة زينب؟", "fh-rfd-005"),
    ("بدي روح عسد تلدو", "sz_mishwar_116"),
    ("بدي روح لدركوش", "sz_mishwar_134"),
    ("شو في ببابسقا؟", "babisqa_dead_city"),
    ("بدي روح عبازيليكا القديس سرجيوس", "fh-raq-003"),
    # "الشام" is part of these names, not a word for Damascus
    ("بدي روح عفندق بادية الشام", "stay_v2_dez_001"),
    ("بدي روح لفندق فرات الشام بالاس", "stay_v2_dez_002"),
])
def test_names_that_were_lost(service: SyriaChatService, question: str, slug: str) -> None:
    assert _first(service, question) == slug


@pytest.mark.parametrize("letter", "بعلو")
def test_every_kind_of_place_is_known_behind_a_letter(letter: str) -> None:
    kinds = [normalize_arabic(k) for k in PLACE_KINDS if re.match("[\u0621-\u064a]{3}", k) and not k.startswith("ال")]
    # "بنزل" is also "I get off"
    missed = [k for k in kinds if k not in ("نزل", "بيتزا") for w in (k, k.replace("ة", "ه")) if strip_proclitic_token(letter + w) != w]
    assert not missed


def test_other_words_stay_whole() -> None:
    for word in ("بلدي", "برنامج", "عندي", "عسل", "لحمة", "ليلة", "ورقة", "بنزل", "بساعة", "بطريق", "عصير", "ولد", "وجبة", "وصلنا"):
        assert strip_proclitic_token(word) == word
    assert all(strip_proclitic_token(word) == normalize_arabic(word) for word in PROTECTED_INITIAL_WORDS)


@pytest.mark.parametrize("plain, joined", [
    ("شو في جوامع بحلب؟", "دلني عجوامع حلب"),
    ("كنائس حمص", "دلني عكنائس حمص"),
    ("شو في مقاهي بحلب؟", "شو في بمقاهي حلب؟"),
])
def test_a_plural_behind_a_letter_asks_for_the_kind(service: SyriaChatService, plain: str, joined: str) -> None:
    first, second = (service.reply(q, dialect="damascene") for q in (plain, joined))
    assert [s["slug"] for s in first["sources"]] == [s["slug"] for s in second["sources"]]
