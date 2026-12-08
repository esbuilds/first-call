"""The race page in Chrome (tools/race/): both builds load, Run fills all eight cells, every answer is the one asserted.

    /usr/bin/python3 tools/check_race.py --engine ~/code/relate-builds/main-699e435-pkg [--port 9042] [--shots DIR]
    /usr/bin/python3 tools/check_race.py --web [--port 9042] [--shots DIR]

--web checks option (a) instead, web/upstream.html (tools/race/to_web.py): left lane npm 1.5.0, right lane the page's
own engine, labelled "relate-wasm <version>, the npm release".

At 1440x900 and 390x844: the page loads both lanes cold, Run, then the left lane (the vendored 1.5.0) must read
Can't / Stopped at 5 s / Stopped at 5 s / Refused and the right lane must answer each case with its `want`
(tools/race/cases.js), each in under 1 s, no page errors, done in under 15 s. Not a gate: it needs a build
outside the repo. Without --engine it says so and exits 0.
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "race"))
import serve  # noqa: E402

LABEL = "Relate main 699e435, built from source, not released"
LEFT = {"tx": ("Can't", "This build has no begin() or rollback()."), "pred": ("Stopped at 5 s", "No answer"),
        "exists": ("Stopped at 5 s", "No answer"), "depth": ("Refused", "Limit of 500 hops, with no way to raise it in the browser")}
RIGHT = {"tx": "77 systems, 61 with the record deleted, 77 after rollback", "pred": "11 intakes downstream",
         "exists": "11 intakes downstream", "depth": "501 hops"}


def check(page, url, shots, w):
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(url)
    page.wait_for_function("document.body.dataset.state === 'ready'", timeout=90000)
    page.evaluate("document.fonts.ready")
    if shots:
        page.screenshot(path=os.path.join(shots, f"race-before-{w}.png"), full_page=True)
    page.click("#run")
    page.wait_for_function("document.body.dataset.state === 'done'", timeout=30000)
    race = page.evaluate("window.__race")
    if shots:
        page.screenshot(path=os.path.join(shots, f"race-after-{w}.png"), full_page=True)
    bad = list(errs)
    if race["lanes"]["a"]["version"] != "1.5.0":
        bad.append(f"left lane is {race['lanes']['a']['version']}, not 1.5.0")
    for cid, (big, small) in LEFT.items():
        got = (page.inner_text(f"#{cid}-a .t"), page.inner_text(f"#{cid}-a .o"))
        if got != (big, small):
            bad.append(f"{cid} left: {got}, want {(big, small)}")
    for cid, want in RIGHT.items():
        c = race["cells"][f"{cid}-b"]
        if page.inner_text(f"#{cid}-b .o") != want or c.get("text") != want or not c.get("same"):
            bad.append(f"{cid} right: {c}, want {want!r}")
        elif c["ms"] >= 1000:
            bad.append(f"{cid} right: {c['ms']} ms")
    if race["totalMs"] >= 15000:
        bad.append(f"run took {race['totalMs']} ms")
    return race, bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--engine", default=os.environ.get("RACE_ENGINE"))
    ap.add_argument("--label", default=LABEL)
    ap.add_argument("--port", type=int, default=9042)
    ap.add_argument("--shots", help="write race-before-<w>.png and race-after-<w>.png here")
    ap.add_argument("--web", action="store_true", help="check web/upstream.html, both lanes from npm")
    args = ap.parse_args()
    path = "/tools/race/"
    if args.web:
        mine = os.path.join(os.path.dirname(HERE), "web", "vendor", "relate-wasm")
        with open(os.path.join(mine, "package.json")) as f:
            args.engine, args.label, path = mine, f"relate-wasm {json.load(f)['version']}, the npm release", "/web/upstream.html"
    if not args.engine:
        print("check_race: no --engine (or RACE_ENGINE): skipped")
        return 0
    from playwright.sync_api import sync_playwright
    srv = serve.start(args.port, os.path.expanduser(args.engine), args.label)
    failed = []
    try:
        time.sleep(0.8)
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            for w, h in ((1440, 900), (390, 844)):
                page = b.new_context(viewport={"width": w, "height": h}).new_page()
                race, bad = check(page, f"http://127.0.0.1:{args.port}{path}", args.shots, w)
                if race["lanes"]["b"]["label"] != args.label:
                    bad.append(f"right lane label {race['lanes']['b']['label']!r}")
                print(f"{w}: done in {race['totalMs']} ms; " + json.dumps({k: v.get("ms", v.get("shown")) for k, v in race["cells"].items()}))
                failed += [f"{w}: {x}" for x in bad]
                page.context.close()
            b.close()
    finally:
        srv.terminate()
        srv.wait()
    print("\n".join(failed) if failed else "check_race: ok")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
