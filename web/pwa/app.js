/* Syria Tourism AI v2.1 — Offline-First PWA Client (IndexedDB + Offline SQLite/GeoJSON + Vector Map + RAG Chat/Voice) */

import { AnswerFeedback } from "./answer_feedback.js";
import { OfflinePackEngine } from "./offline_sqlite.js";
import { renderOfflineVectorMap } from "./offline_map.js";
import { PhoneEngine } from "./phone_engine.js";
import { loadSafetyRules } from "./safety.js";

const I18N = {
  ar: {
    appTitle: "دليل سوريا السياحي الذكي",
    appSubtitle: "يعمل دون إنترنت · لهجات سورية · تخطيط رحلات · لبيك 011137",
    tabChat: "المساعد الذكي",
    tabExplore: "استكشف والخريطة",
    tabTours: "جولات مشي",
    tabPlanner: "مخطط الرحلة",
    tabTransit: "المواصلات",
    tabLocal: "إقامة ومبادرات",
    transitHeading: "خطوط النقل والميكروباص داخل المدن (14 مدينة)",
    transitHint: "138 خط نقل داخلي مخزّنة للعمل دون إنترنت. التعرفة تقريبية وبحاجة تحقق ميداني (needs_field_check).",
    transitSearchLabel: "ابحث باسم الخط",
    tabSafety: "لبيك وتدقيق الفواتير",
    chatHeading: "المساعد السياحي الذكي (RAG + اللهجات السورية)",
    voiceBtn: "تسجيل صوتي",
    sendBtn: "إرسال",
    syncPackBtn: "تحميل أوفلاين",
    packDownloading: "جاري التحميل للعمل دون إنترنت…",
    packFullAnswers: "دون إنترنت: أجوبة كاملة",
    packNamesOnly: "دون إنترنت: بحث بالأسماء فقط",
    engineStarting: "دون إنترنت: عم حضّر الجواب على جهازك، أول مرة بتاخد عدة ثواني…",
    whichPlace: "أيّ محافظة تقصد؟",
    ratingGood: "جواب جيد",
    ratingBad: "جواب غلط أو ناقص",
    consentQuestion:
      "بتسمح نحفظ أسئلتك وأجوبة الدليل من هلق وطالع، لنصلّح الأخطاء ونكمّل الناقص؟ ما منحفظ اسمك ولا موقعك، ومنشيل أرقام الهواتف، ومنستثني أسئلة الصحة والطوارئ والشكاوى. لا تكتب أسماء أو معلومات خاصة. فيك توقف المشاركة بأي وقت من «تفضيلات المسافر والخصوصية».",
    consentYes: "نعم، بسمح",
    consentNo: "لا",
    prefsHeading: "تفضيلات المسافر والخصوصية",
    shareAnswers: "مشاركة أسئلتي وأجوبتها لتحسين الدليل",
    emergencyLabel: "طوارئ",
    ambulance: "إسعاف",
    police: "شرطة",
    fireService: "إطفاء",
    mapHeading: "خريطة سوريا التفاعلية (تعمل دون إنترنت)",
    searchHeading: "ابحث في المعالم السورية (عربي / لهجة / English)",
    searchLabel: "كلمة البحث",
    govLabel: "المحافظة",
    unescoOnly: "يونسكو فقط",
    searchBtn: "بحث",
    refreshBtn: "تحديث",
    richStoriesHeading: "قصص المواقع باللهجات السورية",
    toursHeading: "جولات مشي منظمة مع نصوص صوتية جاهزة",
    toursHint: "مصممة للعمل دون إنترنت مع نصوص الجولات الصوتية (المرحلة 4: أصوات سورية موثقة).",
    plannerHeading: "مخطط رحلات جغرافي قابل للتنفيذ",
    tripGovsLabel: "المحافظات (مفصولة بفاصلة)",
    tripDaysLabel: "عدد الأيام",
    tripPaceLabel: "الوتيرة",
    tripStartLabel: "تاريخ البدء",
    solarOnly: "طاقة شمسية 24/7",
    buildPlanBtn: "أنشئ الخطة",
    savedTripsHeading: "الرحلات المحفوظة دون إنترنت (IndexedDB)",
    staysHeading: "أماكن الإقامة الموصى بها",
    initiativesHeading: "المبادرات المحلية (مشي، تخييم، فروسية)",
    organizerHeading: "محلل رسائل منظمي الرحلات (باللهجة السورية)",
    organizerLabel: "نص الرسالة (واتساب / تيليغرام)",
    parseBtn: "تحليل الرسالة",
    complaintHeading: "تقديم شكوى رسمية — لبيك 011137",
    venueLabel: "اسم المطعم / المنشأة",
    cityLabel: "المدينة",
    issueLabel: "وصف المخالفة",
    unrequestedLabel: "أُضيفت مواد ضيافة غير مطلوبة",
    draftCompBtn: "تجهيز وحفظ الشكوى",
    receiptHeading: "مدقق فواتير المطاعم",
    receiptLabel: "نص الفاتورة",
    auditBtn: "تدقيق الفاتورة",
    outboxHeading: "صندوق الشكاوى المؤجل (يعمل دون إنترنت)",
    syncOutboxBtn: "مزامنة الصندوق"
  },
  en: {
    appTitle: "Syria Tourism AI Guide",
    appSubtitle: "Offline-First · Syrian Dialects · Trip Planner · Labbaik 011137",
    tabChat: "AI Guide",
    tabExplore: "Explore & Map",
    tabTours: "Walking Tours",
    tabPlanner: "Trip Planner",
    tabTransit: "City Transit",
    tabLocal: "Stays & Local",
    transitHeading: "Intra-City Transit & Microbus Lines (14 Cities)",
    transitHint: "138 city routes cached for offline use. Fares are approximate and flagged needs_field_check.",
    transitSearchLabel: "Filter route name",
    tabSafety: "Labbaik & Audit",
    chatHeading: "AI Tourism Guide (Offline RAG + Syrian Dialects)",
    voiceBtn: "Voice Note",
    sendBtn: "Send",
    syncPackBtn: "Download Offline",
    packDownloading: "Downloading for offline use…",
    packFullAnswers: "Offline: full answers",
    packNamesOnly: "Offline: name search only",
    engineStarting: "Offline: preparing the answer on your device. The first one takes a few seconds…",
    whichPlace: "Which governorate do you mean?",
    ratingGood: "Good answer",
    ratingBad: "Wrong or incomplete answer",
    consentQuestion:
      "May we keep your questions and the guide's answers from now on, to fix mistakes and fill gaps? We don't keep your name or location, we remove phone numbers, and we leave out questions about health, emergencies and complaints. Please don't write names or private details. You can stop sharing at any time under “Traveler preferences and privacy”.",
    consentYes: "Yes, you may",
    consentNo: "No",
    prefsHeading: "Traveler preferences and privacy",
    shareAnswers: "Share my questions and their answers to improve the guide",
    emergencyLabel: "Emergency",
    ambulance: "Ambulance",
    police: "Police",
    fireService: "Fire",
    mapHeading: "Interactive Syria Map (Offline Vector)",
    searchHeading: "Search Syrian Landmarks (Arabic / Dialect / English)",
    searchLabel: "Keyword",
    govLabel: "Governorate",
    unescoOnly: "UNESCO only",
    searchBtn: "Search",
    refreshBtn: "Refresh",
    richStoriesHeading: "Landmark Stories in Syrian Dialects",
    toursHeading: "Curated Walking Tours with Audio Scripts",
    toursHint: "Built for offline use with ready audio-tour scripts (Phase 4: consented Syrian voices).",
    plannerHeading: "Geo-Feasible Journey Planner",
    tripGovsLabel: "Governorates (comma-separated)",
    tripDaysLabel: "Days",
    tripPaceLabel: "Pace",
    tripStartLabel: "Start date",
    solarOnly: "24/7 Solar Power",
    buildPlanBtn: "Build Plan",
    savedTripsHeading: "Offline Saved Trips (IndexedDB)",
    staysHeading: "Recommended Stays",
    initiativesHeading: "Local Initiatives (Hiking, Camping, Horseback)",
    organizerHeading: "Syrian Dialect Organizer Message Parser",
    organizerLabel: "Message text (WhatsApp / Telegram)",
    parseBtn: "Parse Message",
    complaintHeading: "Official Complaint — Labbaik 011137",
    venueLabel: "Venue / Restaurant Name",
    cityLabel: "City",
    issueLabel: "Issue description",
    unrequestedLabel: "Unrequested hospitality items charged",
    draftCompBtn: "Draft & Queue Complaint",
    receiptHeading: "Restaurant Bill Auditor",
    receiptLabel: "Receipt text",
    auditBtn: "Audit Receipt",
    outboxHeading: "Offline Complaint Outbox (Store-and-Forward)",
    syncOutboxBtn: "Sync Outbox"
  }
};

