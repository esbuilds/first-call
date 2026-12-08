"""What holds up the list (wave 7 B): the #holds section under the call list.

    /usr/bin/python3 tools/check_holds.py [--port 8965] [--shots DIR]

Serves web/ itself and stops that server by PID. Every number it asserts comes from a Node run of web/holds.js on
the same store (EXPECT below), never typed in. What it checks:
- 1440 px, Asheboro: holds.js and holds-worker.js are not requested before the press; #holds is one button.
- Press: the headline, the whole-store line, the order line and the three group counts read the run's numbers;
  each group has one tick per held relationship.
- Scrolled to the top of the pane, the headline shows above the call list's sticky header.
- Pressing a river reach tick and a sale record tick: the line says what leaves, as the run found with that one taken.
- Print: once pressed, the headline prints under the list and nothing else of the section does.
- The Coats pin: headline, whole-store and order lines from the run. The tour's storm box: headline and groups from
  the run, and a press answers while the whole-store and reverse runs are still going.
- Network off after one visit, reload, press: the same headline.
- 360 and 390 px: the section is one button before the press, and nothing is wider than the screen after it.
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from check_layout import launch  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
import ui_reveal  # noqa: F401  (opens the tab or menu that holds a control before pressing it)

ASHEBORO = "NC0026123001"
DONE = "document.body.dataset.stage === 'done' && /call_list_one/.test(document.getElementById('proof-run').textContent)"
HELD = "() => window.__firstCall.holds?.done === true"

# The same functions the worker runs, in Node on the same store: the count, each one taken with only the set left,
# each one taken from the whole store, and the reverse order.
EXPECT = r"""
import { readFileSync } from "node:fs";
const root = process.argv[1] + "/";
const { openDb } = await import(root + "web/db.js");
const { riverSegments } = await import(root + "web/calllist.js");
const h = await import(root + "web/holds.js");
const read = (p) => readFileSync(root + p);
const graph = JSON.parse(read("web/data/graph.json"));
const db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph, queries: JSON.parse(read("agent/queries.json")) });
const view = JSON.parse(process.argv[2]), extras = process.argv[3] === "extras";
const list = h.listFor({ ...view, segs: riverSegments(JSON.parse(read("web/data/rivers.geojson"))), includeEmergency: false, maxSales: 3 });
const cands = h.candidates(graph);
const { kept, base } = await h.holdsUp(db, list, cands);
const want = h.answerOf(base);
const each = await h.eachTaken(db, list, kept);
const out = { total: Object.values(graph.rels).reduce((n, rs) => n + rs.length, 0), candidates: cands.length, systems: base.length,
  held: kept.length, by: Object.fromEntries(["FLOWS_TO", "DRAWS_FROM", "BUYS_FROM"].map((t) => [t, kept.filter((c) => c.type === t).length])),
  changed: each.filter((e) => h.answerOf(e.rows) !== want).length,
  gone: Object.fromEntries(each.map((e) => [e.c.key, base.filter((r) => !e.rows.some((x) => x.pwsid === r.pwsid)).length])) };
