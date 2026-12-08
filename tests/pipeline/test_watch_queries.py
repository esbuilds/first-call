"""watch_starts (wave 5 D, P1) is a new key only: the 25 statements main had at 4a01849 stay byte-identical,
and both shipped copies of the contract are QUERIES as build_store writes it. The watch's own proof, against
call_list_one_seg for every utility, is tests/web/watch.test.mjs (it needs web/snap.js)."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

from pipeline.queries import QUERIES, shipped_before

ROOT = Path(__file__).resolve().parents[2]
KEYS_AT_4A01849 = (
    "call_list_river", "call_list_river_seg", "intake_start", "call_list_buyers", "call_list_one", "call_list_one_seg",
    "call_list_many", "rests_on", "call_list_cut", "call_list_cut_seg", "clock_at", "clock_at_seg", "radius_contrast",
    "reach_check_row", "upstream_of", "upstream_count", "sweep_all", "call_zones", "set_intake_closed",
    "stranded_buyers", "utility_by_pwsid", "utility_phones", "outfall_picker", "seg_names", "find_start")
# sha256 of json.dumps({key: statement}, sort_keys=True) over those keys, taken from 4a01849's agent/queries.json.
DIGEST_AT_4A01849 = "aa4c816c049a15dbe90978382f480e6096030c4b0578c2607922b7100632cb39"


def test_existing_statements_are_byte_identical():
    # call_list_one(_seg) changed on 2026-12-08 by two edits (pipeline/queries.py, _ONE_FAST); undone, they are 4a01849's
    old = {k: shipped_before(QUERIES[k]) for k in KEYS_AT_4A01849}
    assert hashlib.sha256(json.dumps(old, sort_keys=True).encode()).hexdigest() == DIGEST_AT_4A01849


def test_shipped_queries_json_is_queries():
    text = json.dumps(QUERIES, indent=2) + "\n"
    for path in ("agent/queries.json", "web/data/queries.json"):
        assert (ROOT / path).read_text() == text, path


def test_watch_starts_shares_upstream_of_chain_rules():
    head = QUERIES["upstream_of"].split("MATCH (o:Outfall)", 1)[0]
    assert QUERIES["watch_starts"].startswith(head)
    assert "$include_emergency" in QUERIES["watch_starts"]
