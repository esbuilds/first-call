"""The guided tour in headless Chrome: seven Next presses after the Asheboro story, at two widths.

    python3 tools/check_tour.py [--port 8762] [--shots DIR]

Not part of `npm test`: it needs Playwright for Python (`pip install playwright`) and a Chromium.
It serves web/ on 127.0.0.1 itself, on a port it first checks is free, and stops that server by PID.
Set FIRST_CALL_CHROME to a Chrome or headless-shell binary if Playwright's own browser is not installed.

What it checks, at 1440x900 and 390x844:
- the story finishes and a Next button appears in the caption card;
- each press lands on its stop: 1 of 7 the Cypher drawer on call_list_one; 2 the Plan tree; 3 Holly
  Springs' path in view, with its receipt; 4 Oak Island's "609 permitted outfalls upstream"; 5 Raleigh with "No path"; 6 the storm
  header "STORM MODE: 29 STARTING POINTS"; 7 Asheboro again with one sale record struck, 61 in the strip, "77 to 61" in the card;
- the seventh press reads "Start over" and brings back the finished Asheboro list;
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
from check_layout import skip_story  # noqa: E402
import ui_reveal  # noqa: F401  (opens the tab or menu that holds a control before pressing it)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SHOTS = "/private/tmp/claude-501/-Users-ericsiegel-Desktop-Projects-first-call/f812e885-bd7e-4c08-8bdc-7668fc0c5906/scratchpad/tour-shots"

WIDTHS = [(1440, 900), (390, 844)]

# Reads the state of the page at one stop. Each returns a dict the checks below read.
STATE = """() => {
  const txt = (id) => (document.getElementById(id)?.textContent || '').replace(/\\s+/g, ' ').trim();
  const r = document.querySelector('#sheet [data-pwsid="NC0392050"] .trail')?.getBoundingClientRect(); // stop 3: Holly Springs (wave 12)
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
    ("1 of 7", "call_list_one", "The whole call list comes from one Cypher statement"),
    ("2 of 7", None, "The Plan tab shows the steps the engine runs"),
    ("3 of 7", None, "Holly Springs buys its water from Harnett Regional Water, whose Cape Fear intake is 174.4 river km below this outfall."),
    ("4 of 7", None, "Walking upstream from Oak Island's tap"),
    ("5 of 7", None, "Raleigh has no path from this outfall"),
    ("6 of 7", None, "Storm mode: the major outfalls in this upper-basin box"),
    ("7 of 7", None, "Take one sale record away: without Johnston Co-West buying from Harnett, the list goes from 77 to 61."),
]


