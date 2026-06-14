import { chromium } from 'playwright';
const browser = await chromium.launch({
    args: ['--host-resolver-rules=MAP lizhiqi.site 127.0.0.1'],
});

// Reference site (weste.net)
const ctx1 = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const p1 = await ctx1.newPage();
await p1.goto('https://www.weste.net/2026/06-07/130915.html', { waitUntil: 'domcontentloaded', timeout: 60000 });
await p1.waitForTimeout(2500);
await p1.screenshot({ path: '/tmp/ref-weste.png', fullPage: true });
console.log('Ref saved');
await ctx1.close();

// Current article page
const ctx2 = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const p2 = await ctx2.newPage();
await p2.goto('http://lizhiqi.site/blog/git-version-control-guide/', { waitUntil: 'networkidle', timeout: 60000 });
await p2.waitForTimeout(1500);
await p2.screenshot({ path: '/tmp/current-article.png', fullPage: true });
console.log('Current saved');
await ctx2.close();

await browser.close();
