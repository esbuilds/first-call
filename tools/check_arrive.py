"""The route (wave 13 V7, docs/showpiece.md) in headless Chrome: what's on the plate is the list's own rows.

    /usr/bin/python3 tools/check_arrive.py [--port 9465]

Serves web/ on 127.0.0.1 itself (every other host aborted), as tools/check_layout.py does. Until app.js's hook is
on by default the route needs ?arrive=1 (or hold, or still); every URL here carries one.

- 1440, Asheboro held (?arrive=hold): every tag's hour is its first row's Hours cell, the tag numbers cover the river
  rows once, rows 7 to 9 share one tag, no two tags overlap and no tag sits on a town name (and at 1024); the
  readout's numbers are the headline's, its row count the Cypher bar's, "11 of the 67" have no map point; on the run
  canvas each intake disc is --map-water, five buyers' discs are drawn, five points off the route are the veil; the
  base canvas is still the overlay pane's, and the run canvas is not in it.
- 1440, Asheboro played: run to done under 4.2 s, no long task over 50 ms, 29 requests (wave 14 adds first-rows.json); the headline said 77 when the
  run began; every 200 ms the list keeps its 77 rows, #caption, #map and #sheet keep their boxes and the map its
  layer count; Replay runs it again; a wheel zoom during the run ends it and leaves no tag.
- A resize that puts the route's ends off the plate, after the run and mid-run: refitted, shown finished, every row
  tagged, readout and Replay kept, the outfall in view.
- Reduced motion: done at once, tags and readout, no Replay, nothing on the run canvas.
- 390 (a map strip under 300 px tall): the arrival line's 10 discs and 67 strokes, no tags, no hour labels overlapping, nothing past the window, no box
  moving while it plays; with the CPU 6x slower it is done within 4.5 s; ?arrive=still ends on the still path whole.
- Outfall 002 held at 1440: the tags and readout are that list's (14, 452,109, "3 of the 9", rows 2 to 4 on one tag).
"""
import argparse
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from check_layout import START_IN_VIEW, launch  # noqa: E402
from check_overflow import SCAN  # noqa: E402
from showpiece_capture import GRAB_MAP, serve  # noqa: E402

ASH, CHEM = "NC0026123001", "NC0003573002"
failures = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


# The run, logged by the page itself: when it starts and ends, long tasks that start while it runs (the load's own
# long task is reported late, after the run has begun), and a layout sample every
# 200 ms (list rows, the boxes of #caption, #map and #sheet, the map's layer count).
LOG = GRAB_MAP + """;(() => {
  const log = globalThis.__arriveLog = { samples: [], long: [], caption: null, t0: null, t1: null };
  const sample = () => { const box = (s) => { const r = document.querySelector(s)?.getBoundingClientRect(); return r ? [r.x, r.y, r.width, r.height].map((v) => Math.round(v)).join(',') : ''; };
    return { rows: document.querySelectorAll('#sheet [data-pwsid]').length, boxes: ['#caption', '#map', '#sheet'].map(box).join(' '),
      layers: globalThis.__lmap ? Object.keys(globalThis.__lmap._layers).length : -1 }; };
  try { new PerformanceObserver((l) => { for (const e of l.getEntries()) if (log.t0 != null && e.startTime >= log.t0 && (log.t1 == null || e.startTime < log.t1)) log.long.push(Math.round(e.duration)); }).observe({ type: 'longtask' }); } catch (e) {}
  let timer = null;
  new MutationObserver(() => {
    const s = document.body?.dataset.arrive;
    if (s === 'run' && log.t0 == null) { log.t0 = performance.now(); log.caption = document.getElementById('caption')?.innerText ?? '';
      log.samples.push(sample()); timer = setInterval(() => log.samples.push(sample()), 200); }
    if (s !== 'run' && log.t0 != null && log.t1 == null) { log.t1 = performance.now(); clearInterval(timer); log.samples.push(sample()); log.end = s; }
  }).observe(document, { subtree: true, attributes: true, attributeFilter: ['data-arrive'] });
})()"""

