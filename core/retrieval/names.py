"""Which records a question calls by name, and in which governorates that name exists.

Built from the records themselves, so a new record with a known name is found without a list to keep up to date.
"قصر العظم", "قصر العظم بحماة" and "قصر العظم في حماة (متحف التقاليد الشعبية)" share the name ("قصر", "عظم").
"""

from __future__ import annotations

import re
import sqlite3
from functools import lru_cache
from itertools import combinations
from typing import Dict, FrozenSet, Iterable, Iterator, List, NamedTuple, Optional, Set, Tuple

from core.governorates import GOVERNORATE_NAMES
from core.nlu.lexicons import PLACE_KINDS
from core.nlu.router import extract_locations
from core.retrieval.lexicon import (
    BRACKETS_RE,
    GENERIC_WORDS,
    GOVERNORATE_KEYS,
    IMPORTED_TRUST_TIERS,
    SITE_WORDS,
    VERIFIED_TRUST_TIER,
    LexiconMatch,
    index_for,
    match_shared_words,
    match_verified_places,
    split_words,
)
from core.safety import is_reference_only
from search_geo.arabic_normalizer import normalize_arabic, strip_proclitic_token

Key = Tuple[str, ...]

SIGHT_TABLES = ("places", "archaeological_sites", "museums", "faith_sites", "souqs_and_khans", "historic_hammams")
_STAY_TABLES = ("stays_v2", "stays_guide")
_OTHER_TABLES = (
    "activities", "nature_trails", "cultural_events", "evening_zones", "culinary_districts", "artisan_crafts",
    "initiatives", "pullman_terminals",
)
_CITY_KEYS = GOVERNORATE_KEYS | {("الشام",), ("مدينه", "السلام")}  # The second is the main town of Quneitra
_SUBTITLE_RE = re.compile(r"\s[-—–]\s")  # "Azm Palace of Hama — Museum of Popular Traditions"
_WORD_RE = re.compile(r"[^\W_]+")
_FILLERS = {"في", "the", "of", "in", "at", "and", "al", "el"}
# "Masyaf Citadel" and "Masyaf Castle" are one place, and so are "Convent" and "Monastery" of Saint Thecla
_SAME_WORD = {"مسجد": "جامع", "castle": "citadel", "fortress": "citadel", "convent": "monastery", "basilica": "church", "cathedral": "church"}
_ENGLISH_KINDS = {"citadel", "castle", "fortress", "monastery", "convent", "church", "basilica", "cathedral", "mosque", "museum"}
_MAX_NAME_WORDS = 6
_KINDS_OF_PLACES = {word for kind in PLACE_KINDS for word in split_words(kind)}


class NamedRecord(NamedTuple):
    table: str
    slug: str
    governorate_id: str
    is_exact: bool  # the name is the whole name of the record, not a part of it
    is_verified: bool
    is_imported: bool
    is_stay: bool
    name_words: FrozenSet[str]
    names: FrozenSet[Key] = frozenset()  # its whole names, in Arabic and English
    is_one_of_two: bool = False  # "تل براك" on the record "تل موزان وتل براك"

    @property
    def rank(self) -> Tuple[bool, bool, bool, bool, bool]:
        """Lower is the better record to show for the name."""
        return (self.is_one_of_two, self.is_imported, not self.is_exact, not self.is_verified, self.table not in SIGHT_TABLES)


class NameMatch(NamedTuple):
    """A name in the question, and where it exists. The likeliest governorate comes first."""

    words: Key
    governorates: List[str]  # every one that has a place with this name
    likeliest: List[str]  # those that the traveler's spelling fits best
    records: Dict[str, NamedRecord]  # the best record in each governorate; a quarter of a city has none
    named_governorates: List[str]  # said in the rest of the question ("بحماة", "باب توما")
    is_whole_question: bool
    covered_words: int  # how many words of the question are the name

    @property
    def is_exact(self) -> bool:
        return any(r.is_exact for r in self.records.values())

    @property
    def names_a_hotel(self) -> bool:
        return any(r.is_stay for r in self.records.values()) and (self.covered_words > 1 or self.is_whole_question)

    def holds(self, word: str) -> bool:
        """True when `word` of the message is part of the name."""
        return not stems(word).isdisjoint(self.words)

    def spells_differently(self, word: str) -> bool:
        """True when `word` is part of the name here, but none of the records writes it that way."""
        return self.holds(word) and not any(word in r.name_words for r in self.records.values())


