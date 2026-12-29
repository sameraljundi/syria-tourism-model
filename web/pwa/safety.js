/* Emergency detector and area warnings for the phone page, working without a connection.
   It runs the same rule files as the server (core/safety/*.json), served at /api/safety/rules
   and kept in the app cache. tests/test_safety.py checks that both sides give the same result. */

const LETTER_MAP = { "ٱ": "ا", "ى": "ي", "ة": "ه", "ء": "", "ـ": "", "ı": "i", "'": "", "’": "" };
const ARABIC_LETTER = /[\u0621-\u064a]/;

export function normalizeForEmergency(text) {
  const plain = Array.from(String(text || "").toLowerCase().normalize("NFKD").replace(/\p{M}/gu, ""))
    .map((ch) => {
      const code = ch.codePointAt(0);
      if (code >= 0x0660 && code <= 0x0669) return String(code - 0x0660);
      if (code >= 0x06f0 && code <= 0x06f9) return String(code - 0x06f0);
      return ch in LETTER_MAP ? LETTER_MAP[ch] : ch;
    })
    .join("")
    .replace(/([\p{L}_])\1{2,}/gu, "$1");
  const words = ` ${plain.replace(/[^0-9a-z\u0621-\u064a]+/g, " ").trim()} `;
  return words.replace(/([\u0621-\u064a]{2})وا(?= )/g, "$1و");
}

function countSpaces(text, end) {
  let n = 0;
  for (let i = 0; i < end; i += 1) if (text[i] === " ") n += 1;
  return n;
}

function withinWindow(spans, window) {
  return spans.flat().some(([, end]) =>
    spans.every((group) => group.some(([s, e]) => end <= e && s <= end + window))
  );
}

export class SafetyRules {
  constructor({ emergency, areas }) {
    this.services = emergency.services;
    this.advisories = areas.advisories;
    this.groups = {};
    for (const [name, alternatives] of Object.entries(emergency.groups)) {
      let body = alternatives.join("|");
      for (const [macro, value] of Object.entries(emergency.macros)) {
        body = body.split(`{${macro}}`).join(value);
      }
      this.groups[name] = new RegExp(` [وف]?(?:${body})(?= )`, "g");
    }
    const order = Object.keys(emergency.services);
    this.rules = emergency.rules
      .map((rule) => ({ ...rule, unless: [...(rule.unless || []), ...emergency.unless_any] }))
      .sort((a, b) => order.indexOf(a.service) - order.indexOf(b.service));
  }

  detectEmergency(text) {
    const words = normalizeForEmergency(text);
    if (!words.trim()) return null;
    const found = {};
    const spans = (group) => {
      if (!found[group]) {
        found[group] = Array.from(words.matchAll(this.groups[group]), (m) => [
          countSpaces(words, m.index),
          countSpaces(words, m.index + m[0].length)
        ]);
      }
      return found[group];
    };
    for (const rule of this.rules) {
      const hits = rule.all.map(spans);
      if (hits.some((h) => !h.length) || !withinWindow(hits, rule.window)) continue;
      if (rule.unless.some((group) => spans(group).length)) continue;
      if (rule.opens && !hits[0].some(([start]) => start === 0)) continue;
      return { ruleId: rule.id, service: rule.service, code: this.services[rule.service].code };
    }
    return null;
  }

  /* Fixed reply for an emergency message, or null. A message in Latin letters gets both languages. */
  emergencyReply(text, dialect) {
    const match = this.detectEmergency(text);
    if (!match) return null;
    const { ar, en } = this.services[match.service];
    if (dialect === "en") return en;
    return ARABIC_LETTER.test(text) ? ar : `${en}\n\n${ar}`;
  }

  /* Wrap an offline answer in the warnings for the areas it mentions or shows. */
  withAreaWarnings(answer, question, governorates, dialect) {
    const words = normalizeForEmergency(question);
    const ids = new Set(governorates.map((g) => String(g || "").toLowerCase().replace(/[- ]/g, "_")));
    const active = this.advisories.filter(
      (a) => a.governorates.some((g) => ids.has(g)) || a.mentions.some((m) => words.includes(m))
    );
    const line = (a) => (dialect === "en" ? a.en : a.ar);
    return [
      ...active.filter((a) => a.position === "before").map(line),
      answer,
      ...active.filter((a) => a.position !== "before").map(line)
    ].join("\n");
  }
}

const LOAD_TIMEOUT_MS = 1500;
let loading = null;

/* Load the rules once. Gives null when they are not here within the timeout, and retries on the next call. */
export function loadSafetyRules() {
  if (!loading) {
    loading = fetch("/api/safety/rules")
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((rules) => new SafetyRules(rules))
      .catch(() => {
        loading = null;
        return null;
      });
  }
  return Promise.race([loading, new Promise((resolve) => setTimeout(() => resolve(null), LOAD_TIMEOUT_MS))]);
}
