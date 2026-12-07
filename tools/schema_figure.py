"""The data-model figure, drawn from the store: docs/img/schema.svg (and a 1440 x 960 PNG, 3:2, for Devpost).

    .venv/bin/python tools/schema_figure.py               # writes docs/img/schema.svg
    .venv/bin/python tools/schema_figure.py --counts      # prints the README's count line
    python3 tools/schema_figure.py --png docs/img/devpost/09.png   # renders that SVG (needs Playwright)

Every label, relationship type and count comes from opening store/first-call.rl read-only, so the figure
cannot drift: tests/pipeline/test_schema_figure.py regenerates it and checks each count against the store.
A label or relationship type with no place in LAYOUT stops the script rather than being left out. The
property keys shown are a chosen few (ids, km, hours, population), each checked to exist in the store.
Fonts and colors are the chart redesign's (web/index.html); the woff2 files are embedded from --fonts so
the SVG keeps its type inside a GitHub <img>. A missing font file falls back to the stack and says so.
"""
import argparse
import base64
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "img" / "schema.svg"
FONTS = ROOT / "web" / "vendor" / "fonts"

# The page's light pane (web/index.html :root): --sewer navy for the walk, --water the one blue, --sewer-wash
# behind the walk's boxes (wave 7 J: the old buff fill is gone).
NAVY, WASH, BLUE = "#173b5b", "#e3e8ee", "#0061a8"
PAPER, INK, MUTED, LINE, SIDE = "#f5f7f9", "#131c24", "#46515a", "#c3cad1", "#8a949b"
W, H = 1200, 750
BW, BH = 190, 130  # node box
CX = [135, 445, 755, 1065]  # column centers
CY = [190, 420, 650]  # row centers

# label: (column, row, property keys shown, on the call-list walk)
LAYOUT = {
    "Facility": (1, 0, ["uin", "name"], False),
    "Permit": (0, 0, ["npdes_id", "type", "major"], False),
    "Outfall": (0, 1, ["id", "npdes_id", "comid"], True),
    "Seg": (1, 1, ["id", "river_km_to_mouth", "tidal"], True),
    "Intake": (2, 1, ["id", "pwsid", "comid"], True),
    "Utility": (3, 1, ["pwsid", "population", "phone"], True),
    "Notice": (3, 0, ["date", "title", "url"], False),
    "Gauge": (1, 2, ["site", "qa_cfs"], False),
    "Reading": (0, 2, ["date", "cfs", "ratio"], False),
}
# type: (from label, to label, property keys shown, on the walk)
EDGES = {
    "HOLDS": ("Facility", "Permit", [], False),
    "HAS_OUTFALL": ("Permit", "Outfall", [], False),
    "DISCHARGES_TO": ("Outfall", "Seg", ["km", "hours"], True),
    "FLOWS_TO": ("Seg", "Seg", ["km", "hours", "tidal"], True),
    "DRAWS_FROM": ("Intake", "Seg", [], True),
    "OPERATES": ("Utility", "Intake", [], True),
    "BUYS_FROM": ("Utility", "Utility", ["availability"], True),
    "NAMED": ("Notice", "Utility", [], False),
    "ABOUT": ("Notice", "Outfall", [], False),
    "GAUGED_BY": ("Seg", "Gauge", [], False),
    "READ": ("Gauge", "Reading", [], False),
}


def read_store(path):
    """{label: (count, keys)}, {type: (from, to, count, keys)} from the store, opened read-only."""
    import relate
    con = relate.connect(str(path), read_only=True)
    try:
        q = lambda s: [dict(r) for r in con.execute(s).fetchall()]
        nodes = {}
        for r in q("MATCH (n) UNWIND labels(n) AS l RETURN l, count(*) AS n"):
            keys = q(f"MATCH (n:{r['l']}) UNWIND keys(n) AS k RETURN DISTINCT k")
            nodes[r["l"]] = (r["n"], {k["k"] for k in keys})
        rels = {}
        for r in q("MATCH (a)-[r]->(b) RETURN type(r) AS t, labels(a)[0] AS a, labels(b)[0] AS b, count(*) AS n"):
            if r["t"] in rels:
                sys.exit(f"{r['t']} joins more than one pair of labels; the figure draws one arrow per type")
            keys = q(f"MATCH ()-[r:{r['t']}]->() UNWIND keys(r) AS k RETURN DISTINCT k")
            rels[r["t"]] = (r["a"], r["b"], r["n"], {k["k"] for k in keys})
    finally:
        con.close()
    return nodes, rels


def check(nodes, rels):
    if set(nodes) != set(LAYOUT):
        sys.exit(f"labels in the store but not the figure: {set(nodes) - set(LAYOUT)}; "
                 f"in the figure but not the store: {set(LAYOUT) - set(nodes)}")
    if set(rels) != set(EDGES):
        sys.exit(f"types in the store but not the figure: {set(rels) - set(EDGES)}; "
                 f"in the figure but not the store: {set(EDGES) - set(rels)}")
    for label, (_, _, props, _) in LAYOUT.items():
        if missing := set(props) - nodes[label][1]:
            sys.exit(f"{label} has no property {missing} in the store")
    for t, (a, b, props, _) in EDGES.items():
        if (rels[t][0], rels[t][1]) != (a, b):
            sys.exit(f"{t} runs {rels[t][0]}->{rels[t][1]} in the store, {a}->{b} in the figure")
        if missing := set(props) - rels[t][3]:
            sys.exit(f"{t} has no property {missing} in the store")


