#!/usr/bin/env bash
# Tier 3 (destructive opt-in): COS upload
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"
require_jq
load_tokens

log "scenario 09: COS upload"

# 1x1 transparent PNG
TMP=/tmp/smoke-$TS.png
base64 -d > "$TMP" <<<'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkAAIAAAoAAv/lxKUAAAAASUVORK5CYII='

api_upload POST /api/v1/oss/upload file "$TMP" "$ACCESS_TOKEN"
assert_status 200 "OSS upload"
URL=$(echo "$BODY" | jq -r '.data.url // .url // ""')
[[ "$URL" == https*://* ]] || fail "no https URL in response: $BODY"
ok "OSS object: $URL"
save_token COS_URL "$URL"
