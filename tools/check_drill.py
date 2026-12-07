"""The sample handoff and drill links (wave 12 W4), in headless Chrome.

    python3 tools/check_drill.py [--port 9056] [--shots DIR]

Serves web/ itself and stops that server by PID; requests that leave 127.0.0.1 are refused. At 1440 and 390 px
wide, on Asheboro: Play a sample handoff runs shift 1 to its closing line (54 of 61 open, Harnett 15); shift 2's
link opens in a second tab with 7 replies that still apply, 54 pending, 16 off the list and CFPUA-Wilmington
next; Resume ends on 51 of 61; Reset leaves no drill, no ?drill= and nothing saved. Each frame is scanned
for overflow with check_overflow's scan. Then a drill started by hand keeps its row buttons through a struck
sale and counts the list without it (61).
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

from check_layout import launch, skip_story  # noqa: E402
from check_offline import DONE  # noqa: E402
from check_overflow import SCAN  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

CLOSING = "HARNETT REGIONAL WATER has acknowledged. 15 systems on this list that buy water from it have not."
STEP = "(s) => window.__firstCall.sample?.step === s || !!window.__firstCall.sample?.error"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9056)
    ap.add_argument("--shots", help="write drill-<frame>-<width>.png here")
    args = ap.parse_args()
    probe = socket.socket()
    in_use = probe.connect_ex(("127.0.0.1", args.port)) == 0
    probe.close()
    if in_use:
        sys.exit(f"Port {args.port} is in use. Pass --port with a free one.")
    server = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", os.path.join(ROOT, "web"), str(args.port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{args.port}/"
    local = re.compile(rf"^http://127\.0\.0\.1:{args.port}/")
    bad = []

    def check(ok, text):
        print(("ok    " if ok else "FAIL  ") + text)
        if not ok:
            bad.append(text)

    def shot(page, name, w):
        if args.shots:
            os.makedirs(args.shots, exist_ok=True)
            page.screenshot(path=os.path.join(args.shots, f"drill-{name}-{w}.png"))

    def ready(page):
        skip_story(page, 20000)
        page.wait_for_function(DONE, timeout=60000)

    try:
        time.sleep(1)
        with sync_playwright() as p:
            browser = launch(p)
            for w in (1440, 390):
                ctx = browser.new_context(viewport={"width": w, "height": 844 if w < 600 else 900}, service_workers="block")
                ctx.route(re.compile(r".*"), lambda r: r.continue_() if local.match(r.request.url) else r.abort())
                errors = []
                page = ctx.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(url)
                ready(page)
                page.locator("[data-sample-play]:visible, [data-sample-start]:visible").first.click()  # wave 12 (H1): idle, wide screens show Play on the list's line
                page.wait_for_function(STEP, arg="shift1", timeout=60000)
                s = page.evaluate("window.__firstCall.sample")
                check(s.get("open") == 54 and s.get("listed") == 61 and CLOSING in s.get("line", ""), f"{w} px: shift 1 ends on 54 of 61 and the Harnett line ({s.get('open')} of {s.get('listed')})")
                check(page.evaluate("document.querySelectorAll('#sheet .drillctl').length") == 77, f"{w} px: the row buttons stay with the sale struck")
                found = page.evaluate(SCAN, f"{w} px, shift 1")
                check(not found, f"{w} px: shift 1 frame has no overflow {found[:3]}")
                shot(page, "shift1", w)
                link = s["link"]
                check(len(link) < 2000, f"{w} px: handoff link is {len(link)} characters")

                p2 = ctx.new_page()
                p2.on("pageerror", lambda e: errors.append(str(e)))
                p2.goto(link)
                skip_story(p2, 20000)  # the list opens struck (?cut=), so DONE's call_list_one line does not apply
                p2.wait_for_function(STEP, arg="handoff", timeout=60000)
                h = p2.evaluate("window.__firstCall.sample.handoff")
                check(h == {"retained": 7, "pending": 54, "removed": 16, "next": "NC0465010"}, f"{w} px: shift 2's handoff {h}")
                p2.wait_for_timeout(500)
                found = p2.evaluate(SCAN, f"{w} px, handoff")
                check(not found, f"{w} px: handoff frame has no overflow {found[:3]}")
                shot(p2, "handoff", w)
                p2.click("[data-sample-resume]")
                p2.wait_for_function(STEP, arg="shift2", timeout=60000)
                s2 = p2.evaluate("window.__firstCall.sample")
                check(s2.get("open") == 51 and CLOSING in s2.get("line", ""), f"{w} px: Resume ends on 51 of 61 and the Harnett line")
                shot(p2, "shift2", w)
                p2.click("[data-sample-reset]")
                p2.wait_for_function("window.__firstCall.sample?.step === 'reset' && window.__firstCall.drill === null", timeout=20000)
                check("drill=" not in p2.url and p2.evaluate("localStorage.getItem('first-call.drill')") is None, f"{w} px: Reset leaves no drill, no ?drill= and nothing saved")
                check(not errors, f"{w} px: no page errors {errors[:2]}")
                ctx.close()

            # A drill started by hand survives a strike: buttons stay, the count is the list without the sale.
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, service_workers="block", permissions=["clipboard-read", "clipboard-write"])
            ctx.route(re.compile(r".*"), lambda r: r.continue_() if local.match(r.request.url) else r.abort())
            page = ctx.new_page()
            page.goto(url)
            ready(page)
            page.click('.lenses [data-lens="tools"]')
            page.evaluate("document.getElementById('drill').open = true")
            page.click("#drill-start")
            page.wait_for_function("window.__firstCall.drill?.listed === 77", timeout=20000)
            page.click('.lenses [data-lens="list"]')
            page.click('[data-cut="NC0351070>NC0343045"]')
            page.wait_for_function("window.__firstCall.drill?.listed === 61", timeout=20000)
            check(page.evaluate("document.querySelectorAll('#sheet .drillctl').length") == 77 and page.evaluate("window.__firstCall.drill.onView"),
                  "a drill started by hand keeps its row buttons through a strike and counts 61")
            page.click("[data-undo-cut]")
            page.wait_for_function("window.__firstCall.drill?.listed === 77", timeout=20000)
            check(True, "Undo puts the drill's count back to 77")
            page.click('.lenses [data-lens="tools"]')
            page.click("#drill-link")
            page.wait_for_function("/Link copied|Copy this link/.test(document.getElementById('drill-line').textContent)", timeout=10000)
            href = page.evaluate("navigator.clipboard.readText().catch(() => null)") or page.get_attribute("#drill-line a", "href")
            check(bool(href) and "drill=" in href and len(href) < 2000, f"Copy drill link gives a link ({len(href or '')} characters)")
            ctx.close()
            browser.close()
    finally:
        server.terminate()
    if bad:
        sys.exit(f"{len(bad)} failed")


if __name__ == "__main__":
    main()
