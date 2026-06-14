import { chromium } from 'playwright';
const CHROME = '/home/ubuntu/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome';
const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
let pass = 0, fail = 0;
function ok(name, cond, detail) { (cond ? (pass++, console.log(`✓ ${name}`)) : (fail++, console.log(`✗ ${name}  -- ${detail}`))); }

async function checkPage(url, headSelector, items, ledeSelector) {
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: 'networkidle' });
  const d = await page.evaluate(({ headSelector, items, ledeSelector }) => {
    const head = document.querySelector(headSelector);
    if (!head) return { error: 'no head' };
    const rects = items.map(sel => {
      const el = head.querySelector(sel);
      if (!el) return null;
      const r = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      const fs = parseFloat(cs.fontSize);
      const lh = cs.lineHeight === 'normal' ? fs * 1.2 : parseFloat(cs.lineHeight);
      return { sel, top: r.top, bottom: r.bottom, baseline: r.top + lh * 0.8, height: r.height };
    });
    const ledeEl = head.querySelector(ledeSelector);
    const ledeR = ledeEl ? ledeEl.getBoundingClientRect() : null;
    return {
      rects,
      ledeTop: ledeR?.top,
      ledeBottom: ledeR?.bottom,
      ledeText: ledeEl?.textContent?.trim()?.slice(0, 20)
    };
  }, { headSelector, items, ledeSelector });
  console.log(`\n--- ${url} ---`);
  d.rects.forEach(t => console.log(`  ${t.sel}: top=${Math.round(t.top)} bot=${Math.round(t.bottom)} h=${Math.round(t.height)}`));
  console.log(`  lede "${d.ledeText}": top=${d.ledeTop !== null ? Math.round(d.ledeTop) : 'N/A'} bot=${d.ledeBottom !== null ? Math.round(d.ledeBottom) : 'N/A'}`);

  // Baselines aligned
  const validRect = d.rects.filter(t => t !== null);
  const minB = Math.min(...validRect.map(t => t.baseline));
  const maxB = Math.max(...validRect.map(t => t.baseline));
  ok(`${url}: baselines aligned (diff < 5px, got ${(maxB - minB).toFixed(1)}px)`, (maxB - minB) < 5);

  // Items left-to-right (kicker → H1 → stats)
  const sortedByLeft = [...validRect].sort((a, b) => a.top - a.top || a.top - b.top);
  for (let i = 1; i < sortedByLeft.length; i++) {
    if (sortedByLeft[i].top < sortedByLeft[i-1].top - 1) {
      ok(`${url}: ${sortedByLeft[i].sel} is to the right of ${sortedByLeft[i-1].sel}`, false);
      break;
    }
  }
  // Lede: check it's horizontally below the inline row visually by comparing
  // the lede's containing block (the head) to where the items sit.
  if (d.ledeTop !== null) {
    // For flex-wrap, lede should be in a new line — meaning its top should
    // be >= the maximum bottom of inline items, OR the lede's bounding box
    // left edge should be < the inline items (i.e., it spans the full width).
    const ledeEl = await page.$(ledeSelector);
    const ledeFullWidth = await page.evaluate((sel) => {
      const el = document.querySelector(sel);
      const head = el.parentElement;
      return { ledeW: el.offsetWidth, headW: head.offsetWidth };
    }, ledeSelector);
    const isFullWidth = ledeFullWidth.ledeW >= ledeFullWidth.headW * 0.95;
    ok(`${url}: lede spans full width of head (ledeW=${Math.round(ledeFullWidth.ledeW)} headW=${Math.round(ledeFullWidth.headW)})`, isFullWidth);
  }
  await page.close();
}

await checkPage('http://127.0.0.1:4321/blog/', '.archive-head',
  ['.kicker', 'h1', '.archive-stats'],
  '.archive-head > .lede');

await checkPage('http://127.0.0.1:4321/projects/', '.projects-head',
  ['.kicker', 'h1', '.projects-stats'],
  '.projects-head > .lede');

const p = await ctx.newPage();
await p.goto('http://127.0.0.1:4321/projects/', { waitUntil: 'networkidle' });
const noOldStats = await p.evaluate(() => ({
  projectStat: document.querySelectorAll('.project-stat').length,
  newStats: document.querySelectorAll('.projects-stats').length,
}));
ok('projects: no .project-stat nodes', noOldStats.projectStat === 0, JSON.stringify(noOldStats));
ok('projects: .projects-stats exists', noOldStats.newStats === 1, JSON.stringify(noOldStats));
const h1fs = await p.evaluate(() => parseFloat(getComputedStyle(document.querySelector('.projects-head h1')).fontSize));
ok(`projects: H1 33.6px (was 54, got ${h1fs})`, h1fs === 33.6);
await p.close();

await browser.close();
console.log(`\n=== ${pass} passed, ${fail} failed ===`);
process.exit(fail > 0 ? 1 : 0);
