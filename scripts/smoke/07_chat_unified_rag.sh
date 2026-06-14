#!/usr/bin/env bash
# Tier 2: Unified chat with Agent-decided RAG.
# Verifies that when knowledge_base_ids is provided, the Agent's
# search_knowledge_base Tool is called and citations come back via the
# dedicated `citations` SSE event (NOT from tool_end parsing).
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"
require_jq
load_tokens

log "scenario 07: unified Chat — Agent RAG with citations"

# Read KB_ID from previous step
source "$TOKENS_FILE"
[[ -n "${KB_ID:-}" ]] || fail "missing KB_ID in tokens"

# Fresh session UUID (per v2 model: client-generated, server stores directly)
SID="$(cd /data/sage/backend && .venv/bin/python -c 'import uuid; print(uuid.uuid4())')"
WS_ID="${WS_ID:-}"

MSG="请调用 search_knowledge_base 工具,在知识库中查找 'Sage 烟雾测试' 的核心关键词,并引用来源回答。"

log "POST /chat/completions/stream (workspace_id=$WS_ID, kb_ids=$KB_ID)"
RESP=$(mktemp)
CODE=$(curl -sS -o "$RESP" -w "%{http_code}" -X POST "$API_BASE/api/v1/chat/completions/stream" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  --max-time 60 \
  -d "$(jq -nc \
    --arg msg "$MSG" \
    --arg sid "$SID" \
    --arg ws "$WS_ID" \
    --arg kb "$KB_ID" \
    '{message: $msg, session_id: $sid, workspace_id: $ws, knowledge_base_ids: [$kb]}')")
[[ "$CODE" == "200" ]] || { log "FAIL: HTTP $CODE"; cat "$RESP"; exit 1; }

# Inspect SSE stream
TOOL_STARTED=$(grep -c '"tool_start".*"search_knowledge_base"' "$RESP" || true)
TOOL_ENDED=$(grep -c '"tool_end".*"search_knowledge_base"' "$RESP" || true)
CITATION_EVENT=$(grep -c '"citations"' "$RESP" || true)
TOKEN_COUNT=$(grep -c '"type": "token"' "$RESP" || true)
HAS_DONE=$(grep -c '\[DONE\]' "$RESP" || true)

log "tool_start(search_knowledge_base)=$TOOL_STARTED"
log "tool_end(search_knowledge_base)=$TOOL_ENDED"
log "citations_events=$CITATION_EVENT"
log "token_events=$TOKEN_COUNT"
log "DONE_present=$HAS_DONE"

[[ "$TOOL_STARTED" -ge 1 ]] || fail "Agent did not invoke search_knowledge_base Tool"
[[ "$TOOL_ENDED" -ge 1 ]] || fail "Tool did not finish"
[[ "$CITATION_EVENT" -ge 1 ]] || fail "No citations event emitted"
[[ "$TOKEN_COUNT" -ge 1 ]] || fail "No token events emitted"
[[ "$HAS_DONE" -ge 1 ]] || fail "Stream did not close with [DONE]"

ok "unified Chat: Tool called, citations emitted, stream closed cleanly"

# Verify citations event has structured fields
if ! grep -q '"chunk_id"' "$RESP"; then
  fail "citations event missing chunk_id field"
fi
ok "citations event has chunk_id"

# Verify session message persisted to chat_messages
log "chat_messages rows for session=$SID:"
(cd /data/sage/backend && .venv/bin/python <<PYEOF
from sage.core.database import pool
import asyncio
async def main():
    await pool.open(); await pool.wait()
    async with pool.connection() as conn:
        r = await conn.execute(
            "SELECT COUNT(*) FROM chat_messages WHERE session_id::text = %s",
            ("$SID",)
        )
        n = (await r.fetchone())[0]
        print(n)
    await pool.close()
asyncio.run(main())
PYEOF
) | tail -1 > /tmp/_smoke_count.txt
COUNT=$(cat /tmp/_smoke_count.txt)
log "  -> $COUNT rows"
[[ "$COUNT" -ge 2 ]] || fail "Expected ≥2 messages (user+assistant) persisted, got $COUNT"
ok "user + assistant messages persisted to chat_messages"

rm -f "$RESP"
ok "scenario 07 PASS"