"""Second Opinion (wave 7 A): the EPA and USGS check under the call list.

    /usr/bin/python3 tools/check_second.py [--port 8961] [--shots DIR] [--live]

Serves web/ itself and stops that server by PID. Every number it asserts comes from web/data/second-opinion.json,
which tools/second_opinion.mjs --record wrote from a run. What it checks:
- 1440 px, Asheboro: after the list is done, no request has gone to EPA or USGS and neither second.js nor
  second-opinion.json has loaded; #second is one button.
- EPA and USGS unreachable (every request to them aborted), press: the counter reads "<matched> of <hops> hops
  match EPA and USGS records, checked <time>." and says all <sellers> EPA answers and the USGS answer came from
  responses recorded <date>, not live; every row on the list is marked as matching; no differences listed.
- "Try a sale that isn't on record": the made-up sale named in the file, between two community water systems,
  answered "Test the check: does <buyer> buy water from <seller>? The graph has no such sale. EPA's record: no such
  sale either", labelled recorded.
- Network off after one visit, reload, press: the same counter and the same recorded label.
- One seller answering HTTP 500 twice (the rest from data/raw/second/): it is asked again after 2 s, the counter says
  1 of <sellers> answers came from the recording, and a line names that seller and what the recording says.
- Print: once pressed, the counter line prints under the list and nothing else of the section does.
- Asheboro with the sale record most rows rest on struck (?cut=), and the tour's storm box: the counter matches the
  run in the file's expect.views, agency answers served from data/raw/second/ only; in storm mode the counter says
  how many river hops from the other starts it leaves out. Undo hides the struck list's answer.
- 360 px: the section is one button before the press, and nothing is wider than the screen after it.
- Cold load at 20 Mbps, Source check opened at once: while #sales-mode is disabled (the graph still loading behind the
  saved answer) the tab's .boot-wait line shows; once it is enabled the line is gone and #second is there. Skipped, with a
  note, when index.html has no #lens-second .boot-wait line.
- --live: EPA live (18 calls, 8 in flight), NLDI answered from data/raw/second/ so the check spends none of the
  NLDI allowance: the counter has no "recorded" in it.
"""
import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from check_layout import launch  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
import ui_reveal  # noqa: F401  (opens the tab or menu that holds a control before pressing it)

DONE = "document.body.dataset.stage === 'done' && /call_list_one/.test(document.getElementById('proof-run').textContent)"
BOOT = """() => ({ disabled: document.getElementById('sales-mode').disabled,
  shown: (() => { const e = document.querySelector('#lens-second .boot-wait'); return !!e && e.getBoundingClientRect().height > 0; })(),
  button: !document.getElementById('second').hidden })"""
