"""tools/gifs.py's dry run: the five Devpost gallery GIFs and the on-screen text each asserts, no browser, no ffmpeg."""
from __future__ import annotations
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_gifs_dry_run_lists_the_five_gifs_and_their_numbers():
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "gifs.py"), "--dry-run"],
                         capture_output=True, text=True, check=True, timeout=60)
    gifs = json.loads(out.stdout)
    assert [g["gif"] for g in gifs] == ["gif-1-river.gif", "gif-2-strike.gif", "gif-3-ranthis.gif", "gif-4-fixes.gif",
                                          "gif-5-handoff.gif"]
    said = {g["gif"]: " ".join(a["text"] for a in g["asserts"]) for g in gifs}
    assert "77 water systems · 1,322,885 people served" in said["gif-1-river.gif"]
    assert "77 to 61 systems" in said["gif-2-strike.gif"] and "16 systems leave the list" in said["gif-2-strike.gif"]
    assert "Same 77 rows, each at the same depth, as the walk's 157 statements." in said["gif-3-ranthis.gif"]
    for text in ["Relate main 699e435, built from source, not released", "Stopped at 5 s", "Refused",
                 "77 systems, 61 with the record deleted, 77 after rollback", "11 intakes downstream", "501 hops"]:
        assert text in said["gif-4-fixes.gif"], text
    for text in ["nothing is sent or dialed", "54 of 61 systems have not acknowledged.",
                 "15 systems on this list that buy water from it have not."]:
        assert text in said["gif-5-handoff.gif"], text  # gallery slot 03


def test_gif_4_is_skipped_without_a_second_build():
    env = {k: v for k, v in os.environ.items() if k != "RACE_ENGINE"}
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "gifs.py"), "--only", "g4"],
                         capture_output=True, text=True, check=True, timeout=60, env=env)
    assert out.stdout.strip() == "g4-fixes: skipped, no --race-engine (or RACE_ENGINE)"


def test_gifs_frame_and_size_rules():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import film
    import gifs
    assert gifs.GW * 2 == gifs.GH * 3  # 3:2, Devpost's recommended gallery shape
    assert gifs.LIMIT <= 5_000_000  # Devpost's 5 MB cap, read as decimal
    assert all(8 <= fps <= 15 and w * 2 % 3 == 0 for fps, w, _ in gifs.LADDER)  # whole 3:2 heights at every rung; 8 fps is the last resort for the river GIF on the busier page
    assert film.AR == 16 / 9 and (film.OW, film.OH) == (1920, 1080)  # gifs.py sets its shape at run time, film keeps its own
