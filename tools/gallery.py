"""Recapture the Devpost gallery stills (docs/img/devpost/*.png) from the page served locally; the printed sheet from the live site.

    /usr/bin/python3 tools/gallery.py [--port 8997] [--only 01,04] [--out docs/img/devpost]

The captions, and the test that pins each number, are in docs/img/devpost/captions.md.

Serves web/ itself, opens each frame at 1440 x 960 (3:2, Devpost's gallery shape) in headless Chrome with every non-local request
aborted (no key, no network), waits on the page's own done signals, and saves the screenshot as taken.
Files over 400 KB are reduced to a 256-color palette (no dithering); the pixels are otherwise untouched.
"""
import argparse, atexit, os, subprocess, sys, time
from playwright.sync_api import sync_playwright
import ui_reveal  # noqa: F401,E402  (wave 11: opens More before pressing a secondary tab)
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASH = "?start=NC0026123001"
LIMIT = 400_000
W, H = 1440, 960  # 3:2: Devpost shows its gallery at 3:2 and would letterbox or crop 16:10


TOP = """([sel, pad]) => { const r = document.querySelector('.right'), e = document.querySelector(sel);
  r.scrollTop += e.getBoundingClientRect().top - r.getBoundingClientRect().top - pad; }"""


def top(pg, sel, pad=0):
    """Scroll the right pane so sel sits pad px below the top of the frame (inside the sheet, clear the sticky header)."""
    pg.evaluate(TOP, [sel, pad])


def tab(pg, lens):
    pg.click(f'.lenses [data-lens="{lens}"]')
    top(pg, ".lenses")


def press(pg, name, done):
    """A proof card's press opens its tab and runs it; wait on the page's own done signal."""
    pg.click(f'.prooflines [data-try="{name}"]')
    pg.wait_for_function(done, timeout=180000)
    top(pg, ".lenses")


def arrive0(url):
    """The main page with ?arrive=0, so a still taken at stage 'done' is today's map, not the route mid-run (wave 13
    V7). Other pages, and a URL that already names an arrive mode (gallery 1's hold), are left as they are."""
    page = url.split("#")[0].split("?")[0]
    if "arrive=" in url or not (page.endswith("/") or page.endswith("index.html")):
        return url
    url, hash_ = (url.split("#", 1) + [""])[:2]
    return url + ("&" if "?" in url else "?") + "arrive=0" + (f"#{hash_}" if hash_ else "")


def f_list(pg):
    pass  # the List tab as the page opens


def f_radius(pg):
    pass  # handled by wait="radius": the story's first beat, before the river (a cold load lands on 77, so 06 loads ?pace=slow)


def f_oak(pg):
    pg.evaluate("""() => { const row = document.querySelector('#sheet [data-pwsid="NC0410020"]');
      const b = row.closest('.sys').querySelector('[data-buyers]');
      if (b.getAttribute('aria-expanded') !== 'true') b.click();
      row.querySelector('.buyer').click(); }""")
    pg.wait_for_selector('#sheet [data-pwsid="NC0410020"] .trail')
    top(pg, '#sheet [data-pwsid="NC0410020"]', 160)


def f_holly(pg):
    """The lead example (wave 12 flagship): Holly Springs' path and its receipt."""
    pg.evaluate("""() => { const row = document.querySelector('#sheet [data-pwsid="NC0392050"]');
      const b = row.closest('.sys').querySelector('[data-buyers]');
      if (b.getAttribute('aria-expanded') !== 'true') b.click();
      row.querySelector('.buyer').click(); }""")
    pg.wait_for_selector('#sheet [data-pwsid="NC0392050"] .trail')
    top(pg, '#sheet [data-pwsid="NC0392050"]', 160)


def f_upstream(pg):
    f_oak(pg)
    pg.click('#sheet [data-pwsid="NC0410020"] [data-upstream]')
    pg.wait_for_selector(".upstream [data-downstream]", timeout=60000)
    top(pg, ".upstream", 90)


def f_second(pg):
    press(pg, "second", "window.__firstCall.second?.matched != null")


