"""The number of the police, and what lies around a city.

"رقم الشرطة" said "not found": the word was known only without the article. "What is near Homs?" showed a hotel, because the
search looked for the words "near" and "Homs" and not for the distance. The cities are all those on record.
"""

from __future__ import annotations

import re
from math import cos, hypot, radians
from typing import Dict, List

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.safety import is_reference_only
from web.chat_service import SyriaChatService

CITIES = [g for g in GOVERNORATE_NAMES if g != "rif_dimashq" and not is_reference_only(g)]


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str) -> Dict[str, object]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene")


def _items(reply: str) -> List[str]:
    return [line[2:] for line in reply.splitlines() if line.startswith("• ")]


@pytest.mark.parametrize("question, number", [
    *((q, "112") for q in (
        "رقم الشرطة", "شو رقم الشرطة؟", "رقم الشرطة بحلب", "وين الشرطة؟", "وين أقرب مخفر؟", "وين أقرب مركز شرطة؟", "مخفر باب توما", "ra2em el shorta law sama7t", "كيف بتصل بالشرطة؟", "بدي الشرطة",
        "لازم احكي مع الشرطة", "رقم الأمن العام", "وين مركز الأمن؟", "شو رقم النجدة", "رقم شرطة السياحة", "police number", "where is the nearest police station?", "tourist police number",
    )),
    *((q, "113") for q in ("رقم الإطفاء", "شو رقم الدفاع المدني؟", "رقم فوج الإطفاء", "civil defense number", "civil defence phone number", "fire department number")),
    *((q, "115") for q in ("رقم المرور", "رقم شرطة المرور", "traffic police number")),
    ("رقم التموين", "119"), ("رقم حماية المستهلك", "119"), ("رقم وزارة السياحة", "011137"), ("ministry of tourism phone number", "011137"),
])
def test_the_first_record_has_the_number(service: SyriaChatService, question: str, number: str) -> None:
    items = _items(_ask(service, question)["reply"])
    assert items and number in items[0], items


@pytest.mark.parametrize("message", [
    "الشرطة أخدت جوازي", "ابني عند الشرطة", "الشرطة وقفتني عالحاجز", "أخي عند الأمن العام", "الأمن العام أخد أخي", "الشرطة عم تضرب رفيقي", "وين قسم الشرطة، سرقوني", "حدا من الشرطة ضربني",
    "قدام المخفر في قتلى", "the civil defence did not come", "نحن محاصرين بالمخفر", "في حدا بالمخفر", "حدا من الشرطة", "الشرطة مع حدا",
    "cops have me", "cops are looking for me", "general security is looking for me", "general security have me", "how is general security in Homs?", "is the general security good in Syria",
])
def test_what_happened_is_no_question_for_a_number(service: SyriaChatService, message: str) -> None:
    """Every number, as before, and not only that of the police. Somebody whom the police look for is not told to call them."""
    reply = _ask(service, message)["reply"]
    assert all(number in reply for number in ("110", "112")), reply
    assert not any("112" in item for item in _items(reply)), reply


@pytest.mark.parametrize("message", ["الشرطة", "بدي الشرطة", "وين الشرطة؟", "call the police", "where is the police?", "وين الإطفاء؟", "الدفاع المدني"])
def test_all_numbers_stay_when_nobody_asked_for_a_number(service: SyriaChatService, message: str) -> None:
    """ "The police!" can come from somebody who needs an ambulance too."""
    reply = _ask(service, message)["reply"]
    assert all(number in reply for number in ("110", "112", "113")), reply


@pytest.mark.parametrize("question", ["رقم الشرطة", "police number", "ministry of tourism", "وزارة السياحة"])
def test_a_question_for_a_number_gets_only_that(service: SyriaChatService, question: str) -> None:
    assert "110" not in _ask(service, question)["reply"]


@pytest.mark.parametrize("question", ["رقم الهلال الأحمر", "Red Crescent number", "رقم الخوذ البيضاء", "رقم مطار دمشق", "Damascus airport phone number"])
def test_says_that_it_has_no_such_record(service: SyriaChatService, question: str) -> None:
    reply = _ask(service, question)["reply"]
    assert re.search("لا أملك سجلاً|I have no records of", reply) and not _items(reply) and "110" in reply