let currentLang = "ar";
let lastPlan = null;

// ---------------- IndexedDB Offline Store ----------------
const DB_NAME = "syria-tourism-offline-db";
const DB_VERSION = 2;

function openOfflineDB() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains("saved_trips")) {
        db.createObjectStore("saved_trips", { keyPath: "id" });
      }
      if (!db.objectStoreNames.contains("outbox")) {
        db.createObjectStore("outbox", { keyPath: "id" });
      }
      if (!db.objectStoreNames.contains("binary_packs")) {
        db.createObjectStore("binary_packs", { keyPath: "id" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function idbGet(storeName, key) {
  const db = await openOfflineDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, "readonly");
    const req = tx.objectStore(storeName).get(key);
    req.onsuccess = () => resolve(req.result || null);
    req.onerror = () => reject(req.error);
  });
}

async function idbPut(storeName, value) {
  const db = await openOfflineDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, "readwrite");
    tx.objectStore(storeName).put(value);
    tx.oncomplete = () => resolve(true);
    tx.onerror = () => reject(tx.error);
  });
}

async function idbGetAll(storeName) {
  const db = await openOfflineDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, "readonly");
    const req = tx.objectStore(storeName).getAll();
    req.onsuccess = () => resolve(req.result || []);
    req.onerror = () => reject(req.error);
  });
}

async function idbDelete(storeName, key) {
  const db = await openOfflineDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, "readwrite");
    tx.objectStore(storeName).delete(key);
    tx.oncomplete = () => resolve(true);
    tx.onerror = () => reject(tx.error);
  });
}

// ---------------- UI Helpers ----------------
function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function updateNetworkBadge() {
  const el = document.getElementById("netStatus");
  if (navigator.onLine) {
    el.textContent = currentLang === "ar" ? "متصل" : "Online";
    el.className = "pill online";
  } else {
    el.textContent = currentLang === "ar" ? "دون إنترنت" : "Offline";
    el.className = "pill offline";
  }
}

function applyLanguage(lang) {
  currentLang = lang;
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  document.getElementById("langToggle").textContent = lang === "ar" ? "EN" : "عربي";
  document.querySelectorAll("[data-i18n]").forEach((node) => {
    const key = node.getAttribute("data-i18n");
    if (I18N[lang][key]) node.textContent = I18N[lang][key];
  });
  updateNetworkBadge();
}

function switchTab(tabId) {
  document.querySelectorAll(".tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabId);
  });
  document.querySelectorAll(".panel").forEach((p) => {
    p.classList.toggle("active", p.id === `tab-${tabId}`);
  });
}

