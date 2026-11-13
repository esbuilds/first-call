import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildSegIndex, snapPin, NO_STREAM } from "../../web/snap.js";

const rivers = JSON.parse(readFileSync(new URL("../../web/data/rivers.geojson", import.meta.url)));
const index = buildSegIndex(rivers);

test("a point on the Deep River snaps to its segment and reach", () => {
  // About 20 m off a vertex of Deep River reach 8875906, the 9th reach of segment s8875954.
  const hit = snapPin(35.4862, -79.4409, index);
  assert.deepEqual(hit, { segId: "s8875954", comid: 8875906, index: 8 });
  const seg = rivers.features.find((f) => f.properties.id === hit.segId).properties;
  assert.equal(seg.name, "Deep River");
  assert.equal(seg.comids[hit.index], hit.comid);
});

test("a point in the Atlantic returns the message instead of throwing", () => {
  assert.equal(NO_STREAM, "No stream within 2 km of this point");
  assert.deepEqual(snapPin(33.9, -77.3, index), { error: NO_STREAM });
});

test("a pin on the Tar River near Rocky Mount is outside the basin: no stream", () => {
  // The bounding box reaches Rocky Mount, but the Tar drains to Pamlico Sound, so the build leaves
  // its reaches out and the pin finds nothing (README, Scope).
  assert.deepEqual(snapPin(35.95, -77.8, index), { error: NO_STREAM });
});

test("bad input returns the message instead of throwing", () => {
  assert.deepEqual(snapPin(Number.NaN, -79.4, index), { error: NO_STREAM });
  assert.deepEqual(snapPin(35.48, undefined, index), { error: NO_STREAM });
});

test("maxKm is respected: the Deep River point misses with a 1 m limit", () => {
  assert.deepEqual(snapPin(35.4862, -79.4409, index, 0.001), { error: NO_STREAM });
});
