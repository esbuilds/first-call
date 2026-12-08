// The mark (tools/logo.py): every page carries the favicon (inline, so no request) and links its PNGs, the files exist and the service worker keeps them,
// and the header and the favicon draw the same speech mark and river cut as tools/logo.py.
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
const read = (p) => readFileSync(join(ROOT, p), "utf8");
const ICONS = ["favicon.svg", "favicon-32.png", "apple-touch-icon.png"];
const py = read("tools/logo.py");
const body = py.match(/MARK_BODY = \(("[^)]+")\)/s)[1].split(/"\s*"/).join("").replaceAll('"', "");
const cut = py.match(/MARK_CUT = "([^"]+)"/)[1];

test("logo: every page links the favicon, its 32 px PNG and the touch icon", () => {
  for (const page of ["index.html", "watch.html", "judges.html", "eval.html", "upstream.html"]) {
    const html = read(`web/${page}`);
    // The SVG icon is inline, as a data: URI equal to web/favicon.svg, so the cold load makes no request for it.
    const inline = html.match(/<link rel="icon" href="data:image\/svg\+xml,([^"]+)" type="image\/svg\+xml">/)?.[1];
    assert.ok(inline, `${page}: no inline SVG icon`);
    assert.equal(decodeURIComponent(inline).replaceAll("'", '"'), read("web/favicon.svg").trim(), `${page}: the inline icon is not web/favicon.svg`);
    assert.ok(html.includes('<link rel="icon" href="favicon-32.png" sizes="32x32" type="image/png">'), page);
    assert.ok(html.includes('<link rel="apple-touch-icon" href="apple-touch-icon.png">'), page);
    assert.ok(!html.includes('href="data:,"'), `${page} still has the empty icon`);
  }
});

test("logo: the icon files exist and the service worker precaches them", () => {
  const sw = read("web/sw.js");
  for (const f of ICONS) {
    assert.ok(existsSync(join(ROOT, "web", f)), f);
    assert.ok(sw.includes(`"${f}"`), `sw.js FILES lacks ${f}`);
  }
  const png = readFileSync(join(ROOT, "web", "apple-touch-icon.png"));
  assert.equal(png.readUInt32BE(16), 180); // IHDR width
  assert.equal(readFileSync(join(ROOT, "web", "favicon-32.png")).readUInt32BE(16), 32);
});

test("logo: the header mark and the favicon are tools/logo.py's mark", () => {
  const header = read("web/index.html").match(/<h1><svg class="logo"[^]*?<\/svg>First <span>Call<\/span><\/h1>/)?.[0];
  assert.ok(header, "the h1 opens with the inline mark");
  assert.ok(header.includes(`d="${body}"`) && header.includes(`d="${cut}"`), "header mark differs from MARK_BODY / MARK_CUT");
  assert.ok(header.includes('fill="currentColor"'), "the header mark takes the title's ink");
  const fav = read("web/favicon.svg");
  assert.ok(fav.includes(`d="${body}"`) && fav.includes(`d="${cut}"`), "favicon.svg differs from MARK_BODY / MARK_CUT");
});
