import init, { RelateDb } from "../web/vendor/relate-wasm/relate.js";

const res = {};
const bytes = new Uint8Array(await (await fetch("../tests/fixtures/small.rl")).arrayBuffer());
res.rlBytes = bytes.length;
await init();

async function attempt(label, fileName) {
  const name = "spike_" + label;
  try {
    const root = await navigator.storage.getDirectory();
    const base = await root.getDirectoryHandle("relate", { create: true });
    const dir = await base.getDirectoryHandle(name, { create: true });
    const fh = await dir.getFileHandle(fileName, { create: true });
    const ah = await fh.createSyncAccessHandle();
    ah.truncate(0); ah.write(bytes, { at: 0 }); ah.flush(); ah.close();
    const db = await RelateDb.open("opfs://" + name);
    const r = JSON.parse(db.execute("MATCH (s:Seg) RETURN count(s) AS n", null));
    res[label] = r.error ? { ok: false, error: JSON.stringify(r.error) } : { ok: r.rows[0].n === 3, rows: r.rows };
    db.free();
  } catch (e) {
    res[label] = { ok: false, error: String(e && e.message ? e.message : e) };
  }
}
await attempt("asCatalog", "catalog");
await attempt("asSlot00", "slot-00");

// Control: a store created by relate-wasm itself opens and persists, so a failure above is about the bytes.
try {
  const db = await RelateDb.open("opfs://spike_control");
  db.execute("CREATE (:Seg {id: 1})", null);
  db.free();
  const db2 = await RelateDb.open("opfs://spike_control");
  const r = JSON.parse(db2.execute("MATCH (s:Seg) RETURN count(s) AS n", null));
  res.control = { ok: true, rows: r.rows };
  db2.free();
} catch (e) { res.control = { ok: false, error: String(e && e.message ? e.message : e) }; }

// URL-style opens are rejected by name rules.
try { await RelateDb.open("http://localhost/small.rl"); res.urlOpen = { ok: true }; }
catch (e) { res.urlOpen = { ok: false, error: String(e && e.message ? e.message : e) }; }

postMessage(res);
