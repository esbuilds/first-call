// Wording guardrails (wave 3 CONTRACT): no phrase under web/ may imply a missed call, exposure,
// or that a system's water is (un)safe. The only "safe" allowed is the CSS safe-area inset and the
// agent prompt's quoted question it declines ("Is my water safe?"), and DEQ's own determination for
// Asheboro ("DEQ's safe level for the discharge"). "limit for the discharge" reads as the appealed permit limits.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join, relative } from "node:path";

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
const walk = (dir) => readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
  e.name === "vendor" ? [] : e.isDirectory() ? walk(join(dir, e.name)) : [join(dir, e.name)]);

const BANNED = /not notified|left off|\bmissed\b|\bexposed\b|at risk|residents affected|limit for the discharge|\bsafe\b(?!-area)/gi;
const ALLOWED = ["Is my water safe?", "DEQ's safe level for the discharge"];

test("no banned phrase anywhere under web/ (vendor excluded)", () => {
  const files = walk(join(ROOT, "web")).filter((p) => /\.(html|js|mjs|css|md|txt)$/.test(p));
  assert.ok(files.length >= 10, `only ${files.length} files`);
  const hits = [];
  for (const p of files) {
    let s = readFileSync(p, "utf8");
    for (const a of ALLOWED) s = s.replaceAll(a, "");
    for (const m of s.matchAll(BANNED)) hits.push(`${relative(ROOT, p)}: "${s.slice(Math.max(0, m.index - 40), m.index + 40)}"`);
  }
  assert.deepEqual(hits, []);
});

test("the Asheboro card uses DEQ's framing and the contract's contact header", () => {
  const app = readFileSync(join(ROOT, "web/app.js"), "utf8"), html = readFileSync(join(ROOT, "web/index.html"), "utf8");
  // Wave 11: "stated level" (DEQ's own figure, linked to its release), not "safe level".
  assert.match(app, /DEQ's stated level for the discharge: \$\{deq\("22 ppb monthly average"\)\}/);
  assert.match(html, /Public administrative contact \(SDWIS\)/);
  assert.match(html, /Listed contacts, not emergency lines\./);
});
