// The map: Leaflet on a canvas, no tiles. Every shape comes from web/data.
import { esc } from "./esc.js";
import { toFixedEven } from "./calllist.js";

const L = globalThis.L;

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
// The map is drawn on its own dark plate: --map-<name> where the page sets one, else the page's --<name>.
const mapVar = (name) => css(`--map-${name}`) || css(`--${name}`);
const ll = ([lon, lat]) => [lat, lon];
// The route (wave 13 V7): ?arrive=hold freezes on the lit frame, still skips to the finished frame, 0 draws nothing.
const ARRIVE = new URLSearchParams(globalThis.location?.search ?? "").get("arrive");
const ARRIVE_DEFAULT = true; // on: app.js calls map.arrive after every finished list; ?arrive=0 draws nothing
const ARRIVE_ON = ARRIVE == null ? ARRIVE_DEFAULT : ARRIVE !== "0";

export function createMap(el, { nc, rivers, intakes }) {
  const renderer = L.canvas({ padding: 0.3 });
  const map = L.map(el, { renderer, preferCanvas: true, zoomSnap: 0.25, attributionControl: false, minZoom: 6, maxZoom: 14 });
  new ResizeObserver(() => map.invalidateSize()).observe(el); // the Cypher drawer changes the map's height
  // halo rings a filled dot against the land; hollow fills an open one.
  const c = { land: mapVar("land"), hydro: mapVar("hydro"), sewer: mapVar("sewer"), casing: mapVar("casing") || "#fff",
    water: mapVar("water"), sea: mapVar("sea"), tidal: mapVar("tidal"), ink: mapVar("ink"), muted: mapVar("muted"), halo: mapVar("halo") || "#fff", hollow: mapVar("hollow") || "#fff" };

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
  const litMeta = []; // per lit line, for the route's run: its reach (first two points) and whether it is tidal
  let arriveSpans = []; // the route's tags: placed after the story's towns, then furniture for every other name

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

    const town = (span, offs = ["8px", "22px"]) => {
      span.style.visibility = "hidden";
      for (const off of offs) {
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
    // A tag is wider than a name, so it may stand further off; one with no clear spot is dropped, never overlapped.
    arriveSpans.forEach((span) => town(span, ["8px", "22px", "36px", "52px"]));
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

  // ---------------------------------------------------------------- the route (wave 13 V7, docs/showpiece.md)
  // Over the finished map, from the rows: its own canvas pane, projected once after the page's fit settles, drawn
  // per frame. The base map is never touched while it runs: one Leaflet layer added costs 12 ms on a slow phone.
  // An animated fit in flight. Its own zoomend ends it: a moveend can't, since invalidateSize (the page's layout
  // settling mid-fly) fires one while the fly goes on, and a run projected then lands offset from the map.
  let flying = false;
  map.on("zoomend", () => { flying = false; });
  const runPane = map.createPane("arrive"), tagPane = map.createPane("arriveTags");
  runPane.style.zIndex = 440; // over the base canvas (overlay pane, 400), under the lettering (450)
  tagPane.style.zIndex = 460;
  runPane.style.pointerEvents = tagPane.style.pointerEvents = "none";
  const cv = L.DomUtil.create("canvas", "arrive-run", runPane), g = cv.getContext("2d");
  const state = document.body.dataset;
  let reachKm = null; // a reach's first two points -> its NHDPlus km, built on the first run
  let A = null; // the run on the map
  const stripMap = () => el.clientHeight < 300;
  // A resize (a window made smaller, the page's layout settling) keeps the map's centre, not its frame, so the
  // route's ends can leave the plate and its tags sit where they were placed. When the route is on the map and a
  // point the page fitted is now out of view, fit them again and show the route finished: tags placed afresh,
  // readout and Replay kept. A resize that leaves every point in view (the few pixels a cold load settles by)
  // changes nothing, so the run plays on.
  let lastPoints = null, refitTimer = 0;
  const inView = () => {
    const { x: w, y: h } = map.getSize(), M = 24;
    return !lastPoints || lastPoints.every((p) => { const q = map.latLngToContainerPoint(p); return q.x >= M && q.y >= M && q.x <= w - M && q.y <= h - M; });
  };
  map.on("resize", () => {
    if (!A?.begun) return; // before the run starts, go() checks the frame itself
    clearTimeout(refitTimer);
    refitTimer = setTimeout(() => {
      if (!A?.begun || flying || (inView() && stripMap() === !!A.cover)) return;
      const rows = A.rows;
      arriveStop();
      api.fit(lastPoints, false);
      arrive(rows, { still: true });
    }, 250);
  });

  /** End the route now: the canvas, tags and readout go, and the map is today's again. */
  function arriveStop() {
    if (!A) return;
    cancelAnimationFrame(A.raf);
    map.off("movestart zoomstart", arriveStop);
    for (const m of A.marks) m.remove();
    A.read?.remove();
    A.cover?.remove();
    el.querySelector(".leaflet-control-scale")?.style.removeProperty("visibility");
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.clearRect(0, 0, cv.width, cv.height);
    arriveSpans = [];
    A = null;
    state.arrive = "";
    later();
  }

  /** Play the route for these rows (the call list's, as returned), or show it still under reduced motion. */
  function arrive(rows, { hold = ARRIVE === "hold", still = false } = {}) {
    if (!ARRIVE_ON && ARRIVE !== "0") return; // off: the page is exactly today's
    arriveStop();
    const plan = arrivalPlan(rows, { placed: new Set(pipeOf.keys()) });
    if (!plan) return;
    state.arriveRows = String(plan.total.systems);
    if (ARRIVE === "0") { state.arrive = "done"; return; }
    arriveStyle();
    const me = A = { rows, plan, marks: [], raf: 0, read: null, cover: null };
    // A phone's map is a strip under 300 px tall, too small for tags: the arrival line goes over it instead. (A narrow
    // map column that is tall, 504 x 690 at 1024 px, keeps the route and its tags.)
    const go = () => {
      if (A !== me) return;
      if (!inView()) api.fit(lastPoints, false); // the page resized under its own fly: frame it again, at once
      me.begun = true;
      (stripMap() ? beginLine : begin)(me, hold, matchMedia("(prefers-reduced-motion: reduce)").matches, still);
    };
    // Fit once, then start: the run never moves the map. ponytail: a fly another move cancelled never ends with
    // zoomend, so 1.5 s (the fly is 0.8) starts the run anyway.
    let started = false;
    const once = () => { if (!started) { started = true; go(); } };
    if (flying) { map.once("zoomend", once); setTimeout(once, 1500); } else once();
  }

  function begin(me, hold, reduce, still = false) {
    const { plan } = me;
    const px = (latlng) => map.latLngToContainerPoint(latlng);
    // Tags: river rows whose intakes land under 14 px apart share one disc and one tag ("7 to 9").
    const groups = [];
    for (const tag of plan.tags) {
      const at = intakeMarks.get(plan.river[tag.ns[0] - 1].intake)?.getLatLng();
      if (!at) continue;
      const p = px(at), last = groups.at(-1);
      if (last && Math.hypot(last.x - p.x, last.y - p.y) < 14) last.ns.push(...tag.ns);
      else groups.push({ ...tag, ns: [...tag.ns], at, x: p.x, y: p.y, o: 0 });
    }
    me.marks = groups.map((gr) => {
      const first = plan.river[gr.ns[0] - 1];
      const n = gr.first ? "First call" : gr.ns.length > 1 ? `${gr.ns[0]} to ${gr.ns.at(-1)}` : String(gr.ns[0]);
      const html = `<span class="arrive-tag${gr.first ? " first" : ""}${first.text.startsWith("tidal") ? " tidal" : ""}" data-ns="${gr.ns.join(" ")}" `
        + `data-pwsid="${esc(first.pwsid)}" data-x="${Math.round(gr.x)}" data-y="${Math.round(gr.y)}" style="opacity:0"`
        + `${first.text.startsWith("tidal") ? "" : ` title="${esc(gr.text)} at mean annual flow"`}><b>${n}</b>${esc(gr.text)}</span>`;
      return L.marker(gr.at, { pane: "arriveTags", interactive: false, keyboard: false, icon: L.divIcon({ className: "", iconSize: [0, 0], html }) }).addTo(map);
    });
    arriveSpans = me.marks.map((m) => m.getElement().firstChild);

    // The readout: the total is final from the first frame (screen readers get it at once); the running count is a
    // small line under it, aria-hidden, and it reads its final form once the last system is reached.
    me.read = L.control({ position: "bottomleft" });
    me.read.onAdd = () => {
      const d = L.DomUtil.create("div", "arrive-read");
      d.innerHTML = `<p class="n">${plan.total.systems} ${systemWord(plan.total.systems)}<br>${plan.total.people.toLocaleString("en-US")} people served</p>`
        + `<p class="r" aria-hidden="true"></p><p class="s">${esc(arrivalSentence(plan))}</p>`
        + (plan.unplaced ? `<p class="q">${plan.unplaced} of the ${plan.total.buyers} have no map point. They are counted here and listed.</p>` : "")
        + (reduce ? "" : `<button type="button" data-arrive-replay>Replay the route</button>`);
      L.DomEvent.disableClickPropagation(d);
      L.DomEvent.disableScrollPropagation(d);
      d.querySelector("[data-arrive-replay]")?.addEventListener("click", () => arrive(me.rows));
      return d;
    };
    me.read.addTo(map);
    const running = me.read.getContainer().querySelector(".r"), all = plan.total.systems;
    let step = -2;
    const showCount = (k) => {
      if (k === step) return;
      step = k;
      const s = plan.steps[k] ?? { systems: 0 };
      running.textContent = s.systems === all ? `The water reaches all ${all}.` : `The water reaches ${s.systems} of ${all}.`;
    };
    relabel(); // once, before the first frame, with the tags and the readout in place
    const finish = (path) => { // the finished frame: canvas clear, every tag, the final count
      cancelAnimationFrame(me.raf);
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.clearRect(0, 0, cv.width, cv.height);
      for (const s of arriveSpans) s.style.opacity = 1;
      showCount(plan.steps.length - 1);
      state.arrivePath = path;
      state.arrive = "done";
    };
    if (reduce || still) return finish("still");

    // Project once: the lit reaches in container px, each vertex with its river km (the reach's NHDPlus km spread
    // along it by length, from where the reach above it ended), the intakes and both ends of each sale line.
    reachKm ??= new Map(rivers.features.flatMap((f) => f.geometry.coordinates.map((l, i) => [`${l[0]}|${l[1]}`, f.properties.km[i]])));
    const { x: W, y: H } = map.getSize(), dpr = Math.min(2, devicePixelRatio || 1);
    cv.width = W * dpr; cv.height = H * dpr;
    cv.style.width = `${W}px`; cv.style.height = `${H}px`;
    L.DomUtil.setPosition(cv, map.containerPointToLayerPoint([0, 0]));
    const endAt = new Map();
    const lines = litLines.map((line, i) => {
      const n = line.length, xy = new Float32Array(2 * n), km = new Float32Array(n);
      let len = 0;
      for (let j = 0; j < n; j++) {
        const p = px(line[j]);
        xy[2 * j] = p.x; xy[2 * j + 1] = p.y;
        if (j) len += Math.hypot(xy[2 * j] - xy[2 * j - 2], xy[2 * j + 1] - xy[2 * j - 1]);
        km[j] = len;
      }
      const k0 = endAt.get(String(line[0])) ?? 0, k = reachKm.get(litMeta[i].key) ?? 0;
      for (let j = 0; j < n; j++) km[j] = k0 + (len ? k * km[j] / len : 0);
      endAt.set(String(line[n - 1]), k0 + k);
      return { xy, km, n, k0, tidal: litMeta[i].tidal };
    });
    const sales = plan.sales.flatMap((s) => {
      const pl = pipeOf.get(s.pwsid);
      if (!pl) return []; // a buyer with no map point: counted at t1, no line
      const [a, b] = pl[0].getLatLngs().map(px);
      return [{ ax: a.x, ay: a.y, bx: b.x, by: b.y, t0: s.t0, t1: s.t1 }];
    });
    const heads = [];
    const trace = (tidal, km) => {
      g.beginPath();
      for (const l of lines) {
        if (l.tidal !== tidal || l.k0 >= km) continue;
        g.moveTo(l.xy[0], l.xy[1]);
        let j = 1;
        for (; j < l.n && l.km[j] <= km; j++) g.lineTo(l.xy[2 * j], l.xy[2 * j + 1]);
        if (j < l.n) {
          const f = (km - l.km[j - 1]) / (l.km[j] - l.km[j - 1] || 1);
          const hx = l.xy[2 * j - 2] + (l.xy[2 * j] - l.xy[2 * j - 2]) * f, hy = l.xy[2 * j - 1] + (l.xy[2 * j + 1] - l.xy[2 * j - 1]) * f;
          g.lineTo(hx, hy);
          heads.push(hx, hy);
        }
      }
    };
    const fadeAt = plan.ms - 340;
    const draw = (T) => {
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.clearRect(0, 0, W, H);
      const fade = T > fadeAt ? Math.max(0, (plan.ms - T) / 340) : 1;
      g.globalAlpha = 0.56 * Math.min(1, T / plan.lead) * fade; // the veil
      g.fillStyle = c.sea;
      g.fillRect(0, 0, W, H);
      const km = plan.endKm * Math.max(0, Math.min(1, (T - plan.lead) / plan.run));
      g.lineCap = "round"; g.lineJoin = "round";
      // Sale lines grow from the seller over 420 ms; the buyer's disc lands with the line.
      g.beginPath();
      for (const s of sales) {
        if (T <= s.t0) continue;
        const f = Math.min(1, (T - s.t0) / 420);
        g.moveTo(s.ax, s.ay);
        g.lineTo(s.ax + (s.bx - s.ax) * f, s.ay + (s.by - s.ay) * f);
      }
      g.strokeStyle = c.water;
      g.globalAlpha = 0.2 * fade; g.lineWidth = 5; g.stroke();
      g.globalAlpha = fade; g.lineWidth = 1.5; g.stroke();
      g.beginPath();
      for (const s of sales) if (T >= s.t1) { g.moveTo(s.bx + 4.2, s.by); g.arc(s.bx, s.by, 4.2, 0, 2 * Math.PI); }
      g.fillStyle = c.water; g.fill();
      g.lineWidth = 1.4; g.strokeStyle = c.sea; g.stroke();
      // The river to km: casing, a two-stroke glow (no shadowBlur on a long path), the white core; tidal dashed.
      heads.length = 0;
      trace(false, km);
      g.strokeStyle = c.casing; g.lineWidth = 8; g.stroke();
      g.strokeStyle = c.water; g.globalAlpha = 0.18 * fade; g.lineWidth = 10; g.stroke();
      g.globalAlpha = 0.32 * fade; g.lineWidth = 6; g.stroke();
      g.globalAlpha = fade; g.strokeStyle = "#fff"; g.lineWidth = 3.2; g.stroke();
      trace(true, km);
      g.setLineDash([2, 5]); g.globalAlpha = 0.85 * fade; g.strokeStyle = c.ink; g.lineWidth = 3; g.stroke(); g.setLineDash([]);
      g.globalAlpha = fade;
      // Intakes: 0 to 8 to 7 px over 220 ms at the row's time (8.5 for a shared disc).
      for (const d of groups) {
        if (T < d.t) continue;
        const u = (T - d.t) / 220, r = (u >= 1 ? 7 : u < 0.6 ? 8 * u / 0.6 : 8 - (u - 0.6) / 0.4) * (d.ns.length > 1 ? 8.5 / 7 : 1);
        g.beginPath(); g.arc(d.x, d.y, r, 0, 2 * Math.PI);
        g.fillStyle = c.water; g.fill();
        g.lineWidth = 2; g.strokeStyle = "#fff"; g.stroke();
      }
      if (heads.length && km < plan.endKm) { // the head, the one place with shadowBlur
        g.save();
        g.shadowColor = c.water; g.shadowBlur = 14; g.fillStyle = "#fff";
        g.beginPath();
        for (let k = 0; k < heads.length; k += 2) { g.moveTo(heads[k] + 5, heads[k + 1]); g.arc(heads[k], heads[k + 1], 5, 0, 2 * Math.PI); }
        g.fill();
        g.restore();
      }
      groups.forEach((gr, k) => { // tags fade in over 160 ms
        const o = Math.max(0, Math.min(1, (T - gr.t) / 160));
        if (o !== gr.o) arriveSpans[k].style.opacity = gr.o = o;
      });
      let k = step;
      while (k + 1 < plan.steps.length && plan.steps[k + 1].t <= T) k++;
      showCount(k);
    };

    map.on("movestart zoomstart", arriveStop); // bound only now, so the page's own fit cannot end it
    showCount(-1);
    state.arrive = "run";
    if (ARRIVE === "still") return finish("still");
    let t0 = null, slow = 0;
    const tick = () => {
      if (A !== me) return;
      const now = performance.now();
      t0 ??= now;
      const T = now - t0;
      if (hold && T >= fadeAt) { draw(fadeAt); state.arrive = "hold"; return; }
      if (T >= plan.ms) return finish("run");
      draw(T);
      const cost = performance.now() - now; // a slow device gets the finished frame, not a stutter
      slow = cost > 20 ? slow + 1 : 0;
      if (slow >= 2 || cost > 50) return finish("still");
      me.raf = requestAnimationFrame(tick);
    };
    me.raf = requestAnimationFrame(tick);
  }

  /** The arrival line over the phone's strip: the SVG built once, revealed by one clip rectangle at constant km,
   *  each stop switched on as the edge passes it. The text is final from the first frame. A tap lifts it. */
  function beginLine(me, hold, reduce, now = false) {
    const { plan } = me, W = el.clientWidth, H = el.clientHeight, RUN = 2400;
    const still = reduce || now || ARRIVE === "still";
    const cover = me.cover = L.DomUtil.create("div", "arrive-line", el);
    cover.innerHTML = arrivalLine(me.rows, { width: W, height: H, progress: still ? 1 : 0 });
    cover.addEventListener("pointerdown", arriveStop);
    el.querySelector(".leaflet-control-scale")?.style.setProperty("visibility", "hidden");
    const edge = cover.querySelector("rect.edge"), stops = [...cover.querySelectorAll(".stop")];
    const x = (km) => 26 + (W - 90) * km / (plan.endKm || 1); // arrivalLine's own scale, x 26 to width - 64
    const finish = (path) => {
      cancelAnimationFrame(me.raf);
      edge.setAttribute("width", W);
      for (const st of stops) st.classList.add("on");
      state.arrivePath = path;
      state.arrive = hold && path === "run" ? "hold" : "done";
    };
    map.on("movestart zoomstart", arriveStop);
    state.arrive = "run";
    if (still) return finish("still");
    let t0 = null, slow = 0, next = 0;
    const tick = () => {
      if (A !== me) return;
      const now = performance.now();
      t0 ??= now;
      const T = now - t0;
      if (T >= RUN) return finish("run");
      const km = plan.endKm * T / RUN;
      edge.setAttribute("width", (x(km) + 6).toFixed(1));
      while (next < stops.length && Number(stops[next].dataset.km) <= km) stops[next++].classList.add("on");
      const cost = performance.now() - now;
      slow = cost > 20 ? slow + 1 : 0;
      if (slow >= 2 || cost > 50) return finish("still");
      me.raf = requestAnimationFrame(tick);
    };
    me.raf = requestAnimationFrame(tick);
  }

  const api = {
    leaflet: map,
    arrive,
    arriveStop,
    /** "run", "hold", "done" or "" (no route on the map). */
    get arriving() { return document.body.dataset.arrive ?? ""; },
    clear() {
      arriveStop();
      run = 0;
      litLines.length = 0;
      litMeta.length = 0;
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
      litMeta.push({ key: `${coords[0]}|${coords[1]}`, tidal: !!tidal });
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
      arriveStop();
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
      if (marks.length) arriveStop();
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
      if (on) arriveStop();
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
      if (on) arriveStop();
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
      if (pwsids.size || link) arriveStop();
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
      lastPoints = points;
      map.invalidateSize({ pan: false }); // the Cypher drawer may have just resized the map; the ResizeObserver fires later
      const bounds = L.latLngBounds(points);
      const box = el.getBoundingClientRect(), card = caption?.getBoundingClientRect();
      const pad = box.width > 600 ? 56 : 28; // room for a town's lettering beside the start on a wide map
      // ponytail: the card's height changes per beat and is measured before the new beat's text lands, so floor it.
      // The card only costs room where it actually overlaps the map (at phone widths it can sit below it).
      const over = card && card.top < box.bottom && card.bottom > box.top;
      const choose = (below, beside) => {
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
        return { ...pick, maxZoom: 11 };
      };
      let opts = over ? choose(Math.max(box.bottom - card.top, 220), card.right - box.left) : choose(0, 0);
      // With the route on, its readout takes the bottom left of a wide map (about 380 x 210 px). Only a view that
      // would put a point there gives up room for it, so a route that runs elsewhere keeps its full size.
      if (!over && ARRIVE_ON && !stripMap()) {
        const { center, zoom } = map._getBoundsCenterZoom(bounds, opts), mid = map.project(center, zoom);
        const at = (p) => map.project(p, zoom).subtract(mid).add([box.width / 2, box.height / 2]);
        if (points.some((p) => { const q = at(p); return q.x < 380 && q.y > box.height - 210; })) opts = choose(210, 380);
      }
      if (animate) { flying = true; map.flyToBounds(bounds, { ...opts, duration: 0.8 }); }
      else map.fitBounds(bounds, opts);
    },
    intakeLatLng(id) {
      return intakeMarks.get(id)?.getLatLng() ?? null;
    },
  };
  return api;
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
  m.arriveStop();
  const ink = mapVar("ink"), sewer = mapVar("sewer"), halo = mapVar("halo") || "#fff", hollow = mapVar("hollow") || "#fff";
  for (const line of t.lines) L.polyline(line.map(ll), { interactive: false, color: sewer, weight: 5, opacity: 0.85, lineCap: "round" }).addTo(layer);
  for (const d of t.dots) L.circleMarker([d.lat, d.lon], { radius: 4, weight: 1.5, color: halo, fillColor: sewer, fillOpacity: 1 }).bindTooltip(esc(d.label)).addTo(layer);
  for (const s of t.samples) {
    L.circleMarker([s.lat, s.lon], { radius: s.state === "ask" ? 8 : 6, weight: s.state === "ask" ? 3 : 2, color: ink,
      fillColor: s.state === "found" ? ink : hollow, fillOpacity: 1 }).bindTooltip(esc(s.label)).addTo(layer);
  }
  layer.addTo(m.leaflet);
}

// ---------------------------------------------------------------- the route, in arrival order (wave 13 V7)
// docs/showpiece.md. Everything the route and the arrival line draw comes from the rows call_list_one returned;
// these three are pure, so tests/web/arrive.test.mjs runs them on the store's own rows.

/** One hour label, by the list's own rule: never an hour on a tidal row, never "at least" shortened. */
export const hourText = (r) => (r.clock === "refused" ? "tidal, no estimate"
  : `${r.clock === "warning" ? "at least " : ""}${toFixedEven(r.hours, 0)} h`);

/** The run's schedule from the rows alone, in ms from the start of the run. placed: the buyer pwsids that have a
 *  drawn sale line (null: all); it changes unplaced and nothing else. null for a list with no river rows. */
export function arrivalPlan(rows, { lead = 300, run = 2500, placed = null } = {}) {
  const on = rows.filter((r) => r.kind === "intake");
  if (!on.length) return null;
  const endKm = on.at(-1).riverKm;
  const at = (km) => lead + (endKm ? run * km / endKm : 0);
  const river = on.map((r, i) => ({ n: i + 1, pwsid: r.pwsid, intake: r.path.at(-2), km: r.riverKm, t: at(r.riverKm),
    text: hourText(r), first: !i, people: r.people ?? 0 }));
  const tags = []; // rows at one river km share a tag; rows that land close on screen are merged when drawn
  for (const r of river) {
    const last = tags.at(-1);
    if (last?.km === r.km) last.ns.push(r.n);
    else tags.push({ ns: [r.n], km: r.km, t: r.t, text: r.text, first: r.first });
  }
  const by = new Map(rows.map((r) => [r.pwsid, r])), tOf = new Map(river.map((r) => [r.pwsid, r.t]));
  const rootOf = (r) => { while (r.kind !== "intake") r = by.get(r.via); return r.pwsid; };
  const sales = rows.filter((r) => r.kind === "buyer").map((r) => {
    const root = rootOf(r), t0 = tOf.get(root) + 120 * (r.salesDeep - 1);
    return { pwsid: r.pwsid, via: r.via, root, depth: r.salesDeep, t0, t1: t0 + 420, people: r.people ?? 0 };
  });
  let systems = 0, people = 0;
  const steps = [...river.map((r) => [r.t, r.people]), ...sales.map((s) => [s.t1, s.people])]
    .sort((a, b) => a[0] - b[0]).map(([t, p]) => ({ t, systems: ++systems, people: (people += p) }));
  return { lead, run, endKm, river, tags, sales, steps,
    total: { systems, people, river: river.length, buyers: sales.length },
    unplaced: placed ? sales.filter((s) => !placed.has(s.pwsid)).length : 0,
    firstText: rows[0].clock === "refused" ? null : hourText(rows[0]),
    ms: Math.max(lead + run, ...sales.map((s) => s.t1)) + 340 };
}

/** "1 system", "77 systems" (the route's own count words). */
export const systemWord = (n) => (n === 1 ? "system" : "systems");

/** The readout's sentence. short: the arrival line's "through water sales" ending. */
export function arrivalSentence(p, short = false) {
  const f = p.firstText?.replace(/ h$/, " hours"), n = p.total.river;
  const head = f == null ? `${n} on the river, on a tidal reach with no hour estimate.`
    : f.startsWith("at least") ? `${n} on the river, the first ${f} downstream.` : `${n} on the river, first at ${f}.`;
  if (!p.total.buyers) return head;
  if (short) return `${head} ${p.total.buyers === 1 ? "One more" : `${p.total.buyers} more`} through water sales.`;
  return `${head} ${p.total.buyers === 1 ? "One more buys" : `${p.total.buyers} more buy`} water from them.`;
}

/** The arrival line as an SVG string: the river pulled straight, a disc at each river row's km with its hour above,
 *  one stroke per buyer fanned below its seller. Stops past progress (0 to 1, by km) are drawn without "on".
 *  Colours are the plate's (--map-water, --map-ink, --map-sea), written out since this runs without a page. */
export function arrivalLine(rows, { width, height, progress = 1 } = {}) {
  const p = arrivalPlan(rows);
  if (!p) return "";
  const on = rows.filter((r) => r.kind === "intake");
  const X0 = 26, X1 = width - 64, Y = 66, LEN = [0, 30, 16, 11], f = (v) => v.toFixed(1);
  const x = (km) => X0 + (X1 - X0) * (p.endKm ? km / p.endKm : 0);
  const kids = new Map();
  for (const b of rows) if (b.kind === "buyer") kids.set(b.via, [...(kids.get(b.via) ?? []), b]);
  const leaves = (id) => (kids.get(id) ?? []).reduce((n, k) => n + Math.max(1, leaves(k.pwsid)), 0);
  const fan = (id, px, py, a0, a1, out) => {
    const ks = kids.get(id) ?? [], all = ks.reduce((n, k) => n + Math.max(1, leaves(k.pwsid)), 0);
    let a = a0;
    for (const k of ks) {
      const w = (a1 - a0) * Math.max(1, leaves(k.pwsid)) / all, mid = a + w / 2;
      a += w;
      const qx = px + Math.cos(mid) * LEN[k.salesDeep], qy = py + Math.sin(mid) * LEN[k.salesDeep];
      out.push(`<line data-pwsid="${esc(k.pwsid)}" x1="${f(px)}" y1="${f(py)}" x2="${f(qx)}" y2="${f(qy)}"/><circle cx="${f(qx)}" cy="${f(qy)}" r="1.5"/>`);
      fan(k.pwsid, qx, qy, mid - Math.max(w, 0.5) / 2, mid + Math.max(w, 0.5) / 2, out);
    }
    return out;
  };
  const edge = progress * p.endKm;
  const tidalKm = Math.min(...on.filter((r) => r.clock === "refused").map((r) => Number(r.reason?.match(/km ([\d.]+)/)?.[1] ?? r.riverKm)), Infinity);
  const split = Math.min(x(Math.min(tidalKm, p.endKm)), X1);
  let last = -99, firstLabel = null;
  const seen = new Set();
  const stops = on.map((r, i) => {
    const px = x(r.riverKm), span = Math.min(2.5, 0.075 * leaves(r.pwsid) + 0.2);
    const lines = fan(r.pwsid, px, Y, Math.PI / 2 - span / 2, Math.PI / 2 + span / 2, []).join("");
    let label = ""; // left to right, skipped whole when it would crowd the last one; one per river km
    if (!seen.has(r.riverKm) && px - last >= (r.clock === "warning" ? 60 : 34)) {
      const text = r.clock === "refused" ? "tidal" : hourText(r);
      label = `<text x="${f(px)}" y="${Y - 13}" text-anchor="middle"${i ? "" : ' font-weight="700"'}>${text}</text>`;
      firstLabel ??= { px, text };
      last = px;
    }
    seen.add(r.riverKm);
    return `<g class="stop${r.riverKm <= edge ? " on" : ""}" data-km="${r.riverKm}"><g class="fan" stroke="#4da3e8" fill="#4da3e8">${lines}</g>`
      + `<circle class="disc" data-pwsid="${esc(r.pwsid)}" cx="${f(px)}" cy="${Y}" r="4.6" fill="#4da3e8" stroke="#fff" stroke-width="1.4"/>${label}</g>`;
  });
  // "0 h" at the outfall gives way to the first stop's own label when they would touch (about 6 px a character at
  // 11.5 px). The sentence wraps at its full stop when it would not fit one line at 12 px (about 5.3 px a character).
  const zero = !firstLabel || firstLabel.px - firstLabel.text.length * 3.3 > X0 + 16;
  const sentence = arrivalSentence(p, true), cut = sentence.indexOf(". ");
  const said = sentence.length * 5.3 > width - 32 && cut > 0 ? [sentence.slice(0, cut + 1), sentence.slice(cut + 2)] : [sentence];
  const up = 18 * (said.length - 1);
  return `<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" aria-hidden="true">`
    + `<clipPath id="arrive-edge"><rect class="edge" x="0" y="0" width="${f(x(edge) + 6)}" height="${height}"/></clipPath>`
    + `<g clip-path="url(#arrive-edge)" stroke-linecap="round">`
    + `<line x1="${X0}" y1="${Y}" x2="${f(split)}" y2="${Y}" stroke="#4da3e8" stroke-width="7" opacity="0.35"/>`
    + `<line x1="${X0}" y1="${Y}" x2="${f(split)}" y2="${Y}" stroke="#fff" stroke-width="2.6"/>`
    + (split < X1 ? `<line x1="${f(split)}" y1="${Y}" x2="${X1}" y2="${Y}" stroke="#e9f1f7" stroke-width="2.4" stroke-dasharray="2 5"/>` : "")
    + `</g><rect x="${X0 - 5}" y="${Y - 5}" width="10" height="10" transform="rotate(45 ${X0} ${Y})" fill="#e9f1f7" stroke="#131c24" stroke-width="1.5"/>`
    + (zero ? `<text x="${X0 - 6}" y="${Y - 13}">0 h</text>` : "") + stops.join("")
    + `<text class="n" x="16" y="${height - 34 - up}">${p.total.systems} ${systemWord(p.total.systems)}, ${p.total.people.toLocaleString("en-US")} people served</text>`
    + said.map((line, k) => `<text class="s" x="16" y="${height - 16 - up + 18 * k}">${esc(line)}</text>`).join("") + "</svg>";
}

// The route's styles, once (SHOWPIECE.md's colour table; the tag sides are the town names' own).
const SIDES = { e: "var(--off), -50%", w: "calc(-100% - var(--off)), -50%", s: "-50%, var(--off)", n: "-50%, calc(-100% - var(--off))",
  ne: "var(--d), calc(-100% - var(--d))", nw: "calc(-100% - var(--d)), calc(-100% - var(--d))", se: "var(--d), var(--d)", sw: "calc(-100% - var(--d)), var(--d)" };
function arriveStyle() {
  if (document.querySelector("style[data-arrive]")) return;
  const st = document.head.appendChild(document.createElement("style"));
  st.dataset.arrive = "";
  st.textContent = `
.arrive-tag { position: absolute; white-space: nowrap; font: 600 12.5px/1 Archivo, system-ui, sans-serif; color: #fff; --off: 8px; --d: calc(var(--off) * 0.7);
  background: rgba(19, 28, 36, 0.94); border: 1px solid rgba(233, 241, 247, 0.42); border-radius: 2px; padding: 4px 7px 4px 6px;
  font-variant-numeric: tabular-nums; letter-spacing: 0.01em; }
.arrive-tag b { font-weight: 700; margin-right: 6px; padding-right: 6px; border-right: 1px solid rgba(233, 241, 247, 0.42); }
.arrive-tag.first { background: var(--map-ink); color: var(--map-sea); border-color: var(--map-ink); }
.arrive-tag.first b { border-right-color: rgba(19, 28, 36, 0.35); }
.arrive-tag.tidal { color: #c9d5de; }
${Object.entries(SIDES).map(([k, v]) => `.arrive-tag[data-side="${k}"] { transform: translate(${v}); }`).join("\n")}
.leaflet-bottom.leaflet-left .arrive-read { margin: 0 0 22px 24px; max-width: 330px; color: #fff; }
.arrive-read .n { font: 500 27px/1.12 var(--serif); font-variant-numeric: tabular-nums lining-nums; letter-spacing: -0.005em; margin: 0 0 7px; }
.arrive-read .r { font: 400 13px/1.4 Archivo, system-ui, sans-serif; margin: 0 0 6px; opacity: 0.86; font-variant-numeric: tabular-nums; }
.arrive-read .s { font: 400 13px/1.4 Archivo, system-ui, sans-serif; margin: 0 0 4px; }
.arrive-read .q { font: 400 12px/1.4 Archivo, system-ui, sans-serif; margin: 0 0 10px; opacity: 0.86; }
.arrive-read button { position: relative; font: 600 12.5px/1 Archivo, system-ui, sans-serif; color: #fff; background: none; cursor: pointer;
  border: 1px solid rgba(233, 241, 247, 0.55); border-radius: 2px; padding: 6px 10px; margin-top: 6px; }
.arrive-read button::after { content: ""; position: absolute; inset: -9px -4px; } /* a 44 px hit area */
body[data-arrive="run"] .flow-arrow, body[data-arrive="hold"] .flow-arrow { opacity: 0; } /* the head shows the way */
.arrive-line { position: absolute; inset: 0; z-index: 700; background: rgba(19, 28, 36, 0.95); cursor: pointer; }
.arrive-line svg { display: block; font: 11.5px Archivo, system-ui, sans-serif; fill: #fff; }
.arrive-line .n { font: 500 17px var(--serif); }
.arrive-line .s { font-size: 12px; }
.arrive-line .stop:not(.on) { visibility: hidden; }
.arrive-read button:focus-visible { outline: 2px solid #fff; outline-offset: 2px; }
`;
}
