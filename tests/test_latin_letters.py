"""Arabic in Latin letters: "halab amne hal2?" has to get the same answer as "حلب آمنة هلق؟".

On 29 December 2026 it got a list of sights, and "fi nar bl fondo2" (a fire in the hotel) got no number to call, because every rule read Arabic
letters or English words. `eval/syria_bench/latin_letters_v1.jsonl` holds 245 messages with their Arabic spelling. The set "new"
was written after the reader and tried once before the reader was changed for it.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import pytest

from core.ingress import process_ingress
from core.ingress.latin_letters import write_in_arabic
from core.nlu import analyze_message, shareable_question
from search_geo.sqlite_builder import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

PAIRS = [json.loads(line) for line in Path("eval/syria_bench/latin_letters_v1.jsonl").read_text(encoding="utf-8").splitlines()]
SPELLINGS = {
    "damascus": ["dimashq", "el sham", "dimash2"], "rif_dimashq": ["rif dimashq", "reef dimash2"], "aleppo": ["7alab", "halab"], "homs": ["7oms", "homs"], "hama": ["7ama", "hama"],
    "latakia": ["el ladi2iye", "lattakia", "el lazi2iyeh"], "tartus": ["tartous", "6ar6ous"], "idlib": ["idlib", "edleb"], "daraa": ["dar3a", "daraa"],
    "as_suwayda": ["el swayda", "el sweida", "swaida"], "quneitra": ["el 2onaytra", "el qunaitra"], "deir_ez_zor": ["deir ezzor", "deir el zor", "deir ez-zour"], "raqqa": ["el ra22a", "el raqqa"], "al_hasakah": ["el 7asake", "el hasakeh"],
}
ABOUT_SAFETY = [
    "{} amne hal2?", "btens7ni safer 3a {}?", "khatar rou7 3a {}?", "kif el wade3 b {}?", "bel8i re7lti 3a {}?", "fini zour {} hal ayyam?", "3andi re7le 3a {}, rou7 wella la2?", "bkhaf rou7 3a {}",
]
ORDINARY = ["wen bnam b {}?", "baddi mat3am b {}", "shu fi b {}?"]
OTHER_LANGUAGES = [
    "Where can I eat in Aleppo?", "Is Damascus safe?", "best shawarma in 7alab", "2 days in Aleppo", "3 star hotel in Damascus", "I need a doctor", "kids friendly restaurant in Lattakia", "is it safe", "any mines in latakia",
    "man alone in damascus", "my son is sick", "bus to homs", "mall in damascus", "bars in bab touma", "sushi in aleppo", "fish by the sea", "ski in bloudan", "sea view latakia", "men only hammam", "dam near raqqa",
    "fell and broke my leg", "he is not breathing", "can u help me find a hotel in homs pls", "wanna eat kebab in halab", "gonna visit damas tmrw", "quel est le meilleur restaurant a alep", "ou dormir a damas",
    "est ce que la syrie est dangereuse", "visa pour la syrie", "quoi faire a lattaquie", "halep guvenli mi", "suriye vizesi nasil alinir", "en iyi kebap nerede", "wo kann ich in damaskus essen", "ist syrien sicher",
    "brauche ich ein visum", "es seguro viajar a siria", "dove mangiare a damasco", "Où manger à Damas ?", "Halep kalesi açık mı?", "Baron Hotel Aleppo", "safir hotel homs", "Krak des Chevaliers", "Hammam Bakri", "bakdash", "2al3et 7alab",
]


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


@pytest.mark.parametrize("pair", [p for p in PAIRS if p["now"] == "alike"], ids=lambda p: p["id"])
def test_the_message_is_read_like_its_arabic_spelling(pair: dict) -> None:
    latin, arabic = (analyze_message(pair[k])[1] for k in ("latin", "arabic"))
    assert (latin.primary_intent, sorted(latin.governorate_ids)) == (arabic.primary_intent, sorted(arabic.governorate_ids))
    assert latin.hard_constraints.get("emergency_code") == arabic.hard_constraints.get("emergency_code")


@pytest.mark.parametrize("governorate", SPELLINGS)
def test_every_governorate_in_latin_letters(service: SyriaChatService, governorate: str) -> None:
    wrong = []
    for name in SPELLINGS[governorate]:
        for way in ABOUT_SAFETY:
            if [s["slug"] for s in service.reply(way.format(name), dialect="damascene")["sources"]] != [f"area_situation_{governorate}", "how_safe"]:
                wrong.append(way.format(name))
        for way in ORDINARY:
            frame = analyze_message(way.format(name))[1]
            if frame.primary_intent == "is_it_safe" or frame.governorate_ids != [governorate]:
                wrong.append(way.format(name))
    assert wrong == []


@pytest.mark.parametrize("text", OTHER_LANGUAGES)
def test_other_languages_and_names_stay_as_typed(text: str) -> None:
    turn = process_ingress(text)
    assert turn.latin_text is None and write_in_arabic(text) is None


def test_the_english_names_of_the_records_are_not_read_as_messages() -> None:
    names = set()
    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        for table in ("places", "stays_v2", "museums", "faith_sites", "souqs_and_khans", "historic_hammams", "evening_zones", "nature_trails", "activities", "cultural_events", "pullman_terminals", "archaeological_sites"):
            names |= {name for (name,) in conn.execute(f"SELECT name_en FROM {table};") if name}
    assert len(names) > 500
    assert [name for name in names if write_in_arabic(name)] == []


def test_what_was_typed_is_kept() -> None:
    turn, frame = analyze_message("baddi mat3am b 7alab")
    assert (turn.latin_text, turn.clean_text) == ("baddi mat3am b 7alab", "بدي مطعم بحلب")
    assert shareable_question(turn, frame) == "baddi mat3am b 7alab"


def test_a_word_that_is_not_known_stays_in_latin_letters() -> None:
    assert write_in_arabic("wen fi trekking b 7ama?") == "وين في trekking بحماة؟"


def test_an_emergency_gets_both_languages(service: SyriaChatService) -> None:
    reply = service.reply("3ndi waj3 bsadri", dialect="damascene")
    assert "110" in reply["reply"] and "ambulance" in reply["reply"].lower() and "الإسعاف" in reply["reply"]


def test_strange_text_does_not_take_long() -> None:
    start = time.perf_counter()
    for text in ("kgkgkc9g8k" * 40 + " baddi", "b " * 400, "- el-el-el - b- 3a-", "baddi " + " ".join(f"k{i}g9c8k{i}" for i in range(200))):
        process_ingress(text)
    assert time.perf_counter() - start < 3
