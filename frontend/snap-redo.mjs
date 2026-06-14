import { chromium } from 'playwright';
const CHROME = '/home/ubuntu/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome';
const BASE = 'http://127.0.0.1:4321';
const PAGES = [
  { url: `${BASE}/`, name: 'home' },
  { url: `${BASE}/blog/`, name: 'blog-list' },
  { url: `${BASE}/categories/`, name: 'categories' },
  { url: `${BASE}/categories/AI/`, name: 'category-AI' },
  { url: `${BASE}/tags/`, name: 'tags' },
  { url: `${BASE}/tags/MCP/`, name: 'tag-MCP' },
  { url: `${BASE}/projects/`, name: 'projects' },
  { url: `${BASE}/about/`, name: 'about' },
  { url: `${BASE}/blog/git-version-control-guide/`, name: 'article' },
];
const browser = await chromium.launch({ executablePath: CHROME, headless: true });

// Desktop
const dctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
for (const p of PAGES) {
  const page = await dctx.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(`pageerror: ${e.message}`));
  try { await page.goto(p.url, { waitUntil: 'networkidle', timeout: 30000 }); } catch (e) { errs.push(`nav: ${e.message}`); }
  await page.waitForTimeout(800);
  await page.screenshot({ path: `/tmp/blog-snap/d-${p.name}.png`, fullPage: false });
  if (errs.length) console.log(`${p.name}: ${errs.join(' | ')}`);
  await page.close();
}

// Mobile
const mctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true });
for (const p of [{ url: `${BASE}/`, name: 'home' }, { url: `${BASE}/blog/`, name: 'blog-list' }, { url: `${BASE}/categories/`, name: 'categories' }]) {
  const page = await mctx.newPage();
  try { await page.goto(p.url, { waitUntil: 'networkidle', timeout: 30000 }); } catch {}
  await page.waitForTimeout(800);
  await page.screenshot({ path: `/tmp/blog-snap/m-${p.name}.png`, fullPage: false });
  await page.close();
}

await browser.close();
console.log('done');