// ---------------- API Calls ----------------
async function fetchJSON(url, options) {
  const res = await fetch(url, options);
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`);
  }
  return res.json();
}

const offlinePack = new OfflinePackEngine(idbPut, idbGet);
const phoneEngine = new PhoneEngine(idbPut, idbGet);
const answerFeedback = new AnswerFeedback({ text: (key) => I18N[currentLang][key], onChange: showSharingSetting });
let activeRecorder = null;
let recordedChunks = [];

function sourceGovernorate(source) {
  return (currentLang === "ar" ? source.governorate_ar : source.governorate) || source.governorate || "";
}

/* Answer from the phone alone, in the shape of the server's reply. The full engine answers when it was downloaded;
   without it, only a place name on its own finds something. */
async function answerOnPhone(message, dialect, safety) {
  try {
    return await phoneEngine.reply(message, dialect, window._lastChatGov || null);
  } catch {
    return { reply: offlineChatAnswer(message, dialect, safety), sources: [] };
  }
}

/* Places in the downloaded pack whose text contains the message, with the warnings for their area. */
function offlineChatAnswer(message, dialect, safety) {
  const local = offlinePack.searchPlaces({ q: message, limit: 3 });
  const lines = local.results.map((r) => `• ${r.name_ar} (${currentLang === "ar" ? r.governorate_ar : r.governorate_en})`);
  const answer = lines.length
    ? `دون إنترنت (${local.source}):\n${lines.join("\n")}`
    : "أنت الآن دون إنترنت ولم تتطابق النتيجة محلياً. اضغط 'تحميل أوفلاين' لتخزين القاعدة الكاملة.\nوإذا كانت الحالة طارئة: الإسعاف 110، الشرطة 112، الإطفاء 113.";
  if (!safety) return answer;
  return safety.withAreaWarnings(answer, message, local.results.map((r) => r.governorate_id || r.governorate_en), dialect);
}

/* The sharing switch in the privacy section, shown only when this server collects answers. */
function showSharingSetting() {
  document.getElementById("shareAnswersLabel").hidden = !answerFeedback.collects;
  document.getElementById("shareAnswers").checked = answerFeedback.consent === "yes";
}

/* Show **words** in bold. Everything stays text, so no markup from a reply can run. */
function setBubbleText(bubble, text) {
  const parts = String(text).split(/\*\*(.+?)\*\*/g).map((part, i) => {
    if (i % 2 === 0) return part;
    const strong = document.createElement("strong");
    strong.textContent = part;
    return strong;
  });
  bubble.replaceChildren(...parts);
}

function showSources(bubble, sources) {
  if (!sources || !sources.length) return;
  const srcWrap = document.createElement("div");
  srcWrap.className = "chat-sources";
  sources.forEach((s) => {
    const span = document.createElement("span");
    span.className = "badge";
    span.textContent = `${s.name_ar || s.name_en} (${sourceGovernorate(s)})`;
    srcWrap.appendChild(span);
  });
  bubble.appendChild(srcWrap);
}

/* Buttons for a name that exists in several governorates. A tap asks the same question again about that one. */
function showSameNameChoices(bubble, choices, question) {
  if (!choices || !choices.length) return;
  const row = document.createElement("div");
  row.className = "chat-choices";
  const label = document.createElement("p");
  label.id = `chat-choices-${document.querySelectorAll(".chat-choices").length}`;
  label.textContent = I18N[currentLang].whichPlace;
  row.setAttribute("role", "group");
  row.setAttribute("aria-labelledby", label.id);
  row.appendChild(label);
  choices.forEach((choice) => {
    const name = currentLang === "ar" ? choice.name_ar : choice.name_en;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = name;
    btn.addEventListener("click", () => {
      window._lastChatGov = choice.id;
      sendChatMessage(question, `${question} (${name})`);
    });
    row.appendChild(btn);
  });
  bubble.appendChild(row);
}

/* What comes below the text of an answer. `result` is what the server or the phone's own engine returned. */
function finishAnswer(bubble, result, question, madeOn) {
  if (result.active_governorate) window._lastChatGov = result.active_governorate;
  showSources(bubble, result.sources);
  showSameNameChoices(bubble, result.same_name_choices, question);
  answerFeedback.attach(bubble, result, madeOn);
  bubble.parentElement.scrollTop = bubble.parentElement.scrollHeight;
}

function appendChatBubble(role, text) {
  const box = document.getElementById("chatMessages");
  if (!box) return null;
  const div = document.createElement("div");
  div.className = `chat-bubble ${role}`;
  setBubbleText(div, text);
  box.appendChild(div);
  box.scrollTop = box.scrollHeight;
  return div;
}

async function sendChatMessage(overrideText = null, shownText = null) {
  const input = document.getElementById("chatInput");
  const message = (overrideText !== null ? overrideText : input.value).trim();
  const dialect = document.getElementById("chatDialect").value;
  if (!message) return;
  if (overrideText === null) input.value = "";
  appendChatBubble("user", shownText || message);
  const botBubble = appendChatBubble("bot", "...");

  // Emergencies are answered on the phone, before any network call
  const safety = await loadSafetyRules();
  const emergencyText = safety?.emergencyReply(message, dialect);
  if (emergencyText) {
    setBubbleText(botBubble, emergencyText);
    return;
  }

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, dialect, stream: true, context_governorate: window._lastChatGov || null })
    });
    if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);
    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let fullText = "";
    let meta = {};

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop() || "";
      for (const chunk of parts) {
        const line = chunk.trim();
        if (!line.startsWith("data:")) continue;
        const evt = JSON.parse(line.slice(5).trim());
        if (evt.type === "meta") {
          meta = evt;
          const badge = document.getElementById("chatModeBadge");
          if (badge) badge.textContent = evt.mode || "RAG Offline";
        } else if (evt.type === "token") {
          fullText += evt.text;
          setBubbleText(botBubble, fullText);
        }
      }
    }
    finishAnswer(botBubble, { ...meta, reply: fullText }, message, "server");
  } catch {
    if (!phoneEngine.started) setBubbleText(botBubble, I18N[currentLang].engineStarting);
    const result = await answerOnPhone(message, dialect, safety);
    setBubbleText(botBubble, result.reply);
    finishAnswer(botBubble, result, message, "phone");
  }
}

let activeSpeechRec = null;

async function sendVoiceTranscript(transcript) {
  const dialect = document.getElementById("chatDialect").value;
  appendChatBubble("user", `🎤 ${transcript}`);
  const safety = await loadSafetyRules();
  const emergencyText = safety?.emergencyReply(transcript, dialect);
  if (emergencyText) {
    appendChatBubble("bot", emergencyText);
    return;
  }
  try {
    const res = await fetchJSON("/api/voice", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text: transcript,
        dialect,
        synthesize_audio: true,
        context_governorate: window._lastChatGov || null
      })
    });
    finishAnswer(appendChatBubble("bot", res.reply || ""), res, transcript, "server");
    if (res.audio_reply_url) {
      const wrap = document.getElementById("chatAudioWrap");
      const player = document.getElementById("chatAudioPlayer");
      if (wrap && player) {
        player.src = res.audio_reply_url;
        wrap.style.display = "block";
      }
    }
  } catch {
    const result = await answerOnPhone(transcript, dialect, safety);
    finishAnswer(appendChatBubble("bot", result.reply), result, transcript, "phone");
  }
}

async function toggleVoiceRecording() {
  const btn = document.getElementById("voiceRecordBtn");
  const resetBtn = () => {
    btn.classList.remove("recording");
    btn.textContent = currentLang === "ar" ? "تسجيل صوتي" : "Voice Note";
  };

  if (activeSpeechRec) {
    activeSpeechRec.stop();
    activeSpeechRec = null;
    resetBtn();
    return;
  }
  if (activeRecorder && activeRecorder.state === "recording") {
    activeRecorder.stop();
    resetBtn();
    return;
  }

  // Prefer browser Web Speech API (zero Docker ASR bloat; sends transcript text to /api/voice)
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (SpeechRec) {
    const dialect = document.getElementById("chatDialect").value;
    const rec = new SpeechRec();
    rec.lang = dialect === "en" ? "en-US" : "ar-SY";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    let handled = false;
    rec.onresult = async (evt) => {
      handled = true;
      const transcript = evt.results?.[0]?.[0]?.transcript?.trim() || "";
      activeSpeechRec = null;
      resetBtn();
      if (transcript) {
        await sendVoiceTranscript(transcript);
      } else {
        appendChatBubble("bot", "لم يتم التقاط نص صوتي واضح. اكتب سؤالك أو حاول مجدداً.");
      }
    };
    rec.onerror = () => {
      activeSpeechRec = null;
      resetBtn();
      if (!handled) {
        appendChatBubble("bot", "تعذر التعرف على الصوت عبر المتصفح. يمكنك كتابة سؤالك أو المحاولة مجدداً.");
      }
    };
    rec.onend = () => {
      activeSpeechRec = null;
      resetBtn();
    };
    activeSpeechRec = rec;
    btn.classList.add("recording");
    btn.textContent = currentLang === "ar" ? "جاري تجهيز المايك..." : "Preparing mic...";
    rec.onstart = () => {
      if (activeSpeechRec === rec) {
        btn.textContent = currentLang === "ar" ? "🎙️ تكلّم الآن (إيقاف)" : "🎙️ Speak now (Stop)";
      }
    };
    rec.start();
    return;
  }

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    appendChatBubble("bot", "المتصفح لا يدعم تسجيل الميكروفون؛ اكتب سؤالك في المربع.");
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    recordedChunks = [];
    activeRecorder = new MediaRecorder(stream);
    activeRecorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) recordedChunks.push(e.data);
    };
    activeRecorder.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      const blob = new Blob(recordedChunks, { type: "audio/webm" });
      const reader = new FileReader();
      reader.onloadend = async () => {
        const b64 = String(reader.result || "").split(",")[1] || "";
        const dialect = document.getElementById("chatDialect").value;
        try {
          const res = await fetchJSON("/api/voice", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              audio_base64: b64,
              audio_ext: ".webm",
              dialect,
              synthesize_audio: true,
              live_asr: true,
              context_governorate: window._lastChatGov || null
            })
          });
          if (res.transcript) appendChatBubble("user", `🎤 ${res.transcript}`);
          finishAnswer(appendChatBubble("bot", res.reply || ""), res, res.transcript, "server");
          if (res.audio_reply_url) {
            const wrap = document.getElementById("chatAudioWrap");
            const player = document.getElementById("chatAudioPlayer");
            if (wrap && player) {
              player.src = res.audio_reply_url;
              wrap.style.display = "block";
            }
          }
        } catch {
          appendChatBubble("bot", "تعذر إرسال الملاحظة الصوتية حالياً (أنت دون إنترنت).");
        }
      };
      reader.readAsDataURL(blob);
    };
    activeRecorder.start();
    btn.classList.add("recording");
    btn.textContent = currentLang === "ar" ? "إيقاف وإرسال" : "Stop & Send";
  } catch {
    appendChatBubble("bot", "يرجى السماح بالوصول إلى الميكروفون لإرسال ملاحظة صوتية.");
  }
}

async function syncOfflinePackUI() {
  const pill = document.getElementById("packStatus");
  pill.textContent = I18N[currentLang].packDownloading;
  try {
    await offlinePack.syncOfflinePack();
    const fullAnswers = await phoneEngine.download().catch(() => false);
    pill.textContent = I18N[currentLang][fullAnswers ? "packFullAnswers" : "packNamesOnly"];
    if (offlinePack.geojson) {
      renderOfflineVectorMap(document.getElementById("offlineMapContainer"), offlinePack.geojson);
    }
  } catch {
    pill.textContent = `Pack: ${offlinePack.mode}`;
  }
}

async function loadOfflineMap() {
  const container = document.getElementById("offlineMapContainer");
  if (!container) return;
  try {
    const geo = await fetchJSON("/api/map/geojson");
    offlinePack.geojson = geo;
    await idbPut("binary_packs", { id: "map_geojson", updatedAt: new Date().toISOString(), data: geo });
    renderOfflineVectorMap(container, geo);
  } catch {
    if (offlinePack.geojson) {
      renderOfflineVectorMap(container, offlinePack.geojson);
    }
  }
}

async function loadPackInfo() {
  if (await phoneEngine.isDownloaded().catch(() => false)) {
    document.getElementById("packStatus").textContent = I18N[currentLang].packFullAnswers;
    return;
  }
  try {
    const manifest = await fetchJSON("/api/pack/manifest");
    const kb = Math.round((manifest.compressed_bytes || 0) / 1024);
    document.getElementById("packStatus").textContent =
      `Pack v${manifest.version} (${kb} KB)`;
  } catch {
    document.getElementById("packStatus").textContent = "Pack: cached";
  }
}

async function runSearch() {
  const q = document.getElementById("searchQuery").value.trim();
  const gov = document.getElementById("searchGov").value;
  const unesco = document.getElementById("unescoOnly").checked;
  const params = new URLSearchParams({ q, limit: "12" });
  if (gov) params.set("governorate", gov);
  if (unesco) params.set("unesco_only", "true");

  const container = document.getElementById("searchResults");
  try {
    const data = await fetchJSON(`/api/places/search?${params.toString()}`);
    if (!data.results.length) {
      container.innerHTML = `<p class="muted">لا توجد نتائج مطابقة / No results found.</p>`;
      return;
    }
    container.innerHTML = data.results
      .map((p) => {
        const badge = p.unesco_status && p.unesco_status !== "none"
          ? `<span class="badge unesco">${escapeHtml(p.unesco_status)}</span>`
          : "";
        return `
          <div class="item-card">
            <h3>${escapeHtml(p.name_ar)} — <span class="muted">${escapeHtml(p.name_en)}</span></h3>
            <div>
              <span class="badge">${escapeHtml(p.governorate_ar || p.governorate_en)}</span>
              ${badge}
              <span class="badge">${escapeHtml(p.category)}</span>
            </div>
            <p class="muted" style="margin:6px 0 0;">${escapeHtml(p.summary_ar || p.description_ar || "")}</p>
          </div>
        `;
      })
      .join("");
  } catch {
    const local = offlinePack.searchPlaces({ q, governorate: gov, unescoOnly: unesco, limit: 12 });
    if (local.results.length) {
      container.innerHTML =
        `<p class="muted">Offline local results (${escapeHtml(local.source)})</p>` +
        local.results
          .map(
            (p) => `
          <div class="item-card">
            <h3>${escapeHtml(p.name_ar)} — <span class="muted">${escapeHtml(p.name_en)}</span></h3>
            <span class="badge">${escapeHtml(p.governorate_ar || p.governorate_en)}</span>
          </div>`
          )
          .join("");
    } else {
      container.innerHTML = `<p class="muted">تعذّر الاتصال مؤقتاً — اضغط 'تحميل أوفلاين' لتخزين القاعدة.</p>`;
    }
  }
}

async function loadRichPlaces() {
  const container = document.getElementById("richPlacesList");
  try {
    const data = await fetchJSON("/api/content/places");
    container.innerHTML = data.places
      .map((p, idx) => {
        const dialects = Object.entries(p.stories || {}).filter(([, v]) => Boolean(v));
        const buttons = dialects
          .map(
            ([k], i) =>
              `<button type="button" class="${i === 0 ? "active" : ""}" data-place-idx="${idx}" data-dialect="${k}">${escapeHtml(k)}</button>`
          )
          .join("");
        const firstText = dialects[0] ? dialects[0][1] : "";
        const firstImg = Array.isArray(p.images) && p.images[0] ? p.images[0] : null;
        const imgName = firstImg && firstImg.path ? firstImg.path.split("/").pop() : "";
        const imgHtml = imgName
          ? `<figure class="place-thumb"><img src="/api/media/${escapeHtml(imgName)}" alt="${escapeHtml(p.name_ar)}" loading="lazy" /><figcaption class="muted">${escapeHtml(firstImg.credit)} · ${escapeHtml(firstImg.license)}</figcaption></figure>`
          : "";
        return `
          <div class="item-card">
            ${imgHtml}
            <h3>${escapeHtml(p.name_ar)} — <span class="muted">${escapeHtml(p.name_en)}</span></h3>
            <div>
              <span class="badge">${escapeHtml(p.governorate)}</span>
              <span class="badge unesco">${escapeHtml(p.unesco_status)}</span>
              <span class="badge">${escapeHtml(p.recommended_dwell_minutes)}m</span>
            </div>
            <div class="dialect-pills">${buttons}</div>
            <p id="story-text-${idx}" style="margin:6px 0;">${escapeHtml(firstText)}</p>
            <p class="muted" style="margin:4px 0 0;"><strong>آداب الزيارة:</strong> ${escapeHtml(p.etiquette_ar || p.etiquette_en)}</p>
          </div>
        `;
      })
      .join("");

    container.querySelectorAll(".dialect-pills button").forEach((btn) => {
      btn.addEventListener("click", () => {
        const pIdx = Number(btn.dataset.placeIdx);
        const dKey = btn.dataset.dialect;
        const parent = btn.parentElement;
        parent.querySelectorAll("button").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById(`story-text-${pIdx}`).textContent =
          data.places[pIdx].stories[dKey] || "";
      });
    });
  } catch {
    container.innerHTML = `<p class="muted">Offline content unavailable.</p>`;
  }
}

async function loadWalkingTours() {
  const container = document.getElementById("toursList");
  try {
    const data = await fetchJSON("/api/content/tours");
    container.innerHTML = data.walking_tours
      .map(
        (tour) => `
        <div class="item-card">
          <h3>${escapeHtml(tour.title_ar)}</h3>
          <p class="muted" style="margin:2px 0 8px;">${escapeHtml(tour.title_en)} · ${tour.distance_km} km · ${tour.duration_minutes} min · ${escapeHtml(tour.difficulty)}</p>
          ${tour.stops
            .map(
              (s) => `
              <div style="border-top:1px solid var(--border); padding-top:8px; margin-top:8px;">
                <strong>${s.order}. ${escapeHtml(s.title_ar)}</strong> (${s.dwell_minutes}m)
                <p style="margin:4px 0;">${escapeHtml(s.audio_script_ar)}</p>
                <p class="muted" style="margin:0;">${escapeHtml(s.audio_script_en)}</p>
              </div>
            `
            )
            .join("")}
        </div>
      `
      )
      .join("");
  } catch {
    container.innerHTML = `<p class="muted">Walking tours cached when online.</p>`;
  }
}

function downloadTextFile(filename, content, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

async function exportPlan(fmt) {
  if (!lastPlan) return;
  const res = await fetch(`/api/trips/export/${fmt}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ plan: lastPlan })
  });
  const text = await res.text();
  const ext = fmt === "markdown" ? "md" : fmt;
  downloadTextFile(`syria_itinerary.${ext}`, text, res.headers.get("content-type") || "text/plain");
}

