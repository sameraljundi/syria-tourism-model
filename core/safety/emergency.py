"""Emergency detector that runs before every other routing rule.

It works from word groups ("pain" near "chest", "can't" near "breathe") instead of
fixed phrases, so everyday wording is caught as well as textbook wording. The rules
and the reply texts live in `emergency_rules.json`, which the phone page also uses
when there is no connection.
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

RULES_PATH = Path(__file__).with_name("emergency_rules.json")

_LETTER_MAP = str.maketrans(
    {
        "ٱ": "ا", "ى": "ي", "ة": "ه", "ء": None, "ـ": None, "ı": "i", "'": None, "’": None,
        **{chr(0x0660 + d): str(d) for d in range(10)},
        **{chr(0x06F0 + d): str(d) for d in range(10)},
    }
)
_REPEAT_RE = re.compile(r"([^\W\d])\1{2,}")
_NON_WORD_RE = re.compile(r"[^0-9a-z\u0621-\u064a]+")
_PLURAL_WAW_RE = re.compile(r"([\u0621-\u064a]{2})وا(?= )")


_Span = Tuple[int, int]


class EmergencyMatch(NamedTuple):
    """The rule that fired and which service the traveler needs."""

    rule_id: str
    service: str
    code: str


class _Rule(NamedTuple):
    rule_id: str
    service: str
    groups: Tuple[str, ...]
    window: int
    unless: Tuple[str, ...]
    opens: bool


class _RuleSet(NamedTuple):
    services: Dict[str, Dict[str, str]]
    groups: Dict[str, "re.Pattern[str]"]
    rules: Tuple[_Rule, ...]


# Groups of words for a person, in `emergency_rules.json`
_SOMEBODY = ("person", "child", "stranger", "passer_by", "own_body", "us")


def normalize_for_emergency(text: str) -> str:
    """Return space-padded words with spelling variants, punctuation and stretched letters evened out."""
    out = unicodedata.normalize("NFKD", (text or "").lower())
    out = "".join(ch for ch in out if not unicodedata.category(ch).startswith("M"))
    out = _REPEAT_RE.sub(r"\1", out.translate(_LETTER_MAP))
    out = f" {_NON_WORD_RE.sub(' ', out).strip()} "
    return _PLURAL_WAW_RE.sub(r"\1و", out)


@lru_cache(maxsize=1)
def _load_rules() -> _RuleSet:
    raw: Dict[str, Any] = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    groups: Dict[str, "re.Pattern[str]"] = {}
    for name, alternatives in raw["groups"].items():
        body = "|".join(alternatives)
        for macro, value in raw["macros"].items():
            body = body.replace("{" + macro + "}", value)
        groups[name] = re.compile(f" [وف]?(?:{body})(?= )")
    order = {service: i for i, service in enumerate(raw["services"])}
    rules = tuple(
        _Rule(
            rule_id=r["id"],
            service=r["service"],
            groups=tuple(r["all"]),
            window=int(r["window"]),
            unless=tuple(r.get("unless", [])) + tuple(raw["unless_any"]),
            opens=bool(r.get("opens")),
        )
        for r in sorted(raw["rules"], key=lambda r: order[r["service"]])
    )
    return _RuleSet(services=raw["services"], groups=groups, rules=rules)


def rule_words() -> List[str]:
    """The Arabic words that the rules look for, for whoever has to spell them: "خطفو", "مخطوف", "قذيفه"."""
    return _words_looked_for(r"[\u0621-\u064a]{3,}")


def english_rule_words() -> List[str]:
    """The same in Latin letters: "fire", "breathing", "stolen"."""
    return _words_looked_for(r"(?<![a-z\\])[a-z]{3,}(?![a-z?*])")


def _words_looked_for(pattern: str) -> List[str]:
    raw: Dict[str, Any] = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    looked_for = {group for rule in raw["rules"] for group in rule["all"]}
    return sorted({word for group in looked_for for word in re.findall(pattern, " ".join(raw["groups"][group]))})


def _within_window(spans: List[List[_Span]], window: int) -> bool:
    """True when one span can be picked from each list with at most `window` words between them."""
    for _, end in sorted({s for group in spans for s in group}):
        if all(any(end <= e and s <= end + window for s, e in group) for group in spans):
            return True
    return False


def detect_emergency(text: str) -> Optional[EmergencyMatch]:
    """Return the most urgent matching emergency, or None."""
    words = normalize_for_emergency(text)
    if not words.strip():
        return None
    ruleset = _load_rules()
    found: Dict[str, List[_Span]] = {}

    def spans(group: str) -> List[_Span]:
        if group not in found:
            found[group] = [
                (words.count(" ", 0, m.start()), words.count(" ", 0, m.end()))
                for m in ruleset.groups[group].finditer(words)
            ]
        return found[group]

    for rule in ruleset.rules:
        hits = [spans(g) for g in rule.groups]
        if not all(hits) or not _within_window(hits, rule.window):
            continue
        if any(spans(g) for g in rule.unless):
            continue
        if rule.opens and not any(start == 0 for start, _ in hits[0]):
            continue
        return EmergencyMatch(rule.rule_id, rule.service, ruleset.services[rule.service]["code"])
    return None


def asks_something(text: str) -> bool:
    """True for a question or a wish: "شو", "وين", "بدي", "where", "tell me"."""
    return "?" in text or "؟" in text or _has_group(text, "asks")


def tells_what_happened(text: str) -> bool:
    """True for a message that asks nothing and says something about a person ("بنتي", "حدا", "my hand").

    An emergency in words that no rule knows still reads like this, and a travel question hardly ever does.
    """
    return not asks_something(text) and any(_has_group(text, group) for group in _SOMEBODY)


def calls_for_help(text: str) -> bool:
    """True for "ساعدوني" and "النجدة", whatever else the message says. "ساعدني" and "help me" also ask for a hotel."""
    return _has_group(text, "cry_for_help")


def _has_group(text: str, group: str) -> bool:
    return bool(_load_rules().groups[group].search(normalize_for_emergency(text)))


def emergency_reply(service: str, *, is_en: bool = False) -> str:
    """Fixed reply text for a service. No model ever writes this text."""
    entry = _load_rules().services.get(service) or _load_rules().services["ambulance"]
    return entry["en" if is_en else "ar"]
