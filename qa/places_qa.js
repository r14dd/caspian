const { launch, open, check, sleep } = require('./lib.js');
const OUT = require('path').join(__dirname, '..', 'out', 'qa-places') + '/';
const URL = require('./lib').URL;
(async () => {
  const b = await launch();
  for (const vp of ['desktop', 'phone']) {
    const { ctx, page, log } = await open(b, vp, URL);
    await page.waitForSelector('#places:not([hidden]) .place', { timeout: 15000 });
    await sleep(1500);
    const rows = await page.$$eval('.place', els => els.map(e => ({ nm: e.querySelector('.nm').textContent, v: e.querySelector('.val').textContent, w: e.querySelector('.bar i').style.width, h: e.getBoundingClientRect().height })));
    check(vp + ' rows 1..12', rows.length >= 1 && rows.length <= 12, rows.length);
    console.log(vp, JSON.stringify(rows.slice(0, 4)));
    check(vp + ' first bar 100%', rows[0].w === '100%', rows[0].w);
    if (vp === 'phone') check(vp + ' row >=44px', rows.every(r => r.h >= 44), Math.min(...rows.map(r => r.h)));
    const ov = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    check(vp + ' no overflow', ov <= 0, ov);
    await page.locator('#places').scrollIntoViewIfNeeded();
    await sleep(300);
    await page.screenshot({ path: OUT + vp + '_list.png' });
    // click a row in a different region than the current (kura is default); Ay Isigi is Absheron
    const target = vp === 'desktop' ? 'Pirşağı' : 'Göyşaban';
    const before = await page.$eval('#tabs [aria-pressed=true]', e => e.dataset.id);
    await page.locator('.place', { hasText: target }).click();
    await sleep(600);
    const after = await page.$eval('#tabs [aria-pressed=true]', e => e.dataset.id);
    const ring = await page.$eval('#ring', e => ({ hidden: e.hidden, l: e.style.left, t: e.style.top, r: e.getBoundingClientRect().toJSON() }));
    const st = await page.$eval('#stage', e => e.getBoundingClientRect().toJSON());
    console.log(vp, 'region', before, '->', after, JSON.stringify(ring));
    check(vp + ' click changes region', before !== after, before + '->' + after);
    check(vp + ' ring visible', !ring.hidden);
    check(vp + ' ring inside stage', ring.r.x > st.x && ring.r.x < st.x + st.width && ring.r.y > st.y && ring.r.y < st.y + st.height);
    await sleep(500);
    await page.screenshot({ path: OUT + vp + '_clicked.png' });
    await sleep(3300);
    const gone = await page.$eval('#ring', e => e.hidden);
    check(vp + ' ring gone after 4s', gone);
    // keyboard: focus a row and press Enter
    await page.locator('.place').nth(2).focus();
    await page.keyboard.press('Enter');
    await sleep(300);
    check(vp + ' Enter shows ring', !(await page.$eval('#ring', e => e.hidden)));
    // AZ
    await page.click('#lang-seg [data-lang=az]');
    await sleep(500);
    const az = await page.evaluate(() => ({ t: document.getElementById('t-places').textContent, n: document.getElementById('places-note').textContent, c: document.getElementById('places-credit').textContent, first: document.querySelector('.place .nm').textContent, v: document.querySelector('.place .val').textContent }));
    console.log(vp, JSON.stringify(az));
    check(vp + ' AZ title', az.t.startsWith('1995-ci ildən bəri'), az.t);
    await page.locator('#places').scrollIntoViewIfNeeded();
    await page.screenshot({ path: OUT + vp + '_az.png' });
    const ov2 = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    check(vp + ' AZ no overflow', ov2 <= 0, ov2);
    const real = log.console.filter(x => !/404/.test(x));
    check(vp + ' no console errors', real.length === 0, JSON.stringify(real));
    console.log(vp, 'bad', JSON.stringify(log.bad));
    await ctx.close();
  }
  // widths
  for (const w of [320, 600, 1920]) {
    const ctx = await b.newContext({ viewport: { width: w, height: 800 } });
    const page = await ctx.newPage();
    await page.goto(URL);
    await page.waitForSelector('#places:not([hidden]) .place');
    await sleep(800);
    const ov = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    check('width ' + w + ' no overflow', ov <= 0, ov);
    if (w === 320) { await page.locator('#places').scrollIntoViewIfNeeded(); await page.screenshot({ path: OUT + 'w320.png' }); }
    await ctx.close();
  }
  // missing places.json
  const ctx = await b.newContext({ viewport: { width: 1280, height: 720 } });
  const page = await ctx.newPage();
  await page.route('**/places.json', r => r.fulfill({ status: 200, contentType: 'application/json', body: '{"places":[]}' }));
  await page.goto(URL); await sleep(2500);
  check('empty places hides section', await page.$eval('#places', e => e.hidden));
  const p2 = await ctx.newPage();
  await p2.route('**/places.json', r => r.fulfill({ status: 404, body: 'no' }));
  await p2.goto(URL); await sleep(2500);
  check('missing places hides section', await p2.$eval('#places', e => e.hidden));
  await b.close();
  process.exitCode = require('./lib').results.some(r => !r.ok) ? 1 : 0;
  console.log('done');
})().catch(e => { console.error(e); process.exit(1); });
