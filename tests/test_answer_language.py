"""A question in English gets its answer in English, also a short one while the app is set to Arabic.

"hotel in Homs", "bus to Aleppo" and "ambulance" were answered in Arabic: their words exist in other languages too, so
nothing told that they were English. The app starts in Arabic, so most foreign travelers would have met this first.
"""

from __future__ import annotations

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.nlu.lexicons import TOKEN_GOVERNORATE_ALIASES
from web.chat_service import SyriaChatService

SHORT = ("hotel in {}", "hotels in {}", "restaurant in {}", "restaurants in {}", "museum in {}", "taxi in {}", "bus to {}", "taxi to {}", "hotel {}", "restaurants {}", "I am in {}", "in {}", "to {}")
ENGLISH = (
    "ambulance", "police", "hospital", "passport", "museums", "my hotel", "no hotel", "hotel at Palmyra", "hotel in Bab Touma", "hotel on Arwad", "2 hotels in Homs", "bus to Palmyra",
    "route to Bosra", "internet in Syria", "euro in Syria", "Hotel in Homs?", "HOTEL IN HOMS", "tour in Damascus", "police in Damascus", "hospital in Homs", "taxi to the airport",
)
# Names that travelers write in both languages, Arabic in Latin letters, and words that Arabic took over
NOT_ENGLISH = (
    "Bab Touma", "Palmyra", "Tadmor", "Krak des Chevaliers", "Azm Palace", "Talisman Hotel", "Hotel Al Marjeh", "Ad-Dana", "hotel b homs", "bade hotel b homs", "la hotel",
    "wen el hotel", "fi hotel b idlib", "hat hotel", "hotel ktir hilo", "ahla hotel b halab", "wein el doctor", "bus la halab", "wifi", "taxi", "visa",
)


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


@pytest.mark.parametrize("governorate", list(GOVERNORATE_NAMES))
def test_a_short_question_about_every_governorate_is_answered_in_english(service: SyriaChatService, governorate: str) -> None:
    questions = [q.format(GOVERNORATE_NAMES[governorate][1]) for q in SHORT]
    replies = {q: service.reply(q, dialect="damascene") for q in questions}
    assert [q for q, r in replies.items() if r["dialect"] != "en"] == []
    # What the answer itself says. Some records have only an Arabic name
    said = {q: r["reply"].splitlines()[0] for q, r in replies.items()}
    assert [q for q, line in said.items() if sum("\u0600" <= ch <= "\u06ff" for ch in line) > 20] == []


@pytest.mark.parametrize("question", ENGLISH)
def test_other_short_questions_are_answered_in_english(service: SyriaChatService, question: str) -> None:
    assert service.reply(question, dialect="aleppine")["dialect"] == "en"


@pytest.mark.parametrize("text", [*NOT_ENGLISH, *(name for name in TOKEN_GOVERNORATE_ALIASES if name.isascii()), *(en for _, en in GOVERNORATE_NAMES.values())])
def test_names_and_arabic_in_latin_letters_follow_the_menu(service: SyriaChatService, text: str) -> None:
    assert service.reply(text, dialect="damascene")["dialect"] == "damascene"


@pytest.mark.parametrize("text", ["mon fils est en danger", "Hotel brennt", "mein Mann ist am Boden", "Hilfe!", "aiuto", "in fiamme", "police au secours"])
def test_an_emergency_in_another_language_still_starts_with_the_numbers(service: SyriaChatService, text: str) -> None:
    """Short words such as "in" and "am" choose the language of the answer, but they do not tell that all is well."""
    first_lines = "\n".join(service.reply(text, dialect="damascene")["reply"].splitlines()[:3])
    assert "110" in first_lines and "112" in first_lines
