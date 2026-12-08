"""Asheboro's call list at sales depth 0 to 5, for the README table under "Reading the numbers honestly".

    .venv/bin/python tools/sales_depth.py

Runs call_list_one against store/first-call.rl with $max_sales 0 to 5. The statement bounds the sales
chain at {0,3}, so a cap of 4 or 5 would be a no-op; this runs a copy with only that bound raised to
{0,5} (pipeline/queries.py is untouched). tests/pipeline/test_sales_depth.py pins every row and checks
that the README carries this script's table.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASHEBORO = "NC0026123001"
BOUND3, BOUND5 = "]-{0,3}(b:Utility)", "]-{0,5}(b:Utility)"  # the sales chain's bound, after its inline predicate


def deep_statement():
    from pipeline.queries import QUERIES
    s = QUERIES["call_list_one"]
    assert s.count(BOUND3) == 1, "call_list_one's sales bound moved; update BOUND3"
    return s.replace(BOUND3, BOUND5)


def rows(con):
    """[(depth, systems, people served)] for depth 0 to 5."""
    s = deep_statement()
    out = []
    for depth in range(6):
        r = [dict(x) for x in con.execute(s, {"start_id": ASHEBORO, "include_emergency": False,
                                               "max_sales": depth}).fetchall()]
        out.append((depth, len(r), sum(x["people"] or 0 for x in r)))
    return out


def table(rs):
    name = {0: "0 (river only)", 3: "3 (the default)"}
    return "\n".join(["| Sales depth | Systems | People served |", "|---|---|---|"]
                     + [f"| {name.get(d, d)} | {n} | {p:,} |" for d, n, p in rs])


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    import relate
    from pipeline.build_store import STORE
    con = relate.connect(str(STORE), read_only=True)
    print(table(rows(con)))
    con.close()
