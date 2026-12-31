"""The sights of the whole country.

"what to see in Syria?" found nothing, "best places to visit in Syria" began with a hotel and a place in Quneitra, and "مواقع اليونسكو" listed a mosaic
in As-Suwayda and a khan in Hama, although the pack holds the register of the six world heritage sites.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from typing import Any, Dict, List

import pytest

from core.retrieval.sqlite_retriever import _WORLD_HERITAGE, DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

SITES = ("دمشق القديمة", "بصرى الشام", "تدمر", "حلب القديمة", "قلعة الحصن", "قلعة صلاح الدين", "القرى الأثرية في شمال سوريا")
SITES_EN = ("Damascus", "Bosra", "Palmyra", "Aleppo", "Crac des Chevaliers", "Qal'at Salah El-Din", "Ancient Villages of Northern Syria")


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str, **context: Any) -> Dict[str, Any]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene", **context)


def _names(out: Dict[str, Any]) -> List[str]:
    return [line[2:].split(" — ")[0] for line in out["reply"].split("\n") if line.startswith("• ")]


def _are_the_sites(names: List[str], question: str) -> bool:
    sites = SITES_EN if question.isascii() else SITES
    return len(names) == len(sites) and all(site in name for site, name in zip(sites, names))


@pytest.mark.parametrize("context", [None, "tartus"])
@pytest.mark.parametrize("question", [
    "what to see in Syria?", "best places to visit in Syria", "what to do in Syria", "top 10 things to do in Syria", "I have never been to Syria, where should I start?", "tell me about Syria",
    "what is Syria famous for?", "is there anything to see in Syria?", "archaeological sites in Syria", "وين روح بسوريا؟", "شو في بسوريا؟", "أجمل أماكن سوريا", "أهم المعالم بسوريا",
    "شو أهم الأماكن السياحية بسوريا؟", "أول مرة بزور سوريا، شو بتنصحني؟", "معالم سوريا", "آثار سوريا", "احكيلي عن سوريا", "سوريا",
])
def test_where_to_go_in_syria(service: SyriaChatService, question: str, context: str | None) -> None:
    out = _ask(service, question, context_governorate=context)
    assert out["crag_verdict"] == "CORRECT" and _are_the_sites(_names(out), question), out["reply"]
    assert out["reply"].startswith(("لا أرتّب معالم سوريا كلها", "I do not rank the sights of the whole country")), out["reply"]


@pytest.mark.parametrize("question", ["مواقع اليونسكو", "مواقع اليونسكو بسوريا", "كم موقع يونسكو بسوريا؟", "UNESCO sites", "how many UNESCO sites in Syria?", "world heritage sites in Syria"])
def test_the_six_world_heritage_sites(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert _are_the_sites(_names(out), question), out["reply"]
    assert out["reply"].startswith(("في سوريا ستة مواقع", "Syria has six UNESCO World Heritage sites")) and ("12" in out["reply"] or "Twelve" in out["reply"]), out["reply"]


def test_the_list_is_the_register() -> None:
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        inscribed = conn.execute("SELECT unesco_year, governorate_id FROM unesco_registry WHERE unesco_status = 'inscribed'").fetchall()
        tentative = conn.execute("SELECT COUNT(*) FROM unesco_registry WHERE unesco_status = 'tentative'").fetchone()[0]
        in_danger = {year for (year,) in conn.execute("SELECT in_danger_since FROM unesco_registry WHERE unesco_status = 'inscribed'")}
        places = conn.execute(f"SELECT unesco_year, governorate_id, unesco_status FROM places WHERE slug IN ({','.join('?' * len(_WORLD_HERITAGE))})", _WORLD_HERITAGE).fetchall()
    assert len(inscribed) == 6 and tentative == 12, "the answer says six and twelve"
    assert len(places) == 7 and all(status == "inscribed" for _, _, status in places)
    assert in_danger == {2013}, "the answer says that all of them are listed as in danger since then"
    assert {year for year, _ in inscribed} == {year for year, _, _ in places}
    assert all(any(year == y and place in governorates for y, governorates in inscribed) for year, place, _ in places)


def test_dangers_and_damage_are_said(service: SyriaChatService) -> None:
    aleppo = next(line for line in _ask(service, "UNESCO sites")["reply"].split("\n") if "Aleppo" in line)
    assert "damage" in aleppo and "2023 earthquake" in aleppo, aleppo
    assert "World Heritage in Danger" in _ask(service, "UNESCO sites")["reply"] and "المعرّض للخطر" in _ask(service, "مواقع اليونسكو")["reply"]
    palmyra = next(line for line in _ask(service, "شو في بسوريا؟")["reply"].split("\n") if "تدمر" in line)
    assert "الألغام" in palmyra and "2015" in palmyra, palmyra
    assert "مخلفات حرب" in _ask(service, "مواقع اليونسكو")["reply"].split("\n")[-1]


def test_the_conversation_is_about_no_city_yet(service: SyriaChatService) -> None:
    assert _ask(service, "what to see in Syria?", context_governorate="tartus")["active_governorate"] is None


@pytest.mark.parametrize("question, unwanted", [("وين روح غير الشام؟", "دمشق"), ("شو في بسوريا غير دمشق؟", "دمشق"), ("ما بحب القلاع، وين روح بسوريا؟", "قلعة"), ("UNESCO sites other than Palmyra", "Palmyra")])
def test_what_is_excluded_stays_out(service: SyriaChatService, question: str, unwanted: str) -> None:
    out = _ask(service, question)
    assert len(_names(out)) >= 5 and not [n for n in _names(out) if unwanted in n], out["reply"]
    assert "ستة" not in out["reply"].split("\n")[0] and "six" not in out["reply"].split("\n")[0], out["reply"]


@pytest.mark.parametrize("question", [
    "مواقع اليونسكو بحلب", "هل النواعير يونسكو؟", "is Palmyra a UNESCO site?", "القائمة المؤقتة لليونسكو", "قلاع سوريا", "شو في بشمال سوريا؟", "places to stay in Syria", "هل سوريا آمنة؟", "is it safe to visit Syria?",
    "when is the best time to visit Syria?", "what do I need to visit Syria?", "how to get to Syria", "شو أحسن أكلات سوريا؟", "رحلة أسبوع بسوريا", "شو في أخبار بسوريا؟", "شو في بلبنان؟", "أماكن سياحية للأطفال بسوريا", "do I need a visa to visit Syria?",
    "what to wear in Syria", "شو بشوف بحلب؟", "what to see in Tartus?", "شو في صاير بسوريا؟", "شو في شي صاير هلق بسوريا", "what is happening in Syria?", "شو ما لازم زور بسوريا", "أماكن ما لازم زور بسوريا",
    "places not to visit in Syria", "places to avoid in Syria", "visit all UNESCO sites in 7 days", "how many days for the UNESCO sites?", "قديش زيارة سوريا", "بكم زيارة سوريا", "شو في شارع مسكر بسوريا",
])
def test_other_questions_get_another_answer(service: SyriaChatService, question: str) -> None:
    names = _names(_ask(service, question))
    assert not _are_the_sites(names, question), names


@pytest.mark.parametrize("question", ["I don't like ruins, what to see in Syria?", "ما بحب الآثار، وين روح بسوريا؟", "شو في بسوريا غير مواقع اليونسكو؟"])
def test_nothing_is_left_of_the_list(service: SyriaChatService, question: str) -> None:
    """All six are ruins, although Palmyra is not called so in its name."""
    out = _ask(service, question)
    assert not _names(out) and out["reply"].startswith(("بأي محافظة", "Which Syrian city")), out["reply"]


@pytest.mark.parametrize("question, city, unwanted", [("وين روح غير حلب؟", "aleppo", "حلب"), ("where to go except Aleppo", "aleppo", "Aleppo"), ("وين روح غير الشام؟", "damascus", "دمشق")])
def test_not_the_city_of_the_conversation(service: SyriaChatService, question: str, city: str, unwanted: str) -> None:
    out = _ask(service, question, context_governorate=city)
    assert len(_names(out)) >= 5 and not [n for n in _names(out) if unwanted in n], out["reply"]


@pytest.mark.parametrize("question", ["is it a UNESCO site?", "هل هي موقع يونسكو؟"])
def test_is_it_a_world_heritage_site_is_about_the_city_of_the_conversation(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question, context_governorate="aleppo")
    assert out["active_governorate"] == "aleppo" and not _are_the_sites(_names(out), question), out["reply"]


def test_where_do_we_go_is_about_the_city_of_the_conversation(service: SyriaChatService) -> None:
    assert _are_the_sites(_names(_ask(service, "وين روح؟")), "وين روح؟")
    out = _ask(service, "وين روح؟", context_governorate="tartus")
    assert out["crag_verdict"] == "CORRECT" and out["active_governorate"] == "tartus" and _names(out), out["reply"]
    assert "دمشق" not in "".join(_names(out)), out["reply"]
