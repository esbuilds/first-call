"""make film: record the video's screen beats from the page, one clip per beat, and join them.

    /usr/bin/python3 tools/film.py [--out DIR] [--port N] [--only 1,3,5] [--voice voice.m4a] [--notice release.png]
    python3 tools/film.py --dry-run          # the beats and the text each one asserts; no browser, no ffmpeg

Serves web/ on 127.0.0.1:<port> and stops that server by PID. Each beat is set up off camera, then recorded by
Chrome's screencast over CDP at 3840x2160 (viewport 1600x900 at device scale 2.4). A camera then frames each
beat on its subject: the beat measures its focus element's box, and each frame is cropped to a 16:9 rect
around it, with an eased push from a wider frame, and scaled to 1920x1080 (Pillow, then 30 fps H.264).
Every focus asserts that its box is on screen and that its text lands at least 28 px tall at 1080p. Every
beat asserts the numbers on screen; a mismatch fails the run and the clip is not kept.

Recording only, never added to the page: CSS that hides the map legend and the zoom buttons, a closed Ask
panel, a drawn 28 px pointer that pulses on click, a lower-third caption per beat (its numbers are checked
against the beat's asserted text), and three cards: DEQ's release still (--notice), the two-agent board (its
numbers read from README.md) and the end card. Beat 4 films the two printed pages (needs pdftoppm, from
poppler). The beats and their voice follow docs/video-checklist.md.

Output: clip-<beat>.mp4 per beat, film-silent.mp4, film.mp4 when voice.m4a (or --voice) exists, and timing.md,
the sheet Eric reads the voice against.
"""
import argparse
import base64
import glob
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
W, H, SCALE = 1600, 900, 2.4  # CSS px of the viewport; screencast frames are 3840x2160
OW, OH, FPS = 1920, 1080, 30
AR = 16 / 9  # the frame's width over height; tools/gifs.py sets 3:2 and 1200x800 for the Devpost gallery
MIN_TEXT = 28  # px tall at 1080p, for the focus's body text
OAK = '#sheet [data-pwsid="NC0410020"]'  # Oak Island: the upstream beat (its tap's trace)
HOLLY = '#sheet [data-pwsid="NC0392050"]'  # Holly Springs: the lead example's row (wave 12 flagship)
INK, BLUE, GREY, PAPER = "#172126", "#0061a8", "#5a666c", "#f8f9f5"

# Recording only. Hides chrome, never a number; draws the pointer and its click pulse.
CURSOR = """
(() => {
  const add = () => {
    if (document.getElementById('__cur')) return;
    const st = document.createElement('style');
    st.textContent = `.mapwrap > .legend, .leaflet-control-zoom { display: none !important; }
      #__cur, .__pulse { position: fixed; left: 0; top: 0; width: 28px; height: 28px; margin: -14px 0 0 -14px;
        border-radius: 50%; pointer-events: none; z-index: 2147483647; box-sizing: border-box; }
      #__cur { border: 3px solid #172126; background: rgba(255, 196, 0, .45); box-shadow: 0 0 0 2px rgba(255,255,255,.8); transition: opacity .25s; }
      #__cur.idle { opacity: 0; }
      .__pulse { border: 3px solid #ffb000; animation: __p .5s ease-out forwards; }
      @keyframes __p { from { transform: var(--at) scale(1); opacity: .9 } to { transform: var(--at) scale(2.6); opacity: 0 } }`;
    document.documentElement.appendChild(st);
    const c = document.createElement('div');
    c.id = '__cur';
    c.style.transform = 'translate(-100px,-100px)';
    document.documentElement.appendChild(c);
    let at = '', idle;
    addEventListener('mousemove', (e) => {
      at = `translate(${e.clientX}px,${e.clientY}px)`; c.style.transform = at;
      c.classList.remove('idle'); clearTimeout(idle); idle = setTimeout(() => c.classList.add('idle'), 700);  // shown only while it moves
    }, true);
    window.__pulse = (a) => {
      const p = document.createElement('div');
      p.className = '__pulse';
      p.style.setProperty('--at', a ?? at);
      document.documentElement.appendChild(p);
      setTimeout(() => p.remove(), 600);
    };
    addEventListener('mousedown', () => window.__pulse(), true);
    document.getElementById('ask')?.removeAttribute('open');
  };
  if (document.readyState !== 'loading') add();
  document.addEventListener('DOMContentLoaded', add);
})();
"""

DONE = "document.body.dataset.stage === 'done'"


class BeatFailed(Exception):
    pass


# ---------------------------------------------------------------- camera
def box(page, sels, n=None):
    """Union of the viewport boxes of every element matching sels (a selector or a list), at most n per selector."""
    b = page.evaluate("""([sels, n]) => {
      const rs = [];
      for (const s of sels) [...document.querySelectorAll(s)].slice(0, n ?? 1e9).forEach((e) => {
        const r = e.getBoundingClientRect(); if (r.width && r.height) rs.push(r); });
      if (!rs.length) return null;
      const x0 = Math.min(...rs.map((r) => r.left)), y0 = Math.min(...rs.map((r) => r.top));
      return { x: x0, y: y0, w: Math.max(...rs.map((r) => r.right)) - x0, h: Math.max(...rs.map((r) => r.bottom)) - y0 };
    }""", [[sels] if isinstance(sels, str) else sels, n])
    if not b:
        raise BeatFailed(f"focus {sels!r}: no element on screen")
    if b["x"] + b["w"] < 0 or b["y"] + b["h"] < 0 or b["x"] > W or b["y"] > H:
        raise BeatFailed(f"focus {sels!r}: box {b} is outside the viewport")
    return b


def fit(b, pad=24, minw=420, maxw=None, top=False):
    """An AR (16:9) rect (x, y, w, h) around box b, inside the viewport. maxw caps the width (anchored at the box's
    left edge, and its top edge when top=True), for wide text where size matters more than the whole line."""
    x, y, w, h = b["x"] - pad, b["y"] - pad, b["w"] + 2 * pad, b["h"] + 2 * pad
    cx, cy = x + w / 2, y + h / 2
    w = max(w, h * AR, minw)
    if maxw and w > maxw:
        w, cx = maxw, x + maxw / 2
    w = min(w, W)
    h = w / AR
    if top:
        cy = y + h / 2
    return (min(max(cx - w / 2, 0), W - w), min(max(cy - h / 2, 0), H - h), w, h)


