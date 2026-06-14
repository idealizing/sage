import { chromium } from 'playwright';
const browser = await chromium.launch({
    args: ['--host-resolver-rules=MAP lizhiqi.site 127.0.0.1'],
});

for (const w of [1440, 1280, 1024]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: 900 } });
    const page = await ctx.newPage();
    page.on('dialog', d => d.accept());

    await page.goto('http://lizhiqi.site/editor/', { waitUntil: 'networkidle', timeout: 60000 });
    await page.evaluate(() => localStorage.clear());
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForTimeout(2000);

    // 截图：空状态
    await page.screenshot({ path: `/tmp/3col-empty-${w}.png`, fullPage: false });

    // 进入"文章"模式（用 empty-state 里的 #new-btn-empty，因为 sidebar 已隐藏）
    await page.click('#new-btn-empty');
    await page.waitForTimeout(800);
    await page.screenshot({ path: `/tmp/3col-article-${w}.png`, fullPage: false });

    // 点击 meta 折叠按钮
    if (w >= 1280) {
        const btn = await page.$('#article-meta-collapse');
        if (btn) {
            await btn.click();
            await page.waitForTimeout(500);
            await page.screenshot({ path: `/tmp/3col-collapsed-${w}.png`, fullPage: false });
        }
    }

    console.log(`Done ${w}px`);
    await ctx.close();
}
await browser.close();
