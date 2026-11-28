"""One fresh browser per run, around the unchanged recorder:  python3 eval/open/each.py [--port 8928]

Starts `tools/record_open.py --full --resume`, stops it as soon as it writes one new row, and starts it
again, so every run gets its own Chrome and WebLLM engine (as the pilot did). A reply that hangs (no
new row in 15 minutes) is killed and logged to eval/open/results/killed.jsonl with the run it was in;
the recorder's --resume then runs that run fresh. A run killed twice stops this script.
Added after the first live rows: in one long session, the grammar matcher aborted on the 4th run and
the 5th hung with a renderer at 100% CPU for over 30 minutes.
"""
import importlib.util
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
spec = importlib.util.spec_from_file_location("record_open", ROOT / "tools" / "record_open.py")
ro = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ro)
ROWS = ro.RESULTS / "rows.jsonl"
KILLED = ro.RESULTS / "killed.jsonl"
HANG_S = 900


def next_key():
    """The run the recorder will start next, by its own rule (plan order; done or two tries is skipped)."""
    rows = ro.load_rows(ROWS)
    tries = {}
    for r in rows:
        tries[(r["event"], r["arm"], r["run"])] = tries.get((r["event"], r["arm"], r["run"]), 0) + 1
    done = {(r["event"], r["arm"], r["run"]) for r in rows if r["status"] != "error"}
    cfg = json.loads((ROOT / "eval" / "questions.json").read_text())
    for n, e, a in ro.plan(cfg):
        k = (e["id"], a, n)
        if k not in done and tries.get(k, 0) < 2:
            return k
    return None


def stop(p):
    p.terminate()
    try:
        p.wait(20)
    except subprocess.TimeoutExpired:
        p.kill()
    # ponytail: the profile path and the bridge flag are unique to this recorder, so these match only its children
    subprocess.run(["pkill", "-f", str(ro.CACHE / "chrome-profile")])
    subprocess.run(["pkill", "-f", "record_open.py --bridge"])
    time.sleep(3)


def main():
    port = sys.argv[sys.argv.index("--port") + 1] if "--port" in sys.argv else "8927"
    kills = {}
    while True:
        key = next_key()
        if key is None:
            print("all runs recorded", flush=True)
            return 0
        n0 = len(ro.load_rows(ROWS))
        t0 = time.monotonic()
        started = datetime.now(timezone.utc).isoformat(timespec="seconds")
        p = subprocess.Popen([sys.executable, str(ROOT / "tools" / "record_open.py"), "--full", "--resume", "--port", port], cwd=ROOT)
        while len(ro.load_rows(ROWS)) == n0 and p.poll() is None and time.monotonic() - t0 < HANG_S:
            time.sleep(5)
        grew = len(ro.load_rows(ROWS)) > n0
        stop(p)
        if not grew:
            kills[key] = kills.get(key, 0) + 1
            with KILLED.open("a") as f:
                f.write(json.dumps({"event": key[0], "arm": key[1], "run": key[2], "started_at": started,
                                    "killed_after_s": round(time.monotonic() - t0), "exit": p.returncode,
                                    "why": "no new row" + (f" in {HANG_S} s" if time.monotonic() - t0 >= HANG_S else ", recorder exited")}) + "\n")
            print(f"killed {key} after {round(time.monotonic() - t0)} s with no row", flush=True)
            if kills[key] >= 2:
                print(f"{key} killed twice; stopping", flush=True)
                return 1


if __name__ == "__main__":
    sys.exit(main())
