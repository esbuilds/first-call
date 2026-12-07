"""Axe-core (WCAG 2.0 and 2.1, levels A and AA) on every top-level web/*.html, in headless Chrome, at two widths.

    python3 tools/check_a11y.py [--port 9050]

Serves web/ itself and stops that server by PID. Axe is the vendored build in tools/vendor/axe-core (see the README
there), injected into each page after it has loaded. Runs at 1280x800 and 390x844. index.html is scanned twice at each
width: once after the call list has loaded, and once with every buyer group expanded (Expand all). The other pages are
scanned once each, after their network calls settle. Requests that leave 127.0.0.1 are refused.

Prints one line per violation (page, width, run, impact, rule, node count) and a summary. Exits 1 on any serious or
critical violation; moderate and minor ones are printed but do not fail the check.
"""
import argparse
import glob
import os
import re
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from check_layout import launch  # noqa: E402
from check_offline import DONE  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

AXE = os.path.join(HERE, "vendor", "axe-core", "axe.min.js")
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]
WIDTHS = [(1280, 800), (390, 844)]
FAILING = {"serious", "critical"}

RUN_AXE = """async (tags) => {
  const r = await axe.run(document, { runOnly: { type: 'tag', values: tags }, resultTypes: ['violations'] });
  return r.violations.map((v) => ({ id: v.id, impact: v.impact || 'unrated', help: v.help, nodes: v.nodes.length,
    targets: v.nodes.slice(0, 3).map((n) => n.target.join(' ')) }));
}"""


def scan(page, label, width, found):
    page.add_script_tag(path=AXE)
    for v in page.evaluate(RUN_AXE, TAGS):
        found.append({"where": f"{label} {width[0]}x{width[1]}", **v})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9050)
    ap.add_argument("--web", default=os.path.join(ROOT, "web"), help=argparse.SUPPRESS)  # to run against another checkout
    args = ap.parse_args()

    probe = socket.socket()
    in_use = probe.connect_ex(("127.0.0.1", args.port)) == 0
    probe.close()
    if in_use:
        sys.exit(f"Port {args.port} is in use. Pass --port with a free one.")
    pages = sorted(os.path.basename(p) for p in glob.glob(os.path.join(args.web, "*.html")))
    if not pages or not os.path.exists(AXE):
        sys.exit(f"Nothing to scan: {len(pages)} top-level pages in {args.web}, axe at {AXE}.")
    server = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", args.web, str(args.port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{args.port}/"
    local = re.compile(rf"^http://127\.0\.0\.1:{args.port}/")
    found = []
    runs = 0
    try:
        time.sleep(1)
        with sync_playwright() as p:
            browser = launch(p)
            for width in WIDTHS:
                for name in pages:
                    ctx = browser.new_context(viewport={"width": width[0], "height": width[1]}, service_workers="block")
                    ctx.route(re.compile(r".*"), lambda r: r.continue_() if local.match(r.request.url) else r.abort())
                    page = ctx.new_page()
                    page.goto(base + name)
                    if name == "index.html":
                        page.locator("[data-skip]").click(timeout=20000)
                        page.wait_for_function(DONE, timeout=60000)
                        page.wait_for_timeout(1500)
                        scan(page, name, width, found)
                        runs += 1
                        # A DOM click: a pointer click at the button's centre can land on the sticky lens tabs above it.
                        page.evaluate("() => document.getElementById('expandall').click()")
                        page.wait_for_timeout(800)
                        scan(page, f"{name} (expanded)", width, found)
                        runs += 1
                    else:
                        try:
                            page.wait_for_load_state("networkidle", timeout=15000)
                        except Exception:
                            pass
                        page.wait_for_timeout(1000)
                        scan(page, name, width, found)
                        runs += 1
                    ctx.close()
            browser.close()
    finally:
        server.terminate()

    blocking = [f for f in found if f["impact"] in FAILING]
    for f in found:
        flag = "FAIL" if f["impact"] in FAILING else "note"
        print(f"{flag}  {f['where']}: {f['impact']} {f['id']}, {f['nodes']} node(s): {f['help']} "
              f"(e.g. {'; '.join(f['targets'])})")
    nodes = sum(f["nodes"] for f in found)
    print(f"axe: {len(found)} violation(s) ({nodes} node(s)) across {runs} runs at {len(WIDTHS)} widths; "
          f"{len(blocking)} serious or critical.")
    if blocking:
        sys.exit(f"{len(blocking)} serious or critical violation(s)")
    print("a11y: no serious or critical violations.")


if __name__ == "__main__":
    main()