function renderPlan(plan, targetEl) {
  const statusBadge = plan.feasible
    ? `<span class="badge ok">قابل للتنفيذ / Feasible</span>`
    : `<span class="badge warn">تحقق من القيود / Needs review</span>`;
  const daysHtml = (plan.days || [])
    .map(
      (d) => `
      <div class="item-card">
        <h3>اليوم ${d.day_number} ${d.date_iso ? `(${escapeHtml(d.date_iso)})` : ""} — ${escapeHtml(d.governorate)}</h3>
        ${(d.stops || [])
          .map(
            (s) => `
            <div style="margin:6px 0;">
              <span class="badge">${escapeHtml(s.start_time)}–${escapeHtml(s.end_time)}</span>
              <strong>${escapeHtml(s.name_ar)}</strong> (${escapeHtml(s.name_en)})
              <span class="muted">— ${s.travel_km_from_prev} km / ${s.travel_minutes_from_prev}m</span>
            </div>
          `
          )
          .join("")}
        ${d.stay ? `<p class="muted" style="margin:8px 0 0;"><strong>الإقامة:</strong> ${escapeHtml(d.stay.name_ar)} (${d.stay.solar_24h ? "طاقة شمسية 24/7" : "طاقة قياسية"})</p>` : ""}
      </div>
    `
    )
    .join("");

  targetEl.innerHTML = `
    <div style="margin-top:12px;">
      <h3>${escapeHtml(plan.title_ar)} ${statusBadge}</h3>
      <div class="actions-row">
        <button class="btn btn-secondary" type="button" data-export="gpx">GPX</button>
        <button class="btn btn-secondary" type="button" data-export="ics">ICS</button>
        <button class="btn btn-secondary" type="button" data-export="kml">KML</button>
        <button class="btn btn-secondary" type="button" data-export="markdown">Markdown</button>
        <button class="btn btn-gold" type="button" id="saveTripBtn">حفظ دون إنترنت</button>
      </div>
      <div style="margin-top:10px;">${daysHtml}</div>
    </div>
  `;

  targetEl.querySelectorAll("[data-export]").forEach((btn) => {
    btn.addEventListener("click", () => exportPlan(btn.dataset.export));
  });
  const saveBtn = document.getElementById("saveTripBtn");
  if (saveBtn) {
    saveBtn.addEventListener("click", async () => {
      await idbPut("saved_trips", {
        id: `trip-${Date.now()}`,
        savedAt: new Date().toISOString(),
        plan
      });
      await renderSavedTrips();
    });
  }
}

