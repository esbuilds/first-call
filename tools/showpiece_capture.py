"""The showpiece's capture harness: frames of the map moment at fixed times, then an MP4 and a GIF.

    /usr/bin/python3 tools/showpiece_capture.py --trigger "[data-arrive-replay]" [--start NC0026123001] [--phone]
                                                [--every 100] [--secs 5] [--query "&arrive=1"] [--out DIR] [--port 9460]
    /usr/bin/python3 tools/showpiece_capture.py --measure [--port 9460]    # the map's draw budget, no frames

Serves web/ on 127.0.0.1 (ports 9460 to 9469 for wave 13 glow), opens ?start=<id>, waits for the finished list
and the route's first run,
then freezes the page's clock (Playwright's clock fakes Date, timers, requestAnimationFrame and performance.now),
clicks the trigger (--phone, where there is no Replay: the clock is frozen before the load and stepped to the first run) and steps the clock by --every ms, one screenshot per step: frame k is the page at exactly
k * every ms, however long a screenshot takes. The frames become moment.mp4 (H.264, 1000/every fps) and
moment.gif (ffmpeg palettegen/paletteuse, as tools/gifs.py makes the Devpost GIFs, last frame held 2 s), and
sheet.png, every fifth frame on one page for review. Look at sheet.png before handing anything over.

--measure loads Asheboro finished at 1440x900 and at 390x844 (and 390 again with the CPU slowed 4x, a phone's
pace) and prints, as JSON, the ms of a full redraw of the map's canvas, of a reprojection (viewreset, what a zoom
costs), of a moveend (the redraw plus the lettering pass), and the frame times while today's story plays.
"""
import argparse
import json
import os
import shutil
import socket
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from check_layout import launch  # noqa: E402  the headless shell, newest build first

ASHEBORO = "NC0026123001"
CAPTURES = os.path.expanduser("~/Desktop/Projects/relate-hackathon/build-2026-12-08/glow-captures")  # out of git, as gifs.py
DONE = "document.body.dataset.stage === 'done'"
SETTLED = DONE + " && document.body.dataset.arrive !== 'run'"  # the list, and the route's first run, finished
# Measure mode only: Leaflet's own init hook hands the harness the map, with no hook in the page.
GRAB_MAP = """(() => { let v; Object.defineProperty(globalThis, 'L', { configurable: true, get: () => v,
  set: (x) => { v = x; try { x.Map.addInitHook(function () { globalThis.__lmap = this; }); } catch (e) {} } }); })()"""
MEASURE = """async (n) => {
  const m = globalThis.__lmap, r = m.options.renderer, ctx = r._ctx;
  const flush = () => ctx.getImageData(0, 0, 1, 1); // the raster really ran, not just queued
  const time = (f, k) => { const out = []; for (let i = 0; i < k; i++) { const t = performance.now(); f(); flush(); out.push(performance.now() - t); } return out; };
  let layers = 0; for (let o = r._drawFirst; o; o = o.next) layers++;
  return { canvas: [r._container.width, r._container.height], layers,
    redraw: time(() => { r._redrawBounds = null; r._redraw(); }, n),
    viewreset: time(() => m.fire('viewreset'), Math.ceil(n / 3)),
    moveend: time(() => m.fire('moveend'), Math.ceil(n / 3)),
    // One lit line added, as a frame of the moment would: Leaflet redraws only its bounds, but the one polyline
    // of every reach crosses any bounds, so that clip still draws it.
    addline: time(() => { const c = m.getCenter(); L.polyline([[c.lat, c.lng], [c.lat + 0.05, c.lng + 0.05]], { renderer: r }).addTo(m); r._redraw(); }, n) };
}"""
ROUTE = """() => new Promise((done) => { const r = globalThis.__lmap.options.renderer, redraw = r._redraw;
  let base = 0; r._redraw = function () { base++; return redraw.apply(this, arguments); };
  const out = []; let last = performance.now(), on = false;
  const tick = (t) => { const s = document.body.dataset.arrive; if (s === 'run') { on = true; out.push(t - last); }
    last = t; if (on && s !== 'run') { r._redraw = redraw; done({ out, base, path: document.body.dataset.arrivePath }); } else requestAnimationFrame(tick); };
  document.querySelector('[data-arrive-replay]').click(); requestAnimationFrame(tick); })"""
FRAMES = """() => new Promise((done) => { const out = []; let last = performance.now();
  const tick = (t) => { out.push(t - last); last = t; if (document.body.dataset.stage === 'done') done(out); else requestAnimationFrame(tick); };
  requestAnimationFrame(tick); })"""


def free(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def serve(port):
    if not free(port):
        sys.exit(f"port {port} is taken")
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", os.path.join(ROOT, "web"), str(port)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        if not free(port):
            return srv
        time.sleep(0.1)
    srv.terminate()
    sys.exit(f"the server on {port} did not start")


def ffmpeg(*a):
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *a], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-600:])


def stats(xs):
    xs = sorted(xs)
    return {"median": round(statistics.median(xs), 2), "p95": round(xs[int(0.95 * (len(xs) - 1))], 2), "max": round(xs[-1], 2), "n": len(xs)}


