// tests/web/reruns.test.mjs's stand-in for web/edit-worker.js: its own engine, db.editRun per message.
import { parentPort, workerData } from "node:worker_threads";
import { openDb } from "../../web/db.js";

const db = await openDb({ wasm: workerData.wasm, graph: workerData.graph, queries: {} });
parentPort.on("message", async (m) => parentPort.postMessage(await db.editRun(m.cypher, m.params, { recorded: true })));
parentPort.postMessage({ ready: true });
