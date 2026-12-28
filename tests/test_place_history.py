"""Dated histories of landmarks: the newest event decides what the app says about visiting, in every record."""

from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

import pytest
import yaml

from core.context_compiler.traveler_text import visit_note
from core.retrieval.history import date_text
from core.retrieval.lexicon import record_names
from core.retrieval.names import name_key, whole_names
from search_geo.query_engine import DEFAULT_DB_PATH
from search_geo.sqlite_builder import _insert_place_histories
from web.chat_service import SyriaChatService

PATH = Path(__file__).resolve().parents[1] / "data/content/place_histories_v1.yaml"
PLACES: List[Dict[str, Any]] = yaml.safe_load(PATH.read_text(encoding="utf-8"))["place_histories"]
SITE_TABLES = ("archaeological_sites", "museums", "faith_sites", "souqs_and_khans", "historic_hammams")
OPEN = {"open_to_visitors", "operating_bathhouse", "museum_or_cultural_venue"}

# Conditions without a date can be out of date, and nobody can tell: the Great Mosque of Aleppo stayed "damaged" in this
# guide for 11 weeks after it reopened. A new condition needs a dated history, so this number only goes down.
CONDITIONS_WITHOUT_A_DATE = 154

# One record says that the place is open, another that it is damaged or closed. Each needs a dated history to settle it.
RECORDS_DISAGREE = {
    ("damascus", "حمام الورد الأثري"), ("homs", "حمام الباشا (حمص)"), ("aleppo", "سوق المدينة (حلب)"), ("aleppo", "خان الشونة"),
    ("aleppo", "سوق السقطية"), ("hama", "خان رستم باشا"), ("aleppo", "قلعة نجم"), ("aleppo", "قلعة سمعان (كنيسة مار سمعان العمودي)"),
    ("damascus", "قلعة دمشق"), ("deir_ez_zor", "دورا أوروبوس"), ("hama", "أفاميا (أفامية)"), ("hama", "قلعة مصياف"),
    ("hama", "قلعة شيزر"), ("homs", "قلعة الحصن"), ("homs", "قلعة حمص"), ("idlib", "قلعة حارم"), ("latakia", "قلعة صلاح الدين"),
    ("raqqa", "قلعة جعبر"), ("as_suwayda", "قلعة صلخد"), ("tartus", "قلعة المرقب"),
}


@pytest.fixture(scope="module")
def conn():
    with sqlite3.connect(DEFAULT_DB_PATH) as c:
        c.row_factory = sqlite3.Row
        yield c


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _dated(conn: sqlite3.Connection) -> Set[Tuple[str, str]]:
    return {tuple(r) for r in conn.execute("SELECT source_table, slug FROM place_history_records;")}


@pytest.mark.parametrize("place", PLACES, ids=lambda p: p["id"])
def test_events_are_dated_sourced_and_neutral(place: Dict[str, Any]) -> None:
    dates = [e["date"] for e in place["events"]]
    assert all(re.fullmatch(r"\d{3,4}(-\d{2}(-\d{2})?)?", d) for d in dates)
    assert dates == sorted(dates, key=lambda d: [int(x) for x in d.split("-")])
    assert [int(x) for x in dates[-1].split("-")] <= [int(x) for x in place["checked_at"].split("-")]
    assert 0 < (date.fromisoformat(place["expires_at"]) - date.fromisoformat(place["checked_at"])).days <= 90
    for event in place["events"]:
        assert event["source_urls"] and all(u.startswith("https://") for u in event["source_urls"]), event["date"]
        assert event.get("access", "open") in ("open", "partly_open", "closed")
        assert event.get("condition", "restored") in ("damaged", "under_restoration", "restored")
        assert re.search("[\u0621-\u064a]", event["text_ar"]) and not re.search("[\u0621-\u064a]", event["text_en"])
        # What happened, not who did it
        assert not re.search(r"النظام|الثوار|المعارضة|إرهاب|داعش|المسلحين|الجيش", event["text_ar"])
        assert not re.search(r"regime|rebel|opposition|terror|isis|army|assad", event["text_en"], re.IGNORECASE)


def test_every_record_of_a_place_is_listed_and_leaves_its_state_to_the_events(conn: sqlite3.Connection) -> None:
    for place in PLACES:
        listed = {tuple(r.split("/")) for r in place["records"]}
        rows = {
            (table, row["slug"]): row
            for table in ("places", *SITE_TABLES)
            for row in conn.execute(f"SELECT * FROM {table} WHERE governorate_id = ?;", (place["governorate"].lower(),))
        }
        keys = {name_key(rows[ref]["name_ar"]) for ref in listed}
        english = frozenset().union(*(whole_names(rows[ref]["name_en"]) for ref in listed))
        same = {ref for ref, row in rows.items() if name_key(row["name_ar"]) in keys or whole_names(row["name_en"]) & english}
        assert same == listed, place["id"]
        for ref in listed & {r for r in rows if r[0] in ("places", "faith_sites")}:
            text = f"{rows[ref]['summary_ar']} {rows[ref]['summary_en']}"
            assert not re.search(r"ترميم|متضرر|دُ?مّ?رت|restor|damage|collaps|reopen", text), ref


