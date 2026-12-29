"""Parts of the country that are no governorate: the coast, the east, the south.

"hotels on the coast" listed hotels in Damascus, "is the Syrian coast safe?" said nothing about Latakia and Tartus, and "شو في بالساحل؟" began
with a dish that has the word in its name.
"""

from __future__ import annotations

from typing import Any, Dict, List

import pytest

from core.governorates import GOVERNORATE_NAMES, governorate_name
from core.nlu import analyze_message
from core.nlu.regions import REGIONS
from core.safety import is_reference_only
from web.chat_service import SyriaChatService

WAYS_TO_SAY = {
    "coast": ["الساحل السوري", "الساحل", "المنطقة الساحلية", "المدن الساحلية", "ساحل سوريا", "the Syrian coast", "the coast", "Syria's coast", "coastal Syria", "the coast of Syria"],
    "east": ["المنطقة الشرقية", "الشرق السوري", "شرق سوريا", "شرقي سوريا", "eastern Syria", "the east of Syria", "east Syria"],
    "northeast": ["شمال شرق سوريا", "شمال شرقي سوريا", "منطقة الجزيرة", "northeast Syria", "north eastern Syria"],
    "northwest": ["شمال غرب سوريا", "northwestern Syria"],
    "south": ["الجنوب السوري", "جنوب سوريا", "المنطقة الجنوبية", "southern Syria", "the south of Syria"],
    "north": ["الشمال السوري", "شمال سوريا", "المنطقة الشمالية", "northern Syria", "the north of Syria"],
    "centre": ["المنطقة الوسطى", "وسط سوريا", "central Syria", "the centre of Syria"],
}
ALL = [(region, name) for region, names in WAYS_TO_SAY.items() for name in names]


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str, **context: Any) -> Dict[str, Any]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene", **context)


def _names(region: str, question: str) -> List[str]:
    return [governorate_name(g, is_en=question.isascii()) for g in REGIONS[region].governorates]


def _with_b(name: str) -> str:
    """ "بالساحل", "بشمال سوريا"."""
    return f"ب{name}"


def test_every_region_has_governorates_of_ours() -> None:
    assert set(WAYS_TO_SAY) == set(REGIONS)
    for region in REGIONS.values():
        assert len(set(region.governorates)) == len(region.governorates) > 1 and set(region.governorates) <= set(GOVERNORATE_NAMES)


@pytest.mark.parametrize("region, name", ALL)
def test_places_come_from_every_governorate_of_the_region(service: SyriaChatService, region: str, name: str) -> None:
    question = f"what is there to see in {name}?" if name.isascii() else f"شو في {_with_b(name)}؟"
    out = _ask(service, question, context_governorate="damascus")
    names = _names(region, question)
    assert (f"{', '.join(names[:-1])} and {names[-1]}." if question.isascii() else f"{' و'.join(names)}.") in out["reply"], out["reply"]
    asked = [g for g in REGIONS[region].governorates if not is_reference_only(g)]
    shown = out["reply"].split("• ")[1:]
    for governorate in asked:
        assert any(f"— {governorate_name(governorate, is_en=question.isascii())}" in line for line in shown), (governorate, out["reply"])
    for other in set(GOVERNORATE_NAMES) - set(asked):
        assert not any(line.split("\n")[0].split(":")[0].endswith(f"— {governorate_name(other, is_en=question.isascii())}") for line in shown), (other, out["reply"])
    assert out["active_governorate"] is None  # the conversation is not about one of them


@pytest.mark.parametrize("region, name", ALL)
def test_is_it_safe_has_the_facts_of_every_governorate(service: SyriaChatService, region: str, name: str) -> None:
    question = f"is {name} safe?" if name.isascii() else f"هل {name} آمن؟"
    out = _ask(service, question)
    facts = [s["slug"] for s in out["sources"] if s["source_table"] == "traveler_facts"]
    assert facts == [*(f"area_situation_{g}" for g in REGIONS[region].governorates), "how_safe"], out["reply"]


@pytest.mark.parametrize("question", ["شو في بالجنوب السوري؟", "فنادق بجنوب سوريا", "castles in southern Syria", "is southern Syria safe?"])
def test_the_south_brings_its_warnings_and_no_sights_where_travel_is_not_advised(service: SyriaChatService, question: str) -> None:
    reply = _ask(service, question)["reply"]
    assert reply.count("⛔") == 2 and ("As-Suwayda" in reply or "السويداء" in reply) and ("Quneitra" in reply or "القنيطرة" in reply), reply
    assert not any(f"— {name}" in reply for name in ("As-Suwayda", "Quneitra", "السويداء", "القنيطرة")), reply


