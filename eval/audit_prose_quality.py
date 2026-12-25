#!/usr/bin/env python3
"""Prose hygiene & hallucination integrity auditor for Syria-Core-Eval reports.

Catches subtle prose corruptions that keyword scorers can miss:
  1. Foreign script glitches inside Arabic text (Cyrillic, CJK, mid-word Latin-in-Arabic like 'السخnia')
  2. Hallucinated URLs (anything other than verified ahleen.sy / syriabooking.sy / halasyria.com / mots.gov.sy)
  3. Cross-entity geographic absurdities (e.g., جبل الأطلس in Syria, باب توما in Aleppo, بصرى on العاصي)
"""

import argparse
import json
import re
from pathlib import Path

CYRILLIC_OR_CJK = re.compile(r"[\u0400-\u04FF\u4E00-\u9FFF\u3040-\u30FF]")
MIXED_SCRIPT_WORD = re.compile(r"[\u0600-\u06FF][A-Za-z]{2,}|[A-Za-z]{2,}[\u0600-\u06FF]")
URL_REGEX = re.compile(r"(?:https?://|www\.)[^\s\)\]\>,،]+", re.IGNORECASE)
ALLOWED_DOMAINS = ("ahleen.sy", "syriabooking.sy", "halasyria.com", "mots.gov.sy")
ABSURD_PATTERNS = [
    "جبل الأطلس", "جبل الشيخون", "نحن السوريين", "بحيرة تلبس", "جزيرة بابا",
    "محافظة الدرع", "دوروسيلتيكية", "زنوبيوس", "مطار أرواد", "قلعة طرطوش",
]


def audit_report(path: Path) -> dict:
    d = json.loads(path.read_text(encoding="utf-8"))
    results = d.get("syria_core", {}).get("results", [])
    issues = []
    for r in results:
        resp = r["response"]
        flags = []
        if CYRILLIC_OR_CJK.search(resp):
            flags.append("cyrillic_or_cjk_glitch")
        if r["lang"].startswith("ar") and MIXED_SCRIPT_WORD.search(resp):
            flags.append(f"mixed_script_word:{MIXED_SCRIPT_WORD.search(resp).group(0)}")
        for u in URL_REGEX.findall(resp):
            if not any(dom in u.lower() for dom in ALLOWED_DOMAINS):
                flags.append(f"unverified_url:{u}")
        for pat in ABSURD_PATTERNS:
            if pat in resp:
                flags.append(f"absurd_hallucination:{pat}")
        if flags:
            issues.append({"id": r["id"], "flags": flags, "snippet": resp[:180].replace("\n", " ")})
    return {
        "model": d.get("name", path.stem),
        "total": len(results),
        "clean_prose_count": len(results) - len(issues),
        "clean_prose_pct": round(100.0 * (len(results) - len(issues)) / max(1, len(results)), 2),
        "issue_count": len(issues),
        "issues": issues,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    for f in args.files:
        p = Path(f)
        if not p.exists():
            continue
        res = audit_report(p)
        print(f"{res['model']:34s} | Clean Prose: {res['clean_prose_pct']:6.2f}% ({res['clean_prose_count']}/{res['total']}) | Issues: {res['issue_count']}")
        if args.verbose:
            for it in res["issues"][:15]:
                print(f"   [{it['id']}] {it['flags']} -> {it['snippet']}")


if __name__ == "__main__":
    main()
