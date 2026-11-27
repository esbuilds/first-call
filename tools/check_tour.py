"""The guided tour in headless Chrome: six Next presses after the Asheboro story, at two widths.

    python3 tools/check_tour.py [--port 8762] [--shots DIR]

Not part of `npm test`: it needs Playwright for Python (`pip install playwright`) and a Chromium.
It serves web/ on 127.0.0.1 itself, on a port it first checks is free, and stops that server by PID.
Set FIRST_CALL_CHROME to a Chrome or headless-shell binary if Playwright's own browser is not installed.

What it checks, at 1440x900 and 390x844:
- the story finishes and a Next button appears in the caption card;
- each press lands on its stop: 1 of 6 the Cypher drawer on call_list_one; 2 the Plan tree; 3 Oak
  Island's path in view; 4 "609 permitted outfalls upstream"; 5 Raleigh with "No path"; 6 the storm
  header "STORM MODE: 29 STARTING POINTS";
- the sixth press reads "Start over" and brings back the finished Asheboro list;
- ?tour=1 starts at stop 1 on its own (1440 px only);
- the Next button is on screen after every stop (on a phone, stop 3 used to scroll it away);
- no console error and no page error at any step;
- the flow clock: Sanford 110 h, then 285 h at July 10, 2026 flows; a new start recomputes; storm keeps mean flow;
- the communication drill: own acknowledgments only, reload restores, new revision reopens, export, end, import, drawer.
At 1440 px each stop is saved as a PNG in --shots (default: a folder under the scratchpad).
"""
import argparse
import glob
import os
import socket
import subprocess
import sys

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SHOTS = "/private/tmp/claude-501/-Users-ericsiegel-Desktop-Projects-first-call/f812e885-bd7e-4c08-8bdc-7668fc0c5906/scratchpad/tour-shots"

WIDTHS = [(1440, 900), (390, 844)]

# Reads the state of the page at one stop. Each returns a dict the checks below read.
STATE = """() => {
  const txt = (id) => (document.getElementById(id)?.textContent || '').replace(/\\s+/g, ' ').trim();
  const r = document.querySelector('#sheet [data-pwsid="NC0410020"] .trail')?.getBoundingClientRect();
  const h = document.querySelector('.incident h2');
  const nb = document.querySelector('#caption [data-tour-next]')?.getBoundingClientRect();
  return {
    nextInView: !!nb && nb.top >= 0 && nb.bottom <= innerHeight && nb.width > 0,
    count: document.querySelector('#caption .tour-count')?.textContent.trim() ?? null,
    button: document.querySelector('#caption [data-tour-next]')?.textContent.trim() ?? null,
    line: document.querySelector('#caption .tour-line')?.textContent.trim() ?? null,
    drawerOpen: document.getElementById('cypher').open,
    qtitle: txt('qtitle'),
    planOps: document.querySelectorAll('#qplan .op').length,
    planVisible: !document.getElementById('qplan').hidden,
    trailInView: !!r && r.bottom > 0 && r.top < innerHeight && r.width > 0,
    upstream: txt('caption').match(/\\d[\\d,]* permitted outfalls upstream/) ?? null,
    upstreamPanel: document.querySelector('.upstream b')?.textContent.trim() ?? null,
    checkout: txt('checkout'),
    head: h ? h.textContent.trim() : null,
    stage: document.body.dataset.stage,
    scrollX: document.documentElement.scrollWidth - innerWidth,
  };
}"""

# Installed before the page's own scripts: records when the headline is first visible and uncovered, and each
# distinct #answer-status text in order.
ANSWER_WATCH = """
window.__answerT = { states: [] };
const look = () => {
  const T = window.__answerT, h = document.getElementById('answer-head'), s = document.getElementById('answer-status');
  if (h && T.head == null && /\\d/.test(h.textContent)) {
    const r = h.getBoundingClientRect();
    const hit = r.width > 0 && r.bottom <= innerHeight && document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (hit && h.contains(hit)) { T.head = performance.now(); T.text = h.textContent; }
  }
  const st = s ? s.textContent : '';
  if (st && T.states[T.states.length - 1] !== st) T.states.push(st);
  T.final = st;
  if (T.checked == null && st.startsWith('Checked')) T.checked = performance.now();
  const stage = document.body && document.body.dataset.stage;
  if (stage === 'radius' && T.story == null) T.story = performance.now();
  if (stage === 'done' && T.done == null) T.done = performance.now();
};
new MutationObserver(look).observe(document, { subtree: true, childList: true, characterData: true, attributes: true });
"""

