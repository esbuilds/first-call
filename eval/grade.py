"""Grade one answer against the truth. Code only; no model is involved.

The answer is the last JSON object holding a "pwsids" key in the model's final message.
PWSIDs are trimmed, upper-cased and de-duplicated. A run with no parseable answer scores
recall 0, misses every system and has both facts wrong (eval/PREREGISTRATION.md, Grading).

Notice recall is the outside measure: the share of the PWSIDs a state notice names (truth["notice"])
that the answer lists. It is None for an event no notice covers and takes no part in the pass line.
"""
import json
from typing import TypedDict


class Score(TypedDict):
    parsed: bool
    answered: int
    truth: int
    hit: int
    missed: int
    extra: int
    recall: float
    precision: float | None  # None when the answer lists nothing
    raleigh_ok: bool
    first_ok: bool
    notice: int  # how many PWSIDs the state notice names; 0 when no notice covers the event
    notice_hit: int
    notice_recall: float | None  # None when no notice covers the event


def extract_answer(text: str) -> dict | None:
    """The last JSON object in text that has a "pwsids" key, or None."""
    decoder = json.JSONDecoder()
    found = None
    i = text.find("{")
    while i != -1:
        try:
            obj, end = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            i = text.find("{", i + 1)
            continue
        if isinstance(obj, dict) and "pwsids" in obj:
            found = obj
        i = text.find("{", end)
    return found


def _ids(value) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {v.strip().upper() for v in value if isinstance(v, str) and v.strip()}


def grade(text: str | None, truth: dict) -> Score:
    want = set(truth["pwsids"])
    notice = set(truth.get("notice") or [])
    answer = extract_answer(text or "")
    got = _ids(answer.get("pwsids")) if answer else set()
    hit = len(got & want)
    first = answer.get("first_system") if answer else None
    return {
        "parsed": answer is not None,
        "answered": len(got),
        "truth": len(want),
        "hit": hit,
        "missed": len(want - got),
        "extra": len(got - want),
        "recall": hit / len(want) if want else 1.0,
        "precision": hit / len(got) if got else None,
        "raleigh_ok": bool(answer) and isinstance(answer.get("raleigh_reached"), bool)
        and answer["raleigh_reached"] == truth["raleigh_reached"],
        "first_ok": isinstance(first, str) and first.strip().upper() == truth["first_system"],
        "notice": len(notice),
        "notice_hit": len(got & notice),
        "notice_recall": len(got & notice) / len(notice) if notice else None,
    }
