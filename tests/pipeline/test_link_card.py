"""The link card (tools/link_card.py) against #saved-answer: size, the sentence it carries, and the og tags.

The card's sentence is written into the PNG as a tEXt "Comment" by the same run that draws it, so a store
whose counts move fails here until the card is redrawn.
"""
from __future__ import annotations
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import link_card  # noqa: E402


def test_card_is_1200_by_630_and_says_what_the_saved_answer_says():
    saved = link_card.saved_answer()
    assert link_card.numbers(saved) == (10, 77)
    w, h, text = link_card.read_png(ROOT / "docs" / "img" / "link-card.png")
    assert (w, h) == (1200, 630)
    assert text["Comment"] == link_card.card_text(saved) == "77 water systems downstream, 1,322,885 people served. The notice named 10."


def test_pages_serves_the_same_image_the_tags_point_at():
    assert (ROOT / "web" / "link-card.png").read_bytes() == (ROOT / "docs" / "img" / "link-card.png").read_bytes()
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    meta = dict(re.findall(r'<meta (?:property|name)="((?:og|twitter):[^"]+)" content="([^"]*)">', html))
    assert meta["og:image"] == link_card.URL == "https://esbuilds.github.io/first-call/link-card.png"
    assert (meta["og:image:width"], meta["og:image:height"]) == ("1200", "630")
    assert meta["og:image:alt"] == link_card.card_text(link_card.saved_answer())
    assert meta["twitter:card"] == "summary_large_image"
    assert meta["og:url"] == "https://esbuilds.github.io/first-call/"
