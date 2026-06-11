#!/usr/bin/env bash
# Tier 2: upload a document and poll worker until ready
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"
require_jq
load_tokens

log "scenario 05: document upload + worker polling"

# Generate a small text file
TMP=/tmp/smoke-$TS.txt
cat > "$TMP" <<EOF
Sage smoke test document generated at $TS.
This file validates the upload -> worker -> chunk -> embed pipeline.
EOF

# Upload
api_upload POST "/api/v1/documents/knowledge-bases/$KB_ID/documents" file "$TMP" "$ACCESS_TOKEN"
assert_status 202 "upload document"
DOC_ID=$(echo "$BODY" | jq -r '.document_id // .id // ""')
JOB_ID=$(echo "$BODY" | jq -r '.job_id // ""')
[[ -n "$DOC_ID" && "$DOC_ID" != "null" ]] || fail "no document_id in upload response: $BODY"
save_token DOC_ID "$DOC_ID"
[[ -n "$JOB_ID" && "$JOB_ID" != "null" ]] && save_token JOB_ID "$JOB_ID"
ok "DOC_ID=$DOC_ID JOB_ID=$JOB_ID"

# Poll for ready (60s budget)
for i in $(seq 1 30); do
  api GET "/api/v1/documents/$DOC_ID" "" "$ACCESS_TOKEN"
  [[ "$CODE" == "200" ]] || fail "doc status poll: HTTP $CODE body=$BODY"
  STATUS=$(echo "$BODY" | jq -r '.status // "unknown"')
  JOB=$(echo "$BODY" | jq -r '.job_status // .status // "unknown"')
  CHUNKS=$(echo "$BODY" | jq -r '.chunks // .chunk_count // 0')
  log "poll #$i: doc=$STATUS job=$JOB chunks=$CHUNKS"
  if [[ "$STATUS" == "ready" || "$JOB" == "completed" ]]; then
    ok "ingested after $i polls"
    exit 0
  fi
  if [[ "$STATUS" == "failed" || "$JOB" == "failed" ]]; then
    fail "ingestion failed: $BODY"
  fi
  sleep 2
done
fail "timed out waiting for ingestion (60s)"