AGENCY = re.compile(r"https://(data\.epa\.gov|api\.water\.usgs\.gov)/")
FINISHED = "() => /hops match EPA and USGS records/.test(document.getElementById('second-line')?.textContent ?? '')"
STATE = """() => ({ line: document.getElementById('second-line').textContent,
  diffs: document.querySelectorAll('#second-diffs li').length,
  match: document.querySelectorAll('#sheet li[data-checked="match"]').length,
  differs: document.querySelectorAll('#sheet li[data-checked="differs"]').length,
  rows: window.__firstCall.view.systems, second: window.__firstCall.second })"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8961)
    ap.add_argument("--shots", help="write second-1440.png and second-390.png here")
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()

    rec = json.load(open(os.path.join(ROOT, "web/data/second-opinion.json")))
    x = rec["expect"]
    d = date.fromisoformat(rec["recorded"])
    day = f"{d:%b} {d.day}, {d.year}"
    counter = re.compile(rf"^{x['matched']} of {x['hops']} hops match EPA and USGS records, checked \d{{1,2}}:\d\d [AP]M\.")
    recorded = f"{x['sellers']} of {x['sellers']} EPA answers and the USGS answer from responses recorded {day}, not live."
    nldi_file = os.path.join(ROOT, "data/raw/second", f"nldi_dd_{rec['nldi']['comid']}_{rec['nldi']['km']}km.json")

    probe = socket.socket()
    in_use = probe.connect_ex(("127.0.0.1", args.port)) == 0
    probe.close()
    if in_use:
        sys.exit(f"Port {args.port} is in use. Pass --port with a free one.")
    server = subprocess.Popen([sys.executable, "-m", "http.server", "-b", "127.0.0.1", "-d", os.path.join(ROOT, "web"), str(args.port)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{args.port}/"
    fails = []

    def check(ok, text):
        print(("ok    " if ok else "FAIL  ") + text)
        if not ok:
            fails.append(text)

    def press(page):
        page.click("[data-second]")
        page.wait_for_function(FINISHED, timeout=60000)
        return page.evaluate(STATE)

    def made_up(page, label):
        page.click("[data-second-fake]")
        page.wait_for_function("() => /record/.test(document.getElementById('second-fake').textContent)", timeout=30000)
        said = page.evaluate("() => document.getElementById('second-fake').textContent")
        m = page.evaluate("() => window.__firstCall.second.madeUp")
        want = x["made_up"]
        check(m["buyer"] == want["buyer"] and m["seller"] == want["seller"] and m["onRecord"] is False,
              f"{label}: the made-up sale is {want['buyer']} from {want['seller']}, not on EPA's record ({m})")
        tail = f"(response recorded {day}, not live)." if label != "live" else "(checked "
        check(re.fullmatch(r"Test the check: does .+ buy water from .+\? The graph has no such sale\. EPA's record: no such sale either " + re.escape(tail) + r".*", said) is not None,
              f"{label}: made-up sale line: {said.strip()!r}")

    try:
        time.sleep(1)
        with sync_playwright() as p:
            browser = launch(p)
            # Routes miss requests a service worker answers, so the routed runs block it; the network-off run
            # below has its own context with the worker.
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, service_workers="block")
            page = ctx.new_page()
            seen = []
            page.on("request", lambda r: seen.append(r.url))
            page.goto(url)
            page.wait_for_function(DONE, timeout=60000)
            early = [u for u in seen if AGENCY.match(u) or u.endswith("/second.js") or "second-opinion.json" in u]
            check(not early, f"1440 px: nothing for the check loads before the press ({early[:3]})")
            box = page.evaluate("() => ({ hidden: document.getElementById('second').hidden, buttons: document.querySelectorAll('#second button').length, out: document.getElementById('second-out').hidden })")
            check(box == {"hidden": False, "buttons": 1, "out": True}, f"1440 px: #second is one button before the press ({box})")

            if args.live:
                page.route(re.compile(r"https://api\.water\.usgs\.gov/.*"), lambda r: r.fulfill(path=nldi_file, content_type="application/json"))
                s = press(page)
                check(bool(counter.match(s["line"])) and "recorded" not in s["line"], f"live: counter {s['line']!r}")
                check(s["match"] == s["rows"] and s["diffs"] == 0, f"live: {s['match']} of {s['rows']} rows marked matching, {s['diffs']} differences")
                made_up(page, "live")
                page.unroute(re.compile(r"https://api\.water\.usgs\.gov/.*"))
                page.reload()
                page.wait_for_function(DONE, timeout=60000)

            page.route(AGENCY, lambda r: r.abort())
            s = press(page)
            check(bool(counter.match(s["line"])), f"agencies unreachable: counter {s['line']!r}")
            check(s["line"].endswith(recorded), f"agencies unreachable: labelled recorded {day}")
            check(s["match"] == s["rows"] == 77 and s["differs"] == 0, f"agencies unreachable: {s['match']} of {s['rows']} rows marked matching")
            check(s["diffs"] == x["differs"] == 0, f"agencies unreachable: {s['diffs']} differences listed")
            check(s["second"]["river"] == x["river"] and s["second"]["sale"] == x["sale"] and s["second"]["sellers"] == x["sellers"],
                  f"agencies unreachable: {x['river']} river hops, {x['sale']} sale hops, {x['sellers']} sellers ({s['second']})")
            made_up(page, "agencies unreachable")

            # One seller's call fails twice (HTTP 500, as Envirofacts sometimes answers); the rest answer from the
            # responses cached in data/raw/second/, so this makes no request to either agency.
            page.unroute(AGENCY)
            down = sorted(rec["epa"])[0]
            asked = []

            def epa(route):
                s = re.search(r"SELLER_PWSID/(\w+)/", route.request.url).group(1)
                asked.append(s)
                if s == down:
                    return route.fulfill(status=500, body="")
                route.fulfill(path=os.path.join(ROOT, "data/raw/second", f"epa_{s}.json"), content_type="application/json")
            page.route(re.compile(r"https://data\.epa\.gov/.*"), epa)
            page.route(re.compile(r"https://api\.water\.usgs\.gov/.*"), lambda r: r.fulfill(path=nldi_file, content_type="application/json"))
            page.reload()
            page.wait_for_function(DONE, timeout=60000)
            s = press(page)
            one = f"1 of {x['sellers']} EPA answers from responses recorded {day}, not live."
            check(bool(counter.match(s["line"])) and s["line"].endswith(one), f"one seller down: counter {s['line']!r}")
            check(asked.count(down) == 2, f"one seller down: {down} asked twice, once more after 2 s ({asked.count(down)})")
            fell = s["second"]["fell"]
            m = re.fullmatch(rf"EPA didn't answer for .+; recorded {re.escape(day)} says (\d+) of (\d+) of its sales on this list match\.", fell[0]) if len(fell) == 1 else None
            check(bool(m) and m.group(1) == m.group(2), f"one seller down: {fell}")
            if args.shots:
                page.locator("#second").scroll_into_view_if_needed()
                page.screenshot(path=os.path.join(args.shots, "second-1440.png"))

            # Print: the counter line alone under the list.
            page.emulate_media(media="print")
            pr = page.evaluate("""() => Object.fromEntries(['second-line', 'second-note', 'second-fell', 'second-fake']
              .map((id) => [id, getComputedStyle(document.getElementById(id)).display !== 'none']).concat([['button', getComputedStyle(document.querySelector('[data-second]')).display !== 'none']]))""")
            check(pr == {"second-line": True, "second-note": False, "second-fell": False, "second-fake": False, "button": False},
                  f"print: the counter line prints, nothing else of the section ({pr})")
            page.emulate_media(media="screen")

            # The struck list and the storm box, every agency answer from data/raw/second/ (a miss is aborted and fails).
            page.unroute(re.compile(r"https://data\.epa\.gov/.*"))
            page.unroute(re.compile(r"https://api\.water\.usgs\.gov/.*"))
            misses = []

            def from_disk(route):
                u = route.request.url
                m = re.search(r"SELLER_PWSID/(\w+)/", u)
                n = re.search(r"comid/(\d+)/navigation/DD/flowlines\?distance=(\d+)", u)
                f = os.path.join(ROOT, "data/raw/second", f"epa_{m.group(1)}.json" if m else f"nldi_dd_{n.group(1)}_{n.group(2)}km.json")
                if os.path.exists(f):
                    return route.fulfill(path=f, content_type="application/json")
                misses.append(u)
                route.abort()
            page.route(AGENCY, from_disk)

            v = x["views"]["cut"]
            page.goto(url + "?start=" + rec["start"] + "&cut=" + v["cut"].replace(">", "%3E"))
            page.wait_for_function("document.body.dataset.stage === 'done' && !document.getElementById('strike-line').hidden", timeout=60000)
            s = press(page)
            check(s["line"].startswith(f"{v['matched']} of {v['hops']} hops match EPA and USGS records, checked ") and s["match"] == v["rows"] and not s["differs"],
                  f"struck {v['cut']}: {v['matched']} of {v['hops']} hops, {v['rows']} rows marked ({s['line']!r}, {s['match']} marked)")
            page.click("[data-undo-cut]")
            gone = page.evaluate("() => document.getElementById('second-out').hidden && !document.querySelector('#sheet [data-checked]')")
            check(gone, "struck: Undo hides the answer, which belonged to the struck list")

            v = x["views"]["storm"]
            page.goto(url + "?start=box:" + v["box"])
            page.wait_for_function("document.body.dataset.stage === 'done'", timeout=90000)
            s = press(page)
            others = f" {v['skipped']} river hops that only rows from the other {v['sources'] - 1} starts use are not in this count."
            check(s["line"].startswith(f"{v['matched']} of {v['hops']} hops match EPA and USGS records, checked ") and s["line"].endswith(others)
                  and s["second"]["source"] == v["source"] and not s["differs"], f"storm, {v['starts']} starts: {s['line']!r}")
            check(not misses, f"struck and storm: every agency answer came from data/raw/second/ ({misses[:2]})")
            if args.shots:
                page.locator("#second").scroll_into_view_if_needed()
                page.screenshot(path=os.path.join(args.shots, "second-storm-1440.png"))

            ctx.close()

            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            page = ctx.new_page()
            page.goto(url)
            page.wait_for_function(DONE, timeout=60000)
            page.evaluate("() => navigator.serviceWorker.ready")
            ctx.set_offline(True)
            page.reload()
            page.wait_for_function(DONE, timeout=60000)
            s = press(page)
            check(bool(counter.match(s["line"])) and s["line"].endswith(recorded), f"network off: {s['line']!r}")
            ctx.close()

            for w in (360, 390):
                ctx = browser.new_context(viewport={"width": w, "height": 800}, is_mobile=True, has_touch=True, service_workers="block")
                page = ctx.new_page()
                page.route(AGENCY, lambda r: r.abort())
                page.goto(url)
                page.wait_for_function(DONE, timeout=60000)
                box = page.evaluate("() => { const b = document.getElementById('second').getBoundingClientRect(); return { h: Math.round(b.height), buttons: document.querySelectorAll('#second button').length }; }")
                check(box["buttons"] == 1 and box["h"] <= 60, f"{w} px: #second is one button before the press ({box})")
                press(page)
                page.click("[data-second-fake]")
                page.wait_for_function("() => /record/.test(document.getElementById('second-fake').textContent)", timeout=30000)
                wide = page.evaluate("() => document.documentElement.scrollWidth")
                check(wide <= w, f"{w} px: nothing wider than the screen after the press ({wide})")
                if args.shots and w == 390:
                    page.locator("#second").scroll_into_view_if_needed()
                    page.screenshot(path=os.path.join(args.shots, "second-390.png"))
                ctx.close()
            # W7 step 6: a saved answer paints first and the graph keeps loading behind it (about 4 MB gzipped cold).
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, service_workers="block")
            page = ctx.new_page()
            cdp = ctx.new_cdp_session(page)
            cdp.send("Network.enable")
            cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 40, "downloadThroughput": 20 * 125000, "uploadThroughput": 20 * 125000})
            page.goto(url, wait_until="domcontentloaded")
            if page.locator("#lens-second .boot-wait").count() == 0:
                print("skip  loading: index.html has no #lens-second .boot-wait line yet")
            else:
                page.evaluate("() => document.querySelector('[data-lens=\"second\"]').click()")
                early = page.evaluate(BOOT)
                if not early["disabled"]:
                    print(f"skip  loading: the graph was in before the first look ({early})")
                else:
                    check(early["shown"] and not early["button"], f"loading: Source check says the graph is loading while #sales-mode is disabled ({early})")
                page.wait_for_function(DONE, timeout=120000)
                late = page.evaluate(BOOT)
                check(not late["disabled"] and not late["shown"] and late["button"], f"loading: once the graph is in, the line is gone and #second is there ({late})")
            ctx.close()
            browser.close()
    finally:
        server.terminate()
        server.wait()
    print(f"{'FAIL' if fails else 'ok'}: check_second, {len(fails)} failed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
