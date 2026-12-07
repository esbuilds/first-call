"""As EPA's records stood (wave 7 C) in Chrome: the date strip under Asheboro's list, every number on it checked.

    python3 tools/check_time.py [--port 8977]

Not part of `npm test`: it needs Playwright for Python and a Chromium (FIRST_CALL_CHROME, as check_tour.py).
It serves web/ on 127.0.0.1 itself, on a port it first checks is free, and stops that server by PID.

What it checks, at 1440x900 and again at 390x844:
- a cold load requests no time.js, time-worker.js or snapshots.json, and the section is one button until pressed;
- the press builds the worker's engine with no second graph.json or wasm request;
- at each file on the strip, the headline and both group counts equal what tests/fixtures/time_asheboro.json
  (the Python replay of the raw EPA rows) gives, worded here independently of web/time.js; "now" shows 77;
- the Johnston seller chip on Four Oaks at Jul 23, 2021, and Seven Lakes' activity chip;
- the line "Permanent purchase records only." and the run line's count of runs; with emergency connections on,
  the line says the replay leaves them out; nothing scrolls sideways at 390; no page error.
Screenshots of the open section go to a temp folder it prints, at both widths.
"""
import argparse
import glob
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
from datetime import date

from playwright.sync_api import sync_playwright
from check_layout import skip_story  # noqa: E402
import ui_reveal  # noqa: F401  (opens the tab or menu that holds a control before pressing it)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = json.load(open(os.path.join(ROOT, "tests/fixtures/time_asheboro.json")))
SNAPS = json.load(open(os.path.join(ROOT, "web/data/snapshots.json")))
DONE = "document.body.dataset.stage === 'done'"
HEAD = "(document.querySelector('#time-head')?.textContent || '')"
# After scrollIntoView, the element on top at the headline's corners and middle must be the headline itself
# (the call list's sticky column header covered it before .time got its own stacking layer).
ON_TOP = """(() => { const r = document.getElementById('time-head').getBoundingClientRect();
  return [[r.left + 4, r.top + 4], [r.left + r.width / 2, r.top + r.height / 2], [r.right - 4, r.top + 4]]
    .every(([x, y]) => document.elementFromPoint(x, y)?.closest('#time-head')); })()"""


def launch(p):
    paths = [os.environ.get("FIRST_CALL_CHROME")] + sorted(glob.glob(os.path.expanduser(
        "~/Library/Caches/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-*/chrome-headless-shell")), reverse=True)
    for path in paths:
        if path and os.path.exists(path):
            return p.chromium.launch(executable_path=path)
    return p.chromium.launch(channel="chrome")


def flat(s):
    return re.sub(r"\s+", " ", s).strip()