def cam(ctx, target, secs=1.0, text=None, text_px=None, min_px=None, hsnap=True, within=None, **kw):
    """Move the camera to target (a selector, a list of them, or a rect) over secs (0 cuts). With text, the
    computed font size of that element (or text_px, for text inside an image) must reach MIN_TEXT at 1080p.
    After a freeze it cuts: the layout changed under the old framing, so a push would sweep across it."""
    check_edges(ctx, f"before {str(target)[:40]}")
    min_px = MIN_TEXT if min_px is None else min_px  # read now, so tools/gifs.py's frame can set its own
    if ctx.frozen is not None:
        secs = 0
    if isinstance(target, tuple):
        x, y, w, h = target
        rect = (min(max(x, 0), W - w), min(max(y, 0), H - h), w, h)
    else:
        rect = fit(box(ctx.page, target, kw.pop("n", None)), **kw)
    if within:  # a shot in one column stays in that column, so the other column's lines never come into frame
        c = box(ctx.page, within)
        x, y, w, h = rect
        if w > c["w"]:
            w, h = c["w"], c["w"] / AR
            y = min(max(y + rect[3] / 2 - h / 2, 0), H - h)
        rect = (min(max(x, c["x"]), c["x"] + c["w"] - w), y, w, h)
    rect = snap(ctx.page, rect, hsnap, within)
    if text or text_px:
        px = text_px or ctx.page.evaluate("(s) => { const e = document.querySelector(s); return e && parseFloat(getComputedStyle(e).fontSize); }", text)
        if not px:
            raise BeatFailed(f"focus text {text!r}: no element")
        out = px * OW / rect[2]
        if out < min_px - 0.5:
            raise BeatFailed(f"focus {target!r}: {text or 'text'} at {px:.1f} CSS px is {out:.1f} px at {OH}p, under {min_px}")
        ctx.focus.append((str(target)[:40], round(out)))
    if ctx.frozen is not None:
        ctx.freezes.append((ctx.frozen, ctx.now()))
        ctx.frozen = None
    ctx.moves.append((ctx.now(), secs, rect))


# Every text line's box on screen, from the page's own layout: [left, top, right, bottom, in an svg].
LINE_BOXES = """() => {
  const out = [], tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), r = document.createRange();
  for (let n; (n = tw.nextNode());) {
    const p = n.parentElement;
    if (!n.textContent.trim() || !p || p.closest('#__cur')) continue;
    r.selectNodeContents(n);
    for (const b of r.getClientRects())
      if (b.width > 1 && b.bottom > 0 && b.top < innerHeight && b.right > 0 && b.left < innerWidth)
        out.push([b.left, b.top, b.right, b.bottom, !!p.closest('svg')]);
  }
  return out;
}"""


def edge_cuts(lines, rect):
    """How many lines of page text the rect's top or bottom edge slices (map lettering, in svg, aside)."""
    x, y, w, h = rect
    return sum(1 for ln in lines if not ln[4] and ln[2] > x and ln[0] < x + w for e in (y, y + h) if ln[1] + 1 < e < ln[3] - 1)


def snap(page, rect, hsnap=True, within=None, reach=80):
    """Move rect so no edge slices a line of text. Top and bottom: try shifts up to reach px together with widths
    within 4% (16:9 kept, left edge held), and take the clean one nearest the asked framing. Left and right
    (hsnap): widen until every line of page text in frame is whole; within a column, only that column's lines
    count for the sides. Map lettering (svg) is left out of the sides: a river name may run off the frame."""
    if not page.url.startswith("http"):  # the cards and stills: text there is laid out to fit, or is an image
        return rect
    lines = page.evaluate(LINE_BOXES)
    side = lines
    if within:
        c = box(page, within)
        side = [ln for ln in lines if ln[0] >= c["x"] - 1 and ln[2] <= c["x"] + c["w"] + 1]
    for _ in range(4):
        x, y, w, h = rect
        near = [ln for ln in lines if ln[2] > x - w * 0.05 and ln[0] < x + w * 1.05 and ln[3] > y - reach - 40 and ln[1] < y + h + reach + 40]
        best, cost = rect, None
        for k in range(-8, 9):
            w2 = min(w * (1 + k * 0.005), W)
            h2 = w2 / AR
            for d in range(-reach, reach + 1):
                y2 = y + (h - h2) / 2 + d
                if y2 < 0 or y2 + h2 > H:
                    continue
                c2 = (edge_cuts(near, (x, y2, w2, h2)), abs(d) + abs(k) * 6)
                if cost is None or c2 < cost:
                    best, cost = (min(x, W - w2), y2, w2, h2), c2
                    if c2 == (0, 0):
                        break
        rect = x, y, w, h = best
        if not hsnap:
            return rect
        inside = [ln for ln in side if not ln[4] and ln[1] >= y - 1 and ln[3] <= y + h + 1]
        sliced = [ln for ln in inside if ln[0] + 1 < x < ln[2] - 1 or ln[0] + 1 < x + w < ln[2] - 1]
        if not sliced:
            return rect
        left = min([x] + [ln[0] - 8 for ln in sliced if ln[0] < x])
        right = max([x + w] + [ln[2] + 8 for ln in sliced if ln[2] > x + w])
        w2 = min(right - left, W)
        h2 = w2 / AR
        rect = (min(max(left, 0), W - w2), min(max(y + h / 2 - h2 / 2, 0), H - h2), w2, h2)
    return rect


def check_edges(ctx, when):
    """At the end of a hold: the framing on screen slices no line of text, as the page is laid out now."""
    if ctx.frozen is not None or not ctx.moves or not ctx.page.url.startswith("http"):
        return
    n = edge_cuts(ctx.page.evaluate(LINE_BOXES), ctx.moves[-1][2])
    if n:
        raise BeatFailed(f"{when}: the framing's top or bottom edge slices {n} line(s) of text")


def ease(e):
    return 4 * e ** 3 if e < 0.5 else 1 - (-2 * e + 2) ** 3 / 2


def camera_at(moves, t):
    rect = moves[0][2]
    for ts, secs, r in moves:
        if t >= ts + secs:
            rect = r
        elif t > ts:
            e = ease((t - ts) / secs)
            return tuple(a + (b - a) * e for a, b in zip(rect, r))
        else:
            break
    return rect


