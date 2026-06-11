#!/usr/bin/env bash
# Tier 3 (destructive opt-in): MCP server config
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"
require_jq

log "scenario 10: MCP admin"

[[ -n "${MCP_ADMIN_PASSWORD:-}" ]] || fail "MCP_ADMIN_PASSWORD not set (source from /etc/sage/sage.env)"

# Create (OpenAPI declares 200, not 201)
api POST /api/v1/admin/mcp-servers \
  "{\"name\":\"smoke-mcp-$TS\",\"transport_type\":\"stdio\",\"command\":\"echo\",\"args\":[\"smoke-$TS\"]}"
# Override auth: this endpoint uses X-Admin-Password, not Bearer
# (We re-curl to set the right header)
CODE=$(curl -sS -o /tmp/smoke.body -w "%{http_code}" \
  -X POST "$API_BASE/api/v1/admin/mcp-servers" \
  -H "X-Admin-Password: $MCP_ADMIN_PASSWORD" \
  -H "Content-Type: application/json" \
  -d "{\"name\":\"smoke-mcp-$TS\",\"transport_type\":\"stdio\",\"command\":\"echo\",\"args\":[\"smoke-$TS\"]}")
BODY=$(cat /tmp/smoke.body)
assert_status 200 "create MCP server"
MCP_ID=$(echo "$BODY" | jq -r .id)
[[ -n "$MCP_ID" && "$MCP_ID" != "null" ]] || fail "no MCP id: $BODY"
save_token MCP_ID "$MCP_ID"
ok "MCP server id=$MCP_ID"

# List
CODE=$(curl -sS -o /tmp/smoke.body -w "%{http_code}" \
  -X GET "$API_BASE/api/v1/admin/mcp-servers" \
  -H "X-Admin-Password: $MCP_ADMIN_PASSWORD")
BODY=$(cat /tmp/smoke.body)
assert_status 200 "list MCP servers"
ok "MCP list has $(echo "$BODY" | jq 'length') entries"
