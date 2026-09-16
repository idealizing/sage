#!/usr/bin/env bash
# Tier 2: personal memory lifecycle
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"
require_jq
load_tokens

log "scenario 11: memory lifecycle"

api POST /api/v1/memories \
  '{"content":"smoke lifecycle memory","type":"fact","confidence":0.9}' \
  "$ACCESS_TOKEN"
assert_status 201 "create memory"
MEMORY_KEY=$(echo "$BODY" | jq -r .key)
[[ -n "$MEMORY_KEY" && "$MEMORY_KEY" != "null" ]] || fail "missing memory key"

api GET /api/v1/memories "" "$ACCESS_TOKEN"
assert_status 200 "list memories"
echo "$BODY" | jq -e --arg key "$MEMORY_KEY" '.items[] | select(.key == $key)' >/dev/null \
  || fail "created memory is missing from list"

api DELETE "/api/v1/memories/$MEMORY_KEY" "" "$ACCESS_TOKEN"
assert_status 204 "delete memory"
ok "memory lifecycle OK"