# The list's rows, their Hours cells with the kind tag taken off ("tidal" rows read "tidal, no estimate", the key's words).
LIST = """() => [...document.querySelectorAll('#sheet > li.sys[data-pwsid]')].map((li) => {
  const cell = li.querySelector(':scope > .rowline > span[class^="clock-"]').cloneNode(true), k = cell.querySelector('.ktag');
  const kind = k?.textContent.trim(); k?.remove();
  const text = cell.textContent.replace(/\\s+/g, ' ').trim().replace(/,$/, '');
  return { rank: Number(li.querySelector('.rank').textContent), pwsid: li.dataset.pwsid, hours: kind === 'tidal' ? 'tidal, no estimate' : text };
})"""
TAGS = """() => [...document.querySelectorAll('.arrive-tag')].map((t) => { const r = t.getBoundingClientRect();
  return { ns: t.dataset.ns, n: t.querySelector('b').textContent, text: t.textContent.slice(t.querySelector('b').textContent.length),
    x: Number(t.dataset.x), y: Number(t.dataset.y), shown: getComputedStyle(t).visibility !== 'hidden' && t.style.opacity === '1',
    r: [r.left, r.top, r.right, r.bottom] }; })"""
TOWNS = """() => [...document.querySelectorAll('#map .place')].filter((s) => getComputedStyle(s).visibility !== 'hidden')
  .map((s) => { const r = s.getBoundingClientRect(); return [s.textContent, [r.left, r.top, r.right, r.bottom]]; })"""
PIXELS = """(pts) => { const c = document.querySelector('.arrive-run'), b = c.getBoundingClientRect(), m = document.getElementById('map').getBoundingClientRect();
  const g = c.getContext('2d'), sx = c.width / b.width;
  return pts.map(([x, y]) => [...g.getImageData(Math.round((x + m.left - b.left) * sx), Math.round((y + m.top - b.top) * sx), 1, 1).data]); }"""
HEX = """(v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim()"""
STRIP_LABELS = """() => [...document.querySelectorAll('.arrive-line .stop text')].map((t) => { const r = t.getBoundingClientRect(); return [t.textContent, [r.left, r.top, r.right, r.bottom]]; })"""


def meet(a, b):
    return a[0] < b[2] - 0.5 and b[0] < a[2] - 0.5 and a[1] < b[3] - 0.5 and b[1] < a[3] - 0.5


def overlaps(boxes):
    return [(a[0], b[0]) for i, a in enumerate(boxes) for b in boxes[i + 1:] if meet(a[1], b[1])]


def near(px, rgb, tol=40):
    return all(abs(px[i] - rgb[i]) <= tol for i in range(3)) and px[3] > 200


def rgb(hexv):
    h = hexv.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def numbers(text):
    return re.findall(r"\d[\d,]*", text)


