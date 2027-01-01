"""Hotels and restaurants in a town whose position no record has.

"Hotels in Al-Rastan" got hotels in Damascus, and «فندق بالرستن» was taken for the name of a hotel, although the dictionary of the
app knows that Al-Rastan is in Homs.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from contextlib import closing
from typing import Any, Dict, List, Tuple

import pytest

from core.governorates import GOVERNORATE_NAMES
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

KINDS_OF_ENTRIES = ("neighborhood_nickname", "stt_orthographic", "arabizi")


def _places_in_one_governorate() -> Dict[str, List[Tuple[str, str]]]:
    """The towns, quarters and sights of the dictionary by governorate, without the names that stand for several."""
    marks = ",".join("?" * len(KINDS_OF_ENTRIES))
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        rows = conn.execute(
            f"SELECT DISTINCT governorate_id, canonical_ar, canonical_en FROM syrian_lexicon WHERE target_table = 'places' AND category IN ({marks});", KINDS_OF_ENTRIES,
        ).fetchall()
    governorates = defaultdict(set)
    for governorate, name_ar, name_en in rows:
        governorates[name_ar].add(governorate)
        governorates[name_en.split(",")[0]].add(governorate)
    found: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
    for governorate, name_ar, name_en in rows:
        if governorate in GOVERNORATE_NAMES and len(governorates[name_ar]) == len(governorates[name_en.split(",")[0]]) == 1:
            found[governorate].append((name_ar, name_en.split(",")[0]))
    return found


DICTIONARY = _places_in_one_governorate()


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str) -> Dict[str, Any]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene")


@pytest.mark.parametrize("question, governorate", [
    ("hotels in Al-Rastan", "Homs"), ("فندق بالرستن", "Homs"), ("hotels in Al-Jubayla", "Deir ez-Zor"), ("فندق بالجبيلة", "Deir ez-Zor"), ("restaurants in Izraa", "Daraa"), ("مطعم بازرع", "Daraa"),
    ("hotels in Qudsaya", "Rif Dimashq"), ("مطعم بقدسيا", "Rif Dimashq"), ("where to eat in Nawa", "Daraa"), ("وين باكل بنوى", "Daraa"), ("hotels in Qatana", "Rif Dimashq"), ("hotels in Shahba al-Jadida", "Aleppo"), ("hotels in Talbiseh", "Homs"), ("بدي فندق بنوى", "Daraa"),
])
def test_the_places_of_its_governorate_are_shown(service: SyriaChatService, question: str, governorate: str) -> None:
    out = _ask(service, question)
    here_ar, here = next(names for names in GOVERNORATE_NAMES.values() if names[1] == governorate)
    assert {s["governorate"] for s in out["sources"]} == {governorate}
    assert "I do not know how far these are from" in out["reply"] and f"in the governorate of {here}:" in out["reply"] or "لا أعرف كم تبعد هذه الأماكن عن" in out["reply"] and f"في محافظة {here_ar}:" in out["reply"]


@pytest.mark.parametrize("governorate", sorted(DICTIONARY))
def test_no_place_of_the_dictionary_gets_a_far_governorate(service: SyriaChatService, governorate: str) -> None:
    """An answer from another governorate has to say how far it is, as for Salkhad and the hotel in Bosra, or that the place is not understood."""
    here = GOVERNORATE_NAMES[governorate][1]
    wrong = {}
    for name_ar, name_en in DICTIONARY[governorate]:
        for question in (f"hotels in {name_en}", f"فندق ب{name_ar}", f"restaurants in {name_en}", f"مطعم ب{name_ar}"):
            out = _ask(service, question)
            says_so = any(words in out["reply"] for words in ("straight", "بخط مستقيم", "could not tell where", "لم أعرف من سؤالك أين"))
            if others := [s["name_en"] for s in out["sources"][:1] if s["governorate"] != here and not says_so]:
                wrong[question] = others
    assert DICTIONARY[governorate] and wrong == {}


@pytest.mark.parametrize("question, place", [
    ("hotels in Palmyra", "less than 1 km from"), ("فندق بكسب", "كسب"), ("hotels in Maaloula", "Maaloula"), ("restaurants in Bab Touma", "In or near Bab Touma"), ("مطعم بالميدان", "الميدان"), ("hotels in Aziziyeh", "Al-Azizieh"),
    ("فندق بشهبا", "⛔"), ("فندق بصلخد", "⛔"), ("hotels in Aleppo", "Aleppo Palace Hotel"), ("restaurants in Homs", "Homs dining zones"), ("فندق بحلب جنب القلعة", "قلعة حلب"),
    ("restaurants in Al-Hamidiya", "Al-Hamidiyah Souq"), ("رايح على الرستن وبدي فندق بحمص", "فندق حمص الكبير"), ("hotels in Al-Rastan or Homs", "Homs Grand Hotel"), ("hotel in Ghouta", "Bloudan"), ("hotels in 7oms", "Homs Grand Hotel"),
])
def test_what_was_found_before_is_still_found(service: SyriaChatService, question: str, place: str) -> None:
    reply = _ask(service, question)["reply"]
    assert place in reply and "I do not know how far" not in reply and "لا أعرف كم تبعد" not in reply, reply


@pytest.mark.parametrize("question", ["hotels in Al-Qusur", "فندق بالقصور", "restaurants in Al-Qusur", "مطعم بالقصور", "فندق بالغوطة"])
def test_no_governorate_is_picked_for_a_name_of_several_quarters(service: SyriaChatService, question: str) -> None:
    """Hama, Idlib, Deir ez-Zor and Tartus have a quarter called Al-Qusur, and Ghouta is a quarter of Homs and the country around Damascus."""
    reply = _ask(service, question)["reply"]
    assert "in the governorate of" not in reply and "في محافظة" not in reply, reply


@pytest.mark.parametrize("question", [
    "وصلت عالمطار وبدي فندق", "مطعم جنب المطار", "وين باكل جنب الجامعة", "فندق جنب جامعة الفرات", "مطعم جنب القلعة", "فندق للعمال", "مطعم للموظفين", "فندق للبدو", "فندق السياحي", "فندق بجبل الأربعين", "فندق بالضاحية",
    "فندق الفرسان", "مطعم الفرسان", "مطعم الشهداء", "فندق الميريديان", "مطعم القلعة", "مطعم المنصور", "مطعم الجسر", "hotels near the airport", "hotel near the university",
])
def test_everyday_words_and_names_of_businesses_are_no_quarter(service: SyriaChatService, question: str) -> None:
    """The dictionary has quarters called "the airport" in Daraa, "the workers" in Deir ez-Zor and "the knights" in As-Suwayda."""
    reply = _ask(service, question)["reply"]
    assert "لا أعرف كم تبعد" not in reply and "I do not know how far" not in reply and "⛔" not in reply, reply


@pytest.mark.parametrize("question, here, governorate", [
    ("فندق جنب القلعة", "aleppo", "Aleppo"), ("فندق جنب المطار", "damascus", "Damascus"), ("فندق بشارع الجلاء", None, "Hama"), ("مطعم بشارع الجلاء", None, "Hama"), ("فندق جنب ميسلون", None, "Damascus"), ("فندق الجلاء", None, "Hama"),
])
def test_a_place_with_a_position_and_the_city_of_the_chat_come_first(service: SyriaChatService, question: str, here: Any, governorate: str) -> None:
    out = service.reply(question, dialect="damascene", context_governorate=here)
    assert out["sources"][0]["governorate"] == governorate


def test_arabic_writes_qatana_and_qatna_alike_so_the_answer_names_both(service: SyriaChatService) -> None:
    reply = _ask(service, "فندق بقطنا")["reply"]
    assert "حمص" in reply and "يوجد الاسم نفسه أو اسم مشابه أيضاً في: ريف دمشق" in reply


@pytest.mark.parametrize("question, town", [("restaurants in Old Town of Tartus", "Tartus"), ("مطعم بالسوق القديم بطرطوس", "Tartus")])
def test_an_old_market_elsewhere_is_not_near(service: SyriaChatService, question: str, town: str) -> None:
    assert {s["governorate"] for s in _ask(service, question)["sources"]} == {town}


@pytest.mark.parametrize("question", ["وين باكل كباب بسراقب", "where to eat kebab in Al-Rastan"])
def test_places_and_no_dishes_are_called_places(service: SyriaChatService, question: str) -> None:
    sources = _ask(service, question)["sources"]
    assert sources and "dishes" not in {s["source_table"] for s in sources}


def test_a_hotel_asked_by_name_is_not_replaced_by_others(service: SyriaChatService) -> None:
    assert "نجمة البادية" in _ask(service, "فندق نجمة البادية بالرستن")["reply"]


@pytest.mark.parametrize("message", ["I am alone in a hotel in Al-Rastan and someone follows me", "حدا عم يلحقني بالفندق بالرستن", "I am sick in my hotel in Qudsaya", "تسممت بمطعم بقدسيا", "my son is lost in Talbiseh near a restaurant"])
def test_the_emergency_numbers_stay(service: SyriaChatService, message: str) -> None:
    assert "110" in _ask(service, message)["reply"]
