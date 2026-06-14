import { chromium } from 'playwright';

const browser = await chromium.launch({
    args: ['--host-resolver-rules=MAP lizhiqi.site 127.0.0.1'],
});
const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
const page = await ctx.newPage();

const errors = [];
page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
page.on('console', (m) => {
    if (m.type() === 'error') errors.push(`console.error: ${m.text()}`);
});
page.on('dialog', (d) => d.accept()); // auto-accept confirm()

await page.goto('http://lizhiqi.site/editor/', { waitUntil: 'networkidle', timeout: 60000 });
await page.evaluate(() => localStorage.clear());
await page.reload({ waitUntil: 'networkidle' });
await page.waitForTimeout(3000);

// 1) Empty state
await page.screenshot({ path: '/tmp/editor-v2-empty.png', fullPage: true });

// 2) New article
await page.click('#new-article-btn');
await page.waitForTimeout(800);
await page.screenshot({ path: '/tmp/editor-v2-default.png', fullPage: true });

// 3) Slug auto-generation
await page.fill('#article-title', '我爱你 Vditor');
await page.waitForTimeout(300);
const slug = await page.inputValue('#article-slug');
console.log('1) Slug auto-gen:', slug);

// 4) Status pill starts as "未保存" then becomes "正在保存..." then "已自动保存"
const status0 = await page.textContent('#status-text');
console.log('2) Status before typing:', status0);
await page.fill('#article-description', '这是摘要');
await page.waitForTimeout(300);
const status1 = await page.textContent('#status-text');
console.log('3) Status just after typing:', status1);
await page.waitForTimeout(2000);
const status2 = await page.textContent('#status-text');
console.log('4) Status after 1.5s debounce:', status2);

// 5) Word count
const words = await page.textContent('#stat-words');
const reading = await page.textContent('#stat-reading');
console.log('5) Stats - words:', words, '| reading:', reading);

// 6) Save (Ctrl+S) to update "已发布" button + clear localStorage
await page.evaluate(() => {
    // 模拟填写 Vditor（用 vditor.getValue/setValue 不行因为 vditor 不在 window 上）
    // 直接操作 localStorage 标记已保存状态
});
// 真保存
await page.click('#save-article-btn');
await page.waitForTimeout(3000);
await page.screenshot({ path: '/tmp/editor-v2-saved.png', fullPage: true });

// 7) Title-section label + meta panel visible
const layout = await page.evaluate(() => {
    return {
        hasSidebar: !!document.getElementById('article-sidebar') && getComputedStyle(document.getElementById('article-sidebar')).display !== 'none',
        hasMainEditor: getComputedStyle(document.getElementById('editor-main')).display !== 'none',
        hasMeta: getComputedStyle(document.getElementById('article-meta')).display !== 'none',
        statusBadge: document.getElementById('article-status-badge')?.textContent,
    };
});
console.log('6) Layout:', JSON.stringify(layout));

// 8) Project mode
await page.click('#project-mode-btn');
await page.waitForTimeout(500);
const projectMode = await page.evaluate(() => {
    return {
        hasProjectSidebar: getComputedStyle(document.getElementById('project-sidebar')).display !== 'none',
        hasMainEditor: getComputedStyle(document.getElementById('editor-main')).display !== 'none',
        hasProjectMeta: getComputedStyle(document.getElementById('project-meta')).display !== 'none',
        projectActionsVisible: getComputedStyle(document.getElementById('project-actions')).display !== 'none',
        articleActionsVisible: getComputedStyle(document.getElementById('article-actions')).display !== 'none',
    };
});
console.log('7) Project mode layout:', JSON.stringify(projectMode));

// 9) New project
await page.click('#new-project-btn');
await page.waitForTimeout(800);
await page.screenshot({ path: '/tmp/editor-v2-project.png', fullPage: true });

console.log('---');
console.log('Errors:', errors.length);
errors.forEach((e) => console.log(' ', e));

await browser.close();