@lru_cache(maxsize=8192)
def _bare(word: str) -> str:
    return normalize_arabic(strip_proclitic_token(word), unify_teh_marbuta=True)


def stems(word: str) -> Set[str]:
    return {w.removeprefix("ال") for w in (normalize_arabic(word, unify_teh_marbuta=True), _bare(word))}


def _without_cities(words: List[str]) -> List[str]:
    out: List[str] = []
    i = 0
    while i < len(words):
        names = (tuple(words[i : i + size]) for size in (3, 2, 1))
        city = next((n for n in names if n in _CITY_KEYS or (_bare(n[0]), *n[1:]) in _CITY_KEYS), ())
        if not city:
            out.append(words[i])
        i += len(city) or 1
    return out


def _one_spelling(word: str) -> str:
    """ "Saydnaya" and "Saidnaya"."""
    return word.replace("ay", "ai") if len(word) >= 5 and word.isascii() else word


def _kind_first(words: List[str]) -> List[str]:
    """English can say what a place is at the end: "Homs Citadel" is "Citadel of Homs", "Arwad Citadel Museum" is a museum."""
    before_of = words[: words.index("of")] if "of" in words else words
    kinds = [i for i, w in enumerate(before_of) if w in _ENGLISH_KINDS] or [i for i, w in enumerate(words) if w in _ENGLISH_KINDS]
    return [words[kinds[-1]], *words[: kinds[-1]], *words[kinds[-1] + 1 :]] if kinds else words


def words_key(words: Iterable[str]) -> Key:
    """Words of a name without articles and small words. One word keeps its article: "الشهباء" is not "شهبا"."""
    kept = [_one_spelling(w) for w in _kind_first(list(words)) if w not in _FILLERS]
    if len(kept) < 2:
        return tuple(kept)
    return tuple(_SAME_WORD.get(w, w) for w in (w[2:] if w.startswith("ال") and len(w) >= 5 else w for w in kept))


def _is_name(key: Key) -> bool:
    if len(key) == 1 and (key[0] in GENERIC_WORDS or key[0] in _KINDS_OF_PLACES):
        return False  # "The City Hotel" is not every "hotel"
    return len(key) >= 2 or (len(key) == 1 and len(key[0]) >= 4 and key not in _CITY_KEYS)


def name_key(name: str) -> Key:
    """The name of a record without brackets and without its city: "جامع حلب الكبير" and "الجامع الكبير بحلب" agree.

    The city stays where it makes the name: "قلعة حلب", "القنيطرة الجديدة".
    """
    words = split_words(_SUBTITLE_RE.split(BRACKETS_RE.sub(" ", name).strip())[0])
    key = words_key(_without_cities(words))
    return key if len(key) >= 2 else words_key(words)


def _names_of(name_ar: str, name_en: str, aliases_ar: str) -> Iterator[Tuple[Key, bool]]:
    """Each name of a record, and whether it is the whole name."""
    own_words = set(name_key(name_ar))
    for name in (name_ar, name_en):
        for key in (name_key(name), name_key(_SUBTITLE_RE.sub(" ", name))):
            if _is_name(key):
                yield key, True
        for part in (*BRACKETS_RE.findall(name), *_SUBTITLE_RE.split(name)[1:]):
            if len(part_key := name_key(part.strip("()"))) >= 2:
                yield part_key, False
    # "Site of Palmyra" and "موقع تدمر الأثري" are Palmyra
    for key in (name_key(name_ar), name_key(name_en)):
        if key and key[0] in SITE_WORDS and _is_name(place := tuple(w for w in key if SITE_WORDS.isdisjoint((w, f"ال{w}")))):
            yield place, True
    for alias in aliases_ar.split("|"):
        # Other aliases can be places of their own ("سوق البزورية" on the record of a khan there)
        if len(key := name_key(alias)) >= 2 and set(key) <= own_words:
            yield key, True


