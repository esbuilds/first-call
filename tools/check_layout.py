"""Layout checks in headless Chrome: phone widths, the desktop grid and the print sheet.

    python3 tools/check_layout.py [--port 8751] [--pdf out.pdf]

Not part of `make test`: it needs Playwright for Python (`pip install playwright`) and a
Chromium. It serves web/ on 127.0.0.1 itself, on a port it first checks is free, and stops
that server by PID when it is done. Set FIRST_CALL_CHROME to a Chrome or headless-shell binary
if Playwright's own browser is not installed.

What it checks, on the Asheboro call list (77 systems, every buyer list open):
- 390 px and 360 px wide: the page does not scroll sideways, no two cells of a row overlap,
  and every row still shows its SDWIS contact.
- 1440 px wide: the six columns are 22, name, 172 (the phone with its ADMIN LINE or YOUR NUMBER label), 44, 76 and 60 px on one line (8 px gaps), and
  one load makes 29 requests (wave 14 adds data/first-rows.json), all to this server (the README's per-load count).
- 390, 360, 1024, 1100 and 1440 px: the finished map keeps the outfall in view.
- 390 and 360 px: the answer strip and the headline, then a short map strip (100 to 200 px), then the first call,
  inside the first screen; the proof lines come after it.
- Asheboro, Greensboro, Coats and Outfall 002 at 1440, 390 and 360 px: no map name overlaps another, leaves the neatline,
  sits under the caption, legend or a control, or has lit river under it; Asheboro names its five towns at 1440, and
  under 600 px the strip names only the town nearest the start and Wilmington.
- 390 px, a pin at NC DEQ report 202601763 in Durham: the incident block names Sandy Creek and its metres,
  and warns that a closer stream is not in this river network.
- Outfall 002 at 1440x900: the consent order's one-hour duty line sits on the first screen above row 1, and row 1 ends on it.
- Print (US letter): no cell runs into its neighbour or out of its column, the sheet is two pages,
  and every buyer row keeps a space or newline before "buys from" (print makes the note inline).
- The eval board (eval.html) at 1440 and 390 px: the recorded answers paint within 2 s of navigation,
  every request goes to this server, the tab grades every run (with the graph on Asheboro names all
  77 in the dry-run fixture), and nothing scrolls sideways.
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
import time

from playwright.sync_api import sync_playwright
import ui_reveal  # noqa: F401  (opens the tab or menu that holds a control before pressing it)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# For each row, header and buyer line: text that overlaps a later cell's text, and text that
# leaves its own cell sideways. Rects come from the text itself, not the cell boxes.
CELLS = """(clip) => {
  const rects = (el) => { const r = document.createRange(); r.selectNodeContents(el);
    return [...r.getClientRects()].filter((q) => q.width > 0); };
  const out = { lines: 0, overlaps: [], clipped: [], contacts: 0 };
  for (const line of document.querySelectorAll('.sys > .rowline, .buyer, .cols')) {
    out.lines++;
    const kids = [...line.children].filter((k) => rects(k).length);
    const last = line.lastElementChild.getBoundingClientRect();
    if (!line.matches('.cols') && last.width >= 60 && last.height > 0) out.contacts++;
    const label = line.textContent.replace(/\\s+/g, ' ').trim().slice(0, 48);
    for (let i = 0; i < kids.length; i++) {
      const box = kids[i].getBoundingClientRect();
      for (const a of rects(kids[i])) {
        if (clip && (a.left < box.left - 0.5 || a.right > box.right + 0.5)) out.clipped.push(label);
        for (let j = i + 1; j < kids.length; j++) for (const b of rects(kids[j])) {
          if (a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5)
            out.overlaps.push(label);
        }
      }
    }
  }
  return out;
}"""


def NOTE_PX(width):
    """Wave 14: the people-served note's height on the first screen below 1200 px (0 from 1200 px up)."""
    return 40 if width < 1200 else 0


def launch(p):
    paths =[os.environ.get("FIRST_CALL_CHROME")] + sorted(glob.glob(os.path.expanduser(
        "~/Library/Caches/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-*/chrome-headless-shell")), reverse=True)
    try:
        if not paths[0]:
            return p.chromium.launch()
    except Exception:
        pass
    for path in paths:
        if path and os.path.exists(path):
            return p.chromium.launch(executable_path=path)
    return p.chromium.launch(channel="chrome")


