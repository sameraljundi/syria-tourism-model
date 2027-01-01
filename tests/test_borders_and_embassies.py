"""Coming to Syria, leaving it, and finding an embassy.

"وين السفارة الألمانية بدمشق؟" got the complaints office of the Ministry of Tourism, "how to enter Syria from Lebanon" found nothing, and "معبر المصنع" and
"مطار حلب" listed roads to Palmyra and Raqqa.
"""

from __future__ import annotations

from typing import Any, Dict, List

import pytest

from web.chat_service import SyriaChatService

COMPLAINTS_OFFICE = "011137"
NOT_CHECKED = ("لا أعرف أي معبر مفتوح اليوم", "I do not know which crossing is open today")
LEBANON, JORDAN, TURKEY, IRAQ = ["جديدة يابوس", "العريضة", "جوسية", "الدبوسية"], ["نصيب"], ["باب الهوى", "كسب"], ["البوكمال"]
IN_ENGLISH = {"جديدة يابوس": "Jdeidet Yabous", "العريضة": "Arida", "نصيب": "Nasib", "باب الهوى": "Bab al-Hawa", "البوكمال": "Al-Bukamal", "التنف": "Al-Tanf", "جوسية": "Jousieh", "الدبوسية": "Dabousieh", "كسب": "Kassab"}


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str, **context: Any) -> Dict[str, Any]:
    return service.reply(question, dialect="en" if question.isascii() else "damascene", **context)


def _crossings(out: Dict[str, Any]) -> List[str]:
    """The crossings that the answer lists, without the guide with their live status."""
    lines = [line for line in out["reply"].split("\n") if line.startswith("• ") and "syrian.zone/crossings" not in line]
    return [next((ar for ar, en in IN_ENGLISH.items() if ar in line or en in line), line) for line in lines]


