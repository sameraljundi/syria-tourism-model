"""Questions about whether to go somewhere at all: "بتنصحني سافر لدمشق هالأيام؟", "فيني روح عالرقة؟", "Should I cancel my trip?".

Sights would read as "yes, go", and the guide cannot see today's situation. So these questions get the same answer as "هل دمشق
آمنة؟". One word about anything else makes it another question: "فيني روح عحلب بالقطار؟" is about trains, "شو فيني زور بحلب؟"
about sights and "أحسن وقت لزيارة سوريا" about the seasons. That is why every word of the message has to be known here.

Whoever asks whether to cancel or to go ahead has said what the question is about, so then other words may stand beside it:
"تذكرتي لدمشق ما بترجع مصاري، بروح ولا لا؟".
"""

from __future__ import annotations

import re
from typing import Collection, List, Optional


def _words(*patterns: str, before: str = "") -> re.Pattern[str]:
    return re.compile(rf"(?<!\S){before}(?:" + "|".join(patterns) + r")(?!\S)")


_THE = r"(?:و|ف)?(?:عال|بال|لل|هال|بهال|ال|ب|ل|ع)?"
_CANCEL = ("[ابنيتم]{0,2}(?:اجل|[وؤ]جل|كنسل)(?:وا?|ها|ه)?", "(?!انلغي)[ابنيتم]{0,2}ا?لغي(?:ها|ه)?", "[يت]{1,2}لغوا?", "تاجيل", "الغاء")
# Asks for a decision about the trip, whatever the place
_DECIDES = _words(
    *_CANCEL, "(?:و?لا|او) لا", "ولا بلا(?:ها)?", "(?:ولا|او) (?:ما \\S+|[ابن]{0,2}(?:ستني|اجل|الغي|كنسل|بطل))", "بكير", "فكره (?:منيحه|جيده|حلوه|سيئه)", "حكيم", "منطقي",
    "(?:is|be) it (?:a )?(?:good|bad|right|smart|sensible|wise) (?:idea|time|moment)", "(?:good|bad|smart|terrible|crazy) idea", "is (?:now|this|today) (?:a )?(?:good|bad|right) (?:time|moment)",
    "wise", "sensible", "cancel(?:l?ing)?", "postpon(?:e|ing)", "delay(?:ing)?", "or (?:not|wait|stay (?:home|at home))", "too (?:early|soon)", before="و?",
)
# Asks for advice about it
_ADVISES = _words(
    "[بتني]{0,3}نصح(?:و|ي)?(?:ن|ني|نا|ون|وني|ونا|يني|ينا|هم|هن|ها|ه)?", "برا(?:يك|يكن|يكم)", "(?:في|ما في|شو) داعي", "نصيحت(?:ك|كن|كم)", "شو (?:رايك|رايكن|رايكم|قولك|قولتك|قولكن)", "ما رايك", "(?:من ال)?مناسب(?:ه)?", "هل [ان]?(?:روح|سافر|ذهب|زور)", "منيح(?:ه)?", "مشكله", "غلط", "معقول",
    "should", "shall", "would you", "recommend(?:ed|able)?", "advi[sc]e", "advisable", "suggest", "what do you think(?: about| of)?", before="و?",
)
# Asks whether it is possible or allowed
_MAY = _words(
    "في(?:ني|نا|ك|كن|كم|ها|هم)", "[بنيت]{0,2}قدر(?:و)?", "[اني]?ستطيع", "ممكن(?:ه)?", "[يب]?مكن(?:ني|نا)?", "بيصير", "مسموح(?:ه)?", "ممنوع(?:ه)?", "مفتوح(?:ه)?",
    "فيي", "can", "could", "may", "able", "allowed", "permitted", "possible", "open", before="و?",
)
_WORTH_IT = _words("[بيت]{0,2}ستاهل", "[بيت]{0,2}ستحق", "[بيت]{0,2}حرز", "worth(?:while)?")
_TRAVEL = _words("[ابنيتم]{0,2}سافر(?:وا?|ت|نا)?", "سفر(?:ي|تي|نا|تنا)?", "سياحه", "travel(?:l?ing)?", "tourism", "fly(?:ing)?", before=_THE)
# "ممكن رحلة على تدمر؟" can ask for a program, "أجّل رحلتي على تدمر؟" cannot
_TRIP = _words("رحل(?:ه|تي|تنا)", "شهر (?:ال)?عسل(?:ي|نا)?", "trip", "honeymoon", "tour", "holidays?", "vacation", before=_THE)
_GO = _words(
    "[ابنيتم]{0,2}روح(?:وا?)?", "روحه", "رحت", "رحنا", "رايح(?:ه|ين)?", "جاي(?:ه|ين)?", "نازل(?:ه|ين)?", "طالع(?:ه|ين)?", "[ابنيتم]{0,2}رجع(?:وا?)?", "[ايتن]?ذهب(?:وا)?", "ذهاب", "[ابنيتم]{0,2}زور(?:وا?)?", "زرت", "زيار(?:ه|تي|تنا|ات)", "[ابنيت]?جي(?:وا?)?", "جيت", "جينا", "[ابنيتم]{0,2}نزل(?:وا?)?", "[ابنيتم]{0,2}طلع(?:وا?)?", "[ابنيتم]{0,2}فوت(?:وا?)?",
    "go(?:ing)?", "visit(?:ing|ors)?", "com(?:e|ing)", "head(?:ing)?", "leav(?:e|ing)", "return(?:ing)?", before=_THE,
)
_SOME_TIME = r"(?:\S+ )?(?:يوم(?:ين)?|اسبوع(?:ين)?|شهر(?:ين)?|سنه|سنتين|سنين|سنوات|ايام|اسابيع|شهور|اشهر)"
_NOW = _words(
    "هلا", "هلق", "هلء", "هالق", "الان", "حاليا", "(?:ال)?حالي(?:ه)?", "ب?هال(?:ايام|يومين|فتره|وقت|شهر|اسبوع|سنه|وضع|ظروف|صيف|شتا|شتويه|جمعه|سبت|خميس|ويكند|ويك اند|عطله|عيد)", "(?:ب|في )?هذ(?:ه|ا) (?:الايام|الفتره|الوقت|الظروف|الشهر)", rf"بعد(?! {_SOME_TIME})", "لسا", "لسه",
    "now", "right now", "nowadays", "currently", "these days", "at (?:the|this) (?:moment|time|point)", "at present", "still", "this (?:week(?:end)?|month|year|winter|summer|spring|autumn)",
)
_LATER = _words(
    rf"(?:بعد|خلال) {_SOME_TIME}", "(?:in|after) (?:\\S+ )?(?:days?|weeks?|months?|years?)", "اليوم", "بكرا", "بكره", "قريبا", "(?:ال)?(?:اسبوع|شهر|سنه) (?:الجاي(?:ه)?|القادم(?:ه)?|الجديد(?:ه)?)", "راس السنه", "ليل", "ليلا", "مسا", "at night", "tonight", "today", "tomorrow", "soon", "next (?:week|month|year)", before="(?:بال|ال|ب|ل)?",
)
_WITH = _words(
    "عيل(?:ه|تي|تنا)", "عايل(?:ه|تي|تنا)", "ولاد(?:ي|نا)?", "اولاد(?:ي|نا)?", "اطفال(?:ي|نا)?", "طفل(?:ي)?", "ابني", "بنتي", "مرتي", "زوجتي", "زوجي", "جوزي", "اهلي", "امي", "ابي", "ابوي", "رفقاتي", "رفيقي", "رفيقتي", "اصحابي",
    "لحال(?:ي|نا)", "لوحد(?:ي|نا)", "وحد(?:ي|نا)", "سا[يئ]ح(?:ه)?", "سياح", "سواح", "اجانب", "اجنبي(?:ه)?", "مغترب(?:ين)?", "حدا", "واحد", "ناس", "زوار", "بنت", "بنات", "صبيه", "نسوان", "نساء", "مرا", "امراه",
    "kids?", "child(?:ren)?", "baby", "family", "families", "wife", "husband", "parents", "mother", "father", "friends?", "alone", "solo", "tourists?", "foreigners?", "travell?ers?", "people", "someone", "anyone", "wom[ae]n", "girls?", before="(?:و|ف)?(?:لل|ال|ك|ل|مع )?",
)
_SMALL_WORDS = _words(
    "(?:ما|لا) (?:زالت?|[يت]زال)", "هل", "انو", "انه", "اني", "ان", "اذا", "ازا", "لو", "علي", "عل", "ع", "ل", "ب", "الي", "في", "مع", "معي", "معنا", "و", "او", "ولا", "ام", "لا", "ما", "انا", "نحنا", "نحن", "طيب", "والله", "يا", "تري", "شي", "هي", "هو", "كنت", "كون", "يكون", "بكون", "صار", "احسن ما",
    "لازم", "ضروري", "وقت", "الوقت", "فكره", "بد(?:ي|نا|هم|هن|ها|ه|و)", "ناوي", "ناويه", "[ابن]?اخ[دذ]", "[ابن]?جيب", "[ابن]?ستني", "انتظر", "استنا", "مرحبا", "اهلين", "مازال(?:ت)?", "من فضلك", "لو سمحت", "بليز", "شكرا",
    "i", "we", "you", "it", "me", "us", "they", "do", "does", "did", "would", "will", "is", "are", "am", "be", "if", "a", "an", "the", "to", "for", "in", "at", "with", "my", "our", "your", "there", "and", "or", "not", "please", "hi", "hello", "hey",
    "think", "consider(?:ing)?", "plan(?:ned|ning)", "tak(?:e|ing)", "bring(?:ing)?", "good", "ok", "okay", "time", "idea", "that", "wait", "still", "just", "really", "so", "about", "of", "on", "into", "yet", "wants?", "ll", "ve", "s", "m", "d", before="و?",
)
_TAKES_THERE = _words("[ابن]?اخ[دذ]", "take", "bring", "open", "مفتوح(?:ه)?", before="و?")
# Has already booked, or decides between going and staying
_BOOKED = _words(
    "[ابن]?حجز(?:ي|نا|ت|ها|ه|ات)?", "حاجز(?:ه|ين)?", "محجوز(?:ه|ين)?", "حجوزات", "تذاكر(?:ي|نا)?", "تذكر(?:ه|تي|تنا|تين)", "تيكيت", "طيار(?:ه|تي|تنا)", "طيران(?:ي|نا)?",
    "book(?:ed|ing|ings)", "reserv(?:ed|ation|ations)", "tickets?", "flights?", before=_THE,
)
_CANCELS = _words(
    *_CANCEL, "[ابنيتم]{0,2}كمل(?:وا?)? (?:(?:ب|ال)?(?:رحل|سفر)\\S*|ولا|او)",
    "cancel(?:l?ing)?", "postpon(?:e|ing)", "delay(?:ing)? (?:my|our|the|it)", "resched\\w+", "call(?:ing)? (?:it )?off", "change (?:my|our|the) (?:plans?|trip|dates?|flights?|tickets?|bookings?)", "better (?:to |if (?:i|we) )?wait",
    "keep (?:my|our|the) (?:plans?|trip|flights?|tickets?|bookings?|reservations?)", before="و?",
)
_STILL_GO = _words("still (?:go|come|travel|visit|fly)", "go ahead", before="")
_GO_OR_NOT = re.compile(
    r"(?<!\S)(?:[ابنم]{0,2}(?:روح|سافر|طلع|نزل|جي|زور|رجع|حجز)|رايح(?:ه|ين)?|نازل(?:ه|ين)?|طالع(?:ه|ين)?|مسافر(?:ه|ين)?|go|travel|visit|come|fly) (?:\S+ ){0,6}"
    r"(?:(?:ولا|او|ام) (?:لا|لاء|بلا(?:ها)?|عادي|تمام|احسن|[ابنم]{0,2}(?:ستني|ضل|بقي|رجع|خسر\S*))|or (?:not|wait|stay))(?!\S)"
)
# "شو بتنصحوني، أروح ولا لأ؟" asks for a yes or no, "كيف بلغي رحلتي؟" for something else
_ASKS_WHAT_TO_DO = re.compile(
    r"(?<!\S)(?:شو|ايش|ماذا|بماذا) (?=[بتني]{0,3}نصح|[اب]?عمل|[ان]?فعل|احسن|را|قول)|(?<!\S)what (?:do|would|can|should) (?:you|i|we) (?:advise|suggest|recommend|think|do)(?!\S)"
)
_ASKS_FOR_MORE = _words(
    "كيف", "شلون", "وين", "فين", "اين", "شو", "ايش", "ماذا", "قديش", "اديش", "كم", "امتي", "ايمتي", "ايمت", "متي", "مين", "ليش", "مجان\\S*", "رسوم", "غرام\\S*",
    "how", "where", "what", "when", "which", "who", "why", "free", "fees?", "refund\\w*", "penalty", "charges?", "policy", before="و?",
)
_WANTS = _words("بد(?:ي|نا)", "في(?:ني|نا)", "[بن]?قدر", "ممكن", "[يب]?مكن(?:ني|نا)?", "بيصير", "can", "could", "may", "want", "possible", "allowed", before="و?")
_COUNTRY = _words("سوري(?:ا|ه)", "syria", before=_THE)
_BEST_TIME = _words("(?:احسن|افضل|انسب|اي) (?:وقت|فتره|شهر|فصل|موسم)", "الوقت (?:المناسب|المثالي)", "best (?:time|month|season)", before=_THE)
# Longer expressions first, so that "good idea" is not left as "good" and "idea"
_KNOWN_WORDS = (_DECIDES, _ADVISES, _LATER, _NOW, _MAY, _WORTH_IT, _TRAVEL, _TRIP, _GO, _WITH, _TAKES_THERE, _COUNTRY, _SMALL_WORDS)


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
    governorates, towns, quarters = ({w.replace("ة", "ه") for w in said} for said in (governorate_words, town_words, quarter_words))
    left = text
    for known in _KNOWN_WORDS:
        left = " ".join(known.sub(" ", left).split())
    names = left.split()
    go_or_not = says(_GO_OR_NOT) or (advises and says(_STILL_GO))
    keep_or_cancel = says(_CANCELS) and says(_TRAVEL, _TRIP, _GO, _BOOKED) and (advises or not says(_WANTS))
    if (go_or_not or keep_or_cancel) and not _ASKS_FOR_MORE.search(_ASKS_WHAT_TO_DO.sub(" ", text)):
        if says(_COUNTRY) or not (governorates | towns).isdisjoint(text.split()):
            return []
        if says(_TRAVEL, _TRIP) and not names:
            return []
    goes = says(_TRAVEL, _GO, _TAKES_THERE) or (says(_TRIP) and (decides or now))
    if says(_BEST_TIME) or not goes or not (decides or advises or says(_MAY) or (now and says(_WORTH_IT))):
        return None
    unknown = [w for w in names if w not in governorates | towns | quarters]
    if unknown:
        # "بتنصحني زور قلعة المرقب؟" asks what is worth seeing, "بتنصحني زور قلعة المرقب هلق؟" whether to go there now
        return unknown if len(unknown) <= 3 and (decides or (advises and now)) and says(_TRAVEL, _TRIP, _GO) else None
    if decides or now:
        return [] if names or says(_COUNTRY, _TRAVEL, _TRIP) else None  # "بتنصحني سافر هالأيام؟" names no place
    if any(w in quarters for w in names) or (any(w not in governorates for w in names) and not advises):
        return None
    return [] if names or says(_COUNTRY) else None
