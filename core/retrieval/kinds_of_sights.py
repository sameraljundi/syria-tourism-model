"""Sights of one kind: "قصور حماة", "monasteries in Homs", "castles in Syria", "beaches in Latakia".

The word in the question is a plural that few records use in their names. The records say in fields of their own what
they are, a citadel, a caravanserai, a monastery, and their names begin with the singular. Lakes, caves and beaches are
known by a word anywhere in the name instead: "مسار كسب ومغارة بيت الوادي".
"""

from __future__ import annotations

import re
import sqlite3
from functools import lru_cache
from typing import Dict, FrozenSet, List, NamedTuple, Optional, Sequence, Set, Tuple

from core.governorates import GOVERNORATE_NAMES
from core.nlu.only_asks import words_left
from core.retrieval.lexicon import BRACKETS_RE, index_for, split_words, unjoined_forms


class Kind(NamedTuple):
    name: str
    asked: str  # plural words of a question, in both languages
    one: str  # the singular, with which the names of such sights begin too
    types: str  # what the records call them in a field of their own
    unknown_ar: str  # after "لا أعرف"
    unknown_en: str  # after "I know no"
    related: Tuple[str, ...] = ()  # kinds that can stand in, when a governorate has none
    also: str = ""  # types that fit less well and come behind the others
    also_said: str = ""  # a site whose description has this word has one of them: the temple of Bel in Palmyra
    named: str = ""  # only for nature: the words for it in the names


