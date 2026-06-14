import { chromium } from 'playwright';
const CHROME = '/home/ubuntu/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome';
const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
let pass = 0, fail = 0;
function ok(name, cond, detail) { (cond ? (pass++, console.log(`✓ ${name}`)) : (fail++, console.log(`✗ ${name}  -- ${detail}`))); }

// 1. Header brand area: all 3 spans same color (accent rgb(47, 111, 115))
const p1 = await ctx.newPage();
await p1.goto('http://127.0.0.1:4321/blog/', { waitUntil: 'networkidle' });
const h = await p1.evaluate(() => {
  const b = document.querySelector('.brand');
  const s = document.querySelector('.separator');
  const sn = document.querySelector('.site-name');
  return {
    brand: b ? getComputedStyle(b).color : null,
    sep: s ? getComputedStyle(s).color : null,
    sname: sn ? getComputedStyle(sn).color : null,
  };
});
console.log(`brand=${h.brand}  sep=${h.sep}  sname=${h.sname}`);
ok('header brand = accent', h.brand === 'rgb(47, 111, 115)', h.brand);
ok('header separator = accent(35%)', h.sep === 'rgba(47, 111, 115, 0.35)', h.sep);
ok('header site-name = accent', h.sname === 'rgb(47, 111, 115)', h.sname);
await p1.close();

// 2. Home page: no h1 in main, no hero-intro, no hero-socials
const p2 = await ctx.newPage();
await p2.goto('http://127.0.0.1:4321/', { waitUntil: 'networkidle' });
const hp = await p2.evaluate(() => {
  return {
    h1InMain: document.querySelector('main h1')?.textContent || null,
    heroIntro: document.querySelector('.hero-intro') ? true : false,
    heroSocials: document.querySelector('.hero-socials') ? true : false,
    heroButtons: document.querySelectorAll('.hero-actions a').length,
    heroText: document.querySelector('.hero')?.textContent?.trim() || '',
  };
});
console.log(`h1=${hp.h1InMain}  heroText=${hp.heroText}`);
ok('home: no H1 in main', hp.h1InMain === null, h.h1InMain);
ok('home: no .hero-intro', !hp.heroIntro, '');
ok('home: no .hero-socials', !hp.heroSocials, '');
ok('home: hero has 2 buttons', hp.heroButtons === 2, `buttons=${hp.heroButtons}`);
ok('home: hero text no longer has 你好', !hp.heroText.includes('你好'), hp.heroText);
await p2.close();

// 3. Projects page: kicker is "Projects" (English), no CTA card
const p3 = await ctx.newPage();
await p3.goto('http://127.0.0.1:4321/projects/', { waitUntil: 'networkidle' });
const pp = await p3.evaluate(() => {
  return {
    kicker: document.querySelector('.kicker')?.textContent?.trim() || null,
    kickerColor: document.querySelector('.kicker') ? getComputedStyle(document.querySelector('.kicker')).color : null,
    ctaCard: document.querySelector('.cta-card') ? true : false,
    hasProjects: document.querySelectorAll('.project-row').length,
    stats: document.querySelectorAll('.project-stat-value').length,
  };
});
console.log(`kicker="${pp.kicker}"  ctaCard=${pp.ctaCard}  stats=${pp.stats}`);
ok('projects: kicker = "Projects"', pp.kicker === 'Projects', pp.kicker);
ok('projects: kicker color = accent-warm', pp.kickerColor === 'rgb(199, 82, 70)', pp.kickerColor);
ok('projects: no .cta-card', !pp.ctaCard, '');
ok('projects: still has 3 rows', pp.hasProjects === 3, pp.hasProjects);
ok('projects: still has stats', pp.stats === 4, pp.stats);
await p3.close();

await browser.close();
console.log(`\n=== ${pass} passed, ${fail} failed ===`);
process.exit(fail > 0 ? 1 : 0);
