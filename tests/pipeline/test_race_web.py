"""Option (a), tools/race/to_web.py: the race page rewritten for web/, with no film-only path left in it."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "race"))
import to_web  # noqa: E402


def test_web_files_point_at_web_and_the_two_releases_only():
    files = to_web.web_files("1.5.0")
    assert sorted(files) == ["upstream-cases.js", "upstream-worker.js", "upstream.html"]
    page, worker = files["upstream.html"], files["upstream-worker.js"]
    for text in (page, worker):
        assert "../../web/" not in text and "/engine-b/" not in text and "serve.py" not in text
    assert '{ key: "a", dir: new URL("vendor/relate-wasm-1.5.0/", location.href) }' in page
    assert '{ key: "b", dir: new URL("vendor/relate-wasm/", location.href) }' in page and 'new URL("data/", location.href)' in page
    assert 'url("vendor/fonts/' in page and './upstream-cases.js' in page and './upstream-worker.js' in page
    assert 'from "./upstream-cases.js"' in worker
    assert "label.txt" not in page.replace("with no label.txt", "") and "const own = null;" in page
