"""Who tells whom (#tree, wave 7 E) on index.html, in headless Chrome.

    python3 tools/check_tree.py [--port 8969] [--shots DIR]

Serves web/ itself and stops that server by PID. What it checks, on Asheboro (the page's default start):
- Before the press: #tree is one collapsed line, tree.js was never requested, and window.__firstCall.tree is unset.
- Pressed from the keyboard (focus the summary, Enter): every number in the section matches a Node run of
  web/tree.js against the same graph (roots, buyers, depth, record count, each system's people and depth,
  each branch's systems and people), and no other number appears there.
- 360, 390 and 1440 px: no sideways scroll with the tree open; screenshots at 390 and 1440 (opened).
- 1440 x 900, #tree scrolled to the top of the list pane: the lead sentence is what shows there, not the call
  list's sticky column header (the topmost element at the lead's corners and centre is the lead).
- Print, tree open: exactly one page more than with it closed, every branch open on it, and closed again after.
- ?cut=NC0351070>NC0343045: the tree is the struck list (the Node run with that cut) and names the struck
  record; Undo with the tree open redraws it at 77.
- Storm box ?start=box:35.5,-80.3,36.4,-78.8: the tree holds the storm list's systems and people.
- After one visit, with the network off, a reload still opens the tree from the cache.
"""
import argparse
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from check_layout import launch  # noqa: E402
from check_offline import DONE, worker_ready  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
import ui_reveal  # noqa: F401  (opens the tab or menu that holds a control before pressing it)

ASHEBORO = "NC0026123001"
NODE = """
import { readFileSync } from "node:fs";
import { openDb } from "./web/db.js";
import { callListOne } from "./web/calllist.js";
import { noticeTree } from "./web/tree.js";
const read = (p) => readFileSync(p);
const db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph: JSON.parse(read("web/data/graph.json")), queries: JSON.parse(read("agent/queries.json")) });
const cut = process.argv[2] ? [process.argv[2]] : [];
const cl = await callListOne(db, process.argv[1], cut.length ? { cut } : {});
const t = await noticeTree(db, cl, { cut });
console.log(JSON.stringify({ records: t.records.length, people: cl.people,
  roots: t.roots.map((n) => n.pwsid),
  nodes: [...t.nodes.values()].map((n) => ({ pwsid: n.pwsid, depth: n.depth, people: n.people, kids: n.children.length,
    branchSystems: n.branchSystems - 1, branchPeople: n.branchPeople })) }));
"""
CUT = "NC0351070>NC0343045"  # Johnston Co-West buys from Harnett Regional: the tour's strike
STORM = "box:35.5,-80.3,36.4,-78.8"  # the tour's storm box
# Where the lead sits after scrollIntoView, the element on top there must be the lead itself.
ON_TOP = """(() => { const r = document.getElementById('tree-lead').getBoundingClientRect();
  return [[r.left + 4, r.top + 4], [r.left + r.width / 2, r.top + r.height / 2], [r.right - 4, r.top + 4]]
    .every(([x, y]) => document.elementFromPoint(x, y)?.closest('#tree-lead')); })()"""


def pdf_pages(page):
    return len(re.findall(rb"/Type\s*/Page[^s]", page.pdf(format="Letter", prefer_css_page_size=True)))


