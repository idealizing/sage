#!/usr/bin/env bash
# Tier 1: register + login + /me
# Note: refresh_token is set as HttpOnly cookie; we capture it via curl -c
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"
require_jq

log "scenario 02: auth (user=$SMOKE_USER)"
COOKIE_JAR="$TOKENS_FILE.cookies"
rm -f "$COOKIE_JAR"

# Register
api POST /api/v1/auth/register \
  "{\"username\":\"$SMOKE_USER\",\"password\":\"$SMOKE_PASS\",\"display_name\":\"Smoke $TS\"}"
assert_status 201 "register"
USER_ID=$(echo "$BODY" | jq -r .id)
[[ -n "$USER_ID" && "$USER_ID" != "null" ]] || fail "no user id in response: $BODY"

# Login (capture refresh_token cookie)
LOGIN_RESP=$(curl -sS -c "$COOKIE_JAR" -X POST "$API_BASE/api/v1/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"username\":\"$SMOKE_USER\",\"password\":\"$SMOKE_PASS\"}")
LOGIN_CODE=$(curl -sS -c "$COOKIE_JAR" -o /dev/null -w "%{http_code}" \
  -X POST "$API_BASE/api/v1/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"username\":\"$SMOKE_USER\",\"password\":\"$SMOKE_PASS\"}")
[[ "$LOGIN_CODE" == "200" ]] || fail "login second-call: HTTP $LOGIN_CODE (probably bad creds)"
ACCESS_TOKEN=$(echo "$LOGIN_RESP" | jq -r .access_token)
[[ -n "$ACCESS_TOKEN" && "$ACCESS_TOKEN" != "null" ]] || fail "no access_token"
ok "login: HTTP 200, access_token len=${#ACCESS_TOKEN}"

# refresh_token is in the cookie jar (HttpOnly, not in body)
if grep -q 'refresh_token' "$COOKIE_JAR" 2>/dev/null; then
  ok "refresh_token cookie captured"
else
  log "WARN: refresh_token cookie not in jar (may not affect downstream tests)"
fi

# /me authenticated
api GET /api/v1/auth/me "" "$ACCESS_TOKEN"
assert_status 200 "/me authenticated"
ME_ID=$(echo "$BODY" | jq -r .id)
[[ "$ME_ID" == "$USER_ID" ]] || fail "user id mismatch: $ME_ID vs $USER_ID"

# Persist for downstream scenarios
save_token ACCESS_TOKEN "$ACCESS_TOKEN"
save_token SMOKE_USER "$SMOKE_USER"
save_token SMOKE_PASS "$SMOKE_PASS"
save_token USER_ID "$USER_ID"
ok "tokens saved to $TOKENS_FILE"
