import { chromium } from 'playwright';
const CHROME = '/home/ubuntu/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome';
const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
let pass = 0, fail = 0;
function ok(name, cond, detail) { (cond ? (pass++, console.log(`✓ ${name}`)) : (fail++, console.log(`✗ ${name}  -- ${detail}`))); }

async function checkPage(url, headSelector, itemSelectors, ledeSelector) {
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: 'networkidle' });
  const d = await page.evaluate(({ headSelector, itemSelectors, ledeSelector }) => {
    const head = document.querySelector(headSelector);
    if (!head) return { error: 'no head' };
    const headR = head.getBoundingClientRect();
    const items = itemSelectors.map(sel => {
      const el = head.querySelector(sel);
      if (!el) return null;
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      const fs = parseFloat(cs.fontSize);
      const lh = cs.lineHeight === 'normal' ? fs * 1.2 : parseFloat(cs.lineHeight);
      return { sel, top: r.top, bottom: r.bottom, left: r.left, right: r.right, baseline: r.top + lh * 0.8 };
    });
    const ledeEl = head.querySelector(ledeSelector);
    return {
      head: { top: headR.top, bottom: headR.bottom, width: headR.width },
      items,
      hasLede: !!ledeEl,
    };
  }, { headSelector, itemSelectors, ledeSelector });
  console.log(`\n--- ${url} ---`);
  console.log(`head: w=${Math.round(d.head.width)}`);
  d.items.forEach(t => console.log(`  ${t.sel}: top=${Math.round(t.top)} bot=${Math.round(t.bottom)} left=${Math.round(t.left)} right=${Math.round(t.right)}`));
  // Check kicker is on its own row (top < h1 top)
  const kicker = d.items[0];
  const h1 = d.items[1];
  const stats = d.items[2];
  ok(`${url}: kicker on row 1 (kicker.top < h1.top)`, kicker.top < h1.top);
  // Check h1 and stats baseline aligned
  ok(`${url}: h1 baseline ≈ stats baseline (diff < 5px)`, Math.abs(h1.baseline - stats.baseline) < 5);
  // Check stats is on the right (stats.left > h1.right)
  ok(`${url}: stats on right (stats.left > h1.right)`, stats.left > h1.right - 5);
  // Check no lede
  ok(`${url}: no lede in head`, !d.hasLede);
  await page.close();
}

await checkPage('http://127.0.0.1:4321/blog/', '.archive-head',
  ['.kicker', 'h1', '.archive-stats'],
  '.lede');

await checkPage('http://127.0.0.1:4321/projects/', '.projects-head',
  ['.kicker', 'h1', '.projects-stats'],
  '.lede');

const p = await ctx.newPage();
await p.goto('http://127.0.0.1:4321/projects/', { waitUntil: 'networkidle' });
const h1fs = await p.evaluate(() => parseFloat(getComputedStyle(document.querySelector('.projects-head h1')).fontSize));
ok(`projects: H1 33.6px (got ${h1fs})`, h1fs === 33.6);
const noOldStats = await p.evaluate(() => document.querySelectorAll('.project-stat').length);
ok(`projects: no .project-stat nodes (got ${noOldStats})`, noOldStats === 0);
const statsText = await p.evaluate(() => document.querySelector('.projects-stats')?.textContent?.trim());
console.log(`\nprojects-stats text: "${statsText}"`);
ok('projects: stats text contains all 4 counts', /3.*个项目.*2.*个人项目.*0.*合作项目.*0.*维护中/.test(statsText || ''));
await p.close();

await browser.close();
console.log(`\n=== ${pass} passed, ${fail} failed ===`);
process.exit(fail > 0 ? 1 : 0);
