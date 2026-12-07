"""Recapture the Devpost gallery (docs/img/devpost/NN.png) from the page served locally.

    /usr/bin/python3 tools/gallery.py [--port 8997] [--only 01,04] [--out docs/img/devpost]

The captions, and the test that pins each number, are in docs/img/devpost/captions.md.

Serves web/ itself, opens each frame at 1440 x 960 (3:2, Devpost's gallery shape) in headless Chrome with every non-local request
aborted (no key, no network), waits on the page's own done signals, and saves the screenshot as taken.
Files over 400 KB are reduced to a 256-color palette (no dithering); the pixels are otherwise untouched.
"""
import argparse, functools, http.server, os, subprocess, sys, threading, time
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


# file: (query, steps, extra init script, stage to wait for, text that must be on screen before the shot).
# Upload order is file order. Offline frames set navigator.onLine false so the page takes its recorded
# responses and says so, instead of retrying aborted live calls. 09 is the schema figure, not a page.
OFFLINE = "Object.defineProperty(Navigator.prototype, 'onLine', { get: () => false });"
FRAMES = {
    "01": (ASH, f_list, None, "done", "The other 67 are reached through water sales."),
    "02": (ASH, f_second, OFFLINE, "done", "139 of 139 hops match EPA and USGS records"),
    "03": (ASH, f_holds, None, "done", "143 of them are enough to give the same 77 systems"),
    "04": (ASH, f_time, None, "done", "6 joined and 6 left"),
    "05": (ASH, f_tree, None, "done", "read 72 sale records"),
    "06": (ASH + "&pace=slow", f_radius, None, "radius", "The circle holds 2 of the 10 systems the notice named."),
    "07": (ASH, f_holly, None, "done", "174.4 river km to the intake"),
    "08": (ASH, f_upstream, None, "done", "609 permitted outfalls upstream"),
    "10": (ASH, f_plan, None, "done", "16 operators"),
    "11": (ASH, f_zones, None, "done", "21 call lists cover the basin"),
    "12": ("?start=box:35.5,-80.3,36.4,-78.8", f_storm, None, "done", "2,129,292"),
    "13": ("?start=pin:36.08587,-79.79704", f_diesel, None, "done", "7.4 days downstream, not 3.4"),
}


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
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *x):
            pass

    handler = functools.partial(Quiet, directory=os.path.join(ROOT, "web"))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{a.port}/"
    only = a.only.split(",") if a.only else None
    if not only or "09" in only:  # the schema figure: tools/schema_figure.py renders docs/img/schema.svg
        out = os.path.join(a.out, "09.png")
        subprocess.run([sys.executable, os.path.join(ROOT, "tools/schema_figure.py"), "--png", out], check=True)
        print(f"09.png {shrink(out) // 1000} KB")
    names = [n for n in FRAMES if not only or n in only]
    with sync_playwright() as p:
        br = p.chromium.launch(channel="chrome")
        for n in names:
            q, step, init, stage, want = FRAMES[n]
            ctx = br.new_context(viewport={"width": W, "height": H}, service_workers="block")
            if init:
                ctx.add_init_script(init)
            ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
            pg = ctx.new_page()
            pg.goto(base + q)
            pg.wait_for_function(f"document.body.dataset.stage === '{stage}'", timeout=90000)
            step(pg)
            time.sleep(2 if stage == "radius" else 1.5)  # the circle draws in; transitions settle
            if want not in pg.evaluate("document.body.innerText"):
                sys.exit(f"{n}: {want!r} is not on screen; nothing saved")
            box = pg.get_by_text(want, exact=False).last.bounding_box()  # the key line, not only somewhere in the page
            if not box or box["y"] < 0 or box["y"] + box["height"] > H or box["x"] < 0 or box["x"] + box["width"] > W:
                sys.exit(f"{n}: {want!r} is outside the {W} x {H} frame ({box}); nothing saved")
            path = os.path.join(a.out, f"{n}.png")
            pg.screenshot(path=path)
            print(f"{n}.png {shrink(path) // 1000} KB")
            ctx.close()
        br.close()
    srv.shutdown()


if __name__ == "__main__":
    main()
