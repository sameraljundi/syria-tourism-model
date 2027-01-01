"""Questions about the sights of the whole country: "what to see in Syria?", "وين روح بسوريا؟", "مواقع اليونسكو"."""

from __future__ import annotations

import re
from typing import Collection

from core.nlu.only_asks import words_left

_BEFORE = r"(?:و|ف)?(?:عال|بال|لل|هال|ال|ب|ل|ع)?"


def _words(*patterns: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\S){_BEFORE}(?:" + "|".join(patterns) + r")(?!\S)")


_SYRIA = _words("سوريا", "سوريه", "syria", "country", "البلد")
_WORLD_HERITAGE = _words("يونسكو", "unesco", "تراث العالمي", "world heritage")
_NOT_YET_LISTED = _words("مؤقت(?:ه)?", "tentative", "ترشيح", "مرشح(?:ه)?", "خطر", "danger")
_WHERE_TO_GO = _words(
    "وين (?:[ناتي]?روح(?:و|وا)?|[ناتي]?زور(?:و|وا)?|ابدا|بلش|نبلش)", "شو (?:في|فيه|في شي|بشوف|نشوف|بنشوف|شوف|بزور|نزور|زور|بتنصحني|بتنصحونا|بتنصحنا)", "بشو (?:مشهوره|بتشتهر)", "شو بتشتهر",
    "[ابن]?زور", "زياره", "اماكن", "مكان", "معالم", "معلم", "مواقع", "اثار", "سياحي(?:ه)?", "احكيلي عن", "خبرني عن",
    "where (?:should|can|could|do|shall|to)", "what (?:to|can|should|could|shall|is there|are the)", "(?:to|i|we) (?:see|visit|do|go)", "visiting", "places?", "sights?", "sites?", "attractions?", "landmarks?",
    "destinations?", "highlights", "things to do", "famous for", "known for", "about syria", "first time", "anything to see",
)
# What to bring, when to come and how to get there are other questions
_ANOTHER_QUESTION = _words(
    "متي", "امتي", "ايمت", "وقت", "طقس", "كيف", "[اق]ديش", "قد ايش", "كم", "بكم", "كلفه", "سعر", "رخيص(?:ه)?", "احضر", "جيب", "معي", "البس", "بلبس", "لبس", "اكل", "اخبار", "صاير(?:ه)?", "[ابع]?يصير", "صار", "مسكر(?:ه)?", "شارع", "لغه", "عمله", "رحله", "يوم", "ايام", "اسبوع", "ليش", "مين",
    "when", "(?<!first )time", "weather", "how to", "how do", "how can", "how much", "how many", "happening", "going on", "happened", "closed", "cost", "cheap", "wear", "pack", "bring", "need", "eat", "drink", "buy", "news", "language", "currency", "days?", "weeks?", "itinerary", "why", "who",
)
# "شو ما لازم زور؟" must not be told to go to Palmyra
_WHAT_TO_AVOID = _words("(?:ما|مو|مش|لا) (?:لازم|ضروري|بتنصح|بتنصحني|بينصح|ينصح|ينزار|بينزار|[ات]?زور|[ات]?روح)", "[ابن]?تجنب", "[ات]?بعد عن", "(?:not|never) (?:to|go|visit|see|do)", "avoid", "shouldnt", "should not", "skip")
# "is it a UNESCO site?" is about the place of the conversation
_ONE_PLACE = _words("it", "this", "that", "(?<!شو )(?<!ما )(?:هو|هي)", "هاد", "هاي", "هذا", "هذه", "هالمكان")
_HOW_MANY_SITES = _words("كم (?:موقع|مواقع|موقعا)", "how many")
_RUINS = _words("اثار", "اثري(?:ه)?", "تاريخي(?:ه)?", "ruins?", "archaeolog(?:y|ical)", "histor(?:y|ic|ical)", "old", "ancient", "heritage")
_SAYS_NO_MORE = frozenset({
    "مواقع", "موقع", "المواقع", "الموقع", "اليونسكو", "يونسكو", "التراث", "تراث", "العالمي", "عالمي", "قائمة", "القائمة", "لائحة", "مسجل", "مسجلة", "المسجلة", "الاثرية", "اثرية", "اثار", "الاثار", "الاثري", "اجمل", "احلي",
    "الست", "الستة", "ستة", "unesco", "sites", "site", "world", "heritage", "list", "listed", "inscribed", "archaeological", "historic", "historical", "ancient", "attractions", "sights", "landmarks", "highlights",
    "destinations", "anything", "never", "been", "start", "top", "10", "five", "ten", "5", "6", "six", "official", "all",
})