@pytest.mark.parametrize("question", [
    "وين السفارة الألمانية بدمشق؟", "German embassy in Damascus", "رقم السفارة الفرنسية", "phone number of the French embassy", "is there a US embassy in Syria?", "consulate in Aleppo", "قنصلية تركيا بحلب", "embassy", "I need my embassy",
    "السفارة الروسية وين", "سفارة بريطانيا", "British embassy", "Syrian embassy in Berlin", "وين سفارتي؟", "embassy of the Netherlands", "they arrested my friend, where is the embassy?", "رفيقي انحبس وين السفارة؟",
])
def test_embassies_have_no_records(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert out["reply"].startswith(("I have no records of embassies", "لا أملك سجلاً للسفارات")), out["reply"]
    assert COMPLAINTS_OFFICE not in out["reply"] and "• " not in out["reply"]
    assert "110" in out["reply"] and "112" in out["reply"], "somebody who looks for an embassy may be in trouble"


@pytest.mark.parametrize("question", ["ضاع جوازي وين السفارة؟", "I lost my passport where is the embassy"])
def test_a_lost_passport_gets_the_steps_for_lost_papers(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert ("lost papers" in out["reply"] or "ضاعت أوراقه" in out["reply"]) and "112" in out["reply"] and COMPLAINTS_OFFICE not in out["reply"], out["reply"]


@pytest.mark.parametrize("question", ["انسرق جوازي بدي السفارة", "في حدا عم يهددني وين السفارة؟"])
def test_danger_comes_before_the_embassy(service: SyriaChatService, question: str) -> None:
    assert _ask(service, question)["crag_verdict"] == "SAFETY_OVERRIDE"


@pytest.mark.parametrize("question, intent", [
    ("hotel near the embassy in Damascus", "stays"), ("مطعم قريب من السفارة الفرنسية", "dining_discovery"), ("police number and embassy", "official_contacts"), ("بحتاج فيزا ولا بروح عالسفارة؟", "visiting_rules"),
])
def test_an_embassy_beside_another_question(service: SyriaChatService, question: str, intent: str) -> None:
    out = _ask(service, question)
    assert out["intent"] == intent and not out["reply"].startswith(("I have no records of embassies", "لا أملك سجلاً للسفارات")), out["reply"]


@pytest.mark.parametrize("question, crossings", [
    ("كيف فوت على سوريا من لبنان؟", LEBANON), ("how to enter Syria from Lebanon", LEBANON), ("Lebanon to Syria by car", LEBANON), ("كيف اطلع من سوريا على لبنان؟", LEBANON), ("هل الحدود مفتوحة مع لبنان؟", LEBANON), ("الحدود السورية اللبنانية", LEBANON), ("كم رسم الدخول من لبنان؟", LEBANON),
    ("كيف بدخل سوريا من الأردن؟", JORDAN), ("is the border with Jordan open?", JORDAN), ("from Damascus to Amman", JORDAN), ("from Syria to Jordan", JORDAN),
    ("Turkish border", TURKEY), ("من تركيا لحلب كيف بروح؟", TURKEY), ("crossing from Iraq to Syria", IRAQ), ("معبر حدودي مع العراق", IRAQ), ("من العراق على دير الزور", IRAQ),
])
def test_the_crossings_to_one_country(service: SyriaChatService, question: str, crossings: List[str]) -> None:
    out = _ask(service, question)
    assert sorted(_crossings(out)) == sorted(crossings), out["reply"]
    assert any(said in out["reply"] for said in NOT_CHECKED) and "https://syrian.zone/crossings" in out["reply"]


@pytest.mark.parametrize("question, crossing", [("معبر المصنع", "جديدة يابوس"), ("معبر نصيب", "نصيب"), ("Bab al-Hawa crossing", "باب الهوى"), ("معبر باب الهوى مفتوح؟", "باب الهوى"), ("معبر البوكمال", "البوكمال"), ("وين معبر كسب", "كسب"), ("معبر جوسية", "جوسية"), ("Jousieh border crossing", "جوسية")])
def test_a_crossing_called_by_name(service: SyriaChatService, question: str, crossing: str) -> None:
    out = _ask(service, question)
    assert _crossings(out) == [crossing] and any(said in out["reply"] for said in NOT_CHECKED), out["reply"]
    assert "هذه المعابر" not in out["reply"] and "These are" not in out["reply"], "one crossing is not a list"


@pytest.mark.parametrize("question", ["معابر سوريا", "border crossings", "which border crossing is open today?", "وين الحدود", "كيف بوصل على سوريا؟", "how to get to Syria", "how to enter Syria", "how to get to Syria from Germany", "كيف بروح على سوريا من دبي؟", "how can I get out of Syria"])
def test_all_crossings_without_a_country(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert sorted(_crossings(out)) == sorted(LEBANON + JORDAN + TURKEY + IRAQ), "al-Tanf is not for travelers"
    assert "دير الزور والرقة" in out["reply"] or "Deir ez-Zor and Raqqa" in out["reply"], "the warnings of every governorate on the list"
    says_no_flights = "flights" in out["reply"] or "الجوية" in out["reply"]
    assert says_no_flights == ("Syria" in question or "على سوريا" in question), "a flight is another way"


@pytest.mark.parametrize("question", [
    "how can I get out of Syria", "كيف اطلع من سوريا؟", "كيف اطلع من سوريا على لبنان هلق", "لازم اطلع على لبنان هلق", "بدي فوت على لبنان هلق", "how to enter Turkey from Syria",
])
def test_who_wants_to_leave_keeps_the_emergency_numbers(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert _crossings(out) and "110" in out["reply"] and "112" in out["reply"], out["reply"]


@pytest.mark.parametrize("question, first", [("من حمص على لبنان", ["جوسية", "الدبوسية"]), ("كم ساعة لبيروت من حمص", ["جوسية", "الدبوسية"]), ("from Homs to Lebanon", ["جوسية", "الدبوسية"]), ("من الشام على لبنان كيف بروح؟", ["جديدة يابوس"]), ("من اللاذقية على تركيا", ["كسب"])])
def test_the_crossing_nearest_to_the_town_comes_first(service: SyriaChatService, question: str, first: List[str]) -> None:
    out = _ask(service, question)
    assert _crossings(out)[: len(first)] == first, out["reply"]


@pytest.mark.parametrize("question", ["معبر التنف", "is al-Tanf crossing open?"])
def test_a_restricted_crossing_says_so(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert _crossings(out) == ["التنف"] and ("مقيّد" in out["reply"] or "restricted" in out["reply"]), out["reply"]


@pytest.mark.parametrize("question", ["from Baghdad to Palmyra", "كيف بروح من بغداد على تدمر؟"])
def test_the_dangers_of_the_destination_are_told(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert "البوكمال" in _crossings(out) and ("remnants of war" in out["reply"] or "مخلفات" in out["reply"]) and ("the citadel and the museum are closed" in out["reply"] or "القلعة والمتحف" in out["reply"]), out["reply"]


@pytest.mark.parametrize("question", ["is the border with Jordan open?", "هل الحدود مفتوحة مع لبنان؟"])
def test_whether_it_is_open_comes_first(service: SyriaChatService, question: str) -> None:
    assert _ask(service, question)["reply"].split("\n")[0].removeprefix("ℹ️ ").startswith(NOT_CHECKED)


@pytest.mark.parametrize("question", ["مطار حلب", "is Aleppo airport open?", "هل مطار دمشق شغال؟", "مطار دمشق", "airport", "flights to Damascus", "flights to Syria", "طيران لدمشق", "رحلات طيران لسوريا", "which airlines fly to Damascus", "كم بيبعد المطار عن دمشق", "flights from Berlin to Damascus", "flights from Damascus to Istanbul", "طيران من دبي لدمشق"])
def test_airports_and_flights_have_no_records(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert out["reply"].startswith(("I have no records of airports and flights", "لا أملك سجلاً للمطارات والرحلات الجوية")) and "• " not in out["reply"], out["reply"]


@pytest.mark.parametrize("question", [
    "طيران على حلب", "في طيران على حلب", "طيران على دمشق هلق", "طيران فوق دمشق", "طيارات على ادلب", "طيارة على بيتنا", "طيارات من اسرائيل", "طيران كتير", "شو هالطيران", "planes and bombs", "planes from Israel", "tayaran 3a halab",
])
def test_warplanes_are_not_a_question_about_flights(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert "airline" not in out["reply"] and "شركة الطيران" not in out["reply"] and "112" in out["reply"], out["reply"]


@pytest.mark.parametrize("question", ["طيارة من حلب للشام", "is there a flight from Aleppo to Damascus"])
def test_a_flight_between_two_towns_shows_the_road(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert "355" in out["reply"] and ("no information about airports and flights" in out["reply"] or "لا أملك معلومات عن المطارات" in out["reply"]), out["reply"]


@pytest.mark.parametrize("question", ["how do I get from Damascus airport to the city center", "تكسي من مطار دمشق للمدينة"])
def test_the_city_bus_from_the_airport_is_still_found(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert "Damascus International Airport" in out["reply"] or "مطار دمشق الدولي" in out["reply"], out["reply"]


@pytest.mark.parametrize("question", [
    "بدي اطلع", "can I enter?", "حدود حلب", "هل الحدود آمنة؟", "الفرق بين سوريا ولبنان", "مطعم لبناني", "شو في جنب الحدود التركية", "كيف بتنقل بسوريا؟", "how to travel around Syria", "best time to travel to Syria", "can I enter Syria now?", "do I need a visa to enter Syria from Lebanon", "ما خلوني فوت على سوريا",
    "they detained me at the border with Jordan", "they did not let me enter Syria and I am alone at the border", "I am stuck at the airport", "how to enter Syria from Israel", "how to get to Syria from jail", "علقت عالحدود", "how to get to Syria from Germany with my sick child", "في قصف على مطار حلب؟", "hotel near Damascus airport", "كيف فوت على جامع الأموي؟",
])
def test_other_messages_are_not_about_the_way_in(service: SyriaChatService, question: str) -> None:
    out = _ask(service, question)
    assert not any(said in out["reply"] for said in NOT_CHECKED) and not out["reply"].startswith(("I have no records of airports", "لا أملك سجلاً للمطارات")), out["reply"]
