"""Nothing past the viewport, no text spilling its box (wave 7 H), on index.html in headless Chrome.

    python3 tools/check_overflow.py [--port 8992] [--shots DIR]

Serves web/ itself and stops that server by PID. On Asheboro at 360, 390, 768, 1024, 1280, 1440 and 1920 px wide,
finished (tour skipped), it scans the page, then opens each tab in turn, presses the tab's run button (What holds
it up, Second opinion, Then and now, Take a sale away) and opens every collapsed section in it, and scans again;
then the start picker, Options and the Cypher drawer. Requests that leave 127.0.0.1 are refused, so Second opinion
answers from its recorded responses and no agency is called. A scan fails on:
- the page scrolling sideways (document wider than the window);
- any visible element whose box, as far as its clipping ancestors let it show, passes the window's left or right
  edge;
- any line of text wider than the block it sits in (a name spilling out of a narrow column), or cut partway by a
  box that clips it (a tab label cut at the edge of a row that scrolls with its scrollbar hidden);
- any box that scrolls sideways with its scrollbar hidden and has more than it shows (tabs out of sight);
- any line of text hidden past the foot of a box that clips it (overflow hidden, not a box that scrolls).
Text inside a box that scrolls sideways and shows its scrollbar (the Cypher drawer's code) is meant to scroll.
Leaflet's panes (the drawing itself), SVG, and visually hidden .sr text are left out.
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

from check_layout import launch, skip_story  # noqa: E402
from check_offline import DONE  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

WIDTHS = [360, 390, 768, 1024, 1280, 1440, 1920]
# each tab's run button, and what says it has finished (None: a short wait is enough)
RUN = {
    "holds": ("[data-holds]", "() => window.__firstCall.holds?.held > 0"),
    "second": ("[data-second]", "() => !document.getElementById('second-out').hidden && document.getElementById('second-out').textContent.trim().length > 0"),
    "time": ("[data-time]", "/systems/.test(document.getElementById('time-out')?.textContent || '')"),
    "strike": ("#lens-strike [data-strikeall]", None),
}

SCAN = r"""(where) => {
  const W = document.documentElement.clientWidth, bad = [], seen = new Set();
  const name = (e) => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.classList.length ? '.' + [...e.classList].slice(0, 2).join('.') : '');
  const path = (e) => { const p = []; for (let x = e; x && x !== document.body && p.length < 4; x = x.parentElement) p.unshift(name(x)); return p.join(' > '); };
  const say = (e, what) => { const k = what + path(e); if (!seen.has(k)) { seen.add(k); bad.push(`${what}: ${path(e)} "${(e.innerText || e.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 50)}"`); } };
  if (document.documentElement.scrollWidth > W + 1) bad.push(`page scrolls sideways: ${document.documentElement.scrollWidth} > ${W}`);
  const skip = (e) => !e || e.closest('.leaflet-pane, svg, .sr, [hidden]') || !e.checkVisibility({ visibilityProperty: true, opacityProperty: true });
  const clips = (s) => s.overflowX !== 'visible' || s.contain.includes('paint');
  // A box meant to scroll sideways and showing that it does: overflow-x auto or scroll with a scrollbar.
  const scroller = (s) => ['auto', 'scroll'].includes(s.overflowX) && s.scrollbarWidth !== 'none';
  // The horizontal span the ancestors let through, and whether one of them is a scroller showing its scrollbar.
  const window_ = (e) => {
    let l = -Infinity, r = Infinity, b = Infinity, scrolls = false;
    for (let a = e.parentElement; a && a !== document.documentElement; a = a.parentElement) {
      const s = getComputedStyle(a);
      scrolls ||= scroller(s);
      if (clips(s)) { const ar = a.getBoundingClientRect(); l = Math.max(l, ar.left); r = Math.min(r, ar.right); }
      // A box that hides what runs past its foot (not one that scrolls to it).
      if (['hidden', 'clip'].includes(s.overflowY)) b = Math.min(b, a.getBoundingClientRect().bottom);
      if (s.position === 'fixed') break;
    }
    return [l, r, scrolls, b];
  };
  // 1. Boxes past the window's edges (what the clipping ancestors let through).
  for (const e of document.body.querySelectorAll('*')) {
    if (skip(e)) continue;
    const s = getComputedStyle(e);
    if (s.display === 'contents' || s.position === 'fixed') continue;
    const b = e.getBoundingClientRect();
    if (b.width < 1 || b.height < 1) continue;
    if (['auto', 'scroll'].includes(s.overflowX) && s.scrollbarWidth === 'none' && e.scrollWidth > e.clientWidth + 1)
      say(e, `hides ${e.scrollWidth - e.clientWidth} px sideways with no scrollbar`);
    const w = window_(e);
    const l = Math.max(b.left, w[0]), r = Math.min(b.right, w[1]);
    if (r - l >= 1 && (r > W + 0.5 || l < -0.5)) say(e, `past the window (${Math.round(l)} to ${Math.round(r)} of ${W})`);
  }
  // 2. Text, line box by line box: wider than the block it sits in (spilling), or cut by a box that clips it.
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, { acceptNode: (n) => n.textContent.trim() ? 1 : 2 });
  const range = document.createRange();
  for (let n; (n = walk.nextNode());) {
    const el = n.parentElement;
    if (skip(el) || ['SCRIPT', 'STYLE', 'TEXTAREA', 'OPTION'].includes(el.tagName)) continue;
    let block = el;
    while (block.parentElement && ['inline', 'contents'].includes(getComputedStyle(block).display)) block = block.parentElement;
    const w = window_(el);
    // Unwrapped lines (code) in a box that scrolls sideways and shows it are meant to run past its edge.
    if (w[2] && /^(pre|nowrap)/.test(getComputedStyle(el).whiteSpace)) continue;
    const bb = block.getBoundingClientRect();
    range.selectNodeContents(n);
    for (const t of range.getClientRects()) {
      if (t.width < 1) continue;
      if (t.right > bb.right + 2 || t.left < bb.left - 2) { say(block, `text spills its box (${Math.round(t.left)} to ${Math.round(t.right)}, box ${Math.round(bb.left)} to ${Math.round(bb.right)})`); break; }
      if (t.right > w[1] + 1 && t.left < w[1] - 1) { say(block, `text cut by a clipping box at ${Math.round(w[1])}`); break; }
      if (t.bottom > w[3] + 1) { say(block, `text hidden below the foot of a box that clips at ${Math.round(w[3])}`); break; }
    }
  }
  return bad.map((b) => `${where}: ${b}`);
}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8992)
    ap.add_argument("--shots", help="write overflow-<width>.png here")
    ap.add_argument("--web", default=os.path.join(ROOT, "web"), help=argparse.SUPPRESS)  # to run against another checkout
    args = ap.parse_args()

    probe = socket.socket()
    in_use = probe.connect_ex(("127.0.0.1", args.port)) == 0
    probe.close()
    if in_use:
        sys.exit(f"Port {args.port} is in use. Pass --port with a free one.")
    server = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", args.web, str(args.port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{args.port}/"
    local = re.compile(rf"^http://127\.0\.0\.1:{args.port}/")
    found = []
    try:
        time.sleep(1)
        with sync_playwright() as p:
            browser = launch(p)
            for w in WIDTHS:
                ctx = browser.new_context(viewport={"width": w, "height": 800 if w < 600 else 900}, service_workers="block")
                ctx.route(re.compile(r".*"), lambda r: r.continue_() if local.match(r.request.url) else r.abort())
                page = ctx.new_page()
                page.goto(url)
                skip_story(page, 20000)
                page.wait_for_function(DONE, timeout=60000)
                page.wait_for_timeout(1500)
                before = len(found)
                found += page.evaluate(SCAN, f"{w} px, finished")
                page.click(".lenses [data-more]")  # wave 11: the four secondary tabs sit under More; open it, and check that row too
                for lens in page.eval_on_selector_all(".lenses [data-lens]", "bs => bs.map((b) => b.dataset.lens)"):
                    page.click(f'.lenses [data-lens="{lens}"]')
                    page.wait_for_timeout(300)
                    if lens in RUN:
                        sel, done = RUN[lens]
                        page.locator(sel).first.click()
                        if done:
                            page.wait_for_function(done, timeout=120000)
                        page.wait_for_timeout(1500)
                    page.evaluate("""(id) => { for (let i = 0; i < 3; i++) document.querySelectorAll(`#lens-${id} details:not([open]), .right[data-lens="${id}"] > :not(.lens) details:not([open])`).forEach((d) => { d.open = true; }); }""", lens)
                    page.wait_for_timeout(300)
                    found += page.evaluate(SCAN, f"{w} px, {lens} tab")
                for menu in ("#startpick", "#options"):
                    page.evaluate("(m) => { document.querySelector(m).open = true; }", menu)
                    page.wait_for_timeout(200)
                    found += page.evaluate(SCAN, f"{w} px, {menu} open")
                    page.evaluate("(m) => { document.querySelector(m).open = false; }", menu)
                page.evaluate("() => { document.getElementById('cypher').open = true; }")
                page.wait_for_timeout(600)
                found += page.evaluate(SCAN, f"{w} px, Cypher drawer open")
                print(("ok    " if len(found) == before else "FAIL  ") + f"{w} px: {len(found) - before} found")
                if args.shots:
                    os.makedirs(args.shots, exist_ok=True)
                    page.screenshot(path=os.path.join(args.shots, f"overflow-{w}.png"))
                ctx.close()
            browser.close()
    finally:
        server.terminate()
    for f in found:
        print("  " + f)
    if found:
        sys.exit(f"{len(found)} overflow(s)")
    print(f"overflow: nothing past the window or spilling its box at {len(WIDTHS)} widths, every tab open")


if __name__ == "__main__":
    main()
