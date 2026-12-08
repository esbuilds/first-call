// Find a starting point (wave 13, cold judge 7 B6). Loaded on the first focus of the Find box, with data/towns.json (each
// permit's town from EPA's ICIS facility records, tools/towns.py). Every word typed must match the outfall's name, its id or
// its town; a word of 4 or more letters may be one edit off (a letter missing, extra, wrong or two swapped). Wastewater plants
// come first, then exact matches before one-off ones, then majors, then by name. The outfalls are outfall_picker's rows, so
// every result opens a start from the graph.

const WASTEWATER = /\b(WWTP|WWTF|WRF|WRRF|WPCP|POTW|WASTEWATER|WATER RECLAMATION|WATER RESOURCE RECOVERY|SEWER)\b/i;
const words = (s) => s.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);

/** True when a and b are at most one edit apart (insert, delete, substitute, or swap two neighbours). */
export function oneOff(a, b) {
  if (a === b) return true;
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0;
  while (i < a.length && a[i] === b[i]) i++;
  if (a.length === b.length) {
    return a.slice(i + 1) === b.slice(i + 1) || (a[i] === b[i + 1] && a[i + 1] === b[i] && a.slice(i + 2) === b.slice(i + 2));
  }
  return a.length > b.length ? a.slice(i + 1) === b.slice(i) : a.slice(i) === b.slice(i + 1);
}

/** Up to limit outfalls for the typed text, each with its town: [{ ...outfall, town }]. towns: { npdes_id: town }. */
export function findOutfalls(text, outfalls, towns = {}, limit = 40) {
  const q = words(text);
  if (!q.length) return [];
  const hits = [];
  for (const o of outfalls) {
    const town = towns[o.npdes_id] ?? "";
    const hay = `${o.name} ${o.id} ${town}`.toLowerCase();
    const ws = words(hay);
    let typo = false;
    const all = q.every((t) => {
      if (hay.includes(t)) return true;
      if (t.length >= 4 && ws.some((w) => oneOff(t, w) || (w.length > t.length && oneOff(t, w.slice(0, t.length + 1))))) return (typo = true);
      return false;
    });
    if (all) hits.push({ o: { ...o, town }, ww: WASTEWATER.test(o.name), typo });
  }
  hits.sort((a, b) => b.ww - a.ww || a.typo - b.typo || b.o.major - a.o.major || a.o.name.localeCompare(b.o.name) || a.o.id.localeCompare(b.o.id));
  return hits.slice(0, limit).map((h) => h.o);
}
