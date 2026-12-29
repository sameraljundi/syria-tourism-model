"""Questions about whether to go somewhere at all: "بتنصحني سافر لدمشق هالأيام؟", "فيني روح عالرقة؟", "Should I cancel my trip?".

Sights would read as "yes, go", and the guide cannot see today's situation. So these questions get the same answer as "هل دمشق
آمنة؟". One word about anything else makes it another question: "فيني روح عحلب بالقطار؟" is about trains, "شو فيني زور بحلب؟"
about sights and "أحسن وقت لزيارة سوريا" about the seasons. That is why every word of the message has to be known here.
"""

from __future__ import annotations

import re
from typing import Collection, List, Optional


def _words(*patterns: str, before: str = "") -> re.Pattern[str]:
    return re.compile(rf"(?<!\S){before}(?:" + "|".join(patterns) + r")(?!\S)")


_THE = r"(?:و|ف)?(?:عال|بال|لل|هال|بهال|ال|ب|ل|ع)?"
# Asks for a decision about the trip, whatever the place
_DECIDES = _words(
    "[ابنيت]?(?:اجل|الغي|كنسل)", "تاجيل", "الغاء", "(?:و?لا|او) لا", "ولا بلا(?:ها)?", "(?:ولا|او) (?:ما \\S+|[ابن]{0,2}(?:ستني|اجل|الغي|كنسل|بطل))", "بكير", "فكره (?:منيحه|جيده|حلوه|سيئه)", "حكيم", "منطقي",
    "(?:is|be) it (?:a )?(?:good|bad|right|smart|sensible|wise) (?:idea|time|moment)", "(?:good|bad|smart|terrible|crazy) idea", "is (?:now|this|today) (?:a )?(?:good|bad|right) (?:time|moment)",
    "wise", "sensible", "cancel(?:l?ing)?", "postpon(?:e|ing)", "delay(?:ing)?", "or (?:not|wait|stay (?:home|at home))", "too (?:early|soon)", before="و?",
)
# Asks for advice about it
_ADVISES = _words(
    "[بتني]{0,3}نصح(?:و|ي)?(?:ن|ني|نا|ون|وني|ونا|يني|ينا)?", "نصيحت(?:ك|كن|كم)", "شو (?:رايك|رايكن|رايكم|قولك|قولتك|قولكن)", "ما رايك", "(?:من ال)?مناسب(?:ه)?", "هل [ان]?(?:روح|سافر|ذهب|زور)", "منيح(?:ه)?", "مشكله", "غلط", "معقول",
    "b?t?ns[ae]?[7h]\\w*", "should", "shall", "would you", "recommend(?:ed|able)?", "advi[sc]e", "advisable", "suggest", "what do you think(?: about| of)?", before="و?",
)
# Asks whether it is possible or allowed
_MAY = _words(
    "في(?:ني|نا|ك|كن|كم|ها|هم)", "[بنيت]{0,2}قدر(?:و)?", "[اني]?ستطيع", "ممكن(?:ه)?", "[يب]?مكن(?:ني|نا)?", "بيصير", "مسموح(?:ه)?", "ممنوع(?:ه)?", "مفتوح(?:ه)?",
    "fi+ni", "fi+yi", "ba2der", "mumkin", "can", "could", "may", "able", "allowed", "permitted", "possible", "open", before="و?",
)
_WORTH_IT = _words("[بيت]{0,2}ستاهل", "[بيت]{0,2}ستحق", "[بيت]{0,2}حرز", "worth(?:while)?")
_TRAVEL = _words("[ابنيتم]{0,2}سافر(?:وا?|ت|نا)?", "سفر(?:ي|تي|نا|تنا)?", "سياحه", "[iy]?safer", "travel(?:l?ing)?", "tourism", "fly(?:ing)?", before=_THE)
# "ممكن رحلة على تدمر؟" can ask for a program, "أجّل رحلتي على تدمر؟" cannot
_TRIP = _words("رحل(?:ه|تي|تنا)", "trip", "tour", "holidays?", "vacation", before=_THE)
_GO = _words(
    "[ابنيتم]{0,2}روح(?:وا?)?", "روحه", "رحت", "رحنا", "[ايتن]?ذهب(?:وا)?", "ذهاب", "[ابنيتم]{0,2}زور(?:وا?)?", "زرت", "زيار(?:ه|تي|تنا|ات)", "[ابنيت]?جي(?:وا?)?", "جيت", "جينا", "[ابنيتم]{0,2}نزل", "[ابنيتم]{0,2}طلع", "[ابنيتم]{0,2}فوت",
    "[iy]?rou?[7h]", "[iy]?zou?r", "go(?:ing)?", "visit(?:ing|ors)?", "com(?:e|ing)", "head(?:ing)?", before=_THE,
)
_NOW = _words(
    "هلا", "هلق", "هلء", "هالق", "الان", "حاليا", "(?:ال)?حالي(?:ه)?", "ب?هال(?:ايام|يومين|فتره|وقت|شهر|اسبوع|سنه|وضع|ظروف|صيف|شتا|شتويه|جمعه|سبت|خميس|ويكند|ويك اند|عطله|عيد)", "(?:ب|في )?هذ(?:ه|ا) (?:الايام|الفتره|الوقت|الظروف|الشهر)", "بعد", "لسا", "لسه",
    "hal2", "halla2?", "hala2", "now", "right now", "nowadays", "currently", "these days", "at (?:the|this) (?:moment|time|point)", "at present", "still", "this (?:week(?:end)?|month|year|winter|summer|spring|autumn)",
)
_LATER = _words(
    "اليوم", "بكرا", "بكره", "قريبا", "(?:ال)?(?:اسبوع|شهر|سنه) (?:الجاي(?:ه)?|القادم(?:ه)?|الجديد(?:ه)?)", "راس السنه", "ليل", "ليلا", "مسا", "at night", "tonight", "today", "tomorrow", "soon", "next (?:week|month|year)", before="(?:بال|ال|ب|ل)?",
)
_WITH = _words(
    "عيل(?:ه|تي|تنا)", "عايل(?:ه|تي|تنا)", "ولاد(?:ي|نا)?", "اولاد(?:ي|نا)?", "اطفال(?:ي|نا)?", "طفل(?:ي)?", "ابني", "بنتي", "مرتي", "زوجتي", "زوجي", "جوزي", "اهلي", "امي", "ابي", "ابوي", "رفقاتي", "رفيقي", "رفيقتي", "اصحابي",
    "لحال(?:ي|نا)", "لوحد(?:ي|نا)", "وحد(?:ي|نا)", "سا[يئ]ح(?:ه)?", "سياح", "سواح", "اجانب", "اجنبي(?:ه)?", "مغترب(?:ين)?", "حدا", "واحد", "ناس", "زوار", "بنت", "بنات", "صبيه", "نسوان", "نساء", "مرا", "امراه",
    "kids?", "child(?:ren)?", "baby", "family", "families", "wife", "husband", "parents", "mother", "father", "friends?", "alone", "solo", "tourists?", "foreigners?", "travell?ers?", "people", "someone", "anyone", "wom[ae]n", "girls?", before="(?:و|ف)?(?:لل|ال|ك|ل|مع )?",
)
_SMALL_WORDS = _words(
    "(?:ما|لا) (?:زالت?|[يت]زال)", "هل", "انو", "انه", "اني", "ان", "اذا", "ازا", "لو", "علي", "عل", "ع", "ل", "ب", "الي", "في", "مع", "معي", "معنا", "و", "او", "ولا", "ام", "لا", "ما", "انا", "نحنا", "نحن", "طيب", "والله", "يا", "تري", "شي", "هي", "هو", "كنت", "كون", "يكون", "بكون", "صار", "احسن ما",
    "لازم", "ضروري", "وقت", "الوقت", "فكره", "بدي", "بدنا", "ناوي", "ناويه", "[ابن]?اخ[دذ]", "[ابن]?جيب", "[ابن]?ستني", "انتظر", "استنا", "مرحبا", "اهلين", "مازال(?:ت)?", "من فضلك", "لو سمحت", "بليز", "شكرا",
    "3a", "3al", "3ala", "3", "la", "el", "al", "b", "bi", "i", "we", "you", "it", "me", "us", "they", "do", "does", "did", "would", "will", "is", "are", "am", "be", "if", "a", "an", "the", "to", "for", "in", "at", "with", "my", "our", "your", "there", "and", "or", "not", "please", "hi", "hello", "hey",
    "think", "consider(?:ing)?", "plan(?:ned|ning)", "tak(?:e|ing)", "bring(?:ing)?", "good", "ok", "okay", "time", "idea", "that", "wait", "still", "just", "really", "so", "about", "of", "on", "into", "yet", "want", "ll", "s", "m", "d", before="و?",
)
_TAKES_THERE = _words("[ابن]?اخ[دذ]", "take", "bring", "open", "مفتوح(?:ه)?", before="و?")
_COUNTRY = _words("سوري(?:ا|ه)", "syria", before=_THE)
_BEST_TIME = _words("(?:احسن|افضل|انسب|اي) (?:وقت|فتره|شهر|فصل|موسم)", "الوقت (?:المناسب|المثالي)", "best (?:time|month|season)", before=_THE)
# Longer expressions first, so that "good idea" is not left as "good" and "idea"
_KNOWN_WORDS = (_DECIDES, _ADVISES, _NOW, _LATER, _MAY, _WORTH_IT, _TRAVEL, _TRIP, _GO, _WITH, _TAKES_THERE, _COUNTRY, _SMALL_WORDS)


