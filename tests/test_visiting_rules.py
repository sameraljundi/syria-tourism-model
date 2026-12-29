"""What to wear and how to behave at a mosque, a church, a synagogue, a shrine or a bathhouse.

The records of these places held the rules all along, but "what to wear in mosques in Damascus" listed mosques without them,
the clothes were recorded in English only, and "can I take photos at the castle?" got a list of castles that reads like a yes.
What holds in the whole country is in `data/content/traveler_facts_v1.yaml`. Before that, the app had "no verified information" on clothes and
photos, and "can I eat in public during Ramadan?" asked for a city.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from datetime import date
from typing import List, NamedTuple

import pytest

from core.retrieval import sqlite_retriever
from core.safety import advisories_for
from search_geo.query_engine import DEFAULT_DB_PATH
from web.chat_service import SyriaChatService

ASKS = {
    "شو لازم البس بالجامع الأموي؟": ["islamic"],
    "لازم حط حجاب بالجامع؟": ["islamic"],
    "لازم غطي راسي بالكنيسة": ["christian"],
    "فيني فوت عالجامع بشورت؟": ["islamic"],
    "فيني فوت بالشورت عالجامع": ["islamic"],
    "فيني صور جوا الجامع؟": ["islamic"],
    "مسموح التصوير بالكنايس؟": ["christian"],
    "لازم اشلح صباطي بالجامع؟": ["islamic"],
    "شو آداب زيارة الجوامع": ["islamic"],
    "كيف لازم اتصرف بالدير": ["christian"],
    "شو بلبس بحمام السوق؟": ["hammam"],
    "هل يجب ارتداء الحجاب في المسجد الأموي؟": ["islamic"],
    "ما هو اللباس المناسب لزيارة الأديرة؟": ["christian"],
    "بنت أجنبية شو لازم تلبس لما تفوت عالجامع؟": ["islamic"],
    "كيف لازم يكون لبسي بمقام السيدة زينب": ["islamic"],
    "شو لازم البس بكنيس جوبر؟": ["jewish"],
    "ممنوع التصوير بالجامع الأموي؟": ["islamic"],
    "what to wear in mosques in Damascus": ["islamic"],
    "do I need a headscarf in the Umayyad Mosque?": ["islamic"],
    "can I take photos inside the church?": ["christian"],
    "is there a dress code for monasteries?": ["christian"],
    "should I take off my shoes in a mosque": ["islamic"],
    "what is the etiquette for visiting churches in Aleppo": ["christian"],
    "dress code for the synagogue in Damascus": ["jewish"],
    "mosque etiquette": ["islamic"],
    "can tourists take pictures in mosques": ["islamic"],
    "what do people wear in a hammam": ["hammam"],
}
FACTS = {
    "clothes": [
        "شو البس بسوريا؟", "لازم حجاب بسوريا؟", "عادي البس تنورة قصيرة بمعلولا؟", "شو بلبس بالمطعم؟", "لازم حجاب بفنادق حلب؟", "فيني البس شورت بحلب",
        "can I wear shorts in Damascus", "do women need to cover their hair in Syria?", "what should I wear in Syria", "what should I wear in a restaurant in Homs?", "clothing advice for Syria",
    ],
    "photos": [
        "مسموح التصوير بسوريا؟", "فيي صور الحواجز؟", "فيني صور الجنود", "فيني صور الناس بالسوق؟", "ممكن صور مبنى الحكومة؟", "ممنوع تصوير المطار؟",
        "can I take photos in Syria?", "can I take photos of checkpoints?", "can I photograph soldiers?", "can I take pictures of people in the souq?",
        "is it allowed to photograph government buildings in Damascus?", "photography rules in Syria",
    ],
    "swimwear": [
        "شو لازم البس على البحر باللاذقية؟", "بيسمحوا بالبكيني بطرطوس؟", "فيني البس مايوه بالمسبح؟", "وين فيني البس بكيني؟", "لازم البس بوركيني؟",
        "can I wear a bikini at the beach in Latakia", "where can I wear a bikini?", "is swimwear allowed on public beaches?", "do women have to wear a burkini?",
    ],
    "ramadan": [
        "ايمتى رمضان؟", "بقدر اكل بالشارع برمضان؟", "فيني دخن برمضان", "المطاعم بتفتح برمضان؟", "شو لازم اعرف اذا جيت برمضان؟", "السفر لسوريا برمضان",
        "when is Ramadan 2027?", "can I eat in public during Ramadan?", "are restaurants open during Ramadan?", "travel to Syria in Ramadan",
    ],
    "papers": [
        "لازم احمل جواز سفري معي؟", "لازم يكون معي هوية؟", "لازم كون حامل جواز سفري معي؟", "شو بيطلبوا عالحواجز؟", "لازم خلي نسخة عن جواز السفر معي؟",
        "do I need to carry my passport?", "what do they ask for at checkpoints?", "should I keep a copy of my passport?",
    ],
}
# A separate review of these facts found that all of them got a fact in place of the emergency numbers
IN_TROUBLE = [
    "I am at a checkpoint and need a doctor", "I need help at a checkpoint", "the soldiers at the checkpoint want me to go with them",
    "they are shooting near the checkpoint should I show my passport", "my passport was taken what papers should I carry",
    "can I take photos? soldiers are pointing guns at me", "soldiers saw me taking photos should I run",
    "is it allowed to take insulin during Ramadan", "I am diabetic can I fast during Ramadan", "I am pregnant should I fast in Ramadan",
    "وقفونا على الحاجز وطلبوا هوياتنا وما خلونا نمشي", "طلبوا مني مصاري على الحاجز", "طلبوا موبايلي على الحاجز وفتشوني", "المشافي بتفتح برمضان", "ضغطي عالي بقدر صوم برمضان؟",
]
ASKS_SOMETHING_ELSE = [
    "بدي اشتري حجاب من سوق الحميدية", "وين بشتري تياب بحلب؟", "أحسن مكان للتصوير بدمشق", "ورجيني صور حلب", "photos of Aleppo",
    "where can I buy a dress in Damascus", "what to wear in Damascus in winter", "شو البس بالشتا بدمشق", "hiking shoes for Slunfeh",
    "ضيعت الكاميرا تبعي", "انسرقت كاميرتي بالجامع", "شو في جوامع بحلب", "mosques in Damascus", "فندق فيه غسيل تياب",
    "is there a pool with towels", "كيف بوصل على الجامع الأموي", "can I visit the mosque on Friday", "متحف التقاليد الشعبية فيه ملابس قديمة؟",
    "where did they film Bab al-Hara", "شو صار بالجامع الكبير", "في لباس تقليدي حلبي؟", "كنيسة فيها قداس الأحد بحلب", "فيني وجع من الصباط",
    "هل يجوز إزالة نسب صور المشاع الإبداعي عند عرضها في التطبيق؟",
    "وين بفطر برمضان بحلب؟", "مطعم للافطار برمضان بدمشق", "شو بياكلوا برمضان بالشام؟", "best iftar in Ramadan in Damascus", "بدي اشتري مايوه", "فندق فيه مسبح باللاذقية",
    "شاطئ حلو بطرطوس", "beaches in Latakia", "ضيعت جواز سفري", "نسيت جواز سفري بالفندق", "I lost my passport", "do I need a passport to enter Syria?",
    "شو الأوراق المطلوبة للفيزا؟", "what documents do I need for a visa?", "وين الحاجز؟", "جسر دير الزور",
    "is the citadel open during Ramadan", "شو في فعاليات برمضان بدمشق", "اسمي رمضان", "جامع رمضان", "do I need to have a passport to rent a car", "بقدر اخد دوا القلب برمضان",
]
NO_RULES_THERE = {
    "مسموح التصوير بقلعة حلب؟": "قلعة حلب",
    "هل يسمح بالتصوير في المتحف الوطني بدمشق؟": "المتحف الوطني",
    "are photos allowed in the National Museum of Damascus?": "National Museum",
    "can I take pictures at the Aleppo citadel?": "Citadel",
    "can I take photos in the hotel in Latakia?": "Latakia",
    "can I take photos at the beach in Tartus?": "Tartus",
}
ABOUT_RULES = re.compile("قد تختلف القواعد|The rules can differ|29 كانون الأول 2026|29 December 2026")
NOT_KNOWN = re.compile("لا أملك معلومات موثّقة عن|I have no verified information about")


class Site(NamedTuple):
    slug: str
    governorate: str
    name_ar: str
    name_en: str
    tradition: str
    manners_ar: str
    manners_en: str
    clothes_ar: str
    clothes_en: str


def _sites() -> List[Site]:
    with closing(sqlite3.connect(DEFAULT_DB_PATH)) as conn:
        rows = conn.execute(
            """SELECT slug, governorate_id, name_ar, name_en, faith_tradition, etiquette_ar, etiquette_en, dress_code_note_ar, dress_code_note FROM faith_sites
            UNION ALL SELECT slug, governorate_id, name_ar, name_en, 'hammam', etiquette_ar, etiquette_en, '', '' FROM historic_hammams"""
        ).fetchall()
    return [Site(*row) for row in rows]


SITES = _sites()
RULES = {s.tradition: s for s in SITES}


@pytest.fixture(scope="module")
def service() -> SyriaChatService:
    return SyriaChatService(enable_llm=False)


def _ask(service: SyriaChatService, question: str) -> str:
    return service.reply(question, dialect="en" if question.isascii() else "damascene")["reply"]


def _traditions(reply: str) -> List[str]:
    """Whose rules on behaviour the answer gives, in its order."""
    found = [(at, t) for t, s in RULES.items() for text in (s.manners_ar, s.manners_en) if (at := reply.find(text)) >= 0]
    return [t for _, t in sorted(found)]


@pytest.mark.parametrize("question", ASKS)
def test_the_recorded_rules_answer(service: SyriaChatService, question: str) -> None:
    reply = _ask(service, question)
    assert _traditions(reply) == ASKS[question], reply
    assert not NOT_KNOWN.search(reply), reply


@pytest.mark.parametrize("topic, question", [(topic, question) for topic, questions in FACTS.items() for question in questions])
def test_a_fact_for_the_whole_country_answers(service: SyriaChatService, topic: str, question: str) -> None:
    out = service.reply(question, dialect="en" if question.isascii() else "damascene")
    assert [s["slug"] for s in out["sources"] if s["source_table"] == "traveler_facts"] == [topic], out["reply"]
    assert not NOT_KNOWN.search(out["reply"]) and not _traditions(out["reply"]), out["reply"]
    assert ("Last checked: 29 December 2026." if question.isascii() else "آخر تحقّق: 29 كانون الأول 2026.") in out["reply"]


@pytest.mark.parametrize("message", IN_TROUBLE)
def test_somebody_in_trouble_gets_the_numbers_and_no_travel_fact(service: SyriaChatService, message: str) -> None:
    reply = _ask(service, message)
    assert "110" in reply and "112" in reply, reply
    assert not ABOUT_RULES.search(reply), reply


def test_words_that_nobody_foresaw_bring_the_numbers(service: SyriaChatService) -> None:
    assert "112" in _ask(service, "can I show my passport, the man at the checkpoint is yelling")
    assert "112" not in _ask(service, "do I need to carry my passport?")


def test_photos_of_soldiers_at_a_mosque(service: SyriaChatService) -> None:
    reply = _ask(service, "can I take photos in the mosque and of soldiers")
    assert "Do not photograph checkpoints or soldiers" in reply and _traditions(reply) == ["islamic"], reply


def test_a_fact_does_not_hide_what_is_unknown(service: SyriaChatService) -> None:
    reply = _ask(service, "how should I dress and behave in Syria?")
    assert "cover your shoulders" in reply and "no verified information about manners" in reply
    assert _traditions(reply) == ["islamic", "christian"], reply


def test_expired_facts_say_so(service: SyriaChatService, monkeypatch: pytest.MonkeyPatch) -> None:
    class AfterRamadan(date):
        @classmethod
        def today(cls) -> date:
            return date(2027, 3, 10)

    monkeypatch.setattr(sqlite_retriever, "date", AfterRamadan)
    assert "can have changed since" in _ask(service, "when is Ramadan?")
    assert "can have changed since" not in _ask(service, "what should I wear in Syria?")


@pytest.mark.parametrize("question", ASKS_SOMETHING_ELSE)
def test_another_question_keeps_its_answer(service: SyriaChatService, question: str) -> None:
    reply = _ask(service, question)
    assert not ABOUT_RULES.search(reply), reply


def test_clothes_come_with_the_question_about_them(service: SyriaChatService) -> None:
    for tradition, place_ar, place_en in (("islamic", "بالجامع", "a mosque"), ("christian", "بالكنيسة", "a church"), ("jewish", "بالكنيس", "a synagogue")):
        rules = RULES[tradition]
        assert rules.clothes_ar in _ask(service, f"شو لازم البس {place_ar}؟")
        assert rules.clothes_en in _ask(service, f"what should I wear in {place_en}?")
        assert rules.clothes_en not in _ask(service, f"can I take photos in {place_en}?")


@pytest.mark.parametrize("site", SITES, ids=lambda s: s.slug)
def test_a_named_place_has_the_rules_of_its_own_tradition(service: SyriaChatService, site: Site) -> None:
    for question in (f"شو لازم البس ب{site.name_ar}؟", f"what should I wear at {site.name_en}?"):
        reply = _ask(service, question)
        # The records put some Armenian churches under "other" traditions, together with the shrines
        assert _traditions(reply) == ["christian" if re.match("كنيسة|كاتدرائية", site.name_ar) else site.tradition], (question, reply)
        assert not NOT_KNOWN.search(reply), (question, reply)


def test_clothes_are_recorded_in_both_languages() -> None:
    for site in SITES:
        if site.tradition != "hammam":
            assert site.clothes_ar and site.clothes_en, site.slug
            assert not re.search("[A-Za-z]", site.clothes_ar), site.slug
    texts = {(s.tradition, s.clothes_ar, s.clothes_en, s.manners_ar, s.manners_en) for s in SITES}
    assert len(texts) == len(RULES), "one answer for a tradition needs one text for all its sites"


@pytest.mark.parametrize("question", NO_RULES_THERE)
def test_says_when_no_rules_are_recorded(service: SyriaChatService, question: str) -> None:
    reply = _ask(service, question)
    assert NOT_KNOWN.match(reply.replace("ℹ️ ", "", 1)), reply
    assert NO_RULES_THERE[question] in reply


@pytest.mark.parametrize("question", [
    "فيني صور الجسر بدير الزور؟", "can I photograph the bridge in Raqqa?", "مسموح صور الحاجز؟", "can I take photos at checkpoints", "ممنوع تصوير الجسور؟",
])
def test_photos_of_bridges_and_checkpoints(service: SyriaChatService, question: str) -> None:
    warning = next(a for a in advisories_for(["raqqa"]) if a.id == "no_bridge_photos")
    reply = _ask(service, question)
    assert reply.startswith(warning.en if question.isascii() else warning.ar), reply
    assert reply.count(warning.en if question.isascii() else warning.ar) == 1
    # Every photo of a checkpoint is a danger, not only in the governorates of the warning
    assert ("Do not photograph checkpoints" if question.isascii() else "لا تصوّر الحواجز") in reply
    assert ("no verified rule" in reply or "لا أملك قاعدة" in reply) == bool(re.search("bridge|جس", question)), reply


def test_photos_in_the_whole_country_name_the_bridges_too(service: SyriaChatService) -> None:
    assert "Photographing bridges and checkpoints is not allowed" in _ask(service, "can I take photos in Syria?")
    assert "تصوير الجسور والحواجز" in _ask(service, "مسموح التصوير بسوريا؟")
    assert "تصوير الجسور والحواجز" not in _ask(service, "مسموح التصوير بدمشق القديمة؟")


def test_what_happened_to_the_place_and_the_warning_stay(service: SyriaChatService) -> None:
    assert re.search(r"أُعيد افتتاحه|إعادة افتتاح", _ask(service, "فيني صور جوا الجامع الأموي بحلب؟"))
    assert _ask(service, "شو لازم البس بمقامات السويداء؟").startswith("⛔")


def test_a_message_about_pain_shows_the_numbers_first(service: SyriaChatService) -> None:
    for message in ("فيني وجع بصدري بالجامع", "مرتي وقعت بالجامع وما عم تتحرك شو لازم نعمل"):
        reply = _ask(service, message)
        assert re.search("110", reply.split("\n")[0]), reply
        assert not ABOUT_RULES.search(reply), reply
