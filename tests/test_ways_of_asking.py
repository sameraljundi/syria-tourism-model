"""The same question in other words: "انصحني بفندق بحلب" has to find what "فندق بحلب" finds.

On 29 December 2026 "انصحني بفندق بحلب" put the Baron Hotel first, which is closed, and "بتنصحني بفندق بدمشق؟" gave one hotel and two museums.
The words of a topic were not found behind "at" ("بفندق"), and "منيح" and "دلني" were taken for a part of the name of a place.
"""

from __future__ import annotations

from typing import List

import pytest

from core.context_compiler import compile_evidence_pack
from core.governorates import GOVERNORATE_NAMES
from core.nlu import analyze_message
from core.retrieval.sqlite_retriever import RetrievedCandidate

KINDS = (
    "فندق", "أوتيل", "بنسيون", "منتجع", "شاليه", "مطعم", "كافيه", "قهوة", "متحف", "حمام", "كنيسة", "جامع", "دير", "قلعة", "قصر", "خان", "سوق", "مسرح",
    "مسار مشي", "مخيم",
)  # fmt: skip
WAYS = (
    "انصحني ب{} ب{}", "بتنصحني ب{} ب{}؟", "بتنصحوني ب{} ب{}؟", "دلني على {} ب{}", "دلني ع{} ب{}", "دلوني على {} ب{}", "عطيني اسم {} ب{}", "بدي {} ب{}",
    "بدي روح ع{} ب{}", "عم دوّر على {} ب{}", "في {} منيح ب{}؟", "وين في {} مرتب ب{}؟", "شو أحسن {} ب{}؟", "اقترح علي {} ب{}",
)  # fmt: skip


def _found(text: str) -> List[RetrievedCandidate]:
    turn, frame = analyze_message(text)
    pack = compile_evidence_pack(turn, frame)
    return [] if pack.top_places_instead else pack.verified_records[:4]


@pytest.mark.parametrize("city", ["دمشق", "حلب", "حمص", "طرطوس"])
@pytest.mark.parametrize("kind", KINDS)
def test_every_way_of_asking_finds_the_same(kind: str, city: str) -> None:
    """At least three of the four that are shown: other words around the question may change the weaker matches."""
    expected = [c.slug for c in _found(f"{kind} ب{city}")]
    differs = {}
    for way in WAYS:
        shown = [c.slug for c in _found(way.format(kind, city))]
        if len(set(shown) & set(expected)) < min(len(expected), 3) or bool(shown) != bool(expected):
            differs[way] = shown
    assert differs == {}, expected


def _is_closed(cand: RetrievedCandidate) -> bool:
    dated = cand.history.last_about_access if cand.history else None
    return dated.access == "closed" if dated else cand.access_status == "closed_needs_field_check"


@pytest.mark.parametrize("kind", ["فنادق", "متاحف", "حمامات", "كنائس", "جوامع", "أديرة", "قلاع", "أسواق", "مسارح"])
def test_a_list_never_starts_with_a_closed_place(kind: str) -> None:
    """Lists began with a closed museum, castle, bathhouse or monastery, with open ones below it."""
    for city, _ in GOVERNORATE_NAMES.values():
        found = _found(f"شو أحسن {kind} {city}؟")
        if found and _is_closed(found[0]):
            assert all(_is_closed(c) for c in found if c.source_table == found[0].source_table), city


def test_a_closed_place_that_is_asked_for_by_name_comes_first() -> None:
    assert _found("Military Museum of Damascus")[0].slug == "mus-dam-006"
    assert _found("فندق بارون بحلب")[0].slug == "stay_alp_001"
    assert _found("المتحف الوطني بحلب")[0].slug == "aleppo_national_museum"
    assert _found("قلعة المرقب")[0].slug == "al_marqab_castle_baniyas"


def test_a_closed_place_is_still_mentioned() -> None:
    """Marqab is the best known castle of Tartus, so an answer without it would look as if the guide did not know it."""
    assert any("قلعة المرقب" in c.name_ar for c in _found("أفضل قلاع بطرطوس"))


@pytest.mark.parametrize("name", ["فندق الشام", "جامع الكبير بحلب", "حمام النوفرة", "مطعم بيت سيسي بحلب", "خان الوزير"])
def test_names_stay_names(name: str) -> None:
    assert analyze_message(f"انصحني ب{name}")[1].named_entity_candidate == analyze_message(name)[1].named_entity_candidate


def test_a_describing_word_without_a_place_is_still_looked_up() -> None:
    assert _found("جو عائلي") != []


@pytest.mark.parametrize("text", ["بكرا بعود على حلب", "رح بلش الشغل بحمص", "بديت حس بالبرد بحلب"])
def test_verbs_are_no_places(text: str) -> None:
    assert analyze_message(text)[1].primary_intent == "general_syria"