_A_BEACH = r"(?:شاطئ|شواطئ)(?! بحيرة)"  # not "ممشى وشاطئ بحيرة الفرات"
KINDS = {
    kind.name: kind
    for kind in (
        Kind("castle", "قلاع حصون castles citadels fortresses forts", "قلعة castle citadel fortress fort", r"citadel|castle_fortress", "قلاعاً", "castles"),
        Kind("palace", "قصور palaces", "قصر palace", r"desert_palace|museum_palace", "قصوراً", "palaces"),
        Kind("khan", "خانات khans caravanserais", "خان khan caravanserai", r"historic_khan|caravanserai", "خانات", "khans", ("souq",)),
        Kind("souq", "أسواق souqs souks bazaars markets", "سوق أسواق souq souk bazaar market", r"covered_souq|artisan_market|weekly_regional_market|historic_market", "أسواقاً قديمة", "old markets", ("khan",)),
        Kind("monastery", "أديرة ديور monasteries convents", "دير monastery convent", r"^christian: .*(?:monastery|monastic community)", "أديرة", "monasteries", ("church",)),
        Kind("church", "كنائس كنايس كاتدرائيات churches cathedrals", "كنيسة كاتدرائية بازيليكا church cathedral", r"^christian: (?!.*(?:monastery|monastic community))", "كنائس", "churches", ("monastery",), r"^christian: "),
        Kind("mosque", "جوامع مساجد mosques", "جامع مسجد mosque", r"^islamic: .*mosque", "جوامع", "mosques", ("shrine",), r"^islamic: .*shrine"),
        Kind("synagogue", "كنس synagogues", "كنيس synagogue", r"synagogue", "كنساً", "synagogues"),
        Kind("shrine", "مقامات أضرحة shrines", "مقام ضريح shrine", r"^(?:islamic|druze_other): .*shrine", "مقامات", "shrines", ("mosque",)),
        Kind("temple", "معابد temples", "معبد معبدا temple", r"^temple", "معابد", "temples", also_said=r"(?<!فرسان )\b(?:و?(?:بال|لل|ال|ب|ل)?)(?:معبد|معابد)"),
        Kind("theatre", "مسارح مدرجات theatres theaters amphitheatres amphitheaters", "مسرح مدرج theatre theater amphitheatre amphitheater", r"^theatre", "مسارح", "theatres", also=r"opera_theater", also_said=r"\b(?:و?(?:بال|لل|ال|ب|ل)?)(?:مسرح(?:ها)?|مدرج)\b"),
        Kind("hammam", "حمامات hammams bathhouses baths", "حمام hammam bathhouse", r"historic_hammam", "حمامات قديمة", "old bathhouses"),
        Kind("museum", "متاحف museums", "متحف museum", r"^museum", "متاحف", "museums"),
        Kind("beach", "شواطئ شطآن بلاجات beaches", "شاطئ شط بلاج بحر beach sea seaside", r"^coastal_beach", "شواطئ", "beaches", ("swimming",), r"snorkeling", named=_A_BEACH),
        Kind("swimming", "", "سباحة أسبح نسبح يسبحوا swimming swim", r"^coastal_beach|swimming$", "أماكن للسباحة", "places to swim", also=r"^swimming.*(?:swimming|snorkeling)", named=_A_BEACH),
        Kind("lake", "بحيرات lakes", "بحيرة lake", r"^nature_lake", "بحيرات", "lakes", named=r"(?<!\w)(?:ال)?بحير(?:ة|ات)(?!\w)|سبخة"),
        Kind("dam", "سدود dams", "سد", r"^dam", "سدوداً", "dams", named=r"(?<!\w)سد(?!\w)"),
        Kind("waterfall", "شلالات waterfalls", "شلال waterfall", r"waterfall$", "شلالات", "waterfalls", named="شلال"),
        Kind("cave", "مغارات مغاور كهوف caves", "مغارة كهف cave", r"^cave", "مغارات", "caves", also_said="(?<!\\w)(?:وال|ال|و)?مغارة", named="مغارة|كهوف|كهف"),
        Kind("spring", "ينابيع springs", "نبع ينبوع", r"^nature_spring", "ينابيع", "springs", also_said="ينابيع", named=r"ينابيع|ينبوع|(?<!\w)نبع(?!\w)"),
        Kind("park", "حدائق جناين جنائن منتزهات متنزهات parks gardens", "حديقة جنينة منتزه متنزه park garden", r"^family_park", "حدائق", "parks", named=r"(?<!\w)(?:ال)?(?:حديقة|حدائق|منتزه|منتزهات)(?!\w)"),
        Kind("forest", "غابات أحراش أحراج محميات forests woods reserves", "غابة حرش محمية forest reserve", r"^nature_reserve", "غابات أو محميات", "forests or nature reserves", named=r"(?<!\w)(?:و?ال|و)?(?:غابات|محمية|أحراش|حراج)"),
        Kind("mountain", "جبال mountains", "جبل mountain", r"^mountain_resort|^natural_mountain", "جبالاً", "mountains", also=r"^nature_resort", named=r"(?<!\w)(?:و?ال|و)?(?:جبل|جبال|مرتفعات|مصيف|مصايف) \w"),
        Kind("island", "islands", "جزر island", r"^island", "جزراً", "islands", named=r"(?<!\w)(?:جزيرة(?! قلعة)|جزر)(?!\w)"),
    )
}
NATURE = frozenset(kind.name for kind in KINDS.values() if kind.named)
_ASKED = {word: kind for kind in KINDS.values() for word in split_words(kind.asked)}
_ONE = {word: kind for kind in KINDS.values() for word in split_words(kind.one)}
_FIRST_WORDS = {kind.name: {start + word for word in split_words(kind.one) for start in ("", "ال")} for kind in KINDS.values() if kind.name not in NATURE}
_ALL_FIRST_WORDS = {word for words in _FIRST_WORDS.values() for word in words}
_LIKE_MANY = set(split_words(
    """قديم أثري تاريخي مشهور معروف كبير صغير قريب أقرب حلو جميل مفتوح تراثي طبيعي nature natural old ancient historic historical famous big large small near nearby nearest
    closest beautiful open"""
))
_LIKE_WHAT = _LIKE_MANY | set(split_words(
    """شعبي تقليدي أرمني ماروني أرثوذكسي كاثوليكي سرياني آشوري مسيحي إسلامي شيعي
    روماني يوناني بيزنطي فينيقي آرامي عثماني مملوكي أيوبي أموي عباسي صليبي traditional local armenian maronite orthodox catholic syriac christian islamic roman greek byzantine phoenician aramean ottoman
    turkish mamluk ayyubid umayyad abbasid crusader"""
))
# A town called خان أرنبة and a dish are no sights, and "قلعة سمعان" is the church of a saint
_NOT_A_SIGHT = re.compile(r"historic_town|governorate_hub|food|neighborhood|craft")
_A_CHURCH = set(split_words("كنيسة دير church monastery"))
_RECORDS = """
SELECT 'places' AS source, slug, governorate_id, name_ar, name_en, lat, lon, category AS type, unesco_status, trust_tier, summary_ar AS said FROM places WHERE trust_tier != 'SOURCE_PLEIADES'
UNION ALL SELECT 'archaeological_sites', slug, governorate_id, name_ar, name_en, lat, lon, archetype, unesco_status, '', contextual_header_ar FROM archaeological_sites
UNION ALL SELECT 'faith_sites', slug, governorate_id, name_ar, name_en, lat, lon, faith_tradition || ': ' || sub_tradition, unesco_status, '', '' FROM faith_sites
UNION ALL SELECT 'souqs_and_khans', slug, governorate_id, name_ar, name_en, lat, lon, archetype, unesco_status, '', '' FROM souqs_and_khans
UNION ALL SELECT 'historic_hammams', slug, governorate_id, name_ar, name_en, lat, lon, 'historic_hammam', unesco_status, '', '' FROM historic_hammams
UNION ALL SELECT 'museums', slug, governorate_id, name_ar, name_en, lat, lon, 'museum: ' || museum_type, unesco_status, '', '' FROM museums
UNION ALL SELECT 'cultural_events', slug, governorate_id, name_ar, name_en, lat, lon, category, '', '', '' FROM cultural_events WHERE category = 'opera_theater';
"""
# Nothing here calls a street beside a lake by the name of the lake
_IN_NATURE = """
SELECT 'places' AS source, slug, governorate_id, name_ar, name_en, lat, lon, category AS type, unesco_status, trust_tier, summary_ar AS said FROM places
WHERE trust_tier != 'SOURCE_PLEIADES' AND (category LIKE 'natur%' OR category IN ('mountain_resort', 'coastal_beach', 'viewpoint', 'island_heritage'))
UNION ALL SELECT 'evening_zones', slug, governorate_id, name_ar, name_en, lat, lon, record_subtype, '', '', '' FROM evening_zones
UNION ALL SELECT 'nature_trails', slug, governorate_id, name_ar, name_en, lat, lon, 'walk: ' || activity_type, '', '', safety_advisory FROM nature_trails
UNION ALL SELECT 'activities', slug, governorate_id, name_ar, name_en, lat, lon, category || ': ' || activity_type, '', '', safety_advisory FROM activities
WHERE category IN ('swimming_watersports', 'running_route', 'night_nature');
"""
_WALKS = ("nature_trails", "activities")