def skip_story(page, timeout=30000):
    """Wave 11: Asheboro (no ?start, or ?start=NC0026123001) opens on the finished list; other starts and the menu's
    picks still play their story. Press Skip only while a story is playing, then the stage is done either way."""
    page.wait_for_function("document.body.dataset.stage === 'done' || !!document.querySelector('[data-skip]')", timeout=timeout)
    if page.evaluate("document.body.dataset.stage !== 'done'"):
        page.click("[data-skip]", timeout=timeout)


def load(page, url):
    page.goto(url)
    skip_story(page, 20000)
    page.wait_for_function("/\\b77\\b/.test(document.querySelector('.counter')?.innerText || document.body.innerText)", timeout=30000)
    page.wait_for_function("document.querySelectorAll('#sheet > .sys').length === 10", timeout=30000)
    page.wait_for_timeout(1500)
    page.evaluate("document.querySelector('#expandall')?.click()")
    page.wait_for_timeout(400)


START_IN_VIEW = """() => {
  const box = document.getElementById('map').getBoundingClientRect();
  const s = document.querySelector('#map .outfall-icon')?.getBoundingClientRect();
  return !!s && s.left >= box.left && s.right <= box.right && s.top >= box.top && s.bottom <= box.bottom;
}"""


# Map lettering, read from the page rather than from map.js's own placer: every shown town name and every
# river-name glyph as a box, the names that share a box, boxes outside the neatline or under the caption,
# legend, zoom, scale or start marker, and boxes with lit river under them (pixels of the lit river's colour on the
# map canvas: --map-sewer, the dark plate's white since wave 7 H, else --sewer).
LABELS = """() => {
  const map = document.getElementById('map'), box = map.getBoundingClientRect();
  const inset = parseFloat(getComputedStyle(map, '::after').inset) || 0;
  const labels = [];
  for (const s of map.querySelectorAll('.place')) {
    if (getComputedStyle(s).visibility !== 'hidden') labels.push({ name: s.textContent, rects: [s.getBoundingClientRect()] });
  }
  for (const t of map.querySelectorAll('.lettering text')) {
    if (getComputedStyle(t).display === 'none' || getComputedStyle(t.ownerSVGElement).visibility === 'hidden') continue;
    const m = t.getScreenCTM(), rects = [];
    for (let i = 0; i < t.getNumberOfChars(); i++) {
      const e = t.getExtentOfChar(i);
      if (!e.width) continue;
      const [a, b] = [[e.x, e.y], [e.x + e.width, e.y + e.height]].map(([x, y]) => new DOMPoint(x, y).matrixTransform(m));
      rects.push({ left: a.x, top: a.y, right: b.x, bottom: b.y });
    }
    labels.push({ name: t.textContent, rects });
  }
  const meet = (a, b) => a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5;
  const furniture = [...map.parentElement.children].filter((k) => k !== map)
    .concat([...map.querySelectorAll('.leaflet-control, .outfall-icon, .pin-icon')]).map((k) => k.getBoundingClientRect());
  const canvas = map.querySelector('.leaflet-overlay-pane canvas'), cr = canvas.getBoundingClientRect();
  const ctx = canvas.getContext('2d'), sx = canvas.width / cr.width, sy = canvas.height / cr.height;
  const root = getComputedStyle(document.documentElement);
  const litHex = (root.getPropertyValue('--map-sewer').trim() || root.getPropertyValue('--sewer').trim()).replace('#', '');
  const [lr, lg, lb] = [0, 2, 4].map((i) => parseInt(litHex.slice(i, i + 2), 16));
  const navy = (r) => {
    const x = Math.max(0, Math.floor((r.left - cr.left) * sx)), y = Math.max(0, Math.floor((r.top - cr.top) * sy));
    const w = Math.min(canvas.width - x, Math.ceil((r.right - r.left) * sx)), h = Math.min(canvas.height - y, Math.ceil((r.bottom - r.top) * sy));
    if (w <= 0 || h <= 0) return 0;
    const d = ctx.getImageData(x, y, w, h).data;
    let n = 0;
    for (let i = 0; i < d.length; i += 4) if (Math.abs(d[i] - lr) + Math.abs(d[i + 1] - lg) + Math.abs(d[i + 2] - lb) < 60) n++;
    return n;
  };
  const out = { names: labels.map((l) => l.name), overlaps: [], outside: [], covered: [], lit: [] };
  labels.forEach((l, i) => {
    for (const k of labels.slice(i + 1)) if (l.rects.some((a) => k.rects.some((b) => meet(a, b)))) out.overlaps.push(`${l.name} / ${k.name}`);
    if (l.rects.some((r) => r.left < box.left + inset || r.top < box.top + inset || r.right > box.right - inset || r.bottom > box.bottom - inset)) out.outside.push(l.name);
    if (l.rects.some((r) => furniture.some((f) => meet(r, f)))) out.covered.push(l.name);
    if (l.rects.some((r) => navy(r) > 0)) out.lit.push(l.name);
  });
  return out;
}"""
TOWNS = ["Asheboro", "Sanford", "Fayetteville", "Wilmington", "Raleigh"]
PLACES = TOWNS + ["Greensboro", "Lillington", "Dunn"]  # data/places.json


