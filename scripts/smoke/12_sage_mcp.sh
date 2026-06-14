#!/usr/bin/env bash
# Tier 2 acceptance (Tier 3 in run.sh if marked): Sage MCP Server end-to-end.
#
# What it covers:
#   1. Create a workspace + KB (reusing 04_workspaces_kb.sh flow)
#   2. POST /api/v1/sage-mcp/agents → 201
#   3. POST /api/v1/sage-mcp/agents/{id}/keys → 201, capture plaintext
#   4. Connect to /mcp with the SDK and call list_knowledge_bases,
#      save_memory, list_memories, delete_memory
#   5. GET /api/v1/sage-mcp/agents/{id}/keys → see prefix only (no plaintext)
#   6. DELETE /api/v1/sage-mcp/keys/{id} → 204; subsequent SDK call is rejected
#
# Reuses the same smoke user/workspace that 04_workspaces_kb.sh created.
# Re-uses `_lib.sh` for `api`, `log`, `fail`, `ok`, `load_tokens`.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"
require_jq

log "scenario 12: Sage MCP Server end-to-end"
load_tokens

# 0. Create a fresh workspace for this scenario. (We can't reuse the prior
# scenario's WS_ID because that workspace belongs to a different smoke user
# from an earlier run, and our user isn't a member.)
api POST /api/v1/workspaces \
    "{\"name\":\"smoke-mcp-${TS}\",\"slug\":\"smoke-mcp-${TS}\"}" \
    "$ACCESS_TOKEN"
assert_status 201 "create workspace for mcp smoke"
WS_ID=$(echo "$BODY" | jq -r '.id')
log "WS_ID=$WS_ID"
[[ "$WS_ID" != "null" && -n "$WS_ID" ]] || fail "no workspace id returned"

# 1. Create an Agent
AGENT_NAME="smoke-mcp-agent-${TS}"
api POST /api/v1/sage-mcp/agents \
    "{\"name\":\"$AGENT_NAME\",\"workspace_id\":\"$WS_ID\",\"description\":\"smoke test agent\"}" \
    "$ACCESS_TOKEN"
assert_status 201 "create agent"
AGENT_ID=$(echo "$BODY" | jq -r '.id')
log "AGENT_ID=$AGENT_ID"
[[ "$AGENT_ID" != "null" && -n "$AGENT_ID" ]] || fail "no agent id returned"

# 2. Issue a key
api POST "/api/v1/sage-mcp/agents/$AGENT_ID/keys" \
    '{"name":"smoke-mcp-key"}' \
    "$ACCESS_TOKEN"
assert_status 201 "create key"
PLAINTEXT=$(echo "$BODY" | jq -r '.plaintext')
KEY_PREFIX=$(echo "$BODY" | jq -r '.key_prefix')
log "got key prefix=$KEY_PREFIX"
[[ "$PLAINTEXT" == sage_* ]] || fail "key does not start with sage_"

