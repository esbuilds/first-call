"""The overflow watch page, web/watch.html, in headless Chrome.

    python3 tools/check_watch.py [--port 8863]

Serves web/ itself and stops that server by PID. What it checks:
- 1440 and 390 px, ?watch=NC0353010 (Sanford): the card lists routed reports, no sideways scroll, no console error,
  and no request leaves 127.0.0.1 (the snapshot answers; DEQ's feed is asked only on "Refresh from DEQ").
- The first row's "Call list from here" opens index.html at that report's pin, and the call list there has
  Sanford's row.
- After one visit the worker is active; with the network off a reload draws the same rows from the cached
  snapshot, and "Refresh from DEQ" says the feed did not answer and keeps the copy on screen.
"""
import argparse
import os
import re
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from check_layout import launch  # noqa: E402
from check_offline import worker_ready  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
import ui_reveal  # noqa: F401  (opens the tab or menu that holds a control before pressing it)

SANFORD = "NC0353010"
READY = "document.body.dataset.ready === '1'"
ROWS = "[...document.querySelectorAll('tr.row')].map((r) => r.dataset.report)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8863)
    args = ap.parse_args()
    probe = socket.socket()
    in_use = probe.connect_ex(("127.0.0.1", args.port)) == 0
    probe.close()
    if in_use:
        sys.exit(f"Port {args.port} is in use. Pass --port with a free one.")
    server = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", os.path.join(ROOT, "web"), str(args.port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{args.port}/"
    fails = []

    def check(ok, text):
        print(("ok    " if ok else "FAIL  ") + text)
        if not ok:
            fails.append(text)

    try:
        time.sleep(1)
        with sync_playwright() as p:
            browser = launch(p)
            rows = None
            # W7 step 9: while watch.html's data-seal-date is empty, "Since the seal" stays hidden and nothing asks
            # DEQ's feed. Once tools/seal.mjs writes a date the section reads the feed once per view, so this skips.
            seal_date = re.search(r'data-seal-date="([^"]*)"', open(os.path.join(ROOT, "web/watch.html")).read()).group(1)
            if seal_date:
                print(f"skip  default view: data-seal-date is {seal_date}, so the section reads DEQ's feed by design")
            else:
                ctx = browser.new_context(viewport={"width": 1440, "height": 900})
                page = ctx.new_page()
                asked = []
                page.on("request", lambda r: asked.append(r.url) if "arcgis.com" in r.url else None)
                page.goto(base + "watch.html")
                page.wait_for_function(READY, timeout=60000)
                time.sleep(1.5)
                check(not asked and page.evaluate("document.getElementById('since').hidden"),
                      f"default view, no seal date: #since hidden and no request to DEQ's feed ({asked[:1]})")
                ctx.close()
            for width in (1440, 390):
                ctx = browser.new_context(viewport={"width": width, "height": 900})
                page = ctx.new_page()
                errors, hosts = [], set()
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("request", lambda r: hosts.add(r.url.split("/")[2]))
                page.goto(base + f"watch.html?watch={SANFORD}")
                page.wait_for_function(READY, timeout=60000)
                got = page.evaluate(ROWS)
                check(len(got) > 0, f"{width} px: Sanford's card lists {len(got)} routed reports")
                check(rows is None or got == rows, f"{width} px: the same rows at both widths")
                rows = rows or got
                sw = page.evaluate("document.documentElement.scrollWidth")
                check(sw <= width, f"{width} px: no sideways scroll (scrollWidth {sw})")
                check(not errors, f"{width} px: no console errors {errors[:2]}")
                check(hosts == {f"127.0.0.1:{args.port}"}, f"{width} px: every request stays on 127.0.0.1 {sorted(hosts)}")
                if width == 1440:
                    href = page.get_attribute("tr.row a", "href")
                    page.click("tr.row a")
                    page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
                    start = page.evaluate("new URLSearchParams(location.search).get('start')")
                    check(start == href.split("start=", 1)[1], f"the first report's link opens its pin ({start})")
                    check(page.locator(f'#sheet [data-pwsid="{SANFORD}"]').count() == 1, "the call list from that report has Sanford's row")
                    page.goto(base + f"watch.html?watch={SANFORD}")
                    page.wait_for_function(READY, timeout=60000)
                    check(worker_ready(page), "the worker is active after a visit")
                    ctx.set_offline(True)
                    page.reload()
                    page.wait_for_function(READY, timeout=60000)
                    check(page.evaluate(ROWS) == rows, "network off: a reload draws the same rows from the cached snapshot")
                    page.click("#refresh")
                    page.wait_for_function("document.getElementById('refresh-note').textContent.length > 0", timeout=30000)
                    note = page.text_content("#refresh-note")
                    check("did not answer" in note and "Still showing the copy read" in note, f"network off: refresh says so ({note})")
                    check(page.evaluate(ROWS) == rows, "network off: the rows stay after a failed refresh")
                ctx.close()
            browser.close()
    finally:
        server.terminate()
        server.wait()
    if fails:
        sys.exit(f"{len(fails)} watch checks failed")
    print("\nall watch checks passed")


if __name__ == "__main__":
    main()
