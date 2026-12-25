/* Syria Tourism AI v2 — Offline-First PWA Client (IndexedDB + Service Worker) */

const I18N = {
  ar: {
    appTitle: "دليل سوريا السياحي الذكي",
    appSubtitle: "يعمل دون إنترنت · لهجات سورية · تخطيط رحلات · لبيك 011137",
    tabExplore: "استكشف",
    tabTours: "جولات مشي",
    tabPlanner: "مخطط الرحلة",
    tabLocal: "إقامة ومبادرات",
    tabSafety: "لبيك وتدقيق الفواتير",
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
    tabExplore: "Explore",
    tabTours: "Walking Tours",
    tabPlanner: "Trip Planner",
    tabLocal: "Stays & Local",
    tabSafety: "Labbaik & Audit",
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
const DB_VERSION = 1;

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
    };
    req.onsuccess = () => resolve(req.result);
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

async function loadPackInfo() {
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
    container.innerHTML = `<p class="muted">تعذّر الاتصال مؤقتاً — جرب استعلاماً محفوظاً.</p>`;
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
        return `
          <div class="item-card">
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

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  document.getElementById("langToggle").addEventListener("click", () => {
    applyLanguage(currentLang === "ar" ? "en" : "ar");
  });
  document.getElementById("searchBtn").addEventListener("click", runSearch);
  document.getElementById("planTripBtn").addEventListener("click", buildPlan);
  document.getElementById("staySearchBtn").addEventListener("click", loadStays);
  document.getElementById("initSearchBtn").addEventListener("click", loadInitiatives);
  document.getElementById("parseOrgBtn").addEventListener("click", parseOrganizer);
  document.getElementById("draftCompBtn").addEventListener("click", submitComplaint);
  document.getElementById("flushOutboxBtn").addEventListener("click", flushOutbox);
  document.getElementById("auditReceiptBtn").addEventListener("click", auditReceipt);

  window.addEventListener("online", () => {
    updateNetworkBadge();
    flushOutbox();
  });
  window.addEventListener("offline", updateNetworkBadge);

  applyLanguage("ar");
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
