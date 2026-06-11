#!/usr/bin/env bash
# Common helpers for Sage smoke tests.
# Source from each scenario script.
set -uo pipefail

# Configurable endpoints
export API_BASE="${API_BASE:-http://127.0.0.1:8888}"
export TS="${TS:-$(date +%s)}"
export SMOKE_USER="${SMOKE_USER:-smoke_${TS}}"
export SMOKE_PASS="${SMOKE_PASS:-Sm0ke-${TS}-Pass!}"
export LOG="${LOG:-/tmp/sage-smoke-${TS}.log}"
: > "$LOG"

# Tokens file (shared between scenarios in same run)
# The orchestrator (run.sh) resets this file at the start of the run.
export TOKENS_FILE="${TOKENS_FILE:-/tmp/smoke.tokens}"

# API admin password (read from systemd env file)
export MCP_ADMIN_PASSWORD="${MCP_ADMIN_PASSWORD:-$(sudo grep -E '^MCP_ADMIN_PASSWORD=' /etc/sage/sage.env 2>/dev/null | cut -d= -f2-)}"

log()  { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*" | tee -a "$LOG" ; }
fail() { log "FAIL: $*"; exit 1; }
ok()   { log "OK:   $*"; }

require_jq() { command -v jq >/dev/null || fail "jq not installed"; }

# api METHOD PATH [JSON_BODY] [BEARER_TOKEN]
# Writes status code to /tmp/smoke.code and body to /tmp/smoke.body
api() {
  local method="$1" path="$2" body="${3:-}" auth="${4:-}"
  local args=(-sS -o /tmp/smoke.body -w "%{http_code}" -X "$method" "$API_BASE$path" -H "Content-Type: application/json")
  [[ -n "$auth" ]] && args+=(-H "Authorization: Bearer $auth")
  [[ -n "$body" ]] && args+=(-d "$body")
  curl "${args[@]}" > /tmp/smoke.code
  CODE=$(cat /tmp/smoke.code)
  BODY=$(cat /tmp/smoke.body)
}

# api_upload METHOD PATH FILE_FIELD FILE_PATH [BEARER_TOKEN]
api_upload() {
  local method="$1" path="$2" field="$3" fpath="$4" auth="${5:-}"
  local args=(-sS -o /tmp/smoke.body -w "%{http_code}" -X "$method" "$API_BASE$path")
  [[ -n "$auth" ]] && args+=(-H "Authorization: Bearer $auth")
  args+=(-F "${field}=@${fpath}")
  curl "${args[@]}" > /tmp/smoke.code
  CODE=$(cat /tmp/smoke.code)
  BODY=$(cat /tmp/smoke.body)
}

# assert_status EXPECTED WHAT
assert_status() {
  local want="$1" what="$2"
  if [[ "$CODE" != "$want" ]]; then
    log "FAIL $what: expected $want, got $CODE"
    log "body: $(head -c 200 /tmp/smoke.body 2>/dev/null)"
    exit 1
  fi
  ok "$what: HTTP $want"
}

save_token() {
  echo "$1=$2" >> "$TOKENS_FILE"
}

# Load tokens directly into the current shell.
# Usage: load_tokens  (no arguments)
load_tokens() {
  if [[ -f "$TOKENS_FILE" ]]; then
    # shellcheck disable=SC1090
    source "$TOKENS_FILE"
  fi
}
