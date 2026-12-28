"""Questions about money itself: which pounds are valid, whether a card or dollars work, where to change money.

"معي ألف ليرة جديدة، وين بتغدى؟" is about lunch and "قديش بدفع لفوت عالقلعة؟" about the castle. So a question about money
has no other travel topic, or it asks whether some kind of money is taken ("المطاعم بتاخد دولار؟"). A budget, a price and lost
money are not among the facts of the guide.
"""

from __future__ import annotations

import re
from typing import List, Literal

MoneyTopic = Literal["old_and_new_pound", "paying_and_exchange"]

_BEFORE = r"(?:و|ف)?(?:عال|بال|لل|هال|بهال|ال|ب|ل|ع)?"


def _words(*patterns: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\S){_BEFORE}(?:" + "|".join(patterns) + r")(?!\S)")


_POUND = _words("لير(?:ه|ات|تين|اتي|اتنا)", "عمل(?:ه|ات)", "اوراق (?:ال)?نقديه", "pounds?", "liras?", "currency", "banknotes?", "syp")
_CASH = _words("مصاري", "فلوس", "نقود", "ورق(?:ه|ات)", "اوراق", "money", "cash", "notes?", "bills?", "masari", "flou?s")
_OLD = _words("قديم(?:ه|ات)?", "old")
_NEW = _words("جديد(?:ه|ات)?", "new")
_NOTE_VALUE = _words("500", "1000", "2000", "5000", "الف(?:ين)?", "(?:خمس|خمسه) الاف", "خمسميه")
_OLD_WITH_NEW = re.compile(r"(?<!\S)(?:بال|عال|bil |bel )(?:قديم|2adeem|adeem)ه? (?:و|او|ام|ولا|wala|walla) ?(?:بال|عال|ال|bil |bel )(?:جديد|jdee?d|jadee?d)ه?(?!\S)")
_ZEROS_GONE = re.compile(r"(?<!\S)(?:(?:حذف|حدف|شيل|شال|نقص)\S* (?:\S+ )?(?:ال)?(?:صفرين|اصفار)|(?:delet|remov|dropp?)\w* (?:\w+ )?zeroe?s|hazf (?:el )?sifrein)(?!\S)")
_ZEROS = _words("صفر(?:ين)?", "اصفار", "zeros?", "zeroes", "فئ(?:ه|ات)", "denominations?", "redenominat\\w+")