def expected(start, cut=None):
    out = subprocess.run(["node", "--input-type=module", "-e", NODE, start] + ([cut] if cut else []), cwd=ROOT, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8969)
    ap.add_argument("--shots", default=os.path.join(tempfile.gettempdir(), "tree-shots"))
    args = ap.parse_args()
    probe = socket.socket()
    in_use = probe.connect_ex(("127.0.0.1", args.port)) == 0
    probe.close()
    if in_use:
        sys.exit(f"Port {args.port} is in use. Pass --port with a free one.")
    os.makedirs(args.shots, exist_ok=True)
    want = expected(ASHEBORO)
    nodes = {n["pwsid"]: n for n in want["nodes"]}
    roots, buyers = len(want["roots"]), len(want["nodes"]) - len(want["roots"])
    deep = max(n["depth"] for n in want["nodes"])
    server = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", os.path.join(ROOT, "web"), str(args.port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{args.port}/"
    fails = []

    def check(ok, text):
        print(("ok    " if ok else "FAIL  ") + text)
        if not ok:
            fails.append(text)

    def open_tree(page):
        page.focus("#tree summary")
        page.keyboard.press("Enter")
        page.wait_for_function("window.__firstCall.tree", timeout=30000)

    try:
        time.sleep(1)
        with sync_playwright() as p:
            browser = launch(p)
            for width in (1440, 390, 360):
                ctx = browser.new_context(viewport={"width": width, "height": 900})
                page = ctx.new_page()
                errors, urls = [], []
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("request", lambda r: urls.append(r.url))
                page.goto(base)
                page.wait_for_function(DONE, timeout=60000)
                box = page.eval_on_selector("#tree", "(e) => ({ hidden: e.hidden, open: e.querySelector('details').open, h: e.getBoundingClientRect().height })")
                check(not box["hidden"] and not box["open"] and box["h"] < 40, f"{width} px: #tree is one collapsed line before the press ({box})")
                check(not any(u.endswith("/tree.js") for u in urls), f"{width} px: tree.js not requested before the press")
                check(page.evaluate("window.__firstCall.tree === undefined"), f"{width} px: nothing drawn before the press")
                if width == 1440:
                    closed_pages = pdf_pages(page)
                    check(page.evaluate("window.__firstCall.tree === undefined") and not any(u.endswith("/tree.js") for u in urls),
                          f"print with the tree closed ({closed_pages} pages) draws nothing and loads nothing")
                open_tree(page)
                check(any(u.endswith("/tree.js") for u in urls), f"{width} px: the press loads tree.js")
                got = page.evaluate("window.__firstCall.tree")
                check(got["roots"] == roots and got["systems"] == len(nodes) and got["records"] == want["records"] and got["people"] == want["people"],
                      f"{width} px: {got['roots']} roots, {got['systems']} systems, {got['records']} records, {got['people']:,} people")
                sw = page.evaluate("document.documentElement.scrollWidth")
                check(sw <= width, f"{width} px: no sideways scroll with the tree open (scrollWidth {sw})")
                if width == 1440:
                    lead = page.eval_on_selector("#tree-lead", "(e) => ({ ...e.dataset, text: e.textContent })")
                    check([int(lead["roots"]), int(lead["buyers"]), int(lead["deep"])] == [roots, buyers, deep],
                          f"lead: {lead['text']}")
                    lis = page.eval_on_selector_all("#tree-body li", """(ls) => ls.map((l) => ({ pwsid: l.dataset.pwsid, depth: +l.dataset.depth,
                      people: l.dataset.people === '' ? null : +l.dataset.people, parent: l.parentElement.closest('li')?.dataset.pwsid ?? null,
                      branch: 'branchSystems' in l.dataset ? { s: +l.dataset.branchSystems, p: +l.dataset.branchPeople } : null }))""")
                    check(sorted(x["pwsid"] for x in lis) == sorted(nodes), f"the tree lists the {len(nodes)} systems of the Node run")
                    off = [x["pwsid"] for x in lis if (x["depth"], x["people"]) != (nodes[x["pwsid"]]["depth"], nodes[x["pwsid"]]["people"])
                           or (nodes[x["pwsid"]]["kids"] and x["branch"] != {"s": nodes[x["pwsid"]]["branchSystems"], "p": nodes[x["pwsid"]]["branchPeople"]})]
                    check(not off, f"each system's depth, people and branch match the Node run {off[:3]}")
                    check([x["pwsid"] for x in lis if x["parent"] is None] == want["roots"], "the top level is the river systems, in list order")
                    # Every number on screen, codes and the rule's citation aside, is one the Node run produced.
                    text = page.evaluate("""(() => { const b = document.getElementById('tree-body').cloneNode(true);
                      b.querySelectorAll('code').forEach((c) => c.remove()); b.querySelector('.rule').remove(); return b.textContent; })()""")
                    allowed = {str(x) for x in (roots, buyers, deep, want["records"], got["ms"])}
                    for n in want["nodes"]:
                        allowed |= {f"{v:,}" for v in (n["people"], n["branchSystems"], n["branchPeople"]) if v is not None}
                    stray = [t for t in re.findall(r"\d[\d,.]*\d|\d", text) if t not in allowed]
                    check(not stray, f"every number in the section is from the run {stray[:5]}")
                    rule = page.text_content("#tree-body .rule")
                    check("141.201(c)(1)" in rule and "eCFR, current as of 11/30/2026" in rule, "the rule sentence cites (c)(1) and the eCFR date")
                    check(page.text_content("#tree-body li[data-pwsid='NC5009012']").count("sells water; serves no one directly") == 1,
                          "Bladen Bluffs: sells water; serves no one directly")
                    check("(the two sell to each other)" in page.text_content("#tree-body li[data-pwsid='NC0351070']"),
                          "Johnston Co-West: the two sell to each other")
                if width in (1440, 390):
                    page.eval_on_selector("#tree", "(e) => e.scrollIntoView()")
                    shot = os.path.join(args.shots, f"tree-{width}.png")
                    page.screenshot(path=shot)
                    print(f"      screenshot {shot}")
                if width == 1440:
                    harnett = "#tree-body li[data-pwsid='NC0343045'] > details"
                    check(page.eval_on_selector(harnett, "(d) => !d.open"), "a river system's branch starts closed")
                    page.focus(harnett + " > summary")
                    page.keyboard.press("Enter")
                    check(page.eval_on_selector(harnett, "(d) => d.open") and page.is_visible("#tree-body li[data-pwsid='NC0351070']"),
                          "Enter on Harnett Regional opens its branch")
                    page.eval_on_selector("#tree-body li[data-pwsid='NC0351070'] > b", "(e) => e.scrollIntoView({ block: 'center' })")
                    page.screenshot(path=os.path.join(args.shots, "tree-1440-branch.png"))
                    page.focus(harnett + " > summary")
                    page.keyboard.press("Enter")
                    page.eval_on_selector("#tree", "(e) => e.scrollIntoView({ block: 'start' })")
                    check(page.evaluate(ON_TOP), "scrolled to the top of the pane, the lead shows above the call list's sticky header")
                    page.screenshot(path=os.path.join(args.shots, "tree-1440-top.png"))
                    open_pages = pdf_pages(page)
                    check(open_pages == closed_pages + 1, f"print with the tree open: {open_pages} pages, one more than closed")
                    check(page.evaluate("document.querySelectorAll('.tree-list details:not([open])').length") == 7,
                          "after the print the seven river branches are closed again")

                    want_cut = expected(ASHEBORO, CUT)
                    page.goto(base + f"?start={ASHEBORO}&cut={CUT}")
                    page.wait_for_function("document.querySelectorAll('#sheet .struck').length > 0", timeout=60000)
                    open_tree(page)
                    page.wait_for_function(f"window.__firstCall.tree?.cut === {CUT!r}", timeout=30000)
                    t = page.evaluate("window.__firstCall.tree")
                    check(t["systems"] == len(want_cut["nodes"]) and t["records"] == want_cut["records"] and t["people"] == want_cut["people"],
                          f"struck: {t['systems']} systems, {t['records']} records, {t['people']:,} people, as the Node run without {CUT}")
                    note = page.text_content("#tree-cut")
                    check("JOHNSTON CO-WEST buys from HARNETT REGIONAL WATER" in note and CUT in note, f"struck: the tree names the record ({note})")
                    page.click("[data-undo-cut]")
                    page.wait_for_function(f"window.__firstCall.tree?.cut == null && window.__firstCall.tree.systems === {len(nodes)}", timeout=30000)
                    check(page.locator("#tree-cut").count() == 0, f"Undo with the tree open redraws it at {len(nodes)}")

                    page.goto(base + f"?start={STORM}")
                    page.wait_for_function("document.body.dataset.stage === 'done' && window.__firstCall.view?.sources", timeout=60000)
                    open_tree(page)
                    t, v = page.evaluate("[window.__firstCall.tree, window.__firstCall.view]")
                    check(t["systems"] == v["systems"] and t["people"] == v["people"] and t["roots"] == v["river"],
                          f"storm: the tree holds the storm list's {t['systems']} systems, {t['people']:,} people, {t['roots']} river systems")
                    check("below the outfalls in this box" in page.text_content("#tree-lead"), "storm: the lead says the box")
                    page.goto(base)
                    page.wait_for_function(DONE, timeout=60000)
                    check(worker_ready(page), "the worker is active after a visit")
                    ctx.set_offline(True)
                    page.reload()
                    page.wait_for_function(DONE, timeout=60000)
                    open_tree(page)
                    off = page.evaluate("window.__firstCall.tree")
                    check(off["systems"] == len(nodes), f"network off: the tree opens from the cache ({off['systems']} systems)")
                    ctx.set_offline(False)
                check(not errors, f"{width} px: no console errors {errors[:2]}")
                ctx.close()
            browser.close()
    finally:
        server.terminate()
        server.wait()
    if fails:
        sys.exit(f"{len(fails)} tree checks failed")
    print("\nall tree checks passed")


if __name__ == "__main__":
    main()
