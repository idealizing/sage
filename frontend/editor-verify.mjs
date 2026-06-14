import { chromium } from 'playwright';

const browser = await chromium.launch({
    args: ['--host-resolver-rules=MAP lizhiqi.site 127.0.0.1'],
});
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, ignoreHTTPSErrors: true });
const page = await ctx.newPage();

const errors = [];
page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
page.on('console', (m) => {
    if (m.type() === 'error') errors.push(`console.error: ${m.text()}`);
});
page.on('requestfailed', (r) => {
    const url = r.url();
    if (url.includes('favicon')) return;
    errors.push(`req fail: ${url} (${r.failure()?.errorText})`);
});

await page.goto('http://lizhiqi.site/editor/', { waitUntil: 'networkidle', timeout: 60000 });
await page.waitForTimeout(3000);

const checks = await page.evaluate(() => ({
    hasMountDiv: !!document.getElementById('vditor'),
    hasHeroField: !!document.getElementById('article-hero-image'),
    hasHeroUploadBtn: !!document.getElementById('article-hero-upload-btn'),
    hasDraftBanner: !!document.getElementById('draft-banner'),
    hasCategoriesDatalist: !!document.getElementById('dl-categories'),
    hasTagsDatalist: !!document.getElementById('dl-tags'),
    hasVditorToolbar: !!document.querySelector('.vditor-toolbar'),
    vditorPresent: typeof window.Vditor === 'function',
    dlistCategoriesCount: document.querySelectorAll('#dl-categories option').length,
    dlistTagsCount: document.querySelectorAll('#dl-tags option').length,
}));
console.log('DOM checks:', JSON.stringify(checks, null, 2));

await page.screenshot({ path: '/tmp/editor-vditor.png', fullPage: true });

await page.click('#new-article-btn');
await page.waitForTimeout(500);

await page.fill('#article-title', 'Hello Vditor World Test');
await page.waitForTimeout(300);
const generatedSlug = await page.inputValue('#article-slug');
console.log('Generated slug:', generatedSlug);

await page.fill('#article-slug', 'custom-slug-keep');
await page.fill('#article-title', 'Another Title');
await page.waitForTimeout(300);
const afterTitleSlug = await page.inputValue('#article-slug');
console.log('After title change, slug:', afterTitleSlug, '(should be custom-slug-keep)');

const vditorTextSet = await page.evaluate(() => {
    const ed = document.querySelector('.vditor-ir__panel--editor');
    if (!ed) return 'no editor panel';
    ed.textContent = '## 测试标题\n\n这是一段 **加粗** 文字。\n\n```python\nprint("hi")\n```';
    ed.dispatchEvent(new Event('input', { bubbles: true }));
    return 'ok';
});
console.log('Vditor text set:', vditorTextSet);
await page.waitForTimeout(2500);

await page.screenshot({ path: '/tmp/editor-vditor-content.png', fullPage: true });

const draftSaved = await page.evaluate(() => {
    const k = 'editor:draft:article:new';
    return localStorage.getItem(k);
});
console.log('Draft in localStorage:', draftSaved ? `len=${draftSaved.length}` : 'NONE');

if (errors.length) {
    console.log('--- ERRORS ---');
    errors.forEach((e) => console.log(e));
} else {
    console.log('No errors.');
}

await browser.close();
