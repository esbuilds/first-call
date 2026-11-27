import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildSegIndex, snapPin, NO_STREAM, pinParam, roundPin, parseStart } from "../../web/snap.js";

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

test("the Greensboro button's point snaps to North Buffalo Creek", () => {
  // web/app.js GREENSBORO: on the creek line in Fisher Park, where the Nov 16, 2026 diesel reached it.
  const hit = snapPin(36.08587, -79.79704, index);
  assert.equal(hit.comid, 8890656);
  assert.equal(rivers.features.find((f) => f.properties.id === hit.segId).properties.name, "North Buffalo Creek");
});

test("the Coats button's point snaps to the unnamed reach that runs to Thorntons Creek", () => {
  // web/app.js COATS: NC DEQ incident 202601886, rounded to 5 decimals. The reach is unnamed in NHDPlus;
  // pages.test.mjs checks the walk from it (Thorntons Creek, then the Cape Fear, then Dunn's intake first).
  const hit = snapPin(35.40662, -78.68063, index);
  assert.equal(hit.comid, 8845551);
  assert.equal(rivers.features.find((f) => f.properties.id === hit.segId).properties.name, null);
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

test("a pin's URL form rounds to 5 decimals and snaps to the same reach as the rounded point", () => {
  const { lat, lon } = roundPin(35.4862123456, -79.4409987654);
  assert.deepEqual([lat, lon], [35.48621, -79.44100]);
  assert.equal(pinParam(lat, lon), "pin:35.48621,-79.44100");
  assert.deepEqual(snapPin(lat, lon, index), snapPin(35.4862, -79.4409, index));
});

test("?start=pin:<lat>,<lon> parses to a pin to snap; an outfall id wins; garbage is a pin that will not snap", () => {
  const known = (id) => id === "NC0026123001";
  assert.deepEqual(parseStart(undefined, known), { kind: "default" });
  assert.deepEqual(parseStart("NC0026123001", known), { kind: "outfall", id: "NC0026123001" });
  assert.deepEqual(parseStart("pin:35.48621,-79.44100", known), { kind: "pin", lat: 35.48621, lon: -79.441 });
  assert.deepEqual(parseStart("pin:-12.5,7", known), { kind: "pin", lat: -12.5, lon: 7 });
  assert.equal(parseStart("NC9999999", known).kind, "unknown");
  for (const bad of ["pin:abc,def", "pin:35.486215,-79.4", "pin:35.4", "pin:", "pin:1e3,2"]) {
    const s = parseStart(bad, known);
    assert.equal(s.kind, "pin", bad);
    assert.deepEqual(snapPin(s.lat, s.lon, index), { error: NO_STREAM }, bad);
  }
});

test("a pin from a copied address snaps like the drop: the Deep River point", () => {
  const s = parseStart(pinParam(35.4862, -79.4409), () => false);
  assert.deepEqual(snapPin(s.lat, s.lon, index), { segId: "s8875954", comid: 8875906, index: 8 });
});

test("?start=box:<south>,<west>,<north>,<east> opens storm mode; a malformed or empty box is unknown", () => {
  const known = () => false;
  assert.deepEqual(parseStart("box:35.5,-80.2,36.4,-78.9", known), { kind: "box", box: [[35.5, -80.2], [36.4, -78.9]] });
  for (const bad of ["box:35.5,-80.2,36.4", "box:a,b,c,d", "box:36.4,-80.2,35.5,-78.9", "box:35.5,-78.9,36.4,-80.2"]) {
    assert.equal(parseStart(bad, known).kind, "unknown", bad);
  }
});
