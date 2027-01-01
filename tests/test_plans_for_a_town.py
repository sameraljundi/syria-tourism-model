""" "2 days in Palmyra" listed the ruins, and said neither that no plan is for Palmyra alone nor which of the recorded plans stops there."""

from __future__ import annotations

from typing import List

import pytest

from core.retrieval.plans import plans_through
from core.retrieval.sqlite_retriever import DEFAULT_DB_PATH, SyriaOfflineSearchDB
from web.chat_service import SyriaChatService

NUMBERS = ("**Ambulance 110**", "**الإسعاف 110**")
STOPS_EN, STOPS_AR = "These plans in my records stop there:", "هذه خطط في سجلاتي تتوقّف فيها:"


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _reply(service: SyriaChatService, question: str) -> str:
    return service.reply(question, dialect="en" if question.isascii() else "damascene")["reply"]


@pytest.mark.parametrize("question, town, plan", [
    ("2 days in Palmyra", "Palmyra", "• The Six Inscribed UNESCO World Heritage Sites Survey (7 Days): Palmyra on day 3."), ("plan for Palmyra", "Palmyra", "Palmyra on day 3."), ("trip to Palmyra", "Palmyra", "Palmyra on day 3."),
    ("how many days do I need in Palmyra", "Palmyra", "Palmyra on day 3."), ("one day in Bosra", "Bosra", "• Basalt Heritage: Bosra & Daraa Express (2 Days): Bosra on days 1 and 2."), ("one day in Maaloula", "Maaloula", "Maaloula on day 3."),
    ("weekend in Kassab", "Kassab", "Kassab on day 3."), ("2 days in Slinfeh", "Slinfeh", "Slinfeh on day 1."), ("plan for Jableh", "Jableh", "Jableh on day 3."), ("one day in Zabadani", "Al-Zabadani", "Al-Zabadani on day 3."),
])
def test_the_recorded_plans_that_stop_there(service: SyriaChatService, question: str, town: str, plan: str) -> None:
    reply = _reply(service, question)
    assert reply.startswith(f"I have no plan for {town} alone. {STOPS_EN}") and plan in reply and "without prices, bookings or opening hours" in reply


@pytest.mark.parametrize("question, town, plan", [
    ("يومين بتدمر", "تدمر", "تدمر في اليوم 3."), ("خطة لتدمر", "تدمر", "تدمر في اليوم 3."), ("رحلة على تدمر", "تدمر", "تدمر في اليوم 3."), ("يوم بمعلولا", "معلولا", "معلولا في اليوم 3."), ("يوم بصافيتا", "صافيتا", "صافيتا في اليوم 3."),
])
def test_the_same_in_arabic(service: SyriaChatService, question: str, town: str, plan: str) -> None:
    reply = _reply(service, question)
    assert reply.startswith(f"ليس عندي خطة في {town} وحدها. {STOPS_AR}") and plan in reply


def test_a_town_without_a_plan_still_shows_its_places(service: SyriaChatService) -> None:
    reply = _reply(service, "one day in Qamishli")
    assert "I have no plan for Al-Qamishli alone. I know no plan that stops there." in reply and "Qamishli Historic Old Souq" in reply and STOPS_EN not in reply


@pytest.mark.parametrize("question, warnings", [
    ("2 days in Palmyra", ["are off limits, and the citadel and the museum are closed", "Danger from remnants of war, stay on used paths", "**Unexploded ordnance:**"]),
    ("يومين بتدمر", ["المقبرة الشمالية وميدان السباق ممنوعان", "خطر مخلفات حرب، ابقَ على المسارات المستخدمة", "**مخلفات حرب:**"]),
    ("one day in Bosra", ["Border area; check security and checkpoints before you go"]), ("weekend in Kassab", ["Near Turkish border; carry ID, stay on marked forest roads"]), ("one day in Maaloula", ["December 2026: The monasteries of Mar Takla and Mar Sarkis are usually open during the day."]),
])
def test_what_is_closed_or_dangerous_stays(service: SyriaChatService, question: str, warnings: List[str]) -> None:
    reply = _reply(service, question)
    assert (STOPS_EN in reply or STOPS_AR in reply) and all(warning in reply for warning in warnings), reply
    names = [line.split(":")[0].split(" (")[0].split(" — ")[0] for line in reply.split("\n") if line.startswith("• ")]
    assert len(names) == len(set(names))


@pytest.mark.parametrize("message", ["my son is missing 2 days in Palmyra", "ابني ضايع من يومين بتدمر", "3 days in Palmyra without water", "lost for 2 days in Palmyra", "stuck 3 days in Maaloula", "صرلي يومين بتدمر", "hotel for 2 nights in Palmyra", "رحلة من الشام لتدمر", "مدة رحلة تدمر", "مدة رحلة قلعة حلب", "how long is the visit to the citadel of Aleppo", "how long to Palmyra", "how long to Krak des Chevaliers"])
def test_a_message_that_says_more_is_no_question_about_a_plan(service: SyriaChatService, message: str) -> None:
    reply = _reply(service, message)
    assert STOPS_EN not in reply and STOPS_AR not in reply


@pytest.mark.parametrize("question", ["my son is missing 2 days in Palmyra", "ابني ضايع من يومين بتدمر"])
def test_a_missing_child_gets_the_police(service: SyriaChatService, question: str) -> None:
    assert any(numbers in _reply(service, question) for numbers in NUMBERS)


@pytest.mark.parametrize("question, said", [
    ("2 days in Homs", "I have no plan for 2 days in Homs. These come nearest:"), ("two days in Aleppo", "I have no plan for 2 days in Aleppo. These come nearest:"), ("one day in Shahba", "⛔ **As-Suwayda:**"), ("يومين بالسويدا", "⛔ **السويداء:**"),
])
def test_cities_and_closed_areas_answer_as_before(service: SyriaChatService, question: str, said: str) -> None:
    reply = _reply(service, question)
    assert said in reply and STOPS_EN not in reply and STOPS_AR not in reply


@pytest.mark.parametrize("question", ["plan for Hamidiyah souq", "يوم بسوق الحميدية", "plan for the citadel of Aleppo", "plan for the Khalid ibn al-Walid mosque", "plan for Mount Qasioun", "يوم بقاسيون"])
def test_no_plan_is_said_to_stop_at_a_sight_beside_its_stops(service: SyriaChatService, question: str) -> None:
    """A separate review found that Mount Qasioun lost its warnings, and that the citadel was said to be on three days of a plan that goes there once."""
    reply = _reply(service, question)
    assert STOPS_EN not in reply and STOPS_AR not in reply and "•" in reply


def test_a_town_without_plan_and_places_is_read_as_before(service: SyriaChatService) -> None:
    """Looking for a plan changed the question, so that Qal'at Najm with its warning was gone."""
    assert "Not open to visitors" in _reply(service, "2 days in Manbij")
    assert "Travel Plan" not in _reply(service, "one day in Nasib") and "(3 Days)" not in _reply(service, "one day in Nasib")


def test_a_monastery_nearby_is_no_stop_at_the_castle() -> None:
    """The plan of Tartus and Arwad sees the monastery of Saint George, 3 km from Krak des Chevaliers, a day earlier."""
    with SyriaOfflineSearchDB(DEFAULT_DB_PATH) as db:
        stops = {s.plan.slug: s.days for s in plans_through(db._conn, "قلعة الحصن", 34.757, 36.295, within_km=2.0)}  # noqa: SLF001
    assert stops["itn_12_tartus_arwad_wadi_3d"] == (3,)
