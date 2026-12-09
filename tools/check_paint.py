"""The provisional first paint, differing answer (wave 14 PAINT): in headless Chrome.

    /usr/bin/python3 tools/check_paint.py [--port 9538]

The default list draws from web/data/first-rows.json before the engine answers. Here the served first-rows.json and the
saved-answer block in index.html both leave out the same last system, so the provisional rows differ from the live list
and the live list differs from the saved one. The graph is held until the rows have drawn, so the state is the one on
screen before Relate answers. Checks: the provisional sheet has one system fewer, is aria-busy and inert; the live list
replaces it (the system comes back, busy and inert are cleared); and the "differs from the saved one" line shows.
"""
import argparse
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_arrive as ca  # noqa: E402
from check_layout import launch  # noqa: E402

ROOT = os.path.dirname(HERE)
SAVED = re.compile(r'(<script type="application/json" id="saved-answer">)(.*?)(</script>)', re.S)
failed = 0


def check(ok, msg):
    global failed
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok:
        failed += 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=9538)
    a = ap.parse_args()
    base = f"http://127.0.0.1:{a.port}/"
    from playwright.sync_api import sync_playwright

    rows_doc = json.load(open(os.path.join(ROOT, "web", "data", "first-rows.json")))
    dropped = rows_doc["rows"][-1]["pwsid"]
    short = dict(rows_doc, rows=rows_doc["rows"][:-1], systems=len(rows_doc["rows"]) - 1)
    html = open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read()
    m = SAVED.search(html)
    saved = json.loads(m.group(2))
    assert saved["rows"][-1]["pwsid"] == dropped, "the saved answer and first-rows.json should end on the same system"
    saved["rows"] = saved["rows"][:-1]
    saved["systems"] -= 1
    html_short = html[:m.start(2)] + "\n" + json.dumps(saved) + "\n" + html[m.end(2):]

    def page_route(route):
        path = route.request.url.split("?")[0].split("#")[0]
        if path.rstrip("/").endswith("/index.html") or path == base.rstrip("/") or path == base:
            route.fulfill(body=html_short, content_type="text/html; charset=utf-8")
        else:
            route.continue_()

    def rows_route(route):
        route.fulfill(body=json.dumps(short), content_type="application/json")

    srv = ca.serve(a.port)
    try:
        with sync_playwright() as p:
            b = launch(p)
            ctx = b.new_context(viewport={"width": 1440, "height": 900})
            pg = ctx.new_page()
            held = []
            pg.route("**/", page_route)
            pg.route("**/index.html", page_route)
            pg.route("**/data/first-rows.json", rows_route)
            pg.route("**/data/graph.json", lambda route: held.append(route))
            pg.goto(base, wait_until="commit")
            pg.wait_for_function("document.getElementById('sheet')?.getAttribute('aria-busy') === 'true' && document.querySelectorAll('#sheet [data-pwsid]').length > 0", timeout=120000, polling=50)
            state = pg.evaluate("""({busy: document.getElementById('sheet').getAttribute('aria-busy'),
                inert: document.getElementById('sheet').inert,
                n: document.querySelectorAll('#sheet [data-pwsid]').length,
                has: !!document.querySelector('#sheet [data-pwsid="%s"]')})""" % dropped)
            check(state["busy"] == "true" and state["inert"] is True, f"provisional: sheet aria-busy and inert ({state})")
            check(state["n"] == len(short["rows"]) and not state["has"], f"provisional: the drawn rows are the file's {len(short['rows'])} systems, without {dropped}")
            for r in held:
                r.continue_()
            pg.wait_for_function("document.body.dataset.stage === 'done'", timeout=120000, polling=50)
            time.sleep(1.0)
            live = pg.evaluate("""({busy: document.getElementById('sheet').getAttribute('aria-busy'),
                inert: document.getElementById('sheet').inert,
                n: document.querySelectorAll('#sheet [data-pwsid]').length,
                has: !!document.querySelector('#sheet [data-pwsid="%s"]')})""" % dropped)
            check(live["n"] == rows_doc["systems"] and live["has"], f"live: the list replaces the drawn rows with the live {rows_doc['systems']} systems, including {dropped}")
            check(live["busy"] is None and live["inert"] is False, f"live: aria-busy and inert cleared ({live})")
            status = pg.evaluate("document.getElementById('answer-status').textContent")
            check("differs from the saved one" in status, f"status line: {status!r}")
            ctx.close()
            b.close()
    finally:
        srv.terminate()
    print("check_paint: " + ("all ok" if not failed else f"{failed} check(s) failed"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
