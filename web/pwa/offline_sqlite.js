/* Client-side Offline Search & Pack Store (sqlite-wasm + IndexedDB GeoJSON fallback).
 * Zero external CDN dependencies: automatically activates sql-wasm if vendored under
 * /static/vendor/sql-wasm.js, and otherwise executes Arabic-normalized search &
 * Haversine nearby queries against the cached GeoJSON pack in IndexedDB.
 */

/* Same names as core/governorates.py: id -> [Arabic, English] */
export const GOVERNORATE_NAMES = {
  damascus: ["دمشق", "Damascus"],
  rif_dimashq: ["ريف دمشق", "Rif Dimashq"],
  aleppo: ["حلب", "Aleppo"],
  homs: ["حمص", "Homs"],
  hama: ["حماة", "Hama"],
  latakia: ["اللاذقية", "Latakia"],
  tartus: ["طرطوس", "Tartus"],
  idlib: ["إدلب", "Idlib"],
  daraa: ["درعا", "Daraa"],
  as_suwayda: ["السويداء", "As-Suwayda"],
  quneitra: ["القنيطرة", "Quneitra"],
  deir_ez_zor: ["دير الزور", "Deir ez-Zor"],
  raqqa: ["الرقة", "Raqqa"],
  al_hasakah: ["الحسكة", "Al-Hasakah"]
};

/* Both display names for a governorate id or English name; anything else reads as Syria. */
function governorateFields(idOrName) {
  const id = String(idOrName || "").toLowerCase().replace(/[- ]/g, "_");
  const [ar, en] = GOVERNORATE_NAMES[id] || ["سوريا", "Syria"];
  return { governorate_ar: ar, governorate_en: en };
}

export function normalizeArabicClient(input) {
  return String(input || "")
    .toLowerCase()
    .replace(/[\u064B-\u065F\u0670\u0640]/g, "")
    .replace(/[أإآ]/g, "ا")
    .replace(/ة/g, "ه")
    .replace(/ى/g, "ي")
    .trim();
}

export function haversineKm(lat1, lon1, lat2, lon2) {
  const R = 6371.0088;
  const toRad = (d) => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(Math.max(0, 1 - a)));
}

export class OfflinePackEngine {
  constructor(idbPutFn, idbGetFn) {
    this.idbPut = idbPutFn;
    this.idbGet = idbGetFn;
    this.sqlDb = null;
    this.geojson = null;
    this.transitData = null;
    this.mode = "unloaded";
  }

  async hydrateFromCache() {
    try {
      const cachedGeo = await this.idbGet("binary_packs", "map_geojson");
      if (cachedGeo && cachedGeo.data && Array.isArray(cachedGeo.data.features)) {
        this.geojson = cachedGeo.data;
        this.mode = "indexeddb_geojson";
      }
      const cachedTransit = await this.idbGet("binary_packs", "city_transit");
      if (cachedTransit && cachedTransit.data && Array.isArray(cachedTransit.data.cities)) {
        this.transitData = cachedTransit.data;
      }
      const cachedSqlite = await this.idbGet("binary_packs", "syria_sqlite");
      if (cachedSqlite && cachedSqlite.bytes && typeof window.initSqlJs === "function") {
        const SQL = await window.initSqlJs({ locateFile: () => "/static/vendor/sql-wasm.wasm" });
        this.sqlDb = new SQL.Database(new Uint8Array(cachedSqlite.bytes));
        this.mode = "sqlite_wasm";
      }
    } catch {
      // Keep graceful unloaded state
    }
    return this.mode;
  }

