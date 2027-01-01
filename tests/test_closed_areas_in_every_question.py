"""A question that names a place in As-Suwayda or Quneitra is never answered without the warning, whatever it asks and whatever is found.

The names come from the offline pack, so a new village there is tested as soon as it is added.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.retrieval.closed_areas import closed_areas_called
from core.safety.areas import is_reference_only
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

ENGLISH = (
    "{}", "what to see in {}", "hotels in {}", "restaurants in {}", "how do I get to {}", "from Damascus to {}", "where is {}", "tell me about {}",
    "weather in {}", "two days in {}", "is {} safe?", "bus to {}", "I want to visit {}", "hiking near {}",
)
ARABIC = (
    "{}", "شو في ب{}", "فندق ب{}", "مطعم ب{}", "كيف بروح ع {}", "من الشام ل{}", "وين {}", "احكيلي عن {}", "الطقس ب{}", "يومين ب{}", "{} أمان؟",
    "باص على {}", "بدي زور {}", "مشوار ب{}",
)
_BRACKETS_RE = re.compile(r"\s*\(.*?\)")


@pytest.fixture(scope="module")
def ask():
    service = SyriaChatService(enable_llm=False)
    return lambda question, city=None: service.reply(question, dialect="en" if question.isascii() else "damascene", context_governorate=city)


@pytest.fixture(scope="module")
def conn():
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as connection:
        connection.row_factory = sqlite3.Row
        yield connection


def _villages():
    """The towns and villages of the dictionary that are in no other governorate, and some recorded sights."""
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as connection:
        rows = connection.execute(
            "SELECT governorate_id, canonical_ar, canonical_en FROM syrian_lexicon WHERE target_table = 'places' AND category IN ('neighborhood_nickname', 'stt_orthographic');"
        ).fetchall()
    elsewhere = {name for home, *names in rows if not is_reference_only(home) for name in names}
    names = {(home, name) for home, arabic, english in rows if is_reference_only(home) for name in (arabic, english.split(",")[0]) if not {arabic, name} & elsewhere}
    # "Al-Nahda" can be a street anywhere, and the other names of Shahba and Qanawat are those of Aleppo and a quarter of Damascus
    towns = {(home, _BRACKETS_RE.sub("", name)) for home, name in names if not name.startswith(("حي ", "Al-", "Shahba", "Qanawat", "Ain"))}
    return sorted({*towns, ("quneitra", "Nimrod Fortress"), ("quneitra", "قلعة نمرود"), ("quneitra", "سد رويحينة"), ("as_suwayda", "Canatha"), ("as_suwayda", "القريا")})


VILLAGES = _villages()


def test_the_villages_come_from_the_pack():
    names = {name for _, name in VILLAGES}
    assert {"أم باطنة", "Umm Batna", "حضر", "Hadar", "مسحرة", "جبا", "صلخد", "خان أرنبة"} <= names
    assert len(names) >= 20


@pytest.mark.parametrize(("home", "name"), VILLAGES, ids=[name for _, name in VILLAGES])
def test_every_kind_of_question_about_a_village_there_has_the_warning(ask, home, name):
    area = GOVERNORATE_NAMES[home][name.isascii()]
    without = [q for q in (t.format(name) for t in (ENGLISH if name.isascii() else ARABIC)) if f"⛔ **{area}:**" not in ask(q)["reply"]]
    assert without == []


@pytest.mark.parametrize("question", ["فندق بحي القبو", "مطعم بحي النهضة", "حي الاستقلال", "حي الفرسان أمان؟"])
def test_a_quarter_of_the_city_of_suwayda(ask, question):
    assert "⛔ **السويداء:**" in ask(question)["reply"]


@pytest.mark.parametrize("question", ["hotels in Shahba", "is Shahba safe?", "bus to Shahba", "hiking near Shahba", "hotels in Qanawat", "restaurants in Qanawat", "الشهباء أمان؟"])
def test_a_name_that_is_also_there_is_never_taken_silently_for_the_other_place(ask, question):
    reply = ask(question)["reply"]
    assert "⛔" in reply or "The same or a similar name also exists in: As-Suwayda" in reply or "يوجد الاسم نفسه أو اسم مشابه أيضاً في: السويداء" in reply


@pytest.mark.parametrize("question", [
    "هل المطار آمن؟", "ساحة الشهداء بدمشق", "Al-Nahda street in Aleppo", "حي النهضة بحلب", "حضر حالك للسفر", "hotels in Hader Hama", "is Aleppo safe?",
    "شو في بالشام", "restaurants in Damascus", "كنيسة الروم الأرثوذكس بحمص", "خان عثماني بحلب",
])
def test_no_warning_for_other_places_and_ordinary_words(ask, question):
    assert "⛔" not in ask(question)["reply"]


@pytest.mark.parametrize(("question", "town", "area", "fact"), [
    ("is Manbij safe?", "in Manbij today", "**Aleppo:**", "security incidents"),
    ("is Jaramana safe?", "in Jaramana today", "**Rif Dimashq:**", "security incidents"),
    ("is Umm Batna safe?", "in Umm Batna today", "**Quneitra:**", "security incidents"),
    ("هل منبج آمنة؟", "في منبج", "**حلب:**", "حادث"),
    ("حضر أمان؟", "في حضر", "**القنيطرة:**", "حوادث"),
])
def test_is_a_town_safe_tells_what_is_known_about_its_governorate(ask, question, town, area, fact):
    reply = ask(question)["reply"]
    assert town in reply and area in reply and fact in reply


def test_the_city_of_the_conversation_does_not_stand_for_the_town(ask):
    reply = ask("is Umm Batna safe?", "damascus")["reply"]
    assert "⛔ **Quneitra:**" in reply and "• **Quneitra:**" in reply and "• **Damascus:**" not in reply


@pytest.mark.parametrize("question", ["هل المطار آمن؟", "is the market safe?", "is Al-Qusour safe?", "هل البلد آمنة؟", "هل المحطة آمنة؟", "هل الجامعة آمنة؟", "هل الكورنيش آمن؟", "هل القلعة آمنة؟"])
def test_a_word_or_name_that_can_be_anywhere_is_given_no_governorate(ask, question):
    reply = ask(question)["reply"]
    assert not any(f"• **{name}:**" in reply for names in GOVERNORATE_NAMES.values() for name in names)


@pytest.mark.parametrize("question", ["Umm Batna", "can I go to Umm Batna?", "I want to visit Umm Batna", "مشوار بأم باطنة", "hiking near Hadar"])
def test_places_elsewhere_are_no_answer_about_a_village_there(ask, question):
    assert not ask(question)["sources"]


def test_hadar_is_no_typing_mistake_for_hader(ask):
    assert "Hama" not in ask("what to see in Hadar?")["reply"]
    assert "Hama" in ask("restaurants in Hader")["reply"]


@pytest.mark.parametrize("question", ["my friend was shot in Umm Batna", "my wife is bleeding, we are in Hadar", "انفجر لغم فينا بأم باطنة"])
def test_an_emergency_there_begins_with_the_numbers(ask, question):
    first = ask(question)["reply"].split("\n")[0]
    assert "110" in first or "112" in first


def test_names_are_taken_from_the_question(conn):
    assert closed_areas_called(conn, "hotels in Umm Batna") == ({"quneitra": ("umm", "batna")}, set())
    assert set(closed_areas_called(conn, "من الشام لقلعة نمرود").named) == {"quneitra"}
    assert closed_areas_called(conn, "حي النهضة بحلب") == ({}, {"as_suwayda"})
    assert closed_areas_called(conn, "شو في بحلب") == ({}, set())
    assert closed_areas_called(conn, "a hike near Shahba") == ({}, {"as_suwayda"})
    assert closed_areas_called(conn, "I am beaten in Homs") == ({}, set())


@pytest.mark.parametrize(("question", "area"), [
    ("هل بلدة حضر آمنة للعائلات؟", "القنيطرة"), ("هل قرية جبا آمنة؟", "القنيطرة"), ("كم كيلو بين الشام وحضر؟", "القنيطرة"), ("فندق بحضر", "القنيطرة"), ("7adar aman?", "Quneitra"),
    ("is Um Batna safe?", "Quneitra"), ("can I visit Umm Batneh?", "Quneitra"), ("هل عتيل آمنة؟", "السويداء"), ("مطعم بالمشنف", "السويداء"), ("hotels in Atil", "As-Suwayda"),
])
def test_other_spellings_and_villages_known_only_from_a_sight(ask, question, area):
    assert f"⛔ **{area}:**" in ask(question)["reply"]


@pytest.mark.parametrize("question", [
    "جامعة البعث بحمص", "هل جامعة البعث آمنة؟", "تخييم على بحيرة البعث", "وين بحضر فيلم؟", "كيف بحضر للرحلة؟", "شو بحضر معي للسفر؟", "بحضر عرس بحلب", "Qanawat Damascus",
    "things to do in Qanawat Damascus", "فندق بحي المرجة قرب ساحة الشهداء", "بأي حي شارع النهضة؟",
])
def test_a_university_a_verb_and_a_quarter_of_damascus_are_no_village_there(ask, question):
    assert "⛔" not in ask(question)["reply"]


@pytest.mark.parametrize("question", ["هل الغوطة آمنة؟", "هل الحمرا آمنة؟"])
def test_a_quarter_of_homs_does_not_stand_for_the_better_known_place(ask, question):
    assert "**حمص:**" not in ask(question)["reply"]


@pytest.mark.parametrize("question", ["هل حي مشروع دمر آمنة؟", "هل مشروع دمر آمن؟"])
def test_the_quarter_whose_name_also_means_destroyed_has_its_facts(ask, question):
    reply = ask(question)["reply"]
    assert "• **دمشق:**" in reply and "آخر تحقّق" in reply


@pytest.mark.parametrize("question", ["تهت بأم باطنة", "I am lost in Umm Batna", "وين أقرب مشفى بأم باطنة؟"])
def test_who_may_be_in_trouble_there_reads_the_numbers_before_the_warning(ask, question):
    reply = ask(question)["reply"]
    assert "110" in reply and reply.index("110") < reply.index("⛔")
