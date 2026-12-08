"""The Edit tab's saved store (wave 12 D2) in Chrome: a Relate store saved in this browser (OPFS), opened read-only by the engine.

    python3 tools/check_opfs.py [--port 8946]

Not part of `npm test`: it needs Playwright for Python and a Chromium (FIRST_CALL_CHROME, as check_edit.py). It serves web/ on
127.0.0.1 itself and uses a fresh persistent profile in a temporary directory, so OPFS survives a reload and a browser restart.

What it checks:
- a cold load makes no OPFS store and requests no edit-store.js (the first screen is as before);
- the first Edit open builds and saves the store, and the status line says so; a reload, and then a browser restart, reopen it
  ("reopened in ... no rebuild") in under 1 s;
- on the saved store: the full-text CALL runs and returns three Brunswick names; a read-only CALL {} runs; CALL db.labels(),
  CALL db.relationshipTypes() and SHOW INDEXES run; CREATE, MERGE, SET, DETACH DELETE, FOREACH, a CREATE inside CALL {},
  CREATE INDEX and the write procedure apoc.create.addLabels each come back as the engine's own refusal
  ("Relate refused it: ... WriteOnReadOnlyAccessDatabase ..."); node and relationship counts are unchanged afterwards;
- the remedy example still gives the same 77 rows, row for row; Sales one deep returns rows;
- a second tab, while the first holds the store, says it uses its in-memory copy because another tab holds the saved store,
  answers RETURN 1, runs CALL db.labels(), CALL db.relationshipTypes() and SHOW INDEXES (wave 13: read procedures and SHOW
  statements pass the page's own checks), and refuses FOREACH and apoc.create.addLabels with those checks;
- a runaway query stops at 5 s; the next run waits for the stopped worker's lock, reopens the saved store and answers there
  (wave 13; the status line gives the wait), and a write after it is still the engine's own refusal;
- no page error at any step.
"""
import argparse
import glob
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright
from check_layout import skip_story  # noqa: E402
import ui_reveal  # noqa: F401  (opens the tab or menu that holds a control before pressing it)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILS = []
WRITES = {
    "CREATE": "CREATE (:X {a: 1})",
    "MERGE": "MERGE (:X {a: 2})",
    "SET": "MATCH (u:Utility {pwsid: 'NC0410020'}) SET u.name = 'x'",
    "DETACH DELETE": "MATCH (n:Notice) DETACH DELETE n",
    "FOREACH": "FOREACH (i IN [1] | CREATE (:X))",
    "CREATE inside CALL {}": "CALL { CREATE (:X) } RETURN 1 AS one",
    "CREATE INDEX": "CREATE INDEX zz FOR (n:X) ON (n.a)",
    "apoc.create.addLabels": "MATCH (u:Utility {pwsid: 'NC0410020'}) CALL apoc.create.addLabels(u, ['X']) YIELD node RETURN node.name",
}
FULLTEXT = "CALL db.index.fulltext.queryNodes('utility_name_ft', 'brunswick') YIELD node RETURN node.name AS name LIMIT 3"
CALL_READ = "MATCH (u:Utility {pwsid: 'NC0410045'}) CALL { WITH u MATCH (u)<-[:BUYS_FROM]-(b:Utility) RETURN count(b) AS c } RETURN c"
COUNTS = "MATCH (n) WITH count(n) AS nodes MATCH ()-[r]->() RETURN nodes, count(r) AS rels"
PROCS = ["CALL db.labels()", "CALL db.relationshipTypes()", "SHOW INDEXES"]  # read-only on both engines (wave 13: the in-memory copy too)
RUNAWAY = "MATCH (o:Outfall {id:'NC0026123001'})-[:DISCHARGES_TO]->(s0:Seg) MATCH p=(s0)-[:FLOWS_TO]->{0,200}(b:Seg) RETURN count(p)"


def check(ok, msg):
    print(("ok    " if ok else "FAIL  ") + msg)
    if not ok:
        FAILS.append(msg)


def chrome():
    paths = [os.environ.get("FIRST_CALL_CHROME")] + sorted(glob.glob(os.path.expanduser(
        "~/Library/Caches/ms-playwright/chromium-*/chrome-mac*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing")))
    return next((p for p in paths if p and os.path.exists(p)), None)


