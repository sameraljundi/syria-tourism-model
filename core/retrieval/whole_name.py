"""The place that a question is about, and whether a record carries its whole name.

Search finds records by single words. The stadium of Deir ez-Zor has the word "Deir", so it came up for "what to see in Deir Hafir?",
a town in Aleppo Governorate. Such a record is no answer: one that says nothing of Deir Hafir has to stay out.
"""

from __future__ import annotations

import re
import sqlite3
from typing import Any, Collection, FrozenSet, Iterable, List, NamedTuple, Optional, Tuple

from core.governorates import GOVERNORATE_NAMES
from core.ingress.common_words import is_plain_english
from core.nlu.lexicons import LATIN_ARTICLES, PLACE_KINDS, TOKEN_GOVERNORATE_ALIASES
from core.nlu.only_asks import beside_places, words_left
from core.retrieval.lexicon import LexiconMatch, match_place_and_dish_names, split_words, unjoined_forms

# "How do I get to Azaz?" and "can I go to Azaz?" ask for the road
ASKS_WHAT_TO_SEE_RE = re.compile(
    r"(?<!\w)(?:what (?:to|can|could|should) (?:i |we |you )?(?:see|visit|do)|what (?:is|s)(?: there)?(?: to (?:see|visit|do))? in|(?:places|sights|things|attractions)(?: to (?:see|visit|do))?|sightseeing|where (?:to|can|could|should|do) (?:i |we |you )?go in|"
    r"وين (?:فيني |فينا |بقدر |منقدر |ممكن )?[ابنم]{0,2}روح(?= ب| في )|شو (?:في|فيه|فيها)|(?:شو|وين) (?:فيني |بقدر |ممكن )?[ابن]?(?:شوف|زور)|اماكن|معالم)(?!\w)"
)
ASKS_WHERE_IT_IS_RE = re.compile(
    r"(?<!\w)(?:where (?:exactly |in syria )?(?:is|s)|(?:in )?(?:what|which) (?:governorate|province|region|part of syria) is|(?:located|situated)|"
    r"(?:وين|فين|اين)(?: (?:ب?تقع|موجوده?|صايره?|بتصير|بتجي))?|(?:ب|في )(?:اي|ايا|انو) (?:محافظه|منطقه))(?!\w)"
)
TELL_ME_ABOUT_RE = re.compile(r"(?<!\w)(?:tell (?:me|us) about|(?:احكي|خبر)(?:لي|لنا|ني|نا)? عن)(?!\w)")
BESIDE_A_TOWN = frozenset("the city town village of in syria syrian map on please and مدينه بلده قريه منطقه في بسوريا سوريا سوريه بسوريه الخريطه عالخريطه علي هي هو يا لو سمحت".split())

_MOST_WORDS_OF_A_NAME = 4
# A door and a hill are words of many names, but Al-Bab and Al-Tall are towns
_TOWNS_LIKE_A_THING = frozenset({"باب", "bab", "تل", "tall", "tell", "tal", "tel"})
_COMMON_NOUNS = frozenset(form for kind in PLACE_KINDS for word in split_words(kind) for form in (word, word.removeprefix("ال"))) | _TOWNS_LIKE_A_THING | {"سد", "عين", "ain", "ayn", "ein"}
_ZOR_RE = re.compile(r"(?:[aei]?[lsz])?[sz]+[aeou]+r")  # "Deir ezzor", "Deir Essor"
_OF_A_GOVERNORATE = frozenset(split_words(" ".join(name for names in GOVERNORATE_NAMES.values() for name in names)))
_GOVERNORATE_OF_WORD = {word: governorate for alias, governorate in TOKEN_GOVERNORATE_ALIASES.items() for word in split_words(alias)}
_NO_PLACES = {"food_dish", "activity_craft", "intent_phrase"}
_NEAR = frozenset({"جنب", "قرب", "قريب", "قريبه", "حوالين", "حوالي", "حول", "بجانب", "near", "nearby", "around", "beside", "close", "next"})
_BEFORE_A_TOWN = frozenset({"مدينه", "بلده", "قرب", "city", "town", "of", "near"})


