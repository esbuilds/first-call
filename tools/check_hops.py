"""Hop Decay section of eval.html (wave 7 D): every number on screen is the one eval/hops/RESULTS.md holds.

    FIRST_CALL_CHROME=... /usr/bin/python3 tools/check_hops.py --port 8975

Serves web/ itself and stops that server by PID. At 1440 and 390 px it reads the section's two tables, its caption
and the chart's end labels, and checks each against the tables in RESULTS.md (written by eval/hops_report.py from the
run files, never typed in). Also: the caption is the coordinator's sentence, "Graph, both ways" holds only while the
graph's one-at-a-time and on-the-list numbers agree, no sideways scroll, no console error, all requests local.
Wave 9 A3: from the main page, the agent board strip lands on eval.html#two-agents with its table on the first screen
as the page paints (under 3 s on the page's own clock; tens of ms unloaded), at 1440 and 390 px, and at 1440 the Hop Decay chart starts within two screens of the top.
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
from playwright.sync_api import sync_playwright  # noqa: E402

CAPTION = ("Handed one named link at a time, the web agent confirms most of them; asked for the list, it rarely finds "
           "and joins them. One chain per system, the shortest of several.")
CELLS = "(sel) => [...document.querySelectorAll(sel + ' tr')].slice(1).map((r) => [...r.cells].map((c) => c.textContent.trim()))"


def tables(md: str) -> dict:
    """Each '## heading' of RESULTS.md -> its table rows as lists of cell strings."""
    out, head = {}, None
    for line in md.splitlines():
        if line.startswith("## "):
            head = line[3:].strip()
        elif head and line.startswith("|") and not line.startswith("|---"):
            out.setdefault(head, []).append([c.strip() for c in line.strip("|").split("|")])
    return {k: v[1:] for k, v in out.items()}  # drop each header row


def expected(md: str):
    t = tables(md)
    by_len = {(r[0], r[1]): r for r in t["By chain length: every hop right, and the board's chain accuracy"]}
    sets = {(r[0], r[1]): r for r in t["Chain hops and controls, never pooled"]}
    pos = {r[0]: r for r in t["Decay by hop position"]}
    lengths = sorted({int(k[1]) for k in by_len})
    rows = [[str(L), by_len[("web", str(L))][2], by_len[("web", str(L))][3], by_len[("web", str(L))][4],
             by_len[("web", str(L))][5], by_len[("graph", str(L))][3], by_len[("graph", str(L))][4]] for L in lengths]
    agents = [[name, sets[(a, "chain hops")][2], sets[(a, "controls")][2], *pos[a][1:5]]
              for a, name in (("web", "Web search"), ("graph", "Graph"))]
    pc = lambda cell: re.search(r"\((\d+)%\)", cell)[1]
    last = by_len[("web", str(lengths[-1]))], by_len[("graph", str(lengths[-1]))]
    labels = {f"Graph, both ways {pc(last[1][3])}%", f"Web, controls right {pc(sets[('web', 'controls')][2])}%",
              f"Web, one link at a time {pc(last[0][3])}%", f"Web, on the 2026-11-30 list {pc(last[0][4])}%"}
    graph_agrees = all(by_len[("graph", str(L))][3].split(" (")[1] == by_len[("graph", str(L))][4].split(" (")[1]
                       for L in lengths)
    return rows, agents, labels, graph_agrees


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8975)
    args = ap.parse_args()
    probe = socket.socket()
    in_use = probe.connect_ex(("127.0.0.1", args.port)) == 0
    probe.close()
    if in_use:
        sys.exit(f"Port {args.port} is in use. Pass --port with a free one.")
    rows, agents, labels, graph_agrees = expected(open(os.path.join(ROOT, "eval", "hops", "RESULTS.md")).read())
    server = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", os.path.join(ROOT, "web"),
                               str(args.port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    fails = []

    def check(ok, text):
        print(("ok    " if ok else "FAIL  ") + text)
        if not ok:
            fails.append(text)

    check(graph_agrees, "RESULTS.md: the graph's one-at-a-time and on-the-list shares agree, so one 'Graph, both ways' line is honest")
    try:
        time.sleep(1)
        with sync_playwright() as p:
            browser = launch(p)
            for width, height in ((1440, 900), (390, 844)):
                # The main page's board strip lands on the two-agent table, which is static HTML, so it is there at once.
                page = browser.new_context(viewport={"width": width, "height": height}, service_workers="block").new_page()
                page.goto(f"http://127.0.0.1:{args.port}/")
                page.wait_for_selector(".prooflines .board-strip", state="visible", timeout=30000)
                t = time.time()
                page.click(".prooflines .board-strip")
                page.wait_for_function("location.hash === '#two-agents' && document.getElementById('board-table')", timeout=10000)
                # The eval page's own clock (ms since its navigation) when the table is first on screen; the table is
                # static HTML, so this is its first paint. The click-to-table time also counts leaving the map.
                fcp = page.wait_for_function(f"(() => {{ const r = document.getElementById('board-table').getBoundingClientRect(); return r.top >= 0 && r.bottom <= {height} && Math.round(performance.now()); }})()", timeout=5000, polling="raf").json_value()
                took = time.time() - t
                cells = page.evaluate(CELLS, "#board-table")
                # ponytail: 3 s, not the 1 s the table takes (34 to 77 ms over nine trials on 2026-12-05): gates share this
                # machine, and the check is that nothing blocks the static table, not a benchmark.
                check(0 < fcp < 3000 and page.url.endswith("/eval.html#two-agents") and cells[0][2] == "57 of 57" and cells[1][2] == "3 of 57",
                      f"{width} px: the board strip lands on eval.html#two-agents, 57 of 57 and 3 of 57 on the first screen {fcp} ms after the eval page's navigation ({took:.2f} s from the click)")
                if width == 1440:
                    page.goto(f"http://127.0.0.1:{args.port}/eval.html")
                    page.wait_for_function("document.body.dataset.hops === '1'", timeout=30000)
                    top = page.evaluate("document.getElementById('hops-chart').getBoundingClientRect().top + scrollY")
                    check(top < 2 * height, f"{width} px: the Hop Decay chart starts {top:.0f} px down, inside two screens")
                page.context.close()
                page = browser.new_context(viewport={"width": width, "height": 900}).new_page()
                errors, hosts = [], set()
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("request", lambda r: hosts.add(r.url.split("/")[2]))
                page.goto(f"http://127.0.0.1:{args.port}/eval.html")
                page.wait_for_function("document.body.dataset.hops === '1'", timeout=30000)
                got_rows = page.evaluate(CELLS, "#hops-lengths")
                check(got_rows == rows, f"{width} px: the chain-length table is RESULTS.md's, {len(rows)} rows of 6 numbers")
                got_agents = page.evaluate(CELLS, "#hops-sets")
                check(got_agents == agents, f"{width} px: the links, controls and position table is RESULTS.md's")
                cap = page.text_content("#hops-caption")
                check(cap == CAPTION, f"{width} px: the caption is the agreed sentence")
                shown = set(page.eval_on_selector_all("#hops-chart > svg text.lab", "(ts) => ts.map((t) => t.textContent)"))
                check(shown == (labels if width >= 560 else set()),
                      f"{width} px: chart end labels {'match RESULTS.md: ' + ', '.join(sorted(shown)) if shown else 'left to the legend'}")
                check(page.evaluate("document.querySelectorAll('#hops-legend li').length") == 4, f"{width} px: legend of four")
                page.hover("#hops-chart .hit[data-length='2']")
                tip = page.text_content("#hops-tip")
                check(all(c in tip for c in rows[1][1:3] + [rows[1][5], rows[1][6]]),
                      f"{width} px: the hover at 2 links shows RESULTS.md's numbers")
                check(page.evaluate("document.documentElement.scrollWidth") <= width, f"{width} px: no sideways scroll")
                check(hosts == {f"127.0.0.1:{args.port}"} and not errors,
                      f"{width} px: requests to {', '.join(sorted(hosts))}, {len(errors)} console errors")
            browser.close()
    finally:
        server.terminate()
        server.wait()
    print("\n" + (f"{len(fails)} hops checks failed" if fails else "all hops checks passed"))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
