/* Zero-CDN Offline Interactive Vector Map for Syria (SVG GeoJSON + optional MapLibre/PMTiles hook).
 * Renders Syria's bounding outline, all 89 POI pins color-coded by UNESCO status,
 * walking-tour polylines, and active itinerary routes with Organic Maps deep links.
 */

const SYRIA_BBOX = {
  minLon: 35.4,
  maxLon: 42.5,
  minLat: 32.2,
  maxLat: 37.5
};

// Simplified offline Syria polygon outline (lon, lat) — zero external tile fetches
const SYRIA_OUTLINE = [
  [35.85, 35.95], [36.15, 36.25], [36.75, 36.65], [37.4, 36.75],
  [38.5, 36.85], [39.9, 36.95], [41.2, 37.1], [42.35, 37.1],
  [42.15, 36.45], [41.3, 35.7], [41.0, 34.45], [39.5, 33.45],
  [38.8, 32.7], [36.8, 32.35], [35.7, 32.75], [35.75, 33.3],
  [36.0, 33.9], [36.5, 34.6], [35.95, 34.7], [35.85, 35.25],
  [35.85, 35.95]
];

function project(lon, lat, width, height, pad = 20) {
  const x =
    pad +
    ((lon - SYRIA_BBOX.minLon) / (SYRIA_BBOX.maxLon - SYRIA_BBOX.minLon)) * (width - pad * 2);
  const y =
    height -
    pad -
    ((lat - SYRIA_BBOX.minLat) / (SYRIA_BBOX.maxLat - SYRIA_BBOX.minLat)) * (height - pad * 2);
  return [x, y];
}

function escapeAttr(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function renderOfflineVectorMap(container, geojson, opts = {}) {
  if (!container) return;
  const width = 760;
  const height = 430;
  const onSelect = opts.onSelect || null;
  const routeStops = opts.routeStops || [];

  // Optional upgrade: live MapLibre GL when vendored + PMTiles present
  if (
    geojson &&
    geojson.pmtiles_available &&
    typeof window.maplibregl !== "undefined" &&
    typeof window.pmtiles !== "undefined"
  ) {
    container.innerHTML = `<div id="maplibreHost" style="width:100%;height:${height}px;border-radius:12px;"></div>`;
    try {
      const protocol = new window.pmtiles.Protocol();
      window.maplibregl.addProtocol("pmtiles", protocol.tile);
      const map = new window.maplibregl.Map({
        container: "maplibreHost",
        style: {
          version: 8,
          sources: {
            syria: { type: "vector", url: `pmtiles://${location.origin}${geojson.pmtiles_url}` }
          },
          layers: [{ id: "bg", type: "background", paint: { "background-color": "#efe7d8" } }]
        },
        center: [38.3, 34.9],
        zoom: 6
      });
      (geojson.features || [])
        .filter((f) => f.properties.kind === "place")
        .forEach((f) => {
          new window.maplibregl.Marker({
            color: f.properties.unesco_status === "inscribed" ? "#c69a3b" : "#143d33"
          })
            .setLngLat(f.geometry.coordinates)
            .setPopup(
              new window.maplibregl.Popup().setHTML(
                `<strong>${escapeAttr(f.properties.name_ar)}</strong><br/>${escapeAttr(f.properties.name_en)}`
              )
            )
            .addTo(map);
        });
      return;
    } catch {
      // Fallback smoothly to SVG vector map
    }
  }

  const features = (geojson && geojson.features) || [];
  const places = features.filter((f) => f.properties.kind === "place");
  const tours = features.filter((f) => f.properties.kind === "walking_tour");

  const outlinePts = SYRIA_OUTLINE.map(([lon, lat]) => project(lon, lat, width, height).join(",")).join(" ");

  const tourLines = tours
    .map((t) => {
      const pts = t.geometry.coordinates.map(([lon, lat]) => project(lon, lat, width, height).join(",")).join(" ");
      return `<polyline points="${pts}" fill="none" stroke="#1f6f4a" stroke-width="2.5" stroke-dasharray="5,3" />`;
    })
    .join("");

  const routeLine =
    routeStops.length >= 2
      ? `<polyline points="${routeStops
          .map((s) => project(s.lon, s.lat, width, height).join(","))
          .join(" ")}" fill="none" stroke="#9f2d2b" stroke-width="2.8" />`
      : "";

  const pins = places
    .map((f, idx) => {
      const [lon, lat] = f.geometry.coordinates;
      const [x, y] = project(lon, lat, width, height);
      const status = f.properties.unesco_status || "none";
      const fill =
        status === "inscribed" ? "#c69a3b" : status === "tentative" ? "#267c72" : "#143d33";
      const r = status === "inscribed" ? 6.5 : 4.5;
      return `<circle class="map-pin" data-idx="${idx}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r}" fill="${fill}" stroke="#fffdf8" stroke-width="1.2"><title>${escapeAttr(f.properties.name_ar)} (${escapeAttr(f.properties.name_en)})</title></circle>`;
    })
    .join("");

  const modeBadge = geojson && geojson.pmtiles_available ? "PMTiles Ready" : "Offline Vector Outline (Zero-Tile)";

  container.innerHTML = `
    <div class="offline-map-wrap">
      <div class="map-legend">
        <span><i class="dot" style="background:#c69a3b"></i> UNESCO Inscribed</span>
        <span><i class="dot" style="background:#267c72"></i> UNESCO Tentative</span>
        <span><i class="dot" style="background:#143d33"></i> Landmark</span>
        <span class="badge">${modeBadge} · ${places.length} Pins</span>
      </div>
      <svg viewBox="0 0 ${width} ${height}" class="syria-map-svg" role="img" aria-label="Syria Offline Vector Map">
        <rect x="0" y="0" width="${width}" height="${height}" fill="#e9e1d0" rx="12" />
        <polygon points="${outlinePts}" fill="#fbf7ee" stroke="#143d33" stroke-width="1.8" />
        ${tourLines}
        ${routeLine}
        ${pins}
      </svg>
      <div id="mapPopup" class="map-popup muted">اضغط على أي نقطة على الخريطة لعرض التفاصيل ورابط Organic Maps. / Click any pin for details & Organic Maps link.</div>
    </div>
  `;

  container.querySelectorAll(".map-pin").forEach((circle) => {
    circle.addEventListener("click", () => {
      const f = places[Number(circle.dataset.idx)];
      if (!f) return;
      const [lon, lat] = f.geometry.coordinates;
      const p = f.properties;
      const omUri = `geo:${lat.toFixed(4)},${lon.toFixed(4)}?q=${lat.toFixed(4)},${lon.toFixed(4)}(${encodeURIComponent(p.name_en || p.name_ar)})`;
      const popup = container.querySelector("#mapPopup");
      if (popup) {
        popup.innerHTML = `
          <strong>${escapeAttr(p.name_ar)}</strong> — ${escapeAttr(p.name_en)}
          <span class="badge">${escapeAttr(p.governorate)}</span>
          ${p.unesco_status && p.unesco_status !== "none" ? `<span class="badge unesco">${escapeAttr(p.unesco_status)}</span>` : ""}
          <a class="map-om-link" href="${omUri}">Organic Maps ↗</a>
        `;
      }
      if (onSelect) onSelect(f);
    });
  });
}
