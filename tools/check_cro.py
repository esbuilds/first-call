"""The four press cards under the answer (wave 7 I): their figures, what each press does, and one filled button.

    /usr/bin/python3 tools/check_cro.py [--port 8993] [--shots DIR]

Serves web/ itself and stops that server by PID. EPA and USGS are unreachable throughout (every request to them
aborted), so the Source check press answers from its recording and this check spends no agency calls.
Every figure on a card or in the proof line comes from a file or a run, never from this script:
- 139, "matched", the panel button's 139, the date on the card and in the figure's title: web/data/second-opinion.json
  (expect.hops, expect.matched, recorded).
- 2021: the year of the first snapshot in web/data/snapshots.json.
- 19,046, 143 and 77: the Supporting records run in the page, pressed from its card.
- The board strip's 57 of 57, 3 of 57, 25 questions and three runs: recomputed from eval/web/SCORES.md (every
  miss) and the question types in eval/web/questions.json: list and count questions times runs, less each agent's
  misses on them.
What it checks:
- 1440 px, Asheboro: four cards, each figure as above. Each card opens its tab and presses that tab's button once
  (Cypher, the one card with no figure: the drawer opens on Edit with an example in it), its result shows, and its card then reads Done.
- ?try=second and ?try=cypher do the same once the answer has painted.
- The cards show on the List tab only; an open tab hides them.
- One filled button per view: on the List tab and on each tab after its press, at 1440 and 390 px.
- Another list (Greensboro) and a struck sale: the cards drop 139 and 143 for the plain wording.
- 390 and 360 px: the board strip and one card show.
- Wave 9 A1: the board strip is the first box above the cards at 1440, 390 and 360 px, and links to eval.html#two-agents.
- Wave 7 J: no visible italic text outside the map on any tab, and "Expand all" on one line on Tools.
"""
import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from check_layout import launch  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
import ui_reveal  # noqa: F401,E402  (wave 11: opens More before pressing a secondary tab)

LENSES = ["list", "tree", "holds", "second", "time", "strike", "tools"]
# Visible text set in italic, outside the map's SVG (where the river names are the one italic).
ITALIC = """() => [...document.querySelectorAll('body *:not(svg *)')].filter((e) => getComputedStyle(e).fontStyle === 'italic'
  && [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) && e.checkVisibility())
  .map((e) => e.textContent.trim().slice(0, 40))"""
AGENCY = re.compile(r"https://(data\.epa\.gov|api\.water\.usgs\.gov)/.*")
DONE = "() => document.body.dataset.stage === 'done'"
OUT = {"second": "second-out", "holds": "holds-out", "time": "time-out"}
RESULT = {"second": r"hops match EPA and USGS records", "holds": r"relationships in the store", "time": r"as the records stood in"}
# Visible buttons in the right pane with an opaque background other than the pane's own. A button with no text is a
# chart mark (Supporting records draws each relationship as a pressable bar), not a call to action.
FILLED = """() => {
  const pane = getComputedStyle(document.querySelector('.right')).backgroundColor;
  const page = getComputedStyle(document.body).backgroundColor;
  return [...document.querySelectorAll('.right button')].filter((b) => {
    const r = b.getBoundingClientRect(), s = getComputedStyle(b);
    if (!r.width || !r.height || s.visibility === 'hidden' || !b.textContent.trim()) return false;
    const m = s.backgroundColor.match(/[\\d.]+/g) || [];
    const alpha = m.length === 4 ? Number(m[3]) : 1;
    return alpha > 0.5 && s.backgroundColor !== pane && s.backgroundColor !== page;
  }).map((b) => b.textContent.trim().slice(0, 40));
}"""


