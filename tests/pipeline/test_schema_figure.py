"""docs/img/schema.svg against the store: every label and relationship type, with the store's exact count.

The figure is regenerated here from store/first-call.rl, and the committed file must match it apart from
the embedded fonts, so a rebuilt store with stale art fails.
"""
from __future__ import annotations
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import relate

from pipeline.build_store import STORE

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import schema_figure  # noqa: E402

SVG = "{http://www.w3.org/2000/svg}"


def store_counts():
    con = relate.connect(str(STORE), read_only=True)
    try:
        labels = {r["l"]: r["n"] for r in con.execute("MATCH (n) UNWIND labels(n) AS l RETURN l, count(*) AS n")}
        types = {r["t"]: r["n"] for r in con.execute("MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS n")}
    finally:
        con.close()
    return labels, types


def drawn(svg_text):
    """{label: (count, visible text)}, {type: (count, visible text)} from the figure's groups."""
    root = ET.fromstring(svg_text)
    labels, types = {}, {}
    for g in root.iter(f"{SVG}g"):
        shown = " ".join(t.text for t in g.iter(f"{SVG}text"))
        if "data-label" in g.attrib:
            labels[g.attrib["data-label"]] = (int(g.attrib["data-count"]), shown)
        if "data-type" in g.attrib:
            types[g.attrib["data-type"]] = (int(g.attrib["data-count"]), shown)
    return labels, types


def no_fonts(s):
    return re.sub(r"@font-face \{[^}]*\}\n?", "", s)


def test_figure_shows_every_label_and_type_with_the_store_count(tmp_path):
    nodes, rels = schema_figure.read_store(STORE)
    schema_figure.check(nodes, rels)
    out = schema_figure.svg(nodes, rels, tmp_path)  # no fonts in tmp_path: the stacks only
    labels, types = store_counts()
    got_labels, got_types = drawn(out)
    assert set(got_labels) == set(labels) and len(labels) == 9
    assert set(got_types) == set(types) and len(types) == 11
    for name, n in {**labels, **types}.items():
        count, shown = {**got_labels, **got_types}[name]
        assert count == n, name
        assert name in shown.split() and f"{n:,}" in shown.split(), (name, shown)
    total = f"{sum(labels.values()):,} nodes, {sum(types.values()):,} relationships"
    assert total in out and total == "12,874 nodes, 19,046 relationships"


def test_committed_figure_is_current(tmp_path):
    nodes, rels = schema_figure.read_store(STORE)
    fresh = schema_figure.svg(nodes, rels, tmp_path)
    committed = schema_figure.OUT.read_text()
    assert no_fonts(committed) == no_fonts(fresh), "run: .venv/bin/python tools/schema_figure.py"
    assert committed.count("@font-face") == 3  # Newsreader, Archivo, JetBrains Mono embedded


def test_readme_model_block_and_counts_match_the_store():
    """The model block (docs/relate.md, moved from the README) names every label and type in the store,
    its count line is the script's, and the figure leads both copies of "How Relate is used"."""
    nodes, rels = schema_figure.read_store(STORE)
    docs = (ROOT / "docs" / "relate.md").read_text()
    section = docs.split("## How Relate is used", 1)[1].split("\n## ", 1)[0]
    block = section.split("```", 2)[1]
    for name in [*nodes, *rels]:
        assert f":{name}" in block, name
    assert schema_figure.counts_line(nodes, rels) in section
    assert "](img/schema.svg)" in section.split("- **", 1)[0]
    readme = (ROOT / "README.md").read_text().split("## How Relate is used", 1)[1].split("\n## ", 1)[0]
    assert "](docs/img/schema.svg)" in readme.split("- **", 1)[0]
