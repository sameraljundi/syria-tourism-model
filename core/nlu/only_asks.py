"""Whether a message asks where to go and says nothing else.

"Where are the caves near Latakia?" does, "where are my children in the caves?" does not, although both have the same words
for a search. Every word that is not known here counts as something else, so a message from somebody in trouble keeps the
emergency numbers also when no rule knows its words. Words that fit a cry for help stay out of the list although they also
fit a question: boat, snow, high, please, he and she ("وينو").
"""

from __future__ import annotations

import re
from typing import Collection, FrozenSet, Iterable, List

from core.governorates import GOVERNORATE_NAMES
from core.nlu.lexicons import TOKEN_GOVERNORATE_ALIASES
from core.nlu.regions import find_regions
from search_geo.arabic_normalizer import normalize_arabic, strip_proclitic_token


def _split(text: str) -> List[str]:
    return re.findall(r"\w+", normalize_arabic(text, unify_teh_marbuta=True).replace("_", " "))


def _bare(words: Iterable[str]) -> FrozenSet[str]:
    return frozenset(word.removeprefix("ال") for phrase in words for word in _split(phrase))


# "we are in the caves" has the same words as "where are the caves", so "I" and "we" count only together with a wish
_WISHES = re.compile(
    r"\b(?:(?:can|could|should|shall|may|do|would) (?:i|we|you|(?:my |our |the )?(?:kids|children|family))|^(?:kids|children|family)(?= (?:amusement |water |theme )?(?:beach|park))|(?:i|we)(?: would| d)? (?:really )?(?:want|like|love|need|wish|plan|hope) to|(?:i|we) (?:want|need) an?"
    r"|(?:(?:i m|i am|we re|we are) )?(?:looking for|dying to see)|hang(?:ing)? out|take (?:me|us) to|(?:end|spend|finish) (?:my|our|the) (?:trip|holiday|vacation|day|tour)|(?:get|drive|travel) to|(?:show|tell|give) (?:me|us)|for (?:the |my |our )?(?:kids|children|family|families|us|me|tourists|visitors)|with (?:(?:the |my |our )?(?:kids|children|family)|snow))\b"
    r"|(?<!\S)(?:فيها|عليها) (?:تلج|ثلج)(?!\S)"
)
_ASKS_WHERE = _bare([
    """شو ايش شنو اي اين وين فين كم هل في فيه فيها شي شيء عندكم عندك يوجد توجد موجود موجودة عن على ع ل من الى الي او و
    بدي بدنا حابب حابة حابين ممكن فيني فينا بقدر منقدر بحب منحب اريد ابغى نريد روح اروح بروح نروح منروح شوف اشوف بشوف نشوف منشوف زور ازور بزور نزور منزور اعرف نعرف
    احلى اجمل افضل احسن اشهر اكبر اهم اعلى اطول اقرب انظف ابرز اكثر اكتر كل جميع بعض اسماء اسم قائمة لائحة لستة دلني دلوني احكيلي خبرني قلي كيف قديش بوصل اوصل نوصل منوصل عطيني اعطيني ورجيني اذكر
    بتنصحني بتنصحونا بتنصحنا تنصحني تنصحوني انصحني انصحوني بتنصح اماكن مكان مناطق منطقة موقع مواقع معالم سياحية سياحي للزيارة للعائلات للعيلة للاطفال للولاد مدينة محافظة ريف بلد البلد بلاقي لاقي الاقي نلاقي منلاقي
    سوريا سورية السوري السورية هنيك هناك قرب قريب قريبة جنب حوالين حوالي حول بجانب حلو حلوة حلوين كبير كبيرة صغير صغيرة
    لو سمحت سمحتو مرحبا السلام عليكم شكرا تبع كمان غير اول مرة
    how what where which whats wheres is are was there any the a an in at of on to by near nearby nearest closest around close and or best nicest prettiest top good great most more beautiful popular
    famous known nice pretty lovely amazing big biggest large largest small place places spot spots
    location locations area areas region regions list name names all some other see visit visiting go know about have find explore syria syrian country governorate province city town
    thanks thank hi hello hey recommend recommended recommendations suggest suggestions s first time s re with for al el as ez zor rif رحلة رحلات مع""",
])
# What somebody wants to do or to know there. "Where can I swim near Latakia?" asks for more than what is near Latakia
_ASKS_ALSO = _bare([
    """اسبح نسبح للسباحة نضيف نظيف نظيفة خاص خاصة عام عامة صناعي صناعية اصطناعية جبلية ساحلية بحرية رملي رملية هادي هادئ هادئة طبيعي طبيعية طبيعة
    highest clean quiet sandy sand white private public free hidden artificial salt scenic wild green natural nature old swim swimming
    sunset sunrise picnic picnics barbecue bbq boating fishing birds birdwatching wildlife camping hiking amusement photos photography view views ruins villages ancient historic month months season summer winter autumn weather when national hot mineral desert
    غروب شروق شواء مشاوي صيد قوارب تخييم هايكنغ تصوير مناظر منظر اثار شهر موسم فصل وقت طقس صيف شتاء صيفا شتي امتى ايمتى متى سعر اسعار دخول رسم""",
])
_PLACES = [" ".join(_split(name)) for name in (*TOKEN_GOVERNORATE_ALIASES, *(name for names in GOVERNORATE_NAMES.values() for name in names))]
_ONE_WORD_PLACES = _bare(name for name in _PLACES if " " not in name)
# As a whole: "دير" alone is a monastery, and no part of "دير الزور"
_LONGER_PLACES = re.compile(r"(?<!\S)(?:[وفبل]|عال?)?(?:%s)(?!\S)" % "|".join(sorted({re.escape(name) for name in _PLACES if " " in name}, key=len, reverse=True)))


def words_left(text: str, also_known: Iterable[str] = (), *, asks_only_where: bool = False, knows_places: bool = True) -> List[str]:
    """The words of a message that neither ask, nor name a part of Syria, nor are in `also_known`.

    With `asks_only_where` a wish to swim or a price is left too, and without `knows_places` also the names of places.
    """
    known = (_ASKS_WHERE if asks_only_where else _ASKS_WHERE | _ASKS_ALSO) | _bare(also_known)
    rest = _WISHES.sub(" ", " ".join(_split(text)))
    return beside_places(rest, known) if knows_places else [w for w in _split(rest) if known.isdisjoint(_forms(w))]


def only_asks(word: str) -> bool:
    """True for "how" and "nearest", not for the name of a place."""
    return not words_left(word) and bool(beside_places(word))


def beside_places(text: str, also_known: Collection[str] = ()) -> List[str]:
    """The words that do not name a part of Syria."""
    message = " ".join(_split(text))
    known = {*also_known, *_ONE_WORD_PLACES, *_bare(find_regions(message)[1])}
    return [w for w in _split(_LONGER_PLACES.sub(" ", message)) if known.isdisjoint(_forms(w))]


def _forms(word: str) -> List[str]:
    """As written, without a preposition or "and" joined to it, and without the article: "بالبحيرات"."""
    joined = word[1:] if word[0] in "وفبل" and len(word) > 3 or word.startswith("عال") and len(word) > 5 else word  # not "عالي"
    return [form.removeprefix("ال") for form in (word, joined, strip_proclitic_token(word))]
