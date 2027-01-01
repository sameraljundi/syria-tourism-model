"""A place that is not on record is not answered with one that only has a part of its name.

"What to see in Deir Hafir?" got a stadium in Deir ez-Zor, "what to see in Al-Kiswah?" one in Al-Hasakah because of the article "al",
and "what to see in Qatana?", a town near Damascus, the ancient city of Qatna in Homs.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from contextlib import closing
from typing import Any, Dict, FrozenSet, List, Tuple

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.retrieval.lexicon import split_words, unjoined_forms
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

NUMBERS = ("Ambulance 110", "الإسعاف 110")
# «القصور» are also palaces, «طريق حلب» is also the road to Aleppo, and the quarter Al-Hader in Hama is written like Hader in Quneitra
MEANS_MORE_THAN_ONE_PLACE = {"القصور", "حي القصور", "طريق حلب", "Hadar"}


def _places_of_the_dictionary() -> Dict[str, List[Tuple[str, str]]]:
    """Each quarter and town that the dictionary of the app knows, by governorate."""
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        rows = conn.execute(
            "SELECT DISTINCT governorate_id, canonical_ar, canonical_en FROM syrian_lexicon "
            "WHERE target_table = 'places' AND category = 'neighborhood_nickname' AND intent_hint = 'place_discovery';"
        ).fetchall()
    found: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
    for governorate, name_ar, name_en in rows:
        if governorate in GOVERNORATE_NAMES:
            questions = [(f"شو في ب{name_ar}؟", name_ar), (f"What to see in {name_en}?", name_en)]
            found[governorate] += [(question, name) for question, name in questions if name not in MEANS_MORE_THAN_ONE_PLACE]
    return found


DICTIONARY = _places_of_the_dictionary()


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str) -> Dict[str, Any]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene")


def _words(name: str) -> FrozenSet[str]:
    return frozenset(form.removeprefix("ال") for word in split_words(name) for form in unjoined_forms(word))


def _has_the_name(source: Dict[str, Any], name: str) -> bool:
    of_the_record = _words(f"{source['name_ar']} {source['name_en']}")
    return all(any(w.startswith(form) for form in _words(word) for w in of_the_record) for word in split_words(name) if word not in ("al", "el", "حي", "شارع"))


@pytest.mark.parametrize("governorate", sorted(DICTIONARY))
def test_a_place_of_the_dictionary_gets_no_place_of_another_governorate(service: SyriaChatService, governorate: str) -> None:
    here_ar, here = GOVERNORATE_NAMES[governorate]
    wrong = {}
    for question, name in DICTIONARY[governorate]:
        out = _ask(service, question)
        names_both = f"أيضاً في: {here_ar}" in out["reply"]  # السبيل is a quarter of Aleppo and one of Daraa
        if others := [s["name_en"] for s in out["sources"][:1] if s["governorate"] != here and not _has_the_name(s, name) and not names_both]:
            wrong[question] = others
    assert DICTIONARY[governorate] and wrong == {}


@pytest.mark.parametrize("question", [
    "what to see in Al-Kiswah", "where is Al-Dumayr", "what to see in Deir Hafir", "where is Deir Hafir", "tell me about Maarrat Misrin", "what to see in Maarrat Misrin",
    "شو في بالشيخ بدر", "شو في بالشيخ مسكين", "what to see in Jisr al-Rais", "what to see in Al-Hajar al-Aswad", "شو في بالحجر الأسود", "where is Tell al-Shur",
    "tell me about Al-Intihar Rock", "what to do in 7th Project", "وين جسر الحرية", "where is Mezzeh Jabal", "Jubb al-Jarrah",
])
def test_a_place_that_nobody_recorded_is_not_found(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert not out["sources"] and any(n in out["reply"] for n in NUMBERS) and "⛔" not in out["reply"], out["reply"]


@pytest.mark.parametrize("question, governorate, not_it", [
    ("what to see in Al-Bab", "Aleppo", "Bab al-Ahmar"), ("شو في بالباب", "Aleppo", "حمام الباب الأحمر"), ("what to see in Al-Tall", "Rif Dimashq", "Tell Hammam"), ("شو في بالتل", "Rif Dimashq", "قلعة نجم"),
    ("what to see in Al-Baramkeh", "Damascus", "Stadium"), ("what to see in Bab al-Faraj", "Aleppo", "Bab al-Hawa"), ("شو في بعين العرب", "Aleppo", "جبل العرب"),
])
def test_it_says_that_nothing_is_found_before_the_best_known_places(service: SyriaChatService, question: str, governorate: str, not_it: str) -> None:
    out = _ask(service, question)
    assert out["reply"].startswith(("I found no record", "لم أجد سجلاً")) and not_it not in out["reply"]
    assert {s["governorate"] for s in out["sources"]} == {governorate}


@pytest.mark.parametrize("question, place", [
    ("tell me about Tadmur", "Site of Palmyra"), ("what to see in al-Mazzeh", "Mezzeh"), ("what to see in Izraa", "Church of Saint George in Izra"), ("what to see in Madaya", "Bloudan & Zabadani"),
    ("what to see in al-Rastan", "Great Rastan Bridge"), ("شو في بالرستن", "جسر الرستن"), ("what to see in Al-Malikiyah", "Al-Malikiyah (Derik)"), ("شو في بالميادين", "قلعة الرحبة"), ("what to see in Ras al-Ain", "Ras al-Ayn"),
    ("شو في بالقدموس", "القدموس"), ("شو في بالبلدة القديمة بطرطوس", "البلدة القديمة والسوق القديم"), ("شو في بالشاطئ الأزرق", "اللاذقية والشاطئ الأزرق"), ("what to see in Saladin Castle", "Qal'at Salah El-Din"),
    ("what to see in Aziziyeh Aleppo", "Al-Aziziyah"), ("what to see in rose distillation", "Distillation"), ("شو في بتقطير الورد", "تقطير"), ("شو في بالقلعة", "القلعة"), ("شو في بالعزيزية بحلب", "العزيزية"),
    ("وين كراج الباب", "كراج الباب"), ("what to see in Damascus", "Umayyad Mosque"), ("شو في باللاذقية", "أوغاريت"), ("وين نروح بحمص اليوم", "جامع خالد بن الوليد"), ("what to see in Old Bosra", "Bosra"),
])
def test_a_place_on_record_stays(service: SyriaChatService, question: str, place: str) -> None:
    reply = _ask(service, question)["reply"]
    assert place in reply and not reply.startswith(("I found no record", "لم أجد سجلاً")), reply


def test_qatana_near_damascus_is_not_qatna_in_homs(service: SyriaChatService) -> None:
    town = _ask(service, "What to see in Qatana?")
    assert {s["governorate"] for s in town["sources"]} == {"Rif Dimashq"} and "Qatna" not in town["reply"]
    assert _ask(service, "What to see in Qatna?")["sources"][0]["governorate"] == "Homs"


@pytest.mark.parametrize("question", ["شو في بقطنا؟", "وين قطنا؟", "قطنا"])
def test_arabic_writes_both_alike_so_the_answer_names_both(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert out["sources"][0]["governorate"] == "Homs" and "يوجد الاسم نفسه أو اسم مشابه أيضاً في: ريف دمشق" in out["reply"]


@pytest.mark.parametrize("question", ["what to see in Deir ezzor", "what to see in Deir izzor", "what to see in Deir Essor", "what to see in deir al zour", "what to see in Deir ez-Zor", "شو في بدير الزور"])
def test_every_spelling_of_deir_ez_zor_finds_the_city(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert {s["governorate"] for s in out["sources"]} == {"Deir ez-Zor"} and "I found no record" not in out["reply"]


@pytest.mark.parametrize("question, place", [
    ("what to see in Tal Shihab", "Tell Shihab & Zayzoun Waterfalls"), ("what to see in Tel Brak", "Tell Brak"), ("what to see in Ayn Dara", "Temple of Ain Dara"), ("بأي محافظة ساحة برج صافيتا", "برج صافيتا"),
    ("وين سد الفرات", "بحيرة الفرات"), ("شو في نشاطات بكسب يوم الجمعة", "مصيف كسب"), ("وين الطبقة التانية", "الطبقة"), ("شو في جنب الحدود التركية", "معبر باب الهوى"),
])
def test_other_spellings_and_other_words_beside_the_name_keep_the_record(service: SyriaChatService, question: str, place: str) -> None:
    reply = _ask(service, question)["reply"]
    assert place in reply and not reply.startswith(("I found no record", "لم أجد سجلاً")), reply


@pytest.mark.parametrize("message", ["I am in Al-Sukhnah", "alone in Al-Sukhnah", "what can I do now in Al-Sukhnah", "وين نروح باعزاز نحنا عالقين", "وين روح بمنبج اذا مريض", "وين ابني بمنبج", "وين اهلي بالحديقة بحمص", "I am in Al-Kiswah"])
def test_the_emergency_numbers_stay(service: SyriaChatService, message: str) -> None:
    assert any(n in _ask(service, message)["reply"] for n in NUMBERS)


@pytest.mark.parametrize("question", ["what to see in Jabal al-Arab", "شو في بجبل العرب", "شو في بحي الثورة بالسويداء", "what to see in Al-Nahda, Suwayda", "what to see in Umm Batna", "شو في بمدينة البعث",
                                      "what to see in Suwayda and Jaramana", "شو في بالسويداء وجرمانا", "what to see in Quneitra and Qatana", "شو في بالقنيطرة وقطنا", "شو في بصحنايا والسويداء", "what to see in Dahr al-Jabal", "شو في بطريق ظهر الجبل"])
def test_the_warning_about_as_suwayda_and_quneitra_stays(service: SyriaChatService, question: str) -> None:
    assert "⛔" in _ask(service, question)["reply"]
