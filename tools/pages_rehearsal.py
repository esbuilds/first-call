"""Pages rehearsal: the page as GitHub Pages will serve it, checked under /first-call/.

    python3 tools/pages_rehearsal.py [--ref main] [--port 8801] [--repo first-call] [--shots DIR]

.github/workflows/pages.yml uploads web/ from a checkout of main, as is. This builds the same tree
(`git archive <ref> web`, so only committed files, like the workflow's checkout), puts it at
/first-call/ under a plain static server on 127.0.0.1, and runs:
- tools/check_layout.py and tools/check_tour.py unchanged, with their pages pointed at /first-call/
  and their own server swapped for this one;
- the deep links (/first-call/, ?tour=1, ?start=<outfall>, ?start=pin:, ?start=box:) at 1440 and 390 px:
  each finishes its story with no console error, page error or failed request;
- relate_bg.wasm comes back as application/wasm, as on Pages;
- tools/check_offline.py unchanged under /first-call/ (web/sw.js answers an offline reload), then a redeploy:
  with the worker active, index.html changes on the server and the next online load shows the new one.
The server matches names case-sensitively, as Pages does (macOS does not), and logs every request:
any request outside /first-call/ or any 4xx or 5xx fails the run. Needs Playwright for Python, like the checks.
"""
import argparse
import http.server
import io
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import threading
import types
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# The repo name is the Pages subpath. HANDOFF's publish command pushes to github.com/esbuilds/first-call,
# so Pages serves https://esbuilds.github.io/first-call/. Pass --repo if the public repo is named otherwise.
REPO = "first-call"
sys.path.insert(0, HERE)

import check_layout  # noqa: E402
import check_offline  # noqa: E402
import check_tour  # noqa: E402
from playwright.sync_api import Page, sync_playwright  # noqa: E402

LOG = []  # (path, status) for every request the server answered


def build(ref, dest):
    tar = subprocess.run(["git", "-C", ROOT, "archive", "--format=tar", ref, "web"], check=True, capture_output=True).stdout
    site = os.path.join(dest, REPO)
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        for m in t.getmembers():
            if m.name.startswith("web/"):
                m.name = m.name[4:]
                t.extract(m, site)
    return dest


def handler(root):
    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=root, **k)

        def handle(self):
            try:
                super().handle()
            except (BrokenPipeError, ConnectionResetError):
                pass  # a page closed mid-download (its worker still precaching): not a failed request

        def send_head(self):
            # Pages is case-sensitive; macOS is not. Refuse a path whose spelling differs from the disk's.
            path, rel = root, self.path.split("?")[0].split("#")[0]
            for part in [p for p in urllib.request.unquote(rel).split("/") if p]:
                if not os.path.isdir(path) or part not in os.listdir(path):
                    self.send_error(404)
                    return None
                path = os.path.join(path, part)
            return super().send_head()

        def log_request(self, code="-", size="-"):
            LOG.append((self.path, code))  # an int or HTTPStatus; both compare equal to 404

        def log_message(self, *a):
            pass
    return H