def board():
    """Lists and counts right, per agent, from the recorded scores: list and count questions times runs, less misses."""
    qs = {q["n"]: q["type"] for q in json.load(open(os.path.join(ROOT, "eval/web/questions.json")))["questions"]}
    text = open(os.path.join(ROOT, "eval/web/SCORES.md")).read()
    rows = re.findall(r"^\| (graph|web) \| (\d+) \|", text, re.M)
    lists = sum(1 for t in qs.values() if t != "yesno")
    out = {}
    for agent in ("graph", "web"):
        runs = sum(1 for a, _ in rows if a == agent)
        misses = [int(n) for n in re.findall(rf"^- {agent} run \d+, question (\d+):", text, re.M)]
        out[agent] = (runs * lists - sum(1 for n in misses if qs[n] != "yesno"), runs * lists)
    out["questions"], out["runs"] = len(qs), runs
    return out


TOUR_START = "Start the 7-step tour"  # wave 11: the only filled button says what it starts


def checked_card():
    """What the 139 card and the proof strip say for index.html's #checked block (as app.js secondPass words it), or None when
    the block is empty (C7's tool fills it before a publish)."""
    html = open(os.path.join(ROOT, "web", "index.html")).read()
    raw = re.search(r'<script type="application/json" id="checked">([^<]*)</script>', html).group(1).strip()
    if not raw:
        return None
    c = json.loads(raw)
    short = lambda iso: f"{date.fromisoformat(iso):%b} {date.fromisoformat(iso).day}"
    full = lambda iso: f"{short(iso)}, {date.fromisoformat(iso).year}"
    at = lambda v: (re.match(r"recorded (\d{4}-\d{2}-\d{2})", v) or [None, None])[1]
    epa, usgs = at(c["sale"]["epa"]), at(c["river"]["usgs"])
    day = date.fromisoformat(c["date"])
    sales = f"against EPA's {short(epa)} answer" if epa else "live with EPA"
    reaches = f"against USGS's {short(usgs)} answer" if usgs else "live with USGS"
    epa_t = f"EPA's answer recorded {full(epa)}" if epa else f"EPA live on {full(c['date'])}"
    usgs_t = f"USGS's answer recorded {full(usgs)}" if usgs else f"USGS live on {full(c['date'])}"
    return {
        "wide": f"on {day:%B} {day.day}: sales {sales}, river reaches {reaches}",
        "narrow": f"matched {short(c['date'])}. Sales {short(epa) if epa else 'live'}, river reaches {short(usgs) if usgs else 'live'}",
        "strip": f"{c['total']} of {c['total']} matched {short(c['date'])}: sales {sales}, river reaches {reaches}",
        "title": f"{c['sale']['matched']} sale records matched {epa_t}; {c['river']['matched']} river reaches matched {usgs_t}.",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8993)
    ap.add_argument("--shots", help="write cro-1440.png and cro-390.png here")
    args = ap.parse_args()

    rec = json.load(open(os.path.join(ROOT, "web/data/second-opinion.json")))
    x = rec["expect"]
    d = date.fromisoformat(rec["recorded"])
    snap = json.load(open(os.path.join(ROOT, "web/data/snapshots.json")))["snapshots"][0]
    snap_day = date.fromisoformat(snap["date"])
    b = board()
    (g_ok, g_n), (w_ok, w_n) = b["graph"], b["web"]
    times = {2: "two", 3: "three", 4: "four", 5: "five"}.get(b["runs"], str(b["runs"]))
    strip_text = (f"{g_ok} of {g_n} list and count answers right when Claude asked the graph. With web search, {w_ok} of {w_n}. "
                  f"Both ran Sonnet 5.5 on {b['questions']} questions, {times} times. "
                  "The key comes from the same store; Source check ties the store to EPA and USGS.")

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

    def open_page(browser, w, h, query=""):
        ctx = browser.new_context(viewport={"width": w, "height": h}, service_workers="block")
        page = ctx.new_page()
        page.route(AGENCY, lambda r: r.abort())
        page.goto(url + query)
        page.wait_for_function(DONE, timeout=60000)
        return ctx, page

    def strip(page):
        # The board strip: its text as shown (one line, spaces joined), where it links, and whether it sits above the cards.
        return page.evaluate("""() => { const a = document.querySelector('.prooflines .board-strip'), ul = document.querySelector('.prooflines .try');
          if (!a) return null;
          const r = a.getBoundingClientRect();
          return { text: [a.querySelector('.n'), a.querySelector('.o')].map((e) => e.innerText.trim()).join(' ').replace(/\\s+/g, ' '),
                   href: a.getAttribute('href'), shown: r.height > 0, above: r.bottom <= ul.getBoundingClientRect().top }; }""")

    def cards(page):
        return page.evaluate("""() => [...document.querySelectorAll('.try li')].map((li) => {
          const vis = (e) => !!e && e.getClientRects().length > 0;
          return { key: li.querySelector('button').dataset.try, shown: vis(li), n: vis(li.querySelector('.n')) ? li.querySelector('.n').innerText.trim() : null,
                   o: li.querySelector('.o').innerText.trim(), done: li.hasAttribute('data-done') }; })""")

    def result(page, name):
        page.wait_for_function(f"() => {{ const o = document.getElementById('{OUT[name]}'); return o && !o.hidden && /{RESULT[name]}/.test(o.textContent); }}", timeout=120000)
        return page.evaluate(f"() => document.getElementById('{OUT[name]}').textContent")

    def lens(page):
        return page.evaluate("() => document.querySelector('.right').dataset.lens")

    try:
        time.sleep(1)
        with sync_playwright() as p:
            browser = launch(p)
            ctx, page = open_page(browser, 1440, 900)
            c = {k["key"]: k for k in cards(page)}
            check(list(c) == ["second", "holds", "time", "cypher"] and all(k["shown"] for k in c.values()), f"1440 px: four cards ({list(c)})")
            title = page.get_attribute('.try [data-try="second"] .n', "title")
            # Wave 13 (U-C2) and the Dec 8 hotfix: the card says the last passing run the page knows. With the #checked block
            # filled (C7's tool; checked_card() reads it as app.js secondPass does), its date, sales and river reaches apart, and
            # a title with the same facts; with the block empty, no date on the card and the recorded run's date in its title.
            exp = checked_card()
            if exp:
                check(c["second"]["n"] == "139 matched" and c["second"]["o"] == exp["wide"] and title == exp["title"],
                      f"1440 px: the card follows the #checked block ({c['second']}, {title!r}, want {exp['wide']!r} / {exp['title']!r})")
                check(exp["strip"] in page.inner_text("#proofbar"), f"1440 px: the proof strip's line is the block's ({exp['strip']!r})")
            else:
                check(c["second"]["n"] == f"{x['hops']} links" and c["second"]["o"] == "Each one checked live against EPA and USGS when you press"
                      and title == f"All {x['matched']} links matched EPA and USGS records on {d:%B} {d.day}, {d.year}",
                      f"1440 px: empty #checked block: the card reads {x['hops']} links, recorded {d} in its title ({c['second']}, {title!r})")
            page.evaluate("localStorage.setItem('first-call-source-check', JSON.stringify({ day: '2099-12-09', hops: 139 }))")
            page.reload()
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            c2 = {k["key"]: k for k in cards(page)}
            check(c2["second"]["n"] == "139 matched" and c2["second"]["o"] == "on December 9 in this browser. Check each link live against EPA and USGS",
                  f"1440 px: a newer live pass stored in this browser dates the card ({c2['second']})")
            page.evaluate("localStorage.removeItem('first-call-source-check')")
            # A test can blank the block: the page falls back to the recorded run, the card undated, its title Dec 2.
            def blanked(route):
                body = re.sub(r'(<script type="application/json" id="checked">)[^<]*(</script>)', r"\1\2", route.fetch().text())
                route.fulfill(body=body, headers={"content-type": "text/html"})
            page.route(url, blanked)
            page.reload()
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            c3 = {k["key"]: k for k in cards(page)}
            t3 = page.get_attribute('.try [data-try="second"] .n', "title")
            strip_txt = page.inner_text("#proofbar")
            check(c3["second"]["n"] == f"{x['hops']} links" and c3["second"]["o"] == "Each one checked live against EPA and USGS when you press"
                  and t3 == f"All {x['matched']} links matched EPA and USGS records on {d:%B} {d.day}, {d.year}"
                  and f"{x['hops']} of {x['hops']} hops matched EPA and USGS, recorded {d:%b} {d.day}" in strip_txt,
                  f"1440 px: a blank #checked block falls back to the recorded run ({c3['second']}, {t3!r}, {strip_txt[-90:]!r})")
            page.unroute(url, blanked)
            st = strip(page)
            check(st and st["text"] == strip_text and st["href"] == "eval.html#two-agents" and st["shown"] and st["above"],
                  f"1440 px: the board strip above the cards: graph {g_ok} of {g_n}, web {w_ok} of {w_n}, from eval/web/SCORES.md ({st})")
            check(not page.locator(".try-proof").count(), "the grey proof line is gone (its two sentences are on the strip and the 139 card)")
            check(c["time"]["n"] == snap["tag"] == str(snap_day.year) and "as they stood then" in c["time"]["o"],
                  f"1440 px: Past records card reads {snap['tag']}, that {snap_day:%B} ({c['time']})")
            check(c["cypher"]["n"] is None, f"1440 px: the Cypher card has no figure ({c['cypher']['n']})")
            btn = page.locator("[data-second]").inner_text().strip()
            check(btn == f"Check all {x['hops']} links with EPA and USGS", f"Second opinion button: {btn!r}")
            check(page.evaluate(FILLED) == [TOUR_START], f"1440 px, List: one filled button ({page.evaluate(FILLED)})")

            for name in ("second", "holds", "time"):
                page.click('.lenses [data-lens="list"]')  # the cards show on the List tab only
                page.click(f'.try [data-try="{name}"]')
                said = result(page, name)
                check(lens(page) == name, f"1440 px: the {name} card opens its tab ({lens(page)})")
                if name == "second":
                    check(said.startswith(f"{x['matched']} of {x['hops']} hops match EPA and USGS records"), f"Source check card ran the check: {said[:70]!r}")
                if name == "holds":
                    m = re.search(r"([\d,]+) relationships in the store\. ([\d,]+) of them are enough to give the same ([\d,]+) systems", said)
                    check(m is not None and m.group(1) == "19,046" and c["holds"]["n"] == m.group(2)
                          and c["holds"]["o"] == f"of {m.group(1)} relationships: one minimal set the {m.group(3)} rest on",
                          f"holds card {c['holds']['n']} / {c['holds']['o']!r} matches its run ({m and m.groups()})")
                if name == "time":
                    check(f"in {snap_day.year}" in said, f"Past records card replayed {snap_day.year}: {said[:80]!r}")
                page.wait_for_timeout(300)
                filled = page.evaluate(FILLED)
                check(len(filled) == 1 and filled != [TOUR_START], f"1440 px, {name} after its press: one filled button, the tab's own ({filled})")
            page.click('.lenses [data-lens="list"]')
            page.click('.try [data-try="cypher"]')
            page.wait_for_timeout(300)
            ed = page.evaluate("() => ({ open: document.getElementById('cypher').open, edit: document.querySelector('.qview [data-view=edit]').getAttribute('aria-pressed'), text: document.getElementById('qedit-text').value.length })")
            check(ed["open"] and ed["edit"] == "true" and ed["text"] > 20, f"1440 px: the Cypher card opens the drawer on Edit with an example ({ed})")
            page.click('.lenses [data-lens="second"]')
            check(not page.locator(".prooflines").is_visible(), "1440 px: an open tab hides the cards")
            page.click('.lenses [data-lens="list"]')
            done = [k["key"] for k in cards(page) if k["done"]]
            check(done == ["second", "holds", "time", "cypher"], f"1440 px: each pressed card reads Done ({done})")
            italic = {}  # wave 7 J: no italics outside the river names on the map, on any tab
            for name in LENSES:
                page.click(f'.lenses [data-lens="{name}"]')
                hits = page.evaluate(ITALIC)
                if hits:
                    italic[name] = hits
            check(not italic, f"1440 px: no italic text outside the map, on every tab ({italic})")
            page.click('.lenses [data-lens="tools"]')
            ea = page.evaluate("() => { const r = document.createRange(); r.selectNodeContents(document.getElementById('expandall')); return new Set([...r.getClientRects()].map((x) => Math.round(x.top))).size; }")
            check(ea == 1, f"1440 px, Tools: Expand all sits on one line ({ea} line boxes)")
            if args.shots:
                page.click('.lenses [data-lens="list"]')
                page.screenshot(path=os.path.join(args.shots, "cro-1440.png"))
            ctx.close()

            for q, name in (("?try=second", "second"), ("?try=cypher", "cypher")):
                ctx, page = open_page(browser, 1440, 900, q)
                if name == "cypher":
                    page.wait_for_function("() => document.getElementById('cypher').open && document.getElementById('qedit-text').value.length > 20", timeout=10000)
                    check(True, f"{q}: the drawer opens on Edit with an example")
                else:
                    said = result(page, name)
                    check(lens(page) == name and said.startswith(f"{x['matched']} of {x['hops']}"), f"{q}: opens Source check and runs it ({lens(page)}, {said[:40]!r})")
                ctx.close()

            ctx, page = open_page(browser, 1440, 900)
            page.click("#startpick > summary")
            page.click("#greensboro")
            page.wait_for_function("() => document.body.dataset.stage === 'done' && !document.body.hasAttribute('data-ash')", timeout=60000)
            g = {k["key"]: k for k in cards(page)}
            check(g["second"]["n"] is None and g["holds"]["n"] is None and g["second"]["o"].startswith("Each link")
                  and g["holds"]["o"].startswith("The few of"),
                  f"Greensboro: no 139 or 143 on the cards ({g['second']['o']!r}, {g['holds']['o']!r})")
            ctx.close()
            ctx, page = open_page(browser, 1440, 900, "?cut=NC0351070>NC0343045")
            page.wait_for_function("() => !document.body.hasAttribute('data-ash')", timeout=30000)
            check(cards(page)[0]["n"] is None, "a struck sale: no 139 on the first card")
            ctx.close()

            for w, h in ((390, 844), (360, 800)):
                ctx, page = open_page(browser, w, h)
                shown = [k["key"] for k in cards(page) if k["shown"]]
                check(shown == ["second"], f"{w} px: one card ({shown})")
                st = strip(page)
                check(st and st["text"] == strip_text and st["shown"] and st["above"], f"{w} px: the board strip shows above the card ({st})")
                want = exp["narrow"] if exp else "links. Check each live with EPA, USGS"
                check(cards(page)[0]["o"] == want, f"{w} px: the card's short wording follows the #checked block ({cards(page)[0]['o']!r}, want {want!r})")
                check(page.evaluate(FILLED) == [TOUR_START], f"{w} px, List: one filled button ({page.evaluate(FILLED)})")
                if w == 390:
                    page.click('.try [data-try="second"]')
                    result(page, "second")
                    page.wait_for_timeout(300)
                    filled = page.evaluate(FILLED)
                    check(len(filled) == 1 and filled != [TOUR_START], f"390 px, second after its press: one filled button ({filled})")
                    if args.shots:
                        page.screenshot(path=os.path.join(args.shots, "cro-390.png"))
                ctx.close()
            browser.close()
    finally:
        server.terminate()
        server.wait()
    print(f"{'FAIL' if fails else 'ok'}: check_cro, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
