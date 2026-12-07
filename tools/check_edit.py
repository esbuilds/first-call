"""The Edit view (wave 6 A) in Chrome: path queries that never finish cannot take the page down, and its examples run.

    python3 tools/check_edit.py [--port 8942]

Not part of `npm test`: it needs Playwright for Python and a Chromium (FIRST_CALL_CHROME, as check_tour.py).
It serves web/ on 127.0.0.1 itself, on a port it first checks is free, and stops that server by PID.

What it checks, in one tab at 1440x900:
- a cold load requests no edit-worker.js; opening Edit builds the worker, with no second graph.json or wasm request;
- each of judge.md F1's three queries shows "Stopped after 5 s. If it's a path pattern, add ALL SHORTEST or anchor both ends." within
  6 s of Run, and while it runs the page's own thread answers in under 1 s;
- after each stop: RETURN 1 inside Edit returns 1 row (a fresh worker), and Rerun on the page returns 77 rows;
- Plan on an F1 query stops the same way; Stop ends a run before 5 s; a chain of 20,000 "+ 1" traps the engine
  at once (1.1.0 and 1.5.0) and the worker is replaced the same way; a syntax error reads "Relate couldn't parse that:";
- Plan on a small read draws its operator tree; each of the three examples (J3) fills the box and returns rows
  in under 30 ms; no page error at any step.
Then at 390x844, after "Skip to the full list": the open drawer has its height, Plan and Edit take real clicks,
the examples run, and nothing scrolls sideways.
Then, in a fresh context: after one online visit, the network off, a reload, and Edit RETURN 1 still answers.
"""
import argparse
import glob
import os
import re
import socket
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright
import ui_reveal  # noqa: F401  (opens the tab or menu that holds a control before pressing it)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STOP = "Stopped after 5 s. If it's a path pattern, add ALL SHORTEST or anchor both ends."
F1 = [
    ("pattern line as MATCH", "MATCH (:Outfall)-[:DISCHARGES_TO]->(:Seg)-[:FLOWS_TO]->{0,200}(:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(:Utility)<-[:BUYS_FROM]-{0,3}(:Utility) RETURN count(*)"),
    ("anchored on Asheboro", "MATCH (o:Outfall {id:'NC0026123001'})-[:DISCHARGES_TO]->(:Seg)-[:FLOWS_TO]->{0,200}(:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility) RETURN DISTINCT u.name"),
    ("anchored QPP count(p)", "MATCH (o:Outfall {id:'NC0026123001'})-[:DISCHARGES_TO]->(s0:Seg) MATCH p=(s0)-[:FLOWS_TO]->{0,200}(b:Seg) RETURN count(p)"),
]
DONE = "(() => { const t = document.querySelector('#qedit-out').innerText.trim(); return t && !/^(Running|Profiling)/.test(t); })()"


def launch(p):
    paths = [os.environ.get("FIRST_CALL_CHROME")] + sorted(glob.glob(os.path.expanduser(
        "~/Library/Caches/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-*/chrome-headless-shell")), reverse=True)
    for path in paths:
        if path and os.path.exists(path):
            return p.chromium.launch(executable_path=path)
    try:
        return p.chromium.launch()
    except Exception:
        return p.chromium.launch(channel="chrome")


def flat(s):
    return re.sub(r"\s+", " ", s).strip()


def open_edit(page):
    page.get_by_role("button", name="Skip to the full list").click()
    page.locator("#caption").get_by_text("77", exact=True).first.click()
    page.locator(".qview button[data-view=edit]").click()
    page.locator("#qedit-params").fill("")


def edit(page, cypher, button="#qedit-run", cap=30):
    """Runs cypher from the Edit view. Returns (seconds from click to answer, the answer text)."""
    page.locator("#qedit-text").fill(cypher)
    t = time.time()
    page.locator(button).click()
    try:
        page.wait_for_function(DONE, timeout=cap * 1000, polling=100)
    except Exception:
        return None, "no answer"
    return round(time.time() - t, 1), flat(page.locator("#qedit-out").inner_text())


