import { chromium } from 'playwright';
const CHROME = '/home/ubuntu/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome';
const browser = await chromium.launch({ executablePath: CHROME, headless: true });
const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await ctx.newPage();
await page.goto('http://127.0.0.1:4321/', { waitUntil: 'networkidle' });
const btn = await page.evaluate(() => {
  const a = document.querySelector('.hero-actions a');
  const r = a.getBoundingClientRect();
  const main = document.querySelector('main.home');
  const mr = main.getBoundingClientRect();
  return {
    btnTop: r.top,
    btnBottom: r.bottom,
    mainTop: mr.top,
    mainBottom: mr.bottom,
    mainHeight: mr.height,
    docHeight: document.documentElement.scrollHeight,
  };
});
console.log(`按钮: y=${Math.round(btn.btnTop)}-${Math.round(btn.btnBottom)}  视口居中 y=450`);
console.log(`main: y=${Math.round(btn.mainTop)}-${Math.round(btn.mainBottom)}  高度=${Math.round(btn.mainHeight)}px`);
console.log(`文档总高: ${btn.docHeight}px  视口: 900px  溢出: ${btn.docHeight - 900}px`);
await browser.close();