if (extras) {
  const keys = new Set(kept.map((c) => c.key));
  const whole = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph, queries: JSON.parse(read("agent/queries.json")) });
  out.whole = 0;
  for (const c of kept) if (h.answerOf(await h.listWithout(whole, list, c)) !== want) out.whole++;
  const rev = await h.holdsUp(whole, list, [...cands].reverse());
  out.reverse = rev.kept.length;
  out.same = rev.kept.length === keys.size && rev.kept.every((c) => keys.has(c.key));
}
console.log(JSON.stringify(out));
"""
COATS = "pin:35.40662,-78.68063"
STORM = "box:35.5,-80.3,36.4,-78.8"  # the tour's storm box
ON_TOP = """(() => { const r = document.getElementById('holds-line').getBoundingClientRect();
  return [[r.left + 4, r.top + 4], [r.left + r.width / 2, r.top + r.height / 2], [r.right - 4, r.top + 4]]
    .every(([x, y]) => document.elementFromPoint(x, y)?.closest('#holds-line')); })()"""

int_ = lambda n: f"{n:,}"


def expect(view, extras=True):
    out = subprocess.run(["node", "--input-type=module", "-e", EXPECT, ROOT, json.dumps(view), "extras" if extras else "-"],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def headline(x):
    n = x["held"]
    return (f"{int_(x['total'])} relationships in the store. {int_(n)} of them are enough to give the same {int_(x['systems'])} systems. "
            + (f"With only those {int_(n)} left, take any one away and the list changes." if x["changed"] == n
               else f"With only those {int_(n)} left, {int_(x['changed'])} of them change the list when taken away."))


def order_line(x):
    return ("One minimal set: taken away in the store's own order; "
            + ("reverse order gives the same set here." if x["same"] else f"another order can give a different set ({int_(x['reverse'])} in reverse)."))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8965)
    ap.add_argument("--shots", help="write holds-1440.png and holds-390.png here")
    args = ap.parse_args()

    t = time.time()
    x = expect({"kind": "outfall", "start": ASHEBORO})
    print(f"run   Node: {x['held']} of {x['total']} hold up {x['systems']} systems ({time.time() - t:.1f} s)")
    n = x["held"]
    head, order = headline(x), order_line(x)

    probe = socket.socket()
    in_use = probe.connect_ex(("127.0.0.1", args.port)) == 0
    probe.close()
    if in_use:
        sys.exit(f"Port {args.port} is in use. Pass --port with a free one.")
    server = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", os.path.join(ROOT, "web"), str(args.port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{args.port}/"
    fails = []

    def check(ok, text):
        print(("ok    " if ok else "FAIL  ") + text)
        if not ok:
            fails.append(text)

    def press(page):
        page.click("[data-holds]")
        page.wait_for_function(HELD, timeout=120000)
        return page.evaluate("""() => ({ head: document.getElementById('holds-line').textContent, whole: document.getElementById('holds-whole').textContent,
          order: document.getElementById('holds-order').textContent, groups: [...document.querySelectorAll('#holds-out b')].map((b) => b.textContent),
          ticks: [...document.querySelectorAll('#holds-out .ticks')].map((g) => g.querySelectorAll('[data-hold]').length), h: window.__firstCall.holds })""")

    def take(page, sel, label, x=x):
        key = page.get_attribute(sel, "data-hold")
        page.click(sel)
        page.wait_for_function(f"() => window.__firstCall.holds.taken?.key === {json.dumps(key)}", timeout=30000)
        said = page.evaluate("() => document.getElementById('holds-taken').textContent")
        g = x["gone"][key]
        want = f"{g} system{'' if g == 1 else 's'} leave" if g else "stay"
        check(said.startswith("Taken away, live in this tab: ") and (want in said), f"{label} {key}: {said!r}")

    try:
        time.sleep(1)
        with sync_playwright() as p:
            browser = launch(p)
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, service_workers="block")
            page = ctx.new_page()
            seen = []
            page.on("request", lambda r: seen.append(r.url))
            page.goto(url)
            page.wait_for_function(DONE, timeout=60000)
            early = [u for u in seen if "/holds" in u]
            check(not early, f"1440 px: nothing for #holds loads before the press ({early[:2]})")
            box = page.evaluate("() => ({ hidden: document.getElementById('holds').hidden, buttons: document.querySelectorAll('#holds button').length, out: document.getElementById('holds-out').hidden })")
            check(box == {"hidden": False, "buttons": 1, "out": True}, f"1440 px: #holds is one button before the press ({box})")

            s = press(page)
            check(s["head"] == head, f"headline: {s['head']!r}")
            wholeline = (f"From the whole store, {int_(x['whole'])} of the {int_(n)} change the list on their own")
            check(s["whole"].startswith(wholeline) and (f"the other {int_(n - x['whole'])} have a second route." in s["whole"] if n - x["whole"] else True),
                  f"whole store: {s['whole']!r}")
            check(s["order"] == order, f"order: {s['order']!r}")
            by = x["by"]
            check(s["groups"] == [f"River reaches: {by['FLOWS_TO']}", f"Intakes: {by['DRAWS_FROM']}", f"Sale records: {by['BUYS_FROM']}"]
                  and s["ticks"] == [by["FLOWS_TO"], by["DRAWS_FROM"], by["BUYS_FROM"]], f"groups: {s['groups']}, ticks {s['ticks']}")
            check(s["h"]["held"] == n and s["h"]["candidates"] == x["candidates"] and s["h"]["whole"] == x["whole"] and s["h"]["reverse"] == x["reverse"],
                  f"page run: {s['h']['held']} held of {s['h']['candidates']} tried in {s['h']['ms']} ms, {s['h']['runs']} list runs")
            take(page, "#holds-out .ticks:nth-of-type(1) [data-hold]", "river reach")
            take(page, "#holds-out .ticks >> nth=2 >> [data-hold] >> nth=-1", "sale record")
            page.eval_on_selector("#holds", "(e) => e.scrollIntoView({ block: 'start' })")
            check(page.evaluate(ON_TOP), "scrolled to the top of the pane, the headline shows above the call list's sticky header")
            if args.shots:
                page.screenshot(path=os.path.join(args.shots, "holds-1440-top.png"))
            page.emulate_media(media="print")
            pr = page.evaluate("""() => ({ line: getComputedStyle(document.getElementById('holds-line')).display !== 'none',
              rest: [...document.getElementById('holds-out').children].filter((e) => e.id !== 'holds-line' && getComputedStyle(e).display !== 'none').length,
              button: getComputedStyle(document.querySelector('[data-holds]')).display !== 'none' })""")
            check(pr == {"line": True, "rest": 0, "button": False}, f"print: the headline prints, nothing else of the section ({pr})")
            page.emulate_media(media="screen")
            if args.shots:
                page.locator("#holds").scroll_into_view_if_needed()
                page.screenshot(path=os.path.join(args.shots, "holds-1440.png"))
                page.locator("#map").scroll_into_view_if_needed()
                page.screenshot(path=os.path.join(args.shots, "holds-map-1440.png"))

            page.goto(url + "?start=" + COATS)
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            s = press(page)
            y = expect({"kind": "pin", "start": s["h"]["start"]})
            check(s["head"] == headline(y) and s["order"] == order_line(y) and s["whole"].startswith(f"From the whole store, {int_(y['whole'])} of the {int_(y['held'])} change"),
                  f"Coats pin: {s['head']!r} / {s['whole']!r}")

            page.goto(url + "?start=" + STORM)
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=90000)
            page.click("[data-holds]")
            page.wait_for_function("() => window.__firstCall.holds?.held > 0", timeout=120000)
            got = page.evaluate("() => ({ head: document.getElementById('holds-line').textContent, h: window.__firstCall.holds })")
            z = expect({"kind": "storm", "start": got["h"]["start"]}, extras=False)
            check(got["head"] == headline(z) and got["h"]["by"] == z["by"], f"storm box, {len(got['h']['start']['ids'])} starts: {got['head']!r}")
            t = time.time()
            take(page, "#holds-out .ticks >> nth=2 >> [data-hold] >> nth=0", "storm, sale record", z)
            busy = page.evaluate("() => !window.__firstCall.holds.done")
            check(busy and time.time() - t < 10, f"storm: the press answered in {time.time() - t:.1f} s while the whole-store run was still going ({busy})")
            if args.shots:
                page.eval_on_selector("#holds", "(e) => e.scrollIntoView({ block: 'start' })")
                page.screenshot(path=os.path.join(args.shots, "holds-storm-1440.png"))
            ctx.close()

            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            page.goto(url)
            page.wait_for_function(DONE, timeout=60000)
            page.evaluate("() => navigator.serviceWorker.ready")
            page.wait_for_timeout(1500)  # the precache finishes after ready on a first visit
            ctx.set_offline(True)
            page.reload()
            page.wait_for_function(DONE, timeout=60000)
            s = press(page)
            check(s["head"] == head, f"network off: {s['head']!r}")
            ctx.close()

            for w in (360, 390):
                ctx = browser.new_context(viewport={"width": w, "height": 800}, is_mobile=True, has_touch=True, service_workers="block")
                page = ctx.new_page()
                page.goto(url)
                page.wait_for_function(DONE, timeout=60000)
                box = page.evaluate("() => { const b = document.getElementById('holds').getBoundingClientRect(); return { h: Math.round(b.height), buttons: document.querySelectorAll('#holds button').length }; }")
                check(box["buttons"] == 1 and box["h"] <= 60, f"{w} px: #holds is one button before the press ({box})")
                press(page)
                wide = page.evaluate("() => document.documentElement.scrollWidth")
                check(wide <= w, f"{w} px: nothing wider than the screen after the press ({wide})")
                if args.shots and w == 390:
                    page.locator("#holds").scroll_into_view_if_needed()
                    page.screenshot(path=os.path.join(args.shots, "holds-390.png"))
                ctx.close()
            browser.close()
    finally:
        server.terminate()
        server.wait()
    print(f"{'FAIL' if fails else 'ok'}: check_holds, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
