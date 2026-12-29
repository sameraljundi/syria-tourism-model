"""Questions about one kind of sight: "قصور حماة", "markets in Aleppo", "is there a castle in Al-Hasakah?".

The answers searched for the plural, which few names have: "قصور حماة" missed both palaces of Hama, "markets in Aleppo"
found nothing, and tells were shown to those who asked for castles in Al-Hasakah, without a word that none is known.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from typing import Dict, List, Set

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.retrieval.kinds_of_sights import KINDS as KINDS_OF_SIGHTS
from core.retrieval.kinds_of_sights import sights_of
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

KINDS = {  # as asked in Arabic and in English, the first words of the names in the records
    "castle": ("قلاع", "castles", "قلعة"),
    "palace": ("قصور", "palaces", "قصر"),
    "khan": ("خانات", "khans", "خان"),
    "souq": ("أسواق", "markets", "سوق|السوق"),
    "monastery": ("أديرة", "monasteries", "دير"),
    "church": ("كنائس", "churches", "كنيسة|كاتدرائية"),
    "mosque": ("جوامع", "mosques", "جامع|الجامع|مسجد|المسجد"),
    "theatre": ("مسارح", "theatres", "مسرح"),
    "hammam": ("حمامات", "hammams", "حمام"),
    "museum": ("متاحف", "museums", "متحف|المتحف"),
}
UNKNOWN = re.compile("لا أعرف|I know no ")


def _records(first_words: str) -> Dict[str, Set[str]]:
    """The names of the sights of each governorate that begin with one of the words."""
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        rows = conn.execute(
            """SELECT governorate_id, name_ar FROM catalog_index
            WHERE source_table IN ('archaeological_sites', 'faith_sites', 'souqs_and_khans', 'historic_hammams', 'museums')
            UNION SELECT governorate_id, name_ar FROM places WHERE trust_tier = 'T1_OFFICIAL_VERIFIED' AND category IN ('heritage', 'museum', 'heritage_religious', 'souq')"""
        ).fetchall()
    found: Dict[str, Set[str]] = {g: set() for g in GOVERNORATE_NAMES}
    for governorate, name in rows:
        if re.match(rf"(?:{first_words})(?!\w)", name):
            found[governorate].add(name)
    return found


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str) -> dict:
    return service.reply(question, dialect="en" if question.isascii() else "damascene")


def _slugs(result: dict) -> List[str]:
    return [source["slug"] for source in result["sources"]]


@pytest.mark.parametrize("governorate", list(GOVERNORATE_NAMES))
@pytest.mark.parametrize("kind", list(KINDS))
def test_recorded_sights_of_a_kind_are_shown_first(service: SyriaChatService, kind: str, governorate: str) -> None:
    """And in both languages the same ones. "I know none" is only said where the records have none."""
    plural_ar, plural_en, first_words = KINDS[kind]
    arabic, english = GOVERNORATE_NAMES[governorate]
    in_arabic, in_english = _ask(service, f"{plural_ar} {arabic}"), _ask(service, f"{plural_en} in {english}")
    assert _slugs(in_arabic) == _slugs(in_english)
    recorded = _records(first_words)[governorate]
    assert bool(UNKNOWN.search(in_arabic["reply"])) == bool(UNKNOWN.search(in_english["reply"]))
    if recorded:
        assert not UNKNOWN.search(in_arabic["reply"]), recorded
        shown = in_arabic["sources"]
        assert shown and all(source["governorate"] == english for source in shown)
        assert any(re.match(rf"(?:{first_words})(?!\w)", source["name_ar"]) for source in shown), (recorded, [s["name_ar"] for s in shown])


@pytest.mark.parametrize("arabic, english, expected", [
    ("قصور حماة", "palaces in Hama", {"qasr_ibn_wardan", "mus-ham-002"}),
    ("قلاع حمص", "castles in Homs", {"crac_des_chevaliers", "sy-arch-031"}),
    ("أسواق حلب", "markets in Aleppo", {"al_madina_covered_souqs_aleppo"}),
    ("أديرة حمص", "monasteries in Homs", {"fh-hom-005", "fh-hom-006"}),
    ("متاحف دمشق", "museums in Damascus", {"national_museum_damascus", "azm_palace_damascus"}),
    ("خانات دمشق", "khans in Damascus", {"khan_asad_pasha"}),
    ("معابد حمص", "temples in Homs", {"site_of_palmyra"}),
    ("معابد طرطوس", "temples in Tartus", {"amrit_phoenician_site", "hosn_suleiman_tartus"}),
    ("جوامع حمص", "mosques in Homs", {"khalid_ibn_al_walid_mosque"}),
])
def test_what_is_known_for_a_kind_is_among_the_first(service: SyriaChatService, arabic: str, english: str, expected: Set[str]) -> None:
    for question in (arabic, english):
        assert expected <= set(_slugs(_ask(service, question))), question


@pytest.mark.parametrize("kind, governorate, slugs", [
    ("museum", "damascus", ["mus-dam-006", "national_museum_damascus"]),  # the military museum and the national one are 200 m apart
    ("church", "aleppo", ["fh-ale-005", "fh-ale-010"]),  # two Armenian Orthodox ones
    ("church", "daraa", ["fh-dar-003", "fh-dar-004"]),  # a cathedral and a monastery in Bosra
    ("mosque", "daraa", ["al_omari_mosque_bosra", "fh-dar-002"]),  # one of the same name in Bosra and in Daraa
    ("monastery", "rif_dimashq", ["fh-rfd-001", "fh-rfd-002"]),  # the two of Maaloula
])
def test_two_sights_stay_two(kind: str, governorate: str, slugs: List[str]) -> None:
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        assert set(slugs) <= {sight.slug for sight in sights_of(conn, KINDS_OF_SIGHTS[kind], [governorate])}


@pytest.mark.parametrize("kind, governorate, name", [
    ("castle", "tartus", "المرقب"), ("castle", "deir_ez_zor", "الرحبة"), ("mosque", "homs", "خالد بن الوليد"), ("souq", "aleppo", "سوق المدينة"),
    ("museum", "latakia", "اللاذقية"), ("museum", "hama", "متحف حماة"), ("theatre", "latakia", "جبلة"), ("temple", "tartus", "عمريت"),
])
def test_one_sight_with_several_records_is_listed_once(kind: str, governorate: str, name: str) -> None:
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        names = dict(conn.execute("SELECT slug, name_ar FROM catalog_index;").fetchall())
        shown = [names[sight.slug] for sight in sights_of(conn, KINDS_OF_SIGHTS[kind], [governorate])]
    assert len([n for n in shown if name in n]) == 1, shown


@pytest.mark.parametrize("question, said, first", [
    ("أديرة دمشق", "لا أعرف أديرة في دمشق. هذه أقرب ما أعرفه:", "دير سيدة صيدنايا"),
    ("monastery near Damascus", "I know no monasteries in Damascus. These are the nearest that I know:", "Saidnaya"),
    ("في خان بحمص؟", "لا أعرف خانات في حمص. هذه أقرب ما أعرفه:", "حماة"),
    ("أديرة اللاذقية", "لا أعرف أديرة في اللاذقية. لكني أعرف هناك كنائس:", "كنيسة"),
    ("monasteries in Latakia", "I know no monasteries in Latakia. I know these churches there:", "Church"),
    ("قصور طرطوس", "لا أعرف قصوراً في طرطوس.\nوهذه أشهر الأماكن في طرطوس:", "أرواد"),
    ("is there a castle in Al-Hasakah?", "I know no castles in Al-Hasakah.\nThese are the best-known places in Al-Hasakah:", ""),
    ("قلاع الحسكة وحمص", "لا أعرف قلاعاً في الحسكة. وهذا ما أعرفه:", "قلعة الحصن"),
    ("castles in Homs and Al-Hasakah", "I know no castles in Al-Hasakah. This is what I do know:", "Crac"),
])
def test_says_so_when_none_is_known(service: SyriaChatService, question: str, said: str, first: str) -> None:
    """Before the tells of Al-Hasakah, which were shown as if they were its castles."""
    reply = _ask(service, question)["reply"]
    assert said in reply, reply
    line = next(line for line in reply.splitlines() if line.startswith("•"))
    assert first in line, line


def test_nearest_ones_elsewhere_say_how_far_from_the_city(service: SyriaChatService) -> None:
    lines = [line for line in _ask(service, "أديرة دمشق")["reply"].splitlines() if line.startswith("•")]
    km = [int(re.search(r"نحو (\d+) كم من مدينة دمشق", line)[1]) for line in lines]  # type: ignore[index]
    assert len(km) >= 2 and km == sorted(km) and km[-1] <= 60


@pytest.mark.parametrize("plural, one", [
    ("متاحف حمص", "في متحف بحمص؟"),
    ("قلاع إدلب", "في قلعة بإدلب؟"),
    ("جوامع طرطوس", "في جامع قديم بطرطوس؟"),
    ("كنائس اللاذقية", "وين في كنيسة باللاذقية"),
    ("castles in Latakia", "a castle in Latakia"),
    ("markets in Hama", "old market in Hama"),
    ("temples in Tartus", "is there a temple in Tartus?"),
    ("hammams in Damascus", "turkish baths in Damascus"),
])
def test_asked_for_one_shows_the_same(service: SyriaChatService, plural: str, one: str) -> None:
    """ "temple in Tartus" and "khan in Homs" found nothing, "في جامع قديم بطرطوس؟" showed markets."""
    assert _slugs(_ask(service, one)) == _slugs(_ask(service, plural)) != []


@pytest.mark.parametrize("question, first", [
    ("كنائس أرمنية بحلب", "fh-ale-005"),
    ("Armenian churches in Aleppo", "fh-ale-005"),
    ("crusader castles in Syria", "crac_des_chevaliers"),
    ("قلعة صليبية بطرطوس", "sy-arch-053"),
])
def test_what_it_is_like_decides_which_one_is_first(service: SyriaChatService, question: str, first: str) -> None:
    assert _slugs(_ask(service, question))[0] == first


@pytest.mark.parametrize("question, slug, away", [
    ("متاحف تدمر", "mus-hms-002", "أقل من 1 كم من تدمر"),
    ("museums near the Umayyad Mosque", "azm_palace_damascus", "Less than 1 km from Umayyad Mosque"),
    ("خانات قرب الجامع الأموي بدمشق", "khan_asad_pasha", "أقل من 1 كم من الجامع الأموي"),
    ("churches in Bab Touma", "chapel_of_saint_ananias", "Less than 1 km from Bab Touma"),
    ("قلاع مصياف", "masyaf_castle", ""),
])
def test_in_a_town_or_near_a_sight_the_nearest_is_first(service: SyriaChatService, question: str, slug: str, away: str) -> None:
    """The best-known one of those less than 1 km away."""
    result = _ask(service, question)
    assert _slugs(result)[0] == slug
    assert away in result["reply"]


@pytest.mark.parametrize("question", ["قلاع سوريا", "castles in Syria", "متاحف", "أفضل جوامع سوريا", "churches"])
def test_the_whole_country_shows_one_of_each_governorate(service: SyriaChatService, question: str) -> None:
    """And none where the guide sends no tourists."""
    governorates = [source["governorate"] for source in _ask(service, question)["sources"]]
    assert len(governorates) == len(set(governorates)) == 4
    assert not {"Quneitra", "As-Suwayda"} & set(governorates)


@pytest.mark.parametrize("question", ["قلاع سوريا", "castles in Syria", "شو في قلاع بسوريا؟"])
def test_the_whole_country_is_not_the_governorate_of_the_question_before(service: SyriaChatService, question: str) -> None:
    result = service.reply(question, dialect="en" if question.isascii() else "damascene", context_governorate="al_hasakah")
    assert len({source["governorate"] for source in result["sources"]}) == 4


@pytest.mark.parametrize("question, said", [("في قلاع؟", "لا أعرف قلاعاً في الحسكة."), ("are there any castles?", "I know no castles in Al-Hasakah.")])
def test_without_a_place_it_is_the_governorate_of_the_question_before(service: SyriaChatService, question: str, said: str) -> None:
    result = service.reply(question, dialect="en" if question.isascii() else "damascene", context_governorate="al_hasakah")
    assert result["reply"].startswith(said)


def test_what_is_far_from_the_city_comes_last(service: SyriaChatService) -> None:
    """The mosque of Palmyra is 144 km from Homs, and was the first of "جوامع حمص" because it is in a world heritage site."""
    names = [source["name_ar"] for source in _ask(service, "جوامع حمص")["sources"]]
    assert "خالد بن الوليد" in names[0] and "تدمر" in names[-1]


@pytest.mark.parametrize("question, warning", [
    ("قلاع حمص", "متضرّر، تحقّق محلياً"),
    ("museums in Aleppo", "Closed for restoration, with no reopening date"),
    ("أسواق السويداء", "لا يُنصح بالسفر إليها حالياً"),
    ("خانات دير الزور", "يُمنع تصوير الجسور"),
    ("temples in Homs", "Unexploded ordnance"),
])
def test_warnings_stay(service: SyriaChatService, question: str, warning: str) -> None:
    assert warning in _ask(service, question)["reply"]


@pytest.mark.parametrize("question", ["temples in Homs", "معابد حمص", "معابد سوريا"])
def test_destroyed_temples_are_not_offered_as_sights(service: SyriaChatService, question: str) -> None:
    """The imported list of ancient places has the temples of Bel and Baalshamin, and not that they were blown up in 2015."""
    slugs = _slugs(_ask(service, question))
    assert slugs[0] == "site_of_palmyra" and not [slug for slug in slugs if slug.startswith("pleiades")]


@pytest.mark.parametrize("question, slug", [
    ("أسواق حلب المسقوفة", "al_madina_covered_souqs_aleppo"),
    ("قلعة صلاح الدين باللاذقية", "qalat_salah_el_din_latakia"),
    ("قلعة حمص", "sy-arch-031"),
    ("متحف أفاميا", "mus-ham-003"),
    ("حميدية الدير", "al_hamidiyah_souq"),
    ("bosra roman theatre", "ancient_city_of_bosra"),
    ("قلعة حلب", "citadel_of_aleppo"),
    ("قصر العظم بحماة", "mus-ham-002"),
])
def test_a_name_is_still_a_name(service: SyriaChatService, question: str, slug: str) -> None:
    """These begin with the word for a kind, and one of them with its plural."""
    assert _slugs(_ask(service, question))[0] == slug


@pytest.mark.parametrize("question, intent", [
    ("فندق بخان قديم بدمشق", "stays"),
    ("مطعم بخان بحلب", "dining_discovery"),
    ("فندق جنب كنيسة باللاذقية", "stays"),
    ("شو في بدير الزور", "general_syria"),
])
def test_a_kind_of_sight_beside_the_question_changes_nothing(service: SyriaChatService, question: str, intent: str) -> None:
    result = _ask(service, question)
    assert result["intent"] == intent and "لا أعرف خانات" not in result["reply"] and "لا أعرف كنائس" not in result["reply"]


@pytest.mark.parametrize("question, kinds", [
    ("museums and markets in Damascus", ["national_museum_damascus", "al_hamidiyah_souq"]),
    ("جوامع وكنائس حمص", ["khalid_ibn_al_walid_mosque", "umm_al_zennar_church_homs"]),
    ("قلاع ومتاحف حلب", ["citadel_of_aleppo", "aleppo_national_museum"]),
])
def test_two_kinds_take_turns(service: SyriaChatService, question: str, kinds: List[str]) -> None:
    assert set(kinds) <= set(_slugs(_ask(service, question)))


def test_one_of_two_kinds_is_unknown(service: SyriaChatService) -> None:
    reply = _ask(service, "قلاع ومتاحف الحسكة")["reply"]
    assert "لا أعرف قلاعاً في الحسكة. وهذا ما أعرفه:" in reply and "متحف" in reply


@pytest.mark.parametrize("question", ["رحلة 5 أيام على القلاع", "Aleppo to Damascus via castles and rivers, 6 days"])
def test_a_tour_of_several_days_is_still_a_tour(service: SyriaChatService, question: str) -> None:
    assert _slugs(_ask(service, question))[0].startswith("itn_")


@pytest.mark.parametrize("question", ["كيف انحرقت أسواق حلب القديمة؟", "أسواق حلب القديمة", "souks of old Aleppo"])
def test_the_markets_of_the_old_city_begin_with_the_covered_ones(service: SyriaChatService, question: str) -> None:
    """And say nothing of a distance from the market itself."""
    result = _ask(service, question)
    assert _slugs(result)[0] == "al_madina_covered_souqs_aleppo" and "كم من سوق" not in result["reply"]


def test_a_quarter_called_palaces_is_a_quarter(service: SyriaChatService) -> None:
    assert "القصور" in _ask(service, "وين القصور بإدلب؟")["sources"][0]["name_ar"]


def test_what_happened_to_the_churches_is_still_told(service: SyriaChatService) -> None:
    assert "2023" in _ask(service, "شو صار بكنائس حلب؟")["reply"]
