// Snap a dropped pin to the nearest river reach in rivers.geojson.
// Distances use a local flat-earth projection at the pin's latitude, which is accurate to well
// under 1% over the 2 km search radius.
export const NO_STREAM = "No stream within 2 km of this point";
// A ?start=pin: link whose numbers do not parse (parseStart gives NaN). A real point with no stream gets NO_STREAM.
export const BAD_PIN = "This pin link has no readable latitude and longitude";
// A ?start=box: link that isn't four numbers south,west,north,east with south below north and west below east.
export const BAD_BOX = "This box link has no readable south, west, north and east";

// Near the basin divide: web/data/divide.json (tools/divide_cells.py) marks the grid cells where a mapped stream that is
// not in the store's river network is closer than any reach that is. Fetched the first time a hand pin is shown, never on a cold load.
// It catches NC DEQ report 202601763 (Durham, indexed to Ellerbe Creek, Neuse) but not 202601702 (Kernersville,
// indexed to the Yadkin): there Reedy Fork really is the nearest mapped reach, 118 m away.
let divideP = null;
export const loadDivide = () =>
  (divideP ??= fetch(new URL("./data/divide.json", import.meta.url)).then((r) => r.json()).catch(() => (divideP = null)));
export function outsideCloser(lat, lon, divide) {
  const i = Math.floor(lon / divide.cell), row = divide.rows[Math.floor(lat / divide.cell)] ?? [];
  for (let k = 0; k < row.length; k += 2) if (i >= row[k] && i < row[k] + row[k + 1]) return true;
  return false;
}
// "Not in this river network" is all a marked cell knows: no basin code is on hand, so a Cape Fear creek the store
// leaves out would count too.
export const divideWarning = (name) =>
  `A closer stream is not in this river network (it may drain to another basin). This list follows ${name ?? "the unnamed stream it took"}.`;

// ?start=pin:<lat>,<lon>, up to 5 decimals. The page writes the clicked point rounded to 5 decimals,
// so a copied address snaps to the same reach the drop did.
const PIN_PARAM = /^pin:(-?\d+(?:\.\d{1,5})?),(-?\d+(?:\.\d{1,5})?)$/;
export const pinParam = (lat, lon) => `pin:${lat.toFixed(5)},${lon.toFixed(5)}`;
export const roundPin = (lat, lon) => ({ lat: Number(lat.toFixed(5)), lon: Number(lon.toFixed(5)) });
// ?start=box:<south>,<west>,<north>,<east>: storm mode over the major outfalls in that box.
const NUM = "(-?\\d+(?:\\.\\d+)?)";
const BOX_PARAM = new RegExp(`^box:${NUM},${NUM},${NUM},${NUM}$`);

/**
 * Where a ?start= value leads: {kind: "default"} when absent, {kind: "outfall", id} for a known outfall
 * id, {kind: "pin", lat, lon} for anything written pin:... (NaN when the numbers do not parse, so
 * snapPin refuses it with the click's message), {kind: "box", box: [[s, w], [n, e]]} for a storm box,
 * else {kind: "unknown"}.
 */
export function parseStart(value, hasOutfall) {
  if (!value) return { kind: "default" };
  if (hasOutfall(value)) return { kind: "outfall", id: value };
  const m = PIN_PARAM.exec(value);
  if (m) return { kind: "pin", lat: Number(m[1]), lon: Number(m[2]) };
  if (value.startsWith("pin:")) return { kind: "pin", lat: NaN, lon: NaN };
  const b = BOX_PARAM.exec(value);
  if (b) {
    const [s, w, n, e] = b.slice(1).map(Number);
    if (s < n && w < e) return { kind: "box", box: [[s, w], [n, e]] };
  }
  if (value.startsWith("box:")) return { kind: "badbox" };
  return { kind: "unknown" };
}

const KM_PER_DEG = 111.195; // mean Earth radius 6371 km
const CELL = 0.05; // grid cell, degrees (about 5 km)

const cellKey = (i, j) => `${i},${j}`;

/** A grid of every line piece in rivers.geojson, keyed by CELL-degree cells. */
export function buildSegIndex(rivers) {
  const cells = new Map();
  for (const f of rivers.features) {
    const { id, comids } = f.properties;
    f.geometry.coordinates.forEach((line, index) => {
      for (let k = 0; k + 1 < line.length; k++) {
        const [ax, ay] = line[k];
        const [bx, by] = line[k + 1];
        const piece = { segId: id, comid: comids[index], index, ax, ay, bx, by };
        for (let i = Math.floor(Math.min(ax, bx) / CELL); i <= Math.floor(Math.max(ax, bx) / CELL); i++) {
          for (let j = Math.floor(Math.min(ay, by) / CELL); j <= Math.floor(Math.max(ay, by) / CELL); j++) {
            const key = cellKey(i, j);
            if (!cells.has(key)) cells.set(key, []);
            cells.get(key).push(piece);
          }
        }
      }
    });
  }
  return { cells };
}

function distKm(lat, lon, p) {
  const kx = KM_PER_DEG * Math.cos((lat * Math.PI) / 180);
  const ax = (p.ax - lon) * kx, ay = (p.ay - lat) * KM_PER_DEG;
  const bx = (p.bx - lon) * kx, by = (p.by - lat) * KM_PER_DEG;
  const dx = bx - ax, dy = by - ay;
  const len2 = dx * dx + dy * dy;
  const t = len2 ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / len2)) : 0;
  return Math.hypot(ax + t * dx, ay + t * dy);
}

/**
 * The reach nearest to (lat, lon): {segId, comid, index, m} where index is the reach's position in
 * the segment's comids and m the metres from the point to it, or {error: NO_STREAM} when nothing lies
 * within maxKm. Never throws. Nearest only: a point near a basin divide can take the other side's
 * stream, so the page names the stream and its distance.
 */
export function snapPin(lat, lon, segIndex, maxKm = 2) {
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return { error: BAD_PIN };
  if (Math.abs(lat) >= 90) return { error: NO_STREAM };
  const dLat = maxKm / KM_PER_DEG;
  const dLon = maxKm / (KM_PER_DEG * Math.cos((lat * Math.PI) / 180));
  let best = null, bestKm = Infinity;
  for (let i = Math.floor((lon - dLon) / CELL); i <= Math.floor((lon + dLon) / CELL); i++) {
    for (let j = Math.floor((lat - dLat) / CELL); j <= Math.floor((lat + dLat) / CELL); j++) {
      for (const p of segIndex.cells.get(cellKey(i, j)) ?? []) {
        const d = distKm(lat, lon, p);
        if (d < bestKm) [best, bestKm] = [p, d];
      }
    }
  }
  if (!best || bestKm > maxKm) return { error: NO_STREAM };
  return { segId: best.segId, comid: best.comid, index: best.index, m: Math.round(bestKm * 1000) };
}