def _second_places(name_ar: str, aliases_ar: str) -> Set[Key]:
    """Aliases that the name adds with "and": "تل براك" in "تل موزان وتل براك"."""
    name = split_words(name_ar)
    added = {w.removeprefix("و") for w in name if w.startswith("و")}
    aliases = ((name_key(alias), split_words(alias)) for alias in aliases_ar.split("|"))
    return {key for key, words in aliases if words and words[0] in added and words != name[: len(words)]}


def _parts(key: Key) -> Iterator[Key]:
    """The name with words left out after the first one: "الجامع الكبير" for "الجامع الأموي الكبير"."""
    for size in range(2, len(key)):
        for rest in combinations(key[1:], size - 1):
            yield (key[0], *rest)


def _inner_parts(key: Key) -> Iterator[Key]:
    """Neighbouring words of the name after the first one: "شاطئ الحميدية" for "مخيم شاطئ الحميدية الساحلي"."""
    for start in range(1, len(key) - 1):
        for end in range(start + 2, len(key) + 1):
            yield key[start:end]


@lru_cache(maxsize=4)
def _record_index(db_file: str, _mtime: float) -> Dict[Key, List[NamedRecord]]:
    index: Dict[Key, List[NamedRecord]] = {}
    tables = (*SIGHT_TABLES, *_STAY_TABLES, *_OTHER_TABLES)
    with sqlite3.connect(db_file) as conn:
        rows = conn.execute(
            "SELECT c.source_table, c.slug, c.governorate_id, c.name_ar, c.name_en, p.aliases_ar, p.trust_tier "
            "FROM catalog_index c LEFT JOIN places p ON c.source_table = 'places' AND p.slug = c.slug "
            f"WHERE c.category != 'governorate_hub' AND c.source_table IN ({', '.join('?' for _ in tables)}) ORDER BY c.id;",
            tables,
        ).fetchall()
    for table, slug, governorate, name_ar, name_en, aliases_ar, tier in rows:
        if governorate not in GOVERNORATE_NAMES:
            continue
        verified = tier == VERIFIED_TRUST_TIER
        name_words = frozenset(split_words(f"{name_ar} {name_en}"))
        keys: Dict[Key, bool] = {}
        for key, is_whole in _names_of(name_ar or "", name_en or "", aliases_ar or "" if verified else ""):
            keys[key] = is_whole or keys.get(key, False)
        names = frozenset(key for key, is_whole in keys.items() if is_whole)
        seconds = _second_places(name_ar or "", aliases_ar or "")
        for key, is_whole in keys.items():
            is_stay = table in _STAY_TABLES or key[0] == "فندق"
            is_imported = tier in IMPORTED_TRUST_TIERS
            record = NamedRecord(table, slug, governorate, is_whole, verified, is_imported, is_stay, name_words, names, key in seconds)
            index.setdefault(key, []).append(record)
            if table in SIGHT_TABLES and len(key) <= _MAX_NAME_WORDS:
                for part in set(_parts(key)):
                    index.setdefault(part, []).append(record._replace(is_exact=False))
    return index


@lru_cache(maxsize=4)
def _inner_index(db_file: str, mtime: float) -> Dict[Key, List[NamedRecord]]:
    index: Dict[Key, List[NamedRecord]] = {}
    for key, records in _record_index(db_file, mtime).items():
        for part in _inner_parts(key):
            index.setdefault(part, []).extend(r._replace(is_exact=False) for r in records if r.is_exact)
    return index


