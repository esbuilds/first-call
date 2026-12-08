"""make film's dry run: the beats and the on-screen text each asserts, with no browser and no ffmpeg."""
from __future__ import annotations
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_film_dry_run_lists_the_beats_and_their_numbers():
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "film.py"), "--dry-run"],
                         capture_output=True, text=True, check=True).stdout
    beats = json.loads(out)
    assert [b["beat"] for b in beats] == ["1-notice", "2-story", "3-statement", "4-sheet", "5-strike",
                                          "6-trace", "7-raleigh", "8-board", "9-end"]
    assert sum(b["secs"] for b in beats) == 115  # 1:55, docs/video-checklist.md
    said = " | ".join(a["text"] for b in beats for a in b["asserts"])
    for text in ["77 water systems · 1,322,885 people served", "The circle holds 2 of the 10", "The other 67 are reached through water sales.",
                 "17 operators · 77 rows", "77 to 61 systems", "16 systems leave the list", "609 to 2 permitted outfalls",
                 "9 river samples so far", "No path.", "57 of 57", "3 of 57"]:
        assert text in said, text
    sheet = {a["in"]: a["text"] for a in beats[3]["asserts"]}
    assert sheet == {"printed rows (one per PWSID)": "77", "printed rows with a phone number": "77", "US letter pages": "2"}
    # every number in a lower-third is one its beat asserts
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import film
    assert all(film.lower_numbers_ok(b) for b in film.BEATS)
    assert film.readme_board() == (25, 57, 57, 3, 57)


def test_race_beat_replaces_beat_7_only_behind_its_flag():
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "film.py"), "--race-engine", "/nowhere", "--dry-run"],
                         capture_output=True, text=True, check=True).stdout
    beats = json.loads(out)
    assert [b["beat"] for b in beats][5:8] == ["6-trace", "7-fixes", "8-board"]
    race = beats[6]
    assert race["secs"] == 9 and race["lower"] is None
    said = [a["text"] for a in race["asserts"]]
    assert "Relate main 699e435, built from source, not released" in said and said.count("Stopped at 5 s") == 2
    assert not any("4 of 4" in t or "\u2014" in t for t in said)

def test_thumbnail_is_3_by_2_and_draws_the_saved_answer():
    """docs/img/devpost/thumbnail.png (tools/logo.py) carries what it draws as a tEXt Comment."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import link_card
    import logo
    saved = link_card.saved_answer()
    assert link_card.numbers(saved) == (10, 77)
    w, h, chunks = link_card.read_png(os.path.join(ROOT, "docs", "img", "devpost", "thumbnail.png"))
    assert (w, h) == (1200, 800)
    assert chunks["Comment"] == logo.card_text(saved) == "First Call. 10 named in the notice, 77 on the call list, 1,322,885 people served."


def test_thumbnail_text_reads_at_the_gallery_width():
    """Shown 268 x 179 in Devpost's gallery, the card's smallest text is still 13 px or more. logo.py measures every
    text box in its render (font size times 268/1200) and writes the smallest into the PNG."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import link_card
    import logo
    _, _, chunks = link_card.read_png(os.path.join(ROOT, "docs", "img", "devpost", "thumbnail.png"))
    assert logo.CARD_SHOWN == 268 and logo.CARD_MIN_PX == 13
    assert float(chunks["SmallestTextAt268"]) >= 13, chunks["SmallestTextAt268"]


def test_upstream_counts_match_the_video_line():
    """The video's "three of our four reports to Relate led to fixes merged upstream" (SCRIPT.md r08)."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import film
    assert film.upstream_counts() == (4, 3)
