"""web/nc.html in headless Chrome: the statewide graph loads, answers, and answers again with the network off.

    python3 tools/check_nc.py [--port 8957]

Needs Playwright for Python, like tools/check_layout.py; it serves web/ itself and stops that server by PID.
What it checks:
- 1440 px, cold, ?start=NC0026123001: no console error; Asheboro is 77 water systems and 1,322,885 people;
  the footer's Asheboro line says it matches the Cape Fear page; prints the seconds to ready.
- A pin on the Yadkin at Wilkesboro: a list, and a state-line row naming South Carolina after the last row.
- Raleigh's Neuse River plant (an ICIS-placed outfall): a list and the line saying how it was placed.
- Two rivers: the button runs two_rivers in the tab and shows 36 systems, 408,268 people.
- After that one visit: every same-origin request is in a cache; network off, reload the Yadkin pin, same answer.
- 360 px: no sideways scroll.
"""
import argparse
import os
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from check_layout import launch  # noqa: E402
from check_offline import MISSING, worker_ready  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

READY = "document.getElementById('asheboro').dataset.same !== undefined && !document.getElementById('answer').hidden"
CACHED = """async () => { const c = await caches.open('first-call-nc'); return (await c.keys()).length; }"""
YADKIN = "nc.html?start=pin:36.16220,-81.13390"
STATE = """() => ({ head: document.getElementById('head').textContent, placed: document.getElementById('placed').textContent,
  rows: document.querySelectorAll('#rows tr[data-pwsid]').length,
  line: document.querySelector('#rows tr.state-line')?.textContent ?? null,
  last: document.querySelector('#rows tr:last-child')?.className ?? null })"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8957)
    args = ap.parse_args()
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

    try:
        time.sleep(1)
        with sync_playwright() as p:
            browser = launch(p)
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            errors = []
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            t0 = time.time()
            page.goto(url + "nc.html?start=NC0026123001")
            page.wait_for_function(READY, timeout=120000)
            secs = time.time() - t0
            s = page.evaluate(STATE)
            check(s["head"] == "77 water systems · 1,322,885 people served", f"cold, Asheboro: {s['head']!r} in {secs:.1f} s")
            check(page.evaluate("document.getElementById('asheboro').dataset.same") == "true",
                  f"footer: {page.inner_text('#asheboro')!r}")
            print("      " + page.inner_text("#status"))

            page.goto(url + YADKIN)
            page.wait_for_function(READY, timeout=120000)
            s = page.evaluate(STATE)
            check(s["rows"] > 0 and s["line"] and "South Carolina" in s["line"] and s["last"] == "state-line",
                  f"Yadkin pin: {s['head']!r}, {s['rows']} rows, last row {s['line']!r}")
            yadkin = s

            page.goto(url + "nc.html?start=NC0029033001")
            page.wait_for_function(READY, timeout=120000)
            s = page.evaluate(STATE)
            check(s["rows"] > 0 and s["placed"].startswith("Placed from the permit's outfall coordinates"),
                  f"Neuse River plant: {s['head']!r}, placed line {s['placed']!r}")
            page.click("#two-run")
            page.wait_for_function("!document.getElementById('two-table').hidden", timeout=30000)
            n, line = page.eval_on_selector_all("#two-rows tr", "(rs) => rs.length"), page.inner_text("#two-sum")
            check(n == 36 and line.startswith("36 water systems, 408,268 people served."), f"Two rivers: {n} rows, {line!r}")
            check(not errors, f"no console errors ({errors[:3]})")

            check(worker_ready(page), "the worker is active")
            page.wait_for_function(f"({CACHED})().then((n) => n >= 6)", timeout=60000)
            miss = page.evaluate(MISSING)
            check(not miss, f"every same-origin request is cached ({len(miss)} missing {miss[:3]})")
            ctx.set_offline(True)
            page.goto(url + YADKIN)
            page.wait_for_function(READY, timeout=120000)
            s = page.evaluate(STATE)
            check(s == yadkin, f"offline, Yadkin pin: {s['head']!r}, {s['rows']} rows, state line kept")
            ctx.close()

            # A failed data load (cold judge 3: a 503 on graph.json) shows an error line and Retry, then Retry loads it.
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, service_workers="block")
            page = ctx.new_page()
            fail_once = {"left": 1}
            def graph_503(route):
                if fail_once["left"]:
                    fail_once["left"] -= 1
                    return route.fulfill(status=503, body="Service Unavailable")
                return route.continue_()
            page.route("**/data/nc/graph.json", graph_503)
            page.goto(url + "nc.html?start=NC0026123001")
            page.wait_for_function("document.getElementById('status').dataset.failed === 'true'", timeout=60000)
            st = page.evaluate("document.getElementById('status').textContent")
            check("didn't load" in st and "503" in st and page.locator("#status button").inner_text() == "Retry",
                  f"503 on graph.json: {st!r} with a Retry button")
            page.click("#status button")
            page.wait_for_function(READY, timeout=120000)
            check(page.evaluate(STATE)["head"] == "77 water systems · 1,322,885 people served", "Retry loads the graph: Asheboro answers")
            ctx.close()

            ctx = browser.new_context(viewport={"width": 360, "height": 800})
            page = ctx.new_page()
            page.goto(url + YADKIN)
            page.wait_for_function(READY, timeout=120000)
            w = page.evaluate("document.scrollingElement.scrollWidth")
            check(w <= 360, f"360 px: page width {w}")
            ctx.close()
            browser.close()
    finally:
        server.terminate()
        server.wait()
    if fails:
        sys.exit(f"{len(fails)} nc checks failed")
    print("all nc checks passed")


if __name__ == "__main__":
    main()