def _best_by_governorate(index: Dict[Key, List[NamedRecord]], records: Iterable[NamedRecord]) -> Dict[str, NamedRecord]:
    best: Dict[str, NamedRecord] = {}
    asked_for: Dict[str, NamedRecord] = {}  # the record that has the name in the question
    for record in records:
        known = asked_for.get(record.governorate_id)
        if known is None or record.rank < known.rank:
            asked_for[record.governorate_id] = record
        # The same place can have a better record under its other name ("Krak des Chevaliers", "قلعة الحصن")
        same_place = [
            r for name in sorted(record.names) for r in index.get(name, ())
            if r.is_exact and r.governorate_id == record.governorate_id and r.is_stay == record.is_stay
        ]
        for candidate in (record, *(same_place if record.is_exact and not record.is_one_of_two else ())):
            known = best.get(record.governorate_id)
            if known is None or candidate.rank < known.rank:
                best[record.governorate_id] = candidate
    order = list(GOVERNORATE_NAMES)
    # Areas the guide only describes come last, so that they never push another place out of the answer
    likeliest = sorted(best, key=lambda gid: (is_reference_only(gid), asked_for[gid].rank[:3], order.index(gid)))
    return {gid: best[gid] for gid in likeliest}


def _after_a_letter(span: List[str]) -> List[Key]:
    """The name after "ب", "ع", "ل" or "و", also when no list knows its first word: "بسيرجيلا"."""
    first = span[0]
    return [words_key([first[1:], *span[1:]])] if first[0] in "بعلو" and len(first) > (4 if len(span) == 1 else 2) else []


def _find(index: Dict[Key, List[NamedRecord]], words: List[str], *, stays: bool) -> Optional[Tuple[int, int, Dict[str, NamedRecord]]]:
    """Start, end and records of the longest name in `words`."""
    for size in range(len(words), 0, -1):
        for start in range(len(words) - size + 1):
            span = words[start : start + size]
            if span[0] in _FILLERS or span[-1] in _FILLERS:
                continue
            for key in (words_key(span), words_key([_bare(span[0]), *span[1:]]), *_after_a_letter(span)):
                records = [r for r in index.get(key, ()) if _is_name(key) and r.is_stay == stays]
                if records:
                    return start, start + size, _best_by_governorate(index, records)
    return None


def find_sights(conn: sqlite3.Connection, words: List[str]) -> Optional[Tuple[int, int, Dict[str, NamedRecord]]]:
    """Start and end of the longest name of a sight or another record in `words`, hotels left out, and its record in each governorate."""
    return _find(index_for(conn, _record_index), words, stays=False)


def said_governorates(question: str, name_words: Set[str]) -> List[str]:
    """Governorates that the question says outside the name: "بحماة" in "قصر العظم بحماة"."""
    rest = [w for w in _WORD_RE.findall(normalize_arabic(question)) if name_words.isdisjoint(stems(w))]
    return extract_locations(" ".join(rest), " ".join(map(strip_proclitic_token, rest)))[0]


def find_named_records(
    conn: sqlite3.Connection, question: str, dictionary: Iterable[LexiconMatch], subject_tokens: Iterable[str], *, stays: bool,
    inner: bool = False,
) -> Optional[NameMatch]:
    """The record name that covers most words of the question, also through the dictionary's spelling ("qasr el azem").

    `stays` looks among hotels, else among all other records. `inner` looks for words from the middle of a name.
    """
    index = index_for(conn, _inner_index if inner else _record_index)
    asked = set(split_words(question))
    best: Optional[NameMatch] = None
    covered = 0
    # A name as the guide writes it, "Al-Bara (Dead Cities)": the brackets only explain it
    without_brackets = BRACKETS_RE.sub(" ", question)
    for text, asked_words, governorate in ((without_brackets, None, ""), (question, None, ""), *((m.canonical_ar, m.matched_words, m.governorate_id) for m in dictionary)):
        if best and without_brackets != question:
            break
        words = split_words(text)
        # "جامع حلب الكبير" is found without its city, "قلعة حلب" only with it
        for spelling in (_without_cities(words), words):
            found = _find(index, spelling, stays=stays)
            if found is None or governorate in GOVERNORATE_NAMES and governorate not in found[2]:
                continue  # "Qatana" is a town near Damascus. The dictionary writes it like Qatna, the ancient city in Homs
            start, end, records = found
            name_words = _without_cities(list(asked_words)) if asked_words else spelling[start:end]
            # Of two readings of the same words, the whole name wins: "Qalat al-Hosn" is the castle, not its museum
            if (len(name_words), any(r.is_exact for r in records.values())) <= (covered, best is not None and best.is_exact):
                continue
            used = {stem for word in name_words for stem in stems(word)}
            is_whole = _is_all(subject_tokens, used) or any(
                # "Serjilla (Dead Cities)", "Monastery of Saint Moses (Deir Mar Musa)": the rest is its other name
                r.is_exact and _is_all(subject_tokens, set(r.name_words)) for r in records.values()
            )
            if not is_whole and len(name_words) < len(words_key(spelling[start:end])):
                continue  # "صلاح الدين" in a longer question is the man, not his castle
            governorates = said_governorates(question, used)
            if not set(governorates) & set(records) and any(
                all(w in r.name_words or _bare(w) in r.name_words for w in asked) for r in records.values()
            ):
                governorates = []  # The city belongs to the name: "فندق بادية الشام" is in Deir ez-Zor
            # "قطنا" is Qatna in Homs, and a town near Damascus that no record has for its name
            elsewhere = [
                m.governorate_id for m in dictionary
                if is_whole and not asked_words and m.governorate_id in GOVERNORATE_NAMES and set(m.matched_words) == set(spelling[start:end])
                and any(words_key(split_words(m.canonical_ar)) in r.names for r in records.values())
            ]
            known, covered = list(dict.fromkeys([*records, *elsewhere])), len(name_words)
            best = NameMatch(words_key(spelling[start:end]), known, list(records), records, governorates, is_whole, covered)
    return best


