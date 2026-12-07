#!/usr/bin/env bash
# Load store/first-call.rl into a Neo4j, then pull it back into a temporary store and run call_list_one there.
#
#   tools/neo4j/push.sh <env file>
#
# The env file holds NEO4J_URI (the HTTP Query API address, e.g. http://127.0.0.1:7474), NEO4J_USERNAME,
# NEO4J_PASSWORD and NEO4J_DATABASE. Keep it outside the repo. The committed store is only read: push runs
# from a temporary copy, and everything temporary is removed on exit.
set -euo pipefail
ENV=${1:?usage: tools/neo4j/push.sh <env file with NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD, NEO4J_DATABASE>}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
set -a; . "$ENV"; set +a
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT

cypher() {  # one statement over the Query API; credentials go to curl on stdin, not argv
  curl -sS --fail-with-body -K- -H 'Content-Type: application/json' -H 'Accept: application/json' \
    -d "$(jq -n --arg s "$1" '{statement: $s}')" "$NEO4J_URI/db/${NEO4J_DATABASE:-neo4j}/query/v2" \
    <<<"user = \"$NEO4J_USERNAME:$NEO4J_PASSWORD\""
}

echo "1. Constraints and fulltext indexes"
grep -v '^//' "$ROOT/tools/neo4j/constraints.cypher" | while IFS= read -r stmt; do
  [ -n "$stmt" ] && cypher "${stmt%;}" >/dev/null
done
cypher 'SHOW CONSTRAINTS YIELD name RETURN count(name) AS n' | jq -r '"   constraints: \(.data.values[0][0])"'

echo "2. relate push"
cp "$ROOT/store/first-call.rl" "$TMP/push.rl"
relate push --to "$ENV" -d "$TMP/push.rl" \
  --merge-key Facility:uin --merge-key Gauge:site --merge-key Intake:id \
  --merge-key Notice:id --merge-key Outfall:id --merge-key Permit:npdes_id \
  --merge-key Reading:id --merge-key Seg:id --merge-key Utility:pwsid
cypher 'MATCH (n) RETURN count(n) AS n' | jq -r '"   Neo4j nodes: \(.data.values[0][0])"'
cypher 'MATCH ()-[r]->() RETURN count(r) AS n' | jq -r '"   Neo4j relationships: \(.data.values[0][0])"'

echo "3. relate pull into a temporary store"
relate pull --from "$ENV" --query 'MATCH (n) RETURN n; MATCH (n)-[r]->(m) RETURN n, r, m' -d "$TMP/back.rl"

echo "4. call_list_one for Asheboro (NC0026123001) on the pulled store"
relate -d "$TMP/back.rl" --read-only --format json \
  --param start_id='"NC0026123001"' --param include_emergency=false --param max_sales=3 \
  -c "$(jq -r .call_list_one "$ROOT/agent/queries.json")" |
  jq -r '.data | "   \(length) systems, \(map(.people // 0) | add) people, \(map(select(.kind == "intake")) | length) with an intake on the river"'