def font_css(font_dir):
    faces = [("Newsreader", "newsreader-latin-wght.woff2", "400 650", ""),
             ("Archivo", "archivo-latin-wdth-wght.woff2", "100 900", "font-stretch: 62% 125%;"),
             ("JetBrains Mono", "jetbrains-mono-latin-wght.woff2", "100 800", "")]
    css = []
    for family, name, weight, extra in faces:
        f = Path(font_dir) / name
        if not f.exists():
            print(f"schema_figure: {f} not found; {family} falls back to its stack", file=sys.stderr)
            continue
        data = base64.b64encode(f.read_bytes()).decode()
        css.append(f'@font-face {{ font-family: "{family}"; src: url(data:font/woff2;base64,{data}) '
                   f'format("woff2"); font-weight: {weight}; {extra} }}')
    return "".join(c + "\n" for c in css)


def text(x, y, s, cls, anchor="middle"):
    return f'<text x="{x}" y="{y}" class="{cls}" text-anchor="{anchor}">{escape(s)}</text>'


def edge_label(x, y, t, n, props, walk, anchor="middle", keys_y=None):
    """Type and count from baseline y, then the property keys (at keys_y, or on the next line)."""
    lines = [text(x, y, t, "et walk" if walk else "et", anchor), text(x, y + 17, f"{n:,}", "en", anchor)]
    if props:
        lines.append(text(x, keys_y or y + 33, "{" + ", ".join(props) + "}", "ep", anchor))
    return "".join(lines)