def glide(ctx, selector, click=True, ms=650, to=None, freeze=False):
    """Move the drawn pointer to an element (or the point to) at hand speed, eased, then click it."""
    page = ctx.page
    if to:
        x1, y1 = to
    else:
        b = page.locator(selector).first.bounding_box()
        if not b:
            raise BeatFailed(f"pointer target {selector!r}: not on screen")
        x1, y1 = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    x0, y0 = ctx.mouse
    steps = max(8, ms // 25)
    for i in range(1, steps + 1):
        e = ease(i / steps)
        page.mouse.move(x0 + (x1 - x0) * e, y0 + (y1 - y0) * e)
        page.wait_for_timeout(25)
    ctx.mouse = (x1, y1)
    if not click:
        return
    # Draw the press, ease the ring off, then click from the DOM. A click can start work on the page's main thread
    # (a query, a redraw) that would queue the ring's moves and leave it on the target; this way it has already
    # gone. With freeze, the click changes the layout under this framing: hold this moment until the next cut.
    page.wait_for_timeout(200)
    page.evaluate("window.__pulse()")
    page.wait_for_timeout(150)
    away(ctx, x1, y1)
    if freeze:
        ctx.frozen = ctx.now()
    if selector:
        page.locator(selector).first.evaluate("(e) => { e.focus(); e.click(); }")


def away(ctx, x1, y1):
    """Ease the ring down and right, out past the corner of the current framing, so it never rests on text."""
    x, y, w, h = ctx.moves[-1][2] if ctx.moves else (0, 0, W, H)
    x2, y2 = min(x + w + 30, W - 1), min(y + h + 30, H - 1)
    for i in range(1, 15):
        e = ease(i / 14)
        ctx.page.mouse.move(x1 + (x2 - x1) * e, y1 + (y2 - y1) * e)
        ctx.page.wait_for_timeout(25)
    ctx.mouse = (x2, y2)


def hold(ctx, secs):
    ctx.page.wait_for_timeout(secs * 1000)


# ---------------------------------------------------------------- cards (recording only)
def font_head():
    from schema_figure import FONTS, font_css
    return (f"<!doctype html><meta charset='utf-8'><style>{font_css(FONTS)} body {{ margin:0; width:{W}px; height:{H}px; "
            f"background:{PAPER}; color:{INK}; overflow:hidden; position:relative; font-family:Archivo,sans-serif }} "
            f"b {{ color:{BLUE}; font-weight:600 }} .k {{ font:700 22px Archivo,sans-serif; letter-spacing:.14em; "
            f"text-transform:uppercase; color:{BLUE}; margin:0 }}</style>")


def card_content(page, doc):
    """A recording-only page. It loads a real (data:) document first: from about:blank, Chrome's screencast sends
    frames only 813 CSS px tall, which the crop would stretch."""
    page.goto("data:text/html,<p></p>")
    page.set_content(doc)


def image_page(paths, wrap, img):
    imgs = "".join(f"<img src='data:image/png;base64,{base64.b64encode(open(p, 'rb').read()).decode()}' style='{img}'>"
                   for p in paths)
    return f"<!doctype html><body style='margin:0;background:#e9e6de;overflow:hidden;height:100vh'><div style='{wrap}'>{imgs}</div></body>"


def readme_board():
    """README.md's board sentence (found by its wording, not its paragraph), the two-agent numbers: (questions, graph, of, web, of). "All N" means N of N."""
    text = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    m = re.search(r"Asked the same (\d+) questions three times, .*? with this graph got all (\d+) list and count answers right\. With web search it got (\d+) of (\d+) ", text)
    if not m:
        raise BeatFailed("README.md no longer has the board sentence (Asked the same N questions three times ... got all N list and count answers right. With web search it got N of N)")
    q, g, wb, wn = (int(x) for x in m.groups())
    return q, g, g, wb, wn


# The two cards come up a piece at a time, in step with their voice line: each [data-at] holds a phrase from the
# beat's Voice cell in docs/video-checklist.md and fades in (0.3 s) when the reader gets there, timed by its word.
STAGED = "<style>[data-at] { opacity: 0; transition: opacity .3s ease } [data-at].on { opacity: 1 }</style>"


def words(text):
    return [w.strip(".,;:!?\"'()").lower() for w in text.split()]


def stage(ctx, n, secs):
    """Fade in each [data-at] when beat n's voice reaches its phrase, spread evenly over the beat (0.3 s in,
    0.7 s spare at the end). A phrase missing from the voice line fails the beat."""
    cell = voice_lines().get(str(n), "")
    m = re.search(r'"(.+?)"', cell)
    said = words(m.group(1) if m else cell)
    at = []
    for phrase in ctx.page.evaluate("[...new Set([...document.querySelectorAll('[data-at]')].map((e) => e.dataset.at))]"):
        if phrase == "start":
            at.append((0.1, phrase))
            continue
        p = words(phrase)
        i = next((i for i in range(len(said)) if said[i:i + len(p)] == p), None)
        if i is None:
            raise BeatFailed(f"card phrase {phrase!r} is not in beat {n}'s voice line")
        at.append((0.3 + i / len(said) * (secs - 1.0), phrase))
    for t, phrase in sorted(at):
        ctx.page.wait_for_timeout(max(0, t - ctx.now()) * 1000)
        ctx.page.evaluate("(p) => document.querySelectorAll(`[data-at=\"${p}\"]`).forEach((e) => e.classList.add('on'))", phrase)
    return [round(t, 1) for t, _ in sorted(at)]


def upstream_counts():
    """docs/relate.md's Reported upstream table: (issues reported, issues whose status starts "Fix merged"). The video
    says "three of our four reports to Relate led to fixes merged upstream" on these two numbers."""
    text = open(os.path.join(ROOT, "docs", "relate.md"), encoding="utf-8").read()
    sec = text.split("### Reported upstream", 1)[1].split("\n### ", 1)[0]
    rows = [r for r in sec.splitlines() if re.match(r"\| \[#\d+\]", r)]
    return len(rows), sum(1 for r in rows if r.rstrip(" |").split("|")[-1].strip().startswith("Fix merged"))


def board_card():
    q, g, gn, wb, wn = readme_board()
    col = (f"<div data-at='{{at}}' style='flex:1;border-top:4px solid {{c}};padding-top:22px'><p style='font:600 34px Archivo,sans-serif;"
           f"margin:0 0 12px'>{{who}}</p><p style='font:600 150px/1 Newsreader,serif;margin:0;color:{{c}}'>{{n}}"
           f"<span style='font-size:64px;color:{GREY}'> of {{of}}</span></p></div>")
    return font_head() + STAGED + f"""<div style="position:absolute;left:96px;top:92px;right:96px">
<div data-at="start"><p class="k">Two agents, same questions</p>
<h1 style="font:600 54px/1.15 Newsreader,serif;margin:18px 0 56px">Same model, same {q} questions, 3 runs each.<br>Lists and counts.</h1></div>
<div style="display:flex;gap:80px">{col.format(c=BLUE, who="Graph agent", n=g, of=gn, at="fifty-seven of fifty-seven")}{col.format(c=GREY, who="Web search agent", n=wb, of=wn, at="three")}</div>
<p data-at="the key reads" style="font:400 26px/1.4 Archivo,sans-serif;color:{GREY};margin:60px 0 0">Key stamped in Bitcoin before the run; it scores agreement with the store.</p></div>"""


def tagline():
    m = re.search(r"<h1>(?:<svg.*?</svg>)?First <span>Call</span></h1>\s*<p>(.*?)</p>", open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8").read())
    return m.group(1) if m else ""


def clone_line():
    m = re.search(r"^git clone \S+ first-call$", open(os.path.join(ROOT, "README.md"), encoding="utf-8").read(), re.M)
    return m.group(0) if m else ""


def end_card():
    return font_head() + STAGED + f"""<div style="position:absolute;left:120px;top:150px;right:120px">
<div data-at="start"><h1 style="font:600 132px/1 Newsreader,serif;margin:0">First <i style="font-weight:500">Call</i></h1>
<p style="font:italic 500 46px/1.25 Newsreader,serif;margin:22px 0 70px;color:{GREY}">{html.escape(tagline())}</p></div>
<p data-at="the graph is one relate file" style="font:500 32px/1.4 Archivo,sans-serif;margin:0 0 26px">One Relate file in the repo: <code style="font:500 30px 'JetBrains Mono',monospace">store/first-call.rl</code></p>
<p data-at="clone it" style="font:500 26px/1.5 'JetBrains Mono',monospace;margin:0;background:#fff;border:2px solid {INK};padding:16px 22px;display:inline-block">{html.escape(clone_line())}<br>cd first-call &amp;&amp; make demo</p>
<p data-at="first call who to call" style="font:600 34px Archivo,sans-serif;color:{BLUE};margin:56px 0 0">esbuilds.github.io/first-call</p></div>"""


def lower_html(text):
    """The lower-third: the beat's line, its numbers in large blue type."""
    body = re.sub(r"(\d[\d,]*(?: to \d[\d,]*)?)", r"<b>\1</b>", html.escape(text))
    from schema_figure import FONTS, font_css
    return (f"<!doctype html><meta charset='utf-8'><style>{font_css(FONTS)} body {{ margin:0; background:transparent; width:{OW}px }} "
            f".wrap {{ padding-top:14px }} .lt {{ margin:0; padding:20px 72px 24px; background:{PAPER}; "
            f"border-top:2px solid {INK}; box-shadow:0 -3px 10px rgba(0,0,0,.2); font:600 54px/1.15 Newsreader,serif; color:{INK} }} "
            f".lt b {{ color:{BLUE}; font-size:72px; font-weight:600 }}</style><div class='wrap'><p class='lt'>{body}</p></div>")


# ---------------------------------------------------------------- beats
# Each beat: name, target seconds (from the shot list), the text it asserts in order as (where, text), an
# optional lower-third, a setup run off camera, and the run that is recorded. run(ctx, ok) calls ok(i) to
# assert want[i] on the page, or ok(i, value) to compare a value it read itself.
def setup_asheboro(ctx):
    ctx.page.goto(ctx.base + "?arrive=0")  # the page as it was: the route (wave 13 V7) is shot by gifs.py's g1-route
    ctx.page.wait_for_function(DONE, timeout=90000)
    ctx.page.wait_for_timeout(800)


def setup_notice(ctx):
    if ctx.notice:
        card_content(ctx.page, image_page([ctx.notice], "height:100vh;display:flex;justify-content:center", "height:100%;object-fit:contain"))
    else:
        card_content(ctx.page, font_head() + "<p style='font:500 44px/1.4 Newsreader,serif;padding:330px 0;text-align:center;margin:0'>"
                             "Beat 1: DEQ's July 22, 2026 release (pass --notice)</p>")
    ctx.page.wait_for_timeout(300)


def inside(rect, b, what):
    x, y, w, h = rect
    if x < b["x"] - 0.5 or y < b["y"] - 0.5 or x + w > b["x"] + b["w"] + 0.5 or y + h > b["y"] + b["h"] + 0.5:
        raise BeatFailed(f"{what}: crop {tuple(round(v) for v in rect)} leaves the image {b}")
    return rect


def image_snap(rect, b, ink, reach=80):
    """For a still: shift (up to reach px) and shrink (up to 6%) rect so its top and bottom edges fall on blank rows
    of the image (ink: one flag per image row), staying inside the image's box b. Text in a still has no DOM."""
    k_img = len(ink) / b["h"]
    def cuts(y0, h0):
        return sum(1 for e in (y0, y0 + h0) if any(ink[max(0, min(len(ink) - 1, int((e - b["y"]) * k_img) + j))] for j in (-2, 0, 2)))
    x, y, w, h = rect
    best, cost = rect, None
    for k in range(0, 13):
        w2 = w * (1 - k * 0.005)
        h2 = w2 / AR
        x2 = x + (w - w2) / 2
        for d in range(-reach, reach + 1):
            y2 = y + (h - h2) / 2 + d
            if y2 < b["y"] or y2 + h2 > b["y"] + b["h"]:
                continue
            c = (cuts(y2, h2), abs(d) + k * 6)
            if cost is None or c < cost:
                best, cost = (x2, y2, w2, h2), c
    if cost and cost[0]:
        raise BeatFailed(f"beat 1 still: no framing near {tuple(round(v) for v in rect)} keeps whole lines")
    return best


def run_notice(ctx, ok):
    import link_card
    river, full = link_card.numbers(link_card.saved_answer())
    ok(0, river)
    ok(1, full)
    b = box(ctx.page, "img")
    from PIL import Image
    im = Image.open(ctx.notice).convert("L")
    px = im.load()
    ink = [sum(1 for x in range(0, im.width, 2) if px[x, y] < 128) > 2 for y in range(im.height)]
    w0 = min(b["w"], b["h"] * AR)
    cam(ctx, inside(image_snap((b["x"] + (b["w"] - w0) / 2, b["y"], w0, w0 / AR), b, ink), b, "beat 1 still"), 0)
    hold(ctx, 2.4)
    w1 = w0 * 0.89  # toward the ten highlighted names in the still's lower half, each line still whole
    cam(ctx, inside(image_snap((b["x"] + w0 * 0.028, b["y"] + b["h"] - w1 / AR, w1, w1 / AR), b, ink), b, "beat 1 still"), 4.0)
    ctx.lower_at = ctx.now()


def setup_story(ctx):
    ctx.page.goto(ctx.base + "?pace=slow&arrive=0")
    ctx.page.wait_for_function("document.body.dataset.stage === 'radius'", timeout=90000)


def run_story(ctx, ok):
    page = ctx.page
    ok(0)
    b = box(page, ".mapwrap")  # the map and its story card: as wide as the map, bottom-aligned so the card shows
    w = min(b["w"], b["h"] * AR)
    cam(ctx, (b["x"] + (b["w"] - w) / 2, b["y"] + b["h"] - w / AR, w, w / AR), 0)
    page.wait_for_function(DONE, timeout=90000)
    ok(1)
    ok(2)
    cam(ctx, "#caption", 1.0, text="#caption .line", pad=28)
    ctx.lower_at = ctx.now()


# Recording only, for beat 3's drawer shots: the drawer spans the viewport (map and call list hidden) so
# whole statement lines fit at 28 px, and the plan keeps its rows column beside the operator names.
DRAWER_CSS = """main { grid-template-columns: minmax(0, 1fr) !important; } .right, .mapwrap { display: none !important; }
.left { grid-template-rows: auto !important; } .cypher { max-height: none !important; } .qplan { max-width: 780px; }"""

# The lines of #qtext to frame, by their start: the pattern comment and the four MATCH lines.
STATEMENT_LINES = """(want) => {
  const pre = document.getElementById('qtext'), lines = pre.textContent.replace(/\\n$/, '').split('\\n');
  const i0 = lines.findIndex((l) => l.startsWith('// pattern')), i1 = lines.findIndex((l) => l.includes('ALL SHORTEST'));
  if (i0 < 0 || i1 < i0) return null;
  const cs = getComputedStyle(pre), c = document.createElement('canvas').getContext('2d');
  c.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
  const cw = c.measureText('M').width, r = pre.getBoundingClientRect(), lh = r.height / lines.length;
  return { x: r.left, y: r.top + i0 * lh, lh, cw, lines: lines.slice(i0, i1 + 1), matches: lines.slice(i0, i1 + 1).filter((l) => l.startsWith('MATCH')).length };
}"""


DIM_AFTER = """() => {
  const pre = document.getElementById('qtext'), lines = pre.textContent.replace(/\\n$/, '').split('\\n');
  const i1 = lines.findIndex((l) => l.includes('ALL SHORTEST')), r = pre.getBoundingClientRect(), lh = r.height / lines.length;
  const clear = (c) => c === 'transparent' || /^rgba\\(.*,\\s*0\\)$/.test(c);
  let bg = 'transparent';
  for (let e = pre; e && clear(bg); e = e.parentElement) bg = getComputedStyle(e).backgroundColor;
  const d = document.createElement('div');
  d.id = '__dim';
  d.style.cssText = `position:fixed;left:${r.left - 6}px;top:${r.top + (i1 + 1) * lh}px;width:${r.width + 12}px;` +
    `height:${r.bottom - r.top - (i1 + 1) * lh + 4}px;background:${bg};opacity:.7;pointer-events:none;z-index:2147483000`;
  document.body.appendChild(d);
}"""


def token_width(lines, cw, maxw, pad):
    """CSS px of the widest of lines, or, where one doesn't fit maxw, up to its last token boundary that does."""
    room = int((maxw - 2 * pad) // cw)
    cols = 0
    for line in lines:
        if len(line) <= room:
            cols = max(cols, len(line))
        else:
            cut = max(i for i in range(1, room + 1) if line[i - 1] in " -)]},>" or line[i:i + 1] in " -([<")
            cols = max(cols, cut)
    return pad + cols * cw + 2  # the left pad; the right edge ends at the boundary


def run_statement(ctx, ok):
    page = ctx.page
    cam(ctx, "#caption", 0, text="#caption .line", pad=40, minw=560)
    glide(ctx, '#caption [data-q="river"]', freeze=True)
    page.wait_for_function("document.getElementById('cypher').open", timeout=10000)
    ok(0)
    style = page.add_style_tag(content=DRAWER_CSS)
    page.mouse.move(W - 20, H - 20)  # the layout moved under the pointer: park it off the statement, out of frame
    ctx.mouse = (W - 20, H - 20)
    page.wait_for_timeout(150)
    st = page.evaluate(STATEMENT_LINES)
    if not st or st["matches"] != 3 or "ALL SHORTEST" not in st["lines"][-1]:
        raise BeatFailed(f"#qtext: no '// pattern' to 'ALL SHORTEST' block with its MATCH lines ({st and st['lines']})")
    fs = page.evaluate("parseFloat(getComputedStyle(document.getElementById('qtext')).fontSize)")
    pad = 14
    w = token_width(st["lines"], st["cw"], fs * OW / MIN_TEXT, pad)
    cam(ctx, (st["x"] - pad, st["y"] - st["lh"] * 1.2, w, w / AR), 0, text="#qtext", hsnap=False)  # a cut; the token rule holds
    page.evaluate(DIM_AFTER)  # recording only: lines after ALL SHORTEST at about 30%, the text unchanged
    ctx.lower_at = ctx.now()
    hold(ctx, 2.6)
    page.evaluate("document.getElementById('__dim')?.remove()")
    glide(ctx, '.qview [data-view="plan"]', freeze=True)
    ok(1)
    page.wait_for_timeout(200)
    fp = page.evaluate("parseFloat(getComputedStyle(document.querySelector('#qplan .op')).fontSize)")
    cam(ctx, ["#qplan .phead", "#qplan .op"], 0.9, text="#qplan .op", maxw=fp * OW / MIN_TEXT, top=True, pad=14)
    hold(ctx, 2.6)
    ctx.frozen = ctx.now()  # the map and list come back under this framing: hold until the cut to Oak Island
    page.evaluate("(s) => s.remove()", style)
    page.evaluate(f"""() => {{ const b = document.querySelector('{HOLLY}').closest('.sys').querySelector('[data-buyers]');
      if (b.getAttribute('aria-expanded') !== 'true') b.click(); document.querySelector('{HOLLY}').scrollIntoView({{ block: 'center' }}); }}""")
    page.wait_for_timeout(150)
    cam(ctx, f"{HOLLY} .buyer", 0, text=f"{HOLLY} .buyer", pad=60, minw=640, within=".right")
    glide(ctx, f"{HOLLY} .buyer", freeze=True)
    ok(2)
    ok(3)
    page.wait_for_timeout(250)
    cam(ctx, HOLLY, 0.9, text=f"{HOLLY} .trail", pad=14, maxw=720, top=True, within=".right")


PRINTED = """() => {
  const ids = new Map();
  for (const e of document.querySelectorAll('#sheet [data-pwsid]')) if (!ids.has(e.dataset.pwsid)) ids.set(e.dataset.pwsid, e);
  let phones = 0;
  for (const e of ids.values()) {
    const own = e.cloneNode(true);
    own.querySelectorAll('.buyers').forEach((x) => x.remove());
    if (/\\(\\d{3}\\) \\d{3}-\\d{4}/.test(own.innerText)) phones++;
  }
  const row = document.querySelector('#sheet .buyer');
  return [ids.size, phones, parseFloat(getComputedStyle(row).fontSize)];
}"""
PAGE_H = 880  # CSS px of each printed page on screen, side by side


def setup_sheet(ctx):
    """The call sheet as it prints. Every printed row (one per PWSID) must show a phone number, and the sheet
    must be two US letter pages. Measured under print media; then the two PDF pages are what's filmed."""
    page = ctx.page
    setup_asheboro(ctx)
    page.emulate_media(media="print")
    page.wait_for_timeout(400)
    ctx.rows, ctx.phones, row_px = page.evaluate(PRINTED)
    pdf = os.path.join(ctx.out, "sheet.pdf")
    page.pdf(path=pdf, format="Letter", prefer_css_page_size=True)
    with open(pdf, "rb") as f:
        ctx.pages = len(re.findall(rb"/Type\s*/Page[^s]", f.read()))
    if not shutil.which("pdftoppm"):
        raise BeatFailed("beat 4 needs pdftoppm (brew install poppler)")
    for old in glob.glob(os.path.join(ctx.out, "sheet-*.png")):
        os.remove(old)
    subprocess.run(["pdftoppm", "-png", "-r", "300", pdf, os.path.join(ctx.out, "sheet")], check=True, stderr=subprocess.DEVNULL)
    ctx.row_px = row_px * PAGE_H / (11 * 96)  # a row's text on screen: print px at 96/in, page scaled to PAGE_H
    from PIL import Image, ImageOps
    pngs = sorted(glob.glob(os.path.join(ctx.out, "sheet-*.png")))
    im = Image.open(pngs[0]).convert("L")
    l, t, r, _ = ImageOps.invert(im).point(lambda v: 255 if v > 40 else 0).getbbox()
    ctx.ink = (l / im.width, t / im.height, r / im.width)  # page 1's printed area, as fractions of the page
    page.emulate_media(media="screen")
    page.set_content(image_page(pngs,
                                f"display:flex;gap:18px;justify-content:center;padding:{(H - PAGE_H) // 2}px 0",
                                f"height:{PAGE_H}px;box-shadow:0 2px 14px rgba(0,0,0,.25);background:#fff"))
    page.wait_for_timeout(500)


def run_sheet(ctx, ok):
    ok(0, ctx.rows)
    ok(1, ctx.phones)
    ok(2, ctx.pages)
    b = box(ctx.page, "img", n=1)  # page 1
    l, t, r = ctx.ink
    w = (r - l) * b["w"] + 12  # whole rows, name to phone number
    # ponytail: a printed row spans the page's text width, so whole rows top out near 26.6 px at 1080p; 26 here
    cam(ctx, (b["x"] + l * b["w"] - 6, b["y"] + t * b["h"] - 8, w, w / AR), 0, text_px=ctx.row_px, min_px=26)
    hold(ctx, 5.2)
    cam(ctx, (0, 0, W, H), 1.3)
    ctx.lower_at = ctx.now()


def run_strike(ctx, ok):
    page = ctx.page
    cam(ctx, "#caption", 0, text="#caption .line", pad=40, minw=560)
    glide(ctx, "#caption [data-cut]", freeze=True)
    page.wait_for_function("document.getElementById('answer-head').textContent.startsWith('61 ')", timeout=30000)
    ok(0)
    ok(1)
    page.wait_for_timeout(200)
    cam(ctx, "#caption", 0.9, text="#caption .cutline", pad=24)
    ctx.lower_at = ctx.now()
    hold(ctx, 4.2)
    glide(ctx, "#caption [data-show-struck]", freeze=True)  # the page scrolls the first grey row to the middle
    page.wait_for_timeout(150)
    cam(ctx, "#sheet li.struck > .buyer", 0, text="#sheet li.struck > .buyer", n=1, pad=30, minw=640, within=".right")


def setup_trace(ctx):
    page = ctx.page
    setup_asheboro(ctx)
    page.evaluate(f"""() => {{ const row = document.querySelector('{OAK}');
      const b = row.closest('.sys').querySelector('[data-buyers]'); if (b.getAttribute('aria-expanded') !== 'true') b.click();
      row.querySelector('.buyer').click(); }}""")
    page.locator(f"{OAK} [data-upstream]").scroll_into_view_if_needed()
    page.wait_for_timeout(600)


def run_trace(ctx, ok):
    page = ctx.page
    cam(ctx, f"{OAK} [data-upstream]", 0, pad=60, minw=640, within=".right")
    glide(ctx, f"{OAK} [data-upstream]", freeze=True)
    page.wait_for_selector(".upstream [data-trace=play]", timeout=60000)
    ok(0)
    page.wait_for_timeout(300)
    cam(ctx, "#caption", 0, text="#caption", pad=28)
    hold(ctx, 2.6)
    ctx.frozen = ctx.now()  # the scroll to the play button moves the page under this framing
    page.locator(".upstream [data-trace=play]").scroll_into_view_if_needed()
    cam(ctx, ".upstream .tctl", 0, pad=60, minw=640, within=".right")
    glide(ctx, ".upstream [data-trace=play]", freeze=True)
    page.wait_for_timeout(250)
    cam(ctx, "#caption", 0, text="#caption", pad=28)
    page.wait_for_function("window.__firstCall.trace?.done && window.__firstCall.trace.ms != null", timeout=60000)
    ok(1)
    ok(2)
    ctx.lower_at = ctx.now()


def setup_check(ctx):
    setup_asheboro(ctx)
    ctx.page.locator("#check").scroll_into_view_if_needed()


def run_raleigh(ctx, ok):
    page = ctx.page
    cam(ctx, "#check", 0, text="#checkname", pad=30, minw=640, within=".right")
    glide(ctx, "#checkname")
    page.keyboard.type("Raleigh", delay=90)
    page.wait_for_timeout(300)
    ctx.frozen = ctx.now()  # the answer opens under this framing
    page.keyboard.press("Enter")
    page.wait_for_selector("#checkout p", timeout=30000)
    ok(0)
    cam(ctx, ["#check", "#checkout p"], 0.8, text="#checkout p", pad=24, within=".right")
    ctx.lower_at = ctx.now()


def setup_board(ctx):
    card_content(ctx.page, board_card())
    ctx.page.evaluate("document.fonts.ready")


def run_board(ctx, ok):
    q, g, gn, wb, wn = readme_board()
    ok(0, q)
    ok(1, f"{g} of {gn}")
    ok(2, f"{wb} of {wn}")
    cam(ctx, (0, 0, W, H), 0)
    ctx.focus.append(("staged at s", stage(ctx, 8, 16)))


def setup_end(ctx):
    card_content(ctx.page, end_card())
    ctx.page.evaluate("document.fonts.ready")


def run_end(ctx, ok):
    ok(0, tagline())
    ok(1, os.path.exists(os.path.join(ROOT, "store", "first-call.rl")))
    ok(2, clone_line())
    cam(ctx, (0, 0, W, H), 0)
    ctx.focus.append(("staged at s", stage(ctx, 9, 15)))


BEATS = [
    {"name": "1-notice", "secs": 8, "setup": setup_notice, "run": run_notice,
     "lower": "The notice named 10 of these 77 systems.", "want": [
        ("#saved-answer: river systems (the notice's ten)", "10"),
        ("#saved-answer: systems", "77")]},
    {"name": "2-story", "secs": 19, "setup": setup_story, "run": run_story,
     "lower": "77 systems, 1,322,885 people served", "want": [
        ("#caption", "The circle holds 2 of the 10 systems the notice named."),
        ("#answer-head", "77 water systems · 1,322,885 people served"),
        ("#caption", "The notice named 10 of these systems. The other 67 are reached through water sales.")]},
    {"name": "3-statement", "secs": 14, "setup": setup_asheboro, "run": run_statement,
     "lower": "One Cypher statement: call_list_one", "want": [
        ("#qtitle", "Cypher · call_list_one"),
        # call_list_one since 2026-12-08 (intake match from Intake, sale filter inline): 17 operators. v8.5 was filmed on
        # the statement now named call_list_one_before, 16 operators; see docs/video-checklist.md.
        ("#qplan .phead", "17 operators · 77 rows"),
        (HOLLY, "buys from HARNETT REGIONAL WATER"),
        (HOLLY, "174.4 river km")]},
    {"name": "4-sheet", "secs": 10, "setup": setup_sheet, "run": run_sheet,
     "lower": "77 rows on 2 pages, a phone number on each", "want": [
        ("printed rows (one per PWSID)", "77"),
        ("printed rows with a phone number", "77"),
        ("US letter pages", "2")]},
    {"name": "5-strike", "secs": 12, "setup": setup_asheboro, "run": run_strike,
     "lower": "One sale record away: 77 to 61", "want": [
        ("#caption", "77 to 61 systems"),
        ("#caption", "HARNETT REGIONAL WATER: 16 systems leave the list.")]},
    {"name": "6-trace", "secs": 13, "setup": setup_trace, "run": run_trace,
     "lower": "609 to 2 in 9 picks", "want": [
        ("#caption", "609 permitted outfalls upstream 46 major"),
        ("#caption", "609 to 2 permitted outfalls still consistent with these samples"),
        ("#caption", "9 river samples so far.")]},
    {"name": "7-raleigh", "secs": 8, "setup": setup_check, "run": run_raleigh,
     "lower": "Raleigh: no path in this graph", "want": [
        ("#checkout", "RALEIGH, CITY OF (NC0392010). No path.")]},
    {"name": "8-board", "secs": 16, "setup": setup_board, "run": run_board, "want": [
        ("README.md: two agents, same N questions", "25"),
        ("README.md: lists and counts, graph", "57 of 57"),
        ("README.md: lists and counts, web", "3 of 57")]},
    {"name": "9-end", "secs": 15, "setup": setup_end, "run": run_end, "want": [
        ("web/index.html: tagline", "Rivers and water sales, walked as one Relate graph."),
        ("store/first-call.rl in the repo", "True"),
        ("README.md: clone line", "git clone https://github.com/esbuilds/first-call.git first-call")]},
]


# Behind --race-engine only (unused until Eric's voice): beat 7 becomes the race page, tools/race/, on 1.5.0 and the
# build at that path, served by tools/race/serve.py on --port + 1. tools/gifs.py films the same run as GIF 4.
RACE_LABEL = "Relate main 699e435, built from source, not released"
RACE_WANT = [
    ("#h-a", "relate-wasm 1.5.0, the npm release"), ("#h-b", RACE_LABEL),
    ("#tx-a .t", "Can't"), ("#pred-a .t", "Stopped at 5 s"), ("#exists-a .t", "Stopped at 5 s"), ("#depth-a .t", "Refused"),
    ("#tx-b .o", "77 systems, 61 with the record deleted, 77 after rollback"), ("#pred-b .o", "11 intakes downstream"),
    ("#exists-b .o", "11 intakes downstream"), ("#depth-b .o", "501 hops"),
    ("right lane: every answer under 1 s, the same on both runs", "True")]


def setup_race(ctx):
    if not ctx.race:
        raise BeatFailed("no --race-engine: the race beat needs a second relate-wasm build")
    ctx.page.goto(ctx.race)
    ctx.page.wait_for_function("document.body.dataset.state === 'ready'", timeout=120000)
    ctx.page.evaluate("document.fonts.ready")
    ctx.mouse = (40, H - 40)


def run_race(ctx, ok):
    """The table, then Run: the right lane answers in milliseconds while the left counts up and stops at 5 s."""
    page = ctx.page
    ok(0)
    ok(1)
    cam(ctx, ["h1", "table"], 0, text="#h-b b", pad=24)  # the label is the smallest line that has to read
    hold(ctx, 0.6)
    glide(ctx, "#run")
    page.wait_for_function("document.body.dataset.state === 'done'", timeout=30000)
    for i in range(2, 10):
        ok(i)
    cells = page.evaluate("window.__race.cells")
    ok(10, all(cells[f"{c}-b"]["ms"] < 1000 and cells[f"{c}-b"]["same"] for c in ("tx", "pred", "exists", "depth")))
    hold(ctx, 0.6)  # the stop's frame lands; a beat's secs is a floor, so a slow click never cuts the finished table


RACE_BEAT = {"name": "7-fixes", "secs": 9, "setup": setup_race, "run": run_race, "want": RACE_WANT}


def lower_numbers_ok(b):
    """Every number in a beat's lower-third is one the beat asserts."""
    said = " ".join(t for _, t in b["want"])
    return all(re.search(rf"(?<![\d,]){re.escape(n)}(?![\d,])", said) for n in re.findall(r"\d[\d,]*", b.get("lower", "")))


# ---------------------------------------------------------------- recording and composing
def voice_lines():
    """Beat number -> the Voice cell of docs/video-checklist.md's beat table."""
    out = {}
    with open(os.path.join(ROOT, "docs", "video-checklist.md")) as f:
        for line in f:
            m = re.match(r"\| (\d) \| ([^|]+)\|[^|]+\|(.+)\|\s*$", line)
            if m:
                out[m.group(1)] = m.group(3).strip()
    return out


def text_of(page, sel):
    return re.sub(r"\s+", " ", page.inner_text(sel)) if page.locator(sel).count() else ""


def screencast(ctx, cdp, run, secs, fdir):
    """Record run() by screencast into fdir, hold to secs. Returns (frames [(path, browser ts, our time)], stop)."""
    os.makedirs(fdir, exist_ok=True)
    frames = []

    def on_frame(ev):
        path = os.path.join(fdir, f"f{len(frames):06d}.jpg")
        with open(path, "wb") as f:
            f.write(base64.b64decode(ev["data"]))
        frames.append((path, ev["metadata"]["timestamp"], time.time()))
        cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})

    cdp.on("Page.screencastFrame", on_frame)
    cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 90, "maxWidth": int(W * SCALE), "maxHeight": int(H * SCALE)})
    ctx.t0 = time.time()
    try:
        run()
        ctx.page.wait_for_timeout(max(0, secs - ctx.now()) * 1000)
        check_edges(ctx, "at the end of the beat")
    finally:
        t1 = time.time()
        cdp.remove_listener("Page.screencastFrame", on_frame)
        cdp.send("Page.stopScreencast")
    if not frames:
        raise BeatFailed("no frames")
    from PIL import Image
    size = Image.open(frames[0][0]).size
    if size[0] < W * SCALE * 0.99 or size[1] < H * SCALE * 0.99:
        raise BeatFailed(f"screencast frames are {size[0]}x{size[1]}, not {W * SCALE:.0f}x{H * SCALE:.0f}: the crop would upscale or stretch")
    return frames, t1