def measure(p, base):
    out = {}
    for name, (w, h, slow) in {"1440": (1440, 900, 1), "390": (390, 844, 1), "390 cpu x4": (390, 844, 4)}.items():
        browser = launch(p)
        page = browser.new_page(viewport={"width": w, "height": h})
        page.add_init_script(GRAB_MAP)
        page.goto(f"{base}?start={ASHEBORO}&arrive=1")
        page.wait_for_function(SETTLED, timeout=90000)
        page.wait_for_timeout(1000)
        if slow > 1:
            page.context.new_cdp_session(page).send("Emulation.setCPUThrottlingRate", {"rate": slow})
        m = page.evaluate(MEASURE, 30)
        route = page.evaluate(ROUTE) if page.query_selector("[data-arrive-replay]") else None
        page.evaluate("document.querySelector('[data-play]').click()")
        frames = page.evaluate(FRAMES)
        out[name] = {"canvas px": m["canvas"], "canvas layers": m["layers"], "full redraw ms": stats(m["redraw"]),
                     "viewreset ms": stats(m["viewreset"]), "moveend ms": stats(m["moveend"]), "add one line ms": stats(m["addline"]),
                     "story frame ms": stats(frames[1:]), "story frames over 20 ms": sum(f > 20 for f in frames[1:])}
        if route:
            out[name].update({"route frame ms": stats(route["out"][1:]), "route frames over 20 ms": sum(f > 20 for f in route["out"][1:]),
                              "base canvas redraws during the route": route["base"], "route ended": route["path"]})
        browser.close()
    print(json.dumps(out, indent=1).replace("\n  ", " ").replace("\n ", " "))


def capture(p, base, a):
    out = a.out or os.path.join(CAPTURES, f"{a.start}-{'390' if a.phone else '1440'}{'-reduce' if a.reduce else ''}")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    w, h = (390, 844) if a.phone else (1440, 900)
    browser = launch(p)
    page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=a.scale,
                            reduced_motion="reduce" if a.reduce else "no-preference")
    first = a.phone and not a.reduce  # the phone has no Replay: step the page's own first run
    now = int(time.time() * 1000)
    page.clock.install(time=now)
    if first:
        page.clock.pause_at(now + 10)
    page.goto(f"{base}?start={a.start}{a.query}")
    if first:  # the load runs on real events; its timers and frames only as the clock is stepped, 16 ms at a time
        for _ in range(6000):
            if page.evaluate("document.body.dataset.arrive === 'run'"):
                break
            page.clock.run_for(16)
        else:
            sys.exit("the route never started")
    else:
        page.wait_for_function(SETTLED, timeout=90000)
        page.wait_for_timeout(800)
        page.clock.pause_at(page.evaluate("Date.now()") + 50)
    # A DOM click: Playwright's own click waits on animation frames, which the paused clock holds.
    if a.trigger and not first:
        page.evaluate("(s) => document.querySelector(s).click()", a.trigger)
    n = round(a.secs * 1000 / a.every)
    for k in range(n + 1):
        page.screenshot(path=os.path.join(out, f"f{k:03d}.png"))
        page.clock.run_for(a.every)
    browser.close()
    fps = 1000 / a.every
    frames = os.path.join(out, "f%03d.png")
    even = "pad=ceil(iw/2)*2:ceil(ih/2)*2"
    ffmpeg("-framerate", str(fps), "-i", frames, "-vf", even, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
           "-movflags", "+faststart", os.path.join(out, "moment.mp4"))
    gw = min(w * a.scale, 1200)
    ffmpeg("-framerate", str(fps), "-i", frames, "-vf",
           f"scale={gw}:-1:flags=lanczos,tpad=stop_mode=clone:stop_duration=2,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4",
           "-loop", "0", os.path.join(out, "moment.gif"))
    cols = 4 if a.phone else 3
    ffmpeg("-framerate", "1", "-i", frames, "-vf", f"select='not(mod(n\\,5))',scale={(1600 // cols)}:-1,tile={cols}x{-(-(n // 5 + 1) // cols)}",
           "-frames:v", "1", os.path.join(out, "sheet.png"))
    print(f"{n + 1} frames, every {a.every} ms, in {out} (moment.mp4, moment.gif, sheet.png)")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=9460)
    ap.add_argument("--start", default=ASHEBORO)
    ap.add_argument("--trigger", default="[data-play]", help="CSS selector clicked once the clock is paused; '' for none")
    ap.add_argument("--every", type=int, default=100, help="ms between frames")
    ap.add_argument("--secs", type=float, default=5)
    ap.add_argument("--phone", action="store_true", help="390x844 instead of 1440x900")
    ap.add_argument("--scale", type=int, default=1, help="device pixel ratio")
    ap.add_argument("--reduce", action="store_true", help="prefers-reduced-motion: reduce")
    ap.add_argument("--query", default="&arrive=1", help="appended to ?start=<id>; &arrive=1 turns the route on until it is on by default")
    ap.add_argument("--out")
    ap.add_argument("--measure", action="store_true")
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright
    srv = serve(a.port)
    try:
        with sync_playwright() as p:
            (measure(p, f"http://127.0.0.1:{a.port}/") if a.measure else capture(p, f"http://127.0.0.1:{a.port}/", a))
    finally:
        srv.terminate()


if __name__ == "__main__":
    main()