def asks_whether_to_go(
    words: str, *, governorate_words: Collection[str], town_words: Collection[str] = (), quarter_words: Collection[str] = ()
) -> Optional[List[str]]:
    """None when the message does not ask whether to go. Otherwise its words that are no place known so far: ["المرقب"] or [].

    `words` are normalized and without punctuation. The smaller the place, the clearer the question has to be: "فيني زور حلب؟"
    is about the trip, "Is Palmyra open?" about the site, and "بتنصحني روح عباب توما؟" about an evening out.
    """
    text = words.replace("ة", "ه").strip()

    def says(*patterns: re.Pattern[str]) -> bool:
        return any(p.search(text) for p in patterns)

    decides, advises, now = says(_DECIDES), says(_ADVISES), says(_NOW)
    goes = says(_TRAVEL, _GO, _TAKES_THERE) or (says(_TRIP) and (decides or now))
    if says(_BEST_TIME) or not goes or not (decides or advises or says(_MAY) or (now and says(_WORTH_IT))):
        return None
    left = text
    for known in _KNOWN_WORDS:
        left = " ".join(known.sub(" ", left).split())
    governorates, towns, quarters = ({w.replace("ة", "ه") for w in said} for said in (governorate_words, town_words, quarter_words))
    names = left.split()
    unknown = [w for w in names if w not in governorates | towns | quarters]
    if unknown:
        # "بتنصحني زور قلعة المرقب؟" asks what is worth seeing, "بتنصحني زور قلعة المرقب هلق؟" whether to go there now
        return unknown if len(unknown) <= 3 and (decides or (advises and now)) else None
    if decides or now:
        return [] if names or says(_COUNTRY, _TRAVEL, _TRIP) else None  # "بتنصحني سافر هالأيام؟" names no place
    if any(w in quarters for w in names) or (any(w not in governorates for w in names) and not advises):
        return None
    return [] if names or says(_COUNTRY) else None
