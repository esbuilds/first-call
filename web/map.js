// The map: Leaflet on a canvas, no tiles. Every shape comes from web/data.
import { esc } from "./esc.js";

const L = globalThis.L;

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const ll = ([lon, lat]) => [lat, lon];

export function createMap(el, { nc, rivers, intakes }) {
  const renderer = L.canvas({ padding: 0.3 });
  const map = L.map(el, { renderer, preferCanvas: true, zoomSnap: 0.25, attributionControl: false, minZoom: 6, maxZoom: 14 });
  new ResizeObserver(() => map.invalidateSize()).observe(el); // the Cypher drawer changes the map's height
  const c = { land: css("--land"), line: css("--line"), hydro: css("--hydro"), sewer: css("--sewer"),
    water: css("--water"), tidal: css("--tidal"), ink: css("--ink"), muted: css("--muted") };

  const allLines = rivers.features.flatMap((f) => f.geometry.coordinates.map((line) => line.map(ll)));
  map.fitBounds(L.latLngBounds(allLines.flat())); // the view is the rivers' own extent, so no second bounding box lives here

  // The NC outline is drawn darker than --line (a UI border color) so the state reads as a shape on video.
  L.geoJSON(nc, { renderer, interactive: false, style: { color: c.tidal, weight: 1.2, fillColor: c.land, fillOpacity: 1 } }).addTo(map);
  // Every reach in one polyline: one canvas path is far cheaper to draw than 6,521 layers, one per segment.
  // 0.8 px at low opacity: a 0.5 px hairline shimmers after H.264 compression.
  L.polyline(allLines, { renderer, interactive: false, color: c.hydro, weight: 0.8, opacity: 0.4 }).addTo(map);

  const intakeMarks = new Map();
  for (const f of intakes.features) {
    const p = f.properties;
    const m = L.circleMarker(ll(f.geometry.coordinates), { renderer, radius: 3.5, weight: 1.5, color: c.muted, fillColor: c.land, fillOpacity: 1 })
      .bindTooltip(`${esc(p.utility)}<br>intake: ${esc(p.name)}`)
      .addTo(map);
    intakeMarks.set(p.id, m);
  }

  const result = L.layerGroup().addTo(map); // everything one start draws
  const lit = L.layerGroup().addTo(result);
  const pipes = L.layerGroup().addTo(result);
  let circle = null; // the radius beat's circle, faded once the river beat starts
  const top = L.layerGroup().addTo(map); // start marker above everything

  const resetIntakes = () => {
    for (const m of intakeMarks.values()) m.setStyle({ radius: 3.5, color: c.muted, fillColor: c.land, fillOpacity: 1, weight: 1.5 });
  };
  const caption = el.parentElement.querySelector(".caption");

  return {
    leaflet: map,
    clear() {
      result.clearLayers();
      result.addLayer(lit.clearLayers());
      result.addLayer(pipes.clearLayers());
      top.clearLayers();
      resetIntakes();
    },
    /** label is plain text (a facility name or "Pin"); it is escaped here. */
    showStart({ lat, lon, kind, label }) {
      const html = `<div class="${kind === "pin" ? "pin" : "outfall"}-icon"></div>`;
      L.marker([lat, lon], { icon: L.divIcon({ className: "", html, iconSize: [14, 14], iconAnchor: [7, 7] }), keyboard: false })
        .bindTooltip(esc(label), { direction: "top", offset: [0, -8] })
        .addTo(top);
    },
    showCircle(lat, lon, meters) {
      circle = L.circle([lat, lon], { renderer, radius: meters, color: c.ink, weight: 1.5, dashArray: "6 5", fill: true, fillColor: c.ink, fillOpacity: 0.04, interactive: false }).addTo(result);
    },
    /** Intakes a radius search finds: ringed, and filled when the river also reaches them. */
    ringIntakes(ids, reached) {
      for (const id of ids) {
        intakeMarks.get(id)?.setStyle({ radius: 5, weight: 2, color: c.ink, fillColor: reached.has(id) ? c.ink : c.land });
      }
    },
    resetIntakes,
    /** After the radius beat: every intake stays on the map, but small and gray until the river reaches it. */
    quietIntakes() {
      circle?.setStyle({ opacity: 0.3, fillOpacity: 0.012 });
      for (const m of intakeMarks.values()) m.setStyle({ radius: 2.2, weight: 1, color: c.tidal, fillColor: c.tidal, fillOpacity: 0.5 });
    },
    lightReach(coords, tidal) {
      const line = coords.map(ll);
      // A wide faint underlay so the lit river reads at a glance on compressed video. Butt caps: adjacent
      // reaches share endpoints, and round caps would stack the opacity into beads at every joint.
      // Tidal reaches get no glow, so they keep their own (no estimate) look.
      if (!tidal) L.polyline(line, { renderer, interactive: false, color: c.sewer, weight: 11, opacity: 0.16, lineCap: "butt", lineJoin: "round" }).addTo(lit);
      L.polyline(line, { renderer, interactive: false, color: tidal ? c.tidal : c.sewer, weight: 3.2,
        dashArray: tidal ? "2 5" : null, lineCap: "round" }).addTo(lit);
    },
    lightIntake(id) {
      const m = intakeMarks.get(id);
      if (!m) return;
      m.setStyle({ radius: 6.5, weight: 2, color: "#fff", fillColor: c.water, fillOpacity: 1 });
      m.bringToFront();
    },
    /** lines are plain text (buyer name, "buys from" seller), escaped and shown one per line. */
    pipe(from, to, lines) {
      L.polyline([from, to], { renderer, interactive: false, color: c.water, weight: 1.2, opacity: 0.6, dashArray: "5 4" }).addTo(pipes);
      L.circleMarker(to, { renderer, radius: 4, weight: 1.5, color: c.water, fillColor: "#fff", fillOpacity: 1 })
        .bindTooltip(lines.map(esc).join("<br>")).addTo(pipes);
    },
    /** Fit the map to points, keeping them out from under the caption card (bottom left, over the map).
     *  The card is cleared either by reserving a strip under it or a column beside it, whichever zooms in more. */
    fit(points, animate = true) {
      if (!points.length) return;
      map.invalidateSize({ pan: false }); // the Cypher drawer may have just resized the map; the ResizeObserver fires later
      const bounds = L.latLngBounds(points);
      const box = el.getBoundingClientRect(), card = caption?.getBoundingClientRect();
      const pad = 28;
      // ponytail: the card's height changes per beat and is measured before the new beat's text lands, so floor it.
      const below = card ? Math.max(box.bottom - card.top, 220) : 0, beside = card ? card.right - box.left : 0;
      const options = [
        { paddingTopLeft: [pad, pad], paddingBottomRight: [pad, pad + below] },
        { paddingTopLeft: [pad + beside, pad], paddingBottomRight: [pad, pad] },
      ];
      const zoomOf = (o) => map.getBoundsZoom(bounds, false, L.point(o.paddingTopLeft).add(o.paddingBottomRight));
      const opts = { ...(zoomOf(options[1]) > zoomOf(options[0]) ? options[1] : options[0]), maxZoom: 11 };
      if (animate) map.flyToBounds(bounds, { ...opts, duration: 0.8 });
      else map.fitBounds(bounds, opts);
    },
    intakeLatLng(id) {
      return intakeMarks.get(id)?.getLatLng() ?? null;
    },
  };
}
