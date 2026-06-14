import { chromium } from 'playwright';
const CHROME = '/home/ubuntu/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome';
const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await ctx.newPage();
try { await page.goto('https://lizhiqi.site/blog/git-version-control-guide/', { waitUntil: 'networkidle', timeout: 30000 }); } catch (e) { console.log('err', e.message); }
await page.waitForTimeout(1200);
await page.screenshot({ path: '/tmp/blog-snap/article-fold.png', fullPage: false });
await page.screenshot({ path: '/tmp/blog-snap/article-full.png', fullPage: true });
await browser.close();
console.log('done');
