// The overflow watch (wave 5 D, P1): DEQ's public overflow reports upstream of one water system's sources,
// its own intake or a seller's. This module holds the routing and the statement call; watch.html draws them.
import { snapPin, buildSegIndex, pinParam } from "./snap.js";
import { pinOffset, riverSegments, toFixedEven, MISSING_KM_WARN } from "./calllist.js";
import { openDb } from "./db.js";

// The fields asked of DEQ's feed, here and in tools/watch_snapshot.py (kept equal by tests/web/watch_page.test.mjs).
// The feed also holds the names of the people who submitted and reported each record: never ask for them.
export const LAYER = "https://services2.arcgis.com/kCu40SDxsCGcuUWO/arcgis/rest/services/survey123_1766d0b5d5294b05a27751560c1f1f97_results/FeatureServer/0/query";
export const OUT_FIELDS = ["incident_number", "program", "county", "municipality", "waterbody", "volume", "volume_waterbody",
  "start_date", "report_date", "CreationDate", "latitude", "longitude"];
export const DAYS = 90;
// Records that started before DEQ loaded the layer in bulk (Nov 1, 2026, 22:06 UTC) carry that load's time as
// their CreationDate, so only later reports say when a record became public.
export const BULK_LOAD = Date.parse("2026-11-01T22:06:00Z");

// A report is routed only when DEQ's own stream index puts it in the Cape Fear basin. DWR's index numbers
// for this basin start 16- (Haw River), 17- (Deep River) or 18- (Cape Fear River): 15A NCAC 02B .0311, the
// Cape Fear River Basin schedule of classifications, and DEQ's Cape Fear classification list (Dec 9, 2013).
// ponytail: a prefix check, not a full index parse; enough to keep a Neuse (27-) or Yadkin (12-) report
// from snapping across a divide onto a Cape Fear reach.
export const CAPE_FEAR_INDEX = /^1[678]-/;
// ponytail: no snap.js divide warning here. DEQ's index already sends both of the feed's cross-divide reports
// (202601763, 202601702) to "other basin", and divide.json marks none of the 9 routed reports (2026-11-28 copy).
// Load it and add divideWarning() to a row if a routed report ever lands in a marked cell.

/** DEQ's stream index from a waterbody field such as "Ellerbe Creek - 27-5-(0.3)", or null. */
export function streamIndex(waterbody) {
  const m = /\s-\s*(\d[\dA-Za-z().,-]*)\s*$/.exec(waterbody ?? "");
  return m ? m[1] : null;
}

/** {status: "routed", snap} | {status: "no index"} | {status: "other basin", index} | {status: "no reach"} */
export function routeReport(report, segIndex) {
  const index = streamIndex(report.waterbody);
  if (!index) return { status: "no index" };
  if (!CAPE_FEAR_INDEX.test(index)) return { status: "other basin", index };
  const snap = snapPin(report.latitude, report.longitude, segIndex);
  return snap.error ? { status: "no reach" } : { status: "routed", snap };
}

/** watch_starts' $starts for routed reports: each {n, seg, km, hours, missing_km}, as call_list_one_seg reads a pin. */
export function watchStartsParam(routed, rivers) {
  return routed.map(({ report, snap }) => {
    const { km, hours, missing_km } = pinOffset(rivers.get(snap.segId), snap.comid);
    return { n: report.incident_number, seg: snap.segId, km, hours, missing_km };
  });
}

/** watch_starts rows for one system: the routed reports upstream of its sources, nearest first. */
export async function watchStarts(db, pwsid, starts, includeEmergency = false) {
  if (!starts.length) return [];
  return (await db.query(db.queries.watch_starts, { pwsid, starts, include_emergency: includeEmergency })).rows;
}

/** One keyless query, the same as tools/watch_snapshot.py's. */
export function queryUrl(now = new Date()) {
  const since = new Date(now.getTime() - DAYS * 864e5).toISOString().slice(0, 10);
  const q = new URLSearchParams({ where: `start_date >= DATE '${since}'`, outFields: OUT_FIELDS.join(","),
    returnGeometry: "false", orderByFields: "start_date DESC", f: "json" });
  return `${LAYER}?${q}`;
}

/** Hours for a row, by call_list's clock rules (calllist.js clock()). */
export function hoursText(r) {
  if (r.tidal) return "no estimate, tidal";
  if (r.pool || r.missing_km > MISSING_KM_WARN) return `at least ${toFixedEven(r.hours, 0)} h`;
  return `${toFixedEven(r.hours, 0)} h`;
}

/** [fewest, most] hours from start to DEQ's record, over routed reports that started after the bulk load. */
export function recordLag(routed) {
  const h = routed.map(({ report: a }) => a).filter((a) => a.start_date > BULK_LOAD && a.CreationDate)
    .map((a) => (a.CreationDate - a.start_date) / 36e5);
  return h.length ? [Math.min(...h), Math.max(...h), h.length] : null;
}