@pytest.mark.parametrize("question", ["متحف الشرطة", "شارع الشرطة"])
def test_a_place_with_such_a_word_is_no_office(service: SyriaChatService, question: str) -> None:
    assert not _items(_ask(service, question)["reply"])


ABOUT_EN = ("what is near {}?", "places to see near {}", "what's around {}?", "day trips from {}", "where can I go outside {}?")
ABOUT_AR = ("شو في قريب من {}؟", "شو في حوالين {}؟", "أماكن قريبة من {}", "شو في جنب {}؟", "مشاوير قريبة من {}", "وين فيني روح حوالي {}؟")


@pytest.mark.parametrize("city", CITIES)
def test_lists_what_lies_around_each_city(service: SyriaChatService, city: str) -> None:
    """Two to four places, each in another town, 5 to 60 km from the city and with the distance."""
    arabic, english = GOVERNORATE_NAMES[city]
    lists = []
    for question in [*(q.format(english) for q in ABOUT_EN), *(q.format(arabic) for q in ABOUT_AR)]:
        reply = _ask(service, question)["reply"]
        items = _items(reply)
        far = [re.search(rf"about (\d+) km from {english} city|نحو (\d+) كم من مدينة {arabic}", item) for item in items]
        assert 2 <= len(items) <= 4 and all(far), (question, items)
        assert all(5 <= int(f[1] or f[2]) <= 60 for f in far if f), (question, items)
        assert not re.search("Hotel|فندق", reply), question
        lists.append([f[1] or f[2] for f in far if f])
    assert all(found == lists[0] for found in lists), lists


@pytest.mark.parametrize("question, first", [
    ("what is near Homs?", "Krak des Chevaliers"), ("what is near Hama?", "Apamea"), ("شو في حوالين دمشق؟", "بلودان"), ("شو في جنب حلب؟", "قلعة سمعان"), ("شو في قريب من درعا؟", "بصرى الشام"),
])
def test_the_best_known_comes_first(service: SyriaChatService, question: str, first: str) -> None:
    assert _items(_ask(service, question)["reply"])[0].startswith(first)


def test_dangers_are_named(service: SyriaChatService) -> None:
    """The rankings say nothing of them, the walks at the same place do."""
    aleppo, damascus = (_ask(service, q)["reply"] for q in ("what is near Aleppo?", "what is near Damascus?"))
    assert "UXO" in _items(aleppo)[0] and "Unexploded ordnance" in aleppo
    assert "Border-proximity zone" in next(item for item in _items(damascus) if item.startswith("Bloudan"))


@pytest.mark.parametrize("city, place, danger", [
    ("Daraa", "Old Bosra", "Border area"), ("Deir ez-Zor", "Al-Rahba Castle", "remnants of war"), ("Deir ez-Zor", "Al-Mayadin Regional River Market", "remnants of war"),
    ("Deir ez-Zor", "Zalabiye", "remnants of war"), ("Deir ez-Zor", "Halabiye", "remnants of war"), ("Idlib", "Ebla", "remnants of war"),
])
def test_the_danger_of_a_site_counts_beside_it_too(service: SyriaChatService, city: str, place: str, danger: str) -> None:
    """Zalabiye lies opposite Halabiye, and only the record of Halabiye tells of war remnants."""
    item = next(i for i in _items(_ask(service, f"what is near {city}?")["reply"]) if i.startswith(place))
    assert re.search(f"⚠️ [^⚠]*{danger}", item, re.I), item


def test_nobody_is_sent_to_the_west_of_daraa(service: SyriaChatService) -> None:
    """Most of the incidents on record were there."""
    assert not re.search("تل شهاب|المزيريب|زيزون|تسيل", _ask(service, "شو في حوالين درعا؟")["reply"])


@pytest.mark.parametrize("question", ["places near Quneitra", "شو في حول السويداء", "what is near As-Suwayda?"])
def test_nobody_is_sent_around_places_to_stay_away_from(service: SyriaChatService, question: str) -> None:
    assert _ask(service, question)["reply"].startswith("⛔")


@pytest.mark.parametrize("message", ["near Homs", "around Hama", "قرب حمص", "we are lost near Homs", "I am near Homs", "نحن قراب من حمص", "help near Homs", "ضعنا قريب من حلب", "car broke down near Hama", "نحن برا حلب"])
def test_numbers_stay_for_somebody_who_may_say_where_they_are(service: SyriaChatService, message: str) -> None:
    assert "110" in _ask(service, message)["reply"]