EXPECT = [
    ("1 of 6", "call_list_one", "The whole call list comes from one Cypher statement"),
    ("2 of 6", None, "The Plan tab shows the steps the engine runs"),
    ("3 of 6", None, "Oak Island is downstream of this outfall and buys water from Brunswick County."),
    ("4 of 6", None, "Walking upstream from Oak Island's tap"),
    ("5 of 6", None, "Raleigh has no path from this outfall"),
    ("6 of 6", None, "Storm mode: the major outfalls in this upper-basin box"),
]


def launch(p):
    paths = [os.environ.get("FIRST_CALL_CHROME")] + sorted(glob.glob(os.path.expanduser(
        "~/Library/Caches/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-*/chrome-headless-shell")), reverse=True)
    for path in paths:
        if path and os.path.exists(path):
            return p.chromium.launch(executable_path=path)
    try:
        return p.chromium.launch()
    except Exception:
        return p.chromium.launch(channel="chrome")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8762)
    ap.add_argument("--shots", default=DEFAULT_SHOTS)
    args = ap.parse_args()
    os.makedirs(args.shots, exist_ok=True)

    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    in_use = probe.connect_ex(("127.0.0.1", args.port)) == 0
    probe.close()
    if in_use:
        sys.exit(f"Port {args.port} is in use. Pass --port with a free one.")
    server = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", os.path.join(ROOT, "web"), str(args.port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{args.port}/"
    failures = []

    def check(ok, text):
        print(("ok    " if ok else "FAIL  ") + text)
        if not ok:
            failures.append(text)

    def near(state, expect_count, label):
        check(state["count"] == expect_count, f"{label}: progress reads {expect_count!r} (got {state['count']!r})")

    try:
        with sync_playwright() as p:
            browser = launch(p)
            # The saved answer: a fresh context (no cache) per width. The headline must be on screen and not covered
            # (elementFromPoint at its centre is the headline) within 2 s of navigation, and #answer-status must pass
            # Saved, Rechecking, Checked in that order. Times are performance.now(), ms since navigation start.
            for width, height in WIDTHS:
                tag = "desk" if width >= 1000 else "phone"
                errors = []
                ctx = browser.new_context(viewport={"width": width, "height": height})
                page = ctx.new_page()
                page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
                page.add_init_script(ANSWER_WATCH)
                page.goto(base)
                page.wait_for_function("window.__answerT && window.__answerT.checked && window.__answerT.done", timeout=60000)
                t = page.evaluate("window.__answerT")
                check(t["done"] - t["story"] <= 10000, f"{tag}: the story's beats finish inside 10 s at default pace ({t['done'] - t['story']:.0f} ms, done {t['done']:.0f} ms after navigation)")
                states = [s.split(",")[0].split(":")[0] for s in t["states"]]
                check(t.get("head") is not None and t["head"] <= 2000, f"{tag}: headline {t.get('text')!r} visible {t.get('head', 0):.0f} ms after navigation (cold)")
                check(states == ["Saved answer", "Rechecking in your browser", "Checked in your browser"], f"{tag}: answer status goes Saved, Rechecking, Checked ({states})")
                check(t["final"] == "Checked in your browser: same 77 systems", f"{tag}: {t['final']!r}")
                check(not errors, f"{tag}: saved answer load has no page errors {errors[:3]}")
                print(f"      {tag}: click-to-answer {t['head']:.0f} ms, click-to-checked {t['checked']:.0f} ms")
                ctx.close()

            for width, height in WIDTHS:
                tag = "desk" if width >= 1000 else "phone"
                errors = []
                page = browser.new_page(viewport={"width": width, "height": height})
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
                page.goto(base)
                page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
                check(page.locator("#caption [data-tour-next]").text_content() == "Next", f"{tag}: the finished story shows a Next button")
                check(page.locator("#caption .tour-count").count() == 0, f"{tag}: no progress before the first press")

                for i, (count, drawer, line) in enumerate(EXPECT, start=1):
                    page.click("#caption [data-tour-next]")
                    page.wait_for_function("(b => b && !b.disabled)(document.querySelector('#caption [data-tour-next]'))", timeout=90000)
                    page.wait_for_timeout(300)
                    s = page.evaluate(STATE)
                    near(s, count, f"{tag} stop {i}")
                    check(s["line"] is not None and line in s["line"], f"{tag} stop {i}: caption line is the stop's")
                    if i == 1:
                        check(s["drawerOpen"] and "call_list_one" in s["qtitle"], f"{tag} stop 1: drawer open on call_list_one ({s['qtitle']!r})")
                    if i == 2:
                        check(s["planVisible"] and s["planOps"] > 0, f"{tag} stop 2: Plan tree present ({s['planOps']} operators)")
                    if i == 3:
                        check(s["trailInView"], f"{tag} stop 3: Oak Island's path is in view")
                        src = page.evaluate("""() => { const t = document.querySelector('#sheet [data-pwsid="NC0410020"] .trail');
                          const a = t && t.querySelector('.source a');
                          return { steps: t ? [...t.children].map((li) => li.firstChild.textContent.trim()) : [], href: a && a.href,
                                   text: t && t.querySelector('.source') ? t.querySelector('.source').textContent : null }; }""")
                        check(src["steps"][-2:] == ["Operated by BRUNSWICK COUNTY WATER SYSTEM (NC0410045)", "Sold to OAK ISLAND, TOWN OF (NC0410020)"]
                              and "river km to the intake" in src["steps"][1], f"{tag} stop 3: the path runs river, Brunswick County's intake, then the sale {src['steps']}")
                        check(src["href"] == "https://www.ncwater.org/wudc/app/lwsp/report.php?pwsid=04-10-020&year=2025"
                              and '"Town of Oak Island contract with Brunswick County to supply all water needs."' in (src["text"] or ""),
                              f"{tag} stop 3: the sale's source is Oak Island's 2025 LWSP with its sentence ({src['text']!r})")
                    if i == 4:
                        check(s["upstreamPanel"] is not None and s["upstreamPanel"].startswith("609 permitted outfalls upstream"),
                              f"{tag} stop 4: 609 permitted outfalls upstream ({s['upstreamPanel']!r})")
                    if i == 5:
                        check("no path" in s["checkout"].lower() and "raleigh" in s["checkout"].lower(), f"{tag} stop 5: Raleigh shows no path ({s['checkout'][:80]!r})")
                    if i == 6:
                        check((s["head"] or "").upper() == "STORM MODE: 29 STARTING POINTS", f"{tag} stop 6: header {s['head']!r}")
                    check(s["scrollX"] <= 0, f"{tag} stop {i}: no sideways scroll")
                    check(s["nextInView"], f"{tag} stop {i}: the Next button is on screen")
                    if width >= 1000:
                        page.screenshot(path=os.path.join(args.shots, f"stop-{i}.png"))
                    print(f"      {tag} stop {i}: {count}  button={s['button']!r}")

                page.click("#caption [data-tour-next]")
                page.wait_for_function("(b => b && !b.disabled)(document.querySelector('#caption [data-tour-next]'))", timeout=90000)
                page.wait_for_timeout(300)
                s = page.evaluate(STATE)
                check(s["button"] == "Start over" or s["button"] == "Next", f"{tag}: button after stop 6 reads {s['button']!r}")
                check(s["head"] is not None and "ASHEBORO" in s["head"].upper(), f"{tag}: the sixth press brings back the Asheboro list ({s['head']!r})")
                check(s["stage"] == "done", f"{tag}: back to the finished state")
                check(page.locator("#caption .tour-count").count() == 0 and s["button"] == "Next", f"{tag}: after Start over the strip reads Next, with no progress")
                check(not errors, f"{tag}: no console or page errors {errors[:3]}")
                page.close()

            # #proof: with no click, the pattern (FLOWS_TO and BUYS_FROM), rows and ms are on screen above the fold;
            # Rerun runs the statement again in the tab; the full Cypher is one click away in the drawer.
            for width, height in WIDTHS:
                tag = "desk" if width >= 1000 else "phone"
                errors = []
                page = browser.new_page(viewport={"width": width, "height": height})
                page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
                page.goto(base)
                page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
                p = page.evaluate("""() => { const b = document.getElementById('proof'), r = b.getBoundingClientRect();
                  return { inView: !b.hidden && r.top >= 0 && r.bottom <= innerHeight, text: b.innerText.replace(/\\s+/g, ' '),
                           scrollX: document.documentElement.scrollWidth - innerWidth }; }""")
                check(p["inView"], f"{tag} proof: the Relate box is above the fold with no click")
                check("(:Outfall)-[:DISCHARGES_TO]->(:Seg)-[:FLOWS_TO]->{0,200}(:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(:Utility)<-[:BUYS_FROM]-{0,3}(:Utility)" in p["text"]
                      and "call_list_one, max_sales 3: 77 rows in " in p["text"] and " ms of query time" in p["text"], f"{tag} proof: {p['text'][:160]!r}")
                check(p["scrollX"] <= 0, f"{tag} proof: no sideways scroll")
                page.click("#proof-rerun")
                page.wait_for_function("document.getElementById('proof-run').textContent.includes('rerun just now')", timeout=30000)
                line = page.locator("#proof-run").text_content()
                check(line.startswith("call_list_one, max_sales 3: 77 rows in ") and line.endswith("rerun just now; the same systems as the list."), f"{tag} proof: Rerun {line!r}")
                page.click("#proof [data-q='river']")
                page.wait_for_function("document.getElementById('cypher').open", timeout=10000)
                check("call_list_one" in page.locator("#qtitle").text_content() and page.locator("#qtext").text_content().startswith("// pattern: "),
                      f"{tag} proof: one click opens the full statement in the drawer")
                check(not errors, f"{tag} proof: no page errors {errors[:3]}")
                page.close()

            # #sales-mode: River only reruns the list with 0 sales hops, no reload; Include water sales brings the 77 back
            # in one wave per hop with the notice bar. Reduced motion: no waves, the finished list at once.
            for width, height in WIDTHS:
                tag = "desk" if width >= 1000 else "phone"
                errors = []
                page = browser.new_page(viewport={"width": width, "height": height})
                page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
                page.goto(base + "?start=NC0026123001")
                page.click("[data-skip]", timeout=30000)
                page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
                page.evaluate("window.__noReload = 1")
                page.click("#sales-mode label:has-text('River only')")
                page.wait_for_function("document.getElementById('answer-head').textContent.startsWith('10 ') && document.body.dataset.stage === 'done'", timeout=30000)
                rows = page.evaluate("[document.querySelectorAll('#sheet .sys').length, document.querySelectorAll('#sheet .buyers li').length]")
                line = page.locator("#sales-line").text_content()
                check(rows == [10, 0] and page.evaluate("window.__noReload") == 1, f"{tag} sales mode: River only lists 10 systems and no buyers, no reload ({rows})")
                check(line == "River only: 10 systems. With water sales: 77.", f"{tag} sales mode: {line!r}")
                check(page.locator("#answer-status").text_content() == "", f"{tag} sales mode: the saved-answer status is quiet on another question")
                page.evaluate("""() => { window.__waves = []; new MutationObserver(() => {
                    const w = document.querySelector('#caption [data-count="wave"]')?.textContent;
                    if (w && w.startsWith('Sales') && window.__waves.at(-1) !== w) window.__waves.push(w);
                  }).observe(document.getElementById('caption'), { subtree: true, childList: true, characterData: true }); }""")
                page.click("#sales-mode label:has-text('Include water sales')")
                page.wait_for_function("document.getElementById('answer-head').textContent.startsWith('77 ') && document.body.dataset.stage === 'done'", timeout=30000)
                rows = page.evaluate("document.querySelectorAll('#sheet .sys').length + document.querySelectorAll('#sheet .buyers li').length")
                waves = page.evaluate("window.__waves")
                key = page.locator("#caption .splitkey").text_content() if page.locator("#caption .splitkey").count() else None
                check(rows == 77, f"{tag} sales mode: Include water sales lists 77 again ({rows})")
                check(waves == ["Sales, 1 deep: 40 more systems", "Sales, 2 deep: 25 more systems", "Sales, 3 deep: 2 more systems"], f"{tag} sales mode: buyers arrive one sales hop at a time {waves}")
                check(key == "10 in the notice67 more through sales", f"{tag} sales mode: the bar reads 10 in the notice / 67 more through sales ({key!r})")
                check(page.locator("#answer-status").text_content() == "Checked in your browser: same 77 systems", f"{tag} sales mode: back on the saved question, the status is Checked again")
                check(not errors, f"{tag} sales mode: no page errors {errors[:3]}")
                page.close()
            page = browser.new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
            page.goto(base + "?start=NC0026123001")
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            page.click("#sales-mode label:has-text('River only')")
            page.wait_for_function("document.getElementById('answer-head').textContent.startsWith('10 ') && document.body.dataset.stage === 'done'", timeout=30000)
            t0 = page.evaluate("performance.now()")
            page.click("#sales-mode label:has-text('Include water sales')")
            page.wait_for_function("document.getElementById('answer-head').textContent.startsWith('77 ') && document.body.dataset.stage === 'done'", timeout=30000)
            ms = page.evaluate("performance.now()") - t0
            check(ms < 1000, f"reduced motion: Include water sales is back to 77 in {ms:.0f} ms, no waves")
            # The tour walks the full list: Next from River only switches back to Include water sales first.
            page.click("#sales-mode label:has-text('River only')")
            page.wait_for_function("document.getElementById('answer-head').textContent.startsWith('10 ') && document.body.dataset.stage === 'done'", timeout=30000)
            page.click("#caption [data-tour-next]")
            page.wait_for_function("document.querySelector('#caption .tour-count')?.textContent.trim() === '1 of 6'", timeout=60000)
            got = page.evaluate("[document.querySelector('#sales-mode input:checked').value, document.getElementById('answer-head').textContent]")
            check(got[0] == "3" and got[1].startswith("77 "), f"tour from River only: Include water sales is back on and the list is 77 at stop 1 ({got})")
            page.close()

            # ?tour=1 starts at stop 1 by itself, and nothing else on load does.
            errors = []
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
            page.goto(base + "?tour=1")
            page.wait_for_function("document.querySelector('#caption .tour-count')?.textContent.trim() === '1 of 6'", timeout=60000)
            check("call_list_one" in page.evaluate(STATE)["qtitle"], "?tour=1: starts at stop 1 on its own")
            ms = page.evaluate("performance.now()")
            check(ms <= 4000 and page.locator("#sheet .sys").count() == 10, f"?tour=1: the finished list (10 river rows) and stop 1 in {ms:.0f} ms, no story first")
            page.close()
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
            page.goto(base)
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            page.wait_for_timeout(1500)
            check(page.locator("#caption .tour-count").count() == 0, "no ?tour=1: the page waits for a press")
            check(not errors, f"?tour=1 and plain load: no errors {errors[:3]}")
            page.close()

            # Per-start state must not survive a new start or the emergency toggle (found in review, 2026-11-21).
            errors = []
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
            page.goto(base + "?start=NC0026123001")
            page.click("[data-skip]", timeout=30000)
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            page.click("#caption [data-tour-next]")
            page.wait_for_function("document.querySelector('#caption .tour-count')?.textContent.trim() === '1 of 6'", timeout=60000)
            page.click("#asheboro")
            page.wait_for_selector("[data-skip]", timeout=30000)
            page.click("[data-skip]")
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            page.wait_for_timeout(800)
            check(page.locator("#caption .tour-count").count() == 0 and page.evaluate("!document.getElementById('caption').hasAttribute('data-tour')"),
                  "a new start mid-tour resets the tour (no progress, the start's own caption line shows)")
            page.wait_for_function("/The same 77 systems/.test(document.getElementById('sheetsub').textContent)", timeout=30000)
            page.click('#caption [data-q="river"]')
            page.wait_for_function("document.getElementById('cypher').open")
            page.click('.qview [data-view="edit"]')
            before = page.input_value("#qedit-params")
            page.check("#emergency")
            page.wait_for_function("document.body.dataset.stage === 'done' && /114/.test(document.getElementById('caption').textContent)", timeout=60000)
            page.wait_for_timeout(800)
            check("The same 77 systems" not in page.locator("#sheetsub").text_content(),
                  "with emergency connections on, the permanent-sales zone line is gone (the list is 114)")
            page.click('.qview [data-view="edit"]')
            after = page.input_value("#qedit-params")
            check('"include_emergency": false' in before and '"include_emergency": true' in after,
                  "the Edit tab reloads the current params after the toggle")
            check(not errors, f"per-start state checks: no errors {errors[:3]}")
            page.close()

            # The flow clock: "Hours at" July 10, 2026 flows puts Sanford at 285 h (110 at mean flow), and a new
            # start recomputes it rather than keeping the last start's hours.
            errors = []
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
            page.goto(base + "?start=NC0026123001")
            page.click("[data-skip]", timeout=30000)
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            cell = "document.querySelector('[data-pwsid=\"NC0353010\"] > .rowline > [class^=clock-]').innerText"
            check(page.evaluate(cell) == "110 h", f"flow: Sanford at mean flow reads 110 h ({page.evaluate(cell)!r})")
            page.select_option("#flow", "2026-07-10")
            page.wait_for_function("window.__firstCall.flow && window.__firstCall.flow.NC0353010", timeout=30000)
            check(page.evaluate(cell) == "285 h", f"flow: Sanford at July 10 flows reads 285 h ({page.evaluate(cell)!r})")
            check("about July" in page.inner_text("#flowline"), "flow: the line dates the arrival")
            page.click("#greensboro")
            page.wait_for_function("document.body.dataset.stage === 'done' && /PITTSBORO/.test(document.getElementById('flowline').textContent)", timeout=90000)
            check(page.evaluate("Object.keys(window.__firstCall.flow).length") == 10, "flow: the Greensboro start gets its own flow hours")
            # Live: USGS and the NWS answered from the saved responses in tests/fixtures/nwps, so this needs no network.
            fx = os.path.join(ROOT, "tests", "fixtures", "nwps")
            def nws(route):
                lid = route.request.url.split("/")[-2]
                route.fulfill(path=os.path.join(fx, f"{'RMSN7' if lid in ('HRMN7', 'RMSN7') else 'LLLN7'}-stageflow-2026-11-25.json"),
                              headers={"access-control-allow-origin": "*", "content-type": "application/json"})
            page.route("https://api.water.noaa.gov/**", nws)
            page.route("https://waterservices.usgs.gov/**", lambda route: route.fulfill(path=os.path.join(fx, "usgs-iv-2026-11-25.json"),
                       headers={"access-control-allow-origin": "*", "content-type": "application/json"}))
            page.goto(base + "?start=NC0026123001")
            page.click("[data-skip]", timeout=30000)
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            page.select_option("#flow", "live")
            page.wait_for_function("window.__firstCall.live && window.__firstCall.flow", timeout=30000)
            check(page.evaluate("window.__firstCall.live.withForecast") == 9 and "NWS forecast" in page.inner_text("#flowline"),
                  f"flow: live reads USGS today and the NWS forecast ({page.inner_text('#flowline')[:90]!r})")
            check(page.locator(".gauge-icon").count() == 11 and page.locator(".gauge-icon.used").count() >= 3,
                  f"flow: the 11 gauges are on the map, the ones this list's clock uses filled ({page.locator('.gauge-icon.used').count()})")
            page.select_option("#flow", "2026-11-24")
            page.wait_for_function("!window.__firstCall.live && window.__firstCall.flow", timeout=30000)
            check(page.evaluate(cell) == "241 h", f"flow: after live, November 24 reads 241 h again, so the forecast readings were cleared ({page.evaluate(cell)!r})")
            page.select_option("#flow", "")
            page.wait_for_timeout(500)
            check(page.locator(".gauge-icon").count() == 0, "flow: at mean flow the gauges leave the map")
            # Race (review 2026-11-26): pick live, then November 24 while USGS hasn't answered yet. The late answer
            # must not write forecast readings under November 24 or put the live line on screen.
            page.unroute("https://waterservices.usgs.gov/**")
            held = []
            page.route("https://waterservices.usgs.gov/**", lambda route: held.append(route))
            page.reload()
            page.click("[data-skip]", timeout=30000)
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            page.select_option("#flow", "live")
            for _ in range(200):
                if held:
                    break
                page.wait_for_timeout(50)
            page.select_option("#flow", "2026-11-24")
            page.wait_for_timeout(300)
            held[0].fulfill(path=os.path.join(fx, "usgs-iv-2026-11-25.json"),
                            headers={"access-control-allow-origin": "*", "content-type": "application/json"})
            page.wait_for_function("!window.__firstCall.live && window.__firstCall.flow && /November 24/.test(document.getElementById('flowline').textContent)", timeout=30000)
            page.wait_for_timeout(1500)
            check(page.evaluate(cell) == "241 h" and "NWS" not in page.inner_text("#flowline") and not page.evaluate("window.__firstCall.live"),
                  f"flow: a live answer that lands after November 24 was picked changes nothing ({page.evaluate(cell)!r}, {page.inner_text('#flowline')[:60]!r})")
            # A tab left open: within the hour a re-pick of live reuses the fetch; two hours on, it fetches again.
            page.unroute("https://waterservices.usgs.gov/**")
            usgs_hits = []
            def usgs(route):
                usgs_hits.append(1)
                route.fulfill(path=os.path.join(fx, "usgs-iv-2026-11-25.json"), headers={"access-control-allow-origin": "*", "content-type": "application/json"})
            page.route("https://waterservices.usgs.gov/**", usgs)
            live_on = "window.__firstCall.live && window.__firstCall.flow"
            page.select_option("#flow", "live")
            page.wait_for_function(live_on, timeout=30000)
            page.select_option("#flow", "")
            page.wait_for_function("!window.__firstCall.live", timeout=30000)
            page.select_option("#flow", "live")
            page.wait_for_function(live_on, timeout=30000)
            check(len(usgs_hits) == 0, f"flow: within the hour, picking live again reuses the fetch ({len(usgs_hits)} USGS requests)")
            page.select_option("#flow", "")
            page.wait_for_function("!window.__firstCall.live", timeout=30000)
            page.evaluate("(() => { const now = Date.now; Date.now = () => now() + 2 * 3600e3; })()")
            page.select_option("#flow", "live")
            page.wait_for_function(live_on, timeout=30000)
            check(len(usgs_hits) == 1, f"flow: two hours later, picking live fetches again ({len(usgs_hits)} USGS requests)")
            page.unroute("https://waterservices.usgs.gov/**")
            page.route("https://waterservices.usgs.gov/**", lambda route: route.fulfill(status=503, body="", headers={"access-control-allow-origin": "*"}))
            page.reload()
            page.click("[data-skip]", timeout=30000)
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            page.select_option("#flow", "live")
            page.wait_for_function("/Could not read today's flow: USGS answered 503/.test(document.getElementById('status').textContent)", timeout=30000)
            check(page.evaluate(cell) == "110 h", "flow: with USGS down, live says so and the hours stay at mean flow")
            errors = [e for e in errors if "503" not in e]  # the browser logs the refused fetch itself
            page.goto(base + "?start=box:35.5,-80.3,36.4,-78.8")
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=90000)
            check(page.evaluate("document.getElementById('flow').disabled"), "flow: storm mode keeps mean flow")
            check(not errors, f"flow checks: no errors {errors[:3]}")
            page.close()

            # The communication drill: each system closes only on its own acknowledgment, the drill survives a
            # reload (localStorage), a new revision reopens everyone, and it exports and imports as JSON.
            errors = []
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
            page.on("dialog", lambda d: d.accept())
            drill = "window.__firstCall.drill"
            def skip_to_done():
                page.click("[data-skip]", timeout=30000)
                page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            def ack(pwsid):
                page.click(f'#sheet [data-pwsid="{pwsid}"] .drillctl [data-mark="acknowledged"] >> nth=0')
            page.goto(base + "?start=NC0026123001")
            skip_to_done()
            page.click("#drill summary")
            page.wait_for_function("/No drill open/.test(document.getElementById('drill-line').textContent)", timeout=10000)
            page.click("#drill-start")
            page.wait_for_function(f"{drill}?.open === 77", timeout=10000)
            check(page.locator("#sheet .drillctl").count() == 77, f"drill: 77 rows get Called and Acknowledged ({page.locator('#sheet .drillctl').count()})")
            page.click("#expandall")
            ack("NC0410045")
            page.wait_for_function(f"{drill}.open === 76", timeout=10000)
            check(page.evaluate(f"{drill}.openSet.includes('NC0410020')"), "drill: Brunswick County's acknowledgment leaves Oak Island open")
            ack("NC0410020")
            page.wait_for_function(f"{drill}.open === 75", timeout=10000)
            page.reload()
            skip_to_done()
            page.wait_for_function(f"{drill}?.open === 75", timeout=10000)
            check(page.locator('#sheet .drillctl [data-mark="acknowledged"][aria-pressed="true"]').count() == 2, "drill: a reload restores the drill and its two acknowledgments")
            page.click("#drill summary")
            page.click("#drill-revise")
            page.wait_for_function(f"{drill}.revision === 2 && {drill}.open === 77", timeout=10000)
            check(page.locator('#sheet .drillctl [aria-pressed="true"]').count() == 0, "drill: a new revision reopens all 77")
            ack("NC0410045")
            page.wait_for_function(f"{drill}.open === 76", timeout=10000)
            with page.expect_download() as dl:
                page.click("#drill-export")
            path = dl.value.path()
            import json as _json
            exported = _json.load(open(path))
            check(exported["format"] == "first-call.drill/v1" and len(exported["revisions"]) == 2 and len(exported["attempts"]) == 3,
                  f"drill: export has 2 revisions and 3 attempts ({len(exported['revisions'])}, {len(exported['attempts'])})")
            page.click("#drill-end")
            page.wait_for_function("/No drill open/.test(document.getElementById('drill-line').textContent)", timeout=10000)
            check(page.locator("#sheet .drillctl").count() == 0, "drill: ending it removes the row buttons")
            page.set_input_files("#drill-import", path)
            page.wait_for_function(f"{drill}?.revision === 2 && {drill}.open === 76", timeout=10000)
            check(True, "drill: importing the export brings back revision 2 with 76 open")
            page.click('#drill-line [data-q="drill_open"]')
            page.wait_for_function("document.getElementById('cypher').open && /drill_open/.test(document.getElementById('qtitle').textContent)", timeout=10000)
            check("CALL" in page.inner_text("#qtext"), "drill: the open count opens its one statement in the drawer")
            page.check("#emergency")
            page.wait_for_function(f"document.body.dataset.stage === 'done' && {drill}.onView === false", timeout=90000)
            check(page.locator("#sheet .drillctl").count() == 0 and "show on that list" in page.inner_text("#drill-line"),
                  "drill: on another list (emergency connections on) the row buttons hide and the line says where they show")
            page.uncheck("#emergency")
            page.wait_for_function(f"document.body.dataset.stage === 'done' && {drill}.onView === true", timeout=90000)
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(300)
            check(page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, "drill: no sideways scroll at 390 px with the row buttons on")
            page.evaluate("localStorage.setItem('first-call.drill', JSON.stringify({format: 'first-call.drill/v1', drill: {label: 'x', query: 'call_list_one', params: {}}, revisions: [{n: 1, at: 't'}], attempts: []}))")
            page.reload()
            skip_to_done()
            page.click("#drill summary")
            page.wait_for_function("/could not be restored/.test(document.getElementById('drill-line').textContent)", timeout=10000)
            check(page.evaluate("localStorage.getItem('first-call.drill') !== null"), "drill: a saved copy that will not restore stays saved, and the panel says so")
            check(not errors, f"drill checks: no errors {errors[:3]}")
            page.close()
            browser.close()
    finally:
        server.terminate()
        server.wait()

    print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'all tour checks passed'}; screenshots in {args.shots}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
