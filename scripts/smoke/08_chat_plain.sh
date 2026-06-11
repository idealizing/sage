#!/usr/bin/env bash
# Tier 2: plain (non-RAG) chat — both non-streaming and SSE streaming
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"
require_jq
load_tokens

log "scenario 08: plain chat (non-streaming + SSE)"

# Non-streaming
api POST /api/v1/chat/completions \
  "{\"message\":\"say pong and nothing else\",\"session_id\":\"plain-$TS\"}" \
  "$ACCESS_TOKEN"
assert_status 200 "chat/completions"
ANS=$(echo "$BODY" | jq -r .answer)
[[ -n "$ANS" && "$ANS" != "null" ]] || fail "empty chat answer: $BODY"
ok "non-streaming answer: ${ANS:0:80}..."

# Streaming (SSE)
log "opening SSE stream"
OUT_FILE=/tmp/smoke-stream-$TS.txt
HDR_FILE=/tmp/smoke-stream-$TS.hdr
timeout 90 curl -sN \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -H "Accept: text/event-stream" \
  -X POST "$API_BASE/api/v1/chat/completions/stream" \
  -d "{\"message\":\"count 1 2 3\",\"session_id\":\"stream-$TS\"}" \
  -D "$HDR_FILE" -o "$OUT_FILE" || fail "SSE curl exit non-zero"

grep -i '^content-type: text/event-stream' "$HDR_FILE" >/dev/null \
  || fail "Content-Type is not text/event-stream"
ok "Content-Type is text/event-stream"

grep -q '^data: ' "$OUT_FILE" || fail "no SSE data frames"
DATA_FRAMES=$(grep -c '^data: ' "$OUT_FILE")
ok "received $DATA_FRAMES data frames"
[[ "$DATA_FRAMES" -ge 1 ]] || fail "no data frames"