LOWER_IN, LOWER_HOLD, LOWER_OUT = 0.3, 3.5, 0.4  # the lower-third: fade in, hold, fade out (s)


def lower_alpha(t):
    """t: seconds since the beat set lower_at. A short beat-in delay, fade in, hold 3.5 s, fade out."""
    t -= 0.3
    return max(0, min(1, t / LOWER_IN, (LOWER_IN + LOWER_HOLD + LOWER_OUT - t) / LOWER_OUT))


def compose(ctx, frames, t1, lower, mp4):
    """Resample to 30 fps (the screencast sends only changed frames), crop each frame to the camera's rect,
    scale to 1920x1080, lay the lower-third over it, and encode. Returns the clip's seconds."""
    from PIL import Image
    start, lag = frames[0][1], frames[0][2] - ctx.t0  # browser clock of frame 0; its arrival after recording began
    n = max(1, round((frames[-1][1] + (t1 - frames[-1][2]) - start) * FPS))
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OW}x{OH}",
                            "-r", str(FPS), "-i", "-", "-vf", "format=yuv420p", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                            "-movflags", "+faststart", mp4], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    i, src, key, last = 0, None, None, None
    for k in range(n):
        t = k / FPS
        ts = next((a - lag for a, b in ctx.freezes if a <= t + lag < b), t)  # a freeze holds its first moment
        i = 0 if ts < t else i
        while i + 1 < len(frames) and frames[i + 1][1] <= start + ts:
            i += 1
        rect = camera_at(ctx.moves, ts + lag)
        alpha = 0 if ctx.lower_at is None or lower is None else lower_alpha(t + lag - ctx.lower_at)
        k2 = (i, tuple(round(v, 2) for v in rect), round(alpha, 2))
        if k2 != key:
            if src is None or src[0] != i:
                src = (i, Image.open(frames[i][0]).convert("RGB"))
            sx, sy = src[1].width / W, src[1].height / H
            x, y, w, h = rect
            img = src[1].transform((OW, OH), Image.EXTENT, (x * sx, y * sy, (x + w) * sx, (y + h) * sy), Image.BICUBIC)
            if alpha:
                mask = lower.getchannel("A").point(lambda a: int(a * alpha))
                img.paste(lower.convert("RGB"), (0, OH - lower.height), mask)
            last, key = img.tobytes(), k2
        enc.stdin.write(last)
    enc.stdin.close()
    if enc.wait():
        raise RuntimeError(f"ffmpeg failed: {enc.stderr.read()[-600:].decode(errors='replace')}")
    return duration(mp4)