_FOREIGN = _words("دولار(?:ات)?", "يورو", "dollars?", "euros?", "usd", "eur")
_CARD = _words(
    "بطا[قا](?:ه|ات|تي)", "كا?رت", "كروت", "bi?ta2a", "فيزا", "ماستر ?(?:كارد)?", "كريدت",
    "(?:credit |debit |bank )?cards?", "visa", "apple pay", "google pay",
)
_CARD_OF_A_BANK = _words("(?:بطا[قا](?:ه|ات)|كا?رت) (?:ال)?(?:بنك|بنكيه|ائتمان|ائتمانيه|مصرفيه)", "bi?ta2a bankiyeh", "فيزا كارد", "ماستر ?كارد", "(?:credit|debit|bank|visa) cards?", "master ?card")
_CASH_MACHINE = _words("صراف(?:ات)?", "ماكينه (?:فلوس|سحب)", "sarraf", "atms?", "cash ?(?:machines?|points?)")
_IN_CASH = _words("كاش", "نقدا", "نقدي", "cash", "kash", "na2di")
_EXCHANGE = _words("[بنات]{0,2}صرف", "تصريف", "[بنات]{0,2}بدل", "تبديل", "استبدال", "exchang\\w+", "change")
_CHANGERS = _words(
    "سعر (?:ال)?(?:صرف|تصريف)", "صرافه", "صرافين", "صيرفه", "exchange (?:rates?|offices?)", "(?:currency|money) (?:exchange|changers?)",
    "sarafa", "tasree?f", "se3er el sarf", "^تصريف$",
)
# Read as a market to visit otherwise
_BLACK_MARKET = _words("سوق (?:ال)?(?:موازي\\S*|سودا\\S*)", "(?:black|parallel) market", "sou[k2] mo?wazi")
_PAY = _words("[بنايت]{0,2}دفع(?:و|وا)?", "pay(?:ing|ment|ments)?")
_HOW = re.compile(r"(?<!\S)و?(?:كيف|شلون|بشو|باي|how|what)(?!\S)")
_TAKEN = _words(
    "[بنايت]{0,2}دفع(?:و|وا)?", "[بيت]{0,3}قبل(?:و|وا)?", "مقبول(?:ه)?", "[بيت]{0,3}اخد(?:و|وا)?", "[بيت]{0,3}اخذ(?:و|وا)?", "[بيت]{0,3}مشي", "ماشي(?:ه)?",
    "[ابيت]{0,3}شتغل(?:و|ت)?", "شغال(?:ه)?", "صالح(?:ه)?", "[بنايت]{0,2}ستخدم", "[بنايت]{0,2}ستعمل", "متداول(?:ه)?",
    "pay(?:ing|ment|ments)?", "accept\\w*", "tak(?:e|es|en)", "work(?:s|ing)?", "valid", "use", "used",
)
_NEEDED = _words("[بنات]{0,2}جيب", "[بنات]{0,2}حمل", "[بنات]{0,2}اخد", "[بنات]{0,2}سحب", "bring", "carry", "withdraw", "need")
# "بدي مطعم بياخد بطاقة" looks for a restaurant, "المطاعم بتاخد بطاقة؟" asks about the card
_LOOKS_FOR_A_PLACE = re.compile(
    r"(?<!\S)و?(?:وين|فين|اين|بد(?:ي|نا)|دلني|دلوني|اقترح\S*|انصح\S*|بتنصح\S*|احسن|افضل|ارخص|where|find|best|suggest\S*|recommend\S*|looking|cheap\S*)(?!\S)"
)
_PRICE = re.compile(r"(?<!\S)و?(?:قديش|اديش|كم|بكم|سعر|اسعار|تكلفه|how much|price|cost)(?!\S)")
_NOT_A_FACT_HERE = _words(
    "[بيت]{0,3}كف(?:ي|و|يني|ينا|وني|ونا)", "ميزاني(?:ه|تي|تنا)", "budget", "enough", "انسرق\\S*", "سرق\\S*", "ضاع\\S*", "ضيع\\S*", "ضعت", "stole\\w*", "lost", "robbed",
    "مزور(?:ه)?", "fake", "counterfeit", "[ذد]هب(?:ي|يه)?", "رشادي", "gold", "dahab", "حوال(?:ه|ات)", "[h7]awala\\w*", "remittances?", "transfer\\w*",
)


def money_topics(words: str, *, other_topic: bool) -> List[MoneyTopic]:
    """What the message asks about money, or nothing. `words` are normalized and without punctuation."""
    text = words.replace("ة", "ه").strip()

    def says(*patterns: re.Pattern[str]) -> bool:
        return any(p.search(text) for p in patterns)

    if says(_NOT_A_FACT_HERE):
        return []
    pound, notes, taken = says(_POUND), says(_POUND, _CASH), says(_TAKEN)
    # "معي أوراق قديمة من 5000": the value says that these are banknotes, and "قديمة" is not about an old town
    old_notes = notes and says(_OLD) and says(_NOTE_VALUE)
    old_or_new = says(_OLD, _NEW)
    old_and_new = (
        says(_OLD_WITH_NEW, _ZEROS_GONE) or (notes and old_or_new) or (pound and says(_ZEROS)) or (says(_OLD) and says(_NEW) and says(_PAY))
    )
    paying = says(_CARD_OF_A_BANK, _FOREIGN, _IN_CASH) or (taken and says(_CARD))
    if says(_BLACK_MARKET):
        paying = True
    elif other_topic:
        if says(_LOOKS_FOR_A_PLACE, _PRICE) or not (taken or old_notes):
            return []
        old_and_new = old_and_new and (pound or paying or old_notes)
    else:
        paying = (
            paying or says(_CASH_MACHINE, _CHANGERS) or (notes and says(_EXCHANGE)) or (says(_PAY) and says(_HOW)) or (says(_CASH) and says(_NEEDED))
        )
        old_and_new = old_and_new or (pound and not paying and not says(_PRICE))
    return [*(["old_and_new_pound"] if old_and_new else []), *(["paying_and_exchange"] if paying else [])]


def asks_for_cards(words: str) -> bool:
    """True when a question about places to eat or stay also asks for one that takes cards: "بدي مطعم بياخد بطاقة"."""
    text = words.replace("ة", "ه").strip()
    return bool(_CARD_OF_A_BANK.search(text) or (_CARD.search(text) and _TAKEN.search(text)))
