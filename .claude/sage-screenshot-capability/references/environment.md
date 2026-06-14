# Sage Screenshot Environment

## Installed Components

- Node Playwright: `/data/sage/frontend/node_modules/playwright`
- Chromium executable: `/home/ubuntu/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome`
- Default evidence directory: `/data/sage/artifacts/screenshots/`

Set `NODE_PATH=/data/sage/frontend/node_modules` because the bundled script is outside the frontend package directory.

Pass the installed Chromium path explicitly. In this environment, Playwright's default headless-shell executable is not installed.

## Known Production-Network Behavior

On `lizhiqi.site`, previously observed failures include:

- `cdn.jsdelivr.net` requests blocked with `net::ERR_BLOCKED_BY_ORB`, affecting highlight.js.
- Historical COS image URLs under `agent-assets-1306845724.cos.ap-shanghai.myqcloud.com` failing after signatures expire.

Re-check these observations in each new run. Do not assume they remain current.

## Investigation Notes

- A visually single modal may represent multiple perfectly overlapping DOM nodes. Inspect modal counts in `diagnostics.json`.
- A successful screenshot does not prove that all resources loaded. Inspect failed requests and console output.
- Use a dedicated test account for authenticated flows.