@pytest.mark.parametrize("question, intent", [
    ("فنادق بالساحل", "stays"), ("hotels on the coast", "stays"), ("مطاعم على الساحل السوري", "dining_discovery"), ("restaurants on the Syrian coast", "dining_discovery"),
    ("قلاع الساحل السوري", "heritage_places"), ("castles on the coast", "heritage_places"),
])
def test_hotels_meals_and_castles_on_the_coast(service: SyriaChatService, question: str, intent: str) -> None:
    out = _ask(service, question)
    assert out["intent"] == intent and "Damascus" not in out["reply"] and "دمشق" not in out["reply"], out["reply"]
    # Each line says in which of the two it is
    assert all(any(name in line for line in out["reply"].split("• ")[1:]) for name in _names("coast", question)), out["reply"]


@pytest.mark.parametrize("question, governorates", [
    ("شو في باللاذقية على الساحل السوري؟", ["latakia"]), ("Tartus on the Syrian coast", ["tartus"]), ("شو في بالساحل اللبناني؟", []), ("the Lebanese coast", []),
    ("the coast of Turkey", []), ("is the Greek coast safe?", []), ("hotels on the Greek coast", []), ("beach hotels on the Spanish coast", []), ("Gold Coast hotel", []),
    ("رحلة عالساحل التركي", []), ("شو في بحوران؟", ["daraa"]),
])
def test_a_named_governorate_wins_and_other_countries_have_other_coasts(question: str, governorates: List[str]) -> None:
    frame = analyze_message(question)[1]
    assert frame.governorate_ids == governorates and "regions" not in frame.hard_constraints


@pytest.mark.parametrize("question, name", [
    ("Ancient Villages of Northern Syria", "Ancient Villages of Northern Syria"), ("القرى الأثرية في شمال سوريا", "القرى الأثرية في شمال سوريا"), ("كشك الساحل", "كشك الساحل"),
    ("قلعة جعبر بشمال سوريا", "قلعة جعبر"),
])
def test_the_name_of_one_record_is_no_region(service: SyriaChatService, question: str, name: str) -> None:
    lines = _ask(service, question)["reply"].split("\n")
    assert next(line for line in lines if line.startswith("• ")).startswith(f"• {name}")
    assert not any(line.startswith("**") for line in lines), lines


@pytest.mark.parametrize("question, governorates", [
    ("هل الجنوب السوري والساحل آمن؟", ["latakia", "tartus", "daraa", "as_suwayda", "quneitra"]),
    ("are the Syrian coast and southern Syria safe?", ["latakia", "tartus", "daraa", "as_suwayda", "quneitra"]),
    ("هل الساحل والمنطقة الشرقية آمنين؟", ["latakia", "tartus", "deir_ez_zor", "raqqa", "al_hasakah"]),
    ("is it safe to drive from the coast to eastern Syria?", ["latakia", "tartus", "deir_ez_zor", "raqqa", "al_hasakah"]),
    ("هل دمشق والمنطقة الشرقية آمنين؟", ["damascus", "deir_ez_zor", "raqqa", "al_hasakah"]),
])
def test_an_answer_about_safety_leaves_out_no_part_of_the_question(service: SyriaChatService, question: str, governorates: List[str]) -> None:
    reply = _ask(service, question)["reply"]
    is_en = question.isascii()
    missing = [g for g in governorates if f"**{governorate_name(g, is_en=is_en)}:**" not in reply]
    assert not missing, reply


@pytest.mark.parametrize("question, names", [("قلاع بالساحل والجنوب السوري", ("الساحل السوري", "الجنوب السوري")), ("castles on the coast and in central Syria", ("Syrian coast", "Central Syria"))])
def test_a_list_for_two_regions_has_places_from_both(service: SyriaChatService, question: str, names: Any) -> None:
    reply = _ask(service, question)["reply"]
    assert all(f"**{name}:**" in reply for name in names), reply


@pytest.mark.parametrize("message", ["في قصف بالساحل وانا هون", "في قصف بالجنوب السوري وانا هون", "في قصف بالمنطقة الوسطى وانا هون"])
def test_danger_in_a_region_still_opens_with_the_emergency_numbers(service: SyriaChatService, message: str) -> None:
    first = _ask(service, message)["reply"].split("\n")[0]
    assert "110" in first and "112" in first, first