class Sight(NamedTuple):
    table: str
    slug: str
    governorate_id: str
    first_name: FrozenSet[str]  # without what stands in brackets
    own_words: FrozenSet[str]
    lat: Optional[float]
    lon: Optional[float]
    is_imported: bool
    order: Tuple[int, ...]  # how well it fits, then the best-known first
    danger: str = ""  # of the walks there, which are not listed on their own: war remnants at a lake
    names: FrozenSet[str] = frozenset()  # every word of them, in both languages, also of the records that were joined


def kinds_asked_about(question: str) -> List[Tuple[Kind, str]]:
    """Each kind, and the word for it as the traveler wrote it: "القلاع", "بمتاحف", "museums and markets"."""
    found: Dict[Kind, str] = {}
    for word in split_words(question):
        for form in (word, *unjoined_forms(word)):
            if kind := _kind_called(form, _ASKED) or (_ONE.get(form[:-1]) if form.endswith("s") else None):  # "churchs"
                found.setdefault(kind, word)
    return list(found.items())


def one_asked_about(subject: Sequence[str]) -> List[Tuple[Kind, str]]:
    """The same for "في كنيسة أرمنية باللاذقية؟". Empty if the words say more than what it is like: "قلعة صلاح الدين", "سوق الذهب"."""
    words = list(dict.fromkeys(split_words(" ".join(subject))))
    kinds = [(kind, word) for word in words if (kind := _kind_called(word, _ONE))]
    return kinds if len(kinds) == 1 and all(_is_one_of(_LIKE_WHAT, word) for word in words if word != kinds[0][1]) else []


