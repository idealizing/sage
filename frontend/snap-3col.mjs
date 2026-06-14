import { chromium } from 'playwright';
const browser = await chromium.launch({
    args: ['--host-resolver-rules=MAP lizhiqi.site 127.0.0.1'],
});

// 1440 viewport (typical desktop)
for (const w of [1440, 1280, 1024]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: 900 } });
    const page = await ctx.newPage();
    await page.goto('http://lizhiqi.site/editor/', { waitUntil: 'networkidle', timeout: 60000 });
    await page.evaluate(() => localStorage.clear());
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForTimeout(2000);
    // Click new-article-btn in sidebar
    const handle = await page.evaluateHandle(() => document.getElementById('new-article-btn'));
    await page.evaluate((el) => el?.click(), handle);
    await page.waitForTimeout(800);
    await page.screenshot({ path: `/tmp/3col-${w}.png`, fullPage: false });
    console.log(`Saved /tmp/3col-${w}.png`);
    await ctx.close();
}
await browser.close();