def f_second_live(pg):
    """Gallery 9 (Dec 8): Source check run live; refuses to save if any answer came from the recorded file."""
    f_second(pg)
    fr = pg.evaluate("window.__firstCall.second.from")
    if fr["epa"]["recorded"] or fr["epa"]["none"] or fr["nldi"] != "live" or fr["fellBack"]:
        sys.exit(f"09: Source check did not run fully live ({fr}); nothing saved")


def f_holds(pg):
    press(pg, "holds", "window.__firstCall.holds?.done === true")


def f_time(pg):
    press(pg, "time", "window.__firstCall.time != null")


def f_tree(pg):
    tab(pg, "tree")
    pg.click("#tree summary")
    pg.wait_for_function("window.__firstCall.tree != null", timeout=60000)
    top(pg, ".lenses")


def f_plan(pg):
    pg.click('#caption [data-q="river"]')
    pg.wait_for_function("document.getElementById('cypher').open")
    pg.click('.qview [data-view="plan"]')
    pg.wait_for_function("!document.getElementById('qplan').hidden && document.getElementById('qplan').innerText.length > 50")


def f_zones(pg):
    tab(pg, "tools")
    pg.click("#sweep summary")
    pg.click("[data-zone-map]")
    pg.wait_for_selector("#sweep .zonekey:not([hidden])")
    top(pg, ".lenses")


def f_storm(pg):
    pass  # the box start paints its own answer


def f_diesel(pg):
    tab(pg, "tools")
    pg.select_option("#flow", "2026-11-24")
    pg.wait_for_function("/7\\.4 days/.test(document.getElementById('flowline').textContent)", timeout=60000)
    top(pg, ".flowpick")


def f_shift2(pg):
    """Gallery 5: play the sample handoff, then open its link in a fresh context, as the next shift would (check_drill.py does
    the same). Returns the new page, which is the one photographed."""
    pg.evaluate("document.querySelector('[data-sample-start]').click()")  # the list tools' start button (presses the panel's Play)
    pg.wait_for_function("window.__firstCall.sample?.step === 'shift1' && window.__firstCall.sample.link", timeout=60000)
    link = arrive0(pg.evaluate("window.__firstCall.sample.link"))
    page2 = pg.context.browser.new_context(viewport={"width": W, "height": H}, service_workers="block").new_page()
    page2.goto(link)
    page2.wait_for_function("window.__firstCall?.sample?.step === 'handoff'", timeout=90000)
    return page2


def qscroll(pg, text, where="center", within="#cypher .qbody"):
    """Scroll the Cypher drawer's own body (.qbody, overflow auto) so the line holding `text` sits at its top or centre;
    the page itself doesn't scroll, so scrollIntoView alone left these lines below the frame."""
    pg.evaluate("""([text, where, within]) => { const box = document.querySelector(within);
      const w = document.createTreeWalker(box, NodeFilter.SHOW_TEXT); let e;
      for (let n; (n = w.nextNode());) if (n.textContent.includes(text)) { e = n.parentElement; break; }
      const off = e.getBoundingClientRect().top - box.getBoundingClientRect().top;
      box.scrollTop += where === "top" ? off - 12 : off - box.clientHeight / 2; }""", [text, where, within])


def f_plan_fields(pg):
    """Gallery 10: the Plan view, scrolled to the river walk's engine fields."""
    f_plan(pg)
    pg.wait_for_function("/Frontier declined/.test(document.getElementById('qplan').innerText)", timeout=30000)
    qscroll(pg, "Frontier declined")


def f_bynumber(pg):
    """Gallery 8 (Dec 8 night): By number, one line per listed number, the tab row at the top of the frame."""
    pg.click("#by-number")
    pg.wait_for_selector("#bynumber:not([hidden]) .bn-head")
    top(pg, ".lenses")


def f_board(pg):
    pg.evaluate("document.querySelector('#two-agents').scrollIntoView({block: 'start'})")


def f_none(pg):
    pass


