"""Somebody who needs a bed rarely says "hotel". These wordings must bring the same records as "فنادق ب<المحافظة>"."""

from __future__ import annotations

import pytest

from core.governorates import GOVERNORATE_NAMES
from core.nlu import analyze_message
from web.chat_service import SyriaChatService

ARABIC = (
    "وين نام ب{}؟", "بدي مكان نام فيه ب{}", "وين منبات ب{}؟", "محل للنوم ب{}", "بدنا غرفة ليومين ب{}", "عندك أوضة ب{}؟", "شو في سكن رخيص ب{}",
    "وين أنزل ب{}؟", "بدي هوتيل ب{}", "بدي استأجر شقة ب{}", "بيت للإيجار اليومي ب{}", "وين منقعد كم ليلة ب{}؟", "دبرلي مطرح نام فيه ب{}",
    "وصلنا متأخرين على {} وما عنا مكان ننام", "عيلة من خمسة وين فيهن يناموا ب{}؟", "في شقق مفروشة ب{}؟", "قديش الليلة بأوتيل ب{}؟",
    "أين يمكنني المبيت في {}؟", "وين الناس بتنزل ب{} إذا بدها تضل يومين؟", "في نزل شبابي ب{}؟", "حدا يدلني ع أوضة رخيصة ب{}", "وين الغرف النضيفة ب{}",
    "بدي أوضة بحمام خاص ب{}", "بنت لحالها وين تنام ب{} بأمان؟", "نحنا برحلة، وين ننام ب{}؟",
)
ENGLISH = (
    "where can I sleep in {}?", "I need a room in {}", "where to spend the night in {}", "hostel in {}", "somewhere to stay overnight in {}",
    "rent an apartment for a week in {}", "is there a guest house in {}?", "we need a bed for tonight in {}", "any B&B in {}?", "wen bnam b {}", "badi oda b {}",
)
NO_BED = (
    "الولد ما عم ينام", "ما عم بقدر نام من الوجع", "وين نام صلاح الدين؟", "وين انزل من السرفيس بحلب؟", "وين غرفة العمليات بمشفى حلب؟", "بدي استأجر سيارة بدمشق",
    "مين سكن بقلعة حلب؟", "وين منقعد نشرب قهوة بحلب؟", "وين غرفة العرش بقلعة حلب؟", "بنتي نايمة وما عم تفيق", "وين نزل الثلج بسوريا؟", "كم غرفة بقصر العظم؟",
    "في غرف سرية بقلعة الحصن؟", "وين الأوضة اللي عاش فيها الملك بقصر العظم؟", "عند نواعير حماة ولد نزل بالمي", "مو واعي من النوم لسا، وين في فطور قريب؟",
    "خطة يومين لحمص مع المبيت", "where did Saladin sleep?", "she can't sleep, her chest hurts", "is there room for the bus to park near the citadel?",
    "my husband is sleeping and will not wake up", "a hiking day near Latakia with lodging",
)


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


@pytest.mark.parametrize("governorate", list(GOVERNORATE_NAMES))
def test_everyday_words_for_a_bed_find_the_hotels(service: SyriaChatService, governorate: str) -> None:
    arabic, english = GOVERNORATE_NAMES[governorate]
    hotels = [s["slug"] for s in service.reply(f"فنادق ب{arabic}", dialect="damascene")["sources"]]
    assert hotels
    questions = [q.format(arabic) for q in ARABIC] + [q.format(english) for q in ENGLISH]
    replies = {q: [s["slug"] for s in service.reply(q, dialect="en" if q.isascii() else "damascene")["sources"]] for q in questions}
    # who asks for a cheap bed gets the cheap ones first (tests/test_what_a_hotel_has.py checks their price class)
    cheap = [s["slug"] for s in service.reply(f"فنادق رخيصة ب{arabic}", dialect="damascene")["sources"]]
    assert cheap
    assert [q for q, found in replies.items() if found != (cheap if "رخيص" in q else hotels)] == []


@pytest.mark.parametrize("message", NO_BED)
def test_sleep_and_rooms_in_other_messages_are_not_about_hotels(message: str) -> None:
    _, frame = analyze_message(message)
    assert frame.primary_intent != "stays"


@pytest.mark.parametrize("governorate, question", [("as_suwayda", "وين نام بالسويداء؟"), ("quneitra", "وين نام بالقنيطرة؟")])
def test_the_hotels_of_a_governorate_nobody_should_visit_come_with_its_warning(service: SyriaChatService, governorate: str, question: str) -> None:
    assert service.reply(question, dialect="damascene")["reply"].startswith("⛔")


@pytest.mark.parametrize("question, governorate", [
    ("فندق جنب سوق الحميدية", "Damascus"), ("فندق مقابل قلعة حلب", "Aleppo"), ("بدي أوضة قريبة من الجامع الأموي بحلب", "Aleppo"),
    ("فندق بجانب متحف حلب", "Aleppo"), ("فندق قرب نواعير حماة", "Hama"),
])
def test_a_landmark_after_near_says_where_and_is_not_the_name_of_the_hotel(service: SyriaChatService, question: str, governorate: str) -> None:
    sources = service.reply(question, dialect="damascene")["sources"]
    assert sources and {(s["source_table"], s["governorate"]) for s in sources} == {("stays_v2", governorate)}
