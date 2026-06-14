import { chromium } from 'playwright';
const CHROME = '/home/ubuntu/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome';
const BASE = 'http://127.0.0.1:4321';
const PAGES = [
  { url: `${BASE}/`, name: 'home' },
  { url: `${BASE}/blog/`, name: 'blog-list' },
  { url: `${BASE}/categories/`, name: 'categories' },
  { url: `${BASE}/tags/`, name: 'tags' },
  { url: `${BASE}/projects/`, name: 'projects' },
  { url: `${BASE}/about/`, name: 'about' },
];
const browser = await chromium.launch({ executablePath: CHROME, headless: true });

// Desktop
const dctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
for (const p of PAGES) {
  const page = await dctx.newPage();
  try { await page.goto(p.url, { waitUntil: 'networkidle', timeout: 30000 }); } catch {}
  await page.waitForTimeout(800);
  await page.screenshot({ path: `/tmp/blog-snap/final-d-${p.name}.png`, fullPage: true });
  await page.close();
}

// Mobile
const mctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true });
for (const p of PAGES) {
  const page = await mctx.newPage();
  try { await page.goto(p.url, { waitUntil: 'networkidle', timeout: 30000 }); } catch {}
  await page.waitForTimeout(800);
  await page.screenshot({ path: `/tmp/blog-snap/final-m-${p.name}.png`, fullPage: true });
  await page.close();
}

await browser.close();
console.log('done');
