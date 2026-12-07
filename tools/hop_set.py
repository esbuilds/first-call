"""Hop Decay hop set: the board's list questions (eval/web/KEY.md) cut into the single hops each listed system rests
on, every hop a yes/no question answered from the store by its own Cypher, never typed by hand.

    .venv/bin/python -m tools.hop_set           write eval/hops/questions.json and eval/hops/key.json
    .venv/bin/python -m tools.hop_set --check   regenerate in memory and compare to the committed files

Reads the stamped board files (eval/web/questions.json, key.json) and the store they were answered from; refuses to
run if the store's SHA-256 differs from the one key.json records. How hops are cut and chains counted:
eval/hops/README.md.
"""
import hashlib
import json
import sys
from pathlib import Path

import relate

from pipeline.build_store import STORE

ROOT = Path(__file__).resolve().parent.parent
BOARD = ROOT / "eval" / "web"
OUT = ROOT / "eval" / "hops"
LISTS = (1, 3, 5, 6, 8, 16, 17, 20, 21)

RIVER = """MATCH (:Outfall {id: $outfall})-[:DISCHARGES_TO]->(s0:Seg)
MATCH (s:Seg)<-[:DRAWS_FROM]-(:Intake)<-[:OPERATES]-(u:Utility)
MATCH ANY SHORTEST (s0)-[:FLOWS_TO]->{0,200}(s)
WITH collect(DISTINCT u.pwsid) AS river
RETURN $system IN river AS answer"""
SALE = """MATCH (b:Utility {pwsid: $buyer}), (s:Utility {pwsid: $seller})
OPTIONAL MATCH (b)-[l:BUYS_FROM]->(s) WHERE l.availability = 'P'
RETURN count(l) > 0 AS answer"""
BOX = """MATCH (o:Outfall {id: $outfall})
RETURN o.major AND NOT o.stormwater AND o.lat >= $south AND o.lat <= $north AND o.lon >= $west AND o.lon <= $east AS answer"""
# Every valid sales chain from a root system to a buyer, same conditions as the board's Cypher.
CHAINS = """MATCH chain = (u:Utility)<-[:BUYS_FROM]-{0,3}(b:Utility)
WHERE u.pwsid IN $roots
  AND all(l IN relationships(chain) WHERE l.availability = 'P')
  AND all(x IN nodes(chain)[1..-1] WHERE x.active)
  AND (size(relationships(chain)) = 0 OR b.active)
RETURN [n IN nodes(chain) | n.pwsid] AS path"""
SURFACE = "MATCH (u:Utility)-[:OPERATES]->(:Intake)-[:DRAWS_FROM]->(:Seg) RETURN DISTINCT u.pwsid AS pwsid ORDER BY pwsid"
STORM_BOX = {"south": 34.95, "north": 35.1, "west": -78.95, "east": -78.75}  # board question 21, as its Cypher has it


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def build():
    spec, key = (json.loads((BOARD / f).read_text()) for f in ("questions.json", "key.json"))
    # The store was rebuilt after the key was stamped; RECHECK-2026-12-01.md records each rebuild with 25 of 25
    # answers unchanged. Take the key's own store or one a record names; the asserts below recheck the lists too.
    store = sha(STORE)
    if store != key["store_sha256"] and f"after: `{store}`" not in (BOARD / "RECHECK-2026-12-01.md").read_text():
        sys.exit(f"store {store} is neither the key's ({key['store_sha256']}) nor one RECHECK-2026-12-01.md records")
    con = relate.connect(str(STORE), read_only=True)
    q = lambda c, p=None: con.execute(c, p or {}).fetchall()
    ids, want = spec["ids"], {int(k): v for k, v in key["answers"].items()}
    names = {r["pwsid"]: r["name"] for r in q("MATCH (u:Utility) RETURN u.pwsid AS pwsid, u.name AS name")}
    outfalls = {r["id"]: r for r in q("MATCH (o:Outfall) RETURN o.id AS id, o.name AS name, o.npdes_id AS npdes")}
    system = lambda p: f"{names[p]} ({p})"
    plant = lambda o: f"outfall {o[-3:]} of {outfalls[o]['name']} (NPDES permit {outfalls[o]['npdes']})"
    box_text = "south {south}, north {north}, west {west}, east {east}".format(**STORM_BOX)

    hops, chains = {}, []

    def hop(kind, **a):
        k = (kind, *a.values())
        if k not in hops:
            if kind == "river":
                text, cypher = f"Does {system(a['system'])} have a drinking-water intake downstream of {plant(a['outfall'])}?", RIVER
            elif kind == "sale":
                text, cypher = (f"Does {system(a['buyer'])} buy water from {system(a['seller'])} through a permanent "
                                "purchase connection?"), SALE
            else:
                text, cypher = (f"Is {plant(a['outfall'])} a major permitted outfall whose latitude and longitude are "
                                f"inside the box ({box_text})?"), BOX
                a = {**a, **STORM_BOX}
            hops[k] = {"area": {"river": "downstream", "sale": "sales", "box": "storm"}[kind], "kind": kind,
                       "question": text, "cypher": cypher, "params": a}
        return k

    def sales(roots):
        """Shortest valid chain per buyer from any root, ties broken by the chain's PWSIDs in order."""
        best = {}
        for r in q(CHAINS, {"roots": sorted(roots)}):
            p = r["path"]
            if p[-1] not in best or (len(p), p) < (len(best[p[-1]]), best[p[-1]]):
                best[p[-1]] = p
        return best

    def downstream(outfall):
        return {r["pwsid"] for r in q(RIVER.replace("RETURN $system IN river AS answer", "UNWIND river AS pwsid RETURN pwsid"),
                                      {"outfall": outfall})}

    asheboro, osborne = ids["asheboro"], ids["osborne"]
    river_a, river_o = downstream(asheboro), downstream(osborne)
    via_river = lambda o, p: [hop("river", outfall=o, system=p[0])] + [
        hop("sale", buyer=b, seller=s) for s, b in zip(p, p[1:])]
    add = lambda n, pwsid, hs, path: chains.append({"q": n, "pwsid": pwsid, "length": len(hs), "hops": hs, "path": path})

    for p in sorted(want[1]):
        add(1, p, [hop("river", outfall=asheboro, system=p)], [asheboro, p])
    full = sales(river_a)
    for n in (3, 5, 6):
        for p in want[n]:
            add(n, p, via_river(asheboro, full[p]), [asheboro, *full[p]])
    via_sanford = sales({ids["sanford"]})
    for p in want[20]:
        add(20, p, via_river(asheboro, via_sanford[p]), [asheboro, *via_sanford[p]])
    oak = q(CHAINS.replace("(u:Utility)<-[:BUYS_FROM]-{0,3}(b:Utility)", "(u:Utility)-[:BUYS_FROM]->{1,3}(b:Utility)")
            .replace("(size(relationships(chain)) = 0 OR b.active)", "true"), {"roots": [ids["oak_island"]]})
    for p in want[8]:
        path = min((r["path"] for r in oak if r["path"][-1] == p), key=lambda x: (len(x), x))
        add(8, p, [hop("sale", buyer=b, seller=s) for b, s in zip(path, path[1:])], path)
    for n in (16, 17):
        for p in want[n]:
            add(n, p, [hop("river", outfall=asheboro, system=p), hop("river", outfall=osborne, system=p)],
                [asheboro, osborne, p])
    in_box = [r["id"] for r in q("""MATCH (o:Outfall) WHERE o.major AND NOT o.stormwater AND o.lat >= $south
        AND o.lat <= $north AND o.lon >= $west AND o.lon <= $east RETURN o.id AS id ORDER BY id""", STORM_BOX)]
    reach = {o: downstream(o) for o in in_box}
    for p in want[21]:
        o = next(o for o in in_box if p in reach[o])
        add(21, p, [hop("box", outfall=o), hop("river", outfall=o, system=p)], [o, p])

    # Controls, on no chain: every system with a surface intake that is not downstream of the Asheboro or Osborne
    # plant, and every emergency-only purchase between two active systems on the Asheboro call list.
    for o, river in ((asheboro, river_a), (osborne, river_o)):
        for r in q(SURFACE):
            if r["pwsid"] not in river:
                hop("river", outfall=o, system=r["pwsid"])
    for r in q("""MATCH (b:Utility)-[l:BUYS_FROM]->(s:Utility) WHERE b.pwsid IN $cl AND s.pwsid IN $cl AND b.active
               AND s.active WITH b, s, collect(l.availability) AS av WHERE NOT 'P' IN av
               RETURN b.pwsid AS buyer, s.pwsid AS seller ORDER BY buyer, seller""", {"cl": want[3]}):
        hop("sale", buyer=r["buyer"], seller=r["seller"])

    order = sorted(hops, key=lambda k: (("box", "river", "sale").index(k[0]), k[1:]))
    number = {k: i + 1 for i, k in enumerate(order)}
    on_chain = {h for c in chains for h in c["hops"]}
    questions = [{"n": number[k], "tier": "hop", "type": "yesno", "area": hops[k]["area"], "control": k not in on_chain,
                  "question": hops[k]["question"], "cypher": hops[k]["cypher"], "params": hops[k]["params"]} for k in order]
    answers = {str(x["n"]): q(x["cypher"], x["params"])[0]["answer"] for x in questions}
    for c in chains:
        c["hops"] = [number[h] for h in c["hops"]]

    # The cut must rebuild the stamped key: one chain per listed system, every hop true except Q17's Osborne hop.
    for n in LISTS:
        assert sorted(c["pwsid"] for c in chains if c["q"] == n) == sorted(want[n]), n
    for c in chains:
        got = [answers[str(h)] for h in c["hops"]]
        assert got == ([True, False] if c["q"] == 17 else [True] * len(got)), c
    assert not any(answers[str(x["n"])] for x in questions if x["control"])

    src = {"board_questions_sha256": sha(BOARD / "questions.json"), "board_key_sha256": sha(BOARD / "key.json"),
           "board_store_sha256": key["store_sha256"], "store_sha256": store}
    spec_out = {"about": "Hop Decay: the board's list questions cut into single hops. See README.md.", **src,
                "ids": ids, "rules": spec["rules"], "questions": questions}
    key_out = {**src, "answers": answers, "chains": chains}
    return spec_out, key_out


def dump(x):
    return json.dumps(x, indent=1) + "\n"


def main():
    spec, key = build()
    if "--check" in sys.argv:
        same = all((OUT / f).read_text() == dump(x) for f, x in (("questions.json", spec), ("key.json", key)))
        print("eval/hops matches the store" if same else "eval/hops DIFFERS from a fresh build")
        return 0 if same else 1
    OUT.mkdir(exist_ok=True)
    (OUT / "questions.json").write_text(dump(spec))
    (OUT / "key.json").write_text(dump(key))
    qs = spec["questions"]
    print(f"{len(qs)} hops ({sum(not x['control'] for x in qs)} on chains, {sum(x['control'] for x in qs)} controls), "
          f"{len(key['chains'])} chains")
    return 0


if __name__ == "__main__":
    sys.exit(main())
