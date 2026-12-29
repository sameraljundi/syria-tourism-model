"""Asks the app for everything it has a record of, by its own name.

The other tests ask questions that somebody thought of. These read the questions from the records, so a new place is
checked on the day it is added, and a name that two cities share is found without anyone knowing about it.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from pathlib import Path

import pytest

from core.governorates import GOVERNORATE_NAMES, governorate_name
from core.nlu import analyze_message
from core.safety import advisories_for, is_reference_only
from search_geo.arabic_normalizer import normalize_arabic
from search_geo.sqlite_builder import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

SIGHT_TABLES = ("places", "faith_sites", "museums", "souqs_and_khans", "archaeological_sites", "historic_hammams")
STAY_TABLES = ("stays_v2",)
PHRASINGS = Path(__file__).resolve().parents[1] / "eval" / "syria_bench" / "emergency_phrasings_v1.jsonl"
BRACKETS_RE = re.compile(r"\([^)]*\)")


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False, llama_server_url="", model_writes_answers=False)


def _records(tables: tuple[str, ...]) -> list[tuple[str, str, str]]:
    """Governorate, Arabic name and English name, without the part in brackets."""
    marks = ", ".join("?" for _ in tables)
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        rows = conn.execute(
            f"SELECT governorate_id, name_ar, name_en FROM catalog_index WHERE source_table IN ({marks}) "
            "AND category != 'governorate_hub' ORDER BY id;",
            tables,
        ).fetchall()
    return [(gid, *(" ".join(BRACKETS_RE.sub(" ", name).split()) for name in names)) for gid, *names in rows]


def _governorates_in(reply: str, *, is_en: bool) -> set[str]:
    return {gid for gid in GOVERNORATE_NAMES if governorate_name(gid, is_en=is_en) in reply}


@pytest.mark.parametrize("dialect", ["damascene", "en"])
def test_every_place_and_hotel_is_found_by_its_own_name(service: SyriaChatService, dialect: str) -> None:
    is_en = dialect == "en"
    asked = {(gid, name_en if is_en else name_ar) for gid, name_ar, name_en in _records(SIGHT_TABLES + STAY_TABLES)}
    asked = {(gid, name) for gid, name in asked if name and not (is_en and re.search("[\u0600-\u06ff]", name))}
    assert len(asked) > 600
    answers = {name: service.reply(name, dialect=dialect) for _, name in asked}
    lost = [f"{name} ({gid})" for gid, name in sorted(asked) if gid not in _governorates_in(answers[name]["reply"], is_en=answers[name]["dialect"] == "en")]
    assert lost == [], f"{len(lost)} of {len(asked)} names are answered with another governorate or with nothing"


# English has several words for the same kind of place, and says them before or after its name
ENGLISH_KINDS = (("castle", "citadel", "fortress"), ("monastery", "convent"), ("church", "cathedral", "basilica"))


def _names_with_another_kind_word() -> dict[str, set[str]]:
    """ "Arwad Castle" and "Fortress of Arwad" for the record "Arwad Citadel", with the words that the answer must have."""
    asked: dict[str, set[str]] = {}
    for _, _, name in _records(("places", "archaeological_sites", "faith_sites")):
        words = re.split(r"[,&/—]| - ", name)[0].split()
        kinds = next((kinds for kinds in ENGLISH_KINDS if words and {words[0].lower(), words[-1].lower()} & set(kinds)), ())
        own = [w for w in words if w.lower() not in (*kinds, "the", "of")]
        if name.isascii() and kinds and 1 <= len(own) <= 3:
            for kind in kinds:
                asked |= {f"{' '.join(own)} {kind.title()}": set(own), f"{kind.title()} of {' '.join(own)}": set(own)}
    return asked


def test_another_english_word_for_the_kind_of_place_finds_it_too(service: SyriaChatService) -> None:
    asked = _names_with_another_kind_word()
    assert len(asked) > 150
    wrong = []
    for question, own in asked.items():
        first = next((s["name_en"] for s in service.reply(question, dialect="en")["sources"]), "")
        if not all(word.lower() in first.lower() for word in own):
            wrong.append(f"{question}: {first}")
    assert wrong == []


@pytest.mark.parametrize(
    "question, governorate",
    [
        ("Deir Mar Musa", "Rif Dimashq"), ("Can I visit Deir Mar Musa?", "Rif Dimashq"), ("Deir Mar Elian", "Homs"),
        ("Saydnaya monastery", "Rif Dimashq"), ("hotels in Deir", "Deir ez-Zor"), ("Deir ez-Zor", "Deir ez-Zor"),
    ],
)
def test_deir_is_a_monastery_before_the_name_of_a_saint(service: SyriaChatService, question: str, governorate: str) -> None:
    assert service.reply(question, dialect="en")["sources"][0]["governorate"] == governorate


def _shared_names() -> dict[tuple[bool, str], set[str]]:
    """Names of sights, and of hotels, that exist in several governorates, without the city in them.

    Written apart from core/retrieval/names.py on purpose, so that a mistake there is not repeated here.
    """
    cities = {normalize_arabic(ar, unify_teh_marbuta=True) for ar, _ in GOVERNORATE_NAMES.values()}
    cities |= {f"ب{c}" for c in cities} | {"في"}
    found: dict[tuple[bool, str], set[str]] = defaultdict(set)
    for tables, is_stay in ((SIGHT_TABLES, False), (STAY_TABLES, True)):
        for gid, name_ar, _ in _records(tables):
            words = [w for w in normalize_arabic(name_ar, unify_teh_marbuta=True).split() if w not in cities]
            if len(words) >= 2:
                found[is_stay, " ".join(words)].add(gid)
    return {key: gids for key, gids in found.items() if len(gids) > 1}


def test_a_name_that_several_cities_share_brings_all_of_them(service: SyriaChatService) -> None:
    shared = _shared_names()
    assert len(shared) >= 10
    silent = []
    for (_, name), gids in shared.items():
        left_out = gids - _governorates_in(service.reply(name, dialect="damascene")["reply"], is_en=False)
        if left_out:
            silent.append(f"{name}: in {sorted(gids)}, the answer leaves out {sorted(left_out)}")
    assert silent == [], f"{len(silent)} of {len(shared)} shared names"


@pytest.mark.parametrize(
    ("question", "dialect"), [("شهبا", "damascene"), ("الشهباء", "damascene"), ("Shahba", "en"), ("What to see in Shahba", "en")]
)
def test_shahba_is_a_town_in_as_suwayda_and_a_name_of_aleppo(service: SyriaChatService, question: str, dialect: str) -> None:
    out = service.reply(question, dialect=dialect)
    assert {"aleppo", "as_suwayda"} <= _governorates_in(out["reply"], is_en=dialect == "en")
    assert "aleppo" in {c["id"] for c in out["same_name_choices"]} | {out["active_governorate"]}


def test_a_warning_stands_under_its_own_place(service: SyriaChatService) -> None:
    lines = service.reply("Shahba", dialect="en")["reply"].split("\n")
    warning = next(i for i, line in enumerate(lines) if line.startswith("⛔"))
    assert "As-Suwayda" in lines[warning - 1]
    assert any("Aleppo" in line for line in lines[: warning - 1])


@pytest.mark.parametrize(
    ("question", "conversation", "governorate"),
    [
        ("قصر العظم بحماة", None, "hama"),
        ("قصر العظم بحماة", "damascus", "hama"),  # the question counts more than the conversation
        ("قصر العظم", "hama", "hama"),
        ("بيت العظم", "hama", "hama"),
        ("الجامع الأموي بحلب", None, "aleppo"),
        ("Umayyad Mosque Aleppo", None, "aleppo"),
        ("Shahba", "as_suwayda", "as_suwayda"),
        ("شاطئ الحميدية", None, "tartus"),  # not the souq in Damascus
        ("القنيطرة الجديدة", None, "quneitra"),  # not the quarter Al-Jdayde in Aleppo
    ],
)
def test_the_question_then_the_conversation_decides(
    service: SyriaChatService, question: str, conversation: str | None, governorate: str
) -> None:
    out = service.reply(question, context_governorate=conversation)
    assert out["sources"][0]["governorate"] == governorate_name(governorate, is_en=True)
    assert out["active_governorate"] == governorate


def test_a_tap_on_a_governorate_answers_about_it_and_mentions_the_others(service: SyriaChatService) -> None:
    both = service.reply("قصر العظم")
    assert both["active_governorate"] is None, "the traveler has not said which one yet"
    assert [c["id"] for c in both["same_name_choices"]] == ["damascus", "hama"]
    for choice, other in (("damascus", "hama"), ("hama", "damascus")):
        picked = service.reply("قصر العظم", context_governorate=choice)
        assert {s["governorate"] for s in picked["sources"]} == {governorate_name(choice, is_en=True)}
        assert [c["id"] for c in picked["same_name_choices"]] == [other]
        assert governorate_name(other) in picked["reply"].split("\n")[-1] or "أيضاً في" in picked["reply"]


def test_every_trip_carries_the_warnings_of_the_areas_it_visits(service: SyriaChatService) -> None:
    by_name = {en: gid for gid, (_, en) in GOVERNORATE_NAMES.items()}
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        trips = conn.execute("SELECT slug, title_ar, governorates_json FROM multi_day_itineraries;").fetchall()
    checked = 0
    for slug, title, names in trips:
        out = service.reply(title)
        if slug not in {s["slug"] for s in out["sources"]}:
            continue
        checked += 1
        for advisory in advisories_for(by_name[n] for n in json.loads(names)):
            assert advisory.ar in out["reply"], (title, advisory.id)
    assert checked >= 10
    assert is_reference_only("as_suwayda")


def test_hotels_are_not_called_checked(service: SyriaChatService) -> None:
    for question, dialect, wrong, right in (
        ("فنادق بدمشق", "damascene", "الموثّقة", "لم نتحقّق منها في المكان"),
        ("Hotels in Damascus", "en", "verified", "not checked on site"),
    ):
        reply = service.reply(question, dialect=dialect)["reply"]
        assert right in reply
        assert wrong not in reply


def test_punctuation_does_not_change_what_a_question_is_about() -> None:
    questions = [json.loads(line)["text"] for line in PHRASINGS.read_text(encoding="utf-8").splitlines() if line.strip()]
    questions += ["بدي مطعم", "وين في متحف", "في فندق", "where to eat", "شو باكل"]
    changed = []
    for question in questions:
        bare = " ".join(re.sub(r"[؟?!.،,]+", " ", question).split())
        frames = [analyze_message(text)[1] for text in (bare, f"{bare}؟", f"{bare} ?", f"{bare}!")]
        if len({(f.primary_intent, tuple(f.governorate_ids)) for f in frames}) > 1:
            changed.append((bare, [f.primary_intent for f in frames]))
    assert changed == []
