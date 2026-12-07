"""Serve the race page on 127.0.0.1: the repo at /, a second relate-wasm build at /engine-b/ from a path given here.

    python3 tools/race/serve.py --engine ~/code/relate-builds/main-699e435-pkg \
        --label "Relate main 699e435, built from source, not released" [--port 9041]

then open http://127.0.0.1:9041/tools/race/. The build is read where it lies: never copied into the repo.
/engine-b/label.txt is the label, the page's heading for that lane.
"""
import argparse
import http.server
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def handler(engine, label):
    class Race(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=ROOT, **k)

        def translate_path(self, path):
            if not path.startswith("/engine-b/"):
                return super().translate_path(path)
            root, self.directory = self.directory, engine  # the handler's own path rules, rooted at the build
            try:
                return super().translate_path(path[len("/engine-b"):])
            finally:
                self.directory = root

        def do_GET(self):
            if self.path.split("?")[0] != "/engine-b/label.txt":
                return super().do_GET()
            body = label.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    Race.extensions_map = {**Race.extensions_map, ".wasm": "application/wasm", ".js": "text/javascript"}
    return Race


def start(port, engine, label):
    """Run this server as a child process; the caller stops it by PID."""
    return subprocess.Popen([sys.executable, os.path.abspath(__file__), "--port", str(port), "--engine", engine, "--label", label],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--engine", required=True, help="a relate-wasm package folder (relate.js, relate_bg.wasm)")
    ap.add_argument("--label", required=True, help="what the page calls that build")
    ap.add_argument("--port", type=int, default=9041)
    args = ap.parse_args()
    engine = os.path.abspath(os.path.expanduser(args.engine))
    if not os.path.exists(os.path.join(engine, "relate_bg.wasm")):
        sys.exit(f"{engine}: no relate_bg.wasm")
    http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler(engine, args.label)).serve_forever()


if __name__ == "__main__":
    main()
