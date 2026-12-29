"""The data that phones download is the one that today's records and spelling rules give.

Search words are written into the pack when it is built. After a change to `strip_proclitic_token` the server read questions
in the new way and still searched words that were cut in the old way, and no test noticed.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Dict, List, Tuple

from search_geo.query_engine import DEFAULT_DB_PATH
from search_geo.sqlite_builder import build_offline_sqlite_db


def _rows(path: Path) -> Dict[str, List[Tuple]]:
    with closing(sqlite3.connect(path)) as conn:
        tables = [name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        return {t: conn.execute(f'SELECT * FROM "{t}"').fetchall() for t in tables}


def test_a_new_build_gives_the_same_pack(tmp_path: Path) -> None:
    new = tmp_path / "pack.sqlite"
    build_offline_sqlite_db(new)
    committed, rebuilt = _rows(DEFAULT_DB_PATH), _rows(new)
    changed = sorted(t for t in committed.keys() | rebuilt.keys() if committed.get(t) != rebuilt.get(t))
    assert not changed, "run `python -m search_geo.sqlite_builder` and commit data/offline_pack"