@pytest.mark.parametrize("message", ["near Homs", "around Hama", "outside Homs", "قرب حمص", "برا حلب", "وين نروح برا الشام", "where should we go outside Homs", "i want to go outside Homs"])
def test_numbers_come_first_for_somebody_who_may_be_there_or_have_to_leave(service: SyriaChatService, message: str) -> None:
    assert "110" in _ask(service, message)["reply"].splitlines()[0]


@pytest.mark.parametrize("message", ["كيف نوصل خارج حمص", "كيف اوصل برا حلب", "how do we get outside Homs"])
def test_numbers_stay_for_somebody_who_asks_for_the_way_out(service: SyriaChatService, message: str) -> None:
    assert "110" in _ask(service, message)["reply"]


@pytest.mark.parametrize("question", ["أماكن سياحية بالقرب من حماة", "excursions near Homs", "what is near Homs?", "شو في برا حلب؟", "day trips from Damascus", "معالم حول دمشق", "رحلات يومية من الشام", "tell me about Al-Jabbul Salt Lake", "tell me about Al-Masarra Park", "what to see in Deir Zor"])
def test_a_plain_question_does_not_begin_with_the_numbers(service: SyriaChatService, question: str) -> None:
    assert "110" not in _ask(service, question)["reply"].splitlines()[0]


@pytest.mark.parametrize("question, said", [
    ("where can I swim near Latakia?", "Rip currents"), ("وين فيني اسبح قريب من اللاذقية", "وادي قنديل"), ("where can I go hiking near Damascus?", "Trail"), ("تخييم حوالين اللاذقية", "مخيم"),
    ("وين في دير قريب من اللاذقية؟", "لا أعرف أديرة"), ("sunset near Latakia", "Corniche"), ("خبرني حول دمشق", "سوق الحميدية"), ("خبرني حول حلب", "قلعة حلب"), ("كل شي حول دمشق", "سوق الحميدية"),
])
def test_a_wish_near_a_city_is_answered(service: SyriaChatService, question: str, said: str) -> None:
    """Whoever wants to swim gets beaches and their currents, and "حول" can also mean "about"."""
    reply = _ask(service, question)["reply"]
    assert said in reply and not re.search("about \\d+ km from .* city \\(UNESCO|أوغاريت", reply), reply


@pytest.mark.parametrize("question", ["places in Homs nearby", "شو في قريب بحمص؟", "castles near Homs", "what is near Palmyra?", "trip from Damascus to Homs", "hotel near Homs", "2 days near Damascus", "رحلات من حلب", "what is the weather like around Damascus?", "الطقس حوالين دمشق", "قديش سعر رحلة يوم من دمشق", "how far is it from around Homs?", "day trip from Hama to Apamea", "رحلة يوم من حماة لأفاميا"])
def test_other_questions_are_read_as_before(service: SyriaChatService, question: str) -> None:
    from core.ingress import process_ingress
    from core.nlu import parse_query_frame
    from core.retrieval.around_a_city import asks_what_is_around
    from search_geo.query_engine import SyriaOfflineSearchDB

    turn = process_ingress(question)
    with SyriaOfflineSearchDB() as db:
        assert not asks_what_is_around(db._conn, turn.clean_text, parse_query_frame(turn).governorate_ids)


def test_two_records_of_one_place_agree_where_it_is() -> None:
    """Ruweiha had the position of Saint Simeon, 67 km away, so the answer said that it is 49 km from Idlib."""
    from search_geo.query_engine import SyriaOfflineSearchDB

    with SyriaOfflineSearchDB() as db:
        rows = db._conn.execute("SELECT governorate_id, name_en, slug, lat, lon FROM places WHERE lat IS NOT NULL AND lon IS NOT NULL ORDER BY slug;").fetchall()
    places: Dict[tuple, List[tuple]] = {}
    for governorate, name, slug, lat, lon in rows:
        places.setdefault((governorate, re.sub(r"\(.*?\)|[^a-z]", "", name.lower())), []).append((slug, lat, lon))
    far = [
        (a[0], b[0]) for same in places.values() for a in same for b in same
        if a < b and 111 * hypot(a[1] - b[1], (a[2] - b[2]) * cos(radians(a[1]))) > 10
    ]
    assert not far