class AskedPlace(NamedTuple):
    words: Tuple[str, ...]  # of its name, as far as they tell it from other places: "hafir"
    known_as: Tuple[LexiconMatch, ...]  # the entries of the dictionary with this whole name
    written: Tuple[str, ...] = ()  # the name with the words for a road or a castle: "طريق ظهر الجبل"

    @property
    def governorates(self) -> List[str]:
        return list(dict.fromkeys(e.governorate_id for e in self.known_as))


def place_asked_about(conn: sqlite3.Connection, text: str, subject_tokens: Collection[str]) -> Optional[AskedPlace]:
    """Deir Hafir for "what to see in Deir Hafir?", "where is Deir Hafir?" and "tell me about Deir Hafir". None for "what to see in winter?"."""
    message = " ".join(split_words(text))
    asks = next((p for p in (TELL_ME_ABOUT_RE, ASKS_WHERE_IT_IS_RE, ASKS_WHAT_TO_SEE_RE) if p.search(message)), None)
    if asks is None:
        return None
    rest = [w for w in asks.sub(" ", message).split() if w not in BESIDE_A_TOWN and w not in LATIN_ARTICLES and w != "ب"]
    looked_for = {form for token in subject_tokens for form in _bare_forms(token)}  # "where can I go today" looks for no name
    names = {w for w in rest if not _says_no_name(w) and not looked_for.isdisjoint(_bare_forms(w))}
    entries = match_place_and_dish_names(conn, text)
    if any(e.category in _NO_PLACES for e in entries) or not _NEAR.isdisjoint(rest):
        return None  # "rose distillation", "near the Turkish border"
    known = tuple(e for e in entries if e.governorate_id in GOVERNORATE_NAMES and not _OF_A_GOVERNORATE.issuperset(split_words(e.canonical_ar)))
    for entry in known:
        of_it = [w for w in rest if not set(entry.matched_words).isdisjoint(unjoined_forms(w))]
        if beside_places(" ".join(of_it)):  # "Damascus" and "Masyaf" stand for more than one place
            others = {g for w in rest if w not in of_it for form in unjoined_forms(w) if (g := _GOVERNORATE_OF_WORD.get(form))}
            if not names <= set(of_it) or not others <= {e.governorate_id for e in known}:
                return None  # "where is my son in Manbij?", "As-Suwayda and Jaramana"
            if names_a_kind_of_place(of_it):
                return None  # "what is in the citadel?" can mean each of them
            return AskedPlace(tuple(of_it), tuple(e for e in known if e.matched_words == entry.matched_words))
    is_a_deir = rest[:1] == ["deir"] and len(rest) > 1 and not _ZOR_RE.fullmatch(rest[1])
    if not all(beside_places(w) for w in rest[is_a_deir:]):
        return None  # "activities in Kassab on Friday"
    words = tuple(w for w in rest if w in names and _COMMON_NOUNS.isdisjoint(_bare_forms(w)))
    return AskedPlace(words, (), tuple(rest)) if words and 2 <= len(rest) <= _MOST_WORDS_OF_A_NAME else None


def is_about(record: Any, place: AskedPlace) -> bool:
    """True when the record can be about `place`.

    In the governorate that the dictionary gives for the place, one word of its name is enough. Elsewhere, and for a place that
    the dictionary does not know, the record has to have the whole name.
    """
    spelled = [_bare_forms(w) for w in place.words]
    is_there = record.governorate_id in place.governorates
    if len(spelled) == 1 and not _TOWNS_LIKE_A_THING.isdisjoint(spelled[0]):
        # "حمام الباب الأحمر" is not in the town of Al-Bab
        in_name = any(_stands_alone(part, spelled[0]) for part in _parts(f"{record.name_ar} ({record.name_en}"))
        return is_there and (in_name or any(_stands_alone(part, spelled[0], after=_BEFORE_A_TOWN) for part in _parts(f"{record.summary_ar} ({record.summary_en}")))
    names, text = split_words(f"{record.name_ar} {record.name_en} {record.aliases_ar}"), split_words(f"{record.summary_ar} {record.summary_en}")
    in_names, in_text = ({form for word in words for form in _bare_forms(word)} for words in (names, text))
    if is_there:
        called = [w for e in place.known_as for w in split_words(f"{e.canonical_ar} {e.canonical_en}") if w not in _OF_A_GOVERNORATE]  # "إزرع" for "Izraa"
        own = [forms for forms in (*spelled, *map(_bare_forms, called)) if _COMMON_NOUNS.isdisjoint(forms) and LATIN_ARTICLES.isdisjoint(forms)] or spelled
        return any(_is_spelled(word, form, loosely=True) for forms in own for form in forms for word in in_names | in_text)
    if all(any(_is_spelled(name, form, loosely=not place.known_as, at_least=2) for name in in_names for form in forms) for forms in spelled):
        return True
    return not place.known_as and _has_in_a_row(text, place.words)