def test_no_new_condition_without_a_date(conn: sqlite3.Connection) -> None:
    dated = _dated(conn)
    without = [
        (table, slug)
        for table in SITE_TABLES
        for slug, status in conn.execute(f"SELECT slug, conservation_access_status FROM {table};")
        if status not in OPEN and (table, slug) not in dated
    ]
    assert len(without) == CONDITIONS_WITHOUT_A_DATE


def test_records_of_one_place_do_not_disagree_unnoticed(conn: sqlite3.Connection) -> None:
    reported = defaultdict(set)
    for governorate, name, status in conn.execute("SELECT governorate_id, name_ar, open_status FROM evidence_rankings;"):
        for key, _ in record_names(name):
            reported[governorate, key].add(status or "")
    disagree = {
        (governorate, name)
        for table in SITE_TABLES
        for governorate, name, status in conn.execute(f"SELECT governorate_id, name_ar, conservation_access_status FROM {table};")
        if status not in OPEN and any(s.startswith("open") for key, _ in record_names(name) for s in reported[governorate, key])
    }
    assert disagree == RECORDS_DISAGREE


def test_the_pack_is_not_built_when_a_record_contradicts_its_newest_event(tmp_path: Path, conn: sqlite3.Connection) -> None:
    copy = sqlite3.connect(":memory:")
    conn.backup(copy)
    copy.row_factory = sqlite3.Row
    for table in ("place_events", "place_history_records", "place_histories"):
        copy.execute(f"DELETE FROM {table};")
    copy.execute("UPDATE faith_sites SET conservation_access_status = 'damaged_needs_field_check' WHERE slug = 'fh-ale-001';")
    with pytest.raises(ValueError, match="fh-ale-001 says damaged_needs_field_check, but its newest event says open"):
        _insert_place_histories(copy, PATH, {"Aleppo": "aleppo", "Damascus": "damascus"})


@pytest.mark.parametrize("place", PLACES, ids=lambda p: p["id"])
def test_the_app_tells_the_newest_event_and_not_the_old_condition(service: SyriaChatService, place: Dict[str, Any]) -> None:
    dated = next((e for e in reversed(place["events"]) if e.get("access")), None)
    for lang, dialect in (("ar", "damascene"), ("en", "en")):
        out = service.reply(place[f"name_{lang}"], dialect=dialect)
        line = next(x for x in out["reply"].splitlines() if x.startswith("•"))
        assert not any(visit_note(s)[lang == "en"] in line for s in ("damaged_needs_field_check", "closed_needs_field_check"))
        if dated:
            assert f"{date_text(dated['date'], is_en=lang == 'en')}: {dated[f'text_{lang}'].rstrip('.')}" in line


@pytest.mark.parametrize(
    ("question", "place"),
    [
        ("شو صار بالجامع الكبير بحلب؟", "great_mosque_of_aleppo"),
        ("متى تهدمت مئذنة الجامع الكبير بحلب؟", "great_mosque_of_aleppo"),
        ("What happened to the Great Mosque of Aleppo?", "great_mosque_of_aleppo"),
        ("هل رمموا قلعة حلب؟", "citadel_of_aleppo"),
        ("تاريخ قلعة حلب", "citadel_of_aleppo"),
        ("Was the citadel of Aleppo damaged?", "citadel_of_aleppo"),
        ("تاريخ الجامع الأموي بدمشق", "umayyad_mosque_damascus"),
    ],
)
def test_a_question_about_the_past_brings_every_event_newest_first(service: SyriaChatService, question: str, place: str) -> None:
    lang = "en" if question.isascii() else "ar"
    reply = service.reply(question, dialect="en" if lang == "en" else "damascene")["reply"]
    events = next(p for p in PLACES if p["id"] == place)["events"]
    lines = [f"- {date_text(e['date'], is_en=lang == 'en')}: {e[f'text_{lang}']}" for e in events]
    positions = [reply.find(line) for line in lines]
    assert -1 not in positions
    assert positions == sorted(positions, reverse=True)


def test_a_place_without_a_history_says_so(service: SyriaChatService) -> None:
    assert "لا أملك بعد سجلاً مؤرّخاً" in service.reply("شو صار بقلعة الحصن بالحرب؟", dialect="damascene")["reply"]
    assert "سجلاً مؤرّخاً" not in service.reply("قلعة الحصن", dialect="damascene")["reply"]


def test_a_model_never_writes_the_history(monkeypatch: pytest.MonkeyPatch) -> None:
    service = SyriaChatService(llama_server_url="http://model.invalid", model_writes_answers=True)
    monkeypatch.setattr(service, "_generate_with_llama_server", lambda *args, **kwargs: "نص من النموذج")
    assert service.reply("شو صار بالجامع الكبير بحلب؟", dialect="damascene")["mode"] == "rag_deterministic"
    out = service.reply("الجامع الكبير بحلب", dialect="damascene")
    assert "8 تشرين الأول 2026" in out["reply"], "the date must not depend on what the model wrote"