async function buildPlan() {
  const govs = document
    .getElementById("tripGovs")
    .value.split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  const body = {
    governorates: govs.length ? govs : ["Damascus"],
    days: Number(document.getElementById("tripDays").value) || 2,
    pace: document.getElementById("tripPace").value,
    require_solar_24h: document.getElementById("tripSolar").checked,
    start_date: document.getElementById("tripStart").value || null
  };
  const out = document.getElementById("tripOutput");
  try {
    const plan = await fetchJSON("/api/trips/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    lastPlan = plan;
    renderPlan(plan, out);
  } catch (err) {
    out.innerHTML = `<p class="muted">Error building plan: ${escapeHtml(err.message)}</p>`;
  }
}

async function renderSavedTrips() {
  const trips = await idbGetAll("saved_trips");
  const container = document.getElementById("savedTripsList");
  if (!trips.length) {
    container.innerHTML = `<p class="muted">لا توجد رحلات محفوظة بعد / No saved trips yet.</p>`;
    return;
  }
  container.innerHTML = trips
    .map(
      (t) => `
      <div class="item-card" style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <div>
          <strong>${escapeHtml(t.plan.title_ar)}</strong>
          <div class="muted">${escapeHtml(t.savedAt.slice(0, 16).replace("T", " "))}</div>
        </div>
        <div class="actions-row" style="margin:0;">
          <button class="btn btn-secondary" type="button" data-load-trip="${escapeHtml(t.id)}">عرض</button>
          <button class="btn btn-secondary" type="button" data-del-trip="${escapeHtml(t.id)}">حذف</button>
        </div>
      </div>
    `
    )
    .join("");

  container.querySelectorAll("[data-load-trip]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const found = trips.find((t) => t.id === btn.dataset.loadTrip);
      if (found) {
        lastPlan = found.plan;
        renderPlan(found.plan, document.getElementById("tripOutput"));
      }
    });
  });
  container.querySelectorAll("[data-del-trip]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await idbDelete("saved_trips", btn.dataset.delTrip);
      await renderSavedTrips();
    });
  });
}

