"""The saved answer: Asheboro's call list (call_list_one, permanent sales only) from the committed store,
written into web/index.html as an inline JSON block, so the page can show it at first paint, before
relate-wasm has booted, without a 30th request. The page then reruns call_list_one in the tab and says
"Checked" only when the PWSIDs it gets match these exactly.

The block sits between <script type="application/json" id="saved-answer"> and </script>:
  {"built": <date>, "graph_sha256": <sha256 of web/data/graph.json>, "start_id", "systems", "people",
   "rows": [{"pwsid", "name", "people", "kind", "via", "sales_deep"}, ...]}  (call_list_one's order)

tests/pipeline/test_saved_answer.py fails when the block drifts from the store or from graph.json.

Run: .venv/bin/python -m pipeline.saved_answer (make store runs it after the sweep).
"""
from __future__ import annotations
import datetime
import hashlib
import json
import re
import sys

import relate

from pipeline.build_store import ROOT, STORE, WEB_DATA
from pipeline.queries import QUERIES

INDEX = ROOT / "web" / "index.html"
START = "NC0026123001"  # Asheboro WWTP, the page's default start
BLOCK = re.compile(r'(<script type="application/json" id="saved-answer">)(.*?)(</script>)', re.S)
KEEP = ("pwsid", "name", "people", "kind", "via", "sales_deep")


def answer_rows(con) -> list[dict]:
    found = con.execute(QUERIES["call_list_one"], {"start_id": START, "include_emergency": False, "max_sales": 3}).fetchall()
    return [{k: r[k] for k in KEEP} for r in found]


def graph_sha() -> str:
    return hashlib.sha256((WEB_DATA / "graph.json").read_bytes()).hexdigest()


def answer_text(rows: list[dict], built: str) -> str:
    head = {"built": built, "graph_sha256": graph_sha(), "start_id": START,
            "systems": len(rows), "people": sum(r["people"] or 0 for r in rows)}
    # One row per line, so a rebuild that moves one system is a one-line diff. "</" can't end the script early.
    body = json.dumps(head)[:-1] + ', "rows": [\n' + ",\n".join(json.dumps(r) for r in rows) + "\n]}"
    return "\n" + body.replace("</", "<\\/") + "\n"


def shipped() -> dict:
    m = BLOCK.search(INDEX.read_text())
    if not m:
        raise ValueError("web/index.html has no saved-answer block")
    return json.loads(m.group(2))


def main() -> int:
    con = relate.connect(str(STORE), read_only=True)
    try:
        rows = answer_rows(con)
    finally:
        con.close()
    html = INDEX.read_text()
    if not BLOCK.search(html):
        print("web/index.html has no saved-answer block", file=sys.stderr)
        return 1
    text = answer_text(rows, datetime.date.today().isoformat())
    INDEX.write_text(BLOCK.sub(lambda m: m.group(1) + text + m.group(3), html, count=1))
    print(f"wrote the saved answer ({len(rows)} systems) into {INDEX}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
