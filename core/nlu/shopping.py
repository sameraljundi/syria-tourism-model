"""Questions about where to buy something: "وين بشتري دهب بحمص؟", "سوق البهارات بدمشق", "souvenirs in Damascus", "shopping in Latakia"."""

from __future__ import annotations

import re
from typing import Collection, Dict, List, NamedTuple, Optional

_BEFORE = r"(?:و|ف)?(?:عال|بال|لل|هال|ال|ب|ل|ع)?"


def _words(*patterns: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\S){_BEFORE}(?:" + "|".join(patterns) + r")(?!\S)")


class Goods(NamedTuple):
    name_ar: str
    name_en: str
    asked: re.Pattern[str]
    sold: re.Pattern[str]  # in `traditional_goods_json` of a market
    market: Optional[re.Pattern[str]] = None  # the name of a market that sells only this


GOODS: Dict[str, Goods] = {
    "gold": Goods("الذهب والمجوهرات", "gold and jewellery", _words("ذهب", "دهب", "ذهبيات", "صاغه", "صياغ", "مصاغ", "مجوهرات", "gold", "jewell?e?ry", "goldsmiths?", "jewell?ers?"), re.compile("gold"), re.compile("صاغه")),
    "silver": Goods("الفضة", "silver", _words("فضه", "فضيات", "silver"), re.compile("silver")),
    "spices": Goods("البهارات والأعشاب", "spices and herbs", _words("بهارات", "بهار", "توابل", "عطاره", "عطارين", "زعتر", "اعشاب", "spices?", "herbs?"), re.compile("spices|herbs"), re.compile("عطارين|بزوريه")),
    "soap": Goods("الصابون", "soap", _words("صابون", "صابونه", "soaps?"), re.compile("soap")),
    "silk": Goods("الحرير والبروكار", "silk and brocade", _words("حرير", "بروكار", "silk", "brocade"), re.compile("silk|brocade"), re.compile("حرير")),
    "fabric": Goods("الأقمشة", "fabrics", _words("قماش", "اقمشه", "fabrics?", "textiles?", "cloth"), re.compile("fabrics|textiles|cloth(?!ing)")),
    "clothes": Goods("الملابس", "clothes", _words("تياب", "ثياب", "ملابس", "اواعي", "عبايه", "عبايات", "clothes", "clothing", "dresse?s?"), re.compile("clothing|garments|attire")),
    "leather": Goods("الجلديات والأحذية", "leather and shoes", _words("جلد", "جلديات", "احذيه", "حذاء", "صباط", "صبابيط", "كندره", "leather", "shoes?"), re.compile("leather|footwear")),
    "carpets": Goods("السجاد", "carpets", _words("سجاد", "سجاده", "بسط", "carpets?", "rugs?"), re.compile("carpets|rugs")),
    "copper": Goods("النحاسيات", "copperware", _words("نحاس", "نحاسين", "نحاسيات", "copper(?:ware)?", "brass(?:ware)?"), re.compile("copper|brass"), re.compile("نحاسين")),
    "nuts": Goods("المكسرات والفواكه المجففة", "nuts and dried fruit", _words("مكسرات", "فستق", "موالح", "بزر", "nuts?", "pistachios?", "dried fruits?"), re.compile("nuts|dried")),
    "olive_oil": Goods("زيت الزيتون", "olive oil", _words("زيت زيتون", "زيت الزيتون", "زيت", "olive oil"), re.compile("olive oil(?! soap)")),
    "antiques": Goods("الأنتيكا", "antiques", _words("انتيكا", "انتيك", "تحف", "antiques?"), re.compile("antiques")),
    "perfume": Goods("العطور", "perfumes", _words("عطور", "عطر", "perfumes?"), re.compile("perfumes|aromatic")),
    "vegetables": Goods("الخضار والفواكه", "fruit and vegetables", _words("خضره", "خضرا", "خضار", "خضروات", "فواكه", "vegetables?", "fruits?", "produce"), re.compile("produce")),
    "gifts": Goods(
        "الهدايا والأشغال اليدوية", "gifts and handicrafts",
        _words("هدايا", "هديه", "تذكار", "تذكارات", "تذكاريه", "سوفينير", "اشغال يدويه", "شغل يدوي", "حرف يدويه", "souvenirs?", "gifts?", "presents?", "handicrafts?", "crafts?"), re.compile("handicrafts|crafts|mosaic|qabqab|laurel soap|brocade|copperware"),
    ),
}
_BUY = _words(
    "[ابنت]?شتري(?:ه|لي)?", "بنشتري", "شرا(?:ء)?", "[ابن]?جيب", "بنجيب", "بيبيع(?:و|وا)?", "[ابني]?بيع(?:و|وا|ون)?", "بينباع", "[ابن]?لاقي", "بنلاقي", "buy(?:ing)?", "shop(?:ping)? for", "[ابن]?دور علي", "sells?", "sold", "find", "get", "looking for",
)
_MARKET = _words("سوق", "اسواق", "محل(?:ات)?", "دكان", "دكاكين", "بازار", "markets?", "sou[qk]s?", "shops?", "stores?", "bazaars?")
_SHOPPING = _words("[ابن]?تسوق", "بنتسوق", "shop(?:ping|s)?")
_PRICE = _words("سعر", "اسعار", "بكم", "[اق]ديش", "غرام", "prices?", "how much", "cost")
# A rule or a time
_ANOTHER_QUESTION = _words(
    "متي", "امتي", "ايمت", "كيف", "ليش", "مين", "تاريخ", "قصه", "مسموح", "ممنوع", "جمرك", "جمارك", "مطار", "my", "how(?! much)", "when", "why", "who", "history", "allowed", "customs", "airport",
)
# Any other word says that the message is about something else: "the gold shop cheated me", "وين بلاقي كباب بالفستق؟"
_LEAVES_OPEN = _words(
    "منيح(?:ه)?", "حلو(?:ه|ين)?", "مرتب(?:ه)?", "اصلي(?:ه)?", "رخيص(?:ه)?", "ارخص", "احسن", "افضل", "اشهر", "مشهور(?:ه)?", "محلي(?:ه)?", "تقليدي(?:ه)?", "شعبي(?:ه)?", "قديم(?:ه)?", "سوري(?:ه)?", "بلدي", "طبيعي(?:ه)?", "طازه", "اليوم", "بلاد", "قريب(?:ه)?",
    "best", "good", "nice", "cheap(?:est)?", "original", "real", "authentic", "local", "traditional", "handmade", "old", "syrian", "famous", "natural", "fresh", "today", "near(?:by)?", "place", "some", "any", "want", "need", "people", "please", "hi", "hello", "thanks?(?: you)?", "مرحبا", "شكرا", "لو سمحت(?:و|وا)?", "a?round", "town", "city", "old city", "guide",
    "غار", "laurel", "necklaces?", "rings?", "earrings?", "خاتم", "حلق", "اسواره", "سنسال", "عقد",
)
_FOR_SOMEBODY = _words("ام(?:ي|و)", "اب(?:ي|وي)", "اهل(?:ي)?", "مرت(?:ي)?", "جوز(?:ي)?", "زوجت?ي", "رفيقت?ي", "رفقاتي", "اصحابي", "صديقت?ي", "اخت?ي", "خي", "بنتي", "ابني", "ولاد(?:ي)?", "اولاد(?:ي)?", "(?:my )?(?:mother|mom|father|dad|wife|husband|friends?|family|kids|children|sister|brother)")