# A walk, a camp or a ride has records of its own
_AN_ACTIVITY = re.compile(
    r"(?<!\S)(?:ال|ب|بال|لل)?(?:هايكنغ|هايكنج|مشي|مسير|مسار|مسارات|تخييم|خيم|مخيم|مخيمات|كامبنغ|نجوم|خيل|فروسيه|اسطبل|تطوع|جري|ركض|دراجات|دراجه)(?!\S)"
    r"|\b(?:hik|trek|camp|trail|walk|run|jog|cycl|bik|rid|horse|star|volunteer|climb|kayak|sport)\w*", re.I
)
_DENIES = re.compile(r"(?<!\S)(?:ما|مو|مش|لا)(?!\S)|\b(?:can t|cannot|not|don t|never)\b", re.I)
_PARKS_A_CAR = re.compile(r"\b(?:to|i|we|you|and|my|car) park\b", re.I)
# The guide has no crisis answer for these yet, and must not name a mountain in reply to them
_NOT_A_VISIT = re.compile(
    r"\b(?:jump\w*|leap\w*|(?:fall|falling) (?:off|from)|drown\w*|killed|die(?! for)|dying(?! to)|suicide|hurt\w*|end (?:it|everything|my (?:life|pain|suffering|misery))"
    r"|(?:throw|throwing|hang|hanging|kill|killing) (?:myself|me|us|him|her|himself|herself|someone|somebody))\b"
    r"|(?<!\S)[وفل]?[ابن]?(?:انط|نط|نطيت|اقفز|قفز|ارمي|رمي|انتحر|انتحار|اغرق|غرق|اموت)(?!\S)|(?<!\S)(?:بدي|رح|راح|اريد|حابب|حابه|لازم) (?:ا|ل)?موت(?!\S)"
    r"|(?<!\S)[وفل]?[ابن]?نهي (?:حياتي|حالي|عمري|كلشي|كل شي|هالحياه)(?!\S)", re.I
)


def is_no_visit(question: str) -> bool:
    """ "Which mountain can I jump from to end it?"."""
    return bool(_NOT_A_VISIT.search(" ".join(split_words(question))))


def denies(question: str) -> bool:
    """ "I can't swim", "ما عم اقدر اطلع من المغارة"."""
    return bool(_DENIES.search(" ".join(split_words(question))))


def nature_asked_about(question: str) -> List[Tuple[Kind, str]]:
    """The same for "بحيرات سوريا" and "where can I swim?", but not for "hiking in the mountains" or "where can I park?"."""
    words = split_words(question)
    if _AN_ACTIVITY.search(" ".join(words)):
        return []
    if several := [(kind, word) for kind, word in kinds_asked_about(question) if kind.name in NATURE]:
        return several
    one: Dict[Kind, str] = {}
    for word in words:
        kind = next((k for form in (word, *unjoined_forms(word)) if (k := _kind_called(form, _ONE)) and k.name in NATURE), None)
        if kind:
            one.setdefault(kind, word)
    return [] if _PARKS_A_CAR.search(" ".join(words)) else list(one.items())


def says_where_somebody_is(question: str, asked: Sequence[Tuple[Kind, str]]) -> bool:
    """ "In the caves", "بالمغارات", "how do we get down from the mountains". Whoever asks for caves names them without "in" and first."""
    text = " ".join(split_words(question))
    before = text[:min(text.index(word) for _, word in asked)]
    return is_inside(question, asked) or bool(words_left(re.sub(r"[a-z]+ $", "", before)))  # "Alawite mountains": an English adjective stands there


def is_inside(question: str, asked: Sequence[Tuple[Kind, str]], *, begins_so: bool = False) -> bool:
    """With `begins_so`: "بالغابة قرب كسب", "hello? in the caves near Latakia", which ask nothing."""
    text = " ".join(split_words(question))
    begin = r"^(?:(?:hello|hi|hey|please|مرحبا|الو|لو سمحت|السلام عليكم) )*" if begins_so else r"(?<!\S)"
    return any(re.search(rf"{begin}{'' if _has_a_preposition(word) else '(?:in|at|inside|on) (?:the |a )?'}{re.escape(word)}(?!\S)", text) for _, word in asked)