// ---------------- City Transit (syrian.zone — 14 cities, 138 routes, offline cached) ----------------
async function ensureTransitData() {
  if (offlinePack.transitData && Array.isArray(offlinePack.transitData.cities)) {
    return offlinePack.transitData;
  }
  try {
    const data = await fetchJSON("/api/transit/all");
    offlinePack.transitData = data;
    await idbPut("binary_packs", {
      id: "city_transit",
      updatedAt: new Date().toISOString(),
      data
    });
    return data;
  } catch {
    const cached = await idbGet("binary_packs", "city_transit");
    if (cached && cached.data) {
      offlinePack.transitData = cached.data;
      return cached.data;
    }
    return { cities: [], routes: [], source: "syrian.zone" };
  }
}

function renderTransitRoutes(data) {
  const citySel = document.getElementById("transitCity");
  const filterVal = (document.getElementById("transitFilter").value || "").trim().toLowerCase();
  const stats = document.getElementById("transitStats");
  const listEl = document.getElementById("transitRoutesList");
  if (!citySel || !listEl) return;

  const selectedCity = citySel.value || "";
  const routes = (data.routes || []).filter((r) => {
    if (selectedCity && r.city_id !== selectedCity) return false;
    if (filterVal) {
      const hay = `${r.name_ar || ""} ${r.name_en || ""}`.toLowerCase();
      if (!hay.includes(filterVal)) return false;
    }
    return true;
  });

  if (stats) {
    stats.textContent =
      currentLang === "ar"
        ? `النتائج: ${routes.length} خط من أصل ${(data.routes || []).length} · المصدر: syrian.zone / المساحة السورية`
        : `Showing ${routes.length} of ${(data.routes || []).length} routes · Source: syrian.zone`;
  }

  if (!routes.length) {
    listEl.innerHTML = `<p class="muted">${currentLang === "ar" ? "لا توجد خطوط مطابقة." : "No matching routes."}</p>`;
    return;
  }

  listEl.innerHTML = routes
    .map((r) => {
      const fare =
        r.fare_syp_note !== null && r.fare_syp_note !== undefined && String(r.fare_syp_note).trim() !== ""
          ? `${escapeHtml(r.fare_syp_note)} SYP*`
          : currentLang === "ar"
            ? "تحقق ميدانياً"
            : "Check on site";
      return `
        <div class="item-card">
          <strong>${escapeHtml(r.name_ar || r.name_en)}</strong>
          ${r.name_en && r.name_ar ? `<div class="muted">${escapeHtml(r.name_en)}</div>` : ""}
          <div style="margin-top:4px;">
            <span class="badge">${escapeHtml(r.city_id)}</span>
            <span class="badge">${escapeHtml(r.stops_count || 0)} stops</span>
            <span class="badge warn">${fare} (needs_field_check)</span>
          </div>
        </div>
      `;
    })
    .join("");
}