# Trace it back: on every animation frame, the caption card's "609 to N" count and the newest trace card's count.
TRACE_WATCH = r"""() => {
  const cap = () => document.querySelector('#caption [data-trace-n]')?.innerText.trim() ?? null;
  const card = () => {
    const c = [...document.querySelectorAll('.upstream .tcard')].at(-1);
    if (!c) return null;
    const t = c.innerText, m = t.match(/(?:Found|Not found)\.\s+([\d,]+)/) || t.match(/^([\d,]+) permitted outfall/) || t.match(/Of ([\d,]+) permitted/);
    return m && m[1];
  };
  const seen = window.__traceSeen = { frames: 0, bad: [], last: null, on: true };
  const tick = () => {
    const pair = [cap(), card()];
    if (pair[1] != null) {
      seen.frames++;
      seen.last = pair;
      if (pair[0] !== pair[1]) seen.bad.push(pair);
    }
    if (seen.on) requestAnimationFrame(tick);
  };
  window.__traceStop = () => { seen.on = false; tick(); return seen; };
  requestAnimationFrame(tick);
}"""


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
                check(page.locator("#caption [data-tour-next]").text_content() == "Start the 7-step tour", f"{tag}: the finished story shows the tour's start button")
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
                        check(s["trailInView"], f"{tag} stop 3: Holly Springs' path is in view")
                        rv = page.evaluate("""() => { const r = document.querySelector('#sheet [data-pwsid="NC0392050"] .receipt'), t = document.querySelector('#caption[data-tour] .tour');
                          const b = r && r.getBoundingClientRect(), top = t ? t.getBoundingClientRect().top : innerHeight;
                          return b ? [Math.round(b.top), Math.round(b.bottom), Math.round(top)] : null; }""")
                        # polish4: the receipt itself is on screen at stop 3, not under the tour strip
                        check(rv and rv[0] >= 0 and rv[0] + 40 <= rv[2], f"{tag} stop 3: Holly Springs' receipt starts on screen above the tour strip {rv}")
                        src = page.evaluate("""() => { const t = document.querySelector('#sheet [data-pwsid="NC0392050"] .trail');
                          const rc = t && t.querySelector('.receipt'); // wave 12: the sale's receipt, the town's own documents
                          return { steps: t ? [...t.children].map((li) => li.firstChild.textContent.trim()) : [],
                                   hrefs: rc ? [...rc.querySelectorAll('a')].map((a) => a.href) : [], text: rc ? rc.textContent : null }; }""")
                        check(src["steps"][-2:] == ["Operated by HARNETT REGIONAL WATER (NC0343045)", "Sold to HOLLY SPRINGS, TOWN OF (NC0392050)"]
                              and "174.4 river km to the intake" in src["steps"][1] and "123 hours at mean annual flow" in src["steps"][1],
                              f"{tag} stop 3: the path runs 174.4 river km and 123 hours to Harnett's intake, then the sale {src['steps']}")
                        check("https://www.hollyspringsnc.gov/2191/Drinking-Water" in src["hrefs"] and "https://www.harnett.org/downloads/2024-finish-ccr.pdf" in src["hrefs"]
                              and "Harnett County's Regional Water Treatment Plant" in (src["text"] or ""),
                              f"{tag} stop 3: the sale's receipt has the town's page and Harnett's 2024 report ({(src['text'] or '')[:80]!r})")
                    if i == 4:
                        check(s["upstreamPanel"] is not None and s["upstreamPanel"].startswith("609 permitted outfalls upstream"),
                              f"{tag} stop 4: 609 permitted outfalls upstream ({s['upstreamPanel']!r})")
                        # Trace it back (wave 5 T): one autoplay run from Oak Island's upstream panel. Every painted frame,
                        # the caption card's count must equal the newest card's count (window.__traceSeen collects any that differ).
                        page.evaluate(TRACE_WATCH)
                        page.click(".upstream [data-trace=play]")
                        page.wait_for_function("window.__firstCall.trace?.done && window.__firstCall.trace.ms != null", timeout=30000)
                        tr = page.evaluate("""() => ({ ...window.__firstCall.trace, url: location.search,
                          cards: [...document.querySelectorAll('.upstream .tcard')].map((c) => c.innerText),
                          played: document.querySelector('.trace-out > p')?.innerText ?? '' })""")
                        check(len(tr["cards"]) == 10 and "Haw River" in tr["cards"][0] and tr["cards"][-1].startswith("2 permitted outfalls on one reach")
                              and "NCL026123 has no receiving water on record in ICIS" in tr["cards"][-1],
                              f"{tag} stop 4 trace: 10 cards, the Haw first, 2 permitted outfalls on one reach last ({len(tr['cards'])})")
                        check("New Hope River" in tr["cards"][0] and "ties go to the lower river km" in tr["cards"][0], f"{tag} stop 4 trace: the first card names its tie")
                        check(tr["ms"] < 2000, f"{tag} stop 4 trace: autoplay in {tr['ms']} ms (under 2 s)")
                        check("trace_down" in tr["played"] and "not real samples" in tr["played"], f"{tag} stop 4 trace: the played line names trace_down")
                        check("trace=NC0410020.play.s8898016n." in tr["url"], f"{tag} stop 4 trace: ?trace= keeps the answers ({tr['url'][:60]})")
                        w = page.evaluate("window.__traceSeen")
                        check(w["frames"] > 0 and not w["bad"] and w["last"] == ["2", "2"],
                              f"{tag} stop 4 trace: caption and cards agree in all {w['frames']} frames of autoplay (last {w['last']}, differ {w['bad'][:3]})")
                        while page.query_selector(".upstream [data-trace=undo]"):
                            page.click(".upstream [data-trace=undo]")
                        page.wait_for_function("window.__firstCall.trace.samples === 0", timeout=10000)
                        page.wait_for_timeout(200)
                        w = page.evaluate("window.__traceStop()")
                        check(not w["bad"] and w["last"] == ["609", "609"], f"{tag} stop 4 trace: after Undo, caption and cards read 609 (last {w['last']}, differ {w['bad'][:3]})")
                    if i in (1, 2) and tag == "phone":
                        # Wave 12 (M2): "shown here" means on screen; on a phone the drawer sits under the whole list.
                        inview = page.evaluate("(() => { const b = document.getElementById('cypher').getBoundingClientRect(); return b.top < innerHeight && b.bottom > 0; })()")
                        check(inview, f"{tag} stop {i}: the Cypher drawer is on screen")
                    if i == 5:
                        check("no path" in s["checkout"].lower() and "raleigh" in s["checkout"].lower(), f"{tag} stop 5: Raleigh shows no path ({s['checkout'][:80]!r})")
                        # Wave 12 (M1): and the answer is on screen, not written into a hidden tab.
                        r = page.evaluate("(() => { const e = document.getElementById('checkout'), b = e.getBoundingClientRect(); return e.checkVisibility() && b.bottom > 0 && b.top < innerHeight; })()")
                        check(r, f"{tag} stop 5: the Raleigh answer is visible on screen")
                    if i == 6:
                        check((s["head"] or "").upper() == "STORM MODE: 29 STARTING POINTS", f"{tag} stop 6: header {s['head']!r}")
                        check(page.evaluate("document.getElementById('strikeall').hidden"), f"{tag} stop 6: no strike-all strip in storm mode")
                    if i == 7:
                        ct = page.evaluate("Math.round(document.querySelector('#caption .counter').getBoundingClientRect().top - Math.max(0, document.querySelector('.right').getBoundingClientRect().top))")
                        check(ct >= 12, f"{tag} stop 7: the 77 to 61 headline starts {ct} px below the pane's top edge, not clipped")  # polish4
                        st = page.evaluate("[document.getElementById('answer-head').textContent, document.getElementById('caption').innerText.replace(/\\s+/g, ' '), decodeURIComponent(location.search)]")
                        check(st[0] == "61 water systems · 1,155,617 people served" and "77 to 61 systems" in st[1] and "cut=NC0351070>NC0343045" in st[2]
                              and "JOHNSTON CO-WEST also holds its own intake: NEUSE RIVER; buys from RALEIGH, CITY OF." in st[1],
                              f"{tag} stop 7: the strike on stage reads 61 and 77 to 61 ({st[0]!r}, {st[2]!r})")
                    check(s["scrollX"] <= 0, f"{tag} stop {i}: no sideways scroll")
                    check(s["nextInView"], f"{tag} stop {i}: the Next button is on screen")
                    if width >= 1000:
                        page.screenshot(path=os.path.join(args.shots, f"stop-{i}.png"))
                    print(f"      {tag} stop {i}: {count}  button={s['button']!r}")

                page.click("#caption [data-tour-next]")
                page.wait_for_function("(b => b && !b.disabled)(document.querySelector('#caption [data-tour-next]'))", timeout=90000)
                page.wait_for_timeout(300)
                s = page.evaluate(STATE)
                check(s["button"] in ("Start over", "Start the 7-step tour"), f"{tag}: button after stop 7 reads {s['button']!r}")
                check(s["head"] is not None and "ASHEBORO" in s["head"].upper(), f"{tag}: the Start over press brings back the Asheboro list ({s['head']!r})")
                check(s["stage"] == "done", f"{tag}: back to the finished state")
                check(page.locator("#caption .tour-count").count() == 0 and s["button"] == "Start the 7-step tour", f"{tag}: after Start over the strip offers the tour again, with no progress")
                st = page.evaluate("[document.getElementById('answer-head').textContent, location.search]")
                check(st[0].startswith("77 water systems") and "cut=" not in st[1], f"{tag}: Start over drops the strike ({st!r})")
                check(not errors, f"{tag}: no console or page errors {errors[:3]}")
                page.close()

            # #proof: one press in (the Tools tab, since wave 7 F), the pattern (FLOWS_TO and BUYS_FROM), rows and ms are on
            # screen above the fold; Rerun runs the statement again in the tab; the full Cypher is one click away in the drawer.
            for width, height in WIDTHS:
                tag = "desk" if width >= 1000 else "phone"
                errors = []
                page = browser.new_page(viewport={"width": width, "height": height})
                page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
                page.goto(base)
                page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
                page.click('.lenses [data-lens="tools"]')
                p = page.evaluate("""() => { const b = document.getElementById('proof'), r = b.getBoundingClientRect();
                  return { inView: !b.hidden && r.top >= 0 && r.bottom <= innerHeight, text: b.innerText.replace(/\\s+/g, ' '),
                           scrollX: document.documentElement.scrollWidth - innerWidth }; }""")
                check(p["inView"], f"{tag} proof: the Relate box is above the fold, one press in (Tools)")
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
                skip_story(page, 30000)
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
            page.wait_for_function("document.querySelector('#caption .tour-count')?.textContent.trim() === '1 of 7'", timeout=60000)
            got = page.evaluate("[document.querySelector('#sales-mode input:checked').value, document.getElementById('answer-head').textContent]")
            check(got[0] == "3" and got[1].startswith("77 "), f"tour from River only: Include water sales is back on and the list is 77 at stop 1 ({got})")
            page.close()

            # ?tour=1 starts at stop 1 by itself, and nothing else on load does.
            errors = []
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
            page.goto(base + "?tour=1")
            page.wait_for_function("document.querySelector('#caption .tour-count')?.textContent.trim() === '1 of 7'", timeout=60000)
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
            skip_story(page, 30000)
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            page.click("#caption [data-tour-next]")
            page.wait_for_function("document.querySelector('#caption .tour-count')?.textContent.trim() === '1 of 7'", timeout=60000)
            page.click("#asheboro")  # wave 13: a pick opens finished (no story to skip); skip_story handles either
            page.wait_for_timeout(300)
            skip_story(page, 30000)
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
            skip_story(page, 30000)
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
            skip_story(page, 30000)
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
            skip_story(page, 30000)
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
            skip_story(page, 30000)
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
                skip_story(page, 30000)
                page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            def ack(pwsid):
                page.click(f'#sheet [data-pwsid="{pwsid}"] .drillctl [data-mark="acknowledged"] >> nth=0')
            page.goto(base + "?start=NC0026123001")
            skip_to_done()
            page.click("#drill summary")
            page.wait_for_function("/No call log open/.test(document.getElementById('drill-line').textContent)", timeout=10000)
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
            # The call log's CSV (wave 13, U-C4): the 77 rows on screen, revision 2's one acknowledgment.
            with page.expect_download() as dl:
                page.click("#drill-csv")
            csv = open(dl.value.path(), newline="").read().split("\r\n")
            check(csv[0].startswith("Revision,No.,Buyer no.,System,PWSID") and len(csv) == 79
                  and sum(l.endswith(",reached") for l in csv) == 1 and sum(l.endswith(",not called") for l in csv) == 76,
                  f"call log: the CSV has a header, 77 rows and one reached ({len(csv)} lines)")
            page.click("#drill-end")
            page.wait_for_function("/No call log open/.test(document.getElementById('drill-line').textContent)", timeout=10000)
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

            # Your numbers (wave 13, J7 step 8): download the contact sheet, fill row 1, load it back; yours shows first,
            # survives a reload, a bad sheet changes nothing, and Forget puts the page back as it was.
            errors = []
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
            page.on("dialog", lambda d: d.accept())
            page.goto(base + "?start=NC0026123001")
            skip_to_done()
            page.click("#yournums summary")
            with page.expect_download() as dl:
                page.click("#yn-download")
            sheet = open(dl.value.path(), newline="").read().split("\r\n")
            check(sheet[0].startswith("PWSID,System,Buys from") and len(sheet) == 79, f"your numbers: the contact sheet has a header and 77 rows ({len(sheet)} lines)")
            row1 = sheet[1].split(",")[0]
            filled = "\r\n".join([sheet[0], sheet[1].rsplit(",", 3)[0] + ",(919) 555-0142,Night desk,2026-12-08"] + sheet[2:])
            import tempfile as _tf
            d = _tf.mkdtemp()
            open(f"{d}/sheet.csv", "w").write(filled)
            open(f"{d}/bad.csv", "w").write(filled.replace(row1, "NC9999999", 1))
            page.set_input_files("#yn-load", f"{d}/bad.csv")
            page.wait_for_function("/Not loaded: row 2, NC9999999/.test(document.getElementById('yn-status').textContent)", timeout=10000)
            check(page.locator("#sheet .phone.mine").count() == 0, "your numbers: a sheet with a system not in the graph is refused and nothing changes")
            page.set_input_files("#yn-load", f"{d}/sheet.csv")
            page.wait_for_function("/Loaded 1 numbers? of yours/.test(document.getElementById('yn-status').textContent)", timeout=10000)
            first = "#sheet > .sys:first-child > .rowline"
            check(page.inner_text(f"{first} .yn").endswith("(919) 555-0142") and "yours, Night desk, confirmed Dec 8" in page.inner_text(f"{first} .ytag").replace("\xa0", " ")
                  and page.inner_text(f"{first} .sd").startswith("SDWIS ("), "your numbers: row 1 shows yours first, marked yours, with SDWIS's under it")
            check(page.locator("#sheet .phone.mine").count() == 1 and page.locator("#sheet a.phone").count() == 76,
                  f"your numbers: the other 76 rows keep their SDWIS cell as before ({page.locator('#sheet a.phone').count()})")
            page.reload()
            skip_to_done()
            check(page.inner_text(f"{first} .yn").endswith("(919) 555-0142"), "your numbers: a reload keeps them (this browser's storage)")
            page.click("#yournums summary")
            page.click("#yn-forget")
            page.wait_for_function("document.querySelectorAll('#sheet .phone.mine').length === 0", timeout=10000)
            check(page.evaluate("localStorage.getItem('first-call.numbers')") is None, "your numbers: Forget clears them and the rows are as before")
            check(not errors, f"your numbers: no errors {errors[:3]}")
            page.close()

            # Rests on / strike this sale (wave 4 S), at phone width: Clayton's path names its two sale records;
            # "without this sale" on Johnston Co-West > Harnett greys 16 rows and reads 61 / 1,155,617 with the
            # status quiet; Back and Forward move the strike with no replay; Undo brings 77 back; ?cut= reproduces it.
            errors = []
            cut, head = "NC0351070>NC0343045", "document.getElementById('answer-head').textContent"
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
            page.goto(base + "?start=NC0026123001")
            skip_story(page, 30000)
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            check(page.inner_text("#rests-line") == "63 of 67 buyer rows rest on a sale record nothing else backs up: each is on the list through that one sale, so if the sale has stopped, that buyer drops off. Open a row to see which.",
                  f"rests on: the line under the list ({page.inner_text('#rests-line')!r})")
            walk = page.evaluate("[document.getElementById('qwalk').hidden, document.getElementById('qwalk').textContent, document.getElementById('wral').href]")
            check(not walk[0] and walk[1].startswith("From the raw files, the river part of this walk is 307 joins"), f"walk: the drawer's joins line shows for Asheboro's call list ({walk[:2]!r})")
            check(walk[2] == "https://www.wral.com/news/investigates/durham-water-buying-supply-cary-november-2026/", f"emergency note: the WRAL link is set ({walk[2]!r})")
            page.click("#expandall")
            page.click('#sheet [data-pwsid="NC0351020"] > .buyer .bname')  # wave 13: the 44 px number line sits mid-row on a phone
            page.wait_for_selector('#sheet [data-pwsid="NC0351020"] > .rests', timeout=10000)
            rests = page.inner_text('#sheet [data-pwsid="NC0351020"] > .rests')
            check(rests == "On this list through 2 sale records in SDWIS: CLAYTON, TOWN OF buys from JOHNSTON CO-WEST; "
                  "JOHNSTON CO-WEST buys from HARNETT REGIONAL WATER (15 other rows rest on this one).", f"rests on: Clayton's path ({rests!r})")
            check(page.inner_text("#proof-rests").startswith("rests_on, (:Utility)<-[:BUYS_FROM]-{1,3}(:Utility): 67 rows in "),
                  f"rests on: Relate ran this names rests_on ({page.inner_text('#proof-rests')!r})")
            page.evaluate("window.__noReload = 1")
            strike_state = """() => ({head: document.getElementById('answer-head').textContent, status: document.getElementById('answer-status').textContent,
                struck: document.querySelectorAll('#sheet .struck').length, sales: document.getElementById('sales-line').textContent, search: decodeURIComponent(location.search), stage: document.body.dataset.stage,
                proof: document.getElementById('proof-run').textContent, line: document.getElementById('strike-line').hidden ? null : document.getElementById('strike-line').textContent,
                noReload: window.__noReload, scrollX: document.documentElement.scrollWidth - innerWidth})"""
            page.click(f'#sheet [data-pwsid="NC0351020"] [data-cut="{cut}"]')
            page.wait_for_function(f"{head}.startsWith('61 ')", timeout=10000)
            s = page.evaluate(strike_state)
            check(s["head"] == "61 water systems · 1,155,617 people served" and s["struck"] == 16 and s["status"] == "",
                  f"strike: 61 / 1,155,617, 16 rows greyed, status quiet ({s['head']!r}, {s['struck']}, {s['status']!r})")
            check(s["line"] is not None and s["line"].startswith("Without the sale record JOHNSTON CO-WEST buys from HARNETT REGIONAL WATER: 16 rows leave the list (167,268 people)"),
                  f"strike: the strike line ({s['line']!r})")
            check(f"cut={cut}" in s["search"] and s["proof"].startswith(f"call_list_cut, cut {cut}: 61 rows in "), f"strike: ?cut= written and Relate ran this shows the cut ({s['search']!r}, {s['proof']!r})")
            check(s["scrollX"] <= 0, "strike: no sideways scroll at 390 px")
            check(s["sales"] == "", f"strike: the sales line (the unstruck 77) is empty while struck ({s['sales']!r})")
            page.go_back()
            page.wait_for_function(f"{head}.startsWith('77 ')", timeout=10000)
            s = page.evaluate(strike_state)
            check(s["struck"] == 0 and s["line"] is None and s["status"] == "Checked in your browser: same 77 systems" and s["stage"] == "done" and s["noReload"] == 1,
                  f"strike: Back brings 77 back with no replay ({s['struck']}, {s['status']!r}, {s['stage']})")
            page.go_forward()
            page.wait_for_function(f"{head}.startsWith('61 ')", timeout=10000)
            page.click("[data-undo-cut]")
            page.wait_for_function(f"{head}.startsWith('77 ')", timeout=10000)
            s = page.evaluate(strike_state)
            check(s["struck"] == 0 and "cut=" not in s["search"], f"strike: Undo brings 77 back and drops ?cut= ({s['search']!r})")
            check(s["sales"] == "The notice named 10. Water sales bring it to 77.", f"strike: Undo brings the sales line back ({s['sales']!r})")
            page.goto(base + f"?start=NC0026123001&cut={cut}")
            page.wait_for_function(f"{head}.startsWith('61 ') && document.querySelectorAll('#sheet .struck').length === 16", timeout=60000)
            check(True, "strike: the ?cut= deep link opens the list with the sale struck, 61 systems, 16 greyed")
            check(not errors, f"rests on / strike: no page errors {errors[:3]}")
            page.close()

            # Every number agrees after a strike (wave 5 K, N2): the deep link paints 61 / 1,155,617 in the strip and
            # the card, no number on screen says 77 (or 1,322,885) outside the card's "77 to 61", Harnett's buyers are
            # open with a grey row in view, and the map greys their 13 drawn pipes. Undo, then Back and Forward, put 77 back everywhere.
            agree = """() => {
              const t = document.body.innerText, cap = document.getElementById('caption').innerText.replace(/\\s+/g, ' ');
              const rows = [...document.querySelectorAll('#sheet .struck')].map((li) => li.getBoundingClientRect());
              return {head: document.getElementById('answer-head').textContent, cap,
                stray: (t.replaceAll('77 to 61', '').replaceAll('1,322,885 to 1,155,617', '').match(/(?<![\\d,])(77|1,322,885)(?![\\d,])/g) || []).length,
                inView: rows.some((r) => r.height > 0 && r.top >= 0 && r.bottom <= innerHeight),
                cardInView: ((r) => r.top >= 0 && r.bottom <= innerHeight)(document.querySelector('#caption .counter').getBoundingClientRect()),
                harnett: document.querySelector('#sheet [data-pwsid="NC0343045"] [data-buyers]').getAttribute('aria-expanded'),
                sub: document.getElementById('sheetsub').textContent, struck: document.querySelectorAll('#sheet .struck').length,
                grey: window.__firstCall.greyPipes}
            }"""

            def all77(page, label):
                s = page.evaluate(agree)
                check(s["head"].startswith("77 water systems · 1,322,885") and "77 systems 1,322,885 people served" in s["cap"] and " to " not in s["cap"]
                      and s["struck"] == 0 and s["harnett"] == "false" and "The same 77 systems" in s["sub"] and s["grey"] == 0,
                      f"{label}: 77 everywhere, Harnett closed, map back ({s['head']!r}, {s['harnett']}, {s['grey']}, {s['sub']!r})")

            for width, height in WIDTHS:
                errors = []
                page = browser.new_page(viewport={"width": width, "height": height})
                page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
                page.goto(base + f"?start=NC0026123001&cut={cut}")
                page.wait_for_function("document.querySelectorAll('#sheet .struck').length === 16 && /77 to 61/.test(document.getElementById('caption').textContent)", timeout=60000)
                page.wait_for_timeout(300)  # the scroll to the first grey row
                s = page.evaluate(agree)
                check(s["head"] == "61 water systems · 1,155,617 people served" and "77 to 61 systems 1,322,885 to 1,155,617 people served" in s["cap"],
                      f"agree {width}: strip and card read 61 / 1,155,617 ({s['head']!r}, {s['cap'][:80]!r})")
                check("JOHNSTON CO-WEST also holds its own intake: NEUSE RIVER; buys from RALEIGH, CITY OF." in s["cap"], f"agree {width}: Johnston Co-West's own intake stays beside the strike")
                check(s["stray"] == 0, f"agree {width}: no other 77 or 1,322,885 on screen ({s['stray']} found)")
                check("same 77" not in s["sub"], f"agree {width}: the list header drops 'the same 77' ({s['sub']!r})")
                # Every width lands on the card's "77 to 61" (since wave 7 F the card sits over the list in the right pane,
                # as it sat over the map on a phone); "Show the grey rows" goes to them.
                check(s["harnett"] == "true" and s["cardInView"], f"agree {width}: card in view, Harnett's buyers open ({s['harnett']}, {s['cardInView']})")
                page.click("#caption [data-show-struck]")
                page.wait_for_timeout(300)
                check(page.evaluate(agree)["inView"], f"agree {width}: Show the grey rows brings a grey row into view")
                page.evaluate("scrollTo(0, 0); document.querySelector('.right').scrollTo(0, 0)")
                check(s["grey"] == 13, f"agree {width}: the map greys the 13 drawn pipes of the 16 (three have no EPA service area) ({s['grey']})")
                page.click("[data-undo-cut]")
                page.wait_for_function(f"{head}.startsWith('77 ')", timeout=10000)
                all77(page, f"agree {width}: Undo")
                page.go_back()
                page.wait_for_function(f"{head}.startsWith('61 ') && /77 to 61/.test(document.getElementById('caption').textContent)", timeout=10000)
                page.go_forward()
                page.wait_for_function(f"{head}.startsWith('77 ')", timeout=10000)
                all77(page, f"agree {width}: Back then Forward")
                check(not errors, f"agree {width}: no page errors {errors[:3]}")
                page.close()

            # The strike on stage (wave 5 K, J2): from a cold open, Skip, then "Take one sale record away" in the card,
            # reaches 61 with the card on screen and Johnston Co-West's own intake beside it; the card's Undo returns 77.
            for width, height in WIDTHS:
                errors = []
                page = browser.new_page(viewport={"width": width, "height": height})
                page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
                page.goto(base)
                skip_story(page, 30000)
                page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
                page.click(f'#caption [data-cut="{cut}"]')
                page.wait_for_function("/77 to 61/.test(document.getElementById('caption').textContent)", timeout=10000)
                page.wait_for_timeout(300)
                s = page.evaluate(agree)
                check(s["head"] == "61 water systems · 1,155,617 people served" and s["cardInView"] and s["stray"] == 0
                      and "JOHNSTON CO-WEST also holds its own intake: NEUSE RIVER; buys from RALEIGH, CITY OF." in s["cap"],
                      f"stage {width}: Skip, then the control, reads 61 with the card in view ({s['head']!r}, {s['cardInView']}, {s['stray']})")
                page.click("#caption [data-undo-cut]")
                page.wait_for_function(f"{head}.startsWith('77 ')", timeout=10000)
                all77(page, f"stage {width}: the card's Undo")
                check(page.locator(f'#caption [data-cut="{cut}"]').count() == 1, f"stage {width}: the control is back after Undo")
                # Take each sale record away in turn (wave 5 K, V1): 72 reruns under 6 s, ticks in call-list order,
                # every count matches rests_on, and the tallest tick strikes Johnston Co-West > Harnett: 61.
                page.locator("[data-strikeall]").scroll_into_view_if_needed()
                t0 = page.evaluate("performance.now()")
                page.click("[data-strikeall]")
                page.wait_for_function("window.__firstCall.strikeAll", timeout=30000)
                secs = (page.evaluate("performance.now()") - t0) / 1000
                sa = page.evaluate("""() => { const t = [...document.querySelectorAll('#strikeall .tick')], order = [...document.querySelectorAll('#sheet [data-pwsid]')].map((li) => li.dataset.pwsid);
                  const at = t.map((x) => order.indexOf(x.dataset.cut.split('>')[0]));
                  return { n: t.length, inOrder: at.every((v, i) => !i || at[i - 1] <= v), tallest: t.reduce((a, x) => (x.offsetHeight > a.offsetHeight ? x : a)).dataset.cut,
                    line: document.getElementById('strikeall-line').textContent, check: document.getElementById('strikeall-check').textContent }; }""")
                check(sa["n"] == 72 and sa["inOrder"] and secs < 6, f"strike all {width}: 72 ticks in call-list order in {secs:.1f} s (under 6)")
                check("63 of 72 changed the list" in sa["line"] and "this sale record carries 16 systems (167,268 people) onto the list" in sa["line"]
                      and "JOHNSTON CO-WEST also holds its own intake" in sa["line"], f"strike all {width}: the sentence ({sa['line'][:120]!r})")
                check(sa["check"] == "Each count matches rests_on, a separate statement.", f"strike all {width}: {sa['check']!r}")
                page.click(f'#strikeall .tick[data-cut="{sa["tallest"]}"]')
                page.wait_for_function(f"{head}.startsWith('61 ')", timeout=10000)
                check(sa["tallest"] == cut and f"cut={cut}" in page.evaluate("decodeURIComponent(location.search)"),
                      f"strike all {width}: the tallest tick lands on ?cut={cut} with 61 ({sa['tallest']})")
                check(not errors, f"stage {width}: no page errors {errors[:3]}")
                page.close()

            # F10: a typo in Check a system gets "Did you mean", and pressing it checks that system; a name with no
            # close match clears the drawer. F13: an open row is in the URL (&row=), a deep link opens its path in
            # view, and Back closes it with no replay.
            for width, height in WIDTHS:
                errors = []
                page = browser.new_page(viewport={"width": width, "height": height})
                page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
                page.goto(base + "?start=NC0026123001")
                skip_story(page, 30000)
                page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
                page.fill("#checkname", "Raleigh")
                page.locator("#check").evaluate("f => f.requestSubmit()")
                page.wait_for_function("document.getElementById('checkout').textContent.includes('No path')", timeout=10000)
                page.fill("#checkname", "Sanfrod")
                page.locator("#check").evaluate("f => f.requestSubmit()")
                page.wait_for_selector("#checkout [data-suggest]", timeout=10000)
                out = page.inner_text("#checkout")
                qt = page.evaluate("[document.getElementById('qtitle').textContent, document.getElementById('qtext').textContent]")
                check(out == "No water system name matches Sanfrod. Did you mean SANFORD, CITY OF?" and qt[0] == "Cypher" and "find_start found no water system" in qt[1],
                      f"typo {width}: Did you mean, and the drawer drops Raleigh's statement ({out!r}, {qt!r})")
                page.click("#checkout [data-suggest]")
                page.wait_for_function("document.getElementById('checkout').textContent.includes('has a path')", timeout=10000)
                check(page.inner_text("#checkout").startswith("SANFORD, CITY OF (NC0353010) has a path."), f"typo {width}: the suggestion checks Sanford")
                page.fill("#checkname", "xyzzyq")
                page.locator("#check").evaluate("f => f.requestSubmit()")
                page.wait_for_function("document.getElementById('checkout').textContent.startsWith('No water system name matches xyzzyq')", timeout=10000)
                check(page.locator("#checkout [data-suggest]").count() == 0 and page.inner_text("#qtitle") == "Cypher", f"typo {width}: no close name, no suggestion, drawer cleared")

                page.evaluate("window.__noReload = 1")
                page.click('#sheet [data-pwsid="NC0343045"] [data-buyers]')
                page.click('#sheet [data-pwsid="NC0343045"] > .rowline .who b')
                page.wait_for_selector('#sheet [data-pwsid="NC0343045"] > .trail', timeout=10000)
                check("row=NC0343045" in page.evaluate("location.search"), f"row {width}: opening Harnett's row writes &row= ({page.evaluate('location.search')!r})")
                page.click('#sheet [data-pwsid="NC0351020"] > .buyer .bname')  # wave 13: the 44 px number line sits mid-row on a phone
                page.wait_for_selector('#sheet [data-pwsid="NC0351020"] > .trail', timeout=10000)
                page.go_back()
                page.wait_for_selector('#sheet [data-pwsid="NC0343045"] > .trail', timeout=10000)
                check(page.locator(".trail").count() == 1 and page.evaluate("window.__noReload") == 1, f"row {width}: Back reopens the previous row, no replay")
                page.go_back()
                page.wait_for_function("!document.querySelector('#sheet .trail')", timeout=10000)
                check("row=" not in page.evaluate("location.search"), f"row {width}: Back again closes it")
                page.goto(base + "?start=NC0026123001&row=NC0351020")
                page.wait_for_selector('#sheet [data-pwsid="NC0351020"] > .trail', timeout=60000)
                page.wait_for_timeout(300)
                inview = page.evaluate("""() => { const r = document.querySelector('#sheet [data-pwsid="NC0351020"] > .buyer').getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }""")
                check(inview and "CLAYTON, TOWN OF" in page.inner_text('#sheet [data-pwsid="NC0351020"] > .trail'), f"row {width}: the &row= deep link opens Clayton's path in view")
                page.goto(base + "?start=NC0026123001&row=NC0392010")
                page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
                page.wait_for_timeout(300)
                check("row=" not in page.evaluate("location.search") and page.locator("#sheet .trail").count() == 0, f"row {width}: a row not on the list drops &row=")
                check(not errors, f"typo / row {width}: no page errors {errors[:3]}")
                page.close()
            browser.close()
    finally:
        server.terminate()
        server.wait()

    print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'all tour checks passed'}; screenshots in {args.shots}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
