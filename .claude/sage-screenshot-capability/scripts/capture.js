#!/usr/bin/env node

const fs = require("node:fs/promises");
const path = require("node:path");
const process = require("node:process");
const { chromium } = require("playwright");

const DEFAULT_CHROMIUM =
  "/home/ubuntu/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome";
const DEFAULT_OUTPUT_ROOT = "/data/sage/artifacts/screenshots";

function usage() {
  console.log(`Usage:
  capture.js --url <url> [options]

Options:
  --out <dir>         Output directory (default: timestamped directory)
  --selector <css>    Click the first matching visible element
  --wait-ms <number>  Wait after action before final capture (default: 3000)
  --width <number>    Viewport width (default: 1440)
  --height <number>   Viewport height (default: 900)
  --full-page         Capture the full document
  --help              Show this help

Environment:
  CHROMIUM_PATH       Override the Chromium executable path
`);
}

function parseArgs(argv) {
  const options = {
    waitMs: 3000,
    width: 1440,
    height: 900,
    fullPage: false,
  };

  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index];
    if (arg === "--help") {
      options.help = true;
    } else if (arg === "--full-page") {
      options.fullPage = true;
    } else if (
      ["--url", "--out", "--selector", "--wait-ms", "--width", "--height"].includes(arg)
    ) {
      const value = argv[index + 1];
      if (value === undefined) {
        throw new Error(`Missing value for ${arg}`);
      }
      index += 1;
      const key = {
        "--url": "url",
        "--out": "out",
        "--selector": "selector",
        "--wait-ms": "waitMs",
        "--width": "width",
        "--height": "height",
      }[arg];
      options[key] = ["waitMs", "width", "height"].includes(key)
        ? Number(value)
        : value;
    } else {
      throw new Error(`Unknown option: ${arg}`);
    }
  }

  for (const key of ["waitMs", "width", "height"]) {
    if (!Number.isFinite(options[key]) || options[key] < 0) {
      throw new Error(`Invalid numeric value for ${key}`);
    }
  }

  return options;
}

function timestamp() {
  return new Date().toISOString().replace(/[:.]/g, "-");
}

async function summarize(page) {
  return page.evaluate(() => {
    const visible = (element) => {
      const style = window.getComputedStyle(element);
      const rect = element.getBoundingClientRect();
      return (
        style.display !== "none" &&
        style.visibility !== "hidden" &&
        Number(style.opacity) !== 0 &&
        rect.width > 0 &&
        rect.height > 0
      );
    };

    const describe = (element) => ({
      tag: element.tagName.toLowerCase(),
      id: element.id || null,
      classes: Array.from(element.classList).slice(0, 8),
      text: (element.innerText || element.getAttribute("aria-label") || "")
        .trim()
        .replace(/\s+/g, " ")
        .slice(0, 240),
    });

    const modalElements = Array.from(
      document.querySelectorAll(
        '[role="dialog"], dialog, .modal, .modal-overlay, .sage-modal-overlay'
      )
    );
    const buttons = Array.from(
      document.querySelectorAll('button, [role="button"], input[type="button"], input[type="submit"]')
    );
    const brokenImages = Array.from(document.images)
      .filter((image) => image.complete && image.naturalWidth === 0)
      .map((image) => image.currentSrc || image.src)
      .slice(0, 50);

    return {
      capturedAt: new Date().toISOString(),
      url: location.href,
      title: document.title,
      readyState: document.readyState,
      bodyText: (document.body?.innerText || "").replace(/\s+/g, " ").slice(0, 4000),
      documentSize: {
        width: document.documentElement.scrollWidth,
        height: document.documentElement.scrollHeight,
      },
      modalCount: modalElements.length,
      visibleModalCount: modalElements.filter(visible).length,
      modals: modalElements.slice(0, 30).map(describe),
      visibleButtons: buttons.filter(visible).slice(0, 50).map(describe),
      brokenImages,
    };
  });
}

async function main() {
  let options;
  try {
    options = parseArgs(process.argv.slice(2));
  } catch (error) {
    console.error(error.message);
    usage();
    process.exitCode = 2;
    return;
  }

  if (options.help) {
    usage();
    return;
  }
  if (!options.url) {
    console.error("--url is required");
    usage();
    process.exitCode = 2;
    return;
  }

  const outDir = path.resolve(
    options.out || path.join(DEFAULT_OUTPUT_ROOT, `capture-${timestamp()}`)
  );
  await fs.mkdir(outDir, { recursive: true });

  const diagnostics = {
    startedAt: new Date().toISOString(),
    options: { ...options, out: outDir },
    chromiumPath: process.env.CHROMIUM_PATH || DEFAULT_CHROMIUM,
    console: [],
    pageErrors: [],
    requestFailures: [],
    summaries: {},
    action: options.selector
      ? { selector: options.selector, status: "pending" }
      : { status: "not-requested" },
  };

  let browser;
  try {
    browser = await chromium.launch({
      headless: true,
      executablePath: diagnostics.chromiumPath,
    });
    const context = await browser.newContext({
      viewport: { width: options.width, height: options.height },
    });
    const page = await context.newPage();

    page.on("console", (message) => {
      diagnostics.console.push({
        type: message.type(),
        text: message.text(),
        location: message.location(),
      });
    });
    page.on("pageerror", (error) => {
      diagnostics.pageErrors.push({ name: error.name, message: error.message });
    });
    page.on("requestfailed", (request) => {
      diagnostics.requestFailures.push({
        method: request.method(),
        url: request.url(),
        failure: request.failure(),
      });
    });

    const response = await page.goto(options.url, {
      waitUntil: "domcontentloaded",
      timeout: 30000,
    });
    diagnostics.navigation = {
      status: response?.status() ?? null,
      url: response?.url() ?? page.url(),
    };

    diagnostics.summaries.initial = await summarize(page);
    await page.screenshot({
      path: path.join(outDir, "01-initial-load.png"),
      fullPage: options.fullPage,
    });

    if (options.selector) {
      try {
        const target = page.locator(options.selector).first();
        await target.waitFor({ state: "visible", timeout: 10000 });
        await target.click({ timeout: 10000 });
        diagnostics.action.status = "clicked";
      } catch (error) {
        diagnostics.action.status = "failed";
        diagnostics.action.error = error.message;
      }
    }

    diagnostics.summaries.afterAction = await summarize(page);
    await page.screenshot({
      path: path.join(
        outDir,
        options.selector ? "02-after-action.png" : "02-no-action.png"
      ),
      fullPage: options.fullPage,
    });

    await page.waitForTimeout(options.waitMs);
    diagnostics.summaries.final = await summarize(page);
    await page.screenshot({
      path: path.join(outDir, "03-after-wait.png"),
      fullPage: options.fullPage,
    });
  } catch (error) {
    diagnostics.fatalError = {
      name: error.name,
      message: error.message,
      stack: error.stack,
    };
    process.exitCode = 1;
  } finally {
    diagnostics.finishedAt = new Date().toISOString();
    await fs.writeFile(
      path.join(outDir, "diagnostics.json"),
      `${JSON.stringify(diagnostics, null, 2)}\n`,
      "utf8"
    );
    await browser?.close();
  }

  console.log(outDir);
}

main();