def day(iso):
    d = date.fromisoformat(iso)
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def expected(tag, year, lists=None):
    lists = lists or FIX["lists"]
    now, then = set(lists["now"]), set(lists[tag])
    a, b, j, l = len(then), len(now), len(now - then), len(then - now)
    if not j and not l:
        return f"The same {a} systems as the records stood in {year} and now.", 0, 0
    moved = " and ".join(x for x in (j and f"{j} joined", l and f"{l} left") if x)
    if a == b:
        return f"{a} systems as the records stood in {year}, and {b} now, but not the same {a}: {moved}.", j, l
    return f"{a} systems as the records stood in {year}, {b} now: {moved}.", j, l


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8977)
    args = ap.parse_args()
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    in_use = probe.connect_ex(("127.0.0.1", args.port)) == 0
    probe.close()
    if in_use:
        sys.exit(f"Port {args.port} is in use. Pass --port with a free one.")
    server = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", os.path.join(ROOT, "web"), str(args.port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{args.port}/"
    shots = tempfile.mkdtemp(prefix="check-time-")
    failures = []

    def check(ok, text):
        print(("ok    " if ok else "FAIL  ") + text, flush=True)
        if not ok:
            failures.append(text)

    def press(page):
        page.locator("[data-time]").click()
        page.wait_for_function(f"/systems/.test({HEAD}) || /Could not/.test(document.querySelector('#time-out').textContent)", timeout=60000)

    def other(page, base, label, start, errors):
        """A storm box or a pin: now equals the page's own list on the sheet, and each file reads as its run says."""
        page.goto(f"{base}?start={start}")
        skip = page.get_by_role("button", name="Skip to the full list")
        page.wait_for_function("window.__firstCall && window.__firstCall.view", timeout=60000)
        if skip.is_visible():
            skip.click()
        page.wait_for_function(DONE, timeout=60000)
        press(page)
        t = page.evaluate("window.__firstCall.time")
        sheet = set(page.evaluate("[...document.querySelectorAll('#sheet [data-pwsid]')].map((li) => li.dataset.pwsid)"))
        check(t["kind"] == label.split(",")[0].split()[0] and set(t["now"]) == sheet and len(sheet) > 0,
              f"{label}: now in the time engine is the page's own list ({len(t['now'])} and {len(sheet)} systems)")
        lists = {f["tag"]: [] for f in SNAPS["snapshots"]}
        for f in SNAPS["snapshots"]:  # the run's list at a file: now, less those that joined since, plus those that left
            d = t["diff"][f["tag"]]
            lists[f["tag"]] = sorted((set(t["now"]) - set(d["joined"])) | set(d["left"]))
            check(len(lists[f["tag"]]) == t["lists"][f["tag"]], f"{label}, {day(f['date'])}: the diff accounts for the run's {t['lists'][f['tag']]} systems")
        lists["now"] = t["now"]
        for i, f in enumerate(SNAPS["snapshots"]):
            at(page, i)
            want, j, l = expected(f["tag"], f["date"][:4], lists)
            got = flat(page.locator("#time-head").inner_text())
            groups = {g: len(page.locator(f'[data-group="{g}"] + ul li').all()) for g in ("joined", "left")}
            chips = page.locator("#time-diff .tchip").all_inner_texts()
            check(got == want and groups == {"joined": j, "left": l} and not any(c.startswith("No chain") for c in chips),
                  f"{label}, {day(f['date'])}: {got!r}, groups {groups}")
        page.evaluate("document.querySelector('#time-at').scrollIntoView({block: 'center'})")
        page.screenshot(path=os.path.join(shots, f"time-{label.split(',')[0].replace(' ', '-')}.png"))

    def at(page, i):
        page.evaluate(f"(() => {{ const r = document.querySelector('#time-at'); r.value = {i}; r.dispatchEvent(new Event('input')); }})()")

    try:
        with sync_playwright() as p:
            browser = launch(p)
            for w, h in ((1440, 900), (390, 844)):
                ctx = browser.new_context(viewport={"width": w, "height": h}, service_workers="block")
                page = ctx.new_page()
                page.set_default_timeout(15000)
                errors, urls = [], []
                page.on("pageerror", lambda e: errors.append(str(e)[:200]))
                page.on("request", lambda r: urls.append(r.url))
                page.goto(base)
                skip_story(page)
                page.wait_for_function(DONE, timeout=60000)
                check(not any(re.search(r"/(time\.js|time-worker\.js|snapshots\.json)$", u) for u in urls),
                      f"{w}: cold load requests no time.js, time-worker.js or snapshots.json")
                page.click('.lenses [data-lens="time"]')  # since wave 7 F the section is the Then and now tab
                box = page.locator("#time")
                check(box.is_visible() and not page.locator("#time-out").is_visible()
                      and flat(box.inner_text()) == "Go back to 2021 and compare", f"{w}: the section is one button until pressed")
                n_graph, n_wasm = sum(u.endswith("graph.json") for u in urls), sum(u.endswith("relate_bg.wasm") for u in urls)
                press(page)
                check(sum(u.endswith("graph.json") for u in urls) == n_graph and sum(u.endswith("relate_bg.wasm") for u in urls) == n_wasm,
                      f"{w}: the worker's engine is built with no second graph.json or wasm request")
                files = SNAPS["snapshots"]
                labels = [flat(t) for t in page.locator(".tlabels span").all_inner_texts()]
                check(labels == [day(f["date"]) for f in files] + ["now"], f"{w}: the strip reads each file's own date ({labels})")
                for i, f in enumerate(files):
                    at(page, i)
                    want, j, l = expected(f["tag"], f["date"][:4])
                    got = flat(page.locator("#time-head").inner_text())
                    check(got == want, f"{w}, {day(f['date'])}: {got!r}")
                    groups = {g: len(page.locator(f'[data-group="{g}"] + ul li').all()) for g in ("joined", "left")}
                    check(groups == {"joined": j, "left": l}, f"{w}, {day(f['date'])}: {j} not on the list then, {l} on it then and not now ({groups})")
                    heads = " ".join(page.locator(".thead").all_inner_texts())
                    check(all(f"({n})" in heads for n in (j, l) if n), f"{w}, {day(f['date'])}: group counts shown ({flat(heads)!r})")
                at(page, 0)
                if w == 1440:
                    for target in ("#time", "#time-head"):
                        page.eval_on_selector(target, "(e) => e.scrollIntoView({ block: 'start' })")
                        check(page.evaluate(ON_TOP), f"{w}: {target} scrolled to the top of the pane, the headline shows above the sticky header")
                four = flat(page.locator('#time-diff li[data-pwsid="NC0351035"] .tchip').inner_text())
                check(four == "EPA's records name JOHNSTON CO-WEST as the seller now; as they stood on Jul 23, 2021, JOHNSTON CO-EAST.",
                      f"{w}: Four Oaks' chip names both sellers ({four!r})")
                seven = flat(page.locator('#time-diff li[data-pwsid="NC0363117"] .tchip').inner_text())
                check(seven == "Active in EPA's records as they stood on Jul 23, 2021, inactive now.", f"{w}: Seven Lakes' chip ({seven!r})")
                page.evaluate("document.querySelector('#time-at').scrollIntoView({block: 'center'})")
                page.screenshot(path=os.path.join(shots, f"time-{w}.png"))
                at(page, len(files))
                now = flat(page.locator("#time-head").inner_text())
                check(now == f"{len(FIX['lists']['now'])} systems as EPA's records stand now (fetched Nov 13, 2026).", f"{w}, now: {now!r}")
                perm = flat(page.locator("#time-perm").inner_text())
                check(perm.startswith("Permanent purchase records only. Rivers and intakes"), f"{w}: permanent records line ({perm[:60]!r})")
                runs = flat(page.locator("#time-run").inner_text())
                check(re.match(rf"Relate ran the call list once per file, {len(files) + 1} runs in \d+ ms", runs) is not None, f"{w}: {runs!r}")
                check(not re.search(r"renumber|dropped|removed|error|wrong", flat(box.inner_text()), re.I), f"{w}: no banned word in the section")
                fit = page.evaluate("document.documentElement.scrollWidth")
                check(fit <= w, f"{w}: no sideways scroll ({fit} px)")
                if w == 1440:
                    # A struck sale: the sheet shows another list, so the replay waits for Undo, then comes back as it was.
                    head = flat(page.locator("#time-head").inner_text())
                    cut = page.evaluate("(() => { const c = document.querySelector('[data-cut]'); c.click(); return c.dataset.cut; })()")
                    page.wait_for_function("!document.getElementById('strike-line').hidden && document.getElementById('time').dataset.struck === '1'")
                    btn = page.locator("[data-time]")
                    struck = (btn.is_disabled(), flat(btn.inner_text()), page.locator("#time-out").is_visible())
                    page.locator("[data-undo-cut]:visible").first.click()  # wave 12: the caption's Undo while it states the strike
                    page.wait_for_function("document.getElementById('strike-line').hidden")
                    back = (btn.is_disabled(), flat(btn.inner_text()), page.locator("#time-out").is_visible(), flat(page.locator("#time-head").inner_text()))
                    check(struck == (True, "Undo the strike to go back to 2021", False)
                          and back == (False, "Go back to 2021 and compare", True, head),
                          f"{w}: with {cut} struck the button waits for Undo and the replay folds; Undo brings it back ({struck}, {back[:3]})")
                    page.locator("#emergency").check()
                    page.wait_for_function("document.getElementById('time-out').hidden", timeout=30000)
                    page.wait_for_function(DONE, timeout=60000)
                    press(page)
                    perm = flat(page.locator("#time-perm").inner_text())
                    check(perm.startswith("Permanent purchase records only: this replay leaves out the emergency connections"),
                          f"{w}, emergency on: the line says so ({perm[:80]!r})")
                if w == 1440:
                    for label, start in (("storm box", "box:35.5,-80.3,36.4,-78.8"), ("pin, Greensboro", "pin:36.08587,-79.79704")):
                        other(page, base, label, start, errors)
                check(not errors, f"{w}: no page error ({errors})")
                ctx.close()
            browser.close()
    finally:
        server.terminate()
        server.wait()
    print(f"\nscreenshots in {shots}")
    if failures:
        print(f"{len(failures)} failed")
        sys.exit(1)
    print("all time checks passed")


if __name__ == "__main__":
    main()
