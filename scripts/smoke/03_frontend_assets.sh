#!/usr/bin/env bash
# Tier 1: verify production frontend at https://lizhiqi.site/sage/
# Uses direct curl because the production URL is not $API_BASE.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/_lib.sh"

log "scenario 03: frontend assets at https://lizhiqi.site/sage/"

ROOT_CODE=$(curl -sS -o /tmp/smoke.body -w "%{http_code}" https://lizhiqi.site/sage/)
[[ "$ROOT_CODE" == "200" ]] || fail "/sage/ HTTP $ROOT_CODE"
ok "/sage/: HTTP 200"

# Hashed JS asset
ASSET=$(curl -s https://lizhiqi.site/sage/ | grep -oE '/sage/assets/[^"]+\.js' | head -1)
[[ -n "$ASSET" ]] || fail "no hashed JS asset in index.html"
ASSET_CODE=$(curl -sSI "https://lizhiqi.site${ASSET}" | head -1 | awk '{print $2}')
[[ "$ASSET_CODE" == "200" ]] || fail "asset $ASSET HTTP $ASSET_CODE"
ok "asset $ASSET: HTTP 200"

# CSS asset (if present)
CSS_ASSET=$(curl -s https://lizhiqi.site/sage/ | grep -oE '/sage/assets/[^"]+\.css' | head -1)
if [[ -n "$CSS_ASSET" ]]; then
  CSS_CODE=$(curl -sSI "https://lizhiqi.site${CSS_ASSET}" | head -1 | awk '{print $2}')
  [[ "$CSS_CODE" == "200" ]] || fail "asset $CSS_ASSET HTTP $CSS_CODE"
  ok "asset $CSS_ASSET: HTTP 200"
fi
