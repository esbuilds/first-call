import test, { before } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { openDb } from "../../web/db.js";
import { callListMany, callListOne, riverSegments } from "../../web/calllist.js";
import { noticeTree } from "../../web/tree.js";

const ASHEBORO = "NC0026123001";
// Five more outfalls from sweep.json with different river and buyer counts, and one below every intake.
const OTHERS = ["NC0000795001", "NC0001121004", "NC0001406001", "NC0003671001", "NC0039586006"];
const WILMINGTON_TERMINAL = "NC0066711001";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url));
const graph = JSON.parse(read("web/data/graph.json"));
// The sale records straight from the graph file, not through Relate: "buyer>seller" -> availability.
const sales = new Map(graph.rels.BUYS_FROM.map((r) => [`${r.a}>${r.b}`, r.p.availability]));
const notice = new Set(graph.rels.NAMED.map((r) => r.b));

let db;
before(async () => {
  db = await openDb({ wasm: read("web/vendor/relate-wasm/relate_bg.wasm"), graph, queries: JSON.parse(read("agent/queries.json")) });
});

function check(cl, tree) {
  const river = cl.rows.filter((r) => r.kind === "intake").map((r) => r.pwsid);
  assert.deepEqual(tree.roots.map((n) => n.pwsid), river, "roots are the river systems, in list order");
  assert.deepEqual([...tree.nodes.keys()].sort(), cl.rows.map((r) => r.pwsid).sort(), "the tree holds the list's systems exactly");
  const on = new Set(cl.rows.map((r) => r.pwsid));
  for (const r of cl.rows) {
    const n = tree.nodes.get(r.pwsid);
    if (r.kind === "intake") continue;
    assert.equal(n.seller, r.via, `${r.pwsid} sits under the seller call_list_one names`);
    for (const s of [n.seller, ...n.also]) {
      assert.ok(on.has(s), `${s} is on the list`);
      assert.equal(sales.get(`${r.pwsid}>${s}`), "P", `${r.pwsid}>${s} is a permanent BUYS_FROM record in graph.json`);
    }
  }
  for (const rec of tree.records) assert.ok(sales.has(rec), rec);
  assert.equal(tree.roots.reduce((k, n) => k + n.branchSystems, 0), cl.systems);
  assert.equal(tree.roots.reduce((k, n) => k + n.branchPeople, 0), cl.people);
}

test("Asheboro: the tree's roots are the ten systems the DEQ notice names, and its 77 systems are the call list's", async () => {
  const cl = await callListOne(db, ASHEBORO);
  const tree = await noticeTree(db, cl);
  check(cl, tree);
  assert.deepEqual(new Set(tree.roots.map((n) => n.pwsid)), notice);
  assert.equal(tree.roots.length, 10);
  assert.equal(tree.nodes.size, 77);
  assert.equal(tree.records.length, 72); // the Devpost gallery's Notice chain caption (docs/img/devpost/captions.md, 05)

  const depths = {};
  for (const n of tree.nodes.values()) depths[n.depth] = (depths[n.depth] ?? 0) + 1;
  assert.deepEqual(depths, { 0: 10, 1: 40, 2: 25, 3: 2 });
  const fmt = (x) => (x ?? 0).toLocaleString("en-US");
  console.log(`# Asheboro: ${tree.roots.length} roots, ${tree.nodes.size} systems, ${fmt(cl.people)} people, ${tree.records.length} sale records among them`);
  console.log(`# depth histogram ${JSON.stringify(depths)}`);
  for (const r of tree.roots) {
    console.log(`# ${r.pwsid} ${r.name}: ${r.branchSystems - 1} below, ${fmt(r.branchPeople)} people in the branch (${fmt(r.people)} its own)`);
    const walk = (n, pad) => n.children.forEach((c) => {
      console.log(`#   ${pad}${c.pwsid} ${c.name} ${fmt(c.people)}${c.also.length ? ` (also buys from ${c.also.join(", ")})` : ""}`);
      walk(c, pad + "  ");
    });
    walk(r, "");
  }
  const also = [...tree.nodes.values()].filter((n) => n.also.length);
  console.log(`# ${also.length} systems with another seller on the list`);
});

for (const id of OTHERS) {
  test(`${id}: roots are the river systems, the tree is the call list, every edge a sale record`, async () => {
    const cl = await callListOne(db, id);
    const tree = await noticeTree(db, cl);
    check(cl, tree);
    assert.ok(tree.roots.length > 0 && tree.nodes.size > tree.roots.length);
    console.log(`# ${id}: ${tree.roots.length} roots, ${tree.nodes.size} systems, ${tree.records.length} records`);
  });
}

test("storm mode: the tree of Asheboro and the five outfalls at once is the storm list", async () => {
  const cl = await callListMany(db, [ASHEBORO, ...OTHERS]);
  const tree = await noticeTree(db, cl);
  check(cl, tree);
  console.log(`# storm of 6: ${tree.roots.length} roots, ${tree.nodes.size} systems, ${tree.records.length} records`);
});

test("a pin start: the tree is that pin's list", async () => {
  const rivers = riverSegments(JSON.parse(read("web/data/rivers.geojson")));
  const cl = await callListOne(db, { seg: "s8875954", comid: 8875906 }, { rivers }); // the pin in snap.test.mjs
  const tree = await noticeTree(db, cl);
  check(cl, tree);
  assert.ok(tree.nodes.size > tree.roots.length);
});

test("a struck sale: the tree is the struck list and leaves that record out", async () => {
  const cut = "NC0351070>NC0343045"; // Johnston Co-West buys from Harnett Regional
  const cl = await callListOne(db, ASHEBORO, { cut: [cut] });
  const tree = await noticeTree(db, cl, { cut: [cut] });
  check(cl, tree);
  assert.ok(!tree.records.includes(cut));
  assert.ok(cl.systems < 77 && tree.nodes.size === cl.systems);
  console.log(`# Asheboro without ${cut}: ${tree.roots.length} roots, ${tree.nodes.size} systems`);
});

test("an outfall below every intake has an empty tree", async () => {
  const cl = await callListOne(db, WILMINGTON_TERMINAL);
  const tree = await noticeTree(db, cl);
  assert.equal(tree.roots.length, 0);
  assert.equal(tree.nodes.size, 0);
});
