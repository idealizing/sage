import { chromium } from 'playwright';

const browser = await chromium.launch({
    args: ['--host-resolver-rules=MAP lizhiqi.site 127.0.0.1'],
});
const ctx = await browser.newContext({ viewport: { width: 1600, height: 1200 } });
const page = await ctx.newPage();

page.on('console', (m) => console.log(`[${m.type()}]`, m.text()));
page.on('pageerror', (e) => console.log('[pageerror]', e.message));

await page.goto('http://lizhiqi.site/editor/', { waitUntil: 'networkidle', timeout: 60000 });
await page.waitForTimeout(3000);

await page.click('#new-article-btn');
await page.waitForTimeout(800);

const dom = await page.evaluate(() => {
    const v = document.getElementById('vditor');
    return {
        vditorMountExists: !!v,
        vditorMountHTML: v ? v.innerHTML.slice(0, 200) : null,
        vditorClass: v ? v.className : null,
        vditorHeight: v ? v.offsetHeight : null,
        articleEditorDisplay: document.getElementById('article-editor')?.style.display,
        articleEditorHeight: document.getElementById('article-editor')?.offsetHeight,
        vditorPanel: !!document.querySelector('.vditor'),
        vditorToolbar: !!document.querySelector('.vditor-toolbar'),
        vditorIR: !!document.querySelector('.vditor-ir'),
        vditorIRPanel: !!document.querySelector('[class*="ir__panel"]'),
    };
});
console.log(JSON.stringify(dom, null, 2));

await page.screenshot({ path: '/tmp/editor-detail.png', fullPage: true });

// 滚动到 Vditor 区域再截图
await page.evaluate(() => document.getElementById('vditor')?.scrollIntoView());
await page.waitForTimeout(500);
await page.screenshot({ path: '/tmp/editor-vditor-only.png' });

await browser.close();
