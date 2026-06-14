import { chromium } from 'playwright';
const browser = await chromium.launch({
    args: ['--host-resolver-rules=MAP lizhiqi.site 127.0.0.1'],
});

// Closer look at weste.net
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const p = await ctx.newPage();
await p.goto('https://www.weste.net/2026/06-07/130915.html', { waitUntil: 'domcontentloaded', timeout: 60000 });
await p.waitForTimeout(2500);
// Full page screenshot for detail
await p.screenshot({ path: '/tmp/ref-full.png', fullPage: true });
// Top viewport (header + first content)
await p.screenshot({ path: '/tmp/ref-top.png' });
// Middle
await p.evaluate(() => window.scrollTo(0, 800));
await p.waitForTimeout(500);
await p.screenshot({ path: '/tmp/ref-mid.png' });
// Bottom
await p.evaluate(() => window.scrollTo(0, document.body.scrollHeight - 900));
await p.waitForTimeout(500);
await p.screenshot({ path: '/tmp/ref-bot.png' });
await ctx.close();

// Current article: top + bottom
const ctx2 = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const p2 = await ctx2.newPage();
await p2.goto('http://lizhiqi.site/blog/git-version-control-guide/', { waitUntil: 'networkidle', timeout: 60000 });
await p2.waitForTimeout(1500);
await p2.screenshot({ path: '/tmp/curr-top.png' });
await p2.evaluate(() => window.scrollTo(0, 1500));
await p2.waitForTimeout(500);
await p2.screenshot({ path: '/tmp/curr-mid.png' });
await ctx2.close();

await browser.close();
console.log('done');