def start_in_view(page):
    page.wait_for_function("document.body.dataset.stage === 'done'", timeout=30000)
    page.wait_for_timeout(2000)  # the final flyToBounds runs 0.8 s
    return page.evaluate(START_IN_VIEW)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8751)
    ap.add_argument("--pdf", help="also keep the printed sheet here")
    args = ap.parse_args()

    probe = socket.socket()
    in_use = probe.connect_ex(("127.0.0.1", args.port)) == 0
    probe.close()
    if in_use:
        sys.exit(f"Port {args.port} is in use. Pass --port with a free one.")
    server = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", os.path.join(ROOT, "web"), str(args.port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{args.port}/?start=NC0026123001"
    fails = []

    def check(ok, text):
        print(("ok    " if ok else "FAIL  ") + text)
        if not ok:
            fails.append(text)

    try:
        time.sleep(1)
        with sync_playwright() as p:
            browser = launch(p)
            for width, height in ((390, 844), (360, 800)):
                page = browser.new_page(viewport={"width": width, "height": height})
                load(page, url)
                sw = page.evaluate("document.documentElement.scrollWidth")
                cells = page.evaluate(CELLS, False)
                check(sw <= width, f"{width} px: scrollWidth {sw}, no sideways scroll")
                check(not cells["overlaps"], f"{width} px: {len(cells['overlaps'])} overlapping cells in {cells['lines']} lines {cells['overlaps'][:3]}")
                check(cells["contacts"] == 77, f"{width} px: {cells['contacts']} of 77 rows show their contact")
                check(start_in_view(page), f"{width} px: the finished map keeps the outfall in view")
                # Phone order (wave 11): the answer (its card, which systems), a short map strip, then the first call, which
                # ends inside the first screen; the proof lines and the tabs follow it. What Relate ran sits in the Tools tab.
                y = page.evaluate("""() => Object.fromEntries([['sales', '#sales-mode'], ['proof', '.prooflines'],
                    ['caption', '#caption'], ['first', '#sheet > .sys:first-child'], ['map', '#map']]
                  .map(([k, s]) => { const r = document.querySelector(s).getBoundingClientRect(); return [k, [r.top + scrollY, r.bottom + scrollY, r.height]]; }))""")
                strip = y["sales"][2] > 0 and y["sales"][1] <= y["map"][0] and y["proof"][2] > 0 and y["proof"][0] >= y["first"][1]
                check(strip, f"{width} px: #sales-mode above the map, the proof lines after the first call")
                # Wave 14: under 1200 px the people-served note sits on its own line (about 21 px at 1024, 38 px at 390),
                # so the first call ends that much lower; NOTE_PX is that allowance, 0 on wide screens.
                check(y["caption"][0] < y["map"][0] < y["first"][0] and 100 <= y["map"][2] <= 200 and y["first"][1] <= height + NOTE_PX(width),
                      f"{width} px: headline, then a {y['map'][2]:.0f} px map strip, then the first call (ends at {y['first'][1]:.0f} of {height} px)")
                # polish4: the tabs sit above the list, the Sample handoff box after its last row. Wave 13 (cold judge 7): the
                # conservative count is off the first screen and stays in the note behind the "*" by people served.
                o = page.evaluate("""() => { const t = (s) => document.querySelector(s).getBoundingClientRect().top;
                  const rows = document.querySelectorAll('#sheet > .sys');
                  return [t('.lenses') < rows[0].getBoundingClientRect().top, t('#sample-drill') >= rows[rows.length - 1].getBoundingClientRect().bottom,
                    document.querySelector('#caption').innerText, document.getElementById('capnote').textContent] }""")
                check(o[0] and o[1], f"{width} px: tabs above the list, the Sample handoff box after its last row {o[:2]}")
                check("47 systems" not in o[2] and "47 systems, 1,069,372 people" in o[3], f"{width} px: the conservative count is behind the * only ({o[3][-120:]!r})")
                # Wave 13: 44 px tap targets for every number, "+N buyers", Print call sheet and Copy list; the number column is labeled.
                page.evaluate("document.getElementById('expandall').getAttribute('aria-expanded') !== 'true' && document.getElementById('expandall').click()")
                tap = page.evaluate("""() => { const hs = (s) => [...document.querySelectorAll(s)].filter((e) => e.offsetParent).map((e) => e.getBoundingClientRect().height);
                  return { tel: hs('#sheet a.phone'), buyers: hs('#sheet .bt[data-buyers], #sheet [data-packet], #by-number'), tools: hs('#print-sheet, #copy-list'),
                    label: document.querySelector('.cols').innerText } }""")
                small = {k: min(v) for k, v in tap.items() if k != "label" and (not v or min(v) < 44)}
                check(not small and len(tap["tel"]) >= 70 and len(tap["tools"]) == 2, f"{width} px: {len(tap['tel'])} numbers, {len(tap['buyers'])} buyer toggles, Print and Copy all at least 44 px tall {small}")
                check("Public administrative contact (SDWIS)" in tap["label"], f"{width} px: the number column is labeled ({tap['label']!r})")
                bar = page.evaluate("document.querySelector('#cypher > summary').innerText")
                check(bar.startswith("See the Cypher behind this list"), f"{width} px: the closed Cypher bar invites the click, short ({bar!r})")
                pb = page.evaluate("(() => { const b = document.getElementById('proofbar'), r = b.getBoundingClientRect(); return [b.querySelector('summary').innerText, b.open, r.top + scrollY, document.getElementById('map').getBoundingClientRect().top + scrollY]; })()")
                check(re.fullmatch(r"77 systems · computed in this tab · [0-9.]+ ms", pb[0].strip()) is not None and not pb[1] and (width < 380 or pb[2] < pb[3]),
                      f"{width} px: the proof's first line {'after the list' if width < 380 else 'above the map strip'}, the rest one tap away ({pb[:2]})")
                page.close()

            # Wave 12 (H1): the call list on the first screen of a wide window, with phones: rows 1 to 4 at 1440x900, row 1 at
            # 1024x768. The idle Sample handoff box gives its room back (its Play control sits on the list's own line).
            for width, height, n in ((1440, 900, 4), (1024, 768, 1)):
                page = browser.new_page(viewport={"width": width, "height": height})
                page.goto(url)  # not load(): it presses Expand all; a judge's first screen has the groups closed
                skip_story(page, 20000)
                page.wait_for_function("document.body.dataset.stage === 'done' && document.querySelector('#sheet > .sys')", timeout=30000)
                # Wave 13 (cold judge 7): the first rows paint at full strength, with no fade-in a screenshot could catch.
                faded = page.evaluate("""() => [...document.querySelectorAll('#sheet > .sys, .cols, .answerblock')].flatMap((el) => {
                  const out = []; for (let e = el; e; e = e.parentElement) if (getComputedStyle(e).opacity !== '1') out.push(e.className || e.id); return out; })""")
                check(not faded, f"{width}x{height}: the headline, list header and rows paint at full strength ({faded[:3]})")
                bar = page.evaluate("document.querySelector('#cypher > summary').innerText")
                check(bar.startswith("See the one Cypher statement behind this list"), f"{width}x{height}: the closed Cypher bar invites the click ({bar!r})")
                # Wave 13: the proof on the first screen, above the Cypher bar, every part read at runtime: the systems and this
                # load's ms, the statement's own pattern, the engine's version (CALL dbms.components()), the store's counts from
                # the engine, the data date the page shows, and the last Source check pass. Under 1280 px only its first line shows.
                pl = page.evaluate("[document.getElementById('proofbar').innerText, document.getElementById('proofbar').getBoundingClientRect().bottom, document.getElementById('cypher').getBoundingClientRect().top]")
                first = r"77 systems · computed in this tab · [0-9.]+ ms"
                # The last line is the Source check pass: the #checked block's when it is filled (check_cro.checked_card), else the recorded run.
                from check_cro import checked_card  # noqa: E402 (check_cro imports this module at its top)
                exp = checked_card()
                last = re.escape(exp["strip"]) if exp else r"139 of 139 hops matched EPA and USGS, recorded Dec 2"
                full = (first + r"\nALL SHORTEST \(:Outfall\)…-\[:FLOWS_TO\]->\{0,200\}…\(:Intake\)…<-\[:BUYS_FROM\]-\{0,3\}\(:Utility\)\n"
                        r"relate-wasm 1\.6\.0 · 12,874 nodes, 19,046 relationships · SDWIS and NPDES data fetched November 13, 2026\n" + last)
                check(re.fullmatch(full if width >= 1280 else first, re.sub(r"\n+", "\n", pl[0].strip())) is not None and pl[1] <= pl[2] + 1 and pl[2] <= height,
                      f"{width}x{height}: the proof above the Cypher bar, on the first screen ({pl[0]!r})")
                page.wait_for_timeout(1500)
                bottom = page.evaluate(f"document.querySelector('#sheet > .sys:nth-child({n})').getBoundingClientRect().bottom")
                check(bottom <= height + NOTE_PX(width), f"{width}x{height}: row {n} of the call list ends at {bottom:.0f}, on the first screen")
                page.close()

            # Wave 13 (outside review): before the tab's own run returns, the strip says the list is the saved one and gives no time.
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.route("**/relate_bg.wasm", lambda r: r.abort())
            page.goto(url)
            page.wait_for_function("!document.getElementById('answer').hidden", timeout=20000)
            sv = page.inner_text("#proofbar")
            check(re.fullmatch(r"Saved Asheboro list, built [A-Z][a-z]+ \d{1,2}, \d{4}\. Relate is computing it in this tab\.", sv.strip()) is not None and "ms" not in sv and "computed" not in sv,
                  f"saved first paint: the strip names the saved list, no time ({sv!r})")
            page.close()

            # Wave 13 (J7 step 5): the buyer line, own_source tags, seller packets and By number on Asheboro's list at 1440.
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.add_init_script("navigator.clipboard.writeText = async (t) => { window.__copied = t; };")
            page.goto(url)
            skip_story(page, 20000)
            page.wait_for_function("document.body.dataset.stage === 'done' && document.querySelectorAll('[data-packet]').length", timeout=30000)
            check(page.inner_text("#buyerline") == "67 buy water from these systems; 61 of them buy all their water. The graph records who buys water from whom, "
                  "not who notifies whom; each buyer is listed with its own SDWIS contact.", f"step 5: the buyer line ({page.inner_text('#buyerline')!r})")
            tags = page.evaluate("[...document.querySelectorAll('#sheet .buyer small')].map((e) => e.textContent)")
            order = page.evaluate("document.getElementById('buyerline').getBoundingClientRect().top > document.querySelector('#sheet > .sys:last-child').getBoundingClientRect().top")
            check(order, "step 5: the buyer line follows the list")
            n_all, n_own = sum("; buys all its water" in t for t in tags), sum("; also has its own source" in t for t in tags)
            check((n_all, n_own) == (61, 6), f"step 5: buyer tags, 61 buy all their water and 6 also have their own source ({n_all}, {n_own})")
            packets = page.evaluate("Object.fromEntries([...document.querySelectorAll('[data-packet]')].map((b) => [b.dataset.packet, b.textContent]))")
            check(len(packets) == 18 and packets.get("NC0343045") == "Copy its buyers (16)", f"step 5: 18 packet buttons, Harnett's (16) ({len(packets)}, {packets.get('NC0343045')!r})")
            page.click('[data-packet="NC0343045"]')
            page.wait_for_function("window.__copied", timeout=5000)
            pk = page.evaluate("window.__copied").split("\n")
            check(pk[0].startswith("Systems on this list that buy water from HARNETT REGIONAL WATER (16), First Call, ") and pk[1] == "Numbers are SDWIS administrative contacts, not duty lines."
                  and pk[2] == "3.1  SPRING LAKE, TOWN OF  (910) 985-1819  11,725 people served" and len([x for x in pk if x[:1].isdigit()]) == 16,
                  f"step 5: Harnett's packet, a header, the numbers line and 16 direct buyers ({pk[:3]})")
            page.click("#by-number")
            page.wait_for_function("document.querySelector('#bynumber .bn-head')", timeout=10000)
            bn = page.evaluate("[document.querySelector('.bn-head').textContent, document.querySelectorAll('.bn > li').length, getComputedStyle(document.getElementById('sheet')).display]")
            check(bn[0] == "45 numbers reach all 77 systems." and bn[1] == 45 and bn[2] == "none", f"step 5: By number, 45 lines in place of the list ({bn})")
            page.evaluate("window.__copied = null")
            page.click("#copy-list")
            page.wait_for_function("window.__copied", timeout=5000)
            lines = page.evaluate("window.__copied").strip().split("\n")
            check(len(lines) == 46 and lines[0] == "No.\tPhone\tSystems on this number\tTheir list numbers", f"step 5: Copy list in By number, a header and 45 numbers ({len(lines)}, {lines[0]!r})")
            page.click("#by-number")
            check(page.is_visible("#sheet > .sys") and page.is_hidden("#bynumber"), "step 5: a second press brings the list back")
            page.close()

            # Wave 13 (publish 762370c, 1440x756, a common laptop height): the map keeps the coast in view, above the key and the
            # proof strip: the Wilmington label and the last river intake (row 10's) sit inside the visible map. Loaded at 756,
            # and loaded at 900 then made 756 (the window a judge shrinks, or a browser bar that appears; V7's refit, 0b194b0).
            for start_h, route in ((756, ""), (900, ""), (756, "?arrive=1"), (900, "?arrive=1")):
                page = browser.new_page(viewport={"width": 1440, "height": start_h})
                page.goto(url + route)
                skip_story(page, 20000)
                page.wait_for_function("document.body.dataset.stage === 'done' && document.querySelectorAll('#sheet > .sys').length === 10", timeout=30000)
                page.wait_for_timeout(2500)  # the fit flies 0.8 s
                if start_h != 756:
                    page.set_viewport_size({"width": 1440, "height": 756})
                    page.wait_for_timeout(2500)  # a resize refit (V7) flies too
                last = page.evaluate("(() => { const li = document.querySelector('#sheet > .sys:last-child'); return [li.dataset.pwsid, li.querySelector('.who b').title.replace(/^intake: /, '')]; })()")
                feats = json.load(open(os.path.join(ROOT, "web", "data", "intakes.geojson")))["features"]
                lon, lat = next(f["geometry"]["coordinates"] for f in feats if f["properties"]["pwsid"] == last[0] and f["properties"]["name"] == last[1])
                g = page.evaluate("""([lat, lon]) => { const m = document.getElementById('map').getBoundingClientRect(), k = document.querySelector('.mapwrap > .legend').getBoundingClientRect();
                  const wil = [...document.querySelectorAll('#map .place')].find((e) => /^\\s*WILMINGTON\\s*$/i.test(e.textContent))?.getBoundingClientRect();
                  const p = window.__firstCall.pointOf(lat, lon);
                  const visible = (x, y) => x >= 0 && x <= m.width && y >= 0 && m.top + y <= Math.min(m.bottom, k.top);
                  return { intake: [Math.round(p.x), Math.round(p.y), visible(p.x, p.y)], wil: wil ? [Math.round(wil.left), Math.round(wil.bottom), wil.left >= m.left && wil.right <= m.right && wil.top >= m.top && wil.bottom <= Math.min(m.bottom, k.top)] : null,
                    mapBottom: Math.round(m.bottom), keyTop: Math.round(k.top) }; }""", [lat, lon])
                check(g["intake"][2] and g["wil"] and g["wil"][2], f"1440x756 (from {start_h}{route}): the last intake ({last[1]}) and the Wilmington label are inside the visible map, above the key ({g})")
                page.close()

            # Wave 13: on Outfall 002 at 1440x900 the order's one-hour duty to "downstream public water utilities" is on the
            # first screen, above the list, and row 1 still ends on it.
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(f"http://127.0.0.1:{args.port}/?start=NC0003573002")
            skip_story(page, 20000)
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=30000)
            page.wait_for_timeout(1500)
            d = page.evaluate("""() => { const r = (s) => document.querySelector(s).getBoundingClientRect();
              const duty = document.querySelector('#casecard .case-duty');
              return [duty ? duty.textContent : '', duty ? r('#casecard .case-duty').top : -1, duty ? r('#casecard .case-duty').bottom : 1e9, r('#sheet > .sys:first-child').top, r('#sheet > .sys:first-child').bottom] }""")
            check("downstream public water utilities" in d[0] and "one (1) hour" in d[0] and 0 <= d[1] and d[2] <= d[3] and d[4] <= 900,
                  f"Outfall 002, 1440x900: the one-hour duty at {d[1]:.0f} to {d[2]:.0f}, above row 1, which ends at {d[4]:.0f}")
            page.close()

            # map.fit once framed empty river here: a padding option that left no map won the zoom comparison.
            for width, height in ((1024, 800), (1100, 800)):
                page = browser.new_page(viewport={"width": width, "height": height})
                load(page, url)
                check(start_in_view(page), f"{width} px: the finished map keeps the outfall in view")
                page.close()

            page = browser.new_page(viewport={"width": 1440, "height": 900})
            requests, failed = [], []
            page.on("request", lambda r: requests.append(r.url))
            page.on("requestfailed", lambda r: failed.append(r.url))
            load(page, url)
            hosts = sorted({u.split("/")[2] for u in requests})
            check(len(requests) == 29 and hosts == [f"127.0.0.1:{args.port}"] and not failed,
                  f"1440 px: {len(requests)} requests in one load, to {', '.join(hosts)}, {len(failed)} failed")
            tracks = page.evaluate("getComputedStyle(document.querySelector('.sys > .rowline')).gridTemplateColumns").split()
            boxes = page.evaluate("[...document.querySelector('.sys > .rowline').children].map((k) => { const b = k.getBoundingClientRect(); return [b.left, b.top]; })")
            lefts, tops = [b[0] for b in boxes], [b[1] for b in boxes]
            fixed = [tracks[0]] + tracks[2:]  # the name is the 1fr column (B5: name first, phone second)
            check(len(tracks) == 6 and fixed == ["22px", "172px", "44px", "76px", "60px"], f"1440 px: columns {' '.join(tracks)}")
            # Name first on screen: rank, name, phone, river km, hours, people (cells 1, 2, 6, 3, 4, 5 of the markup).
            seen = [lefts[i] for i in (0, 1, 5, 2, 3, 4)]
            check(seen == sorted(set(seen)) and max(tops) - min(tops) < 16, "1440 px: the six cells of a row sit on one line: rank, name, phone, km, hours, people")
            check(page.evaluate("document.documentElement.scrollWidth") <= 1440, "1440 px: no sideways scroll")
            check(start_in_view(page), "1440 px: the finished map keeps the outfall in view")
            # A permit ICIS marks terminated is tagged in the picker (terminated_permits, read on first focus).
            page.fill("#find", "Cape Fear Manufacturing")
            try:
                page.wait_for_function("document.querySelector('#matches small')?.textContent.includes('permit terminated')", timeout=10000)
            except Exception:
                pass
            tag = page.inner_text("#matches li small")
            # Wave 13: the permit's town (web/data/towns.json, ICIS CITY) leads the tag.
            check(tag == "Leland · NC0000663001, permit terminated 2018", f"1440 px: the picker tags Cape Fear Manufacturing: {tag!r}")
            page.close()

            # Lettering on the finished map, all three starts, both widths: no name on another, off the sheet, under the
            # furniture or on the lit river; on the Asheboro sheet the five towns of the story are all named.
            # Wave 13: under 600 px the map names only the town nearest the start and Wilmington (Outfall 002 added).
            for name, start in (("Asheboro", "NC0026123001"), ("Greensboro", "pin:36.08587,-79.79704"), ("Coats", "pin:35.40662,-78.68063"), ("Outfall 002", "NC0003573002")):
                for width, height in ((1440, 900), (390, 844), (360, 800)):
                    page = browser.new_page(viewport={"width": width, "height": height})
                    page.goto(f"http://127.0.0.1:{args.port}/?start={start}")
                    skip_story(page, 20000)
                    start_in_view(page)
                    lab = page.evaluate(LABELS)
                    bad = lab["overlaps"] + lab["outside"] + lab["covered"] + lab["lit"]
                    check(not bad, f"{name}, {width} px: {len(lab['names'])} names clear of each other, the sheet edge, the furniture and the lit river {bad}")
                    if name == "Asheboro" and width == 1440:
                        missing = [t for t in TOWNS if t not in lab["names"]]
                        check(not missing, f"{name}, {width} px: the five towns are named {missing}")
                    towns = sorted(n for n in lab["names"] if n in PLACES)
                    if name == "Asheboro" and width < 600:
                        check(towns == ["Asheboro", "Wilmington"], f"{name}, {width} px: the strip names Asheboro and Wilmington only {towns}")
                    if name == "Outfall 002" and width < 600:
                        check(towns == ["Fayetteville", "Wilmington"], f"{name}, {width} px: the strip names Fayetteville and Wilmington only {towns}")
                    page.close()

            # A hand pin names the stream it took and the metres to it: NC DEQ report 202601763 ("Ellerbe Creek",
            # Neuse side) takes Sandy Creek across the divide, so the block must say which stream it took.
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.goto(f"http://127.0.0.1:{args.port}/?start=pin:36.03023,-78.93553")
            skip_story(page, 20000)
            page.wait_for_selector("#pin-snap", timeout=30000)
            line = page.inner_text("#pin-snap")
            shown = page.evaluate("(() => { const r = document.querySelector('#pin-snap').getBoundingClientRect(); return r.width > 0 && r.right <= 390; })()")
            check(bool(re.fullmatch(r"Sandy Creek, 1,9\d\d m from the pin\. Nearest stream within 2 km\. Near a basin divide, check the stream name\.", line)) and shown,
                  f"390 px: the Durham pin names its stream and metres: {line!r}")
            # divide.json (fetched on this first pin) marks its cell: a closer stream is not in the river network.
            page.wait_for_selector("#pin-divide", timeout=10000)
            warn = page.inner_text("#pin-divide")
            check(warn == "A closer stream is not in this river network (it may drain to another basin). This list follows Sandy Creek.",
                  f"390 px: the Durham pin warns about the divide: {warn!r}")
            page.screenshot(path=os.path.join(tempfile.gettempdir(), "first-call-pin-390.png"))
            page.close()

            page = browser.new_page(viewport={"width": 720, "height": 960})
            load(page, url)
            page.emulate_media(media="print")
            page.wait_for_timeout(300)
            cells = page.evaluate(CELLS, True)
            # A printed row's name and its note stay apart: print makes <small> inline (D's video, wave 6).
            joined = page.evaluate("""() => [...document.querySelectorAll('#sheet .buyer .bname, #sheet .who')]
              .map((e) => e.innerText).filter((t) => /\\S(buys from|named in the notice)/.test(t))""")
            n_buyers = page.locator("#sheet .buyer .bname").count()
            check(n_buyers > 0 and not joined, f"print: a space or newline before \"buys from\" in all {n_buyers} buyer rows {joined[:3]}")
            check(not cells["overlaps"], f"print: {len(cells['overlaps'])} overlapping cells in {cells['lines']} lines {cells['overlaps'][:3]}")
            check(not cells["clipped"], f"print: {len(cells['clipped'])} cells run out of their column {cells['clipped'][:3]}")
            pdf = args.pdf or os.path.join(tempfile.mkdtemp(), "first-call-print.pdf")
            page.pdf(path=pdf, format="Letter", prefer_css_page_size=True)
            pages = len(re.findall(rb"/Type\s*/Page[^s]", open(pdf, "rb").read()))
            check(pages == 2, f"print: {pages} pages on US letter ({pdf})")

            for width, height in ((1440, 900), (390, 844)):
                page = browser.new_page(viewport={"width": width, "height": height})
                requests, failed = [], []
                page.on("request", lambda r: requests.append(r.url))
                page.on("requestfailed", lambda r: failed.append(r.url))
                page.goto(f"http://127.0.0.1:{args.port}/eval.html")
                page.wait_for_function("document.body.dataset.graded", timeout=30000)
                painted, graded = page.evaluate("[+document.body.dataset.painted, +document.body.dataset.graded]")
                arms = page.evaluate("document.querySelectorAll('.arm').length")
                ungraded = page.evaluate("[...document.querySelectorAll('[data-run]')].filter((e) => e.textContent.endsWith('grading')).length")
                hosts = sorted({u.split("/")[2] for u in requests})
                check(painted < 2000 and arms >= 6, f"eval, {width} px: {arms} answer columns painted {painted} ms after navigation (graded at {graded} ms)")
                check(hosts == [f"127.0.0.1:{args.port}"] and not failed, f"eval, {width} px: {len(requests)} requests, to {', '.join(hosts)}, {len(failed)} failed")
                check(ungraded == 0 and page.locator("#event-asheboro .arm-relate .grade").inner_text().startswith("Named 77 of 77"),
                      f"eval, {width} px: every run graded in the tab, {ungraded} left")
                check(page.evaluate("document.documentElement.scrollWidth") <= width, f"eval, {width} px: no sideways scroll")
                page.close()
            browser.close()
    finally:
        server.terminate()
        server.wait()
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
