// The map: Leaflet on a canvas, no tiles. Every shape comes from web/data.
import { esc } from "./esc.js";

const L = globalThis.L;

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
// The map is drawn on its own dark plate: --map-<name> where the page sets one, else the page's --<name>.
const mapVar = (name) => css(`--map-${name}`) || css(`--${name}`);
const ll = ([lon, lat]) => [lat, lon];

export function createMap(el, { nc, rivers, intakes }) {
  const renderer = L.canvas({ padding: 0.3 });
  const map = L.map(el, { renderer, preferCanvas: true, zoomSnap: 0.25, attributionControl: false, minZoom: 6, maxZoom: 14 });
  new ResizeObserver(() => map.invalidateSize()).observe(el); // the Cypher drawer changes the map's height
  // halo rings a filled dot against the land; hollow fills an open one.
  const c = { land: mapVar("land"), hydro: mapVar("hydro"), sewer: mapVar("sewer"), casing: mapVar("casing") || "#fff",
    water: mapVar("water"), tidal: mapVar("tidal"), ink: mapVar("ink"), muted: mapVar("muted"), halo: mapVar("halo") || "#fff", hollow: mapVar("hollow") || "#fff" };

  const allLines = rivers.features.flatMap((f) => f.geometry.coordinates.map((line) => line.map(ll)));
  map.fitBounds(L.latLngBounds(allLines.flat())); // the view is the rivers' own extent, so no second bounding box lives here

  // The NC outline is drawn darker than --line (a UI border color) so the state reads as a shape on video.
  L.geoJSON(nc, { renderer, interactive: false, style: { color: c.tidal, weight: 1.2, fillColor: c.land, fillOpacity: 1 } }).addTo(map);
  // Every reach in one polyline: one canvas path is far cheaper to draw than 6,521 layers, one per segment.
  // 0.8 px, not a 0.5 px hairline, which shimmers after H.264 compression; 0.55 so the network reads on the plate.
  L.polyline(allLines, { renderer, interactive: false, color: c.hydro, weight: 0.8, opacity: 0.55 }).addTo(map);

  // Lettering. Nothing is placed by hand: towns sit at their Census Gazetteer internal points (data/places.json),
  // and river names follow the named reaches in rivers.geojson. Every name takes the first spot that clears the
  // sheet edge, what lies on the sheet (caption, legend, controls, the start), the lit river and the names
  // already set; a name with no such spot is not drawn. Redone after every move or zoom and once the river is lit.
  map.createPane("lettering").style.zIndex = 450;
  map.getPane("lettering").style.pointerEvents = "none";
  const NS = "http://www.w3.org/2000/svg";
  const svg = map.getPane("lettering").appendChild(document.createElementNS(NS, "svg"));
  svg.setAttribute("class", "lettering"); svg.setAttribute("width", 1); svg.setAttribute("height", 1); svg.setAttribute("aria-hidden", "true");
  const key = ([x, y]) => `${x},${y}`;
  const nameOf = new Map(); // a named reach's first point to its river's lettering
  const waters = [["Cape Fear River"], ["Deep River"], ["Haw River"], ["South River"], ["Northeast Cape Fear River", "Northeast Cape Fear R."]]
    .map(([name, label = name], i) => {
      // The longest run of this name's reaches, each joined to the one that starts where it ends (downstream order).
      const lines = rivers.features.filter((f) => f.properties.name === name).flatMap((f) => f.geometry.coordinates);
      const from = new Map(lines.map((l) => [key(l[0]), l])), ends = new Set(lines.map((l) => key(l.at(-1))));
      let best = [];
      for (const head of lines.filter((l) => !ends.has(key(l[0])))) {
        const run = [], seen = new Set();
        for (let l = head; l && !seen.has(l); l = from.get(key(l.at(-1)))) { seen.add(l); run.push(...l); }
        if (run.length > best.length) best = run;
      }
      const path = svg.appendChild(document.createElementNS(NS, "path"));
      path.id = `water${i}`; path.setAttribute("fill", "none");
      const text = svg.appendChild(document.createElementNS(NS, "text"));
      if (i === 0) text.setAttribute("class", "main");
      const tp = text.appendChild(document.createElementNS(NS, "textPath"));
      tp.setAttribute("href", `#water${i}`); tp.setAttribute("startOffset", "50%"); tp.setAttribute("text-anchor", "middle");
      tp.textContent = label;
      const w = { line: best.map(ll), path, text };
      for (const l of lines) nameOf.set(key(l[0]), w);
      return w;
    });
  let places = [];
  {
    const d = JSON.parse(document.getElementById("places")?.textContent || '{"places":[]}'); // data/places.json, inlined in index.html
    places = d.places.map((p) => {
      const m = L.marker([p.lat, p.lon], { pane: "lettering", interactive: false, keyboard: false,
        icon: L.divIcon({ className: "", iconSize: [0, 0], html: `<span class="place" aria-hidden="true">${esc(p.name)}</span>` }) }).addTo(map);
      return { span: m.getElement().firstChild, optional: !!p.optional, ll: [p.lat, p.lon], name: p.name };
    });
  }
  const litLines = []; // [lat, lon] lines of the lit river, which no name may cross
  let startWater = null; // the first named river the lit path reaches: its name is set first, from the start down

  // Rect r ({l, t, r, b}, container px) against segment ab: Liang-Barsky clipping.
  const crosses = (r, ax, ay, bx, by) => {
    let t0 = 0, t1 = 1;
    const dx = bx - ax, dy = by - ay;
    for (const [p, q] of [[-dx, ax - r.l], [dx, r.r - ax], [-dy, ay - r.t], [dy, r.b - ay]]) {
      if (p === 0) { if (q < 0) return false; continue; }
      const t = q / p;
      if (p < 0) { if (t > t1) return false; if (t > t0) t0 = t; } else { if (t < t0) return false; if (t < t1) t1 = t; }
    }
    return true;
  };
  // Points every step px along a line of L.points.
  const resample = (line, step) => {
    const out = line.slice(0, 1);
    let need = step;
    for (let k = 1; k < line.length; k++) {
      let a = line[k - 1], d = a.distanceTo(line[k]);
      for (; d >= need; d -= need, need = step) { a = a.add(line[k].subtract(a).multiplyBy(need / d)); out.push(a); }
      need -= d;
    }
    return out;
  };
  const meet = (a, b) => a.l < b.r && b.l < a.r && a.t < b.b && b.t < a.b;
  const grow = (r, d) => ({ l: r.l - d, t: r.t - d, r: r.r + d, b: r.b + d });

  function relabel() {
    if (!map._loaded) return;
    const box = el.getBoundingClientRect();
    const local = (q) => ({ l: q.left - box.left, t: q.top - box.top, r: q.right - box.left, b: q.bottom - box.top });
    const inset = parseFloat(getComputedStyle(el, "::after").inset) || 9; // the neatline
    const sheet = { l: inset + 2, t: inset + 2, r: box.width - inset - 2, b: box.height - inset - 2 };
    const inside = (q) => q.l >= sheet.l && q.t >= sheet.t && q.r <= sheet.r && q.b <= sheet.b;
    const taken = [...el.parentElement.children].filter((k) => k !== el)
      .concat([...el.querySelectorAll(".leaflet-control, .outfall-icon, .pin-icon")])
      .map((k) => local(k.getBoundingClientRect())).filter((q) => q.r > q.l);
    const segs = [];
    for (const line of litLines) {
      const p = line.map((x) => map.latLngToContainerPoint(x));
      for (let k = 1; k < p.length; k++) segs.push([p[k - 1].x, p[k - 1].y, p[k].x, p[k].y]);
    }
    // Clear of the sheet edge, the furniture, the names already set, and the lit river with its casing.
    const clear = (rects, self) => {
      if (!rects.every(inside) || rects.some((q) => taken.some((t) => !(self && t.span === self) && meet(grow(q, 2), t)))) return false;
      const all = rects.reduce((a, q) => ({ l: Math.min(a.l, q.l), t: Math.min(a.t, q.t), r: Math.max(a.r, q.r), b: Math.max(a.b, q.b) }));
      const near = segs.filter(([ax, ay, bx, by]) => crosses(grow(all, 5), ax, ay, bx, by));
      return !rects.some((q) => near.some((s) => crosses(grow(q, 4), ...s)));
    };

    const town = (span) => {
      span.style.visibility = "hidden";
      for (const off of ["8px", "22px"]) {
        span.style.setProperty("--off", off);
        for (const side of ["e", "w", "ne", "nw", "se", "sw", "n", "s"]) {
          span.dataset.side = side;
          const q = local(span.getBoundingClientRect());
          if (clear([q], span)) { span.style.visibility = ""; taken.push(q); return; }
        }
      }
    };
    // A phone map is a strip under 200 px tall: it names only the town nearest the start and Wilmington, at the mouth.
    const startAt = litLines[0] && map.latLngToContainerPoint(litLines[0][0]);
    const far = (p) => map.latLngToContainerPoint(p.ll).distanceTo(startAt);
    const nearest = startAt && places.reduce((a, p) => (far(p) < far(a) ? p : a));
    const shown = box.width >= 600 ? places : places.filter((p) => p === nearest || p.name === "Wilmington");
    for (const p of places) if (!shown.includes(p)) p.span.style.visibility = "hidden";
    // Each town's dot is taken too, though its own name may sit beside it.
    for (const p of shown) { const r = local(p.span.parentElement.getBoundingClientRect()); taken.push({ ...grow({ ...r, r: r.l, b: r.t }, 5), span: p.span }); }

    // A river name: windows along the smoothed river, flattest first, the name on a gentle quadratic through each
    // window's ends and middle (on the wiggly line itself an offset name bunches inside each bend and spreads past
    // the path's end outside), set above or below, nearest first, reading left to right.
    const toLayer = (p) => map.containerPointToLayerPoint(p);
    const river = (w, smooth, near) => {
      w.path.setAttribute("d", "M0 0L9999 0");
      const len = w.text.getComputedTextLength();
      const half = Math.ceil((len + 24) / 12); // half the name and some slack, in 6 px steps
      const starts = [];
      for (let at = half; at + half < smooth.length; at += 3) {
        const a = smooth[at - half], b = smooth[at + half], chord = a.distanceTo(b);
        const bow = 2 * smooth[at].distanceTo(a.add(b).divideBy(2)) / chord;
        if (bow <= (near == null ? 0.25 : 0.45) && chord >= len + 12 && smooth.slice(at - half, at + half + 1).every((p) => p.x > sheet.l && p.x < sheet.r && p.y > sheet.t && p.y < sheet.b)) starts.push([bow, at]);
      }
      starts.sort(near == null ? (a, b) => a[0] - b[0] : (a, b) => Math.abs(a[1] - near) - Math.abs(b[1] - near));
      for (const [, at] of starts) {
        let win = smooth.slice(at - half, at + half + 1);
        if (win.at(-1).x < win[0].x) win = win.reverse();
        const [a, m, b] = [win[0], win[win.length >> 1], win.at(-1)].map(toLayer);
        const ctl = m.multiplyBy(2).subtract(a.add(b).divideBy(2));
        w.path.setAttribute("d", `M${a.x} ${a.y}Q${ctl.x} ${ctl.y} ${b.x} ${b.y}`);
        if (w.path.getTotalLength() < len + 12) continue;
        // A smoothed line drifts off a meandering lit one, so the name may need to stand further off.
        for (const dy of near == null ? ["-0.7em", "1.35em", "-1.3em", "1.95em"] : ["-0.7em", "1.35em", "-1.3em", "1.95em", "-1.9em", "2.55em"]) {
          w.text.setAttribute("dy", dy);
          const rects = [];
          try {
            for (let i = 0; i < w.text.getNumberOfChars(); i++) {
              const e = w.text.getExtentOfChar(i); // throws for a glyph past the path's end, which is not drawn
              const p = map.layerPointToContainerPoint([e.x, e.y]), q = map.layerPointToContainerPoint([e.x + e.width, e.y + e.height]);
              if (e.width || e.height) rects.push({ l: p.x, t: p.y, r: q.x, b: q.y });
            }
          } catch { continue; }
          // The letters must march along the chord; where the curve doubles back they fold onto each other.
          const along = rects.map((q) => (q.l + q.r) * (b.x - a.x) + (q.t + q.b) * (b.y - a.y));
          if (rects.length && along.every((v, k) => !k || v > along[k - 1]) && clear(rects)) { taken.push(...rects); return true; }
        }
      }
      return false;
    };

    // The towns of the story first (rivers have fewer spots, but a missing town is worse), then the start river, then
    // the other rivers, each at normal spacing before tight; then the optional towns. The start river may also drop
    // to 85%, bow more and stand further off, and looks first nearest the start.
    shown.filter((p) => !p.optional).forEach((p) => town(p.span));
    for (const w of [...waters].sort((a, b) => (b === startWater) - (a === startWater))) {
      const pts = resample(w.line.map((x) => map.latLngToContainerPoint(x)), 6);
      const R = 6; // smooth over +-36 px, then space the points evenly again
      const smooth = resample(pts.map((_, k) => { const s = pts.slice(Math.max(0, k - R), k + R + 1); return L.point(s.reduce((a, p) => a + p.x, 0) / s.length, s.reduce((a, p) => a + p.y, 0) / s.length); }), 6);
      const first = w === startWater && smooth.length;
      const near = first ? smooth.reduce((k, p, i) => (p.distanceTo(startAt) < smooth[k].distanceTo(startAt) ? i : k), 0) : null;
      const faces = first ? [[0, 0], [0, 1], [1, 0], [1, 1]] : [[0, 0], [0, 1]];
      w.text.style.display = "";
      const set = faces.some(([small, tight]) => {
        w.text.classList.toggle("small", !!small);
        w.text.classList.toggle("tight", !!tight);
        return river(w, smooth, near);
      });
      if (!set) w.text.style.display = "none";
    }
    shown.filter((p) => p.optional).forEach((p) => town(p.span));
  }
  let pending = 0;
  const later = () => { clearTimeout(pending); pending = setTimeout(relabel, 200); };
  map.on("zoomstart", () => { svg.style.visibility = "hidden"; });
  map.on("moveend", () => { svg.style.visibility = ""; relabel(); });
  map.on("resize", later);
  document.fonts?.ready.then(relabel);
  // ponytail: sized once, by the map's width at load; a window dragged across 600 px keeps the first size.
  const phone = el.clientWidth < 600;
  L.control.scale({ position: "bottomright", maxWidth: phone ? 100 : 120, imperial: !phone }).addTo(map);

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
  const pipeOf = new Map(); // buyer pwsid -> [line, dot], so a struck sale record can grey its systems
  let circle = null; // the radius beat's circle, faded once the river beat starts
  const ARROW_M = 40000; // ponytail: fixed spacing, a few arrows on a 300 km path; scale it by zoom if they crowd a close view
  let run = 0; // metres of lit river since the last arrowhead
  const sweepLayer = L.layerGroup(); // the basin sweep's dots, on the map only while toggled on
  const zoneLayer = L.layerGroup(); // the call-list zones: the river colored by its list, while toggled on
  const gaugeLayer = L.layerGroup(); // the flow clock's gauges, while "Hours at" picks a flow
  const segLines = new Map(rivers.features.map((f) => [f.properties.id, f.geometry.coordinates.map((line) => line.map(ll))]));
  const top = L.layerGroup().addTo(map); // start marker above everything

  const resetIntakes = () => {
    for (const m of intakeMarks.values()) m.setStyle({ radius: 3.5, color: c.muted, fillColor: c.land, fillOpacity: 1, weight: 1.5 });
  };
  const caption = el.parentElement.querySelector(".caption");

  return {
    leaflet: map,
    clear() {
      run = 0;
      litLines.length = 0;
      startWater = null;
      later();
      result.clearLayers();
      result.addLayer(lit.clearLayers());
      result.addLayer(pipes.clearLayers());
      pipeOf.clear();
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
    /** coords run downstream (each reach starts where the one above it ends). */
    lightReach(coords, tidal) {
      const line = coords.map(ll);
      litLines.push(line);
      startWater ??= nameOf.get(key(coords[0])) ?? null;
      later();
      // A cream casing under the navy line, as charts case a road. Butt caps, so the next reach's casing
      // starts at the joint instead of painting over the end of this one's line.
      // Tidal reaches get no casing and no arrows, so they keep their own (no estimate) look.
      if (!tidal) L.polyline(line, { renderer, interactive: false, color: c.casing, weight: 7.5, lineCap: "butt", lineJoin: "round" }).addTo(lit);
      L.polyline(line, { renderer, interactive: false, color: tidal ? c.tidal : c.sewer, weight: 3.2,
        dashArray: tidal ? "2 5" : null, lineCap: "round" }).addTo(lit);
      if (tidal) return;
      // An arrowhead every ARROW_M of lit river, pointing the way the water goes. Mercator keeps angles,
      // so the bearing is taken once at zoom 0 and holds at every zoom.
      for (let k = 1; k < line.length; k++) {
        run += map.distance(line[k - 1], line[k]);
        if (run < ARROW_M) continue;
        run = 0;
        const a = map.project(line[Math.max(0, k - 3)], 0), b = map.project(line[k], 0);
        const deg = Math.round(Math.atan2(b.y - a.y, b.x - a.x) * 180 / Math.PI);
        L.marker(line[k], { interactive: false, keyboard: false, icon: L.divIcon({ className: "", iconSize: [0, 0],
          html: `<i class="flow-arrow" style="transform: translate(-50%, -50%) rotate(${deg}deg)"></i>` }) }).addTo(lit);
      }
    },
    lightIntake(id) {
      const m = intakeMarks.get(id);
      if (!m) return;
      m.setStyle({ radius: 6.5, weight: 2, color: c.halo, fillColor: c.water, fillOpacity: 1 });
      m.bringToFront();
    },
    /** Upstream of a tap: the river above its intakes (lines of [lon, lat]) and every permitted outfall on it.
     *  dots: {lat, lon, major, label}, label plain text (escaped here). Majors are drawn larger and on top. */
    showUpstream(lines, dots) {
      const line = lines.map((l) => l.map(ll));
      L.polyline(line, { renderer, interactive: false, color: c.water, weight: 9, opacity: 0.12, lineCap: "butt", lineJoin: "round" }).addTo(lit);
      L.polyline(line, { renderer, interactive: false, color: c.water, weight: 2.4, lineCap: "round" }).addTo(lit);
      for (const d of [...dots].sort((a, b) => a.major - b.major)) {
        L.circleMarker([d.lat, d.lon], d.major
          ? { renderer, radius: 5, weight: 1.5, color: c.halo, fillColor: c.ink, fillOpacity: 1 }
          : { renderer, radius: 2.6, weight: 0.8, color: c.muted, fillColor: c.hollow, fillOpacity: 1 })
          .bindTooltip(esc(d.label)).addTo(pipes);
      }
    },
    /** The flow clock's USGS gauges: a triangle each, filled where the shown list's clock crosses that gauge's
     *  reaches. marks: {lat, lon, used, label}, label plain text (escaped here). An empty list hides them. */
    showGauges(marks) {
      gaugeLayer.clearLayers();
      if (!marks.length) return gaugeLayer.remove();
      for (const g of [...marks].sort((a, b) => a.used - b.used)) {
        const html = `<div class="gauge-icon${g.used ? " used" : ""}"></div>`;
        L.marker([g.lat, g.lon], { icon: L.divIcon({ className: "", html, iconSize: [14, 12], iconAnchor: [7, 6] }), keyboard: false })
          .bindTooltip(esc(g.label).replace(/\n/g, "<br>"), { direction: "top", offset: [0, -6] }).addTo(gaugeLayer);
      }
      gaugeLayer.addTo(map);
    },
    /** The basin sweep: one dot per outfall, filled by its bin (0 = no buyer reached, a hollow gray ring;
     *  1 to 3 = the --sweep1 to --sweep3 ramp). dots: {lat, lon, bin, label}, label plain text. on false hides it. */
    showSweep(dots, on = true) {
      sweepLayer.clearLayers();
      if (!on) return sweepLayer.remove();
      const fill = [null, mapVar("sweep1"), mapVar("sweep2"), mapVar("sweep3")];
      for (const d of [...dots].sort((a, b) => a.bin - b.bin)) {
        L.circleMarker([d.lat, d.lon], d.bin
          ? { renderer, radius: 4, weight: 1.5, color: c.halo, fillColor: fill[d.bin], fillOpacity: 1 }
          : { renderer, radius: 3.5, weight: 1.2, color: c.muted, fillColor: c.hollow, fillOpacity: 1 })
          .bindTooltip(esc(d.label)).addTo(sweepLayer);
      }
      sweepLayer.addTo(map);
    },
    /** The call-list zones: zones is one array of Seg ids per call list, drawn as one line per zone in a
     *  muted hue; lit (a zone index or null) is drawn last, wide, on a dark halo. Redraws in place, so the
     *  highlight can move with the start. on false removes the layer. */
    showZones(zones, { lit = null, on = true } = {}) {
      zoneLayer.clearLayers();
      if (!on) return zoneLayer.remove();
      const order = zones.map((_, i) => i).sort((a, b) => (a === lit) - (b === lit));
      for (const i of order) {
        const lines = zones[i].flatMap((id) => segLines.get(id) ?? []);
        if (!lines.length) continue;
        if (i === lit) L.polyline(lines, { renderer, interactive: false, color: c.halo, weight: 8, opacity: 0.55 }).addTo(zoneLayer);
        L.polyline(lines, i === lit
          ? { renderer, interactive: false, color: c.water, weight: 4.5, opacity: 1 }
          : { renderer, interactive: false, color: `hsl(${(i * 137.508) % 360} 34% 62%)`, weight: 2.2, opacity: 0.85 }).addTo(zoneLayer);
      }
      zoneLayer.addTo(map);
      for (const m of intakeMarks.values()) m.bringToFront();
    },
    /** Storm mode's box: a drag with Shift held, or any drag while armed() (the page turns panning off
     *  then), draws a rectangle; onBox gets [[south, west], [north, east]]. */
    boxSelect({ armed, onBox }) {
      map.boxZoom.disable(); // Shift-drag draws a storm box instead of zooming
      let from = null, rect = null;
      map.on("mousedown", (e) => {
        if (!(armed() || e.originalEvent.shiftKey)) return;
        from = e.latlng;
        rect = L.rectangle([from, from], { renderer, color: c.ink, weight: 1.5, dashArray: "6 5", fillOpacity: 0.05, interactive: false }).addTo(map);
      });
      map.on("mousemove", (e) => { if (from) rect.setBounds([from, e.latlng]); });
      map.on("mouseup", (e) => {
        if (!from) return;
        const b = L.latLngBounds(from, e.latlng);
        from = null;
        rect.remove();
        if (b.getNorth() > b.getSouth() && b.getEast() > b.getWest()) onBox([[b.getSouth(), b.getWest()], [b.getNorth(), b.getEast()]]);
      });
    },
    /** A storm start: its box, and a dot per source (label plain text, escaped here). */
    showSources(box, points) {
      L.rectangle(box, { renderer, color: c.ink, weight: 1.5, dashArray: "6 5", fill: true, fillColor: c.ink, fillOpacity: 0.04, interactive: false }).addTo(result);
      for (const p of points) {
        L.circleMarker([p.lat, p.lon], { renderer, radius: 4.5, weight: 1.5, color: c.halo, fillColor: c.sewer, fillOpacity: 1 })
          .bindTooltip(esc(p.label)).addTo(top);
      }
    },
    /** lines are plain text (buyer name, "buys from" seller), escaped and shown one per line. */
    pipe(from, to, lines, pwsid) {
      const line = L.polyline([from, to], { renderer, interactive: false, color: c.water, weight: 1.2, opacity: 0.6, dashArray: "5 4" }).addTo(pipes);
      const dot = L.circleMarker(to, { renderer, radius: 4, weight: 1.5, color: c.water, fillColor: c.hollow, fillOpacity: 1 })
        .bindTooltip(lines.map(esc).join("<br>")).addTo(pipes);
      if (pwsid) pipeOf.set(pwsid, [line, dot]);
    },
    /** A struck sale record: the pipes and dots of these buyers go grey, and link's pipe (the struck sale
     *  itself, when its buyer stays on the list); an empty set brings every pipe back. */
    greyPipes(pwsids, link = null) {
      let n = 0;
      for (const [id, [line, dot]] of pipeOf) {
        const off = pwsids.has(id), cut = off || id === link;
        line.setStyle({ color: cut ? c.muted : c.water, opacity: cut ? 0.35 : 0.6 });
        dot.setStyle({ color: off ? c.muted : c.water, opacity: off ? 0.5 : 1 });
        n += off;
      }
      return n;
    },
    /** Fit the map to points, keeping them out from under the caption card (bottom left, over the map).
     *  The card is cleared either by reserving a strip under it or a column beside it, whichever zooms in more. */
    fit(points, animate = true) {
      if (!points.length) return;
      map.invalidateSize({ pan: false }); // the Cypher drawer may have just resized the map; the ResizeObserver fires later
      const bounds = L.latLngBounds(points);
      const box = el.getBoundingClientRect(), card = caption?.getBoundingClientRect();
      const pad = box.width > 600 ? 56 : 28; // room for a town's lettering beside the start on a wide map
      // ponytail: the card's height changes per beat and is measured before the new beat's text lands, so floor it.
      // The card only costs room where it actually overlaps the map (at phone widths it can sit below it).
      const over = card && card.top < box.bottom && card.bottom > box.top;
      const below = over ? Math.max(box.bottom - card.top, 220) : 0, beside = over ? card.right - box.left : 0;
      const options = [
        { paddingTopLeft: [pad, pad], paddingBottomRight: [pad, pad + below] },
        { paddingTopLeft: [pad + beside, pad], paddingBottomRight: [pad, pad] },
      ];
      const zoomOf = (o) => map.getBoundsZoom(bounds, false, L.point(o.paddingTopLeft).add(o.paddingBottomRight));
      // An option that leaves almost no map makes getBoundsZoom return a bogus high zoom, which then "wins"
      // and frames empty river at 1024 to 1100 px and 390 px. Only options that leave 200 px count.
      const room = (o) => Math.min(box.width - o.paddingTopLeft[0] - o.paddingBottomRight[0], box.height - o.paddingTopLeft[1] - o.paddingBottomRight[1]);
      const usable = options.filter((o) => room(o) >= 200);
      const pick = usable.length ? usable.reduce((a, c) => (zoomOf(c) > zoomOf(a) ? c : a)) : { paddingTopLeft: [pad, pad], paddingBottomRight: [pad, pad] };
      const opts = { ...pick, maxZoom: 11 };
      if (animate) map.flyToBounds(bounds, { ...opts, duration: 0.8 });
      else map.fitBounds(bounds, opts);
    },
    intakeLatLng(id) {
      return intakeMarks.get(id)?.getLatLng() ?? null;
    },
  };
}

// ---------------------------------------------------------------- trace it back (wave 5 T)
/** Over the upstream view: the reaches still in play (lines of [lon, lat]) and their outfalls, and each river
 *  sample {lat, lon, state: "found" | "clear" | "ask", label}. dots: {lat, lon, label}. Labels are plain text
 *  (escaped here). Calling it again replaces all of it; null clears it. */
const traceLayers = new WeakMap();
export function showTrace(m, t) {
  let layer = traceLayers.get(m);
  if (!layer) {
    layer = L.layerGroup();
    traceLayers.set(m, layer);
    // ponytail: wraps clear() so the next start drops the trace with everything else, without a hook in it
    const clear = m.clear;
    m.clear = (...a) => { layer.clearLayers(); layer.remove(); return clear(...a); };
  }
  layer.clearLayers();
  if (!t) return layer.remove();
  const ink = mapVar("ink"), sewer = mapVar("sewer"), halo = mapVar("halo") || "#fff", hollow = mapVar("hollow") || "#fff";
  for (const line of t.lines) L.polyline(line.map(ll), { interactive: false, color: sewer, weight: 5, opacity: 0.85, lineCap: "round" }).addTo(layer);
  for (const d of t.dots) L.circleMarker([d.lat, d.lon], { radius: 4, weight: 1.5, color: halo, fillColor: sewer, fillOpacity: 1 }).bindTooltip(esc(d.label)).addTo(layer);
  for (const s of t.samples) {
    L.circleMarker([s.lat, s.lon], { radius: s.state === "ask" ? 8 : 6, weight: s.state === "ask" ? 3 : 2, color: ink,
      fillColor: s.state === "found" ? ink : hollow, fillOpacity: 1 }).bindTooltip(esc(s.label)).addTo(layer);
  }
  layer.addTo(m.leaflet);
}
