# Pages rehearsal

The page as GitHub Pages will serve it, checked locally before the repo goes public.

## Rerun it

```
python3 tools/pages_rehearsal.py --ref main --port 8801
```

The subpath is the GitHub repo name. HANDOFF's publish command pushes to `github.com/esbuilds/first-call` (the local clone has no remote), so Pages will serve `https://esbuilds.github.io/first-call/`, and `--repo` defaults to `first-call`. If the public repo gets another name, rerun with `--repo <name>`, and check that the README's hosted link matches.

It needs Playwright for Python, like `make layout` and `make tour` (so `python3`, not `.venv/bin/python`). It takes about 6 minutes and exits 0 only if every check passes.

## What it does

`.github/workflows/pages.yml` checks out main and uploads `web/` as it is: no build step. The rehearsal builds the same tree with `git archive <ref> web` (committed files only, as the workflow's checkout sees them) and serves it at `http://127.0.0.1:8801/first-call/`, the path Pages will use for `github.com/esbuilds/first-call` (`https://esbuilds.github.io/first-call/`). The server is Python's static server with two changes: it matches file names case-sensitively, as Pages does and macOS doesn't, and it logs every request.

Then it runs:

- `tools/check_layout.py` and `tools/check_tour.py`, unchanged, with each page load moved under `/first-call/` and their server swapped for this one.
- Each deep link at 1440 and 390 px: `/first-call/`, `?tour=1`, `?start=NC0026123001`, `?start=pin:35.40662,-78.68063` (Coats) and `?start=box:35.5,-80.3,36.4,-78.8`. Each must finish its story with no console error, page error, failed request or 4xx/5xx response.
- `/first-call` with no slash must land on `/first-call/` (Pages redirects it; the page's relative paths need the slash).
- `relate_bg.wasm` must come back as `application/wasm`, which is what Pages sends.
- From the server log: no request outside `/first-call/`, and no 4xx or 5xx.

## Result, 2026-11-26, main 31e5c7e

Passed: 137 checks ok, 0 failed.

- Site: 35 files, 13.2 MB, largest `vendor/relate-wasm/relate_bg.wasm` at 7.1 MB (Pages limits: 100 MB a file, 1 GB a site).
- `check_layout`: all ok under the subpath, including one load at 1440 px making 29 requests, all to this server.
- `check_tour`: all tour checks passed under the subpath (six stops at 1440 and 390, `?tour=1`, flow, drill).
- Deep links: all ten loads finished with no errors. `/first-call` redirected to `/first-call/`.
- `relate_bg.wasm` served as `application/wasm`.
- Server log: 782 requests, 0 outside `/first-call/`, 0 errors.

Nothing in `web/` loads by an absolute path, so the workflow needs no change.

## What this can't check

- Pages' own settings. On a new public repo, Settings > Pages > Source has to be "GitHub Actions" before the first push, or `actions/configure-pages` fails the run. This is on the publish checklist in HANDOFF.
- Pages' real headers (HTTPS, `Cache-Control: max-age=600`, its CDN). The page needs no special header: it runs here without COOP/COEP.
- The live URL itself. After the first deploy, open `https://esbuilds.github.io/first-call/?tour=1` once at desktop width and once on a phone.

## Reruns

Rerun after A (chart) and B (answer) merge into main, and add the result below.

**2026-11-26, main f43a989 (B merged: saved answer, `#sales-mode`, `#proof`, Oak Island's source link).** Passed: 182 checks ok, 0 failed. Site 35 files, 13.3 MB. `check_layout`: 29 requests in one load, all to this server. `check_tour`: all passed, including B's check that stop 3 shows Oak Island's 2025 Local Water Supply Plan as the sale's source (an absolute `https://www.ncwater.org/...` link, so the subpath doesn't touch it). Deep links: all ten loads clean, including `?start=pin:35.40662,-78.68063` at 1440 and 390. `relate_bg.wasm` as `application/wasm`. Server log: 979 requests, 0 outside `/first-call/`, 0 errors. The output also prints three `BrokenPipeError` tracebacks from the static server: the browser dropped a connection when a check closed or reloaded a page mid-load. No request failed.