class Server:
    """Stands in for the checks' `subprocess.Popen([... http.server ..., port])`."""
    def __init__(self, root, port):
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler(root))
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def terminate(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def wait(self):
        pass


def under_subpath(url):
    # http://127.0.0.1:<port>/<rest> -> http://127.0.0.1:<port>/first-call/<rest>
    return re.sub(r"^(http://127\.0\.0\.1:\d+)/(?!%s/)" % REPO, r"\1/%s/" % REPO, url)


def run_check(module, argv, root):
    module.subprocess = types.SimpleNamespace(Popen=lambda cmd, **k: Server(root, int(cmd[-1])), DEVNULL=None)
    sys.argv = [module.__name__] + argv
    try:
        code = module.main()
    except SystemExit as e:
        code = e.code
    return code or 0


DEEP = ["", "?tour=1", "?start=NC0026123001", "?start=pin:35.40662,-78.68063", "?start=box:35.5,-80.3,36.4,-78.8"]


def deep_links(root, port):
    fails = []
    server = Server(root, port)
    try:
        with sync_playwright() as p:
            browser = check_layout.launch(p)
            for width, height in ((1440, 900), (390, 844)):
                for q in DEEP:
                    errors = []
                    page = browser.new_page(viewport={"width": width, "height": height})
                    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                    page.on("pageerror", lambda e: errors.append(f"pageerror {e}"))
                    page.on("requestfailed", lambda r: errors.append(f"failed {r.url}"))
                    page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
                    page.goto(f"http://127.0.0.1:{port}/{REPO}/{q}")
                    try:
                        page.wait_for_function("document.body.dataset.stage === 'done'", timeout=90000)
                    except Exception as e:
                        errors.append(f"story never finished: {str(e).splitlines()[0]}")
                    ok = not errors
                    print(("ok    " if ok else "FAIL  ") + f"{width} px /{REPO}/{q}: story done, no errors {errors[:3]}")
                    if not ok:
                        fails.append(q)
                    page.close()
            # A link without the trailing slash: Pages redirects /first-call to /first-call/; relative paths need it.
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{port}/{REPO}")
            ok = page.url.endswith(f"/{REPO}/")
            print(("ok    " if ok else "FAIL  ") + f"/{REPO} lands on {page.url}")
            fails += [] if ok else ["no slash"]
            page.close()
            browser.close()
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/{REPO}/vendor/relate-wasm/relate_bg.wasm") as r:
            ctype = r.headers["Content-Type"]
        ok = ctype == "application/wasm"
        print(("ok    " if ok else "FAIL  ") + f"relate_bg.wasm served as {ctype}")
        fails += [] if ok else ["wasm type"]
    finally:
        server.terminate()
    return fails


def redeploy(root, port):
    """The worker must never serve a stale page: after a redeploy, an online visitor's next load is the new index.html."""
    page_file = os.path.join(root, REPO, "index.html")
    old = open(page_file, encoding="utf-8").read()
    server = Server(root, port)
    try:
        with sync_playwright() as p:
            browser = check_layout.launch(p)
            page = browser.new_context().new_page()
            page.goto(f"http://127.0.0.1:{port}/{REPO}/")
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=90000)
            check_offline.worker_ready(page)
            page.reload()  # now the worker answers this tab
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=90000)
            served = page.evaluate("!!navigator.serviceWorker.controller")
            with open(page_file, "w", encoding="utf-8") as f:
                f.write(old.replace("<title>First Call</title>", "<title>First Call, redeployed</title>", 1))
            page.reload()
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=90000)
            ok = served and page.title() == "First Call, redeployed"
            print(("ok    " if ok else "FAIL  ") + f"redeploy: worker in control {served}, next online load shows {page.title()!r}")
            browser.close()
    finally:
        server.terminate()
        with open(page_file, "w", encoding="utf-8") as f:
            f.write(old)
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="main", help="the commit Pages would deploy (default main)")
    ap.add_argument("--port", type=int, default=8801)
    ap.add_argument("--repo", default="first-call", help="the GitHub repo name, which is the Pages subpath")
    ap.add_argument("--shots", default=os.path.join(tempfile.gettempdir(), "pages-rehearsal-shots"))
    args = ap.parse_args()
    global REPO
    REPO = args.repo

    sha = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", args.ref], check=True, capture_output=True, text=True).stdout.strip()
    root = build(args.ref, tempfile.mkdtemp(prefix="pages-rehearsal-"))
    files = [os.path.join(d, f) for d, _, fs in os.walk(root) for f in fs]
    print(f"site: {args.ref} ({sha}), {len(files)} files, {sum(map(os.path.getsize, files)) / 1e6:.1f} MB, "
          f"largest {max(map(os.path.getsize, files)) / 1e6:.1f} MB, at http://127.0.0.1:{args.port}/{REPO}/")

    orig_goto = Page.goto
    Page.goto = lambda self, url, **k: orig_goto(self, under_subpath(url), **k)
    results = {}
    print("\n== check_layout under the subpath")
    results["layout"] = run_check(check_layout, ["--port", str(args.port)], root)
    print("\n== check_tour under the subpath")
    results["tour"] = run_check(check_tour, ["--port", str(args.port), "--shots", args.shots], root)
    print("\n== check_offline under the subpath")
    results["offline"] = run_check(check_offline, ["--port", str(args.port)], root)
    Page.goto = orig_goto
    print("\n== redeploy with the worker active")
    results["redeploy"] = redeploy(root, args.port)
    print("\n== deep links, console, wasm")
    results["deep links"] = len(deep_links(root, args.port))

    outside = sorted({p for p, _ in LOG if not p.startswith(f"/{REPO}/") and p != f"/{REPO}"})
    missing = sorted({p for p, c in LOG if isinstance(c, int) and c >= 400})
    print(f"\n== server log: {len(LOG)} requests, {len(outside)} outside /{REPO}/, {len(missing)} errors (4xx or 5xx)")
    for p in outside + missing:
        print("FAIL  " + p)
    results["requests"] = len(outside) + len(missing)

    bad = [k for k, v in results.items() if v]
    print(f"\nrehearsal of {sha}: " + ("passed" if not bad else "FAILED: " + ", ".join(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