  async syncOfflinePack() {
    // 1. Download GeoJSON POI + tour snapshot for instant offline search & map
    const geoRes = await fetch("/api/map/geojson");
    if (geoRes.ok) {
      const geo = await geoRes.json();
      this.geojson = geo;
      await this.idbPut("binary_packs", {
        id: "map_geojson",
        updatedAt: new Date().toISOString(),
        data: geo
      });
      if (this.mode === "unloaded") {
        this.mode = "indexeddb_geojson";
      }
    }

    // 2. Download syrian.zone city transit pack (14 cities, 138 routes, ~54 KB)
    try {
      const trRes = await fetch("/api/transit/all");
      if (trRes.ok) {
        const transit = await trRes.json();
        this.transitData = transit;
        await this.idbPut("binary_packs", {
          id: "city_transit",
          updatedAt: new Date().toISOString(),
          data: transit
        });
      }
    } catch {
      // Keep existing cached transit pack if offline
    }

    // 3. Download raw SQLite DB for sqlite-wasm serverless execution
    const sqlRes = await fetch("/api/pack/sqlite");
    if (sqlRes.ok) {
      const buf = await sqlRes.arrayBuffer();
      await this.idbPut("binary_packs", {
        id: "syria_sqlite",
        updatedAt: new Date().toISOString(),
        bytes: buf
      });
      if (typeof window.initSqlJs === "function") {
        const SQL = await window.initSqlJs({ locateFile: () => "/static/vendor/sql-wasm.wasm" });
        this.sqlDb = new SQL.Database(new Uint8Array(buf));
        this.mode = "sqlite_wasm";
      }
    }
    return {
      mode: this.mode,
      placesCount: this.geojson
        ? this.geojson.features.filter((f) => f.properties.kind === "place").length
        : 0
    };
  }

  searchPlaces({ q = "", governorate = "", unescoOnly = false, limit = 12 } = {}) {
    const normQ = normalizeArabicClient(q);
    const normGov = normalizeArabicClient(governorate);

    if (this.sqlDb) {
      try {
        const rows = [];
        const stmt = this.sqlDb.prepare(
          "SELECT slug, name_ar, name_en, governorate_id, city_ar, category, unesco_status, lat, lon, summary_ar FROM places"
        );
        while (stmt.step()) {
          const r = stmt.getAsObject();
          if (unescoOnly && (!r.unesco_status || r.unesco_status === "none")) continue;
          if (normGov && !normalizeArabicClient(r.governorate_id).includes(normGov)) continue;
          if (normQ) {
            const hay = normalizeArabicClient(`${r.name_ar} ${r.name_en} ${r.city_ar} ${r.summary_ar}`);
            if (!hay.includes(normQ)) continue;
          }
          rows.push({
            ...r,
            ...governorateFields(r.governorate_id)
          });
          if (rows.length >= limit) break;
        }
        stmt.free();
        return { source: "sqlite_wasm", results: rows };
      } catch {
        // Fall through to GeoJSON index
      }
    }

    if (!this.geojson) {
      return { source: "none", results: [] };
    }
    const results = [];
    for (const f of this.geojson.features) {
      const p = f.properties || {};
      if (p.kind !== "place") continue;
      if (unescoOnly && (!p.unesco_status || p.unesco_status === "none")) continue;
      if (normGov && !normalizeArabicClient(p.governorate).includes(normGov)) continue;
      if (normQ) {
        const hay = normalizeArabicClient(`${p.name_ar} ${p.name_en} ${p.governorate} ${p.category}`);
        if (!hay.includes(normQ)) continue;
      }
      const [lon, lat] = f.geometry.coordinates;
      results.push({
        slug: p.slug,
        name_ar: p.name_ar,
        name_en: p.name_en,
        ...governorateFields(p.governorate),
        category: p.category,
        unesco_status: p.unesco_status,
        lat,
        lon,
        summary_ar: "(بيانات مخزّنة محلياً دون إنترنت)"
      });
      if (results.length >= limit) break;
    }
    return { source: "indexeddb_geojson", results };
  }

  searchNearby(lat, lon, radiusKm = 25, limit = 10) {
    if (!this.geojson) return [];
    const out = [];
    for (const f of this.geojson.features) {
      if (f.properties.kind !== "place") continue;
      const [pLon, pLat] = f.geometry.coordinates;
      const dist = haversineKm(lat, lon, pLat, pLon);
      if (dist <= radiusKm) {
        out.push({ ...f.properties, lat: pLat, lon: pLon, distance_km: Number(dist.toFixed(2)) });
      }
    }
    out.sort((a, b) => a.distance_km - b.distance_km);
    return out.slice(0, limit);
  }
}
