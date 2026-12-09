"""Pull the plug: the page answers with the network off, from web/sw.js's cache.

    python3 tools/check_offline.py [--port 8861]

Needs Playwright for Python, like tools/check_layout.py; it serves web/ itself and stops that server by PID.
tools/pages_rehearsal.py runs it again under /first-call/. What it checks:
- 1440 px: after one load the worker is active with the page's folder as its scope, and every same-origin
  request that load made is in its cache (so web/sw.js's FILES can't fall behind the page).
- Network off, reload: Asheboro is 77 water systems and 1,322,885 people, #proof shows a call_list_one run
  timed in this load, and #answer-status reads the network-off line. Rerun runs it again offline.
- Still offline, Greensboro: 78 water systems and 1,330,651 people. "Check every number" runs all 10 checks
  and they match, in under 2 s from the press. Network back: the line goes.
- A claims.json with one value edited by hand: that line says "differs" and the rest match.
- 360 px, online and then offline after a reload: the first call ends inside the first screen.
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
from playwright.sync_api import sync_playwright  # noqa: E402
import ui_reveal  # noqa: F401  (opens the tab or menu that holds a control before pressing it)

OFF = "Network off. Still answering: the graph and Relate are in this tab."
DONE = "document.body.dataset.stage === 'done' && /call_list_one/.test(document.getElementById('proof-run').textContent)"
# Every same-origin resource this load fetched that the worker's cache can't answer.
MISSING = """async () => {
  const urls = [location.href, ...performance.getEntriesByType('resource').map((e) => e.name)]
    .filter((u) => u.startsWith(location.origin) && !u.endsWith('/sw.js'));
  const miss = [];
  for (const u of new Set(urls)) if (!(await caches.match(u, { ignoreSearch: u === location.href }))) miss.push(u);
  return miss;
}"""
STRIP = """() => ({ head: document.getElementById('answer-head').textContent,
  status: document.getElementById('answer-status').textContent, run: document.getElementById('proof-run').textContent })"""


def worker_ready(page):
    # ready never settles with no registration, so give it 30 s.
    return page.evaluate("""Promise.race([new Promise((ok) => setTimeout(() => ok(false), 30000)),
      navigator.serviceWorker.ready.then((r) => r.scope === new URL('./', location.href).href)])""")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8861)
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
            page.goto(url)
            page.wait_for_function(DONE, timeout=60000)
            check(worker_ready(page), "1440 px: the worker is active, scoped to the page's folder")
            miss = page.evaluate(MISSING)
            check(not miss, f"1440 px: every same-origin request of the load is cached ({len(miss)} missing {miss[:3]})")

            ctx.set_offline(True)
            page.reload()
            page.wait_for_function(DONE, timeout=60000)
            s = page.evaluate(STRIP)
            check(s["head"] == "77 water systems · 1,322,885 people served", f"offline reload: {s['head']!r}")
            check(s["status"] == OFF, f"offline reload: #answer-status {s['status']!r}")
            check("ms of query time" in s["run"], f"offline reload: call_list_one timed in this load ({s['run']!r})")
            page.click("#proof-rerun")
            page.wait_for_function("/rerun just now; the same systems/.test(document.getElementById('proof-run').textContent)", timeout=30000)
            check(True, "offline: Rerun runs call_list_one again and gets the same systems")
            # Lab record (wave 10 B), still offline: lab.js and data/lab-record.json come from the worker's precache.
            t0 = time.time()
            page.click('.lenses [data-lens="lab"]')
            page.wait_for_function("document.querySelectorAll('.lab-lines li').length === 4", timeout=5000)
            secs = time.time() - t0
            check(secs < 1, f"offline: Lab record shows its four lines in {secs:.2f} s (under 1)")
            page.click('.lenses [data-lens="list"]')
            page.click("[data-strikeall]")
            page.wait_for_function("window.__firstCall.strikeAll", timeout=30000)
            check(page.inner_text("#strikeall-check") == "Each count matches rests_on, a separate statement.",
                  f"offline: Take each sale record away in turn runs and matches rests_on ({page.evaluate('window.__firstCall.strikeAll')})")
            # Trace it back (wave 5 T), still offline: Oak Island's upstream panel and one autoplay run.
            page.evaluate("""() => { const row = document.querySelector('#sheet [data-pwsid="NC0410020"]');
              const b = row.closest('.sys').querySelector('[data-buyers]'); if (b.getAttribute('aria-expanded') !== 'true') b.click();
              row.querySelector('.buyer').click(); }""")
            page.click('#sheet [data-pwsid="NC0410020"] [data-upstream]')
            page.click(".upstream [data-trace=play]", timeout=60000)
            page.wait_for_function("window.__firstCall.trace?.done && window.__firstCall.trace.ms != null", timeout=30000)
            t = page.evaluate("window.__firstCall.trace")
            check(t["n"] == 2 and t["samples"] == 9, f"offline: trace it back plays 609 to 2 in {t['samples']} samples ({t['ms']} ms)")

            page.click("#greensboro")
            page.wait_for_function("document.getElementById('answer-head').textContent.startsWith('78 ') && document.body.dataset.stage === 'done'", timeout=60000)
            s = page.evaluate(STRIP)
            check(s["head"] == "78 water systems · 1,330,651 people served", f"offline, Greensboro: {s['head']!r}")
            check(s["status"] == OFF, f"offline, Greensboro: #answer-status {s['status']!r}")
            # Check every number, still offline: web/claims.js and data/claims.json come from the worker's cache.
            page.click("#claims-open")
            t0 = time.time()
            page.click("#claims-run")
            page.wait_for_function("/ in all\\.$|Could not/.test(document.getElementById('claims-sum').textContent)", timeout=30000)
            secs, line = time.time() - t0, page.inner_text("#claims-sum")
            check(line.startswith("11 of 11 match,") and secs < 2, f"offline: Check every number says {line!r} in {secs:.2f} s (under 2)")
            ctx.set_offline(False)
            page.wait_for_function(f"document.getElementById('answer-status').textContent !== {OFF!r}", timeout=5000)
            check(True, "network back: the network-off line goes")
            ctx.close()

            # A hand-edited expected value shows "differs" (worker blocked, so the route serves the edited file).
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, service_workers="block")
            page = ctx.new_page()

            def edited(route):
                body = route.fetch().json()
                body["expect"]["river_only"] += 1
                route.fulfill(json=body)
            page.route("**/data/claims.json", edited)
            page.goto(url)
            page.wait_for_function(DONE, timeout=60000)
            page.click("#claims-open")
            page.click("#claims-run")
            page.wait_for_function("/ in all\\.$|Could not/.test(document.getElementById('claims-sum').textContent)", timeout=30000)
            bad = page.eval_on_selector_all("#claims-lines li.bad", "(ls) => ls.map((l) => l.textContent)")
            line = page.inner_text("#claims-sum")
            check(line.startswith("10 of 11 match, 1 differs") and len(bad) == 1 and bad[0].startswith("differs") and "11 systems from the river alone" in bad[0],
                  f"edited claims.json: {line!r}, the River only line differs {bad[:1]}")
            ctx.close()

            ctx = browser.new_context(viewport={"width": 360, "height": 800})
            page = ctx.new_page()
            page.goto(url)
            page.wait_for_function(DONE, timeout=60000)
            worker_ready(page)
            first = "document.querySelector('#sheet > .sys:first-child').getBoundingClientRect().bottom + scrollY"
            bottom = page.evaluate(first)
            # Wave 14: the people-served note adds one line on phones (see check_layout NOTE_PX), so the pin is 40 px lower.
            check(bottom <= 840, f"360 px online: first call ends at {bottom:.0f} of 800 px")
            ctx.set_offline(True)
            page.reload()
            page.wait_for_function(DONE, timeout=60000)
            s = page.evaluate(STRIP)
            bottom = page.evaluate(first)
            check(s["status"] == OFF and bottom <= 840, f"360 px offline: status line shown, first call ends at {bottom:.0f} of 800 px")
            ctx.close()
            browser.close()
    except Exception as e:  # a page that never answers offline times out here
        check(False, f"stopped: {str(e).splitlines()[0]}")
    finally:
        server.terminate()
        server.wait()
    print("offline checks " + ("passed" if not fails else f"FAILED: {len(fails)}"))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
