PY := .venv/bin/python
PORT ?= 8000
SHIPPED := store/first-call.rl web/data/graph.json web/data/queries.json web/data/prompt.md \
	web/data/rivers.geojson web/data/intakes.geojson web/data/utilities.json web/data/nc.geojson web/data/sweep.json web/data/zones.json

.PHONY: data store test web agent demo replay layout tour record record-dry eval-dry eval-open eval-open-dry

# The judge's one command: check the committed store and page data, then serve the page.
# Needs only make and python3; no network, no keys, no install.
demo:
	@for f in $(SHIPPED); do test -s $$f || { echo "Missing $$f. Re-clone, or rebuild with make store."; exit 1; }; done
	@cmp -s web/data/queries.json agent/queries.json || { echo "web/data/queries.json is out of date. Run make store."; exit 1; }
	@cmp -s web/data/prompt.md agent/prompt.md || { echo "web/data/prompt.md is out of date. Run make store."; exit 1; }
	@python3 -c "import hashlib, json, sys; sys.exit(json.load(open('web/data/sweep.json'))['graph_sha256'] != hashlib.sha256(open('web/data/graph.json', 'rb').read()).hexdigest())" \
		|| { echo "web/data/sweep.json is out of date. Run make store."; exit 1; }
	@python3 -c "import hashlib, json, sys; sys.exit(json.load(open('web/data/zones.json'))['graph_sha256'] != hashlib.sha256(open('web/data/graph.json', 'rb').read()).hexdigest())" \
		|| { echo "web/data/zones.json is out of date. Run make store."; exit 1; }
	@echo "Store and page data present. Open http://127.0.0.1:$(PORT)/ (Ctrl+C stops the server)."
	python3 -m http.server -b 127.0.0.1 -d web $(PORT)

# Fetch every raw source into data/raw/ (cached; a second run fetches nothing).
data:
	$(PY) -c "from pipeline import fetch; from pipeline.build_store import BBOX, CAPE_FEAR_MOUTH; \
	fetch.fetch_flowlines(BBOX); fetch.fetch_intakes(); fetch.fetch_sdwa_nc(); fetch.fetch_icis_nc(); \
	fetch.fetch_nldi_npdes(CAPE_FEAR_MOUTH); fetch.fetch_state_outlines(); fetch.fetch_service_areas_nc()"

# Build store/first-call.rl, web/data/* (prompt.md copied from agent/prompt.md), agent/queries.json
# and docs/decisions/intake-review.md from data/raw/, then web/data/sweep.json from the store.
store: data
	$(PY) -m pipeline.build_store
	$(PY) -m pipeline.sweep
	$(PY) -m pipeline.saved_answer

test:
	.venv/bin/pytest tests -q
	npm test

# Layout checks in headless Chrome: no sideways scroll at 390 px, the desktop columns, and the
# print sheet. Not part of make test: needs Playwright for Python on the python3 that runs it.
layout:
	python3 tools/check_layout.py

# The guided tour in headless Chrome: six presses of Next at 1440 and 390 px (needs Playwright for Python).
tour:
	python3 tools/check_tour.py

# Serve the page at http://127.0.0.1:8000, on this machine only (static files; the database runs in the tab).
web:
	python3 -m http.server -b 127.0.0.1 -d web $(PORT)

# Copy the shipped store to a work copy, once. The MCP server reads the work copy, so the
# shipped store is never opened by it. make store leaves an existing copy alone, so delete
# it after a rebuild. Then print a Claude Desktop config with this checkout's real paths.
# Claude Code reads .mcp.json at the repo root instead.
agent:
	@test -e store/first-call.work.rl || cp store/first-call.rl store/first-call.work.rl
	@test store/first-call.work.rl -nt store/first-call.rl || echo "WARNING: store/first-call.work.rl is older than the store. Delete it (it is only a copy) and rerun make agent."
	@$(PY) -c "import json, os, shutil; r = shutil.which('relate') or os.path.expanduser('~/.local/bin/relate'); \
	print('Work copy: store/first-call.work.rl. Paste this into claude_desktop_config.json:'); \
	print(json.dumps({'mcpServers': {'first-call': {'command': r, 'args': ['serve', '-d', os.path.abspath('store/first-call.work.rl'), '--read-only', '--mcp', 'stdio']}}}, indent=2)); \
	print('Then paste agent/prompt.md into the instructions of a Claude Desktop Project.'); \
	print('After every make store, quit and reopen Claude Desktop: a --read-only server keeps the store it opened.'); \
	print('Claude Code: run it in this repo (.mcp.json) with --append-system-prompt-file agent/prompt.md.')"

# The Elk River 2014 replay (docs/decisions/replays.md), walked in an in-memory Relate store.
# Fetches its public inputs once into data/raw/, then runs from cache.
replay:
	$(PY) -m pipeline.replay

# Keyless agent replays (web/data/runs/). The dry run uses a scripted stand-in: no key, no
# network, and its files go to a temp folder.
record-dry:
	node tools/record_runs.mjs --dry-run

# Needs ANTHROPIC_API_KEY in the calling shell.
record:
	node tools/record_runs.mjs --model claude-opus-5-5

# The pre-registered eval (eval/PREREGISTRATION.md), all 18 runs against a scripted stub: no API calls.
eval-dry:
	$(PY) -m eval.harness --dry-run

# The open-weights eval (eval/open/PREREGISTRATION.md): Qwen3.5-4B in a Chrome tab on WebGPU, no key.
# Needs Playwright for Python on the python3 that runs it, Google Chrome and the repo's .venv.
# eval-open-dry: all 18 runs in the tab with a scripted stub in place of the model, 0 model calls, no weights.
# eval-open: the 18 live runs; downloads WebLLM and about 2.4 GB of weights once, outside the repo.
eval-open-dry:
	python3 tools/record_open.py --dry-run

eval-open:
	python3 tools/record_open.py --full --resume

# The statewide graph for web/nc.html (tools/nc_build.py) from data/raw/; reads the store's own pipeline, writes
# only web/data/nc/. The first build needs `python tools/nc_build.py --fetch` once for the outfall coordinates.
nc:
	$(PY) tools/nc_build.py

# The video's screen track (docs/video-checklist.md): one clip per beat, each beat's on-screen numbers
# asserted before its clip is kept, then joined (silent, or with voice.m4a). Needs Playwright, Chrome, ffmpeg.
.PHONY: film
film:
	python3 tools/film.py $(if $(FILM_PORT),--port $(FILM_PORT)) $(if $(OUT),--out $(OUT)) $(if $(NOTICE),--notice $(NOTICE)) $(if $(VOICE),--voice $(VOICE))