def free_port(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def open_edit(page, url):
    page.goto(url)
    skip_story(page)
    page.wait_for_function("window.__firstCall && window.__firstCall.loadMs", timeout=60000)
    page.evaluate("document.getElementById('cypher').open = true")
    page.evaluate("document.querySelector('[data-q]')?.click()")
    page.locator('.qview [data-view="edit"]').click()
    page.wait_for_function("/^Runs on /.test(document.getElementById('qedit-store')?.textContent || '')", timeout=30000)
    return page.inner_text("#qedit-store")


def run(page, cypher, params=""):
    page.fill("#qedit-text", cypher)
    page.fill("#qedit-params", params)
    page.click("#qedit-run")
    page.wait_for_function("document.getElementById('qedit-stop').hidden && !/^(Running|Profiling)/.test(document.querySelector('#qedit-out .phead')?.textContent || '')", timeout=15000)
    return page.inner_text("#qedit-out")


def stores(page):
    return page.evaluate("""async () => { const out = []; const root = await navigator.storage.getDirectory();
      for await (const [n, h] of root.entries()) if (n === 'relate' && h.kind === 'directory') for await (const [m] of h.entries()) out.push(m);
      return out; }""")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8946)
    args = ap.parse_args()
    if not free_port(args.port):
        sys.exit(f"port {args.port} is in use")
    exe = chrome()
    server = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", os.path.join(ROOT, "web"), str(args.port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    prof = tempfile.mkdtemp(prefix="fc-opfs-")
    url = f"http://127.0.0.1:{args.port}/"
    errors = []
    try:
        time.sleep(0.8)
        with sync_playwright() as p:
            def launch():
                ctx = p.chromium.launch_persistent_context(prof, headless=True, executable_path=exe, viewport={"width": 1440, "height": 900}, service_workers="block")
                ctx.on("page", lambda pg: pg.on("pageerror", lambda e: errors.append(str(e))))
                return ctx

            ctx = launch()
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            urls = []
            page.on("request", lambda r: urls.append(r.url))
            page.goto(url)
            skip_story(page)
            page.wait_for_function("window.__firstCall && window.__firstCall.loadMs", timeout=60000)
            check(stores(page) == [] and not any(u.endswith("edit-store.js") for u in urls), "cold load: no saved store and no edit-store.js request")

            line = open_edit(page, url)
            check(re.match(r"Runs on a Relate store saved in this browser \(OPFS\), opened read-only by the engine: built and saved in [0-9.]+ s\.", line) is not None, f"first Edit open builds the store: {line!r}")
            names = stores(page)
            check(len(names) == 1 and re.fullmatch(r"first-call-[0-9a-f]{16}", names[0]) is not None, f"one saved store, named by the graph's key: {names}")
            before = run(page, COUNTS).splitlines()[-1]
            out = run(page, FULLTEXT)
            check(out.startswith("3 rows") and "BRUNSWICK COUNTY WATER SYSTEM" in out, f"the full-text CALL runs on the saved store: {out[:120]!r}")
            out = run(page, CALL_READ)
            check(out.startswith("1 row"), f"a read-only CALL {{}} runs: {out[:60]!r}")
            for q in PROCS:
                out = run(page, q)
                check(re.match(r"\d+ rows? ·", out) is not None and not out.startswith("0 rows"), f"{q} runs on the saved store: {out[:60]!r}")
            for label, q in WRITES.items():
                out = run(page, q)
                check(out.startswith("Relate refused it:") and "WriteOnReadOnlyAccessDatabase" in out, f"{label}: the engine refuses it: {out[:110]!r}")
            after = run(page, COUNTS).splitlines()[-1]
            check(after == before == "12874\t19046", f"counts unchanged after the writes: {after!r}")
            page.click("#qedit-remedy")
            page.wait_for_function("/row for row|differ/.test(document.getElementById('qedit-out').textContent) || document.querySelector('#qedit-out .err')", timeout=30000)
            out = page.inner_text("#qedit-out")
            check("Same 77 rows, row for row." in out and "1,360 db hits" in out and "601 db hits" in out, "the remedy example on the saved store: same 77 rows, 1,360 db hits before, 601 now")
            page.click('[data-example="sales"]')
            page.wait_for_function("/rows? ·/.test(document.querySelector('#qedit-out .phead')?.textContent || '')", timeout=15000)
            check(re.match(r"\d+ rows", page.inner_text("#qedit-out .phead")) is not None, "Sales one deep returns rows")

            # A second tab while this one holds the store.
            page2 = ctx.new_page()
            line2 = open_edit(page2, url)
            check(line2 == "Runs on this tab's in-memory copy (another tab holds the saved store); the page's own checks refuse writes.", f"second tab falls back: {line2!r}")
            check(run(page2, "RETURN 1 AS one").startswith("1 row"), "second tab: RETURN 1 answers")
            for q in PROCS:
                out = run(page2, q)
                check(re.match(r"\d+ rows? ·", out) is not None and not out.startswith("0 rows"), f"second tab: {q} runs on the in-memory copy: {out[:60]!r}")
            out = run(page2, WRITES["apoc.create.addLabels"])
            check(out.startswith("Not run: SHOW PROCEDURES doesn't list apoc.create.addLabels as a read procedure"), f"second tab: the page's own check refuses apoc.create.addLabels: {out[:90]!r}")
            out = run(page2, WRITES["FOREACH"])
            check(out.startswith("Not run: FOREACH would change the graph."), f"second tab: the page's own check refuses FOREACH: {out[:70]!r}")
            page2.close()

            # Stop at 5 s, then the next run reopens the saved store once the stopped worker lets go of it.
            page.fill("#qedit-text", RUNAWAY)
            page.fill("#qedit-params", "")
            t = time.time()
            page.click("#qedit-run")
            page.wait_for_function("/^Stopped after/.test(document.querySelector('#qedit-out .phead')?.textContent || '')", timeout=8000)
            check(time.time() - t < 6.5, f"a runaway query stops at 5 s ({time.time() - t:.1f} s)")
            t = time.time()
            out = run(page, "RETURN 1 AS one")
            sec = time.time() - t
            check(out.startswith("1 row") and sec < 8, f"the next run answers in {sec:.1f} s")
            line = page.inner_text("#qedit-store")
            m = re.match(r"Runs on a Relate store saved in this browser \(OPFS\), opened read-only by the engine: reopened in ([0-9.]+) s, no rebuild(?:, after ([0-9.]+) s waiting for the stopped run to let go of it)?\. Relate itself refuses any write\.", line)
            check(m is not None, f"after Stop the next run is on the saved store again: {line!r}")
            if m:
                print(f"      lock released {m.group(2) or '0.0'} s after the stop; reopened in {m.group(1)} s")
            out = run(page, WRITES["SET"])
            check(out.startswith("Relate refused it:") and "WriteOnReadOnlyAccessDatabase" in out, f"after Stop a write is still the engine's own refusal: {out[:80]!r}")

            # Reload, then a browser restart: both reopen without a rebuild.
            line = open_edit(page, url)
            m = re.match(r"Runs on a Relate store saved in this browser \(OPFS\), opened read-only by the engine: reopened in ([0-9.]+) s, no rebuild\.", line)
            check(m is not None and float(m.group(1)) < 1, f"reload reopens the store: {line!r}")
            ctx.close()
            ctx = launch()
            page = ctx.new_page()
            line = open_edit(page, url)
            m = re.match(r"Runs on a Relate store saved in this browser \(OPFS\), opened read-only by the engine: reopened in ([0-9.]+) s, no rebuild\.", line)
            check(m is not None and float(m.group(1)) < 1, f"browser restart reopens the store: {line!r}")
            check(run(page, "MATCH (n) RETURN count(n) AS n").startswith("1 row"), "after the restart a read answers")
            ctx.close()
        check(not errors, f"no page errors ({errors[:2]})")
    finally:
        server.terminate()
        server.wait()
        shutil.rmtree(prof, ignore_errors=True)
    if FAILS:
        print(f"check_opfs: {len(FAILS)} failed")
        sys.exit(1)
    print("check_opfs: all ok")


if __name__ == "__main__":
    main()