# 3. Connect to /mcp via the SDK. Run a tiny Python shim.
#    We use the in-process uvicorn pattern via the sage venv.
MCP_SMOKE_OUTPUT=$(/data/sage/backend/.venv/bin/python - "$PLAINTEXT" <<'PY' 2>&1
import asyncio
import sys
import os

# Use the same DB / settings as the running service.
# We do NOT need to create our own app — we just need a transport client.

os.chdir("/data/sage/backend")
from mcp.client.streamable_http import streamablehttp_client
from mcp import ClientSession

API = os.environ.get("API_BASE", "http://127.0.0.1:8888")
plaintext = sys.argv[1]

async def main():
    async with streamablehttp_client(
        f"{API}/mcp",
        headers={"Authorization": f"Bearer {plaintext}"},
    ) as (read, write, _):
        async with ClientSession(read, write) as s:
            await s.initialize()
            tools = (await s.list_tools()).tools
            names = sorted(t.name for t in tools)
            assert names == [
                "delete_memory", "get_document", "get_document_chunks",
                "list_knowledge_bases", "list_memories", "save_memory",
                "search_knowledge", "search_memory",
            ], f"unexpected tools: {names}"
            print("tools_ok")

            # list_knowledge_bases — empty since agent has no KBs
            r = await s.call_tool("list_knowledge_bases", {})
            kbs = r.structuredContent["result"]
            assert isinstance(kbs, list), f"expected list, got {type(kbs)}"
            print("list_kbs_ok")

            # save_memory
            r = await s.call_tool(
                "save_memory",
                {"content": "smoke test memory from MCP", "memory_type": "fact", "confidence": 0.95},
            )
            key = r.structuredContent["result"]
            assert isinstance(key, str) and len(key) == 36, f"bad key: {key!r}"
            print(f"save_memory_ok key={key}")

            # list_memories
            r = await s.call_tool("list_memories", {})
            records = r.structuredContent["result"]
            assert any(r["content"] == "smoke test memory from MCP" for r in records), \
                "saved memory not visible in list_memories"
            print("list_memories_ok")

            # delete_memory
            r = await s.call_tool("delete_memory", {"key": key})
            assert "deleted" in r.structuredContent["result"]
            print("delete_memory_ok")

asyncio.run(main())
PY
)
echo "$MCP_SMOKE_OUTPUT" | tee -a "$LOG"
echo "$MCP_SMOKE_OUTPUT" | grep -q "tools_ok"   || fail "MCP SDK tools listing failed"
echo "$MCP_SMOKE_OUTPUT" | grep -q "list_kbs_ok" || fail "MCP list_knowledge_bases failed"
echo "$MCP_SMOKE_OUTPUT" | grep -q "save_memory_ok" || fail "MCP save_memory failed"
echo "$MCP_SMOKE_OUTPUT" | grep -q "list_memories_ok" || fail "MCP list_memories failed"
echo "$MCP_SMOKE_OUTPUT" | grep -q "delete_memory_ok" || fail "MCP delete_memory failed"
ok "MCP end-to-end SDK round-trip"

# 4. List keys — confirm plaintext is NOT echoed
api GET "/api/v1/sage-mcp/agents/$AGENT_ID/keys" "" "$ACCESS_TOKEN"
assert_status 200 "list keys"
KEY_COUNT=$(echo "$BODY" | jq 'length')
[[ "$KEY_COUNT" -ge 1 ]] || fail "expected ≥1 key, got $KEY_COUNT"
# None of the entries should have a 'plaintext' field
HAS_PLAINTEXT=$(echo "$BODY" | jq '[.[] | select(.plaintext != null)] | length')
[[ "$HAS_PLAINTEXT" == "0" ]] || fail "plaintext leaked in list_keys response"
ok "list_keys: $KEY_COUNT key(s), no plaintext leaked"

# 5. Revoke + verify the SDK call is rejected
KEY_ID=$(echo "$BODY" | jq -r '.[0].id')
api DELETE "/api/v1/sage-mcp/keys/$KEY_ID" "" "$ACCESS_TOKEN"
assert_status 204 "revoke key"

MCP_REVOKED_OUTPUT=$(/data/sage/backend/.venv/bin/python - "$PLAINTEXT" <<'PY' 2>&1
import asyncio
import os
import sys
os.chdir("/data/sage/backend")
from mcp.client.streamable_http import streamablehttp_client
from mcp import ClientSession

API = os.environ.get("API_BASE", "http://127.0.0.1:8888")
plaintext = sys.argv[1]

async def main():
    async with streamablehttp_client(
        f"{API}/mcp",
        headers={"Authorization": f"Bearer {plaintext}"},
    ) as (read, write, _):
        async with ClientSession(read, write) as s:
            await s.initialize()
            tools = (await s.list_tools()).tools
    # If we got here, the revoked key was accepted — fail.
    print("REVOKED_KEY_STILL_ACCEPTED")

asyncio.run(main())
PY
)
if echo "$MCP_REVOKED_OUTPUT" | grep -q "REVOKED_KEY_STILL_ACCEPTED"; then
    fail "revoked key was accepted by /mcp"
fi
ok "revoked key rejected by /mcp"

# 6. Confirm /api/v1/rag/search still works (no regression on existing chat path)
api POST /api/v1/rag/search/ \
    "{\"query\":\"smoke test\",\"knowledge_base_ids\":[\"00000000-0000-0000-0000-000000000099\"]}" \
    "$ACCESS_TOKEN"
# 200 (empty results) or 403 (no access) both prove the route is alive.
[[ "$CODE" == "200" || "$CODE" == "403" ]] || fail "search regressed: $CODE"
ok "rag search endpoint alive: HTTP $CODE"

log "scenario 12 PASS"
ok "Sage MCP Server end-to-end"
