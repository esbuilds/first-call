"""What if a utility's intake closed: the page's what-if, inside a real Relate transaction.

The page's in-tab database (relate-wasm) has no transactions (`BEGIN` is a parse error and the
JS API has no commit or rollback), so the page sets a flag and offers Undo. The Python package
is DB-API 2.0, so here the same two templates run inside one transaction that is rolled back:
`set_intake_closed` writes, `stranded_buyers` reads that uncommitted write, then `rollback()`
discards it, and a last read proves it is gone.

It runs on a temporary copy of the committed store; the shipped store is never opened for
writing. Wording: buyers with no other permanent seller in SDWIS, never "no water".

Usage: python -m pipeline.whatif NC0353010
"""
from __future__ import annotations
import shutil
import sys
import tempfile
from pathlib import Path

import relate

from pipeline.build_store import STORE
from pipeline.queries import _fetch

CLOSED_NOW = """MATCH (:Utility {pwsid: $pwsid})-[:OPERATES]->(i:Intake)
RETURN coalesce(i.closed, false) AS closed ORDER BY i.id"""


def what_if_closed(pwsid: str, store: Path = STORE, workdir: "Path | None" = None) -> dict:
    with tempfile.TemporaryDirectory(dir=workdir) as d:
        copy = Path(d) / "whatif.rl"
        shutil.copy(store, copy)
        con = relate.connect(str(copy))
        try:
            con.autocommit = False
            closed = _fetch(con, "set_intake_closed", {"pwsid": pwsid, "closed": True})
            stranded = _fetch(con, "stranded_buyers", {"closed": [], "use_flags": True})
            con.rollback()
            after = [r["closed"] for r in con.execute(CLOSED_NOW, {"pwsid": pwsid}).fetchall()]
            left = _fetch(con, "stranded_buyers", {"closed": [], "use_flags": True})
        finally:
            con.close()
    return {
        "closed_intakes": [r["intake"] for r in closed],
        "stranded": stranded,
        "closed_after_rollback": after,
        "stranded_after_rollback": len(left),
    }


if __name__ == "__main__":
    pwsid = sys.argv[1] if len(sys.argv) > 1 else "NC0353010"
    r = what_if_closed(pwsid)
    print(f"Inside one transaction: closed {', '.join(r['closed_intakes']) or 'no intake'} of {pwsid}.")
    for b in r["stranded"]:
        print(f"  {b['pwsid']}  {b['name']}  people {b['people'] if b['people'] is not None else 'not reported'}  depth {b['depth']}")
    print(f"{len(r['stranded'])} buyers with no other permanent seller in SDWIS, "
          f"{sum(b['people'] or 0 for b in r['stranded']):,} people served.")
    print(f"Rolled back: closed flags now {r['closed_after_rollback']}, stranded {r['stranded_after_rollback']}. "
          "The committed store was never opened for writing.")