def asks_for_world_heritage(words: str, subject_tokens: Collection[str]) -> bool:
    """`words` are normalized and without punctuation. Not "هل النواعير يونسكو؟", which is about one place."""
    text = words.replace("ة", "ه")
    another = any(p.search(text) for p in (_NOT_YET_LISTED, _WHAT_TO_AVOID, _ONE_PLACE)) or _ANOTHER_QUESTION.search(_HOW_MANY_SITES.sub(" ", text))
    return bool(_WORLD_HERITAGE.search(text)) and not another and _SAYS_NO_MORE.issuperset(subject_tokens)


def leaves_nothing_of_the_list(unwanted: str) -> bool:
    """ "ما بحب الآثار، وين روح بسوريا؟": all the sites of the list are ruins, although not each is called so."""
    text = unwanted.replace("ة", "ه")
    return bool(_WORLD_HERITAGE.search(text) or _RUINS.search(text))


def names_no_place(words: str) -> bool:
    """ "وين روح؟" means the city of the conversation, if there is one."""
    return not _SYRIA.search(words.replace("ة", "ه"))


def asks_what_to_see_in_syria(words: str, subject_tokens: Collection[str]) -> bool:
    text = words.replace("ة", "ه")
    return bool(
        (_WHERE_TO_GO.search(text) and _SYRIA.search(text) or text.strip() in _NO_PLACE_AT_ALL)
        and not _ANOTHER_QUESTION.search(text) and not _WHAT_TO_AVOID.search(text) and _SAYS_NO_MORE.issuperset(subject_tokens)
    )


_NO_PLACE_AT_ALL = frozenset({"وين اروح", "وين روح", "وين نروح", "وين بروح", "where should i go", "where to go", "where should we go", "اماكن سياحيه", "الاماكن السياحيه", "tourist attractions", "اهم الاماكن السياحيه", "سوريا", "سوريه", "syria"})


# "ما زرت سوريا من قبل، شو بشوف؟" says who asks, as "أول مرة بزور سوريا" does. "ما شفت ولادي" and "I have not been well" do not
_NEVER_HERE = re.compile(
    r"(?<!\S)(?:(?:ب|و)?(?:عمري|عمرنا|حياتي) )?(?:لس[اه] )?(?:ما|ولا مر[هة]) (?:زرت|زرنا|رحت|رحنا|جيت|جينا|اجيت|اجينا)(?!\S| من (?!قبل))"  # "ما رحنا من حلب": they are still there
    r"|(?<!\S)(?:(?:ب|و)?(?:عمري|عمرنا) )?ما (?:كنت|كنا)(?= .*(?<!\S)من قبل(?!\S))"
    r"|\b(?:(?:i|we|it s|it is) )?(?:have |had |has |ve )?(?:never|not|n t|haven t|hasn t|haven't|hasn't) (?:ever )?(?:been (?=to\b|in\b|here\b|there\b)|visited\b)", re.I
)
_BEFORE_NOW = re.compile(r"(?<!\S)(?:(?:من )?قبل|بنوب|بالمر[هة]|ابدا|بحياتي|before|yet|ever)(?!\S)", re.I)


def is_first_visit(text: str, also_known: Collection[str]) -> bool:
    """False if the message says more: "ما زرت حلب من قبل وما عم اقدر اطلع" comes from somebody who cannot get out."""
    return bool(_NEVER_HERE.search(text)) and not words_left(without_first_visit(text), also_known)


def without_first_visit(text: str) -> str:
    return _BEFORE_NOW.sub(" ", _NEVER_HERE.sub(" ", text))
