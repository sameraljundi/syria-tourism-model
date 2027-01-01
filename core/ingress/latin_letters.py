"""Arabic written in Latin letters: "btens7ni rou7 3a 7alab?" becomes "بتنصحني روح عحلب؟", so that every later rule reads it.

No spelling is listed here. Each word is compared, letter by letter, with the Arabic words that the rules know. A word that is
none of them stays as it was typed, and so does every message in English, French or Turkish.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Dict, FrozenSet, Iterable, List, Optional, Set, Tuple

from core.ingress.english_words import is_english_word
from core.safety.emergency import detect_emergency, rule_words
from search_geo.arabic_normalizer import KNOWN_PROCLITIC_TARGETS, normalize_arabic

# How a sound is written, with a small cost for the less usual ways. "" is the sound that nobody writes
_LETTERS: Dict[str, Dict[str, float]] = {
    "a": {"ا": 0.04, "ة": 0, "ه": 0.2, "ي": 0.35, "ع": 0.5, "ق": 0.5, "": 0.06}, "e": {"ي": 0.15, "ا": 0.2, "ة": 0, "ه": 0.2, "ع": 0.5, "": 0.1},
    "i": {"ي": 0, "ا": 0.3, "ة": 0.2, "ع": 0.6, "": 0.1}, "o": {"و": 0, "ا": 0.4, "ع": 0.6, "": 0.15}, "u": {"و": 0, "ا": 0.4, "ع": 0.6, "": 0.15},
    "ee": {"ي": 0, "": 0.5}, "ei": {"ي": 0, "": 0.5}, "ai": {"ي": 0, "": 0.5}, "ay": {"ي": 0, "": 0.5}, "ey": {"ي": 0, "": 0.5}, "ie": {"ي": 0, "": 0.4}, "ii": {"ي": 0},
    "oo": {"و": 0, "": 0.5}, "ou": {"و": 0, "": 0.3}, "aw": {"و": 0}, "au": {"و": 0}, "aa": {"ا": 0, "ع": 0.3, "": 0.4}, "y": {"ي": 0, "": 0.3}, "w": {"و": 0, "": 0.6},
    "2": {"ق": 0, "ء": 0, "ا": 0, "": 0.3}, "3": {"ع": 0}, "5": {"خ": 0}, "6": {"ط": 0}, "7": {"ح": 0}, "8": {"غ": 0, "ق": 0.1}, "9": {"ص": 0, "ق": 0.1},
    "b": {"ب": 0}, "p": {"ب": 0}, "t": {"ت": 0, "ط": 0.1, "ث": 0.2, "ة": 0.1, "ذ": 0.3}, "th": {"ث": 0, "ت": 0.2, "ذ": 0.2}, "j": {"ج": 0}, "g": {"غ": 0.1, "ج": 0.2, "ق": 0.2},
    "h": {"ه": 0, "ح": 0.15, "ة": 0, "": 0.3}, "kh": {"خ": 0}, "gh": {"غ": 0}, "sh": {"ش": 0}, "ch": {"ش": 0.05, "ك": 0.4}, "d": {"د": 0, "ض": 0.1, "ذ": 0.15, "ظ": 0.3}, "dh": {"ذ": 0, "ض": 0.05, "ظ": 0.1},
    "z": {"ز": 0, "ذ": 0.1, "ظ": 0.1, "ض": 0.3}, "r": {"ر": 0}, "s": {"س": 0, "ص": 0.1, "ث": 0.1, "ز": 0.15}, "f": {"ف": 0}, "v": {"ف": 0}, "q": {"ق": 0}, "k": {"ك": 0, "ق": 0.25, "خ": 0.5}, "c": {"ك": 0.1, "س": 0.2},
    "l": {"ل": 0}, "m": {"م": 0}, "n": {"ن": 0},
}
# What it costs when the Arabic letter is not written: "mataam" has no ع, "7alab" no vowels to miss
_NOT_WRITTEN = {"ا": 0.4, "و": 0.6, "ي": 0.6, "ة": 0.3, "ه": 0.5, "ع": 0.5, "ء": 0.1, "ق": 0.6}
_SOUND_RE = re.compile("a(?=yy|y[aeiou])|" + "|".join(sorted(map(re.escape, _LETTERS), key=len, reverse=True)))
_TOO_FAR = 9.0
_CLOSE = 0.16

# Particles: too short to compare. Those that Arabic writes together with the next word end in "-"
_PARTICLES = {
    "b": "ب-", "bi": "ب-", "be": "ب-", "bl": "بال-", "bel": "بال-", "bil": "بال-", "bal": "بال-", "bll": "بال-", "3": "ع-", "3a": "ع-", "3al": "عال-", "3l": "عال-", "3al2": "عال-", "a3": "ع-", "3ala": "على", "ala": "على", "3an": "عن",
    "el": "ال-", "al": "ال-", "il": "ال-", "l": "ال-", "la": "ل-", "lal": "لل-", "lel": "لل-", "lil": "لل-", "hal": "هال-", "w": "و-", "wl": "وال-", "wel": "وال-", "wil": "وال-", "wa": "و-", "ou": "و-", "bhal": "بهال-", "3hal": "عهال-",
    "mn": "من", "men": "من", "min": "من", "mnl": "من ال-", "mnel": "من ال-", "fi": "في", "fe": "في", "fee": "في", "fii": "في", "bl2": "بال-", "ma": "ما", "ya": "يا", "la2": "لا", "la2a": "لا", "aw": "او", "eh": "ايه", "3am": "عم", "ra7": "رح", "law": "لو", "lw": "لو", "iza": "اذا", "eza": "اذا", "2iza": "اذا",
}
_JOINED = ("bil", "bel", "bl", "3al", "3l", "wel", "wl", "hal", "lal", "lel", "el", "al", "il", "3a", "bi", "b", "l", "w")
_SUN_LETTER_RE = re.compile(r"[aei](?:sh(?=sh)|([tdrzsn])(?=\1))")
# Words that make a message out of names. "mat3am b 7alab" and "2al3et 7alab maftou7a?" say something, "2al3et 7alab" is only a name.
# One of the first list is enough, because few names sound like them
_ASKING = """
شو ايش وين فين كيف شلون سمحت سمحتو قديش اديش قديه كم ايمتى امتى ليش مين هل هلق هلأ هلا هالايام حاليا بكرا مبارح لسا
بدي بدنا بدك بدو فيني فيي فينا فيك ممكن لازم مسموح ممنوع مشكلة عندي عندنا عنا معي معنا ولا اذا انا نحنا هون هنيك مرحبا شكرا بليز كتير شوي منيح منيحة احلى احسن اقرب قريب قريبة بعيد بعيدة مفتوح مفتوحة مسكر مسكرة تقريبا
امن امنة امان الوضع الاوضاع خطر خطرة خطير خطيرة خايف خايفة بخوف مشاكل الغام صار صاير عم رح بيصير نصيحة رايك بيعني معناها معناه رحت رحنا زرت زرنا جيت جينا رحلتي رحلتنا سفري حجزي حجزت حاجز حاجزين تذكرتي طيارتي الغيها بلغيها اجلها باجلها مسافر مسافرين رايح رايحة رايحين جاي جايين نازل رقم ارقام سعر اسعار سيارة نضيف نضيفة رخيص رخيصة مطاعم فنادق متاحف قلاع اسواق محلات حلويات كنائس جوامع معالم اثار
"""
_TELLING = """
مرتي زوجتي زوجي جوزي ابني بنتي ولدي ولادي عيلتي امي ابي بابا ماما اخي اختي رفيقي رفقاتي لحالي لوحدي ساعدوني ساعدني النجدة نجدة حريق نزيف وقعت وقع انكسر مات اغمى دم وجع صدري قلبي بلع بلعت شرب مريض مريضة عضني لدغني لدغتني انسرق سرقوني سرقولي سرقو ضايع ضايعة ضعت خطف خطفوا واعي وعي بكم عطيني عندو عندها عنده ساعدونا الحقوني يلحقني بيلحقني يلاحقني لحقوني ضربوني ضربني يضربني هددني يهددني هجموا سرقوا سرق سرقة جوازي حرامي سكين غرق غرقان يغرق
نار دخان ولعت ولع احترق يحترق انحرقت محروق غاز انفجار انفجر قذيفة قنبلة يختنق مخنوق مخنوقة شرقان نوبة قلبية جلطة سكتة غيبوبة الوعي دايخ دايخة داخ انجرح جرح ينزف عرق يعرق ماسك ماسكو عضني فقد مسلحين رجال كلب شنطة شنطتي غريب غريبة لقيت غرقت عقرب حية قرصني قرصتني عضتني لسعني لسعتني دعسني دعستو دعستني هجم مسدس سكينة يحرق ضاع ضاعت انجرح انجرحت سممني تسممنا استفرغ يستفرغ يتشنج انكسرت وقعنا ايدي رجلي راسي بطني ضهري عيني ماما بابا حامل حبلى تولد انتحر حالي موت اموت بيموت يموت
"""
_TELLING_PARTICLES = {"b", "bl", "3a", "mn", "fi", "3am", "la2"}
# Other words of the questions, beside those of the travel lexicons
_EVERYDAY = """
اي اليوم الليلة ليل بالليل صباح الصبح مسا الجمعة السبت الاحد اسبوع شهر سنة يوم يومين ايام ساعة الان الجاي بعد قبل انت هو هي هاد هدول يلي اللي اهلا سلام طيب حلو حلوة افضل غالي كبير صغير مشهور مشهورة قديم قديمة القديمة جديد جديدة مغلق مجاني اغلى منك فات قصة تاريخ مواعيد مواقيت الدوام وطني الوطني معنى يعني شي حدا كل كلشي اكتر اقل غير تاني تانية اول اخر
ارض حقل جسم تاريخي تاريخية عن على من الى في مع بدون بلا امين الامن لغم مخلفات حرب قصف اشتباكات يصير اخبار فكرة مناسب ضروري كلمة تكرم عينك لائحة قائمة يونسكو دليل سياحي صابون غار كرمال مشان منشان عيد رمضان حفلات فعاليات
رحلة سفر سفرة حجز تذكرة طيارة طيران زيارة سياحة سياح سايح سوريا سورية بلد البلد مدينة قرية منطقة حارة حي شارع ساحة طريق مطار محطة كراج باص بولمان سرفيس تكسي قطار
مطعم اكل اكلة اكلات طعام غدا عشا فطور قهوة شاي مي مية شاورما فلافل كباب كبة بوظة سمك مشاوي فندق اوتيل غرفة اوضة نوم مكان محل سوق متحف قلعة جامع اموي كنيسة دير حمام اثرية بحر شط جبل نهر طبيعة حديقة مسرح حفلة موسيقا سهرة سهر هدية هدايا ريحة شقة بطارية فترة وقت تحت فوق جنب جسر صورة صور غاب ظروف جيران غرض ناعورة نواعير ضيعة ضيع مسبح بهارات توما شرقي كارد شوفير غروب نباتي
المانية فرنسية بريطانية امريكية كندية تركية لبنانية سعودية روسية مصاري فلوس ليرة ليرات دولار يورو كرت كرتا بطاقة فيزا صراف رخص اتفاق عداد تلفون جزدان جزداني لابتوب موبايل شباك باب درج شكوى لبيك سفارة شرطة اسعاف طوارئ دكتور مشفى صيدلية مستشفى دوا ولاد عيلة اهلي ابوي بنت بنات حادث ضغط سكري حرارة تسمم عضو جواز عربي عربية برنامج خطة عائلة عائلي
"""
# Verbs in every person: "روح" also gives "بروح", "منروح", "بتروح", "روحوا"
_VERBS = "روح صير سافر زور نام اكل وصل قدر شوف عمل تعمل صرف دفع شرب اخد اخذ شتكي نزل طلع فوت جي رجع الغي لغي اجل كنسل كمل ستنى خاف نصحني نصحوني نصحونا نصح سكن ضل بقى قضي مشي تمشى قبل حجز لاقي عرف حكي سبح لبس شتري بعد سكر فتح ركب جيب سمع لحق دور فكر حس صور تغدى تعشى فطر سهر عطي دل عرفني احتاج لزم تنفس نزف حرك تحرك رد صحى توجع".split()
_COMMANDS = "عطيني دلني دلوني عرفني خبرني احكيلي قولي قلي اقترح اقترحلي رتبلي نظملي ساعدني انصحني انصحوني".split()

# Common words of the other languages that travelers write in
_OTHER_LANGUAGES = frozenset("""
the is are am was were be been do does did have has had can could may might should would will shall must need want like a an and or but not no yes of in on at to for from with by about near around into my your our their his her its me you we they he she it i
this that these those there here what where when which who why how much many any some all best good open closed today tomorrow now safe go visit see get find tell show give take book please thanks hello hi me us trip travel road day days night old new main hall dish meat bread white blue lake bay hill station street rose land fire lost sick call bank card car bus sea fish tea film club spring ride walk men man women woman son help
le les des du de un une et est sont dans avec pour sur que qui quel quelle quels quelles ou au aux je nous vous il elle ce cette pas plus bonjour merci comment combien manger voyage ville
ve bir bu ne mi mu var yok icin nerede nasil hangi kac nedir ile en gezi sehir merhaba tesekkurler
ich wie wo der die das und oder nicht von nach mit ein eine einen kann wir sie komme kommt gibt bitte danke ik hoe waar een naar het van wat kost
como donde esta para una quiero gracias come dove sono vorrei grazie onde quero
""".split())
MIXED_WORD_RE = re.compile(r"(?=[a-z]*[235679])(?!\d+(?:st|nd|rd|th|km|kms|m|cm|kg|g|h|hr|hrs|min|mins|pm|am|star|stars|d|k|x|usd|eur|syp|lira|days?|nights?|people|persons?|gb|mb)$)(?=[2-9a-z]*[a-z])[a-z2-9']+$")
_WORD_RE = re.compile(r"[A-Za-z0-9']+")
_DEIR_EZ_ZOR_RE = re.compile(r"\bd(?:ei|ay|ai|e)r[ -]?(?:[ae][zls]?[ -]?)?z+[aou]+w?r\b", re.IGNORECASE)
_NOT_ARABIC_LETTERS_RE = re.compile(r"[\u00c0-\u024f\u0370-\u05ff\u0600-\u06ff]")


def _verb_forms(verb: str) -> Iterable[str]:
    stem = verb.removeprefix("ا") if len(verb) > 3 else verb
    for before in ("", "ا", "ب", "بت", "بي", "من", "ن", "ت", "ي", "منت", "بن"):
        for after in ("", "و", "ي"):
            yield before + stem + after


@lru_cache(maxsize=1)
def _verbs() -> FrozenSet[str]:
    """Words that do not stand after "el": "el safar" is "السفر" and not "السافر", "el wa3i" is "الوعي"."""
    return frozenset({"واعي", *(normalize_arabic(form) for verb in _VERBS for form in _verb_forms(verb))})


@lru_cache(maxsize=1)
def _vocabulary() -> Tuple[Dict[str, List[str]], FrozenSet[str], FrozenSet[str], FrozenSet[str]]:
    """The known Arabic words by their consonants. Then the everyday words, the telling words, and those of the emergency rules alone."""
    from core.nlu import lexicons  # the lexicons are data, but their package needs this one

    telling = dict.fromkeys(normalize_arabic(w) for w in [*_ASKING.split(), *_TELLING.split(), *_COMMANDS, *sorted(_verbs())])
    everyday = frozenset(normalize_arabic(w) for w in _EVERYDAY.split())
    words = {**telling, **dict.fromkeys(sorted(everyday))}

    def add(value: object) -> None:
        if isinstance(value, str):
            words.update(dict.fromkeys(w for w in normalize_arabic(value).split() if re.fullmatch(r"[\u0621-\u064a]{3,}", w)))
        elif isinstance(value, dict):
            for key, item in value.items():
                add(key), add(item)
        elif isinstance(value, (list, tuple, set, frozenset)):
            for item in sorted(value, key=str):
                add(item)

    for name in sorted(vars(lexicons)):
        if name.isupper():
            add(getattr(lexicons, name))
    add(KNOWN_PROCLITIC_TARGETS)
    emergency = frozenset(rule_words()) - words.keys()
    words.update(dict.fromkeys(sorted(emergency)))
    for word in list(words):
        if word.startswith("ال") and len(word) > 4:
            words.setdefault(word[2:])
    index: Dict[str, List[str]] = {}
    for word in (w for w in words if w not in ("بصرة", "بصره")):  # the lexicons have this misspelling of "بصرى"
        index.setdefault(_consonants(word), []).append(word)
    return index, everyday.union(telling), frozenset(telling) - everyday, emergency


# Consonants that one Latin letter can stand for share a key. Vowels, and sounds that are often left out, have none
_KEYS = {"ب": "b", "ت": "t", "ط": "t", "ث": "t", "ج": "j", "غ": "j", "د": "d", "ض": "d", "ذ": "d", "ظ": "d", "ز": "d", "س": "s", "ص": "s", "ش": "x", "ك": "k", "خ": "k", "ف": "f", "ل": "l", "م": "m", "ن": "n", "ر": "r"}


def _consonants(word: str) -> str:
    return "".join(_KEYS.get(letter, "") for letter in word)


@lru_cache(maxsize=1)
def _key_starts() -> FrozenSet[str]:
    return frozenset(key[:end] for key in _vocabulary()[0] for end in range(len(key) + 1))


def _sounds(word: str) -> List[str]:
    word = word.replace("'", "").replace("x", "ks")
    if word.endswith(("eh", "ah")) and len(word) > 3:
        word = word[:-1]  # "sou2 el 7amidiyyeh": the h is not a sound of its own
    found = _SOUND_RE.findall(word)
    return [s for i, s in enumerate(found) if not i or s != found[i - 1] or s in "aeiou"]  # "mm" is one sound


def _distance(sounds: List[str], word: str) -> float:
    """What it costs to read `sounds` as the Arabic `word`."""
    row = [0.0]
    first_alef = 0.05 if word.startswith(("او", "اي")) else 0.3  # "oda" is "اوضة"
    for j, letter in enumerate(word):
        row.append(row[-1] + (first_alef if j == 0 and letter == "ا" else _NOT_WRITTEN.get(letter, _TOO_FAR)))
    for i, sound in enumerate(sounds):
        letters = _LETTERS[sound]
        last = i == len(sounds) - 1
        silent = letters.get("", _TOO_FAR) + (0.25 if i == 0 or last else 0)  # the first and the last vowel are mostly written
        after = [row[0] + silent]
        for j, letter in enumerate(word):
            as_letter = letters.get(letter, _TOO_FAR)
            if i == j == 0 and letter == "ا" and sound in "aeiou":
                as_letter = 0.04  # "estanna" is "استنى", "ommi" is "امي"
            if last and j == len(word) - 1 and letter == "ي" and sound in ("a", "aa"):
                as_letter = 0.05  # "a7la" is "احلى"
            after.append(min(row[j] + as_letter, row[j + 1] + silent, after[j] + _NOT_WRITTEN.get(letter, _TOO_FAR)))
        row = after
    return row[-1]


SOUNDS_LIKE = 0.8


def sound_distance(latin: str, arabic: str) -> float:
    sounds = _sounds(latin.lower())
    return min(_distance(sounds, arabic), _distance(sounds, arabic.removeprefix("ال")))


def sounds_like(latin: str, arabic: str) -> bool:
    """True for "Jaramana" and "جرمانا", so for a name. "Bridge" and "الجسر" is a translation."""
    return sound_distance(latin, arabic) < SOUNDS_LIKE


@lru_cache(maxsize=2048)
def _closest_word(word: str, noun: bool = False) -> Tuple[str, float, bool]:
    """The known Arabic word that `word` sounds like, what it costs, and whether it is a telling word."""
    if word.endswith("an") and len(word) > 5:  # "ta2riban" is "تقريباً"
        without_n = _closest_word(word[:-1], noun)
        if without_n[0].endswith("ا"):
            return without_n
    if word.endswith("ah") and len(word) > 3:  # "maftou7ah" is "مفتوحة", but "sila7" is also written "silah"
        with_h = _closest_word(word[:-1] + "7", noun)
        without_h = _closest_word(word[:-1], noun)
        return min(with_h, without_h, key=lambda found: found[1] + (0.15 if found is with_h else 0))
    index, everyday, telling, emergency = _vocabulary()
    starts = _key_starts()
    sounds = _sounds(word)
    keys: Set[str] = {""}
    for sound in sounds:
        options = {_KEYS.get(letter[:1], "") for letter in _LETTERS[sound]}
        keys = {key + option for key in keys for option in options} & starts
    best = ("", _TOO_FAR, False)
    for candidate in (c for key in sorted(keys) for c in index.get(key, ())):
        cost = _distance(sounds, candidate) - (0.05 if candidate in everyday else 0) + (0.15 if noun and candidate in _verbs() else 0)
        cost += 0.1 if candidate in emergency else 0  # "2al3et sala7 el din" is about "صلاح" and not about "سلاح"
        if cost < best[1]:
            best = (candidate, cost, candidate in telling)
    return best if best[1] <= 0.3 + 0.08 * len(sounds) else ("", _TOO_FAR, False)


@lru_cache(maxsize=2048)
def _read(word: str, noun: bool = False) -> Tuple[str, bool]:
    """`word` in Arabic letters ("" when it is not known), and whether it is a telling word. After "el" stands a noun."""
    if word in _PARTICLES:
        return _PARTICLES[word], word in _TELLING_PARTICLES
    text, cost, tells = _closest_word(word, noun)
    close = _CLOSE if word.isalpha() else 2 * _CLOSE  # a word with a digit in it is no English word
    tells = tells and cost <= close
    joined = [(_PARTICLES[p], word[len(p):], 0.2) for p in _JOINED if word.startswith(p)]
    if article := _SUN_LETTER_RE.match(word):  # "ezzor" is "el zor"
        joined.append(("ال-", word[article.end():], 0.05))
    for particle, rest, extra in joined:
        if len(rest) > 2:
            inner, inner_cost, inner_tells = _closest_word(rest, particle.endswith("ال-"))
            if inner and inner_cost + extra < cost:
                text, cost, tells = _join(particle, inner), inner_cost + extra, inner_tells and inner_cost <= close
    if name := _latin_names().get(word):  # a spelling that the lexicons have, such as "lattakia" or "palmyra"
        if word in ("damascus", "aleppo") or _distance(_sounds(word), name.removeprefix("ال")) < 0.9:
            return name, False
        return (text, tells) if cost <= 0.35 else ("", False)
    return text, tells


@lru_cache(maxsize=1)
def _latin_names() -> Dict[str, str]:
    """The Latin place names of the lexicons, with the Arabic name of their governorate: {"homs": "حمص", "palmyra": "حمص"}."""
    from core.governorates import GOVERNORATE_NAMES
    from core.nlu.lexicons import MULTIWORD_GOVERNORATE_ALIASES, TOKEN_GOVERNORATE_ALIASES

    names = [*MULTIWORD_GOVERNORATE_ALIASES, *TOKEN_GOVERNORATE_ALIASES.items()]
    return {w: normalize_arabic(GOVERNORATE_NAMES[g][0]) for w, g in names if w.isascii()}


@lru_cache(maxsize=1)
def _names_without_article() -> FrozenSet[str]:
    from core.governorates import GOVERNORATE_NAMES

    return frozenset(normalize_arabic(ar) for ar, _ in GOVERNORATE_NAMES.values() if " " not in ar and not ar.startswith("ال")) | {"تدمر"}


def _join(particle: str, word: str) -> str:
    particle = particle.removesuffix("-")
    if particle.endswith("ال"):
        if word in _names_without_article():
            particle = particle.removesuffix("ال") or "ل"
        elif word.startswith("ال") and not word.startswith("المان"):
            particle = particle.removesuffix("ال")
    joined = particle + word
    return "لل" + joined[3:] if joined.startswith("لال") else joined


def write_in_arabic(text: str) -> Optional[str]:
    """The message in Arabic letters, or None when it is not Arabic in Latin letters."""
    if _NOT_ARABIC_LETTERS_RE.search(text):
        return None
    text = _DEIR_EZ_ZOR_RE.sub("دير الزور", text.lower() if text.isupper() else text)
    text = re.sub(r"\b(?:[ae]l-(?=\w)|[aei](sh|[tdrzsn])-(?=\1))", "el ", text, flags=re.IGNORECASE)
    typed = [w for w in _WORD_RE.findall(text) if not w.isdigit()]
    is_one_call = len(typed) == 1 and MIXED_WORD_RE.fullmatch(typed[0].lower()) and detect_emergency(_read(typed[0].lower())[0])  # "sa3douni!"
    if len(typed) < 2 and not is_one_call or re.search(r"\w[_.@/]\w", text):
        return None  # one word is a name, and the dictionary has its spellings
    letters = [w.lower() for w in typed]
    is_title = sum(w[0].isupper() for w in typed) > 1
    foreign = sum(w in _OTHER_LANGUAGES and w not in ("la", "al", "el") or len(w) > 4 and is_english_word(w) for w in letters)
    mixed = sum(bool(MIXED_WORD_RE.fullmatch(w)) for w in letters)
    known = [_read(w, _PARTICLES.get(before, "").endswith("ال-")) for before, w in zip(["", *letters], letters)]
    # "Hammam Bakri" is a name, although "bakri" sounds like "بكرا"
    told = [arabic for i, ((arabic, tells), w, t) in enumerate(zip(known, letters, typed)) if tells and w not in _OTHER_LANGUAGES and not (len(w) > 4 and is_english_word(w)) and (t.islower() or i == 0 and not is_title)]
    if re.search(r"(?<!\S)(?:mn|men|min) .*\b(?:la|lal|3a|3al) ", text):  # "men el matar la ma3loula"
        told.append("من")
    unknown = sum(not arabic for arabic, _ in known)
    if not told or foreign * 2 > mixed + len(told) or unknown * 3 > len(letters):
        return None
    if len(told) == 1 and not mixed and unknown and told[0] not in ("في", *map(normalize_arabic, _ASKING.split())):
        return None  # "safir hotel homs": one word that sounds like "سافر" is not enough

    in_arabic = iter(known)

    def write(match: re.Match[str]) -> str:
        return match.group(0) if match.group(0).isdigit() else next(in_arabic)[0] or match.group(0)

    written = _WORD_RE.sub(write, text)
    # "hal bosra" asks (هل), "hal ayam" are these days (هال)
    written = re.sub(r"^(\W*)هال-(?=\s*(?!يوم|ايام|اسبوع|شهر|فتره|فترة|وقت|سنة|جمعة|عيد))", r"\1هل ", written)
    # A particle stands before its word, also before another particle: "b el sham" is "بالشام"
    while found := re.search(r"([\u0621-\u064a]+)-\s*(?:([\u0621-\u064a]+-?)|(?=(\W|\w|$)))", written):
        particle, following = found.group(1), found.group(2)
        if following:
            new = _join(particle, following.removesuffix("-")) + ("-" if following.endswith("-") else "")
        else:
            new = {"ال": "", "بال": "ب ", "عال": "على ", "ع": "على ", "ل": "الى ", "لل": "الى "}.get(particle, particle + " ")
        written = written[:found.start()] + new + written[found.end():]
    return written.replace("?", "؟")
