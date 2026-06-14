import { chromium } from 'playwright';

const CHROME = '/home/ubuntu/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome';
const PAGES = [
  { url: 'https://lizhiqi.site/', name: 'home' },
  { url: 'https://lizhiqi.site/blog/', name: 'blog-list' },
  { url: 'https://lizhiqi.site/categories/', name: 'categories' },
  { url: 'https://lizhiqi.site/tags/', name: 'tags' },
  { url: 'https://lizhiqi.site/about/', name: 'about' },
  { url: 'https://lizhiqi.site/projects/', name: 'projects' },
];

const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });

for (const p of PAGES) {
  const page = await ctx.newPage();
  const issues = [];
  page.on('console', m => { if (m.type() === 'error') issues.push(`console: ${m.text()}`); });
  page.on('pageerror', e => issues.push(`pageerror: ${e.message}`));
  page.on('requestfailed', r => issues.push(`reqfailed: ${r.url().slice(0,80)} ${r.failure()?.errorText}`));
  try {
    await page.goto(p.url, { waitUntil: 'networkidle', timeout: 30000 });
  } catch (e) { issues.push(`nav: ${e.message}`); }
  await page.waitForTimeout(1200);
  await page.screenshot({ path: `/tmp/blog-snap/${p.name}-fold.png`, fullPage: false });
  await page.screenshot({ path: `/tmp/blog-snap/${p.name}-full.png`, fullPage: true });
  // grab a text sample
  const text = await page.evaluate(() => document.body.innerText.slice(0, 400));
  console.log(`=== ${p.name} (${p.url}) -> ${page.url()} ===`);
  console.log(text.replace(/\n+/g, ' | '));
  if (issues.length) console.log(`  ISSUES: ${issues.join(' | ')}`);
  await page.close();
}

// Mobile
const mctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true });
for (const p of [{ url: 'https://lizhiqi.site/', name: 'home' }, { url: 'https://lizhiqi.site/blog/', name: 'blog-list' }]) {
  const page = await mctx.newPage();
  try { await page.goto(p.url, { waitUntil: 'networkidle', timeout: 30000 }); } catch {}
  await page.waitForTimeout(1000);
  await page.screenshot({ path: `/tmp/blog-snap/m-${p.name}-fold.png`, fullPage: false });
  await page.screenshot({ path: `/tmp/blog-snap/m-${p.name}-full.png`, fullPage: true });
  await page.close();
}

await browser.close();
console.log('done');
