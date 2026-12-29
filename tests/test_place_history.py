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
from core.governorates import GOVERNORATE_NAMES
from core.retrieval.history import date_text
from core.retrieval.lexicon import BRACKETS_RE, record_names, site_names
from core.retrieval.names import name_key, whole_names
from search_geo.query_engine import DEFAULT_DB_PATH
from search_geo.sqlite_builder import _insert_place_histories
from web.chat_service import SyriaChatService

PATH = Path(__file__).resolve().parents[1] / "data/content/place_histories_v1.yaml"
PLACES: List[Dict[str, Any]] = yaml.safe_load(PATH.read_text(encoding="utf-8"))["place_histories"]
SITE_TABLES = ("archaeological_sites", "museums", "faith_sites", "souqs_and_khans", "historic_hammams")
GOVERNORATE_IDS = {name_en: gid for gid, (_, name_en) in GOVERNORATE_NAMES.items()}
OPEN = {"open_to_visitors", "operating_bathhouse", "museum_or_cultural_venue"}

# Conditions without a date can be out of date, and nobody can tell: the Great Mosque of Aleppo stayed "damaged" in this
# guide for 11 weeks after it reopened. A new condition needs a dated history, so this number only goes down.
CONDITIONS_WITHOUT_A_DATE = 112

# In brackets on the record of أفاميا, but the castle above the ruins is a place of its own. So is the museum at رأس شمرا
# and the exhibition about ماري, and "المدن المنسية" is the name of forty villages together
NAMES_OF_A_NEIGHBOUR = {("قلعه", "المضيق"), ("راس", "شمرا"), ("تل", "حريري"), ("المدن", "المنسيه")}

