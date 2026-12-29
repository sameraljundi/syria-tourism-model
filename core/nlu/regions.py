"""Parts of the country that are no governorate: "شو في بالساحل السوري؟", "castles in central Syria".

A question about one of them is about each of its governorates. The answer names them, because people draw these borders in different ways.
"الجزيرة السورية" and "حوران" are in the lexicon, as other names of one governorate.
"""

from __future__ import annotations

import re
from typing import Iterable, List, NamedTuple, Set, Tuple


class Region(NamedTuple):
    name_ar: str
    name_en: str
    governorates: Tuple[str, ...]
    pattern: re.Pattern[str]


def _side(adjective: str, noun: str, english: str) -> re.Pattern[str]:
    """ "المنطقة الشرقية", "الشرق السوري", "شرقي سوريا", "eastern Syria", "the east of Syria"."""
    arabic = rf"(?:منطقه|محافظات|مدن) (?:ال)?{adjective}|{noun} السوري|{noun}ي? سوري[اه]|سوري[اه] (?:ال)?{adjective}"
    return re.compile(rf"(?<!\S)(?:\S{{0,3}}(?:{arabic})|(?:the )?{english}(?: part)?(?: of)? syria)(?!\S)")


REGIONS = {
    "coast": Region("الساحل السوري", "Syrian coast", ("latakia", "tartus"), re.compile(
        # "الساحل اللبناني" and "the coast of Turkey" are other coasts
        r"(?<!\S)(?:و?(?:ال|عال|بال|لل|هال)ساحل(?: السوري)?(?! ال\S+ي(?!\S))|\S{0,3}ساحل سوري[اه]|\S{0,3}(?:منطقه|محافظات|مدن) (?:ال)?ساحليه"
        r"|(?:the )?(?:syrian |syria s |mediterranean )?(?:coast(?:al|line)?|seaside)(?: of syria| in syria| region| area)?(?! of))(?!\S)"
    )),
    # The two-word sides come first: "شمال شرق سوريا" is not "شرق سوريا"
    "northeast": Region("شمال شرق سوريا", "northeastern Syria", ("al_hasakah", "raqqa", "deir_ez_zor"), re.compile(
        r"(?<!\S)(?:\S{0,3}شمالي? شرقي? سوري[اه]|\S{0,3}شمال (?:ال)?شرقي السوري|\S{0,3}منطقه الجزيره|(?:the )?north ?east(?:ern)?(?: of)? syria)(?!\S)"
    )),
    "northwest": Region("شمال غرب سوريا", "northwestern Syria", ("idlib", "aleppo"), re.compile(
        r"(?<!\S)(?:\S{0,3}شمالي? غربي? سوري[اه]|\S{0,3}شمال (?:ال)?غربي السوري|(?:the )?north ?west(?:ern)?(?: of)? syria)(?!\S)"
    )),
    "east": Region("المنطقة الشرقية", "eastern Syria", ("deir_ez_zor", "raqqa", "al_hasakah"), _side("شرقيه", "شرق", "east(?:ern)?")),
    "south": Region("الجنوب السوري", "southern Syria", ("daraa", "as_suwayda", "quneitra"), _side("جنوبيه", "جنوب", "south(?:ern)?")),
    "north": Region("الشمال السوري", "northern Syria", ("aleppo", "idlib"), _side("شماليه", "شمال", "north(?:ern)?")),
    "centre": Region("المنطقة الوسطى", "central Syria", ("homs", "hama"), _side("وسطي", "وسط", "(?:central|cent(?:re|er)|middle)")),
}


_ANOTHER_COUNTRY = re.compile(
    r"(?<!\S)(?:\S{0,3}(?:لبنان|تركيا|الاردن|العراق|فلسطين|قبرص|مصر|اليونان)|(?:ال)?(?:لبناني|تركي|مصري)ه?"
    r"|leban(?:on|ese)|turk(?:ey|ish)|jordan(?:ian)?|iraqi?|cyprus|egypt(?:ian)?|greece)(?!\S)"
)
# "the Greek coast" and "Gold Coast hotel" are other coasts: before "coast" stands one of these words, or nothing
_BEFORE_THE_COAST = frozenset(
    "the a our your whole entire on by at in near along to from around off and or for of about which any best nice visit is are syria syrian mediterranean".split()
)


def find_regions(words: str) -> Tuple[List[str], Set[str]]:
    """The regions in a message, and the words that name them. `words` are normalized and without punctuation."""
    text = words.replace("ة", "ه")
    names: List[str] = []
    named: Set[str] = set()
    if _ANOTHER_COUNTRY.search(text):
        return names, named
    for name, region in REGIONS.items():
        if found := region.pattern.search(text):
            before = text[: found.start()].split()
            its_words = words.split()[len(before) : len(before) + len(found.group().split())]
            if its_words[0].startswith(("coast", "seaside")) and before and before[-1] not in _BEFORE_THE_COAST:
                continue
            names.append(name)
            named.update(its_words)
            # "شمال شرق سوريا" is not "شرق سوريا" too
            text = text[: found.start()] + re.sub(r"\S", "#", found.group()) + text[found.end() :]
    return names, named


def governorates_of(names: Iterable[str]) -> List[str]:
    return list(dict.fromkeys(g for name in names for g in REGIONS[name].governorates))
