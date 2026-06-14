import { chromium } from 'playwright';

const browser = await chromium.launch({
    args: ['--host-resolver-rules=MAP lizhiqi.site 127.0.0.1'],
});
const ctx = await browser.newContext({ viewport: { width: 1600, height: 1100 } });
const page = await ctx.newPage();

const errors = [];
page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
page.on('console', (m) => { if (m.type() === 'error') errors.push(`console.error: ${m.text()}`); });

// 用真实浏览器 cache 清理掉旧 localStorage
await ctx.clearCookies();
await page.goto('http://lizhiqi.site/editor/', { waitUntil: 'networkidle', timeout: 60000 });
await page.evaluate(() => localStorage.clear());
await page.reload({ waitUntil: 'networkidle' });
await page.waitForTimeout(3000);

await page.click('#new-article-btn');
await page.waitForTimeout(800);

// 1. Slug 自动生成
await page.fill('#article-title', '我爱你 Vditor');
await page.waitForTimeout(200);
const slug1 = await page.inputValue('#article-slug');
console.log('1) Slug auto-gen:', slug1, slug1 === 'wo-ai-ni-vditor' || slug1 === '我爱你-vditor' ? '✅' : '⚠️');

// 2. Slug 保护
await page.fill('#article-slug', 'custom-keep');
await page.fill('#article-title', 'Another');
await page.waitForTimeout(200);
const slug2 = await page.inputValue('#article-slug');
console.log('2) Slug protection:', slug2, slug2 === 'custom-keep' ? '✅' : '❌');

// 3. Datalist
const dl = await page.evaluate(() => {
    const cats = [...document.querySelectorAll('#dl-categories option')].slice(0, 5).map((o) => o.value);
    const tags = [...document.querySelectorAll('#dl-tags option')].slice(0, 5).map((o) => o.value);
    return { cats, tags, catCount: document.querySelectorAll('#dl-categories option').length, tagCount: document.querySelectorAll('#dl-tags option').length };
});
console.log('3) Datalist:', dl.catCount, 'cats,', dl.tagCount, 'tags —', dl.catCount > 0 ? '✅' : '❌');

// 4. Hero image
await page.evaluate(() => {
    const input = document.getElementById('article-hero-image');
    input.value = '/uploads/test.jpg';
    input.dispatchEvent(new Event('input', { bubbles: true }));
});
const hero = await page.evaluate(() => {
    const p = document.getElementById('article-hero-preview');
    return p?.innerHTML?.includes('test.jpg') ? '✅ preview rendered' : '❌';
});
console.log('4) Hero preview:', hero);

// 5. 草稿保存：通过修改表单触发防抖
await page.fill('#article-title', '草稿测试');
await page.fill('#article-slug', 'draft-test');
await page.fill('#article-description', '测试描述');
await page.waitForTimeout(2500); // 1.5s 防抖 + 1s buffer
const draft = await page.evaluate(() => {
    const v = localStorage.getItem('editor:draft:article:new');
    if (!v) return null;
    const p = JSON.parse(v);
    return { title: p.data.title, slug: p.data.slug, desc: p.data.description };
});
console.log('5) Auto-save:', draft ? '✅' : '❌', draft ? `(${draft.title} / ${draft.slug})` : '');

// 6. Banner 在切换 mode 时显示
await page.click('#project-mode-btn');
await page.waitForTimeout(500);
await page.click('#article-mode-btn');
await page.waitForTimeout(500);
const bannerVisible = await page.evaluate(() => !document.getElementById('draft-banner').hidden);
console.log('6) Draft banner shown:', bannerVisible ? '✅' : '❌');

// 7. Banner 恢复
await page.click('#draft-restore');
await page.waitForTimeout(500);
const restoredTitle = await page.inputValue('#article-title');
console.log('7) Restore:', restoredTitle === '草稿测试' ? '✅' : `❌ got="${restoredTitle}"`);

// 8. 截图
await page.screenshot({ path: '/tmp/editor-final.png', fullPage: true });

console.log('---');
console.log('Errors:', errors.length);
errors.forEach((e) => console.log(' ', e));

await browser.close();
