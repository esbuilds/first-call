// Snap a dropped pin to the nearest river reach in rivers.geojson.
// Distances use a local flat-earth projection at the pin's latitude, which is accurate to well
// under 1% over the 2 km search radius.
export const NO_STREAM = "No stream within 2 km of this point";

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
 * The reach nearest to (lat, lon): {segId, comid, index} where index is the reach's position in
 * the segment's comids, or {error: NO_STREAM} when nothing lies within maxKm. Never throws.
 */
export function snapPin(lat, lon, segIndex, maxKm = 2) {
  if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) >= 90) return { error: NO_STREAM };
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
  return { segId: best.segId, comid: best.comid, index: best.index };
}
