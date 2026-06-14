import { chromium } from 'playwright';

const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await ctx.newPage();

page.on('console', (m) => console.log(`[${m.type()}]`, m.text()));
page.on('pageerror', (e) => console.log('[pageerror]', e.message));
page.on('requestfailed', (r) => console.log('[reqfail]', r.url(), r.failure()?.errorText));
page.on('response', (r) => {
    if (!r.ok() && r.status() >= 400) console.log(`[${r.status()}]`, r.url());
});

await page.goto('http://127.0.0.1:4321/editor/', { waitUntil: 'domcontentloaded', timeout: 30000 });
await page.waitForTimeout(5000);
await page.screenshot({ path: '/tmp/editor-debug.png', fullPage: true });

const html = await page.content();
console.log('---HTML LEN---', html.length);
console.log('---FIRST 500---');
console.log(html.slice(0, 500));
console.log('---HAS VDITOR---', html.includes('vditor'));
console.log('---HAS EASYMDE---', html.includes('easymde'));

await browser.close();
