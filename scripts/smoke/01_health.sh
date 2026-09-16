#!/usr/bin/env bash
# Tier 1: root health + unauthed /me challenge + OpenAPI surface
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"
require_jq

log "scenario 01: health"

api GET /
assert_status 200 "root health"
echo "$BODY" | jq -e '.status == "online"' >/dev/null || fail "status not online"
echo "$BODY" | jq -e '.version' >/dev/null || fail "no version field"

api GET /api/v1/auth/me
assert_status 401 "unauthed /me"

api GET /openapi.json
assert_status 200 "openapi.json"
echo "$BODY" | jq -e '.paths | length > 0' >/dev/null || fail "no paths in openapi"
echo "$BODY" | jq -e '.paths["/api/v1/knowledge/documents"].post' >/dev/null \
  || fail "running API does not expose the personal-knowledge release"
echo "$BODY" | jq -e \
  '.components.schemas.ChatRequest.properties | keys == ["images", "message", "session_id"]' \
  >/dev/null || fail "running chat contract does not match the frontend"
PATH_COUNT=$(echo "$BODY" | jq '.paths | length')
OPS_COUNT=$(echo "$BODY" | jq '[.paths | to_entries[] | .value | keys[]] | length')
ok "OpenAPI surface: $PATH_COUNT paths, $OPS_COUNT operations"

api GET /api/v1/knowledge/documents
assert_status 401 "personal documents require authentication (route exists)"
