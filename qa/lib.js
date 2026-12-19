const { chromium } = require('playwright-core');
const fs = require('fs');
const path = require('path');
const D = __dirname;
const SITE = path.join(__dirname, '..', 'site');
const URL = process.env.QA_URL || 'http://localhost:8765/';
const data = JSON.parse(fs.readFileSync(SITE + '/data.json'));
const fut = JSON.parse(fs.readFileSync(SITE + '/future.json'));
const isl = JSON.parse(fs.readFileSync(SITE + '/islands.json'));
const VP = {
  desktop: { viewport: { width: 1280, height: 720 } },
  phone: { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 },
};
// QA_THEME=light writes the main site's choice (portfolio-theme=light) before the page loads; dark or unset writes nothing, which is dark.
async function seedTheme(ctx) {
  if (process.env.QA_THEME === 'light') await ctx.addInitScript(() => { try { localStorage.setItem('portfolio-theme', 'light'); } catch (e) { /* storage blocked */ } });
}
// Every context made from a browser launched here is seeded, also the ones a suite opens itself, so a whole run is in one mode.
// launch({ seed: false }) is for the suites that set the theme themselves.
async function launch(o = {}) {
  const b = await chromium.launch({ executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', headless: true });
  if (o.seed !== false) {
    const make = b.newContext.bind(b);
    b.newContext = async opts => { const c = await make(opts); await seedTheme(c); return c; };
  }
  return b;
}
// WCAG contrast of what the page shows, from computed styles: the text (or SVG fill) colour of the first visible match, over the backgrounds
// of its ancestors laid on top of each other. Runs in the page. specs: [{ name, sel, bar, prop }]; prop is 'color' (default) or an SVG paint property such as 'fill'.
const CONTRAST_FN = specs => {
  const cv = document.createElement('canvas'); cv.width = cv.height = 1;
  const g = cv.getContext('2d', { willReadFrequently: true });
  const rgba = c => { g.clearRect(0, 0, 1, 1); g.fillStyle = '#000'; g.fillStyle = c; g.fillRect(0, 0, 1, 1); const d = g.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const over = (f, b) => [f[0] * f[3] + b[0] * (1 - f[3]), f[1] * f[3] + b[1] * (1 - f[3]), f[2] * f[3] + b[2] * (1 - f[3]), 1];
  const lum = c => { const l = c.slice(0, 3).map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * l[0] + 0.7152 * l[1] + 0.0722 * l[2]; };
  const hex = c => '#' + c.slice(0, 3).map(v => Math.round(v).toString(16).padStart(2, '0')).join('');
  const bgOf = el => {
    const chain = [];
    for (let e = el; e; e = e.parentElement) { const c = rgba(getComputedStyle(e).backgroundColor); if (c[3] > 0) { chain.push(c); if (c[3] === 1) break; } }
    let b = [255, 255, 255, 1];
    for (let i = chain.length - 1; i >= 0; i--) b = over(chain[i], b);
    return b;
  };
  const shown = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  return specs.map(sp => {
    const el = [...document.querySelectorAll(sp.sel)].filter(shown)[0];
    if (!el) return { name: sp.name, missing: true };
    const bg = bgOf(el), fg = over(rgba(getComputedStyle(el)[sp.prop || 'color']), bg);
    const [a, b] = [lum(fg), lum(bg)].sort((x, y) => y - x);
    return { name: sp.name, bar: sp.bar, ratio: +((a + 0.05) / (b + 0.05)).toFixed(2), fg: hex(fg), bg: hex(bg) };
  });
};
// The text and marks every mode must keep readable: 4.5 for text, 3 for large figures and the series colours.
const PAIRS = [
  { name: 'title', sel: '#h1', bar: 4.5 },
  { name: 'body text', sel: '#film-lead', bar: 4.5 },
  { name: 'muted text', sel: '#foot-tools', bar: 4.5 },
  { name: 'muted label (region tab)', sel: '.tab[aria-pressed="false"]', bar: 4.5 },
  { name: 'eyebrow', sel: '#frame-eyebrow', bar: 4.5 },
  { name: 'header link', sel: '#to-film', bar: 4.5 },
  { name: 'link in prose', sel: '#foot-code a', bar: 4.5 },
  { name: 'language pill', sel: '#lang-seg button[aria-pressed="false"]', bar: 4.5 },
  { name: 'pressed button', sel: '.seg button[aria-pressed="true"]', bar: 4.5 },
  { name: 'chart axis text', sel: '.chart text', bar: 4.5, prop: 'fill' },
  { name: 'seabed figure (large)', sel: '#n-land .value', bar: 3 },
  { name: 'water figure (large)', sel: '#n-level .value', bar: 3 },
  { name: 'seabed series line', sel: '#c-land .series', bar: 3, prop: 'stroke' },
  { name: 'water series line', sel: '#c-level .series', bar: 3, prop: 'stroke' },
];
const contrast = (page, specs = PAIRS) => page.evaluate(CONTRAST_FN, specs);
async function open(browser, vp, url, opts = {}) {
  const ctx = await browser.newContext(VP[vp]);
  await seedTheme(ctx);
  const page = await ctx.newPage();
  const log = { console: [], failed: [], bad: [], bytes: 0, reqs: 0 };
  page.on('console', m => { if (['error', 'warning'].includes(m.type())) log.console.push(m.type() + ': ' + m.text()); });
  page.on('pageerror', e => log.console.push('pageerror: ' + e.message));
  page.on('requestfailed', r => log.failed.push(r.url()));
  page.on('response', r => { if (r.status() >= 400) log.bad.push(r.status() + ' ' + r.url()); });
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Network.enable');
  cdp.on('Network.loadingFinished', e => { log.bytes += e.encodedDataLength; log.reqs++; });
  if (opts.cache === false) await cdp.send('Network.setCacheDisabled', { cacheDisabled: true });
  await page.goto(url || URL, { waitUntil: 'load' });
  return { ctx, page, log, cdp };
}
const results = [];
function check(name, ok, detail) {
  const line = (ok ? 'PASS ' : 'FAIL ') + name + (detail !== undefined && (!ok || process.env.V) ? ': ' + detail : '');
  console.log(line); results.push({ name, ok, detail });
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
module.exports = { launch, open, seedTheme, contrast, PAIRS, check, sleep, data, fut, isl, D, SITE, URL, VP, results };
