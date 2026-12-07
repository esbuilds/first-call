"""The First Call mark: a solid rounded block with one river carved through it (logo round 2, concept 5).

    /usr/bin/python3 tools/logo.py

Writes web/favicon.svg (the block in navy with the river painted white, which reads in light and dark tabs at 16 px),
web/favicon-32.png, web/apple-touch-icon.png (180 px, full bleed) and docs/img/devpost/thumbnail.png (the
1200x800 Devpost card: the river the list walks, the mark and wordmark small, 10 and 77 with their labels and the people served, all from
#saved-answer, never typed; --thumbnail redraws only this card). The page header carries the same
mark inline in web/index.html, and every page carries the favicon inline: this script writes both, and
tests/web/logo.test.mjs holds them to MARK_BODY and MARK_CUT here. Needs
Playwright for Python, like tools/link_card.py.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import link_card as lc  # noqa: E402
from schema_figure import FONTS, font_css  # noqa: E402

# On a 64-unit grid. The body is the block; the cut is the river, stroked 8 wide and masked out.
MARK_BODY = ("M18 4 H46 A14 14 0 0 1 60 18 V46 A14 14 0 0 1 46 60 H18 A14 14 0 0 1 4 46 V18 "
             "A14 14 0 0 1 18 4 Z")
MARK_CUT = "M2 18 C20 16 22 30 32 32 S44 46 62 46"
CUT_W = 8
NAVY, WHITE = "#0d141a", "#f4f7f8"


def mark(fill, mask_id="fc-cut"):
    return (f'<mask id="{mask_id}" maskUnits="userSpaceOnUse" x="0" y="0" width="64" height="64"><rect width="64" height="64" fill="#fff"/>'
            f'<path d="{MARK_CUT}" fill="none" stroke="#000" stroke-width="{CUT_W}" stroke-linecap="round"/></mask>'
            f'<path d="{MARK_BODY}" fill="{fill}" mask="url(#{mask_id})"/>')


def icon(full_bleed=False):
    """The favicon: the block in navy with the river painted white, so it reads on light and dark tabs alike.
    full_bleed: the touch icon, a plain navy square that the phone rounds itself."""
    body = '<rect width="64" height="64" fill="%s"/>' % NAVY if full_bleed else f'<path d="{MARK_BODY}" fill="{NAVY}"/>'
    clip = "" if full_bleed else ' clip-path="url(#fc-k)"'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><clipPath id="fc-k"><path d="{MARK_BODY}"/></clipPath>{body}'
            f'<path d="{MARK_CUT}" fill="none" stroke="{WHITE}" stroke-width="{CUT_W}" stroke-linecap="round"{clip}/></svg>')


# The card is shown 268 px wide in Devpost's gallery (a 0.223 scale), so no text on it is set under 60 px:
# 60 px lands at 13.4 px. main() measures every text box in the render and refuses to write the card if one is smaller.
CARD_SHOWN, CARD_MIN_PX = 268, 13
MAIN_STEM = ("Deep River", "Cape Fear River")  # the river Asheboro's call list walks


def card(saved):
    """The Devpost card on the page's dark map plate: the river Asheboro's list walks, bright over the basin's
    network; 10 and 77 stacked, each with its label beside it; the people served; the mark small beside the
    wordmark in the corner."""
    river, full = lc.numbers(saved)
    box, P = (560, -30, 780, 880), lc.PLATE
    net, stem = lc.rivers_path(box), lc.rivers_path(box, MAIN_STEM)
    return f"""<!doctype html><meta charset="utf-8"><style>{font_css(FONTS)}