# The Devpost set. Its three GIFs are from tools/gifs.py (g5-handoff, g1-river, g4-fixes); the stills below are the
# other eleven, by file name, plus two frames kept for reshoots (13, the dropped diesel still; 16-reported). Each frame:
#   q       the page and query ("" is the main page); wait: a stage name for the main page, else a JS condition
#   step    what is pressed; it may return another page (a fresh context) to photograph instead
#   want    the key line: on screen and inside the 1440 x 960 frame, or nothing is saved
#   inframe more selectors that must sit inside the frame (gallery 1: the Print button and row 1's phone)
#   live    hosts let through besides the local server (Source check's agencies); every other request is aborted
#   inframe_text  more text that must sit inside the frame
#   pdf     the sheet: printed with page.pdf() from the LIVE site (its header prints the URL it came from), page 1 rasterized
#           at 1440 px wide and its top 960 px kept; want and also are checked in the PDF's own text
# Upload order: docs/img/devpost/captions.md (the 14-file set of Dec 8); the files keep their old names where a frame is recaptured.
LIVE = "https://esbuilds.github.io/first-call/"
AGENCIES = ("https://data.epa.gov/", "https://api.water.usgs.gov/")  # Source check's only hosts (web/second.js)
JS_EVAL = "document.body.dataset.painted"
JS_LOADED = "document.readyState === 'complete'"
FRAMES = {
    # Dec 8 (V7): the cover is the route's hold frame, every tag and the readout lit (?arrive=hold)
    "01": dict(q=ASH + "&arrive=hold", step=f_list, wait="js:document.body.dataset.arrive === 'hold'",
               want="For the duty officer after a discharge into a river",
               inframe=["#print-sheet", "#sheet [data-pwsid] a[href^='tel:']", ".arrive-tag.first", ".arrive-read"],
               inframe_text=["at least 188 h"]),
    "02-sheet": dict(q=ASH, pdf=True, want="Call sheet: Asheboro WWTP, Hasketts Creek",
                     also=["Phone numbers are SDWIS administrative contacts, not duty lines.", "Called"]),
    "04-order": dict(q="?start=NC0003573002", step=f_none, want="downstream public water utilities"),
    "05-shift2": dict(q=ASH, step=f_shift2, want="7 replies still apply"),
    "07": dict(q=ASH, step=f_holly, want="174.4 river km to the intake"),  # the flagship (main ad8f878): Holly Springs' path and receipt
    "13": dict(q="?start=pin:36.08587,-79.79704", step=f_none, want="Diesel in North Buffalo Creek, Greensboro"),
    # Dec 8: run live (only EPA and USGS let through), not the recorded fallback; the Dec 7 shot was offline
    "02": dict(q=ASH, step=f_second_live, live=AGENCIES, want="139 of 139 hops match EPA and USGS records"),
    "10": dict(q=ASH, step=f_plan_fields, want="Frontier declined: full-enumeration"),
    "17-bynumber": dict(q=ASH, step=f_bynumber, want="45 numbers reach all 77 systems."),
    "13-board": dict(q="eval.html", wait="js:" + JS_EVAL, step=f_board, want="57 of 57"),
    "03": dict(q=ASH, step=f_holds, want="143 of them are enough to give the same 77 systems",
               inframe_text=["Each deletion runs in a transaction"]),
    "15-judges": dict(q="judges.html#quick", wait="js:" + JS_LOADED, step=f_none, want="1322885"),
    # Dec 8 (W7): watch.html's default view, the routed DEQ reports upstream of an intake (15-reported.png in the 1.6 set)
    "16-reported": dict(q="watch.html", wait="js:document.body.dataset.ready === '1'", step=f_none,
                        want="At least eight reported overflows in 90 days of DEQ reports were upstream of a drinking water intake"),
}


