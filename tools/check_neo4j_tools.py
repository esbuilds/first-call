"""Run README's "Open it in Neo4j's tools" exactly as written, in a fresh shell and in Chrome.

    python3 tools/check_neo4j_tools.py [--store-url URL] [--port 8802] [--bolt 8803]

Before publishing, the README's store URL is a placeholder (PUBLISH_COMMIT), so by default this serves
store/first-call.rl on http://127.0.0.1:<port>/ and puts that URL in the README's STORE= line.
After publishing, pass --store-url with nothing else to check the real raw GitHub URL (or omit it:
once PUBLISH_COMMIT is filled in, the README's own URL is used). The Bolt port 7687 is swapped for
--bolt. Checks:
- the `curl | shasum` line prints the README's sha256 (or, while it's a placeholder, the local store's);
- the `relate --load` line prints the ten river systems;
- the `relate serve` line starts, and the README's browser.neo4j.io link carries the README's statement;
- in Chrome, Connect then Run draws Nodes (154), Utility (77), Relationships (161).
Needs Playwright for Python and Google Chrome. Chrome's local network prompt is not exercised (see below).
"""
import argparse
import hashlib
import http.server
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHELL = ["env", "-i", f"HOME={os.environ['HOME']}", f"PATH={os.environ['PATH']}", "bash", "-c"]  # a fresh shell


def section():
    text = open(os.path.join(ROOT, "docs", "relate.md")).read()  # moved from the README on 2026-11-28
    return text.split("## Open it in Neo4j's tools", 1)[1].split("\n## ", 1)[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--store-url")
    ap.add_argument("--port", type=int, default=8802)
    ap.add_argument("--bolt", type=int, default=8803)
    args = ap.parse_args()

    sec = section()
    load_block, serve_block = re.findall(r"```sh\n(.*?)```", sec, re.S)
    cypher = re.search(r"```cypher\n(.*?)\n```", sec, re.S).group(1)
    link = re.search(r"\((https://browser\.neo4j\.io/\?[^)\s]+)\)", sec).group(1)
    readme_url = re.search(r"^STORE=(\S+)$", load_block, re.M).group(1)
    readme_sha = re.search(r"should print (\S+)", load_block).group(1)

    fails = []

    def check(ok, text):
        print(("ok    " if ok else "FAIL  ") + text)
        if not ok:
            fails.append(text)

    httpd = None
    url = args.store_url or (None if "PUBLISH_COMMIT" in readme_url else readme_url)
    if not url:
        handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=os.path.join(ROOT, "store"), **k)
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{args.port}/first-call.rl"
    want_sha = hashlib.sha256(open(os.path.join(ROOT, "store", "first-call.rl"), "rb").read()).hexdigest() \
        if readme_sha == "PUBLISH_SHA256" else readme_sha
    print(f"store: {url}")
    load_block = load_block.replace(f"STORE={readme_url}", f"STORE={url}")
    serve_block = load_block.split("\n")[0] + "\n" + serve_block.replace("--bolt 7687", f"--bolt {args.bolt}")

    serve = None
    try:
        out = subprocess.run(SHELL + [load_block], capture_output=True, text=True, timeout=300).stdout
        check(want_sha in out, f"curl | shasum prints {want_sha[:12]}...")
        pwsids = re.findall(r'^\| "(NC\d{7})"', out, re.M)
        check(len(pwsids) == 10 and "SANFORD, CITY OF" in out, f"relate --load prints the ten river systems ({len(pwsids)})")

        check(urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)["arg"][0] == cypher, "the link carries the README's statement")
        serve = subprocess.Popen(SHELL + [serve_block], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        deadline = time.time() + 120
        for line in serve.stdout:
            if "Bolt enabled" in line or time.time() > deadline:
                break
        check(serve.poll() is None, f"relate serve is up on Bolt {args.bolt}")

        with sync_playwright() as p:
            # A judge's Chrome asks to allow local network access. Headless Chrome can't show that prompt and
            # refuses the connection (a CDP grant of localNetworkAccess didn't help on Chrome 158), so the
            # check is switched off here, which stands in for pressing Allow.
            browser = p.chromium.launch(channel="chrome", headless=True, args=["--disable-features=LocalNetworkAccessChecks"])
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.goto(link.replace("127.0.0.1%3A7687", f"127.0.0.1%3A{args.bolt}"))
            page.get_by_role("button", name="Connect", exact=True).click(timeout=60000)
            try:
                page.locator(".ndl-modal-root").wait_for(state="detached", timeout=30000)
            except Exception:
                check(False, "Connect closes the form: " + page.locator(".ndl-modal-root").inner_text()[:700].replace("\n", " "))
                raise
            page.locator("button:has-text('Run')").first.click(timeout=60000)
            page.wait_for_function("/Nodes \\(\\d+\\)/.test(document.body.innerText)", timeout=60000)
            body = page.inner_text("body")
            for want in ("Nodes (154)", "Utility (77)", "Relationships (161)"):
                check(want in body, f"Neo4j Browser shows {want}")
            page.screenshot(path=os.path.join(os.environ.get("TMPDIR", "/tmp"), "neo4j-browser.png"))
            browser.close()
    finally:
        if serve:
            os.killpg(serve.pid, 15)
            serve.wait()
        if httpd:
            httpd.shutdown()
    print("\nall Neo4j tools checks passed" if not fails else f"\nFAILED: {len(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
