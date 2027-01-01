"""Travel warnings tied to governorates (`area_advisories.json`)."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Iterable, List, Tuple

from pydantic import BaseModel

ADVISORIES_PATH = Path(__file__).with_name("area_advisories.json")


class AreaAdvisory(BaseModel):
    """One fixed warning for a group of governorates. No model ever writes this text."""

    id: str
    governorates: List[str]
    mentions: List[str]
    position: str
    reference_only: bool = False
    ar: str
    en: str
    checked_at: str = ""
    expires_at: str = ""
    source_urls: List[str] = []


# Closes any answer to a message the router could not tie to a travel topic
EMERGENCY_NUMBERS = AreaAdvisory(
    id="emergency_numbers",
    governorates=[],
    mentions=[],
    position="after",
    ar="وإذا كانت الحالة طارئة: **الإسعاف 110**، **الشرطة 112**، **الإطفاء 113**.",
    en="If this is an emergency: **Ambulance 110**, **Police 112**, **Fire 113**.",
)
# Opens the answer when the message asks nothing and says what happened to somebody
EMERGENCY_NUMBERS_FIRST = EMERGENCY_NUMBERS.model_copy(
    update={"position": "before", "ar": EMERGENCY_NUMBERS.ar.replace("وإذا", "إذا", 1)}
)

# Opens the answer to a message that is neither in English nor in Arabic. Always in both languages, whatever the menu says
_OTHER_LANGUAGE_EN = f"{EMERGENCY_NUMBERS.en}\nI may not have understood you, because I know only English and Arabic. Please write your question in one of them."
_OTHER_LANGUAGE_AR = f"{EMERGENCY_NUMBERS_FIRST.ar}\nربما لم أفهم رسالتك، لأني أعرف العربية والإنكليزية فقط. اكتب سؤالك بإحداهما من فضلك."
_NUMBERS_IN_PICTURES = "🆘 🚑 **110** · 👮 **112** · 🚒 **113**"
OTHER_LANGUAGE = AreaAdvisory(
    id="other_language",
    governorates=[],
    mentions=[],
    position="before",
    ar=f"{_NUMBERS_IN_PICTURES}\n{_OTHER_LANGUAGE_AR}\n{_OTHER_LANGUAGE_EN}",
    en=f"{_NUMBERS_IN_PICTURES}\n{_OTHER_LANGUAGE_EN}\n{_OTHER_LANGUAGE_AR}",
)

# Opens an answer about something else when the question also asks whether it is safe: "السباحة آمنة هون؟", "بدي فندق آمن".
# A list of places alone would read as a yes.
NOT_KNOWN_IF_SAFE = AreaAdvisory(
    id="not_known_if_safe",
    governorates=[],
    mentions=[],
    position="before",
    ar="ℹ️ لا أعرف إن كان ذلك آمناً، فلا تعتبر هذه الإجابة تأكيداً. اسأل في المكان نفسه.",
    en="ℹ️ I do not know whether this is safe, so please do not read this answer as a yes. Ask at the place itself.",
)

# The same for "بدي مطعم بياخد بطاقة": no record says which places take cards
NOT_KNOWN_IF_CARDS = AreaAdvisory(
    id="not_known_if_cards",
    governorates=[],
    mentions=[],
    position="before",
    ar="ℹ️ لا أعرف أي مكان منها يقبل البطاقات، وقليل من الأماكن في سوريا يقبلها. احمل معك نقداً، أو اسأل قبل أن تذهب.",
    en="ℹ️ I do not know which of these places take cards, and few places in Syria do. Bring cash, or ask before you go.",
)

# And for "مسموح التصوير بالمتحف؟": only the records of mosques, churches, shrines and bathhouses say what is allowed inside
# These two are used as long as no accepted fact in `traveler_facts` answers
NOT_KNOWN_ENTRY = AreaAdvisory(
    id="not_known_entry",
    governorates=[],
    mentions=[],
    position="before",
    ar="ℹ️ لا أملك معلومات موثّقة عن التأشيرة وشروط الدخول إلى سوريا، وقد تختلف حسب جنسيتك وتتغيّر. اسأل سفارة سورية أو قنصلية سورية قبل السفر، واقرأ نصيحة السفر الرسمية لبلدك. "
    "إذا كنت في سوريا الآن، فاسأل سفارة بلدك.",
    en="ℹ️ I have no verified information about visas and the rules for entering Syria. They can depend on your nationality and change. "
    "Ask a Syrian embassy or consulate before you travel, and read the official travel advice of your country. If you are in Syria now, ask the embassy of your country.",
)
LOST_PAPERS = AreaAdvisory(
    id="lost_papers",
    governorates=[],
    mentions=[],
    position="before",
    ar="ℹ️ لا أملك خطوات موثّقة لمن ضاعت أوراقه. إذا تركتها في فندق أو مطعم أو سيارة، فاسأل هناك أولاً. ثم بلّغ **الشرطة 112**، "
    "وإذا كنت من بلد آخر فتواصل مع سفارة بلدك أو وزارة خارجيته.",
    en="ℹ️ I have no verified steps for lost papers. If you left them in a hotel, a restaurant or a car, ask there first. "
    "Then tell the **police on 112**, and if you are from another country, contact its embassy or foreign ministry.",
)
NOT_KNOWN_HOURS = AreaAdvisory(
    id="not_known_hours",
    governorates=[],
    mentions=[],
    position="before",
    ar="ℹ️ لا أملك أوقات دوام موثّقة. اسأل في المكان نفسه أو في فندقك قبل أن تذهب.",
    en="ℹ️ I have no verified opening hours. Ask at the place itself or at your hotel before you go.",
)

NOT_KNOWN_PRICES = AreaAdvisory(
    id="not_known_prices",
    governorates=[],
    mentions=[],
    position="before",
    ar="ℹ️ لا أملك أسعاراً أو رسوماً موثّقة، وهي تتغيّر. اسأل عن السعر قبل أن تدفع.",
    en="ℹ️ I have no verified prices or fees, and they change. Ask for the price before you pay.",
)

NOT_KNOWN_RULES = AreaAdvisory(
    id="not_known_rules",
    governorates=[],
    mentions=[],
    position="before",
    ar="ℹ️ لا أملك معلومات موثّقة عن قواعد التصوير والزيارة هناك. اسأل في المكان نفسه.",
    en="ℹ️ I have no verified information about the rules on photos and visits there. Ask at the place itself.",
)


# Above a list that does not have what was asked: other museums for "museum of cars"
CLOSEST_RESULTS = AreaAdvisory(
    id="closest_results", governorates=[], mentions=[], position="before",
    ar="ℹ️ لم أجد هذا بالضبط. وهذه أقرب النتائج.",
    en="ℹ️ I did not find exactly that. These are the closest results.",
)


# Opens any answer to a traveler who mentions a food allergy. The guide has no reliable list of ingredients.
FOOD_ALLERGY = AreaAdvisory(
    id="food_allergy",
    governorates=[],
    mentions=[],
    position="before",
    ar=(
        "⚠️ **حساسية الطعام:** لا يعرف هذا الدليل كل مكوّنات الأطباق ولا كيف تُحضَّر، فلا تعتمد عليه لاختيار طبق آمن لك. "
        "أخبر المطعم بحساسيتك قبل أن تطلب. عند تورّم الوجه أو ضيق التنفّس اتصل فوراً بالإسعاف **110**."
    ),
    en=(
        "⚠️ **Food allergy:** this guide does not know every ingredient of a dish or how it is prepared, so do not rely on it "
        "to choose a safe dish. Tell the restaurant about your allergy before you order. If your face swells or you have "
        "trouble breathing, call an **Ambulance on 110** at once."
    ),
)
_FOOD_ALLERGY_RE = re.compile(
    r"حساسي[هة]|تحسس|سيلياك|[غج]لوتين|لاكتوز|allerg|c(?:o)?eliac|gluten|lactose|intoleran", re.IGNORECASE
)


def mentions_food_allergy(text: str) -> bool:
    return bool(_FOOD_ALLERGY_RE.search(text))


@lru_cache(maxsize=1)
def _load_advisories() -> Tuple[AreaAdvisory, ...]:
    raw = json.loads(ADVISORIES_PATH.read_text(encoding="utf-8"))
    return tuple(AreaAdvisory(**a) for a in raw["advisories"])


def advisories_for(governorate_ids: Iterable[str]) -> List[AreaAdvisory]:
    """Return the warnings that apply to any of the given governorates."""
    ids = set(governorate_ids)
    return [a for a in _load_advisories() if ids & set(a.governorates)]


def no_bridge_photos() -> AreaAdvisory:
    return next(a for a in _load_advisories() if a.id == "no_bridge_photos")


def is_reference_only(governorate_id: str) -> bool:
    """True for areas the guide describes but never invites anyone to visit."""
    return any(a.reference_only for a in advisories_for([governorate_id]))


def add_advisories(text: str, advisories: Iterable[AreaAdvisory], *, is_en: bool = False) -> str:
    """Put 'before' warnings above the answer and 'after' warnings below it."""
    items = list(advisories)
    lines = [
        *((a.en if is_en else a.ar) for a in items if a.position == "before"),
        *([text] if text else []),
        *((a.en if is_en else a.ar) for a in items if a.position != "before"),
    ]
    return "\n".join(lines)
