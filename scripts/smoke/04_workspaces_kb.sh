#!/usr/bin/env bash
# Tier 2: create a fresh workspace + knowledge base for downstream scenarios
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"
require_jq
load_tokens

log "scenario 04: workspace + KB"

# Create fresh workspace
api POST /api/v1/workspaces \
  "{\"name\":\"smoke-ws-$TS\",\"slug\":\"smoke-$TS\"}" "$ACCESS_TOKEN"
assert_status 201 "create workspace"
WS_ID=$(echo "$BODY" | jq -r .id)
[[ -n "$WS_ID" && "$WS_ID" != "null" ]] || fail "no ws id: $BODY"
save_token WS_ID "$WS_ID"
ok "WS_ID=$WS_ID"

# Create knowledge base in this workspace
api POST "/api/v1/knowledge-bases/workspaces/$WS_ID/knowledge-bases" \
  "{\"name\":\"smoke-kb-$TS\",\"description\":\"smoke test KB\"}" "$ACCESS_TOKEN"
assert_status 201 "create KB"
KB_ID=$(echo "$BODY" | jq -r .id)
[[ -n "$KB_ID" && "$KB_ID" != "null" ]] || fail "no kb id: $BODY"
save_token KB_ID "$KB_ID"
ok "KB_ID=$KB_ID"

# Sanity: list WS members
api GET "/api/v1/workspaces/$WS_ID/members" "" "$ACCESS_TOKEN"
assert_status 200 "list WS members"
ok "WS has $(echo "$BODY" | jq 'length') member(s)"
