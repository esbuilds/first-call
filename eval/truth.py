"""Ground truth for the eval, computed from the committed store and committed before any model runs.

Nothing here is a typed constant: the lists come from pipeline.queries.call_list on
store/first-call.rl, permanent links only. `python -m eval.truth` writes them to eval/truth.json;
that file is committed before a live run, and the harness refuses to run when the store no longer
gives the same truth (harness.check_prereg). tests/eval pins the Asheboro and Chemours counts so a
store rebuild that moves them fails loudly.

`notice` is an outside measure, not ours: the PWSIDs a state notice about the event's outfall
names (the store's Notice -[:NAMED]-> Utility rows; for Asheboro, the July 22, 2026 DEQ release's
ten). It is empty for an event no notice covers.
"""
import json
from pathlib import Path
from typing import TypedDict

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS = Path(__file__).resolve().parent / "questions.json"
TRUTH_JSON = Path(__file__).resolve().parent / "truth.json"
NOTICE = ("MATCH (n:Notice)-[:ABOUT]->(o:Outfall {id: $id}) MATCH (n)-[:NAMED]->(u:Utility) "
          "RETURN DISTINCT u.pwsid AS pwsid ORDER BY pwsid")


class Truth(TypedDict):
    pwsids: list[str]  # call-list order: river systems by river km, then buyers
    raleigh_reached: bool
    first_system: str | None
    notice: list[str]  # PWSIDs a state notice about this outfall names; [] when there is none


def config() -> dict:
    return json.loads(QUESTIONS.read_text())


def truth_from_call_list(call_list: dict, raleigh: str, notice: list[str] | None = None) -> Truth:
    pwsids = [r["pwsid"] for r in call_list["rows"]]
    return {"pwsids": pwsids, "raleigh_reached": raleigh in pwsids, "first_system": pwsids[0] if pwsids else None,
            "notice": list(notice or [])}


def _one(con, outfall: str, raleigh: str) -> Truth:
    from pipeline.queries import call_list

    notice = [r["pwsid"] for r in con.execute(NOTICE, {"id": outfall}).fetchall()]
    return truth_from_call_list(call_list(con, outfall), raleigh, notice)


def truth(outfall: str, store: Path | None = None) -> Truth:
    """The truth for an outfall id, read from the committed store (opened read-only)."""
    import relate

    from pipeline.build_store import STORE

    con = relate.connect(str(store or STORE), read_only=True)
    try:
        return _one(con, outfall, config()["raleigh_pwsid"])
    finally:
        con.close()


def all_truth(store: Path | None = None) -> dict[str, Truth]:
    """{event id: Truth} for every event in questions.json, on one connection."""
    import relate

    from pipeline.build_store import STORE

    cfg = config()
    con = relate.connect(str(store or STORE), read_only=True)
    try:
        return {e["id"]: _one(con, e["outfall"], cfg["raleigh_pwsid"]) for e in cfg["events"]}
    finally:
        con.close()


def dumps(t: dict) -> str:
    return json.dumps(t, indent=1) + "\n"


def committed(path: Path = TRUTH_JSON) -> dict[str, Truth]:
    return json.loads(path.read_text())


if __name__ == "__main__":
    TRUTH_JSON.write_text(dumps(all_truth()))
    print(f"Wrote {TRUTH_JSON.relative_to(ROOT)}: " + ", ".join(
        f"{k} {len(v['pwsids'])} systems, notice {len(v['notice'])}" for k, v in committed().items()))