async function initTransitTab() {
  const citySel = document.getElementById("transitCity");
  if (!citySel) return;
  const data = await ensureTransitData();
  const cities = data.cities || [];
  citySel.innerHTML =
    `<option value="">${currentLang === "ar" ? "كل المدن (14)" : "All cities (14)"}</option>` +
    cities
      .map(
        (c) =>
          `<option value="${escapeHtml(c.city_id)}">${escapeHtml(c.name_ar)} — ${escapeHtml(c.name_en)} (${c.route_count})</option>`
      )
      .join("");
  renderTransitRoutes(data);
}

async function loadStays() {
  const gov = document.getElementById("stayGov").value.trim();
  const solar = document.getElementById("staySolar").checked;
  const params = new URLSearchParams({ require_solar_24h: String(solar), limit: "10" });
  if (gov) params.set("governorate", gov);
  const out = document.getElementById("staysResults");
  try {
    const data = await fetchJSON(`/api/stays/search?${params.toString()}`);
    const list = data.stays || data.results || [];
    out.innerHTML = list.length
      ? list
          .map((s) => {
            const hasSolar = Boolean(s.power_24h_solar || s.solar_24h);
            const loc = s.locality_ar || s.governorate_ar || s.governorate_en || s.governorate_id || "";
            return `
          <div class="item-card">
            <strong>${escapeHtml(s.name_ar || s.name_en)}</strong>
            <div class="muted">${escapeHtml(loc)} · ${hasSolar ? "طاقة شمسية 24/7 / Solar 24/7" : "Standard"}</div>
            ${s.notes_ar ? `<p class="muted" style="margin:4px 0 0;">${escapeHtml(s.notes_ar)}</p>` : ""}
          </div>
        `;
          })
          .join("")
      : `<p class="muted">لا توجد نتائج مطابقة.</p>`;
  } catch {
    out.innerHTML = `<p class="muted">Offline.</p>`;
  }
}

async function loadInitiatives() {
  const gov = document.getElementById("initGov").value.trim();
  const params = new URLSearchParams({ limit: "12" });
  if (gov) params.set("governorate", gov);
  const out = document.getElementById("initiativesResults");
  try {
    const data = await fetchJSON(`/api/initiatives?${params.toString()}`);
    const list = data.initiatives || data.results || [];
    out.innerHTML = list.length
      ? list
          .map((i) => {
            const region = i.regions_ar || i.governorate_ar || i.governorate_en || i.governorate_id || "";
            return `
          <div class="item-card">
            <strong>${escapeHtml(i.name_ar || i.title_ar || i.name_en)}</strong>
            <div class="muted">${escapeHtml(region)} · ${escapeHtml(i.activity_type || "")}</div>
            ${i.summary_ar ? `<p class="muted" style="margin:4px 0 0;">${escapeHtml(i.summary_ar)}</p>` : ""}
          </div>
        `;
          })
          .join("")
      : `<p class="muted">لا توجد مبادرات مطابقة.</p>`;
  } catch {
    out.innerHTML = `<p class="muted">Offline.</p>`;
  }
}

async function parseOrganizer() {
  const raw_message = document.getElementById("organizerMsg").value.trim();
  const out = document.getElementById("organizerOutput");
  if (!raw_message) return;
  try {
    const data = await fetchJSON("/api/initiatives/parse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ raw_message })
    });
    out.innerHTML = `<pre class="mono-box">${escapeHtml(JSON.stringify(data, null, 2))}</pre>`;
  } catch (err) {
    out.innerHTML = `<p class="muted">Error: ${escapeHtml(err.message)}</p>`;
  }
}

async function refreshOutboxUI() {
  const items = await idbGetAll("outbox");
  document.getElementById("outboxBadge").textContent =
    currentLang === "ar" ? `صندوق لبيك: ${items.length}` : `Labbaik Outbox: ${items.length}`;
  const container = document.getElementById("outboxList");
  if (!items.length) {
    container.innerHTML = `<p class="muted">لا توجد شكاوى معلقة في المتصفح.</p>`;
    return;
  }
  container.innerHTML = items
    .map(
      (item) => `
      <div class="item-card">
        <strong>${escapeHtml(item.payload.venue_name)} — ${escapeHtml(item.payload.city)}</strong>
        <span class="badge ${item.synced ? "ok" : "warn"}">${item.synced ? "تمت المزامنة" : "بانتظار الاتصال"}</span>
        <p class="muted" style="margin:4px 0 0;">${escapeHtml(item.payload.issue_description)}</p>
      </div>
    `
    )
    .join("");
}

