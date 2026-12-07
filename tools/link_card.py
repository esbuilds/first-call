"""The link card: the 1200 x 630 og:image a chat shows when someone pastes the page's URL.

    python3 tools/link_card.py

Draws web/data/rivers.geojson beside the roman First Call wordmark, 10 "named in the notice" and 77 "on the
call list", and the people served, every number read from #saved-answer in web/index.html (the river systems,
sales_deep 0, the whole list and its people), never typed. The card's sentence is the page's og:image:alt:
"77 water systems downstream, 1,322,885 people served. The notice named 10." Writes
docs/img/link-card.png and the same bytes to web/link-card.png, which Pages serves for og:image. The card's
sentence also goes into the PNG as a tEXt "Comment", so tests/pipeline/test_link_card.py can hold the
committed image to the store. Needs Playwright for Python, like tools/check_layout.py.
"""
import json
import re
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from schema_figure import FONTS, font_css  # noqa: E402

W, H = 1200, 630
OUT = [ROOT / "docs" / "img" / "link-card.png", ROOT / "web" / "link-card.png"]
URL = "https://esbuilds.github.io/first-call/link-card.png"
# The page's dark map plate (web/index.html --map-*), so the card and the Devpost thumbnail look like the map.
PLATE = {"sea": "#131c24", "hydro": "#7fb6e0", "water": "#4da3e8", "ink": "#e9f1f7", "muted": "#9fb0bd"}


def saved_answer(html=None):
    html = html or (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    return json.loads(re.search(r'<script type="application/json" id="saved-answer">(.*?)</script>', html, re.S).group(1))


def numbers(saved):
    """(river systems, whole list): what the page's own notice line counts."""
    return sum(1 for r in saved["rows"] if r["sales_deep"] == 0), saved["systems"]


def card_text(saved):
    river, full = numbers(saved)
    return f"{full} water systems downstream, {saved['people']:,} people served. The notice named {river}."


def figures(river, full, size, label):
    """10 and 77 side by side, each with its label under it in Archivo, a thin rule between them (no arrow)."""
    return f"""<div class="f" style="--n:{size}px;--l:{label}px"><div><p class="n a">{river}</p><p class="l">named in the notice</p></div>
<span class="rule"></span><div><p class="n b">{full}</p><p class="l">on the call list</p></div></div>"""


def figure_css(P):
    return f""".f {{ display:flex; align-items:stretch; gap:40px; }} .f p {{ margin:0 }}
.n {{ font:500 var(--n)/1 Newsreader,Georgia,serif; letter-spacing:-.01em; font-variant-numeric:lining-nums }}
.n.a {{ color:{P["ink"]} }} .n.b {{ color:{P["water"]} }}
.l {{ font:400 var(--l)/1.3 Archivo,sans-serif; color:{P["muted"]}; margin-top:10px !important }}
.rule {{ width:1px; background:{P["muted"]}; opacity:.5 }}
.wm {{ display:flex; align-items:center; gap:.3em; font:600 var(--w)/1 Newsreader,Georgia,serif; color:{P["ink"]}; margin:0 }}
.wm svg {{ width:.7em; height:.7em }}"""


def rivers_path(box, names=None):
    """Every river line as one SVG path, fitted into box (x, y, w, h) with north up. names: draw only the
    segments with these names, at the same scale as the whole network."""
    import math
    feats = json.loads((ROOT / "web" / "data" / "rivers.geojson").read_text())["features"]
    lines = [line for f in feats for line in f["geometry"]["coordinates"]]
    drawn = lines if names is None else [line for f in feats if f["properties"].get("name") in names
                                         for line in f["geometry"]["coordinates"]]
    pts = [p for line in lines for p in line]
    lat0 = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
    k = math.cos(math.radians(lat0))
    x0, x1 = min(p[0] for p in pts) * k, max(p[0] for p in pts) * k
    y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
    bx, by, bw, bh = box
    s = min(bw / (x1 - x0), bh / (y1 - y0))
    ox, oy = bx + (bw - (x1 - x0) * s) / 2, by + (bh - (y1 - y0) * s) / 2
    return " ".join("M" + " L".join(f"{ox + (lon * k - x0) * s:.1f},{oy + (y1 - lat) * s:.1f}" for lon, lat in line)
                    for line in drawn)


def page(saved):
    river, full = numbers(saved)
    import logo
    return f"""<!doctype html><meta charset="utf-8"><style>
{font_css(FONTS)}
body {{ margin: 0; width: {W}px; height: {H}px; background: {PLATE["sea"]}; overflow: hidden; position: relative; }}
svg.r {{ position: absolute; inset: 0; }}
.t {{ position: absolute; left: 72px; top: 76px; width: 600px; }}
{figure_css(PLATE)}
.p {{ font: 500 28px/1.3 Archivo, sans-serif; color: {PLATE["ink"]}; margin: 40px 0 0; }}
.u {{ font: 500 20px "JetBrains Mono", monospace; color: {PLATE["muted"]}; margin: 56px 0 0; }}
</style>
<svg class="r" width="{W}" height="{H}"><path d="{rivers_path((640, 30, 530, 570))}" fill="none" stroke="{PLATE["hydro"]}" stroke-width="1"
  stroke-linejoin="round" stroke-linecap="round" opacity=".55"/></svg>
<div class="t"><p class="wm" style="--w:40px"><svg viewBox="0 0 64 64">{logo.mark(PLATE["ink"], "lc-cut")}</svg>First Call</p>
<div style="margin-top:56px">{figures(river, full, 132, 24)}</div>
<p class="p">{saved["people"]:,} people served</p>
<p class="u">esbuilds.github.io/first-call</p></div>"""


def with_text(png, text, key="Comment"):
    """The PNG with a tEXt chunk (keyword key) right after IHDR."""
    data = key.encode("latin-1") + b"\0" + text.encode("latin-1")
    chunk = struct.pack(">I", len(data)) + b"tEXt" + data + struct.pack(">I", zlib.crc32(b"tEXt" + data))
    return png[:33] + chunk + png[33:]


def read_png(path):
    """(width, height, {tEXt keyword: text}) of a PNG file."""
    b = Path(path).read_bytes()
    assert b[:8] == b"\x89PNG\r\n\x1a\n", f"{path} is not a PNG"
    w, h = struct.unpack(">II", b[16:24])
    text, i = {}, 8
    while i < len(b):
        n, kind = struct.unpack(">I4s", b[i:i + 8])
        if kind == b"tEXt":
            k, v = b[i + 8:i + 8 + n].split(b"\0", 1)
            text[k.decode()] = v.decode("latin-1")
        i += 12 + n
    return w, h, text


def main():
    from check_layout import launch
    from playwright.sync_api import sync_playwright
    saved = saved_answer()
    with sync_playwright() as p:
        browser = launch(p)
        tab = browser.new_page(viewport={"width": W, "height": H})
        tab.set_content(page(saved))
        tab.wait_for_timeout(300)
        tab.evaluate("document.fonts.ready")
        png = with_text(tab.screenshot(), card_text(saved))
        browser.close()
    for out in OUT:
        out.write_bytes(png)
        print(f"{out.relative_to(ROOT)}: {W} x {H}, {len(png) / 1e3:.0f} KB, {card_text(saved)!r}")


if __name__ == "__main__":
    main()
