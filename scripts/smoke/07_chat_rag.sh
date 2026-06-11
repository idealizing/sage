#!/usr/bin/env bash
# Tier 2: KB-augmented chat — exercises the Citation construction in rag_api.py
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"
require_jq
load_tokens

log "scenario 07: KB chat (citation-path coverage)"

api POST /api/v1/chat-rag \
  "{\"message\":\"What is this document about?\",\"session_id\":\"rag-$TS\",\"knowledge_base_ids\":[\"$KB_ID\"],\"top_k\":3}" \
  "$ACCESS_TOKEN"
assert_status 200 "chat-rag"
ANS=$(echo "$BODY" | jq -r .answer)
[[ -n "$ANS" && "$ANS" != "null" ]] || fail "empty chat-rag answer: $BODY"
CITS=$(echo "$BODY" | jq -r '.citations | length // 0')
ok "chat-rag answer received (${ANS:0:80}...) with $CITS citation(s)"

# Save session id for cleanup / later use
RAG_SESSION=$(echo "$BODY" | jq -r .session_id)
[[ -n "$RAG_SESSION" && "$RAG_SESSION" != "null" ]] && save_token RAG_SESSION "$RAG_SESSION"
