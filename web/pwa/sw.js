const CACHE_NAME = "syria-tourism-pwa-v2-13-shell";
const API_CACHE = "syria-tourism-pwa-v2-13-api";
const PYTHON_CACHE = "syria-tourism-python"; // Filled by phone_engine.js; kept across app updates

const APP_SHELL = [
  "/",
  "/manifest.webmanifest",
  "/icon.svg",
  "/static/styles.css",
  "/static/app.js",
  "/static/answer_feedback.js",
  "/static/safety.js",
  "/api/safety/rules",
  "/static/offline_sqlite.js",
  "/static/offline_map.js",
  "/static/phone_engine.js",
  "/static/phone_engine_core.js",
  "/static/phone_engine_worker.js",
  "/static/vendor/maplibre-gl.css",
  "/static/vendor/maplibre-gl.js",
  "/static/vendor/pmtiles.js",
  "/static/vendor/sql-wasm.js",
  "/static/vendor/sql-wasm.wasm"
];

/* The server marks its files "Vary: Origin", and browsers send Origin for app.js but not when the shell is stored.
   Without ignoreVary the stored app.js is not found, and the page opens dead when there is no connection. */
function fromCache(request) {
  return caches.match(request, { ignoreVary: true });
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k !== CACHE_NAME && k !== API_CACHE && k !== PYTHON_CACHE)
          .map((k) => caches.delete(k))
      )
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") {
    return;
  }

  const url = new URL(request.url);

  // Never intercept Range / PMTiles byte-range requests (Cache API rejects HTTP 206 Partial Content)
  if (request.headers.get("range") || url.pathname === "/api/map/syria.pmtiles") {
    return;
  }

  // Emergency rules must never wait for a weak connection: answer from the cache, refresh behind it
  if (url.pathname === "/api/safety/rules") {
    const refreshed = fetch(request).then((response) => {
      if (response.status === 200) {
        const copy = response.clone();
        event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.put(request, copy)));
      }
      return response;
    });
    event.respondWith(fromCache(request).then((cached) => cached || refreshed));
    event.waitUntil(refreshed.catch(() => {}));
    return;
  }

  // The page stores these itself: the Python runtime in its own cache, the packs in IndexedDB
  if (url.pathname.startsWith("/static/vendor/python/") || url.pathname.startsWith("/api/pack/phone-engine")) {
    event.respondWith(fromCache(request).then((cached) => cached || fetch(request)));
    return;
  }

  // Network-first with cached fallback for read-only API calls
  if (url.pathname.startsWith("/api/")) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.status === 200) {
            const copy = response.clone();
            caches.open(API_CACHE).then((cache) => cache.put(request, copy));
          }
          return response;
        })
        .catch(async () => (await fromCache(request)) || Response.error())
    );
    return;
  }

  // Cache-first for app shell & static assets
  event.respondWith(
    fromCache(request).then((cached) => {
      if (cached) return cached;
      return fetch(request).then((response) => {
        if (response.status === 200) {
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
        }
        return response;
      });
    })
  );
});
