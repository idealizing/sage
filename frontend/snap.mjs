import { chromium } from 'playwright';

const url = process.argv[2] || 'https://www.weste.net/2026/06-07/130915.html';
const out = process.argv[3] || '/tmp/weste-article.png';

const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: 'zh-CN' });
const page = await ctx.newPage();
await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 30000 });
await page.waitForTimeout(2500);
await page.screenshot({ path: out, fullPage: true });
console.log('saved', out);
await browser.close();
