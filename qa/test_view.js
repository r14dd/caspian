const { launch, open, check, sleep, D } = require('./lib');
const fs = require('fs');
const H = JSON.parse(fs.readFileSync(require('path').join(__dirname, '..', 'site', 'hindcast.json')));
const OUT = require('path').join(__dirname, '..', 'out', 'qa-test-view') + '/';
const B = require('./lib').URL;
const VP = require('./lib').VP;
VP.p320 = { viewport: { width: 320, height: 640 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 };
const area = v => (v >= 100 ? v.toFixed(0) : v.toFixed(1)) + ' km²';
async function ready(page, kind) {
  await page.waitForFunction(k => { const s = document.getElementById('stage'); return s.dataset.kind === k && !s.classList.contains('loading') && s.dataset.drawnYear !== ''; }, kind, { timeout: 15000 });
}
async function overflow(page) {
  return page.evaluate(() => ({ doc: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    seg: [...document.querySelectorAll('#view-seg button')].filter(b => b.offsetParent).some(b => b.scrollWidth > b.clientWidth + 1),
    bodyW: document.body.scrollWidth, vw: innerWidth,
    offscreen: [...document.querySelectorAll('#view-seg, #legend, #c-test svg, #t-honest, #t-score')].filter(e => e.offsetParent).some(e => e.getBoundingClientRect().right > innerWidth + 0.5) }));
}
(async () => {
  const br = await launch();
  const bad = [];
  // direct links, 4 regions, desktop
  for (const rid of ['kura', 'coast', 'absheron', 'gizil']) {
    const { ctx, page, log } = await open(br, 'desktop', B + '?view=test&region=' + rid);
    const reqs = []; page.on('response', r => { if (r.url().includes('hindcast/')) reqs.push(r.status() + ' ' + r.url().split('/').pop()); });
    await ready(page, 'test');
    const row = H.by_region[rid];
    const txt = await page.evaluate(() => ({ year: document.getElementById('year').textContent, score: document.getElementById('t-score').textContent,
      sub: document.getElementById('t-sub').textContent, legend: document.getElementById('legend').innerText, intro: document.getElementById('t-intro').textContent,
      honest: document.getElementById('t-honest').textContent, title: document.getElementById('t-test').textContent,
      playHidden: document.getElementById('play').offsetParent === null, scrubHidden: document.querySelector('.scrub').offsetParent === null,
      oNew: document.getElementById('o-new').offsetParent === null, oShore: document.getElementById('o-shore').offsetParent === null,
      numbers: document.getElementById('numbers').offsetParent === null, charts: document.getElementById('past-charts').offsetParent === null,
      places: document.getElementById('places').offsetParent !== null, method: document.getElementById('method').offsetParent !== null,
      pressed: document.querySelector('#view-seg [aria-pressed=true]').dataset.view, url: location.search,
      green: (() => { const c = document.getElementById('canvas'); const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0, m = 0; for (let i = 0; i < d.length; i += 4 * 97) { if (d[i] === 0x2e && d[i + 1] === 0x8b && d[i + 2] === 0x57) n++; if (d[i] === 0xb0 && d[i + 1] === 0x30 && d[i + 2] === 0x8a) m++; } return [n, m, c.width, c.height]; })(),
      bars: [...document.querySelectorAll('#c-test g[role=img]')].map(g => g.getAttribute('aria-label')) }));
    check(rid + ' year label', txt.year === '2018 → 2026', txt.year);
    check(rid + ' headline', txt.score === 'Match score: ' + Math.round(row.f1 * 100) + ' out of 100', txt.score);
    check(rid + ' sub', txt.sub.startsWith('F1 score ' + row.f1.toFixed(2)) && txt.sub.includes('0.63–0.74'), txt.sub);
    check(rid + ' legend km2', [row.hit_km2, row.miss_km2, row.false_alarm_km2].every(v => txt.legend.includes(area(v))), txt.legend.replace(/\n/g, ' | '));
    check(rid + ' controls hidden', txt.playHidden && txt.scrubHidden && txt.oNew && txt.oShore && txt.numbers && txt.charts, JSON.stringify(txt));
    check(rid + ' places/method stay', txt.places && txt.method);
    check(rid + ' hindcast png 200', reqs.length >= 1 && reqs.every(r => r.startsWith('200 ') && r.endsWith(rid + '.png')), reqs.join());
    check(rid + ' green+magenta pixels', txt.green[0] > 0 && txt.green[1] > 0, txt.green.join());
    check(rid + ' pressed/url', txt.pressed === 'test' && txt.url.includes('view=test'), txt.pressed + txt.url);
    check(rid + ' bars', JSON.stringify(txt.bars) === JSON.stringify(['Even retreat everywhere: 0.491', 'Each beach keeps its slope: 0.581', 'Trained model: 0.685']), JSON.stringify(txt.bars));
    check(rid + ' honest', txt.honest.includes('15 cases') && txt.honest.includes('It passed 12.') && txt.honest.includes('up to 29%'), txt.honest);
    if (rid === 'kura') { check('intro', txt.intro === 'The model saw the coast only up to 2018. It was asked where new land would appear as the sea fell another 1.2 m. This is how it did by 2026.', txt.intro);
      await page.screenshot({ path: OUT + 'desktop_kura_test.png' }); }
    if (rid === 'coast') await page.screenshot({ path: OUT + 'desktop_coast_test.png' });
    check(rid + ' console/net clean', log.console.length === 0 && log.failed.length === 0 && log.bad.length === 0, JSON.stringify(log));
    await ctx.close();
  }
  // tooltip + tabs inside test view
  {
    const { ctx, page, log } = await open(br, 'desktop', B + '?view=test&region=kura');
    await ready(page, 'test');
    const tip = async i => { await page.locator('#c-test g[role=img]').nth(i).focus(); return page.evaluate(() => { const t = document.querySelector('#c-test .tip'); return t.style.display === 'none' ? null : t.textContent; }); };
    check('tooltip focus', (await tip(2)) === 'Trained model: 0.685', await tip(2));
    await page.locator('#c-test g[role=img]').nth(0).hover();
    const t0 = await page.evaluate(() => document.querySelector('#c-test .tip').textContent);
    check('tooltip hover', t0 === 'Even retreat everywhere: 0.491', t0);
    for (const rid of ['coast', 'absheron', 'gizil', 'kura']) {
      await page.click('#tabs [data-id=' + rid + ']');
      await page.waitForFunction(r => { const s = document.getElementById('stage'); return s.dataset.kind === 'test' && !s.classList.contains('loading') && document.getElementById('canvas').getAttribute('aria-label').includes(r); }, { coast: 'Whole coast', absheron: 'Absheron', gizil: 'Gizil', kura: 'Kura' }[rid] || rid, { timeout: 10000 }).catch(() => {});
      await sleep(300);
      const r = await page.evaluate(() => ({ s: document.getElementById('t-score').textContent, l: document.getElementById('legend').innerText, c: [canvas.width, canvas.height] }));
      const row = H.by_region[rid];
      check('tab ' + rid + ' numbers', r.s === 'Match score: ' + Math.round(row.f1 * 100) + ' out of 100' && r.l.includes(area(row.hit_km2)), r.s + ' / ' + r.l.replace(/\n/g, '|'));
    }
    // regression sequence
    await page.click('#view-seg [data-view=rings]'); await ready(page, 'rings');
    await page.check('#newisl');
    await page.evaluate(() => { const sl = document.getElementById('slider'); sl.value = document.getElementById('slider').min >= 0 ? 2010 - 1990 : 0; sl.dispatchEvent(new Event('input')); });
    await sleep(1500);
    check('islands boxes on in rings', await page.evaluate(() => document.querySelectorAll('#boxes .box').length) > 0);
    await page.click('#view-seg [data-view=test]'); await ready(page, 'test'); await sleep(300);
    check('islands boxes off in test', await page.evaluate(() => document.querySelectorAll('#boxes .box').length === 0));
    await page.keyboard.press('Escape'); await page.locator('body').click({ position: { x: 5, y: 5 } });
    const yb = await page.evaluate(() => document.getElementById('slider').value);
    await page.keyboard.press('ArrowLeft'); await sleep(200);
    check('arrow inert', await page.evaluate(() => document.getElementById('slider').value) === yb && (await page.evaluate(() => document.getElementById('year').textContent)) === '2018 → 2026');
    check('mode switch shown (future view is on)', await page.evaluate(() => document.getElementById('mode-seg').offsetParent !== null));
    for (const [v, kind] of [['rings', 'rings'], ['photo', 'photo'], ['map', 'map']]) {
      await page.click('#view-seg [data-view=' + v + ']'); await ready(page, kind);
      const r = await page.evaluate(() => ({ num: document.getElementById('numbers').offsetParent !== null, ch: document.getElementById('past-charts').offsetParent !== null,
        leg: document.getElementById('legend-rows').innerText.length > 0 && !document.getElementById('legend').classList.contains('test'), tb: document.getElementById('test-body').offsetParent === null,
        ti: document.getElementById('t-intro').offsetParent === null, play: document.getElementById('play').offsetParent !== null, sc: document.querySelector('.scrub').offsetParent !== null,
        isl: document.getElementById('o-new').offsetParent !== null, shore: document.getElementById('o-shore').offsetParent !== null, year: document.getElementById('year').textContent, nv: document.querySelector('#n-land .value').textContent }));
      check(v + ' view restored', r.num && r.ch && r.leg && r.tb && r.ti && r.play && r.sc && r.isl && (v === 'photo' ? r.shore : !r.shore) && !r.year.includes('→'), JSON.stringify(r));
    }
    await page.click('#view-seg [data-view=rings]'); await ready(page, 'rings');
    await page.evaluate(() => { const sl = document.getElementById('slider'); sl.value = 20; sl.dispatchEvent(new Event('input')); });
    await sleep(1500);
    check('islands toggle boxes', await page.evaluate(() => document.querySelectorAll('#boxes .box').length) > 0);
    // places click
    const nb = await page.evaluate(() => document.querySelectorAll('#places-list .place').length);
    await page.click('#places-list .place >> nth=1'); await sleep(500);
    check('places click ring', nb > 0 && await page.evaluate(() => !document.getElementById('ring').hidden));
    // AZ
    await page.click('#lang-seg [data-lang=az]'); await sleep(300);
    check('AZ tab labels', await page.evaluate(() => document.getElementById('view-seg').innerText.includes('Modelin sınağı') && document.getElementById('h1').textContent.includes('Xəzər')));
    await page.click('#view-seg [data-view=test]'); await ready(page, 'test');
    const az = await page.evaluate(() => ({ i: document.getElementById('t-intro').textContent, s: document.getElementById('t-score').textContent, sub: document.getElementById('t-sub').textContent, l: document.getElementById('legend').innerText, h: document.getElementById('t-honest').textContent, tt: document.getElementById('t-test').textContent, b: [...document.querySelectorAll('#c-test g[role=img]')].map(g => g.getAttribute('aria-label')), yr: document.getElementById('year').textContent, lab: document.getElementById('canvas').getAttribute('aria-label') }));
    console.log(JSON.stringify(az, null, 1));
    await page.screenshot({ path: OUT + 'desktop_az_test.png' });
    await page.click('#lang-seg [data-lang=en]'); await sleep(200);
    check('main flow console clean', log.console.length === 0 && log.failed.length === 0 && log.bad.length === 0, JSON.stringify(log));
    await ctx.close();
  }
  // default view regression
  {
    const { ctx, page, log } = await open(br, 'desktop', B);
    await ready(page, 'photo'); await sleep(500);
    await page.screenshot({ path: OUT + 'desktop_default.png' });
    const o = await overflow(page);
    check('default 1280 no overflow', o.doc <= 0 && !o.seg, JSON.stringify(o));
    check('default 4 buttons', await page.evaluate(() => document.querySelectorAll('#view-seg button').length) === 4);
    check('default clean', log.console.length === 0 && log.failed.length === 0 && log.bad.length === 0, JSON.stringify(log));
    await ctx.close();
  }
  // overflow phones, both langs, test + default
  for (const vp of ['p320', 'phone']) for (const lang of ['en', 'az']) for (const rid of ['kura', 'coast']) {
    const { ctx, page, log } = await open(br, vp, B + '?view=test&region=' + rid + '&lang=' + lang);
    await ready(page, 'test'); await sleep(300);
    const o = await overflow(page);
    check(vp + ' ' + lang + ' ' + rid + ' test no overflow', o.doc <= 0 && !o.seg && !o.offscreen, JSON.stringify(o));
    const tap = await page.evaluate(() => [...document.querySelectorAll('#tabs .tab, #view-seg button, #lang-seg button, #c-test g[role=img] rect.row')].filter(e => e.getBoundingClientRect().width).map(e => [e.textContent.trim().slice(0, 14) || 'row', Math.round(e.getBoundingClientRect().height)]).filter(x => x[1] < 44));
    check(vp + ' ' + lang + ' tap>=44', tap.length === 0, JSON.stringify(tap));
    if (vp === 'phone' && lang === 'en' && rid === 'kura') await page.screenshot({ path: OUT + 'phone_kura_test.png', fullPage: true });
    if (vp === 'p320' && lang === 'az' && rid === 'kura') await page.screenshot({ path: OUT + 'phone320_az_kura_test.png', fullPage: true });
    check(vp + ' clean', log.console.length === 0 && log.failed.length === 0 && log.bad.length === 0, JSON.stringify(log));
    await ctx.close();
  }
  for (const vp of ['p320', 'phone']) {
    const { ctx, page } = await open(br, vp, B);
    await ready(page, 'photo'); await sleep(300);
    const o = await overflow(page);
    check(vp + ' default no overflow', o.doc <= 0 && !o.seg, JSON.stringify(o));
    await ctx.close();
  }
  // missing hindcast.json
  {
    const { ctx, page, log } = await open(br, 'desktop', B + '?view=test');
    await ctx.close();
    const c2 = await br.newContext(VP.desktop); const p2 = await c2.newPage();
    await p2.route('**/hindcast.json', r => r.fulfill({ status: 404, body: 'no' }));
    const errs = []; p2.on('pageerror', e => errs.push(e.message));
    await p2.goto(B + '?view=test'); await ready(p2, 'photo');
    check('missing json: 3 buttons, falls back', await p2.evaluate(() => document.querySelectorAll('#view-seg button').length) === 3 && errs.length === 0);
    await c2.close();
  }
  await br.close();
  console.log('FAILS', results_fail());
  process.exitCode = results_fail() ? 1 : 0;
  function results_fail() { return require('./lib').results.filter(r => !r.ok).length; }
})().catch(e => { console.error('CRASH', e); process.exit(1); });