async function submitComplaint() {
  const payload = {
    venue_name: document.getElementById("compVenue").value.trim(),
    city: document.getElementById("compCity").value.trim() || "دمشق",
    issue_description: document.getElementById("compIssue").value.trim(),
    unrequested_items_charged: document.getElementById("compUnrequested").checked,
    queue_offline: true
  };
  const out = document.getElementById("complaintOutput");
  if (!payload.venue_name || !payload.issue_description) return;

  try {
    const res = await fetchJSON("/api/complaints/draft", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    await idbPut("outbox", {
      id: `cmp-${Date.now()}`,
      synced: true,
      payload,
      createdAt: new Date().toISOString()
    });
    out.innerHTML = `<pre class="mono-box">${escapeHtml(JSON.stringify(res, null, 2))}</pre>`;
  } catch {
    await idbPut("outbox", {
      id: `cmp-${Date.now()}`,
      synced: false,
      payload,
      createdAt: new Date().toISOString()
    });
    out.innerHTML = `<p class="muted">تم حفظ الشكوى محلياً في IndexedDB وستتم مزامنتها فور عودة الاتصال.</p>`;
  }
  await refreshOutboxUI();
}

async function flushOutbox() {
  const items = await idbGetAll("outbox");
  for (const item of items) {
    if (item.synced) continue;
    try {
      await fetchJSON("/api/complaints/draft", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(item.payload)
      });
      item.synced = true;
      await idbPut("outbox", item);
    } catch {
      break;
    }
  }
  await refreshOutboxUI();
}

async function auditReceipt() {
  const receipt_text = document.getElementById("receiptText").value.trim();
  const city = document.getElementById("compCity").value.trim() || "Damascus";
  const out = document.getElementById("receiptOutput");
  if (!receipt_text) return;
  try {
    const res = await fetchJSON("/api/receipts/audit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ receipt_text, city, queue_offline: false })
    });
    out.innerHTML = `<pre class="mono-box">${escapeHtml(JSON.stringify(res.receipt_audit, null, 2))}</pre>`;
  } catch (err) {
    out.innerHTML = `<p class="muted">Error: ${escapeHtml(err.message)}</p>`;
  }
}

// ---------------- Boot ----------------
function boot() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  loadSafetyRules();

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  document.getElementById("langToggle").addEventListener("click", () => {
    applyLanguage(currentLang === "ar" ? "en" : "ar");
  });
  document.getElementById("searchBtn").addEventListener("click", runSearch);
  document.getElementById("chatSendBtn").addEventListener("click", () => sendChatMessage());
  document.getElementById("chatInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") sendChatMessage();
  });
  document.getElementById("voiceRecordBtn").addEventListener("click", toggleVoiceRecording);
  document.getElementById("syncOfflinePackBtn").addEventListener("click", syncOfflinePackUI);
  document.getElementById("transitCity").addEventListener("change", async () => {
    renderTransitRoutes(await ensureTransitData());
  });
  document.getElementById("transitRefreshBtn").addEventListener("click", async () => {
    renderTransitRoutes(await ensureTransitData());
  });
  document.getElementById("transitFilter").addEventListener("input", async () => {
    renderTransitRoutes(await ensureTransitData());
  });
  document.getElementById("planTripBtn").addEventListener("click", buildPlan);
  document.getElementById("staySearchBtn").addEventListener("click", loadStays);
  document.getElementById("initSearchBtn").addEventListener("click", loadInitiatives);
  document.getElementById("parseOrgBtn").addEventListener("click", parseOrganizer);
  document.getElementById("draftCompBtn").addEventListener("click", submitComplaint);
  document.getElementById("flushOutboxBtn").addEventListener("click", flushOutbox);
  document.getElementById("auditReceiptBtn").addEventListener("click", auditReceipt);

  // Local-only Traveler GUM & PrivacyLens preferences (zero server telemetry)
  const prefIds = ["prefFamily", "prefSmokeFree", "prefSolar", "prefAccessible", "prefCoffee", "prefFaithOptIn", "prefMedOptIn"];
  const loadLocalPrefs = () => {
    try {
      const saved = JSON.parse(localStorage.getItem("syria_traveler_gum_v1") || "{}");
      prefIds.forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.checked = Boolean(saved[id]);
      });
    } catch {}
  };
  const saveLocalPrefs = () => {
    const obj = {};
    prefIds.forEach((id) => {
      const el = document.getElementById(id);
      if (el) obj[id] = Boolean(el.checked);
    });
    try {
      localStorage.setItem("syria_traveler_gum_v1", JSON.stringify(obj));
    } catch {}
  };
  prefIds.forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("change", saveLocalPrefs);
  });
  const wipeBtn = document.getElementById("wipePersonaBtn");
  if (wipeBtn) {
    wipeBtn.addEventListener("click", () => {
      ["prefFaithOptIn", "prefMedOptIn"].forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.checked = false;
      });
      saveLocalPrefs();
    });
  }
  loadLocalPrefs();
  document.getElementById("shareAnswers").addEventListener("change", (evt) => answerFeedback.setConsent(evt.target.checked));
  answerFeedback.start();

  window.addEventListener("online", () => {
    updateNetworkBadge();
    flushOutbox();
    answerFeedback.start();
  });
  const warmUpPhoneEngine = () => phoneEngine.start().catch(() => {});
  window.addEventListener("offline", () => {
    updateNetworkBadge();
    warmUpPhoneEngine();
  });
  if (!navigator.onLine) warmUpPhoneEngine();

  applyLanguage("ar");
  offlinePack.hydrateFromCache().then(() => {
    loadOfflineMap();
    initTransitTab();
  });
  loadPackInfo();
  runSearch();
  loadRichPlaces();
  loadWalkingTours();
  renderSavedTrips();
  loadStays();
  loadInitiatives();
  refreshOutboxUI();
}

boot();
