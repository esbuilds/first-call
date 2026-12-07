// The Edit view's saved store (wave 12 D2). In the Edit worker only, never the page's main graph: a Relate store saved in this
// browser (OPFS, opfs://first-call-<graph key>), opened read-only by the engine, so the engine itself refuses every write and
// read-only CALLs run. The first open builds it from the graph the page already parsed (about 1.4 s), then frees the writable
// engine and reopens read-only in the same worker; later opens, reloads and browser restarts reopen it in about 0.2 to 0.3 s.
// Any failure here (another tab holds the store, no OPFS, a private window, WebKit) throws, and the worker falls back to
// today's in-memory copy with the page's own read-only checks. Checked in Chromium (tools/check_opfs.py).
import { initSync, RelateDb } from "./vendor/relate-wasm/relate.js";
import { loadGraph } from "./db.js";

const PREFIX = "first-call-";

/** 16 hex characters of SHA-256 over the graph's load statements and rows, so a changed graph.json gets a new store. */
export async function graphKey(graph) {
  const bytes = new TextEncoder().encode(JSON.stringify([graph.load, graph.nodes, graph.rels]));
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return [...hash.slice(0, 8)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

const run = (db, q, p) => {
  const r = JSON.parse(db.execute(q, p == null ? null : JSON.stringify(p)));
  if (r.error) throw new Error(`relate: ${typeof r.error === "string" ? r.error : JSON.stringify(r.error)}`);
  return r;
};
const counts = (db) => ({
  nodes: run(db, "MATCH (n) RETURN count(n) AS n").rows[0].n,
  relationships: run(db, "MATCH ()-[r]->() RETURN count(r) AS n").rows[0].n,
});
const matches = (db, graph) => {
  const c = counts(db);
  return c.nodes === graph.counts.nodes && c.relationships === graph.counts.relationships;
};

async function relateDir() {
  return (await navigator.storage.getDirectory()).getDirectoryHandle("relate", { create: true });
}

/**
 * Open the saved store read-only, building it first if it is missing or does not match graph.json.
 * Returns { raw, how: "reopened" | "built", ms, name }. Throws on any failure; the caller falls back to memory.
 */
export async function openSaved(wasm, graph) {
  initSync({ module: wasm });
  const t0 = performance.now();
  const name = PREFIX + (await graphKey(graph));
  const uri = `opfs://${name}`;
  let how = "reopened";
  let ro = null;
  try {
    ro = await RelateDb.open(uri, true);
    if (!matches(ro, graph)) {
      ro.free();
      ro = null;
    }
  } catch (err) {
    if (/locked/.test(err.message)) throw err; // another tab holds it: the caller says so and uses memory
    ro = null; // not built yet (a read-only open needs an existing store)
  }
  if (!ro) {
    how = "built";
    let rw = await RelateDb.open(uri, false);
    if (counts(rw).nodes !== 0) { // a store left half-built: start it again
      rw.free();
      await (await relateDir()).removeEntry(name, { recursive: true });
      rw = await RelateDb.open(uri, false);
    }
    loadGraph((q, p) => run(rw, q, p), graph);
    rw.free(); // releases the store's lock, so the read-only open below can take it (kill test 2026-12-07)
    ro = await RelateDb.open(uri, true);
    if (!matches(ro, graph)) {
      ro.free();
      throw new Error("the saved store's counts don't match graph.json");
    }
  }
  sweepOld(name); // not awaited: an older store another tab still holds stays until a later open
  return { raw: ro, how, ms: Math.round(performance.now() - t0), name };
}

/** Remove saved stores of earlier graph versions. Errors (a store another tab still holds) are left for a later open. */
async function sweepOld(keep) {
  try {
    const dir = await relateDir();
    for await (const [n] of dir.entries()) {
      if (n.startsWith(PREFIX) && n !== keep) await dir.removeEntry(n, { recursive: true }).catch(() => {});
    }
  } catch {
    // OPFS listing failed; nothing to clean
  }
}

/** One short reason for the status line when the saved store can't be used. */
export function whyNot(err) {
  const m = String(err?.message ?? err);
  if (/locked/.test(m)) return "another tab holds the saved store";
  if (/OPFS is not available|dedicated worker|storage error|SecurityError|getDirectory/i.test(m)) return "this browser won't save a store here (OPFS)";
  return `the saved store didn't open: ${m.slice(0, 120)}`;
}
