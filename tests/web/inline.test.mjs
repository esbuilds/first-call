// index.html inlines what would otherwise cost requests, so a load stays at 29. Each inlined copy must
// equal the file it stands for.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";

const html = readFileSync("web/index.html", "utf8");

test("the inlined Newsreader faces are the vendored files, and their licence ships beside them", () => {
  const uris = [...html.matchAll(/url\("data:font\/woff2;base64,([^"]+)"\)/g)].map((m) => m[1]);
  assert.deepEqual(uris, ["newsreader-latin-wght", "newsreader-latin-italic-wght"]
    .map((f) => readFileSync(`web/vendor/fonts/${f}.woff2`).toString("base64")));
  assert.ok(existsSync("web/vendor/fonts/OFL-Newsreader.txt"));
});

test("the inlined places are web/data/places.json", () => {
  const m = html.match(/<script type="application\/json" id="places">([^<]+)<\/script>/);
  assert.ok(m, "no inlined places");
  assert.deepEqual(JSON.parse(m[1]), JSON.parse(readFileSync("web/data/places.json", "utf8")));
});
