"""The link card: the 1200 x 630 og:image a chat shows when someone pastes the page's URL.

    python3 tools/link_card.py

Draws web/data/rivers.geojson with "The notice named 10. The graph finds 77.", both numbers read from
#saved-answer in web/index.html (the river systems, sales_deep 0, and the whole list), never typed. Writes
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


def saved_answer(html=None):
    html = html or (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    return json.loads(re.search(r'<script type="application/json" id="saved-answer">(.*?)</script>', html, re.S).group(1))


def numbers(saved):
    """(river systems, whole list): what the page's own notice line counts."""
    return sum(1 for r in saved["rows"] if r["sales_deep"] == 0), saved["systems"]


def card_text(saved):
    river, full = numbers(saved)
    return f"The notice named {river}. The graph finds {full}."


def rivers_path(box):
    """Every river line as one SVG path, fitted into box (x, y, w, h) with north up."""
    import math
    lines = [line for f in json.loads((ROOT / "web" / "data" / "rivers.geojson").read_text())["features"]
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
                    for line in lines)


def page(saved):
    river, full = numbers(saved)
    return f"""<!doctype html><meta charset="utf-8"><style>
{font_css(FONTS)}
body {{ margin: 0; width: {W}px; height: {H}px; background: #f8f9f5; overflow: hidden; position: relative; }}
svg {{ position: absolute; inset: 0; }}
.t {{ position: absolute; left: 72px; top: 112px; width: 590px; color: #172126; }}
.k {{ font: 700 20px Archivo, sans-serif; letter-spacing: .14em; text-transform: uppercase; color: #0061a8; margin: 0 0 28px; }}
h1 {{ font: 600 58px/1.12 Newsreader, Georgia, serif; margin: 0 0 30px; }}
h1 b {{ font-weight: 600; color: #0061a8; }}
.s {{ font: 400 23px/1.4 Archivo, sans-serif; color: #5a666c; margin: 0 0 44px; }}
.u {{ font: 500 20px "JetBrains Mono", monospace; color: #172126; margin: 0; }}
</style>
<svg width="{W}" height="{H}"><path d="{rivers_path((640, 30, 530, 570))}" fill="none" stroke="#256abf" stroke-width="1"
  stroke-linejoin="round" stroke-linecap="round" opacity=".6"/></svg>
<div class="t"><p class="k">First Call</p>
<h1>The notice named {river}.<br>The graph finds <b>{full}</b>.</h1>
<p class="s">Water systems below one outfall near Asheboro, NC: on the river, and the towns that buy its water.</p>
<p class="u">esbuilds.github.io/first-call</p></div>"""


def with_text(png, text):
    """The PNG with a tEXt "Comment" chunk right after IHDR."""
    data = b"Comment\0" + text.encode("latin-1")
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
        tab.evaluate("document.fonts.ready")
        png = with_text(tab.screenshot(), card_text(saved))
        browser.close()
    for out in OUT:
        out.write_bytes(png)
        print(f"{out.relative_to(ROOT)}: {W} x {H}, {len(png) / 1e3:.0f} KB, {card_text(saved)!r}")


if __name__ == "__main__":
    main()
