#!/usr/bin/env bash
# Sage smoke test orchestrator.
# Usage:
#   ./run.sh                       # Tier 1 only (read-only)
#   ./run.sh acceptance            # Tier 1 + Tier 2 (acceptance)
#   ./run.sh destructive           # Tier 1 + Tier 2 + Tier 3 (full, opt-in)
#   ./run.sh all                   # same as destructive
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
TIER="${1:-read-only}"

# Reset tokens file at start
: > /tmp/smoke.tokens
rm -f /tmp/smoke.tokens.cookies

FAILED=()
run() {
  local name="$1"
  echo "===== $name ====="
  if ! "$HERE/${name}.sh"; then
    FAILED+=("$name")
  fi
}

# Tier 1 — read-only
run 01_health
run 02_auth
run 03_frontend_assets

# Tier 2 — acceptance (creates WS/KB/doc, cleans up)
if [[ "$TIER" == "acceptance" || "$TIER" == "destructive" || "$TIER" == "all" ]]; then
  run 04_workspaces_kb
  run 05_document_upload
  run 06_search
  run 07_chat_unified_rag
  run 08_chat_plain
  run 11_memory
  run 12_sage_mcp
fi

# Tier 3 — destructive opt-in (COS, MCP, real LLM, side effects)
if [[ "$TIER" == "destructive" || "$TIER" == "all" ]]; then
  run 09_cos
  run 10_mcp
fi

# Cleanup
if [[ -f /tmp/smoke.tokens ]]; then
  set -a
  # shellcheck disable=SC1090
  source /tmp/smoke.tokens
  set +a

  # Delete MCP server
  if [[ -n "${MCP_ID:-}" && -n "${MCP_ADMIN_PASSWORD:-}" ]]; then
    curl -sS -X DELETE "$API_BASE/api/v1/admin/mcp-servers/$MCP_ID" \
      -H "X-Admin-Password: $MCP_ADMIN_PASSWORD" >/dev/null 2>&1 && \
      log "cleanup: deleted MCP $MCP_ID"
  fi

  # Delete KB (and cascade documents)
  if [[ -n "${KB_ID:-}" && -n "${ACCESS_TOKEN:-}" ]]; then
    curl -sS -X DELETE "$API_BASE/api/v1/knowledge-bases/$KB_ID" \
      -H "Authorization: Bearer $ACCESS_TOKEN" >/dev/null 2>&1 && \
      log "cleanup: deleted KB $KB_ID"
  fi

  # Delete smoke user — no DELETE /users/{id} endpoint, leave a hint for manual SQL:
  if [[ -n "${SMOKE_USER:-}" ]]; then
    log "cleanup: smoke user '$SMOKE_USER' must be removed manually:"
    log "  DELETE FROM users WHERE username = '$SMOKE_USER';"
  fi

  rm -f /tmp/smoke.tokens /tmp/smoke.tokens.cookies /tmp/smoke.body /tmp/smoke.code /tmp/smoke-stream-*.txt /tmp/smoke-stream-*.hdr
fi

if (( ${#FAILED[@]} > 0 )); then
  echo
  echo "FAILED scenarios: ${FAILED[*]}"
  exit 1
fi
echo
echo "ALL TIER-$TIER SMOKE TESTS PASSED"