def ffmpeg(args):
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"ffmpeg failed: {r.stderr[-600:]}")


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, check=True)
    return round(float(r.stdout), 2)


def render_lower(browser, text):
    from io import BytesIO
    from PIL import Image
    tab = browser.new_page(viewport={"width": OW, "height": 300})
    tab.set_content(lower_html(text))
    tab.evaluate("document.fonts.ready")
    png = tab.locator(".wrap").screenshot(omit_background=True)  # the band and its shadow, full width
    tab.close()
    im = Image.open(BytesIO(png)).convert("RGBA")
    bottom = max(y for y in range(im.height) if im.getpixel((OW // 2, y))[3] == 255)
    return im.crop((0, 0, OW, bottom + 1))  # the shadow above stays; the bit below would let the frame show through


def record(args):
    from playwright.sync_api import TimeoutError as PWTimeout, sync_playwright

    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    base = f"http://127.0.0.1:{args.port}/"
    notice = args.notice or (os.path.join(out, "notice.png") if os.path.exists(os.path.join(out, "notice.png")) else None)
    beats = [b for b in BEATS if not args.only or b["name"].split("-")[0] in args.only.split(",")]
    bad = [b["name"] for b in beats if not lower_numbers_ok(b)]
    if bad:
        print(f"lower-third numbers not asserted by the beat: {bad}")
        return 1
    srv = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", os.path.join(ROOT, "web"),
                            str(args.port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    race_engine = getattr(args, "race_engine", None)
    if race_engine:
        sys.path.insert(0, os.path.join(ROOT, "tools", "race"))
        import serve
        race_srv = serve.start(args.port + 1, os.path.expanduser(race_engine), RACE_LABEL)
    clips, failed, errors = [], [], []
    try:
        time.sleep(0.8)
        with sync_playwright() as p:
            # Headless screencast frames come at CSS size whatever the context's scale; this flag makes them 3840 wide.
            browser = p.chromium.launch(channel="chrome", headless=True, args=[f"--force-device-scale-factor={SCALE}"])
            for b in beats:
                context = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=SCALE)
                context.add_init_script(CURSOR)
                page = context.new_page()
                page.on("pageerror", lambda e, n=b["name"]: errors.append(f"{n}: {e}"))
                ctx = argparse.Namespace(base=base, race=race_engine and f"http://127.0.0.1:{args.port + 1}/tools/race/", out=out, notice=notice, page=page, moves=[], focus=[], lower_at=None, frozen=None, freezes=[],
                                         mouse=(W * 0.62, H * 0.7), t0=time.time())
                ctx.now = lambda ctx=ctx: time.time() - ctx.t0
                mp4 = os.path.join(out, f"clip-{b['name']}.mp4")
                fdir = mp4 + ".frames"
                for old in (mp4,):
                    if os.path.exists(old):
                        os.remove(old)

                def ok(i, got=None, b=b, page=page):
                    sel, want = b["want"][i]
                    if got is not None:
                        if str(got) != want:
                            raise BeatFailed(f"{sel}: {got}, want {want}")
                        return
                    try:
                        page.wait_for_function("([s, w]) => { const e = document.querySelector(s);"
                                               " return e && e.innerText.replace(/\\s+/g, ' ').includes(w); }",
                                               arg=[sel, want], timeout=30000)
                    except Exception:
                        raise BeatFailed(f"{sel} should contain {want!r}; it reads {text_of(page, sel)[:300]!r}")

                try:
                    try:
                        b["setup"](ctx)
                    except PWTimeout:  # ponytail: one retry, for a machine under load; a second timeout fails the beat
                        try:
                            b["setup"](ctx)
                        except PWTimeout as e:
                            raise BeatFailed(f"setup timed out twice: {str(e)[:120]}")
                    page.mouse.move(*ctx.mouse)
                    lower = render_lower(browser, b["lower"]) if b.get("lower") else None
                    frames, t1 = screencast(ctx, context.new_cdp_session(page), lambda: b["run"](ctx, ok), b["secs"], fdir)
                    if not ctx.moves:
                        raise BeatFailed("the beat set no camera")
                    secs = compose(ctx, frames, t1, lower, mp4)
                    clips.append((b, mp4, secs))
                    print(f"{b['name']}: {secs:.2f} s (target {b['secs']}); text at 1080p: "
                          + ", ".join(f"{f} {px} px" for f, px in ctx.focus), flush=True)
                except BeatFailed as e:
                    failed.append(f"{b['name']}: {e}")
                    print(f"{b['name']}: FAILED, clip not kept: {e}", flush=True)
                    if os.path.exists(mp4):
                        os.remove(mp4)
                finally:
                    shutil.rmtree(fdir, ignore_errors=True)
                    context.close()
            browser.close()
    finally:
        srv.terminate()
        srv.wait()
        if race_engine:
            race_srv.terminate()
            race_srv.wait()
    if errors:
        print("page errors:\n  " + "\n  ".join(errors[:10]))
    if failed:
        print(f"{len(failed)} beat(s) failed; no film written.")
        return 1
    if args.only:
        return 0
    lst = os.path.join(out, "clips.txt")
    with open(lst, "w") as f:
        f.writelines(f"file '{mp4}'\n" for _, mp4, _ in clips)
    silent = os.path.join(out, "film-silent.mp4")
    ffmpeg(["-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", silent])
    voice = args.voice or os.path.join(out, "voice.m4a")
    if os.path.exists(voice):
        film = os.path.join(out, "film.mp4")
        ffmpeg(["-i", silent, "-i", voice, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart", film])
        print(f"voice: {voice} muxed into {film}")
    else:
        print(f"no voice track ({voice} not found): wrote the silent cut only")
    write_timing(out, clips)
    print(f"total {duration(silent):.2f} s: {silent}")
    return 0


def write_timing(out, clips):
    voice, t = voice_lines(), 0.0
    rows = []
    for b, _, secs in clips:
        n = b["name"].split("-")[0]
        rows.append(f"| {n} | {t // 60:.0f}:{t % 60:05.2f} | {secs:.2f} | {voice.get(n, '')} |")
        t += secs
    with open(os.path.join(out, "timing.md"), "w") as f:
        f.write("# Voice timing sheet\n\nWritten by `make film` from the clips it just recorded. Total "
                f"{t:.2f} s.\n\n| Beat | Starts | Seconds | Voice |\n|---|---|---|---|\n" + "\n".join(rows) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=os.path.join(ROOT, "film"))
    ap.add_argument("--port", type=int, default=8953)
    ap.add_argument("--only", help="comma-separated beat numbers, e.g. 1,3,5: record those clips alone, no join")
    ap.add_argument("--voice", help="voice track to mux (default: voice.m4a in --out)")
    ap.add_argument("--notice", help="beat 1 still (default: notice.png in --out)")
    ap.add_argument("--race-engine", help="a second relate-wasm build: beat 7 becomes the race page (tools/race/), served on --port + 1")
    ap.add_argument("--dry-run", action="store_true", help="list the beats and what each asserts; record nothing")
    args = ap.parse_args()
    if args.race_engine:
        global BEATS
        BEATS = [RACE_BEAT if b["name"] == "7-raleigh" else b for b in BEATS]
    if args.dry_run:
        print(json.dumps([{"beat": b["name"], "secs": b["secs"], "lower": b.get("lower"),
                           "asserts": [{"in": s, "text": t} for s, t in b["want"]]} for b in BEATS], indent=1, ensure_ascii=False))
        return 0
    return record(args)


if __name__ == "__main__":
    sys.exit(main())
