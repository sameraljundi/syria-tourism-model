"""Questions and answers that travelers agreed to share, kept for review on the server that runs the app.

Off until `SYRIA_PWA_ANSWER_LOG_DIR` names a folder. The phone asks once and sends nothing before a yes
(`web/pwa/answer_feedback.js`). Nothing here changes an answer: `scripts/review_answers.py` lists what a person should
look at, and new facts still go through the curation gate.

No name, account, address or location is stored, only the day. Phone and card numbers are removed, and questions about
health, emergencies and complaints are refused, here as well as on the phone.
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from core.ingress import redact_for_sharing
from core.nlu import analyze_message, shareable_question

# Anyone who can open the page can send answers, so the file must not grow without end
MAX_ANSWERS = 100_000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS answers (
    id TEXT PRIMARY KEY,
    day TEXT NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    dialect TEXT NOT NULL,
    mode TEXT NOT NULL,
    verdict TEXT NOT NULL,
    intent TEXT NOT NULL,
    made_on TEXT NOT NULL,
    sources_json TEXT NOT NULL,
    rating TEXT
);
"""


class SharedAnswer(BaseModel):
    """One question and its answer, as the phone sends it. Sent again with the same id when it is rated."""

    id: str = Field(..., pattern=r"^[0-9a-f]{32}$")
    question: str = Field(..., min_length=1, max_length=2000)
    answer: str = Field(..., min_length=1, max_length=8000)
    dialect: str = Field(default="msa", max_length=20)
    mode: str = Field(default="", max_length=40)
    verdict: str = Field(default="", max_length=40)
    made_on: Literal["server", "phone"] = "server"
    # `table/slug` of the records used
    sources: List[Annotated[str, Field(max_length=200)]] = Field(default_factory=list, max_length=10)
    rating: Optional[Literal["up", "down"]] = None


class SharedAnswers(BaseModel):
    answers: List[SharedAnswer] = Field(..., min_length=1, max_length=50)


def answer_log_from_env() -> Optional["AnswerLog"]:
    folder = os.getenv("SYRIA_PWA_ANSWER_LOG_DIR", "").strip()
    return AnswerLog(Path(folder)) if folder else None


class AnswerLog:
    def __init__(self, folder: Path) -> None:
        self.db_path = Path(folder) / "answers.sqlite"

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.executescript(_SCHEMA)
        return conn

    def add(self, answers: List[SharedAnswer]) -> int:
        """Store the answers that may be kept, and give their number. A known id only gets its new rating."""
        today = datetime.now(timezone.utc).date().isoformat()
        rows = []
        for item in answers:
            turn, frame = analyze_message(item.question)
            question = shareable_question(turn, frame)
            if question is None:
                continue
            rows.append((
                item.id, today, question, redact_for_sharing(item.answer), item.dialect, item.mode, item.verdict,
                frame.primary_intent, item.made_on, json.dumps(item.sources), item.rating,
            ))
        with closing(self._connect()) as conn, conn:
            if conn.execute("SELECT COUNT(*) FROM answers;").fetchone()[0] >= MAX_ANSWERS:
                return 0
            conn.executemany(
                "INSERT INTO answers VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET rating = excluded.rating;",
                rows,
            )
        return len(rows)

    def since(self, first_day: date) -> List[Dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute("SELECT * FROM answers WHERE day >= ? ORDER BY day, rowid;", (first_day.isoformat(),))
            return [dict(row) for row in rows]