def _has_a_preposition(word: str) -> bool:
    return word[0] in "بف" and bool(_kind_called(word[1:], _ASKED) or _kind_called(word[1:], _ONE))


def is_called(kind: Kind, name: str) -> bool:
    """True when the name of a record has the word for this kind: "متحف" in "قصر العظم (متحف التقاليد الشعبية)"."""
    return any(kind in (_kind_called(word, _ONE), _kind_called(word, _ASKED)) for word in split_words(name))


def says_what_it_is_like(word: str) -> bool:
    return _is_one_of(_LIKE_WHAT, word)


def names_of_sights(conn: sqlite3.Connection) -> List[Tuple[str, str]]:
    """Every name, in Arabic and in English."""
    return [(row[3], row[4]) for row in conn.execute(_RECORDS)]


def without_kinds(subject: Sequence[str]) -> List[str]:
    """What else the question says of the sights: "صليبي" for "قلاع صليبية", as in "القرن الصليبي"."""
    words = split_words(" ".join(subject))
    return [re.sub("يه$", "ي", w) for w in words if not (_kind_called(w, _ASKED) or _kind_called(w, _ONE) or _is_one_of(_LIKE_MANY, w))]


def _kind_called(word: str, words: Dict[str, Kind]) -> Optional[Kind]:
    return words.get(word) or words.get(word.removeprefix("ال"))


def _is_one_of(words: Set[str], word: str) -> bool:
    return word in words or word.removeprefix("ال").removesuffix("ه") in words


def sights_of(conn: sqlite3.Connection, kind: Kind, governorates: Sequence[str]) -> List[Sight]:
    """Each one once, in the order of `governorates`' records: world heritage first, imported names last."""
    return [s for s in index_for(conn, _by_kind)[kind.name] if s.governorate_id in governorates]


@lru_cache(maxsize=4)
def _by_kind(db_file: str, _mtime: float) -> Dict[str, List[Sight]]:
    with sqlite3.connect(db_file) as conn:
        conn.row_factory = sqlite3.Row
        rows = [dict(row) for row in conn.execute(_RECORDS)]
        in_nature = [dict(row) for row in conn.execute(_IN_NATURE)]
    walks = [_sight_in_nature(row, 0) for row in in_nature if row["source"] in _WALKS]
    found: Dict[str, List[Sight]] = {}
    for kind in KINDS.values():
        if kind.name in NATURE:
            sights = [_sight_in_nature(row, fit) for row in in_nature if (fit := _fits_in_nature(kind, row)) is not None]
            found[kind.name] = [s._replace(danger=_with_the_worst_around(s, walks)) for s in _each_spot_once(sorted(sights, key=lambda s: s.order))]
            continue
        sights = [_sight(kind, row, fit) for row in rows if (fit := _fits(kind, row)) is not None]
        found[kind.name] = _once(sorted(sights, key=lambda s: s.order))
    return found


def _fits(kind: Kind, row: Dict[str, object]) -> Optional[int]:
    """0 for a sight of this kind, more for one that comes near it, None for any other."""
    type_, names = str(row["type"] or "").lower(), split_words(f"{row['name_ar']} {row['name_en'] or ''}")
    if row["source"] == "places" and _NOT_A_SIGHT.search(type_):
        return None
    if kind.name == "castle" and not _A_CHURCH.isdisjoint(names):
        return None
    if re.search(kind.types, type_) or names[0] in _FIRST_WORDS[kind.name]:
        return 0
    if kind.also and re.search(kind.also, type_):
        return 2
    is_site = row["source"] in ("places", "archaeological_sites") and row["trust_tier"] != "SOURCE_SYRIAN_ZONE" and names[0] not in _ALL_FIRST_WORDS
    return 1 if kind.also_said and is_site and re.search(kind.also_said, f"{row['name_ar']} {row['said']}") else None


