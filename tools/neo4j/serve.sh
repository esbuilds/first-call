#!/usr/bin/env bash
# Serve store/first-call.rl read-only over Bolt, for Neo4j Browser, cypher-shell, the Neo4j drivers and the
# any-graph page's From Neo4j (hosted or local).
#
#   NEO4J_PASSWORD=<any password you pick> tools/neo4j/serve.sh
#
# User neo4j, the password you set. BOLT_PORT moves it off 7687 (a local Neo4j may hold that port).
# The password goes to relate through RELATE_AUTH, so it never shows in the process list.
# Extra arguments pass through to relate serve, for example --bolt-identity Neo4j/5.26.0 for cypher-shell, or
# --ws-allow-origin http://127.0.0.1:<port> for a page served on a port other than make demo's 8000.
#
# Browser pages reach Bolt over a WebSocket, and relate serve lets in only the Origins it is told about. One
# --ws-allow-origin replaces relate's own list (loopback on any port, Neo4j Browser and Console), so this passes
# that list back with exact origins, plus the hosted page: PAGE_ORIGIN, https://esbuilds.github.io by default.
set -euo pipefail
: "${NEO4J_PASSWORD:?Set NEO4J_PASSWORD to a password of your choosing. serve.sh will not start a server without one.}"
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
ORIGINS=("${PAGE_ORIGIN:-https://esbuilds.github.io}" https://browser.neo4j.io https://console.neo4j.io
  http://127.0.0.1:8000 http://localhost:8000)
ARGS=()
for o in "${ORIGINS[@]}"; do ARGS+=(--ws-allow-origin "$o"); done
RELATE_AUTH="neo4j:$NEO4J_PASSWORD" exec relate serve -d "$ROOT/store/first-call.rl" --read-only \
  --bolt "${BOLT_PORT:-7687}" "${ARGS[@]}" "$@"