// ---- The page (web/watch.html). Nothing below runs in Node.
if (typeof document !== "undefined") {
  const $ = (id) => document.getElementById(id);
  const el = (tag, text, attrs = {}) => Object.assign(document.createElement(tag), attrs, text == null ? {} : { textContent: text });
  const ET = { timeZone: "America/New_York" };
  const day = (ms) => new Date(ms).toLocaleDateString("en-US", { ...ET, month: "short", day: "numeric", year: "numeric" });
  const when = (ms) => ms ? new Date(ms).toLocaleString("en-US", { ...ET, month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "not given";
  const int = (n) => (n == null ? "not given" : Math.round(n).toLocaleString("en-US"));
  const json = (p) => fetch(p).then((r) => { if (!r.ok) throw new Error(`${p}: ${r.status}`); return r.json(); });

  const [db, geo, utilities, snapshot] = await Promise.all([openDb(), json("data/rivers.geojson"), json("data/utilities.json"), json("data/reports.json")]);
  const rivers = riverSegments(geo), segIndex = buildSegIndex(geo);
  const byPwsid = new Map(utilities.map((u) => [u.pwsid, u]));
  for (const u of utilities) $("systems").append(el("option", null, { value: `${u.name} (${u.pwsid})` }));

  let copy = { reports: snapshot.reports, read: Date.parse(snapshot.read), live: false };
  let routes, routed, starts;
  const reroute = () => {
    routes = copy.reports.map((report) => ({ report, ...routeReport(report, segIndex) }));
    routed = routes.filter((r) => r.status === "routed");
    starts = watchStartsParam(routed, rivers);
  };

  function drawCopy() {
    const n = (s) => routes.filter((r) => r.status === s).length;
    $("asof").textContent = `${copy.live ? "Read from DEQ's feed" : "A copy of DEQ's feed read"} ${when(copy.read)} ET: ` +
      `${copy.reports.length} reports started in the ${DAYS} days before it. ${routed.length} are routed to a Cape Fear reach; ` +
      `${n("other basin")} not routed, because DEQ indexes the stream to another basin; ${n("no index")} with no stream index; ` +
      `${n("no reach")} with a Cape Fear index but no reach within 2 km.`;
    $("refresh").textContent = `Refresh from DEQ (showing the copy read ${day(copy.read)})`;
    const lag = recordLag(routed);
    $("lag").hidden = !lag;
    if (lag) $("lag").textContent = `In this copy, the ${lag[2]} routed reports that started after DEQ's Nov 1 bulk load entered ` +
      `DEQ's public record ${toFixedEven(lag[0], 0)} to ${toFixedEven(lag[1], 0)} hours after they started.`;
    const list = $("unrouted");
    list.replaceChildren(...routes.filter((r) => r.status !== "routed").map(({ report: a, status, index }) =>
      el("li", `${a.incident_number}, started ${day(a.start_date)}, ${a.waterbody ?? "no stream named"}: not routed, ` +
        (status === "other basin" ? `DEQ indexes this stream to another basin (${index})` :
          status === "no index" ? "DEQ's record gives no stream index" : "no reach within 2 km of the report's point"))));
  }

  async function drawCard() {
    const pwsid = new URLSearchParams(location.search).get("watch");
    const u = pwsid && byPwsid.get(pwsid);
    $("card").hidden = !u;
    if (!u) return;
    $("q").value = `${u.name} (${u.pwsid})`;
    $("name").textContent = `DEQ's records reported upstream of ${u.name}`;
    $("sub").textContent = `${u.pwsid}. ${int(u.population)} people served (SDWIS). Its own intake, or a seller's up to three permanent sales away.`;
    const rows = await watchStarts(db, u.pwsid, starts);
    const reports = new Map(routed.map((r) => [r.report.incident_number, r.report]));
    $("none").hidden = rows.length > 0;
    $("table").hidden = rows.length === 0;
    $("rows").replaceChildren(...rows.map((r) => {
      const a = reports.get(r.report);
      const tr = el("tr", null, { className: "row" });
      tr.dataset.report = r.report;
      const link = el("a", "Call list from here", { href: `./?start=${pinParam(a.latitude, a.longitude)}` });
      const cells = [r.report, when(a.start_date), a.start_date < BULK_LOAD ? "in DEQ's Nov 1 bulk load" : when(a.CreationDate),
        `${a.waterbody ?? "no stream named"}, ${a.county ?? ""}`, `${int(a.volume)} gal (${int(a.volume_waterbody)} to water)`,
        `${toFixedEven(r.river_km, 1)} km above ${r.via_pwsid === u.pwsid ? "its own intake" : `${r.via}'s intake`}`, hoursText(r)];
      const heads = [...document.querySelectorAll("#table th")].map((th) => th.textContent);
      tr.append(...cells.map((c) => el("td", c)), el("td").appendChild(link).parentNode);
      [...tr.children].forEach((td, i) => { if (heads[i]) td.dataset.label = heads[i]; });
      return tr;
    }));
  }

  $("q").addEventListener("change", () => {
    const m = /\((NC\d+)\)$/.exec($("q").value);
    if (!m) return;
    history.replaceState(null, "", `?watch=${m[1]}`);
    drawCard();
  });
  $("refresh").addEventListener("click", async () => {
    const b = $("refresh");
    b.disabled = true;
    try {
      const body = await json(queryUrl());
      if (!body.features) throw new Error("no features");
      copy = { reports: body.features.map((f) => Object.fromEntries(OUT_FIELDS.map((k) => [k, f.attributes[k] ?? null]))), read: Date.now(), live: true };
      $("refresh-note").textContent = "";
    } catch {
      $("refresh-note").textContent = `DEQ's feed did not answer. Still showing the copy read ${day(copy.read)}.`;
    }
    reroute(); drawCopy(); await drawCard();
    b.disabled = false;
  });

  reroute(); drawCopy(); await drawCard();
  document.body.dataset.ready = "1";
}