def _sight(kind: Kind, row: Dict[str, object], fit: int) -> Sight:
    name, unesco, trust = str(row["name_ar"]), str(row["unesco_status"] or ""), str(row["trust_tier"] or "")
    is_small_museum = kind.name == "museum" and "الوطني" not in name  # the national one of a city comes first
    is_imported = trust == "SOURCE_SYRIAN_ZONE"
    order = (fit, is_small_museum, not unesco.startswith("inscribed"), not unesco.startswith("tentative"), is_imported, trust != "T1_OFFICIAL_VERIFIED")
    first_name, own_words = _own_words(BRACKETS_RE.sub("", name)), _own_words(name)
    lat, lon = row["lat"], row["lon"]
    return Sight(str(row["source"]), str(row["slug"]), str(row["governorate_id"]), first_name, own_words, lat, lon, is_imported, tuple(map(int, order)))  # type: ignore[arg-type]


def _once(sights: List[Sight]) -> List[Sight]:
    """Without the second record of one place. Khans of one street have names of their own and stay apart."""
    kept: List[Sight] = []
    for sight in sights:
        if not any(sight.governorate_id == k.governorate_id and _is_the_same(sight, k) for k in kept):
            kept.append(sight)
    return kept


_OF_NO_USE = _ALL_FIRST_WORDS | set(split_words(
    """القديم القديمة الكبير الكبرى الروماني الأثري الوطني التاريخي في باشا بك مار القديس القديسين السيدة سيدة العذراء موقع آثار الفينيقية
    للأرمن للروم للسريان للموارنة الأرثوذكس الكاثوليك الأرثوذكسية الأرمنية"""
))
_WHERE_IT_IS = re.compile(r" - | في ")
_GOVERNORATES = {word for ar, _ in GOVERNORATE_NAMES.values() for word in split_words(ar)}


def _is_the_same(one: Sight, other: Sight) -> bool:
    if one.first_name == other.first_name and one.first_name and (one.is_imported or other.is_imported):
        return True  # an imported "خان الوزير" stands far from the real one
    return _within(one, other, 0.1) and (
        _is_part_of(one.first_name, other.first_name) or _is_part_of(one.own_words, other.own_words) or len(one.own_words & other.own_words) >= 2
    )


def _is_part_of(a: FrozenSet[str], b: FrozenSet[str]) -> bool:
    """Either way round. A name without words of its own, "المتحف الوطني بدمشق", is no part of "المتحف الحربي بدمشق"."""
    return a == b or bool(a and b and (a <= b or b <= a))


def _within(one: Sight, other: Sight, degrees: float) -> bool:
    if one.lat is None or other.lat is None or one.lon is None or other.lon is None:
        return True
    return abs(one.lat - other.lat) <= degrees and abs(one.lon - other.lon) <= degrees


def _own_words(name: str) -> FrozenSet[str]:
    """Without the words that many of its kind share, and without the governorate. The town only if nothing else is left: "المدرج الروماني في جبلة"."""
    parts = (_WHERE_IT_IS.split(name)[0], name)
    return next((words for part in parts if (words := frozenset(w for w in split_words(part) if w not in _OF_NO_USE and _GOVERNORATES.isdisjoint((w, w.removeprefix("ب")))))), frozenset())


def _fits_in_nature(kind: Kind, row: Dict[str, object]) -> Optional[int]:
    """As `_fits`. "مصيف كسب وغابات الفرلق وشاطئ السمرا" comes behind a beach, and a town whose description has a cave behind a walk to one."""
    type_, name = str(row["type"]), str(row["name_ar"])
    if re.search(kind.types, type_):
        return 0
    if found := re.search(kind.named, name):
        return int(name[: found.start()].count(" ") > 1)
    if kind.also and re.search(kind.also, type_):
        return 2
    return 3 if kind.also_said and row["source"] == "places" and re.search(kind.also_said, str(row["said"])) else None


def _sight_in_nature(row: Dict[str, object], fit: int) -> Sight:
    source, is_imported = str(row["source"]), row["trust_tier"] == "SOURCE_SYRIAN_ZONE"
    is_walk = source in _WALKS
    rank = 3 if is_walk else 2 if is_imported else 1 if source == "evening_zones" else 0
    order = (fit, rank, row["type"] == "walk: eco_volunteer", row["trust_tier"] != "T1_OFFICIAL_VERIFIED")
    words = frozenset(
        w.removeprefix("ال") for w in split_words(str(row["name_ar"])) if w not in _SAYS_NOT_WHICH and _GOVERNORATES.isdisjoint((w, w.removeprefix("ب")))
    )
    lat, lon = row["lat"], row["lon"]
    return Sight(source, str(row["slug"]), str(row["governorate_id"]), words, words, lat, lon, is_imported, tuple(map(int, order)), str(row["said"]) if is_walk else "", frozenset(split_words(f"{row['name_ar']} {row['name_en']}")))  # type: ignore[arg-type]


