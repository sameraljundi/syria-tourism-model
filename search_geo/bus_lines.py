"""The names and stops of the bus lines in both languages, from `data/content/bus_lines_v1.yaml`."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Tuple

import yaml

_INVISIBLE = re.compile("[\u200e\u200f\u202a-\u202e]")


def line_key(name: str) -> str:
    return " ".join(_INVISIBLE.sub("", name).split())


class BusLineNames(NamedTuple):
    lines: Dict[str, List[str]]
    say_no_place: List[str]
    stops: Dict[str, str]
    elsewhere: List[Dict[str, str]]

    @classmethod
    def read(cls, root: Path) -> "BusLineNames":
        data = yaml.safe_load((root / "data" / "content" / "bus_lines_v1.yaml").read_text(encoding="utf-8"))
        return cls(data["lines"], data["say_no_place"], data["stops"], data["in_the_wrong_city"])

    def is_of_another_city(self, line: Mapping[str, Any]) -> bool:
        return any(line.get("city_id") == e["city_id"] and str(line.get("name_ar")).startswith(e["starts_with"]) for e in self.elsewhere)

    def of(self, name_ar: str, name_en: str) -> Tuple[str, str, str]:
        """Its two names and its stops as JSON. A line that says no place keeps its name and has no stops."""
        stops = self.lines.get(line_key(name_ar), [])
        if not stops:
            return name_ar, name_en, "[]"
        ends = list(dict.fromkeys((stops[0], stops[-1])))
        return " – ".join(ends), " – ".join(self.stops[stop] for stop in ends), self.in_both_languages(stops)

    def in_both_languages(self, stops: Iterable[str]) -> str:
        return json.dumps([[stop, self.stops[stop]] for stop in stops], ensure_ascii=False)

    @staticmethod
    def stops_of(line: Mapping[str, Any], *, is_en: bool) -> str:
        """For the search index, without "bus" or "stop": "where is the bus" names no line."""
        return (", " if is_en else "، ").join(stop[is_en] for stop in json.loads(str(line["stops_json"])))
