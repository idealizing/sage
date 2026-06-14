---
name: sage-screenshot-capability
description: This skill should be used when the user asks to "截取网页截图", "验证前端 bug", "检查线上页面", "复现浏览器交互问题", "收集页面 diagnostics", or needs Playwright screenshots and browser evidence for the /data/sage project.
---

# Sage Screenshot Capability

Use the bundled Playwright script to collect reproducible browser evidence for frontend and production-website investigations.

## Workflow

1. Confirm the target URL and the interaction to inspect.
2. Run `scripts/capture.js` with Node Playwright from `/data/sage/frontend/node_modules`.
3. Inspect `diagnostics.json` before drawing conclusions from screenshots alone.
4. Report screenshot paths, browser errors, failed requests, and relevant DOM counts.
5. Keep generated evidence under `/data/sage/artifacts/screenshots/` unless the user requests another location.

## Run A Capture

Run a page-only capture:

```bash
NODE_PATH=/data/sage/frontend/node_modules \
node /data/.claude/skills/sage-screenshot-capability/scripts/capture.js \
  --url "https://example.com"
```

Run a capture with one browser interaction:

```bash
NODE_PATH=/data/sage/frontend/node_modules \
node /data/.claude/skills/sage-screenshot-capability/scripts/capture.js \
  --url "https://example.com" \
  --selector "#login-button" \
  --wait-ms 3000
```

Useful options:

- `--out <dir>`: choose the output directory.
- `--selector <css>`: click the first matching visible element.
- `--wait-ms <number>`: wait after the interaction before the final capture.
- `--full-page`: capture the entire document instead of the viewport.
- `--width <number>` and `--height <number>`: override the default `1440x900` viewport.
- `--help`: print all options.

The script always writes:

- `01-initial-load.png`
- `02-after-action.png` or `02-no-action.png`
- `03-after-wait.png`
- `diagnostics.json`

## Evidence Rules

- Treat DOM counts and browser diagnostics as stronger evidence than visual appearance alone.
- Check `pageErrors`, `requestFailures`, and console errors for every run.
- Compare initial, post-action, and final DOM summaries to identify asynchronous changes.
- Record exact selectors and URLs used so the result can be reproduced.
- Avoid entering real credentials or other secrets unless the user explicitly provides and authorizes them.

## Environment Details

Read `references/environment.md` when browser startup, module resolution, or known production-network behavior needs investigation.
