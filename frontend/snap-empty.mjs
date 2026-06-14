import { chromium } from 'playwright';
const browser = await chromium.launch({
    args: ['--host-resolver-rules=MAP lizhiqi.site 127.0.0.1'],
});
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await ctx.newPage();
await page.goto('http://lizhiqi.site/editor/', { waitUntil: 'networkidle', timeout: 60000 });
await page.evaluate(() => localStorage.clear());
await page.reload({ waitUntil: 'networkidle' });
await page.waitForTimeout(2500);
await page.screenshot({ path: '/tmp/editor-v2-empty.png', fullPage: false });
console.log('Empty state screenshot saved');
await browser.close();
