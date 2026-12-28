"""List the questions and answers that travelers shared, so a person can decide what to fix.

    python scripts/review_answers.py                      # the last 30 days, from SYRIA_PWA_ANSWER_LOG_DIR
    python scripts/review_answers.py --dir FOLDER --days 7
    python scripts/review_answers.py --export good.jsonl --rating up

Nothing here changes the guide. A new fact still goes through the curation gate, and a good answer becomes training or
test data only after a person has read it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))

from search_geo.arabic_normalizer import normalize_arabic  # noqa: E402
from web.answer_log import AnswerLog  # noqa: E402

NOT_FOUND = "UNKNOWN_NAMED_ENTITY"


def report(rows: List[Dict[str, Any]]) -> str:
    """Unanswered questions first, most asked first, then the answers marked wrong with their records."""
    unanswered = [row for row in rows if row["verdict"] == NOT_FOUND]
    wrong = [row for row in rows if row["rating"] == "down" and row["verdict"] != NOT_FOUND]
    good = sum(row["rating"] == "up" for row in rows)
    lines = [f"{len(rows)} questions: {len(unanswered)} not answered, {len(wrong)} marked wrong, {good} marked good."]

    lines += ["", f"## Not answered ({len(unanswered)})"]
    asked = Counter(normalize_arabic(row["question"]) for row in unanswered)
    first_wording = {normalize_arabic(row["question"]): row["question"] for row in reversed(unanswered)}
    lines += [f"- {count} x {first_wording[key]}" for key, count in asked.most_common()]

    lines += ["", f"## Marked wrong ({len(wrong)})"]
    for row in wrong:
        records = ", ".join(json.loads(row["sources_json"])) or "none"
        answer = row["answer"].replace("\n", "\n  > ")
        lines += [f"- {row['day']} {row['question']}", f"  > {answer}", f"  Records: {records}"]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", default=os.getenv("SYRIA_PWA_ANSWER_LOG_DIR", ""), help="Folder that holds answers.sqlite")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--rating", choices=("up", "down"), help="Only answers with this rating")
    parser.add_argument("--export", type=Path, help="Write the answers to this JSONL file instead of the report")
    args = parser.parse_args()
    if not args.dir or not (Path(args.dir) / "answers.sqlite").exists():
        parser.error("No answers.sqlite there. Name its folder with --dir or SYRIA_PWA_ANSWER_LOG_DIR.")

    rows = AnswerLog(Path(args.dir)).since((datetime.now(timezone.utc) - timedelta(days=args.days)).date())
    if args.rating:
        rows = [row for row in rows if row["rating"] == args.rating]
    if args.export:
        args.export.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
        print(f"Wrote {len(rows)} answers to {args.export}")
    else:
        print(report(rows))


if __name__ == "__main__":
    main()