body {{ margin:0; width:1200px; height:800px; background:{P["sea"]}; overflow:hidden; position:relative }}
svg.r {{ position:absolute; inset:0 }} .t {{ position:absolute; left:64px; top:52px }} .t p {{ margin:0 }}
.wm {{ display:flex; align-items:center; gap:18px; font:600 60px/1 Newsreader,Georgia,serif; color:{P["ink"]} }}
.wm svg {{ width:60px; height:60px }}
.row {{ display:flex; align-items:center; gap:34px; margin-top:22px }}
.n {{ font:500 230px/.86 Newsreader,Georgia,serif; letter-spacing:-.02em; font-variant-numeric:lining-nums; min-width:250px; text-align:right }}
.n.a {{ color:{P["ink"]} }} .n.b {{ color:{P["water"]} }}
.l {{ font:500 60px/1.08 Archivo,sans-serif; color:{P["ink"]} }}
.p {{ font:500 60px/1 Archivo,sans-serif; color:{P["ink"]}; margin-top:44px !important }}
</style>
<svg class="r" width="1200" height="800"><g fill="none" stroke-linejoin="round" stroke-linecap="round">
<path d="{net}" stroke="{P["hydro"]}" stroke-width="1.4" opacity=".38"/>
<path d="{stem}" stroke="{P["water"]}" stroke-width="9"/></g></svg>
<div class="t"><p class="wm"><svg viewBox="0 0 64 64">{mark(P["ink"])}</svg>First Call</p>
<div class="row" style="margin-top:56px"><p class="n a">{river}</p><p class="l">named in<br>the notice</p></div>
<div class="row"><p class="n b">{full}</p><p class="l">on the<br>call list</p></div>
<p class="p">{saved["people"]:,} people served</p></div>"""


# The smallest text box on the card, in px at the gallery's 268 px width: every element with its own text, its
# rendered font size times the scale.
SMALLEST_TEXT_JS = """(shown) => Math.min(...[...document.querySelectorAll('body *')]
  .filter(e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))
  .map(e => parseFloat(getComputedStyle(e).fontSize))) * shown / 1200"""


PAGES = ["index.html", "watch.html", "judges.html", "eval.html"]


def data_uri(svg):
    """The favicon inline, so the cold load makes no request for it (check_layout.py pins the count)."""
    from urllib.parse import quote
    return "data:image/svg+xml," + quote(svg.replace('"', "'"), safe=" =:/'<>")


def write_pages(svg):
    """Put the favicon (inline) into every page, and the header mark into index.html, in the title's ink."""
    import re
    for page in PAGES:
        path = ROOT / "web" / page
        html = path.read_text(encoding="utf-8")
        html, n = re.subn(r'<link rel="icon" href="data:image/svg\+xml,[^"]*" type="image/svg\+xml">',
                          f'<link rel="icon" href="{data_uri(svg)}" type="image/svg+xml">', html)
        assert n == 1, f"{page}: no inline icon link to replace"
        if page == "index.html":
            header = f'<svg class="logo" viewBox="0 0 64 64" aria-hidden="true" focusable="false">{mark("currentColor")}</svg>'
            html, n = re.subn(r'<h1><svg class="logo".*?</svg>First', lambda m: f"<h1>{header}First", html, flags=re.S)
            assert n == 1, "index.html: no header mark to replace"
        path.write_text(html, encoding="utf-8")


def card_text(saved):
    river, full = lc.numbers(saved)
    return f"First Call. {river} named in the notice, {full} on the call list, {saved['people']:,} people served."


def main():
    from check_layout import launch
    from playwright.sync_api import sync_playwright
    only_card = "--thumbnail" in sys.argv  # redraw docs/img/devpost/thumbnail.png only; icons and pages stay
    svg = icon()
    if not only_card:
        (ROOT / "web" / "favicon.svg").write_text(svg + "\n")
        write_pages(svg)
    saved = lc.saved_answer()
    with sync_playwright() as p:
        b = launch(p)
        for name, size, doc in [("favicon-32.png", 32, svg), ("apple-touch-icon.png", 180, icon(full_bleed=True))] if not only_card else []:
            tab = b.new_page(viewport={"width": size, "height": size})
            tab.set_content(f"<body style='margin:0;background:transparent'><img src='data:image/svg+xml;utf8,{doc.replace('#', '%23')}' width='{size}' height='{size}' style='display:block'>")
            tab.wait_for_timeout(200)
            (ROOT / "web" / name).write_bytes(tab.screenshot(omit_background=True))
            tab.close()
        tab = b.new_page(viewport={"width": 1200, "height": 800})
        tab.set_content(card(saved))
        tab.evaluate("document.fonts.ready")
        tab.wait_for_timeout(300)
        smallest = tab.evaluate(SMALLEST_TEXT_JS, CARD_SHOWN)
        assert smallest >= CARD_MIN_PX, f"card text {smallest:.1f} px at {CARD_SHOWN} px wide; the floor is {CARD_MIN_PX}"
        out = ROOT / "docs" / "img" / "devpost" / "thumbnail.png"
        out.write_bytes(lc.with_text(lc.with_text(tab.screenshot(), card_text(saved)), f"{smallest:.1f}", "SmallestTextAt268"))
        b.close()
    print("web/favicon.svg, web/favicon-32.png, web/apple-touch-icon.png, the four pages' icon links, the header mark,",
          out.relative_to(ROOT), repr(card_text(saved)))


if __name__ == "__main__":
    main()
