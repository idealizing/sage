import { chromium } from 'playwright';
const CHROME = '/home/ubuntu/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome';
const BASE = 'http://127.0.0.1:4321';
const PAGES = [
  { url: `${BASE}/`, name: 'home' },
  { url: `${BASE}/blog/`, name: 'blog-list' },
  { url: `${BASE}/categories/`, name: 'categories' },
  { url: `${BASE}/categories/AI/`, name: 'category-AI' },
  { url: `${BASE}/tags/`, name: 'tags' },
  { url: `${BASE}/tags/MCP/`, name: 'tag-MCP' },
  { url: `${BASE}/projects/`, name: 'projects' },
  { url: `${BASE}/about/`, name: 'about' },
  { url: `${BASE}/blog/git-version-control-guide/`, name: 'article' },
];
const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
let pass = 0, fail = 0;
function check(name, ok, detail) {
  if (ok) { pass++; console.log(`✓ ${name}`); }
  else { fail++; console.log(`✗ ${name}  -- ${detail}`); }
}
for (const p of PAGES) {
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(`pageerror: ${e.message}`));
  try { await page.goto(p.url, { waitUntil: 'networkidle', timeout: 30000 }); } catch (e) { errs.push(`nav: ${e.message}`); }
  await page.waitForTimeout(500);
  const data = await page.evaluate(() => {
    const text = document.body.innerText;
    const headers = Array.from(document.querySelectorAll('main h1, main h2')).map(h => h.textContent?.trim()).filter(Boolean);
    const navLinks = Array.from(document.querySelectorAll('header nav a, header nav button')).map(a => a.textContent?.trim()).filter(Boolean);
    const cards = document.querySelectorAll('.post-item-grid, .category-card, .tag-card, .project-row, .project-card-compact');
    const firstPost = document.querySelector('.post-item-grid, .post-item-row');
    const firstPostStyle = firstPost ? getComputedStyle(firstPost.parentElement) : null;
    const siteName = document.querySelector('.site-name');
    const siteNameColor = siteName ? getComputedStyle(siteName).color : null;
    return { text, headers, navLinks, cardCount: cards.length, firstPostDisplay: firstPostStyle?.display, siteNameColor };
  });
  check(`${p.name}: no pageerror`, errs.length === 0, errs.join(' | '));
  check(`${p.name}: contains 博客`, data.text.includes('博客'), '');
  // blog list specifically: should be grid
  if (p.name === 'blog-list') {
    check(`${p.name}: post-list uses grid layout`, data.firstPostDisplay === 'grid', `display=${data.firstPostDisplay}`);
    check(`${p.name}: H1 is 博客`, data.headers[0] === '博客', `H1=${data.headers[0]}`);
    check(`${p.name}: no 文章 in H1/H2 headers`, !data.headers.some(h => h.includes('文章')), `headers=${JSON.stringify(data.headers)}`);
  }
  if (p.name === 'home') {
    check(`${p.name}: H1 includes 你好`, data.headers[0]?.includes('你好'), `H1=${data.headers[0]}`);
    check(`${p.name}: nav has 博客 link`, data.navLinks.some(t => t.includes('博客')), `nav=${data.navLinks.join('|')}`);
  }
  if (p.name === 'categories' || p.name === 'tags') {
    check(`${p.name}: H1 is 分类|标签`, ['分类', '标签'].includes(data.headers[0]), `H1=${data.headers[0]}`);
    check(`${p.name}: card count > 3`, data.cardCount > 3, `cards=${data.cardCount}`);
  }
  if (p.name === 'projects') {
    check(`${p.name}: H1 is 项目`, data.headers[0] === '项目', `H1=${data.headers[0]}`);
  }
  if (p.name === 'home' || p.name === 'blog-list' || p.name === 'categories' || p.name === 'tags' || p.name === 'projects' || p.name === 'about') {
    check(`${p.name}: site-name color is NOT accent (#2f6f73)`, !data.siteNameColor?.includes('47, 111, 115') && !data.siteNameColor?.includes('47 111 115'), `color=${data.siteNameColor}`);
  }
  await page.close();
}
await browser.close();
console.log(`\n=== ${pass} passed, ${fail} failed ===`);
process.exit(fail > 0 ? 1 : 0);
