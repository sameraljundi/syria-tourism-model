"""Arabic names have no fixed English spelling. A sight or a governorate is found in the spellings that travelers use."""

import pytest

from core.retrieval.language import read_message
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

_service = SyriaChatService(enable_llm=False)


def _first(question: str) -> str:
    sources = _service.reply(question, dialect="en").get("sources") or [{}]
    return f"{sources[0].get('name_en')} | {sources[0].get('governorate')}"


@pytest.mark.parametrize(
    "spellings, name, governorate",
    [
        ("Souq al-Hamidiyeh; Hamidiyeh Souq; Souk al-Hamidiyah; Hamidiyya souk; Hamidieh souk; Hamidiya bazaar", "Al-Hamidiyah Souq", "Damascus"),
        ("Omayyad Mosque; Ummayad mosque", "Umayyad Mosque of Damascus", "Damascus"),
        ("Khan Asaad Pasha; Khan Assad Basha", "Khan As'ad Pasha", "Damascus"),
        ("Tekkiye Suleymaniye", "Sulaymaniyah Takiyya", "Damascus"),
        ("St Ananias Church", "Chapel of Saint Ananias", "Damascus"),
        ("Hedjaz station", "Hejaz Railway Station", "Damascus"),
        ("Kassioun", "Mount Qasioun", "Damascus"),
        ("Salah al-Din tomb", "Mausoleum of Saladin", "Damascus"),
        ("Sayeda Zeinab", "Sayyidah Zaynab Mosque and Shrine", "Rif Dimashq"),
        ("Krak de Chevalier", "Crac des Chevaliers", "Homs"),
        ("St Simeon", "Church of Saint Simeon Stylites", "Aleppo"),
        ("Qalaat Jaber; Jabar castle", "Qal'at Ja'bar", "Raqqa"),
        ("Citadel of Tartous", "Citadel of Tartus", "Tartus"),
        ("Kadech", "Kadesh", "Homs"),
    ],
)
def test_the_sight_comes_first(spellings: str, name: str, governorate: str) -> None:
    for spelling in spellings.split("; "):
        for question in (f"Where is {spelling}?", f"Tell me about {spelling}"):
            first = _first(question)
            assert name in first and first.endswith(governorate), f"{question} -> {first}"


@pytest.mark.parametrize(
    "spellings, governorate",
    [
        ("Kuneitra; Kuneitrah; Al-Qunaytirah", "quneitra"),
        ("Soueida; Al-Soueida; Swayda", "as_suwayda"),
        ("Rakka; Ar-Raqqah; Raqqah", "raqqa"),
        ("Hassakeh; Al-Hassaka; Hassake", "al_hasakah"),
        ("Edlib", "idlib"),
        ("Dar'a; Deraa", "daraa"),
        ("Hamah", "hama"),
        ("Al-Ladhiqiyah", "latakia"),
        ("Dayr az-Zawr; Der Ezzor", "deir_ez_zor"),
    ],
)
def test_the_governorate_is_understood(spellings: str, governorate: str) -> None:
    for spelling in spellings.split("; "):
        for question in (f"what to see in {spelling}", f"hotels in {spelling}", f"is {spelling} safe?", spelling):
            assert read_message(question, db_path=DEFAULT_DB_PATH)[1].governorate_ids == [governorate], question
            if governorate in ("quneitra", "as_suwayda"):
                assert "⛔" in _service.reply(question, dialect="en")["reply"], question


@pytest.mark.parametrize(
    "message, meant",
    [
        ("hotel near Hamidieh souk", "hotel near Al-Hamidiyah Souq"),
        ("is Hamidieh souk safe?", "is Al-Hamidiyah Souq safe?"),
        ("Azem palace hama", "Azm Palace of Hama"),
        ("tell me about Monastery of Saint George in Mhardeh", "tell me about Monastery of Saint George in Maharda"),
    ],
)
def test_only_the_name_changes(message: str, meant: str) -> None:
    turn = read_message(message, db_path=DEFAULT_DB_PATH)[0]
    assert turn.clean_text == meant
    assert turn.raw_text == turn.misspelled_text == message


@pytest.mark.parametrize(
    "message",
    [
        "tell me about Roman Bridge of Ain Diwar",  # not Ain Dara
        "where is Darayya",  # not Daraa
        "where is Maarat al-Numan",  # the town, not its museum
        "hotels in Al Khalidiya",  # a quarter of Homs, not Jebel Khalid
        "kibbeh halabiyyeh",  # from Aleppo, not from Halabiye
        "is there a museum in the castle",
        "old market near the city gate",
        "is er een bus naar Hama",
        "restaurants in Al-Hamah near Damascus",  # a town there, not the city of Hama
        "Dar Halabieh Hotel",  # not Halabiye
        "Harran al-Awamid",  # not Hauran
        "Kaak castle in Aleppo",
        "price of Omayad Hotel",  # not Umayyad Park
        "hay al raml",  # not Hay al-Rumayla
        "Where is Khaled?",
        "I can't find Samir",
        "hotel on Baghdad St near the station",
        "Wadi al-Nadara, Marmarita & St. George Monastery",
        "Ain Dara",
    ],
)
def test_what_is_something_else_stays_as_typed(message: str) -> None:
    turn = read_message(message, db_path=DEFAULT_DB_PATH)[0]
    assert turn.clean_text == message


@pytest.mark.parametrize("danger", ["men with guns in", "he turned blue in", "I swallowed something bad in", "loud bangs near", "I am scared in"])
def test_words_that_no_rule_knows_keep_the_emergency_numbers(danger: str) -> None:
    assert "112" in _service.reply(f"{danger} Hamidiyeh souk", dialect="en")["reply"]


def test_somebody_who_is_stuck_keeps_the_emergency_numbers() -> None:
    assert "112" in _service.reply("I am stuck in Krak de Chevalier", dialect="en")["reply"]


def test_a_town_is_read_as_the_town() -> None:
    assert read_message("hotels in Qattana", db_path=DEFAULT_DB_PATH)[0].clean_text == "hotels in Qatana"  # near Damascus, not Qatna near Homs


@pytest.mark.parametrize("message", ["I lost my son at Hamidieh souk", "there was an explosion at the Omayyad mosque", "we are trapped in Qalaat Jaber"])
def test_an_emergency_stays_an_emergency(message: str) -> None:
    assert "112" in _service.reply(message, dialect="en")["reply"].split("\n\n")[0]


def test_does_not_say_that_the_price_of_a_free_entry_is_not_known() -> None:
    reply = _service.reply("قديش الدخول للتكية السليمانية؟", dialect="damascene")["reply"]
    assert "الدخول مجاني" in reply and "لا أملك أسعاراً" not in reply
