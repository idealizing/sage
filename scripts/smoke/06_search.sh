#!/usr/bin/env bash
# Tier 2: hybrid search
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"
require_jq
load_tokens

log "scenario 06: hybrid search"

api POST /api/v1/rag/search/ \
  "{\"query\":\"smoke test document\",\"knowledge_base_ids\":[\"$KB_ID\"],\"top_k\":3}" \
  "$ACCESS_TOKEN"
assert_status 200 "hybrid search"
TOTAL=$(echo "$BODY" | jq -r '.total // (.results | length) // 0')
log "hybrid search returned $TOTAL chunks"
[[ "$TOTAL" -ge 1 ]] || fail "no chunks returned for smoke test query"
ok "hybrid search total=$TOTAL"

# Search health
api GET /api/v1/rag/search/health
assert_status 200 "search health"
ok "search health: $(echo "$BODY" | jq -c .)"
