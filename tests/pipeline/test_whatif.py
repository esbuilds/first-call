"""The what-if in a real Relate transaction: write, read inside it, roll back (run `make store` first)."""
from __future__ import annotations
import hashlib

from pipeline.build_store import STORE
from pipeline.whatif import what_if_closed

SANFORD = "NC0353010"
SANFORD_STRANDED = {"NC0319025", "NC0353015", "NC0353101", "NC4019010"}


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_sanford_what_if_reads_its_own_write_then_rolls_back(tmp_path):
    shipped = _sha(STORE)
    r = what_if_closed(SANFORD, workdir=tmp_path)
    assert r["closed_intakes"] == ["NC0353010-S01"]
    assert {b["pwsid"] for b in r["stranded"]} == SANFORD_STRANDED
    assert sum(b["people"] or 0 for b in r["stranded"]) == 9026
    assert r["closed_after_rollback"] == [False]  # the write is gone once the transaction rolls back
    assert r["stranded_after_rollback"] == 0
    assert _sha(STORE) == shipped  # the shipped store is never opened for writing


def test_a_utility_with_no_intake_closes_nothing(tmp_path):
    r = what_if_closed("NC0410020", workdir=tmp_path)  # Oak Island buys its water and has no intake
    assert r["closed_intakes"] == []
    assert r["stranded"] == []
