import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { esc } from "../../web/esc.js";

const read = (p) => readFileSync(new URL(`../../${p}`, import.meta.url), "utf8");

test("the page runs no Cypher of its own: the picker reads outfall_picker from the shared templates", () => {
  const app = read("web/app.js");
  assert.ok(!/MATCH \(|\bRETURN [a-z]/.test(app), "web/app.js holds Cypher text");
  assert.ok(app.includes("db.queries.outfall_picker"));
  assert.ok(JSON.parse(read("web/data/queries.json")).outfall_picker.startsWith("MATCH (o:Outfall) WHERE NOT o.stormwater"));
});

test("esc escapes the five HTML characters and stringifies null", () => {
  assert.equal(esc(`<b>"Tom's" & co</b>`), "&lt;b&gt;&quot;Tom&#39;s&quot; &amp; co&lt;/b&gt;");
  assert.equal(esc(null), "");
  assert.equal(esc(42), "42");
});

test("map tooltips escape data names", () => {
  const map = read("web/map.js");
  assert.ok(map.includes('import { esc } from "./esc.js"'));
  for (const raw of ["${p.utility}", "${p.name}", "bindTooltip(label"]) assert.ok(!map.includes(raw), raw);
});