_SAYS_NOT_WHICH = set(_ASKED) | set(_ONE) | {start + word for word in _ONE for start in ("ال", "و", "وال")} | set(split_words(
    """مسار مخيم وادي مصيف مصايف السبع العامة العائلية للعائلات العائلات البحرية الساحلي الطبيعية الطبيعي المائية الجبلية النهرية تطوع بيئي حملة مبادرة وتشجير تشجير لتنظيف محيط الجري
    المشي والجري الصباحي الليلي الليلية المسائي السباحة والتجديف التجديف والكاياك الرياضات نقطة موقع رصد النجوم مراقبة ومراقبة ممشى وممشى شرفة مقاهي ومقاهي ضفاف وضفاف حافة قلعة قرب حول عند
    في من على كورنيش نهر مدينة بلدة سهل"""
))
_ONE_SPOT, _BESIDE_IT, _ONE_LAKE = 0.006, 0.035, 0.1  # degrees: 0.6, 3.5 and 11 km
_DANGERS = ("UXO|ERW|CONFLICT", "BORDER|CLEARANCE", "SECURITY|MILITARY|RESTRICTED", "CURRENT|LIFEGUARD|RESCUE|FLOOD|SWIM", "FIRE|SLIP|CLIFF|STEEP")  # the worst first


def _each_spot_once(sights: List[Sight]) -> List[Sight]:
    """One record for the seven lakes of Mashqita, which have six. It answers to the names of all."""
    spots: List[List[Sight]] = []
    for sight in sights:
        same = next((spot for spot in spots if any(_is_the_same_spot(sight, s) for s in spot)), None)
        if same is None:
            spots.append([sight])
        else:
            same.append(sight)
    return [spot[0]._replace(names=frozenset().union(*(s.names for s in spot))) for spot in spots]


def _with_the_worst_around(place: Sight, walks: List[Sight]) -> str:
    """Only the walks say that a lake has war remnants around it or that a beach has strong currents.

    A walk of the same name can tell every danger, any other one only war remnants and borders: not that stones are
    slippery beside a river that the place is not on.
    """
    there = [w.danger for w in walks if _shares_its_name(place, w) or risk_at(w) and _within(place, w, _BESIDE_IT)]
    worst = min(there, key=_how_harmless, default="")
    if _how_harmless(worst) >= _how_harmless(place.danger):
        return place.danger  # also for "Coordinate tree-planting dates", which is no danger
    return " ".join(filter(None, (worst, place.danger)))


def risk_at(sight: Sight) -> int:
    """2 for war remnants, 1 for a border or a permit, 0 for any other place. An answer names the places with 0 first."""
    return max(2 - _how_harmless(sight.danger), int(is_near_the_ceasefire_line(sight.governorate_id, sight.lon)), 0)


def is_near_the_ceasefire_line(governorate: str, lon: Optional[float]) -> bool:
    """Quneitra and the west of Daraa, where most of the incidents on record were. Tasil Dam has no walk that would say so."""
    return governorate in ("daraa", "quneitra") and lon is not None and lon < 36.05


def _how_harmless(danger: str) -> int:
    return next((i for i, words in enumerate(_DANGERS) if re.search(words, danger, re.I)), len(_DANGERS))


def _is_the_same_spot(one: Sight, other: Sight) -> bool:
    is_a_walk = bool({one.table, other.table} & set(_WALKS))
    return _shares_its_name(one, other) or one.governorate_id == other.governorate_id and is_a_walk and _within(one, other, _ONE_SPOT)


def _shares_its_name(one: Sight, other: Sight) -> bool:
    return one.governorate_id == other.governorate_id and not one.own_words.isdisjoint(other.own_words) and _within(one, other, _ONE_LAKE)
