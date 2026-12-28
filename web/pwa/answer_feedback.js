/* 👍 / 👎 under each answer, and sharing questions and answers with the people who maintain the guide.
   Before the traveler says yes, nothing is stored or sent. After a no, the buttons are gone and nobody asks again; the
   switch in the privacy section changes it. After a yes, answers wait on the phone until there
   is a connection, and are deleted here once the server has them. The engine decides what is too private to share
   (`shareable_question` in web/chat_service.py). */

const CONSENT_KEY = "syria_share_answers_v1"; // "yes", "no" or absent
const COLLECT_KEY = "syria_server_collects_answers_v1";
const WAITING_KEY = "syria_answers_waiting_v1";
const MAX_WAITING = 200;
const BATCH = 50;

function newId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
}

function button(label, onClick, title = "") {
  const el = document.createElement("button");
  el.type = "button";
  el.textContent = label;
  if (title) {
    el.title = title;
    el.setAttribute("aria-label", title);
  }
  el.addEventListener("click", onClick);
  return el;
}

export class AnswerFeedback {
  /* `text` gives a string in the page's language by its key. `onChange` runs when a setting changed. */
  constructor({ text, onChange }) {
    this.text = text;
    this.onChange = onChange;
    this.sending = false;
    this.asked = false;
  }

  /* Whether this server collects answers at all. Without a connection, the last known setting stays. */
  get collects() {
    return localStorage.getItem(COLLECT_KEY) === "yes";
  }

  get consent() {
    return localStorage.getItem(CONSENT_KEY);
  }

  get waiting() {
    return JSON.parse(localStorage.getItem(WAITING_KEY) || "[]");
  }

  set waiting(items) {
    if (items.length) localStorage.setItem(WAITING_KEY, JSON.stringify(items.slice(-MAX_WAITING)));
    else localStorage.removeItem(WAITING_KEY);
  }

  async start() {
    try {
      const res = await fetch("/api/answers/settings", { cache: "no-store" });
      if (res.ok) {
        const { collect } = await res.json();
        localStorage.setItem(COLLECT_KEY, collect ? "yes" : "no");
        if (!collect) this.waiting = [];
      }
    } catch {
      // No connection
    }
    this.onChange();
    await this.flush();
  }

  setConsent(yes) {
    localStorage.setItem(CONSENT_KEY, yes ? "yes" : "no");
    if (!yes) this.waiting = [];
    document.querySelectorAll(yes ? ".chat-consent" : ".chat-rating").forEach((el) => el.remove());
    this.onChange();
  }

  /* Put the rating buttons under an answer. `result` is what the server or the phone's own engine returned. */
  attach(bubble, result, madeOn) {
    if (!this.collects || this.consent === "no" || !result.shareable_question || !result.reply) return;
    const item = {
      id: newId(),
      question: result.shareable_question,
      answer: result.reply.slice(0, 8000),
      dialect: result.dialect,
      mode: result.mode,
      verdict: result.crag_verdict,
      made_on: madeOn,
      sources: (result.sources || []).map((s) => `${s.source_table}/${s.slug}`),
      rating: null
    };
    const row = document.createElement("div");
    row.className = "chat-rating";
    const buttons = {
      up: button("👍", () => rate("up"), this.text("ratingGood")),
      down: button("👎", () => rate("down"), this.text("ratingBad"))
    };
    const rate = (rating) => {
      item.rating = rating;
      for (const [name, el] of Object.entries(buttons)) el.setAttribute("aria-pressed", String(name === rating));
      if (this.consent === "yes") this._keep(item);
      else this._ask(row, item);
    };
    row.append(buttons.up, buttons.down);
    bubble.appendChild(row);

    if (this.consent === "yes") this._keep(item);
    // A question the guide could not answer is the most useful one to collect
    else if (!this.asked && result.crag_verdict === "UNKNOWN_NAMED_ENTITY") this._ask(row, item);
  }

  _ask(row, item) {
    this.asked = true;
    if (row.querySelector(".chat-consent")) return;
    const box = document.createElement("div");
    box.className = "chat-consent";
    const question = document.createElement("p");
    question.textContent = this.text("consentQuestion");
    const decide = (yes) => {
      this.setConsent(yes);
      if (yes) this._keep(item);
    };
    box.append(question, button(this.text("consentNo"), () => decide(false)), button(this.text("consentYes"), () => decide(true)));
    row.appendChild(box);
    box.scrollIntoView({ block: "nearest" });
  }

  _keep(item) {
    this.waiting = [...this.waiting.filter((other) => other.id !== item.id), { ...item }];
    return this.flush();
  }

  async flush() {
    if (this.sending || !this.collects || this.consent !== "yes") return;
    this.sending = true;
    try {
      for (let batch = this.waiting.slice(0, BATCH); batch.length; batch = this.waiting.slice(0, BATCH)) {
        const res = await fetch("/api/answers", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ answers: batch })
        });
        // A refused batch (422) would be refused again, so only other errors are worth another try
        if (!res.ok && res.status !== 422) break;
        const sent = new Map(batch.map((item) => [item.id, item.rating]));
        // Rated while it was on its way: send it once more
        this.waiting = this.waiting.filter((item) => !sent.has(item.id) || sent.get(item.id) !== item.rating);
      }
    } catch {
      // No connection: they stay on the phone until the next try
    } finally {
      this.sending = false;
    }
  }
}
