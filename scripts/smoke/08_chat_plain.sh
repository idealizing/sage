#!/usr/bin/env bash
# Tier 2: plain (non-RAG) chat — SSE streaming only
# (non-streaming /chat/completions was removed in v2; everything goes through
# /chat/completions/stream).
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"
require_jq
load_tokens

log "scenario 08: plain Chat stream (no KB scope, no RAG Tool call expected)"

# Build a UUID-shaped session id (per v2 model)
SID_PLAIN="$(cd /data/sage/backend && .venv/bin/python -c 'import uuid; print(uuid.uuid4())')"
WS_ID="${WS_ID:-}"

OUT_FILE=/tmp/smoke-stream-$TS.txt
HDR_FILE=/tmp/smoke-stream-$TS.hdr
timeout 90 curl -sN \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -H "Accept: text/event-stream" \
  -X POST "$API_BASE/api/v1/chat/completions/stream" \
  -d "$(jq -nc --arg sid "$SID_PLAIN" --arg ws "$WS_ID" '{message: "count 1 2 3", session_id: $sid, workspace_id: $ws}')" \
  -D "$HDR_FILE" -o "$OUT_FILE" || fail "SSE curl exit non-zero"

grep -i '^content-type: text/event-stream' "$HDR_FILE" >/dev/null \
  || fail "Content-Type is not text/event-stream"
ok "Content-Type is text/event-stream"

grep -q '^data: ' "$OUT_FILE" || fail "no SSE data frames"
DATA_FRAMES=$(grep -c '^data: ' "$OUT_FILE")
ok "received $DATA_FRAMES data frames"
[[ "$DATA_FRAMES" -ge 1 ]] || fail "no data frames"

# Plain chat should NOT call search_knowledge_base (Agent decides)
TOOL_CALL=$(grep -c '"tool":"search_knowledge_base"' "$OUT_FILE" || true)
log "search_knowledge_base Tool invocations: $TOOL_CALL"
# Note: we don't fail if called — agent may decide to. We just log.

# Citations event only emitted when RAG actually returned hits
HAS_CITATIONS=$(grep -c '"type":"citations"' "$OUT_FILE" || true)
log "citations_events: $HAS_CITATIONS"

ok "scenario 08 PASS"
