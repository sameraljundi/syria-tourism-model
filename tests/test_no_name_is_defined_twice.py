"""A second `_IN_TOWN_KM` in one module silently changed the distance that the road answers use."""

from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path
from typing import List

import pytest

ROOT = Path(__file__).resolve().parent.parent
MODULES = sorted(p.relative_to(ROOT).as_posix() for folder in ("core", "search_geo", "web") for p in (ROOT / folder).rglob("*.py"))


def names_defined_twice(source: str) -> List[str]:
    """Constants, functions and classes at the top of a module. A name that is built up from itself does not count."""
    count: Counter[str] = Counter()
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not node.decorator_list:
            count[node.name] += 1
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            used = {n.id for n in ast.walk(node.value) if isinstance(n, ast.Name)}
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            count.update(n.id for t in targets for n in ast.walk(t) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id not in used)
    return [name for name, times in count.items() if times > 1]


@pytest.mark.parametrize("module", MODULES)
def test_no_name_is_defined_twice(module: str) -> None:
    assert names_defined_twice((ROOT / module).read_text(encoding="utf-8")) == []


def test_the_clash_that_was_missed_is_found() -> None:
    assert names_defined_twice("_IN_TOWN_KM = 4.0\n_IN_TOWN_KM = 2.0\n") == ["_IN_TOWN_KM"]
    assert names_defined_twice("A = [1]\nA = A + [2]\n") == []