def svg(nodes, rels, font_dir=FONTS):
    total_n = sum(n for n, _ in nodes.values())
    total_r = sum(r[2] for r in rels.values())
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'role="img" aria-labelledby="t d">',
           f'<title id="t">First Call\'s graph model</title>',
           f'<desc id="d">{len(nodes)} labels and {len(rels)} relationship types in store/first-call.rl: '
           f'{total_n:,} nodes and {total_r:,} relationships.</desc>',
           f"""<style>
{font_css(font_dir)}.h {{ font: 600 30px Newsreader, "Iowan Old Style", Charter, Georgia, serif; fill: {INK}; }}
.s {{ font: 400 15px Archivo, "Avenir Next", "Segoe UI", system-ui, sans-serif; fill: {MUTED}; }}
.nl {{ font: 600 23px Newsreader, "Iowan Old Style", Charter, Georgia, serif; fill: {INK}; }}
.nc {{ font: 700 15px Archivo, "Avenir Next", "Segoe UI", system-ui, sans-serif; fill: {INK}; }}
.np {{ font: 400 14px "JetBrains Mono", ui-monospace, Menlo, Consolas, monospace; fill: {MUTED}; }}
.et {{ font: 600 14px "JetBrains Mono", ui-monospace, Menlo, Consolas, monospace; fill: {MUTED}; }}
.et.walk {{ fill: {NAVY}; }}
.en {{ font: 700 15px Archivo, "Avenir Next", "Segoe UI", system-ui, sans-serif; fill: {INK}; }}
.ep {{ font: 400 13px "JetBrains Mono", ui-monospace, Menlo, Consolas, monospace; fill: {MUTED}; }}
</style>""",
           f'<rect width="{W}" height="{H}" fill="{PAPER}"/>',
           '<defs>' + "".join(
               f'<marker id="a{k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
               f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
               for k, c in (("w", NAVY), ("s", SIDE))) + '</defs>',
           text(40, 58, "First Call's graph, read from the store", "h", "start"),
           text(40, 86, f"store/first-call.rl: {len(nodes)} labels, {len(rels)} relationship types, "
                        f"{total_n:,} nodes, {total_r:,} relationships. Counts written by tools/schema_figure.py.",
                "s", "start"),
           f'<line x1="760" y1="{H - 36}" x2="800" y2="{H - 36}" stroke="{NAVY}" stroke-width="3"/>',
           text(810, H - 31, "the call-list walk: outfall, river, intake, utility, buyers", "s", "start")]

    for label, (c, r, props, walk) in LAYOUT.items():
        x, y = CX[c] - BW / 2, CY[r] - BH / 2
        fill, stroke = (WASH, BLUE if label in ("Intake", "Utility") else NAVY) if walk else (PAPER, LINE)
        n = nodes[label][0]
        out.append(f'<g data-label="{label}" data-count="{n}">'
                   f'<rect x="{x}" y="{y}" width="{BW}" height="{BH}" rx="6" fill="{fill}" stroke="{stroke}" '
                   f'stroke-width="{2 if walk else 1.5}"/>'
                   + text(x + 14, y + 32, label, "nl", "start")
                   + text(x + BW - 14, y + 31, f"{n:,}", "nc", "end")
                   + "".join(text(x + 14, y + 62 + 19 * i, p, "np", "start") for i, p in enumerate(props))
                   + "</g>")

    def box(label):
        c, r, _, _ = LAYOUT[label]
        return CX[c], CY[r]

    def draw(t, d, lx, ly, anchor="middle", keys_y=None):
        a, b, props, walk = EDGES[t]
        n = rels[t][2]
        style = f'stroke="{NAVY}" stroke-width="2.5"' if walk else f'stroke="{SIDE}" stroke-width="1.5"'
        out.append(f'<g data-type="{t}" data-count="{n}"><path d="{d}" fill="none" {style} '
                   f'marker-end="url(#a{"w" if walk else "s"})"/>'
                   + edge_label(lx, ly, t, n, props, walk, anchor, keys_y) + "</g>")

    def across(t):
        """A straight arrow between side-by-side boxes, label above, keys below."""
        (ax, ay), (bx, _) = box(EDGES[t][0]), box(EDGES[t][1])
        sgn = 1 if bx > ax else -1
        x1, x2, y = ax + sgn * BW / 2, bx - sgn * (BW / 2 + 2), ay
        draw(t, f"M{x1},{y} L{x2},{y}", (x1 + x2) / 2, y - 24, keys_y=y + 20)

    across("HOLDS")
    across("DISCHARGES_TO")
    across("DRAWS_FROM")
    across("OPERATES")
    across("READ")
    px, py = box("Permit")
    draw("HAS_OUTFALL", f"M{px - 40},{py + BH / 2} L{px - 40},{py + 230 - BH / 2 - 2}", px - 32, py + 95, "start")
    sx, sy = box("Seg")
    draw("GAUGED_BY", f"M{sx - 45},{sy + BH / 2} L{sx - 45},{sy + 230 - BH / 2 - 2}", sx - 53, sy + 100, "end")
    # FLOWS_TO: a loop off Seg's lower right corner; its label sits in the empty space under Intake.
    draw("FLOWS_TO", f"M{sx + 50},{sy + BH / 2} C{sx + 60},{sy + 130} {sx + 175},{sy + 105} "
                     f"{sx + BW / 2 + 2},{sy + 40}", sx + 128, sy + 108, "start")
    ux, uy = box("Utility")
    # BUYS_FROM: a loop under Utility, buyer to seller.
    draw("BUYS_FROM", f"M{ux - 35},{uy + BH / 2} C{ux - 70},{uy + 150} {ux + 70},{uy + 150} "
                      f"{ux + 35},{uy + BH / 2 + 2}", ux, uy + 150)
    nx, ny = box("Notice")
    draw("NAMED", f"M{nx + 30},{ny + BH / 2} L{nx + 30},{uy - BH / 2 - 2}", nx + 40, ny + 98, "start")
    ox, oy = box("Outfall")
    y_run = oy - BH / 2 - 26
    draw("ABOUT", f"M{nx - 50},{ny + BH / 2} L{nx - 50},{y_run} L{ox + 70},{y_run} L{ox + 70},{oy - BH / 2 - 2}",
         CX[2], y_run - 26)
    out.append("</svg>")
    return "\n".join(out) + "\n"


def counts_line(nodes, rels):
    """The README's count line under the model block, in LAYOUT and EDGES order."""
    return ("Counts in the store (`tools/schema_figure.py --counts`): "
            + ", ".join(f"{l} {nodes[l][0]:,}" for l in LAYOUT) + "; "
            + ", ".join(f"{t} {rels[t][2]:,}" for t in EDGES) + ".")


def png(svg_path, png_path):
    """Render the SVG at 1440 x 900 (1.2x its 1200 x 750 box), centred on paper in a 1440 x 960 (3:2) frame, in headless Chromium."""
    sys.path.insert(0, str(ROOT / "tools"))
    from check_layout import launch
    from playwright.sync_api import sync_playwright
    data = base64.b64encode(Path(svg_path).read_bytes()).decode()
    with sync_playwright() as p:
        browser = launch(p)
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        page.set_content(f'<body style="margin:0;padding-top:30px;background:{PAPER}"><img src="data:image/svg+xml;base64,{data}" '
                         f'width="1440" height="900" style="display:block"></body>')
        page.wait_for_timeout(300)
        page.screenshot(path=str(png_path))
        browser.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--fonts", default=str(FONTS), help="directory holding the chart redesign's woff2 files")
    ap.add_argument("--counts", action="store_true", help="print the README's count line and exit")
    ap.add_argument("--png", help="render the existing --out SVG to this PNG instead of regenerating it")
    a = ap.parse_args()
    if a.png:
        return png(a.out, a.png)
    from pipeline.build_store import STORE
    nodes, rels = read_store(STORE)
    check(nodes, rels)
    if a.counts:
        return print(counts_line(nodes, rels))
    Path(a.out).write_text(svg(nodes, rels, a.fonts))
    print(f"wrote {a.out}: {len(nodes)} labels, {len(rels)} relationship types")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    main()