def asks_for_a_price(words: str) -> bool:
    """ "سعر الذهب اليوم" names no place, and needs none to say that the price is not known."""
    return bool(_PRICE.search(words))


def what_to_buy(words: str, subject_tokens: Collection[str]) -> Optional[List[str]]:
    """The goods asked about, an empty list for shopping of any kind, or None for another question. `words` are normalized."""
    text = words.replace("ة", "ه")
    goods = [key for key, kind in GOODS.items() if kind.asked.search(text)]
    text = _FOR_SOMEBODY.sub(" ", text) if "gifts" in goods else text
    if _ANOTHER_QUESTION.search(text):
        return None
    wants_to_shop = [p for p in (_BUY, _MARKET, _SHOPPING, _PRICE) if p.search(text)]
    if not goods and _SHOPPING not in wants_to_shop or not wants_to_shop and "gifts" not in goods:
        return None
    rest = text
    for known in (*(GOODS[g].asked for g in goods), *wants_to_shop, _LEAVES_OPEN):
        rest = known.sub(" ", rest)
    says_more = {t.replace("ة", "ه").removeprefix("ال") for t in subject_tokens if not _FOR_SOMEBODY.fullmatch(t) or "gifts" not in goods}
    return None if any(word.endswith(token) for token in says_more for word in rest.split()) else goods