def recorded_in(conn: sqlite3.Connection, place: AskedPlace, governorates: Collection[str]) -> List[str]:
    """Those of `governorates` where a bus line or the list of its areas has this name ("Dahr al-Jabal" in As-Suwayda)."""
    marks = ",".join("?" * len(governorates))
    rows = conn.execute(
        f"SELECT governorate_id, name_ar || ' . ' || name_en || ' . ' || COALESCE(summary_ar, '') || ' . ' || COALESCE(summary_en, '') FROM catalog_index WHERE governorate_id IN ({marks}) "
        f"UNION ALL SELECT id, COALESCE(sub_areas_ar, '') FROM governorates WHERE id IN ({marks});", [*governorates, *governorates],
    )
    return list(dict.fromkeys(governorate for governorate, text in rows if _has_in_a_row(split_words(text), place.written)))


def names_a_kind_of_place(words: Collection[str]) -> bool:
    """True for "الجامعة" and "the castle", although quarters are called so. Al-Bab and Al-Tall are towns."""
    return all(not _COMMON_NOUNS.isdisjoint(_bare_forms(w)) and _TOWNS_LIKE_A_THING.isdisjoint(_bare_forms(w)) for w in words)


def _says_no_name(word: str) -> bool:
    """True for "nice", "today" and "Aleppo", which are no part of the name of another place."""
    return word.isascii() and is_plain_english(word) or not words_left(word)


def _bare(word: str) -> str:
    return word.removeprefix("ال") if len(word) >= 4 else word


def _bare_forms(word: str) -> FrozenSet[str]:
    return frozenset(_bare(form) for form in unjoined_forms(word))


def _is_spelled(name: str, word: str, *, loosely: bool, at_least: int = 3) -> bool:
    """ "Mayadin" and "Mayadeen" are one name, "الحلبي" has "حلب" in it, and "تل" is no part of "تلفريك". "Qatna" is not "Qatana" near Damascus."""
    if name == word or len(word) >= 4 and name.startswith(word):
        return True
    return loosely and name.isascii() and word.isascii() and len(consonants(word)) >= at_least and consonants(name) == consonants(word)


def consonants(word: str) -> str:
    return re.sub(r"[aeiouy]|h$", "", re.sub(r"(\w)\1", r"\1", word))


def _has_in_a_row(words: List[str], name: Iterable[str]) -> bool:
    wanted, said = ([_bare_forms(w) for w in text if w not in LATIN_ARTICLES] for text in (name, words))
    return bool(wanted) and any(all(a & b for a, b in zip(wanted, said[i:])) for i in range(len(said) - len(wanted) + 1))


def _parts(text: str) -> List[List[str]]:
    """The words between brackets, full stops and dashes."""
    return [split_words(part) for part in re.split(r"[()،,.:–—]| - ", text)]


def _stands_alone(words: List[str], names: FrozenSet[str], *, after: Optional[FrozenSet[str]] = None) -> bool:
    """True for "near Al-Bab" and "كراج الباب", not for "حمام الباب الأحمر", "Bab al-Ahmar" and "باب الهوى"."""
    for i, word in enumerate(words):
        has_article = word.startswith("ال") and word[2:] in names or word in names and i > 0 and words[i - 1] in LATIN_ARTICLES
        before = words[i - 1 - word.isascii()] if i > word.isascii() else ""
        goes_on = i + 1 < len(words) and (words[i + 1].startswith("ال") or words[i + 1] in LATIN_ARTICLES)
        if has_article and not goes_on and (after is None or before in after):
            return True
    return False
