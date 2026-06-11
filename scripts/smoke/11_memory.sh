#!/usr/bin/env bash
# Tier 2: memory visualisation
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"
require_jq
load_tokens

log "scenario 11: memory viz"

api GET /api/v1/memory-viz/stats "" "$ACCESS_TOKEN"
assert_status 200 "memory stats"
TOTAL=$(echo "$BODY" | jq -r .total)
log "memory total: $TOTAL"
ok "memory stats: $(echo "$BODY" | jq -c .)"

api GET /api/v1/memory-viz/visualize "" "$ACCESS_TOKEN"
assert_status 200 "memory visualize"
log "visualize: $(echo "$BODY" | jq -c . | head -c 200)"

api GET /api/v1/memory-viz/graph "" "$ACCESS_TOKEN"
assert_status 200 "memory graph"
ok "memory graph OK"