def _is_all(subject_tokens: Iterable[str], name_words: Set[str]) -> bool:
    return not any(t not in _FILLERS and name_words.isdisjoint(stems(t)) for t in subject_tokens)


def find_shared_word(conn: sqlite3.Connection, question: str, subject_tokens: Iterable[str]) -> Optional[NameMatch]:
    """One word that names places or quarters in several governorates ("العزيزية", "Shahba")."""
    for word, spelled, similar in match_shared_words(conn, question):
        records: Dict[str, NamedRecord] = {}
        for slug in (s for e in similar for s in match_verified_places(conn, e.canonical_ar)):
            governorate = conn.execute("SELECT governorate_id FROM places WHERE slug = ?;", (slug,)).fetchone()[0]
            records.setdefault(governorate, NamedRecord("places", slug, governorate, True, True, False, False, frozenset()))
        order = list(GOVERNORATE_NAMES)
        known = sorted({e.governorate_id for e in similar}, key=lambda g: (is_reference_only(g), order.index(g)))
        used = stems(word)
        return NameMatch(
            words=(word,),
            governorates=known,
            likeliest=[g for g in known if g in {e.governorate_id for e in spelled}],
            records={g: records[g] for g in known if g in records},
            named_governorates=said_governorates(question, used),
            is_whole_question=_is_all(subject_tokens, used),
            covered_words=1,
        )
    return None


@lru_cache(maxsize=4096)
def whole_names(name_ar: str, name_en: str = "") -> FrozenSet[Key]:
    """The names of a record in Arabic and English, each of two words or more: one word can name many things."""
    return frozenset(key for key, is_whole in _names_of(name_ar, name_en, "") if is_whole and len(key) >= 2)


def is_named(name_ar: str, name_en: str, words: Key) -> bool:
    """True when `words` is the whole Arabic or English name, or what it begins with: "دير مار موسى" + "في القلمون"."""
    if any(is_whole and key == words for key, is_whole in _names_of(name_ar, name_en, "")):
        return True
    bare = [w.removeprefix("ال") for w in words]
    for key in (name_key(name_ar), name_key(name_en)):
        rest = [w.removeprefix("ال") for w in key if SITE_WORDS.isdisjoint((w, f"ال{w}"))]
        if rest[: len(bare)] == bare:
            return True
    return False


def is_name_within(short: Key, long: Key) -> bool:
    """True when `short` is `long`, or that name with words left out after the first one."""
    rest = iter(long)
    return len(short) >= 2 and long[:1] == short[:1] and all(w in rest for w in short)


def carries_name(name: str, words: Key) -> bool:
    """True when `words` is the name in `name`, or that name with words left out."""
    return is_name_within(words, name_key(name))
