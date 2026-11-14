PY := .venv/bin/python
PORT ?= 8000
SHIPPED := store/first-call.rl web/data/graph.json web/data/queries.json web/data/prompt.md \
	web/data/rivers.geojson web/data/intakes.geojson web/data/utilities.json web/data/nc.geojson

.PHONY: data store test web agent demo

# The judge's one command: check the committed store and page data, then serve the page.
# Needs only make and python3; no network, no keys, no install.
demo:
	@for f in $(SHIPPED); do test -s $$f || { echo "Missing $$f. Re-clone, or rebuild with make store."; exit 1; }; done
	@cmp -s web/data/queries.json agent/queries.json || { echo "web/data/queries.json is out of date. Run make store."; exit 1; }
	@cmp -s web/data/prompt.md agent/prompt.md || { echo "web/data/prompt.md is out of date. Run make store."; exit 1; }
	@echo "Store and page data present. Open http://127.0.0.1:$(PORT)/ (Ctrl+C stops the server)."
	python3 -m http.server -b 127.0.0.1 -d web $(PORT)

# Fetch every raw source into data/raw/ (cached; a second run fetches nothing).
data:
	$(PY) -c "from pipeline import fetch; from pipeline.build_store import BBOX, CAPE_FEAR_MOUTH; \
	fetch.fetch_flowlines(BBOX); fetch.fetch_intakes(); fetch.fetch_sdwa_nc(); fetch.fetch_icis_nc(); \
	fetch.fetch_nldi_npdes(CAPE_FEAR_MOUTH); fetch.fetch_state_outlines(); fetch.fetch_service_areas_nc()"

# Build store/first-call.rl, web/data/* (prompt.md copied from agent/prompt.md), agent/queries.json
# and docs/decisions/intake-review.md from data/raw/.
store: data
	$(PY) -m pipeline.build_store

test:
	.venv/bin/pytest tests -q
	npm test

# Serve the page at http://127.0.0.1:8000, on this machine only (static files; the database runs in the tab).
web:
	python3 -m http.server -b 127.0.0.1 -d web $(PORT)

# Copy the shipped store to a work copy, once. The agent's writes land there, never in the
# shipped store. An existing copy keeps its saved Runs (make store leaves it alone too), so
# delete it to reset. Then print a Claude Desktop config with this checkout's real paths.
# Claude Code reads .mcp.json at the repo root instead.
agent:
	@test -e store/first-call.work.rl || cp store/first-call.rl store/first-call.work.rl
	@test store/first-call.work.rl -nt store/first-call.rl || echo "WARNING: store/first-call.work.rl is older than the store. Delete it (it holds only saved runs) and rerun make agent."
	@$(PY) -c "import json, os, shutil; r = shutil.which('relate') or os.path.expanduser('~/.local/bin/relate'); \
	print('Work copy: store/first-call.work.rl. Paste this into claude_desktop_config.json:'); \
	print(json.dumps({'mcpServers': {'first-call': {'command': r, 'args': ['serve', '-d', os.path.abspath('store/first-call.work.rl'), '--read-only', '--mcp', 'stdio']}}}, indent=2)); \
	print('Then paste agent/prompt.md into the instructions of a Claude Desktop Project.'); \
	print('After every make store, quit and reopen Claude Desktop: a --read-only server keeps the store it opened.'); \
	print('Claude Code: run it in this repo (.mcp.json) with --append-system-prompt-file agent/prompt.md.')"
