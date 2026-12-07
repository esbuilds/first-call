// A graph profile: the short JSON that tells web/engine.js which labels and relationships carry a start to its
// targets. Fields in docs/page.md ("Your own graph: the two files"). Labels, types and property names go into Cypher text, so each
// must be a plain name; a carry's `where` is Cypher too, so it is refused if it would write or end the statement.
import { keywordHit, scrubLiterals } from "./db.js";

const NAME = /^[A-Za-z_][A-Za-z0-9_]*$/;
// Words that would end the WHERE and start another clause. Checked outside literals, like keywordHit.
const CLAUSE = /;|\b(RETURN|WITH|MATCH|UNWIND|UNION|OPTIONAL|USE|ORDER|SKIP|LIMIT)\b/i;

const fail = (field, why) => {
  throw new Error(`Profile ${field}: ${why}`);
};
const name = (v, field) => {
  if (typeof v !== "string" || !NAME.test(v)) fail(field, `${JSON.stringify(v) ?? "missing"} is not a plain name.`);
  return v;
};

/** The profile, checked and with defaults filled in (max 1, removable false). Throws an Error with one line naming the bad field. */
export function loadProfile(json) {
  const p = typeof json === "string" ? JSON.parse(json) : json;
  if (!p || typeof p !== "object") fail("", "not a JSON object.");
  if (p.profile !== 1) fail("profile", "must be 1.");
  if (!p.nodes || typeof p.nodes !== "object") fail("nodes", "missing.");
  const nodes = {};
  for (const [label, n] of Object.entries(p.nodes)) {
    name(label, `nodes.${label}`);
    nodes[label] = { key: name(n?.key, `nodes.${label}.key`) };
    if (n.name != null) nodes[label].name = name(n.name, `nodes.${label}.name`);
    if (n.weight != null) nodes[label].weight = name(n.weight, `nodes.${label}.weight`);
  }
  const known = (label, field) => (nodes[label] ? label : fail(field, `${JSON.stringify(label) ?? "missing"} is not in nodes.`));
  known(p.start?.label, "start.label");
  known(p.target, "target");
  if (!Array.isArray(p.carries) || !p.carries.length) fail("carries", "needs at least one relationship.");
  const carries = p.carries.map((c, i) => {
    const f = `carries[${i}]`;
    const out = { ...c, type: name(c?.type, `${f}.type`), from: known(c.from, `${f}.from`), to: known(c.to, `${f}.to`) };
    if (c.along !== "out" && c.along !== "in") fail(`${f}.along`, `${JSON.stringify(c.along) ?? "missing"} must be "out" or "in".`);
    out.max = c.max ?? 1;
    if (!Number.isInteger(out.max) || out.max < 1) fail(`${f}.max`, "must be a whole number of at least 1.");
    out.removable = c.removable ?? false;
    if (typeof out.removable !== "boolean") fail(`${f}.removable`, "must be true or false.");
    if (c.where != null) {
      if (typeof c.where !== "string" || !c.where.trim()) fail(`${f}.where`, "must be a Cypher condition over a, r, b.");
      const word = keywordHit(c.where);
      if (word) fail(`${f}.where`, `${word} would change the graph. Profiles run read-only.`);
      if (CLAUSE.test(scrubLiterals(c.where))) fail(`${f}.where`, "must be one condition over a, r, b, not another clause or statement.");
    }
    return out;
  });
  if (p.notice != null) for (const k of ["label", "about", "named"]) name(p.notice[k], `notice.${k}`);
  return { ...p, nodes, carries };
}