def examples(page, label, check):
    """Clicks each one-click example: it fills the box, runs, and returns rows in under 30 ms of query time."""
    for key in ["sales", "brunswick", "labels"]:
        page.locator(f'[data-example="{key}"]').click(timeout=5000)
        page.wait_for_function(DONE, timeout=15000, polling=100)
        out = flat(page.locator("#qedit-out").inner_text())
        m = re.match(r"([0-9,]+) rows? · ([0-9.]+) ms", out)
        check(m is not None and int(m.group(1).replace(",", "")) > 0 and float(m.group(2)) < 30 and page.input_value("#qedit-text").strip() != "",
              f"{label}: example {key} fills the box and returns rows in under 30 ms ({out[:50]!r})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8942)
    args = ap.parse_args()
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    in_use = probe.connect_ex(("127.0.0.1", args.port)) == 0
    probe.close()
    if in_use:
        sys.exit(f"Port {args.port} is in use. Pass --port with a free one.")
    server = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", os.path.join(ROOT, "web"), str(args.port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{args.port}/"
    failures = []

    def check(ok, text):
        print(("ok    " if ok else "FAIL  ") + text, flush=True)
        if not ok:
            failures.append(text)

    def recovers(page, label):
        sec, out = edit(page, "RETURN 1 AS one")
        check(out.startswith("1 row"), f"{label}: then RETURN 1 in Edit answers in a fresh worker ({sec} s: {out[:60]!r})")
        page.locator("#proof-rerun").click()
        page.wait_for_function("!/Rerunning|^$/.test(document.querySelector('#proof-run').textContent)", timeout=15000)
        run = flat(page.locator("#proof-run").inner_text())
        check("77 rows" in run, f"{label}: then Rerun on the page returns 77 rows ({run[:70]!r})")

    try:
        with sync_playwright() as p:
            browser = launch(p)
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, service_workers="block")
            page = ctx.new_page()
            page.set_default_timeout(15000)
            errors, urls = [], []
            page.on("pageerror", lambda e: errors.append(str(e)[:200]))
            page.on("request", lambda r: urls.append(r.url))
            page.goto(base)
            page.wait_for_function("window.__firstCall && window.__firstCall.loadMs")
            check(not any(u.endswith("edit-worker.js") for u in urls), "cold load: edit-worker.js is not requested")
            n_graph = sum(u.endswith("graph.json") for u in urls)
            n_wasm = sum(u.endswith("relate_bg.wasm") for u in urls)
            open_edit(page)
            sec, out = edit(page, "RETURN 1 AS one")
            check(out.startswith("1 row"), f"first Edit run answers ({sec} s: {out[:60]!r})")
            check(any(u.endswith("edit-worker.js") for u in urls), "opening Edit loads edit-worker.js")
            check(sum(u.endswith("graph.json") for u in urls) == n_graph and sum(u.endswith("relate_bg.wasm") for u in urls) == n_wasm,
                  "the worker's engine is built with no second graph.json or wasm request")

            for label, q in F1:
                page.locator("#qedit-text").fill(q)
                t = time.time()
                page.locator("#qedit-run").click()
                time.sleep(1.5)
                t1 = time.time()
                page.evaluate("1 + 1")
                check(time.time() - t1 < 1, f"{label}: the page's thread answers while it runs ({time.time() - t1:.2f} s)")
                check(page.locator("#qedit-stop").is_visible() and page.locator("#qedit-run").is_disabled(), f"{label}: Stop shows and Run is off while it runs")
                page.wait_for_function(DONE, timeout=30000, polling=100)
                sec, out = round(time.time() - t, 1), flat(page.locator("#qedit-out").inner_text())
                check(out == STOP and sec <= 6, f"{label}: stop message within 6 s ({sec} s: {out[:80]!r})")
                check(not page.locator("#qedit-stop").is_visible() and not page.locator("#qedit-run").is_disabled(), f"{label}: Stop hides and Run is back after the stop")
                recovers(page, label)

            sec, out = edit(page, F1[2][1], "#qedit-plan")
            check(out == STOP and sec <= 6, f"Plan on an F1 query stops too ({sec} s: {out[:80]!r})")
            recovers(page, "Plan stop")

            page.locator("#qedit-text").fill(F1[0][1])
            t = time.time()
            page.locator("#qedit-run").click()
            time.sleep(1)
            page.locator("#qedit-stop").click()
            page.wait_for_function(DONE, timeout=5000, polling=100)
            out = flat(page.locator("#qedit-out").inner_text())
            check(re.fullmatch(r"Stopped after [0-9.]+ s\.", out) is not None and time.time() - t < 3, f"Stop ends a run before 5 s ({out!r})")
            recovers(page, "Stop button")

            sec, out = edit(page, "RETURN 1" + " + 1" * 20000 + " AS x")
            check(out.startswith("Relate gave up on that query (the engine trapped).") and sec < 2, f"an early trap ends the worker at once ({sec} s: {out[:70]!r})")
            recovers(page, "early trap")

            sec, out = edit(page, "MATCH (n RETURN n")
            check(out.startswith("Relate couldn't parse that: parse error:") and "EXPLAIN" not in out, f"syntax error wording ({out[:80]!r})")
            sec, out = edit(page, "MATCH (u:Utility {pwsid: 'NC0410020'}) RETURN u.name", "#qedit-plan")
            check(out.startswith("PROFILE edited") and page.locator("#qedit-out .op").count() > 0, f"Plan on a small read draws its tree ({out[:60]!r})")
            examples(page, "1440", check)
            check(not errors, f"no page errors {errors[:3]}")
            ctx.close()

            # A phone, 390x844: after "Skip to the full list" the open drawer has its height, and Plan, Edit and
            # the examples take real clicks (no force) with nothing covering them and no sideways scroll.
            ctx = browser.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
            page = ctx.new_page()
            page.set_default_timeout(15000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)[:200]))
            page.goto(base)
            page.get_by_role("button", name="Skip to the full list").click()
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=60000)
            page.click('#caption [data-q="river"]')
            page.wait_for_function("document.getElementById('cypher').open")
            h = page.evaluate("document.getElementById('cypher').getBoundingClientRect().height")
            check(h > 200, f"390: the open drawer has its height ({h:.0f} px)")
            page.click('.qview [data-view="plan"]', timeout=5000)
            page.wait_for_function("/^PROFILE /.test(document.querySelector('#qplan .phead')?.textContent || '')", timeout=15000)
            check(True, "390: Plan takes a real click and draws its tree")
            page.click('.qview [data-view="edit"]', timeout=5000)
            check(page.locator("#qedit").is_visible(), "390: Edit takes a real click and opens")
            page.locator("#qedit-params").fill("")
            examples(page, "390", check)
            fit = page.evaluate("""() => ({ doc: document.documentElement.scrollWidth,
              right: Math.max(...[...document.querySelectorAll('[data-example], #qedit-run, #qedit-plan')].map((b) => b.getBoundingClientRect().right)) })""")
            check(fit["doc"] <= 390 and fit["right"] <= 390, f"390: no sideways scroll, examples and buttons inside the screen ({fit})")
            check(not errors, f"390: no page errors {errors[:3]}")
            ctx.close()

            # Offline: one online visit installs the service worker, then the network goes off.
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            page.set_default_timeout(20000)
            page.goto(base)
            page.wait_for_function("window.__firstCall && window.__firstCall.loadMs")
            page.wait_for_function("caches.open('first-call').then((c) => c.keys()).then((k) => k.some((r) => r.url.endsWith('edit-worker.js')))", timeout=30000)
            ctx.set_offline(True)
            page.reload()
            page.wait_for_function("window.__firstCall && window.__firstCall.loadMs")
            open_edit(page)
            sec, out = edit(page, "RETURN 1 AS one")
            check(out.startswith("1 row"), f"offline: Edit RETURN 1 answers ({sec} s: {out[:60]!r})")
            ctx.close()
            browser.close()
    finally:
        server.terminate()
        server.wait()

    print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'all edit checks passed'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
