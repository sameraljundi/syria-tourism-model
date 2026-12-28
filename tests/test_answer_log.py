"""Questions and answers are kept only with the traveler's yes, without private topics and numbers."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.ingress import redact_for_sharing
from core.nlu import analyze_message, shareable_question
from scripts.review_answers import report
from web.answer_log import AnswerLog
from web.api import create_app

FEEDBACK_JS = Path(__file__).resolve().parents[1] / "web" / "pwa" / "answer_feedback.js"


def _answer(number: int, question: str, **fields: object) -> dict:
    return {"id": f"{number:032x}", "question": question, "answer": "جواب", **fields}


@pytest.fixture
def collecting(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, AnswerLog]:
    monkeypatch.setenv("SYRIA_PWA_ANSWER_LOG_DIR", str(tmp_path / "answers"))
    return TestClient(create_app()), AnswerLog(tmp_path / "answers")


@pytest.mark.parametrize("question", [
    "معي سكري وين باكل بدمشق",
    "مرتي حامل، في مكان مريح نقعد فيه؟",
    "I have asthma, where can I eat in Aleppo",
    "بدي عيادة أسنان بدمشق",
    "أبي عم يوجعو صدرو ومو قادر يتنفس",
    "سرقوني بالمطعم بدمشق",
    "المطعم غلّا علي الفاتورة وين اشتكي",
])
def test_health_emergencies_and_complaints_are_never_shareable(question: str) -> None:
    assert shareable_question(*analyze_message(question)) is None


@pytest.mark.parametrize("private", ["0944123456", "٠٩٤٤١٢٣٤٥٦", "+1 416 555 0199", "(011) 222-3344", "someone@example.com"])
def test_numbers_and_addresses_are_removed(private: str) -> None:
    question = shareable_question(*analyze_message(f"وين باكل بحلب؟ راسلني على {private}"))
    assert question.startswith("وين باكل بحلب؟") and "REDACTED" in question
    assert not any(char.isdigit() for char in question) and "@" not in question


def test_official_numbers_and_opening_hours_stay() -> None:
    text = "لبيك 011137 أو +963 934 137 137، الإسعاف 110، من 10:00 إلى 18:00 سنة 2026"
    assert redact_for_sharing(text) == text


def test_nothing_is_collected_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SYRIA_PWA_ANSWER_LOG_DIR", raising=False)
    client = TestClient(create_app())
    assert client.get("/api/answers/settings").json() == {"collect": False}
    assert client.post("/api/answers", json={"answers": [_answer(1, "وين باكل بحلب؟")]}).status_code == 404


def test_server_checks_again_what_a_phone_sends(collecting: tuple[TestClient, AnswerLog]) -> None:
    client, log = collecting
    assert client.get("/api/answers/settings").json() == {"collect": True}
    sent = [_answer(1, "وين باكل بحلب؟ رقمي 0944123456", answer="اتصل على 0955123456"), _answer(2, "معي سكري وين باكل؟")]
    assert client.post("/api/answers", json={"answers": sent}).json() == {"stored": 1}
    [row] = log.since(date(2026, 1, 1))
    assert "0944123456" not in row["question"] and "0955123456" not in row["answer"]


def test_rating_later_updates_the_same_answer(collecting: tuple[TestClient, AnswerLog]) -> None:
    client, log = collecting
    for rating in (None, "down"):
        client.post("/api/answers", json={"answers": [_answer(1, "شو في بتدمر؟", rating=rating)]})
    assert [row["rating"] for row in log.since(date(2026, 1, 1))] == ["down"]


def test_report_puts_the_most_asked_gap_first(collecting: tuple[TestClient, AnswerLog]) -> None:
    client, log = collecting
    missing = {"verdict": "UNKNOWN_NAMED_ENTITY"}
    client.post("/api/answers", json={"answers": [
        _answer(1, "حلبية وزلبية", **missing),
        _answer(2, "كسب", **missing),
        _answer(3, "كَسَب", **missing),
        _answer(4, "شو في بتدمر؟", rating="down", sources=["archaeological_sites/palmyra"]),
        _answer(5, "قلعة حلب", rating="up"),
    ]})
    text = report(log.since(date(2026, 1, 1)))
    assert text.startswith("5 questions: 3 not answered, 1 marked wrong, 1 marked good.")
    assert text.index("2 x كسب") < text.index("1 x حلبية وزلبية")
    assert "Records: archaeological_sites/palmyra" in text


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js to run the phone page's code")
@pytest.mark.parametrize("decision, buttons_after", [("consentYes", 2), ("consentNo", 0)])
def test_phone_stores_and_sends_nothing_before_a_yes(decision: str, buttons_after: int) -> None:
    script = """
const stored = new Map([["syria_server_collects_answers_v1", "yes"]]);
globalThis.localStorage = {
  getItem: (key) => stored.get(key) ?? null, setItem: (key, value) => stored.set(key, value), removeItem: (key) => stored.delete(key)
};
class Element {
  constructor(tag) { this.tag = tag; this.children = []; }
  append(...items) { for (const item of items) { item.parent = this; this.children.push(item); } }
  appendChild(item) { this.append(item); }
  remove() { this.parent.children = this.parent.children.filter((item) => item !== this); }
  all() { return this.children.flatMap((item) => [item, ...item.all()]); }
  querySelectorAll(selector) { return this.all().filter((item) => `.${item.className}` === selector); }
  querySelector(selector) { return this.querySelectorAll(selector)[0] ?? null; }
  setAttribute() {}
  scrollIntoView() {}
  addEventListener(name, run) { this.click = run; }
}
const page = new Element("body");
globalThis.document = { createElement: (tag) => new Element(tag), querySelectorAll: (selector) => page.querySelectorAll(selector) };
let online = false;
const sent = [];
globalThis.fetch = async (url, options) => {
  if (!online) throw new Error("no connection");
  if (options.method === "POST") sent.push(...JSON.parse(options.body).answers.map((item) => [item.question, item.rating]));
  return { ok: true, status: 200, json: async () => ({ collect: true }) };
};
const { AnswerFeedback } = await import(process.argv[1]);
const feedback = new AnswerFeedback({ text: (key) => key, onChange() {} });
const press = (label) => page.all().filter((item) => item.tag === "button" && item.textContent === label).at(-1).click();
const answer = (question) => ({ shareable_question: question, reply: "answer", sources: [] });

feedback.attach(page, answer(null), "phone");
feedback.attach(page, answer("first"), "phone");
press("👎");
const before = feedback.waiting.length;
press(process.argv[2]);
feedback.attach(page, answer("second"), "phone");
const waiting = feedback.waiting.length;
online = true;
await feedback.start();
const buttons = page.all().filter((item) => item.textContent === "👍").length;
console.log(JSON.stringify({ before, waiting, sent, left: feedback.waiting.length, buttons }));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script, "--", FEEDBACK_JS.as_uri(), decision],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert proc.returncode == 0, proc.stderr
    sent = [["first", "down"], ["second", None]] if decision == "consentYes" else []
    assert json.loads(proc.stdout) == {
        "before": 0, "waiting": len(sent), "sent": sent, "left": 0, "buttons": buttons_after,
    }
