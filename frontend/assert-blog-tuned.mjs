import { chromium } from 'playwright';
const CHROME = '/home/ubuntu/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome';
const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
let pass = 0, fail = 0;
function ok(name, cond, detail) { (cond ? (pass++, console.log(`✓ ${name}`)) : (fail++, console.log(`✗ ${name}  -- ${detail}`))); }

// Page 1
const p1 = await ctx.newPage();
await p1.goto('http://127.0.0.1:4321/blog/', { waitUntil: 'networkidle' });
const d1 = await p1.evaluate(() => {
  const kicker = document.querySelector('.archive-head .kicker')?.textContent?.trim();
  const h1 = document.querySelector('.archive-head h1');
  const h1Text = h1?.textContent?.trim();
  const h1FontSize = h1 ? parseFloat(getComputedStyle(h1).fontSize) : 0;
  const cards = document.querySelectorAll('.post-item-grid').length;
  const pageInfo = document.querySelector('.page-info')?.textContent?.trim();
  const nextLink = document.querySelector('.pagination a[href*="/blog/2/"]');
  return { kicker, h1Text, h1FontSize, cards, pageInfo, hasNext: !!nextLink };
});
console.log(`Page 1: kicker="${d1.kicker}" H1="${d1.h1Text}" H1px=${d1.h1FontSize} cards=${d1.cards} pageInfo="${d1.pageInfo}" hasNext=${d1.hasNext}`);
ok('kicker is English "blog"', d1.kicker === '·  blog ·', d1.kicker);
ok('H1 still 博客', d1.h1Text === '博客', d1.h1Text);
ok('H1 font-size between 30-40px (was 54px)', d1.h1FontSize >= 30 && d1.h1FontSize <= 40, `fontSize=${d1.h1FontSize}`);
ok('Page 1 has exactly 6 cards', d1.cards === 6, `cards=${d1.cards}`);
ok('Page 1 shows "第 1 / 2 页"', d1.pageInfo?.includes('1 / 2'), d1.pageInfo);
ok('Page 1 has "下一页" link', d1.hasNext, '');
await p1.close();

// Page 2
const p2 = await ctx.newPage();
await p2.goto('http://127.0.0.1:4321/blog/2/', { waitUntil: 'networkidle' });
const d2 = await p2.evaluate(() => {
  const cards = document.querySelectorAll('.post-item-grid').length;
  const pageInfo = document.querySelector('.page-info')?.textContent?.trim();
  const prevLink = document.querySelector('.pagination a[href*="/blog/1/"]');
  const nextSpan = document.querySelector('.pagination span:not(.page-info)');
  return { cards, pageInfo, hasPrev: !!prevLink, nextDisabled: !!nextSpan };
});
console.log(`Page 2: cards=${d2.cards} pageInfo="${d2.pageInfo}" hasPrev=${d2.hasPrev} nextDisabled=${d2.nextDisabled}`);
ok('Page 2 has 3 cards', d2.cards === 3, `cards=${d2.cards}`);
ok('Page 2 shows "第 2 / 2 页"', d2.pageInfo?.includes('2 / 2'), d2.pageInfo);
ok('Page 2 has "上一页" link', d2.hasPrev, '');
ok('Page 2 "下一页" disabled', d2.nextDisabled, '');
await p2.close();

await browser.close();
console.log(`\n=== ${pass} passed, ${fail} failed ===`);
process.exit(fail > 0 ? 1 : 0);
