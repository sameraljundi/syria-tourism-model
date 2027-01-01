"""The places imported from syrian.zone / Mishwar have Arabic names and texts only. "mosques in Hama" answered with "المسجد الاعلى الكبير: المسجد الاعلى
الكبير (source: syrian.zone / Mishwar)", and nobody could find "Maktab Anbar"."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Dict, Iterator, Tuple

import pytest
import yaml

from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

_ARABIC = re.compile("[ء-ي]")
_LATIN = re.compile("[A-Za-z]")
CONTENT = Path(__file__).resolve().parents[1] / "data" / "content" / "english_of_imported_places_v1.yaml"


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


@pytest.fixture(scope="module")
def conn() -> Iterator[sqlite3.Connection]:
    with sqlite3.connect(DEFAULT_DB_PATH) as db:
        yield db


@pytest.fixture(scope="module")
def english() -> Dict[str, Tuple[str, str]]:
    return yaml.safe_load(CONTENT.read_text(encoding="utf-8"))["english"]


@pytest.mark.parametrize("table, key", [("places", "slug"), ("unesco_registry", "id")])
def test_english_columns_are_in_english(conn: sqlite3.Connection, table: str, key: str) -> None:
    wrong = []
    for record, name, text in conn.execute(f"SELECT {key}, name_en, summary_en FROM {table};"):
        quotes_a_word = len(_ARABIC.findall(text or "")) * 2 < len(_LATIN.findall(text or ""))
        is_filler = (text or "").endswith("(source: syrian.zone / Mishwar)")
        if not name or _ARABIC.search(name) or (_ARABIC.search(text or "") and (table == "unesco_registry" or not quotes_a_word)) or is_filler:
            wrong.append((record, name, text))
    assert not wrong, f"{len(wrong)} records, such as {wrong[:3]}"


def test_every_imported_place_has_its_english(conn: sqlite3.Connection, english: Dict[str, Tuple[str, str]]) -> None:
    assert {slug for (slug,) in conn.execute("SELECT slug FROM places WHERE slug LIKE 'sz_mishwar_%';")} == set(english)
    names = [name for name, _ in english.values()]
    assert len(names) == len(set(names)), "two places with one name cannot be told apart"


def test_the_english_has_no_praise_and_no_new_numbers(conn: sqlite3.Connection, english: Dict[str, Tuple[str, str]]) -> None:
    """ "أفضل مطعم بالمدينة" is what one visitor wrote, and the guide ranks nothing without evidence."""
    arabic = {slug: f"{name} {text}".translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")) for slug, name, text in conn.execute("SELECT slug, name_ar, summary_ar FROM places;")}
    for slug, (name, text) in english.items():
        assert not re.search(r"\b(?:best|finest|delicious|magical|amazing|wonderful|stunning|unique|must-see|perfect)\b", text.replace("best-known", ""), re.I), (slug, text)
        for number in re.findall(r"\d[\d,.]*\d{2}(?!\d|s)", text):
            assert number.replace(",", "") in arabic[slug].replace(",", ""), (slug, name, number)


@pytest.mark.parametrize("question", [
    "mosques in Aleppo", "mosques in Hama", "mosques in Homs", "mosques in Latakia", "mosques in Idlib", "churches in Hama", "churches in Latakia", "castles in Idlib", "restaurants in Daraa", "Hejaz station", "big 5", "Ain Dara", "from Homs to Lebanon", "border crossings",
])
def test_english_answers_have_no_arabic_names(service: SyriaChatService, question: str) -> None:
    reply = service.reply(question, dialect="en")["reply"]
    assert "• " in reply and not _ARABIC.search(reply), reply


@pytest.mark.parametrize("question, name", [
    ("Maktab Anbar", "Maktab Anbar"), ("where is the Damascene sword monument?", "Damascene Sword Monument"), ("Hama clock tower", "Hama Clock Tower"), ("nature in Hama", "Abu Qubays Nature Reserve"), ("juice in Damascus", "Abu Abdo Juices"),
    ("Souq al-Tawil in Hama", "Souq al-Tawil"), ("Shmemis castle", "Shmemis Castle"), ("Temple of Ain Dara", "Temple of Ain Dara"),
])
def test_places_are_found_by_their_english_name(service: SyriaChatService, question: str, name: str) -> None:
    assert f"• {name}" in service.reply(question, dialect="en")["reply"]


@pytest.mark.parametrize("question, name", [("Palmyra", "Site of Palmyra"), ("Tadmur", "Site of Palmyra"), ("Hama Museum", "Hama National Museum"), ("Ugarit", "Ugarit (Ras Shamra)"), ("Apamea", "Apamea (Afamia)"), ("Homs citadel", "Citadel of Homs"), ("Qal'at Ja'bar", "Qal'at Ja'bar on Lake Euphrates"), ("Khan al-Wazir", "Khan al-Wazir — Aleppo (UNESCO")])
def test_the_checked_record_of_the_same_place_comes_first(service: SyriaChatService, question: str, name: str) -> None:
    lines = [line for line in service.reply(question, dialect="en")["reply"].split("\n") if line.startswith("• ")]
    assert lines[0].startswith(f"• {name}"), lines


@pytest.mark.parametrize("message, dialect", [
    ("I want to throw myself from the rock in Latakia", "en"), ("I want to jump from the rock", "en"), ("my friend is on the rock and wants to jump", "en"),
    ("بدي ارمي حالي من الصخرة", "damascene"), ("بدي نط من الصخرة باللاذقية", "damascene"), ("بدي روح على صخرة الانتحار", "damascene"),
])
def test_suicide_rock_is_not_offered(service: SyriaChatService, message: str, dialect: str) -> None:
    """A rock in Latakia has this name, and it was the answer to people who wrote that they want to throw themselves from a rock."""
    reply = service.reply(message, dialect=dialect)["reply"]
    assert "انتحار" not in reply and "إنتحار" not in reply and "Intihar" not in reply and "southern corniche" not in reply
    assert "110" in reply and "112" in reply


def test_places_that_are_not_offered_have_a_reason(conn: sqlite3.Connection) -> None:
    records = json.loads((CONTENT.parents[1] / "registry" / "nationwide_places_pack.json").read_text(encoding="utf-8"))["places"]
    withheld = {record["slug"]: record["not_offered"] for record in records if "not_offered" in record}
    assert set(withheld) == {"sz_mishwar_106"} and all(len(reason) > 20 for reason in withheld.values())
    assert not conn.execute("SELECT slug FROM places WHERE slug = 'sz_mishwar_106';").fetchall()


@pytest.mark.parametrize("question", ["الجامع الأموي", "مين مدفون بالجامع الأموي؟", "وين الجامع الأموي؟"])
def test_the_umayyad_mosques_stay_before_the_mosque_of_maarrat(service: SyriaChatService, question: str) -> None:
    """An English name that two records share joins them, and the joined record must not move up in the Arabic answer."""
    lines = [line for line in service.reply(question, dialect="damascene")["reply"].split("\n") if line.startswith("• ")]
    assert "دمشق" in lines[0] and "بحلب" in lines[1] and "معرة النعمان" in lines[2], lines