# One record says that the place is open, another that it is damaged or closed. Each needs a dated history to settle it.
RECORDS_DISAGREE = {
    ("damascus", "حمام الورد الأثري"), ("homs", "حمام الباشا (حمص)"), ("aleppo", "خان الشونة"), ("hama", "خان رستم باشا"),
    ("hama", "قلعة مصياف"), ("hama", "قلعة شيزر"), ("homs", "قلعة حمص"), ("idlib", "قلعة حارم"),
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
    """Records whose place has a dated event that says whether it can be visited."""
    return {
        tuple(r)
        for r in conn.execute(
            "SELECT source_table, slug FROM place_history_records WHERE place_id IN (SELECT place_id FROM place_events WHERE access != '');"
        )
    }


@pytest.mark.parametrize("place", PLACES, ids=lambda p: p["id"])
def test_events_are_dated_sourced_and_neutral(place: Dict[str, Any]) -> None:
    dates = [e["date"] for e in place["events"]]
    assert all(re.fullmatch(r"\d{3,4}(-\d{2}(-\d{2})?)?", d) for d in dates)
    assert dates == sorted(dates, key=lambda d: [int(x) for x in d.split("-")])
    assert [int(x) for x in dates[-1].split("-")] <= [int(x) for x in place["checked_at"].split("-")]
    assert 0 < (date.fromisoformat(place["expires_at"]) - date.fromisoformat(place["checked_at"])).days <= 90
    for event in place["events"]:
        assert event["source_urls"] and all(u.startswith("https://") for u in event["source_urls"]), event["date"]
        assert event.get("access", "open") in ("open", "partly_open", "closed", "unknown")
        assert event.get("condition", "restored") in ("damaged", "under_restoration", "restored")
        assert re.search("[\u0621-\u064a]", event["text_ar"]) and not re.search("[\u0621-\u064a]", event["text_en"])
        # What happened, not who did it
        assert not re.search(r"النظام|الثوار|المعارضة|إرهاب|داعش|المسلحين|الجيش", event["text_ar"])
        assert not re.search(r"regime|rebel|opposition|terror|isis|army|assad", event["text_en"], re.IGNORECASE)


def _own_names(name_ar: str) -> Set[Tuple[str, ...]]:
    """The name, and the names in its brackets: "كاتدرائية سيدة طرطوس (متحف طرطوس)" is the museum too."""
    names = {key for key in site_names(name_ar) if len(key) >= 2 or len(key[0]) >= 5}
    return ({name_key(name_ar)} | names) - NAMES_OF_A_NEIGHBOUR


def test_every_record_of_a_place_is_listed_and_leaves_its_state_to_the_events(conn: sqlite3.Connection) -> None:
    for place in PLACES:
        listed = {tuple(r.split("/")) for r in place["records"]}
        rows = {
            (table, row["slug"]): row
            for table in ("places", *SITE_TABLES, "initiatives", "culinary_districts", "stays_guide")
            for row in conn.execute(f"SELECT * FROM {table} WHERE governorate_id = ?;", (GOVERNORATE_IDS[place["governorate"]],))
        }
        keys = {key for ref in listed for key in _own_names(rows[ref]["name_ar"])}
        english = frozenset().union(*(whole_names(rows[ref]["name_en"]) for ref in listed))
        same = {ref for ref, row in rows.items() if _own_names(row["name_ar"]) & keys or whole_names(row["name_en"]) & english}
        assert same == listed, place["id"]
        for ref in listed & {r for r in rows if r[0] in ("places", "faith_sites")}:
            text = f"{rows[ref]['summary_ar']}. {rows[ref]['summary_en']}"
            undated = [x for x in re.split(r"[.؛;]", text) if not re.search(r"\d{4}", x)]  # what a year says stays true
            assert not re.search(r"ترميم|رُمم|تأهيل|متضرر|أضرار|دُمّر|مدمّر|restor|damage|collaps|destroy|reopen", ".".join(undated)), ref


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
    dated = _dated(conn)
    reported = defaultdict(set)
    for governorate, name, status in conn.execute("SELECT governorate_id, name_ar, open_status FROM evidence_rankings;"):
        for key, _ in record_names(name):
            reported[governorate, key].add(status or "")
    disagree = {
        (governorate, name)
        for table in SITE_TABLES
        for governorate, name, status, slug in conn.execute(
            f"SELECT governorate_id, name_ar, conservation_access_status, slug FROM {table};"
        )
        if (table, slug) not in dated
        and status not in OPEN
        and any(s.startswith("open") for key, _ in record_names(name) for s in reported[governorate, key])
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


@pytest.mark.parametrize("place", PLACES, ids=lambda p: p["id"])
def test_a_question_about_a_place_begins_with_that_place(service: SyriaChatService, conn: sqlite3.Connection, place: Dict[str, Any]) -> None:
    """By every name in the guide, not only the one in the history: "تل براك" used to begin with تل موزان."""
    records = [tuple(r.split("/", 1)) for r in place["records"]]
    names = {("هل فيني زور {}؟", "{} مفتوح؟"): {place["name_ar"]}, ("Can I visit {}?", "Is {} open?"): {place["name_en"]}}
    for table, slug in records:
        for own, name in zip(names.values(), conn.execute(f"SELECT name_ar, name_en FROM {table} WHERE slug = ?;", (slug,)).fetchone()):
            own.add(" ".join(BRACKETS_RE.sub(" ", name).split()))
    wrong = []
    for forms, own in names.items():
        for question in (form.format(name) for name in sorted(filter(None, own)) for form in forms):
            first = service.reply(question, dialect="en" if question.isascii() else "damascene")["sources"][:1]
            if [(s["source_table"], s["slug"]) for s in first] not in [[r] for r in records]:
                wrong.append((question, first))
    assert wrong == []


def test_every_governorate_has_a_history() -> None:
    assert set(GOVERNORATE_IDS) - {p["governorate"] for p in PLACES} == set()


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


@pytest.mark.parametrize(
    ("question", "name"),
    [
        ("What happened to Aleppo Citadel?", "Citadel of Aleppo"),
        ("شو تاريخ قلعة الحصن؟", "قلعة الحصن"),  # and not the road from Tartus to it
        ("شو صار بقلعة سمعان؟", "قلعة سمعان"),
        ("هل رمموا قلعة صلاح الدين باللاذقية؟", "قلعة صلاح الدين"),
        ("شو صار بتدمر؟", "تدمر"),
        ("شو صار بقلعة المرقب بالحرب؟", "المرقب"),
    ],
)
def test_a_question_about_the_past_shows_no_other_places(service: SyriaChatService, question: str, name: str) -> None:
    reply = service.reply(question, dialect="en" if question.isascii() else "damascene")["reply"]
    shown = [line for line in reply.splitlines() if line.startswith("•")]
    assert len(shown) == 1 and name in shown[0].split(" — ")[0]


def test_a_ranked_place_that_closed_is_not_shown_as_open(service: SyriaChatService, conn: sqlite3.Connection) -> None:
    """Rankings keep the state of the day they were made: some of them still call Marqab Castle open."""
    ranked = conn.execute("SELECT open_status FROM evidence_rankings WHERE name_ar = 'قلعة المرقب';").fetchall()
    assert any(status.startswith("open") for (status,) in ranked)
    for question in ("أفضل قلاع بطرطوس", "شو في بطرطوس؟", "قلعة المرقب"):
        lines = [x for x in service.reply(question, dialect="damascene")["reply"].splitlines() if x.startswith("• قلعة المرقب")]
        assert lines and all("مغلقة أمام الزوار" in x for x in lines), question


def test_what_the_rankings_call_closed_is_never_shown_as_open(service: SyriaChatService, conn: sqlite3.Connection) -> None:
    """Our own ranking file knew that Tartus Museum and the Baron Hotel are closed, while their records said nothing."""
    silent = set()
    rows = conn.execute(
        "SELECT DISTINCT governorate_id, name_ar FROM evidence_rankings "
        "WHERE open_status LIKE 'closed%' OR open_status LIKE 'partial%' OR open_status LIKE 'reopening%';"
    ).fetchall()
    assert len(rows) >= 25
    for governorate, name in rows:
        town = GOVERNORATE_NAMES[governorate][0]
        reply = service.reply(name if town in name else f"{name} ب{town}", dialect="damascene")["reply"]
        for line in (x for x in reply.splitlines() if x.startswith("•")):
            shown = line.removeprefix("•").split(" — ")[0]
            if _own_names(shown) & _own_names(name) and not ": **" in line:
                silent.add((governorate, shown.strip()))
    assert not silent


def test_a_history_can_belong_to_a_hotel(service: SyriaChatService) -> None:
    assert "الفندق مغلق" in service.reply("فندق بارون", dialect="damascene")["reply"]
    assert "2014" in service.reply("شو صار بفندق بارون؟", dialect="damascene")["reply"]
    assert "لا يعمل فندقاً" in service.reply("مطعم بيت وكيل بحلب", dialect="damascene")["reply"]


def test_a_place_without_a_history_says_so(service: SyriaChatService) -> None:
    assert "لا أملك بعد سجلاً مؤرّخاً" in service.reply("شو صار بقلعة شيزر بالحرب؟", dialect="damascene")["reply"]
    assert "سجلاً مؤرّخاً" not in service.reply("قلعة شيزر", dialect="damascene")["reply"]


def test_a_model_never_writes_the_history(monkeypatch: pytest.MonkeyPatch) -> None:
    service = SyriaChatService(llama_server_url="http://model.invalid", model_writes_answers=True)
    monkeypatch.setattr(service, "_generate_with_llama_server", lambda *args, **kwargs: "نص من النموذج")
    assert service.reply("شو صار بالجامع الكبير بحلب؟", dialect="damascene")["mode"] == "rag_deterministic"
    out = service.reply("الجامع الكبير بحلب", dialect="damascene")
    assert "8 تشرين الأول 2026" in out["reply"], "the date must not depend on what the model wrote"


@pytest.mark.parametrize("question", ["معبد عين دارة", "معبد عين دارة مفتوح؟", "Ain Dara temple", "temples in Aleppo", "معابد حلب"])
def test_a_destroyed_temple_is_not_described_as_whole(service: SyriaChatService, question: str) -> None:
    """Until 29 December 2026 the app told of the statues and the reliefs of Ain Dara, and not that most of it was destroyed in 2018."""
    reply = service.reply(question, dialect="en" if question.isascii() else "damascene")["reply"]
    assert ("A large part of the temple was destroyed in 2018" if question.isascii() else "دُمّر جزء كبير من المعبد عام 2018") in reply, reply