def held(page, url, what, n_river, totals, quiet):
    """A held route: tags against the list, the readout against the headline, the plate's pixels."""
    page.goto(url)
    page.wait_for_function("document.body.dataset.arrive === 'hold'", timeout=90000)
    page.wait_for_timeout(300)
    rows, tags = page.evaluate(LIST), page.evaluate(TAGS)
    by_rank = {r["rank"]: r for r in rows}
    check(len(rows) == n_river, f"{what}: {len(rows)} river rows in the list")
    ns = [int(n) for t in tags for n in t["ns"].split()]
    check(sorted(ns) == list(range(1, n_river + 1)), f"{what}: tag numbers cover rows 1 to {n_river} once ({ns})")
    bad = [(t["ns"], t["text"], by_rank[int(t["ns"].split()[0])]["hours"]) for t in tags if t["text"] != by_rank[int(t["ns"].split()[0])]["hours"]]
    check(not bad, f"{what}: every tag's hour is its first row's Hours cell{'' if not bad else f' ({bad})'}")
    check(all(t["shown"] for t in tags), f"{what}: every tag shown at the hold")
    # The run was projected once; the map must not have moved under it since (each tag's marker sits where its
    # disc was drawn, and the buyers' discs below are found by the map's current projection).
    drift = page.evaluate("""() => { const m = document.getElementById('map').getBoundingClientRect();
      return [...document.querySelectorAll('.arrive-tag')].map((t) => { const r = t.parentElement.getBoundingClientRect();
        return Math.hypot(r.left - m.left - Number(t.dataset.x), r.top - m.top - Number(t.dataset.y)); }); }""")
    check(max(drift) < 1.5, f"{what}: the map has not moved under the run (tag anchors within {max(drift):.1f} px of their discs)")
    check(tags and tags[0]["n"] == "First call", f"{what}: row 1's tag reads First call")
    check(not overlaps([(t["ns"], t["r"]) for t in tags]), f"{what}: no two tags overlap")
    hit = [(t["ns"], name) for t in tags for name, r in page.evaluate(TOWNS) if meet(t["r"], r)]
    check(not hit, f"{what}: no tag sits on a town name{'' if not hit else f' ({hit})'}")
    read = page.inner_text(".arrive-read .n").replace("\n", " ")
    caption = page.inner_text("#caption")
    check(read == f"{totals[0]} systems {totals[1]} people served", f"{what}: readout reads {read!r}")
    check(page.get_attribute(".arrive-read .n", "aria-hidden") is None, f"{what}: the total is not aria-hidden (screen readers have it from the start)")
    running = page.inner_text(".arrive-read .r")
    check(running == f"The water reaches all {totals[0]}.", f"{what}: running line at the hold reads its final form ({running!r})")
    check(totals[0] in numbers(caption) and totals[1] in numbers(caption), f"{what}: the headline says {totals[0]} and {totals[1]} too")
    qms = page.inner_text("#qms")
    check(page.evaluate("document.body.dataset.arriveRows") == qms.split()[0] == totals[0], f"{what}: data-arrive-rows equals the Cypher bar's {qms!r}")
    q = page.inner_text(".arrive-read .q") if page.query_selector(".arrive-read .q") else ""
    check(q.startswith(quiet), f"{what}: quiet line {q!r}")
    water, sea = rgb(page.evaluate(HEX, "--map-water")), rgb(page.evaluate(HEX, "--map-sea"))
    discs = page.evaluate(PIXELS, [[t["x"], t["y"]] for t in tags])
    check(all(near(p, water) for p in discs), f"{what}: each intake disc on the run canvas is --map-water ({discs[:3]}...)")
    return rows, tags


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=9465)
    a = ap.parse_args()
    base = f"http://127.0.0.1:{a.port}/"
    local = re.compile(rf"^http://127\.0\.0\.1:{a.port}/")
    import json
    from playwright.sync_api import sync_playwright
    places = {u["pwsid"]: (u["lat"], u["lon"]) for u in json.load(open(os.path.join(os.path.dirname(HERE), "web", "data", "utilities.json"))) if u.get("lat") is not None}
    srv = serve(a.port)
    try:
        with sync_playwright() as p:
            browser = launch(p)

            def page_at(w, h, **kw):
                ctx = browser.new_context(viewport={"width": w, "height": h}, **kw)
                ctx.route(re.compile(r".*"), lambda r: r.continue_() if local.match(r.request.url) else r.abort())
                pg = ctx.new_page()
                pg.add_init_script(LOG)
                return pg

            # 1440, Asheboro held.
            page = page_at(1440, 900)
            held(page, f"{base}?start={ASH}&arrive=hold", "1440 Asheboro", 10, ("77", "1,322,885"), "11 of the 67")
            tags = page.evaluate(TAGS)
            check(sum(t["ns"] == "7 8 9" for t in tags) == 1, "1440 Asheboro: exactly one tag for rows 7 to 9")
            buyers = page.evaluate("[...document.querySelectorAll('#sheet .buyers [data-pwsid]')].map((b) => b.dataset.pwsid)")
            ends = [page.evaluate("([a, b]) => { const p = window.__firstCall.pointOf(a, b); return [p.x, p.y]; }", list(places[b])) for b in buyers if b in places][:5]
            water, sea = rgb(page.evaluate(HEX, "--map-water")), rgb(page.evaluate(HEX, "--map-sea"))
            px = page.evaluate(PIXELS, ends)
            check(len(ends) == 5 and all(near(q, water) for q in px), f"1440 Asheboro: five buyers' discs drawn on the run canvas ({px})")
            w = page.evaluate("document.getElementById('map').clientWidth")
            off = [[w - 60, y] for y in (170, 210, 250, 290, 330)]  # the plate's north east, away from this route
            px = page.evaluate(PIXELS, off)
            check(all(abs(q[0] - sea[0]) <= 3 and abs(q[1] - sea[1]) <= 3 and abs(q[2] - sea[2]) <= 3 and 130 <= q[3] <= 155 for q in px), f"1440 Asheboro: five points off the route are the veil ({px})")
            check(page.evaluate("(() => { const c = document.querySelector('.leaflet-overlay-pane canvas'); return !!c && !c.classList.contains('arrive-run') && !document.querySelector('.leaflet-overlay-pane .arrive-run'); })()"),
                  "1440 Asheboro: the base canvas is the overlay pane's, the run canvas is not in it")
            page.context.close()
            # 1024: a narrow map column (504 px) but a tall one, so the route keeps its tags.
            page = page_at(1024, 800)
            page.goto(f"{base}?start={ASH}&arrive=hold")
            page.wait_for_function("document.body.dataset.arrive === 'hold'", timeout=90000)
            tags = page.evaluate(TAGS)
            hit = [(t["ns"], name) for t in tags for name, r in page.evaluate(TOWNS) if meet(t["r"], r)]
            ns = sorted(int(n) for t in tags for n in t["ns"].split())  # rows within 14 px share a tag, so the count varies
            check(ns == list(range(1, 11)) and all(t["shown"] for t in tags) and not hit and not overlaps([(t["ns"], t["r"]) for t in tags]),
                  f"1024 Asheboro: {len(tags)} tags shown for rows 1 to 10, none on a town name or another tag {hit}")
            page.context.close()

            # 1440, Asheboro played, then Replay, then a wheel zoom.
            page = page_at(1440, 900)
            reqs = []
            page.on("request", lambda r: reqs.append(r.url))
            page.goto(f"{base}?start={ASH}&arrive=1")
            page.wait_for_function("document.body.dataset.arrive === 'done'", timeout=90000)
            page.wait_for_timeout(1500)
            log = page.evaluate("globalThis.__arriveLog")
            ms = log["t1"] - log["t0"]
            check(ms < 4200 and log["end"] == "done", f"1440 Asheboro: run to done in {ms:.0f} ms (ended {log['end']}, path {page.evaluate('document.body.dataset.arrivePath')})")
            check(not [x for x in log["long"] if x > 50], f"1440 Asheboro: no long task over 50 ms during the run ({log['long']})")
            check(len(reqs) == 29, f"1440 Asheboro: {len(reqs)} requests in one load")
            check("77" in numbers(log["caption"]), "1440 Asheboro: the headline said 77 when the run began")
            s = log["samples"]
            check(len(s) >= 15 and all(x == s[0] for x in s) and s[0]["rows"] == 77,
                  f"1440 Asheboro: {len(s)} samples, the list's {s[0]['rows']} rows, its boxes and the map's {s[0]['layers']} layers unchanged")
            page.click("[data-arrive-replay]")
            check(page.evaluate("document.body.dataset.arrive") == "run", "1440 Asheboro: Replay runs it again")
            page.wait_for_timeout(600)
            page.mouse.move(400, 400)
            page.mouse.wheel(0, -400)
            page.wait_for_timeout(500)
            check(page.evaluate("document.body.dataset.arrive") == "" and not page.query_selector(".arrive-tag"), "1440 Asheboro: a wheel zoom ends the run and leaves no tag")
            page.context.close()

            # A resize that leaves the route's ends off the plate (a window made shorter, 900 to 756 px, as the
            # Playwright MCP window did on Dec 8): after the run and in the middle of it, the map is fitted again and the
            # route shown finished, every row tagged, the readout kept, the outfall in view.
            for when in ("after the run", "mid-run"):
                page = page_at(1440, 900)
                page.goto(f"{base}?start={ASH}&arrive=1")
                page.wait_for_function("document.body.dataset.arrive === " + ("'done'" if when == "after the run" else "'run'"), timeout=90000)
                page.wait_for_timeout(300 if when == "after the run" else 1200)
                page.set_viewport_size({"width": 1440, "height": 756})
                page.wait_for_function("document.body.dataset.arrivePath === 'still' && document.body.dataset.arrive === 'done'", timeout=10000)
                page.wait_for_timeout(400)
                tags = page.evaluate(TAGS)
                ns = sorted(int(n) for t in tags for n in t["ns"].split())
                ok = ns == list(range(1, 11)) and all(t["shown"] for t in tags) and not overlaps([(t["ns"], t["r"]) for t in tags])
                check(ok and page.query_selector(".arrive-read [data-arrive-replay]") is not None and page.evaluate(START_IN_VIEW),
                      f"resize {when} (1440x900 to 1440x756): refitted, the route still, {len(tags)} tags for rows 1 to 10, readout and Replay, the outfall in view")
                page.context.close()

            # Reduced motion.
            page = page_at(1440, 900, reduced_motion="reduce")
            page.goto(f"{base}?start={ASH}&arrive=1")
            page.wait_for_function("document.body.dataset.arrive === 'done'", timeout=90000)
            log = page.evaluate("globalThis.__arriveLog")
            blank = page.evaluate("(() => { const c = document.querySelector('.arrive-run'); const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; for (let i = 3; i < d.length; i += 4) if (d[i]) return false; return true; })()")
            check(len(page.query_selector_all(".arrive-tag")) == 8 and not page.query_selector("[data-arrive-replay]") and blank and (log["t1"] or 0) - (log["t0"] or 0) < 50,
                  "reduced motion: done at once, 8 tags, no Replay, nothing on the run canvas")
            page.context.close()

            # 390: the arrival line.
            page = page_at(390, 844, device_scale_factor=2)
            page.goto(f"{base}?start={ASH}&arrive=1")
            page.wait_for_function("document.body.dataset.arrive === 'done'", timeout=90000)
            log = page.evaluate("globalThis.__arriveLog")
            s = log["samples"]
            n = page.evaluate("[document.querySelectorAll('.arrive-line svg circle.disc').length, document.querySelectorAll('.arrive-line svg line[data-pwsid]').length, document.querySelectorAll('.arrive-tag').length]")
            check(n == [10, 67, 0], f"390 Asheboro: {n[0]} discs, {n[1]} buyer strokes, {n[2]} tags")
            check(len(s) >= 10 and all(x == s[0] for x in s), f"390 Asheboro: {len(s)} samples, no box or layer count moving while it plays")
            lab = page.evaluate(STRIP_LABELS)
            check(not overlaps(lab), f"390 Asheboro: no two hour labels overlap ({[x[0] for x in lab]})")
            bad = page.evaluate(SCAN, "390 px, the arrival line")
            check(not bad, f"390 Asheboro: nothing past the window or spilling its box {bad[:2]}")
            page.context.close()
            page = page_at(390, 844)
            page.context.new_cdp_session(page).send("Emulation.setCPUThrottlingRate", {"rate": 6})
            page.goto(f"{base}?start={ASH}&arrive=1")
            page.wait_for_function("document.body.dataset.arrive === 'done'", timeout=180000)
            log = page.evaluate("globalThis.__arriveLog")
            check(log["t1"] - log["t0"] <= 4500, f"390, CPU 6x slower: done {log['t1'] - log['t0']:.0f} ms after it began (path {page.evaluate('document.body.dataset.arrivePath')})")
            page.context.close()
            page = page_at(390, 844)
            page.goto(f"{base}?start={ASH}&arrive=still")
            page.wait_for_function("document.body.dataset.arrive === 'done'", timeout=90000)
            st = page.evaluate("[document.body.dataset.arrivePath, document.querySelectorAll('.arrive-line .stop.on').length, document.querySelector('.arrive-line .s')?.textContent]")
            check(st[0] == "still" and st[1] == 10 and st[2].startswith("10 on the river"), f"390 ?arrive=still: {st}")
            page.context.close()

            # Outfall 002, held: the other list.
            page = page_at(1440, 900)
            held(page, f"{base}?start={CHEM}&arrive=hold", "1440 Outfall 002", 5, ("14", "452,109"), "3 of the 9")
            check(sum(t["ns"] == "2 3 4" for t in page.evaluate(TAGS)) == 1, "1440 Outfall 002: rows 2 to 4 share one tag")
            page.context.close()
            browser.close()
    finally:
        srv.terminate()
    if failures:
        sys.exit(f"{len(failures)} check(s) failed")
    print("arrive: the route draws the list's own rows")


if __name__ == "__main__":
    main()
