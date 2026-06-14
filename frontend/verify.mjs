import { chromium } from 'playwright';

const browser = await chromium.launch();

// 1) 移动端：<1024px 应堆叠
const mobile = await browser.newContext({ viewport: { width: 390, height: 844 } });
const mp = await mobile.newPage();
await mp.goto('http://127.0.0.1:4321/blog/git-version-control-guide/', { waitUntil: 'domcontentloaded' });
await mp.waitForTimeout(800);
await mp.screenshot({ path: '/tmp/article-mobile.png', fullPage: true });
await mobile.close();

// 2) 桌面 + 滚动到 30% 触发进度条 + TOC 高亮
const desk = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const dp = await desk.newPage();
await dp.goto('http://127.0.0.1:4321/blog/git-version-control-guide/', { waitUntil: 'domcontentloaded' });
await dp.waitForTimeout(800);
const scrollHeight = await dp.evaluate(() => document.documentElement.scrollHeight - window.innerHeight);
await dp.evaluate((y) => window.scrollTo({ top: y, behavior: 'instant' }), Math.floor(scrollHeight * 0.35));
await dp.waitForTimeout(600);
await dp.screenshot({ path: '/tmp/article-scrolled.png' });
await desk.close();

// 3) 列表页回归
const list = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const lp = await list.newPage();
await lp.goto('http://127.0.0.1:4321/blog/1/', { waitUntil: 'domcontentloaded' });
await lp.waitForTimeout(500);
await lp.screenshot({ path: '/tmp/list-after.png', fullPage: true });
await list.close();

// 4) 首页回归
const home = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const hp = await home.newPage();
await hp.goto('http://127.0.0.1:4321/', { waitUntil: 'domcontentloaded' });
await hp.waitForTimeout(500);
await hp.screenshot({ path: '/tmp/home-after.png', fullPage: true });
await home.close();

await browser.close();
console.log('done');
