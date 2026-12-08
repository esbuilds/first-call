"""Option (a): the race page ships as web/upstream.html, the release before the fixes against the page's own engine,
both from npm.

    npm pack @relate/relate-wasm@1.5.0 @relate/relate-wasm@1.6.0
    python3 tools/race/to_web.py relate-relate-wasm-1.5.0.tgz relate-relate-wasm-1.6.0.tgz

Takes npm tarballs only: each one's sha512 must equal `npm view @relate/relate-wasm@<version> dist.integrity`, so a
build from source can never be labeled a release. The newer one must be the page's own engine, byte for byte: its
files equal web/vendor/relate-wasm/'s (swap the page's engine first), so the right lane needs no second copy.

Writes web/vendor/relate-wasm-<old>/ (the older package's files as npm ships them), web/upstream.html,
web/upstream-cases.js and web/upstream-worker.js. Each lane's head reads "relate-wasm <version>, the npm release",
from its folder's package.json. The left lane's folder is not in sw.js: the page needs the network once for it.
"""
import base64
import filecmp
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(os.path.dirname(HERE)), "web")
SHIPPED = ("relate.js", "relate_bg.wasm", "package.json", "LICENSE", "snippets", "envelope.js", "opfs.js", "trap.js")
SAME = ("relate.js", "relate_bg.wasm", "package.json")  # the files the page's engine must share with the newer tarball


def web_files(old):
    """The three page files, rewritten from tools/race/ to sit at the top of web/. Returns {name: text}."""
    def read(name):
        with open(os.path.join(HERE, name)) as f:
            return f.read()
    page = read("index.html").replace("../../web/", "").replace("./cases.js", "./upstream-cases.js").replace("./worker.js", "./upstream-worker.js")
    lanes = 'const LANES = [{ key: "a", dir: new URL("vendor/relate-wasm/", location.href) }, { key: "b", dir: new URL("/engine-b/", location.href) }];'
    assert lanes in page, "tools/race/index.html's LANES line changed: update to_web.py"
    label = 'const own = await fetch(new URL("label.txt", l.dir)).then((r) => r.ok ? r.text() : null).catch(() => null);'
    assert label in page, "tools/race/index.html's label.txt line changed: update to_web.py"
    page = page.replace(label, "const own = null; // both lanes are npm folders, with no label.txt (a 404 is a console error)")
    page = page.replace(lanes, f'const LANES = [{{ key: "a", dir: new URL("vendor/relate-wasm-{old}/", location.href) }}, {{ key: "b", dir: new URL("vendor/relate-wasm/", location.href) }}];')
    page = page.replace("<!-- Film only (tools/race/serve.py). The left lane is the vendored release; the right lane is the build serve.py was given. -->",
                        f"<!-- Both lanes from npm: vendor/relate-wasm-{old} (the release before the fixes) and vendor/relate-wasm (the page's engine). Made by tools/race/to_web.py. -->")
    page = page.replace("// The two lanes. Film: the vendored release, and whatever build tools/race/serve.py serves at /engine-b/.",
                        f"// The two lanes: relate-wasm {old} and the page's own engine, both from npm.")
    # The mark's three icon links, as eval.html has them: without one the browser asks for /favicon.ico, a 404 on Pages.
    with open(os.path.join(WEB, "eval.html")) as f:
        icons = "".join(line for line in f if line.startswith(('<link rel="icon"', '<link rel="apple-touch-icon"')))
    assert icons.count("<link") == 3, "eval.html's icon links changed: update to_web.py"
    title = "<title>Four reports to Relate, run in this tab</title>\n"
    assert title in page, "tools/race/index.html's title changed: update to_web.py"
    page = page.replace(title, title + icons)
    worker = read("worker.js").replace("./cases.js", "./upstream-cases.js")
    return {"upstream.html": page, "upstream-cases.js": read("cases.js"), "upstream-worker.js": worker}


def unpack(tgz):
    """The tarball's package folder and version, after checking its sha512 is npm's for that version."""
    with open(tgz, "rb") as f:
        mine = "sha512-" + base64.b64encode(hashlib.sha512(f.read()).digest()).decode()
    tmp = tempfile.mkdtemp()
    with tarfile.open(tgz) as t:
        t.extractall(tmp, filter="data") if hasattr(tarfile, "data_filter") else t.extractall(tmp)
    pkg = os.path.join(tmp, "package")
    with open(os.path.join(pkg, "package.json")) as f:
        meta = json.load(f)
    v = meta["version"]
    if meta.get("name") != "@relate/relate-wasm" or not os.path.exists(os.path.join(pkg, "relate_bg.wasm")):
        sys.exit(f"{tgz}: not a relate-wasm package ({meta.get('name')} {v})")
    npm = subprocess.run(["npm", "view", f"@relate/relate-wasm@{v}", "dist.integrity"], capture_output=True, text=True).stdout.strip()
    if npm != mine:
        sys.exit(f"{tgz}: sha512 {mine[:24]}... is not npm's for {v} ({npm[:24] or 'none'}...): not the released package")
    return pkg, v


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    (old_pkg, old), (new_pkg, new) = unpack(os.path.abspath(sys.argv[1])), unpack(os.path.abspath(sys.argv[2]))
    if old == new:
        sys.exit(f"both tarballs are {old}")
    mine = os.path.join(WEB, "vendor", "relate-wasm")
    snippets = lambda d: sorted(os.path.relpath(os.path.join(r, f), d) for r, _, fs in os.walk(os.path.join(d, "snippets")) for f in fs)  # noqa: E731
    differ = [n for n in SAME if not filecmp.cmp(os.path.join(new_pkg, n), os.path.join(mine, n), shallow=False)]
    if differ or snippets(new_pkg) != snippets(mine):
        sys.exit(f"web/vendor/relate-wasm is not the {new} tarball ({', '.join(differ) or 'snippets'} differ): swap the page's engine first")
    dest = os.path.join(WEB, "vendor", f"relate-wasm-{old}")
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    for name in SHIPPED:
        src = os.path.join(old_pkg, name)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(dest, name))
        elif os.path.exists(src):
            shutil.copy2(src, dest)
    if not os.path.exists(os.path.join(dest, "LICENSE")):  # npm ships none; the page's engine carries Relate's
        shutil.copy2(os.path.join(mine, "LICENSE"), dest)
    for name, text in web_files(old).items():
        with open(os.path.join(WEB, name), "w") as f:
            f.write(text)
    print(f"wrote web/upstream.html, web/upstream-cases.js, web/upstream-worker.js and web/vendor/relate-wasm-{old}/ ({old} against {new})")


if __name__ == "__main__":
    main()