def sheet(pg, path, n, texts):
    """Gallery 2: print the page (page.pdf fires beforeprint, which fills the sheet's header), check the PDF's own text, then
    rasterize page 1 at 1440 px wide and keep its top 960 px. No other edit."""
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        pdf = os.path.join(d, "sheet.pdf")
        pg.pdf(path=pdf, format="Letter", prefer_css_page_size=True)
        text = " ".join(subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True, check=True).stdout.split())
        miss = [t for t in texts if " ".join(t.split()).lower() not in text.lower()]  # the sheet's column heads print in capitals
        if miss:
            sys.exit(f"{n}: the printed sheet lacks {miss}; nothing saved")
        if "127.0.0.1" in text:
            sys.exit(f"{n}: the printed header carries 127.0.0.1; print it from the live site")
        subprocess.run(["pdftoppm", "-png", "-f", "1", "-l", "1", "-scale-to-x", str(W), "-scale-to-y", "-1", pdf, os.path.join(d, "p")], check=True)
        page1 = next(os.path.join(d, f) for f in os.listdir(d) if f.startswith("p") and f.endswith(".png"))
        Image.open(page1).crop((0, 0, W, H)).save(path)


def shrink(path):
    if os.path.getsize(path) > LIMIT:
        Image.open(path).convert("RGB").quantize(256, dither=Image.Dither.NONE).save(path, optimize=True)
    return os.path.getsize(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8997)
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default=os.path.join(ROOT, "docs/img/devpost"))
    a = ap.parse_args()
    # a process, not a thread: on Dec 8 a thread in this process starved while sync Playwright waited (page loads timed out)
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", os.path.join(ROOT, "web"), str(a.port)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    atexit.register(srv.terminate)  # also when a frame refuses to save (sys.exit)
    time.sleep(1)
    base = f"http://127.0.0.1:{a.port}/"
    only = a.only.split(",") if a.only else None
    if only and "09" in only:  # the schema figure (dropped from the 15-frame set; first to come back): tools/schema_figure.py renders docs/img/schema.svg
        out = os.path.join(a.out, "09.png")
        subprocess.run([sys.executable, os.path.join(ROOT, "tools/schema_figure.py"), "--png", out], check=True)
        print(f"09.png {shrink(out) // 1000} KB")
    names = [n for n in FRAMES if not only or n in only]
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome")
        for n in names:
            fr = FRAMES[n]
            here = LIVE if fr.get("pdf") else base  # the sheet prints its URL, so it comes from the live site
            ctx = br.new_context(viewport={"width": W, "height": H}, service_workers="block")
            if here == base:
                ok = (base, *fr.get("live", ()))
                ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(ok) else r.abort())  # one parameter: with two, Playwright passes the request as the second
            pg = ctx.new_page()
            pg.goto(here + fr["q"] if fr.get("pdf") else arrive0(here + fr["q"]))  # the sheet prints its URL: keep it the plain link
            wait = fr.get("wait", "done")
            pg.wait_for_function(wait[3:] if wait.startswith("js:") else f"document.body.dataset.stage === '{wait}'", timeout=90000)
            path = os.path.join(a.out, f"{n}.png")
            if fr.get("pdf"):
                sheet(pg, path, n, [fr["want"], *fr.get("also", [])])
            else:
                pg = fr["step"](pg) or pg
                time.sleep(1.5)  # transitions settle
                if fr["want"] not in pg.evaluate("document.body.innerText"):
                    sys.exit(f"{n}: {fr['want']!r} is not on screen; nothing saved")
                hits = pg.get_by_text(fr["want"], exact=False)  # the first copy that is visible: a hidden duplicate has no box
                key = next((h.bounding_box() for h in (hits.nth(i) for i in range(hits.count())) if h.is_visible()), None)
                boxes = [("key line", key)]
                boxes += [(sel, pg.locator(sel).first.bounding_box()) for sel in fr.get("inframe", [])]
                boxes += [(t, next((h.bounding_box() for h in pg.get_by_text(t, exact=False).all() if h.is_visible()), None))
                          for t in fr.get("inframe_text", [])]
                for what, box in boxes:  # inside the frame, not only somewhere in the page
                    if not box or box["y"] < 0 or box["y"] + box["height"] > H or box["x"] < 0 or box["x"] + box["width"] > W:
                        sys.exit(f"{n}: {what} is outside the {W} x {H} frame ({box}); nothing saved")
                pg.screenshot(path=path)
            print(f"{n}.png {shrink(path) // 1000} KB")
            ctx.close()
        br.close()


if __name__ == "__main__":
    main()
