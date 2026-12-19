const L = require('./lib'); const { check, sleep, D } = L;
(async () => {
  const b = await L.launch();
  const { ctx, page } = await L.open(b, 'desktop', L.URL + '?year=2003'); await sleep(1500);
  // contrast of the pairs the page shows in this mode, from computed styles; text 4.5, large figures and series lines 3
  const MODE = await page.evaluate(() => window.caspianTheme());
  const pairs = await L.contrast(page);
  for (const p of pairs) {
    if (p.missing) { check(`${MODE}: ${p.name} found`, false, 'no visible match'); continue; }
    console.log(`contrast ${MODE} ${p.name}: ${p.ratio} (${p.fg} on ${p.bg}, needs ${p.bar})`);
    check(`${MODE}: ${p.name} contrast ${p.ratio} >= ${p.bar}`, p.ratio >= p.bar, `${p.fg} on ${p.bg}`);
  }
  const names = await page.evaluate(() => [...document.querySelectorAll('button, input, [role=img], [role=tab]')].map(e => ({ t: e.tagName + (e.id ? '#' + e.id : '') + ':' + (e.textContent || '').trim().slice(0, 12), n: e.getAttribute('aria-label') || (e.labels && e.labels[0] && e.labels[0].textContent) || e.textContent.trim() })).filter(x => !x.n));
  check('all buttons/inputs/imgs have an accessible name', names.length === 0, JSON.stringify(names));
  const a = await page.evaluate(() => { const s = document.getElementById('slider'); return { now: s.getAttribute('aria-valuenow'), text: s.getAttribute('aria-valuetext'), val: s.value, min: s.min, max: s.max }; });
  console.log('slider aria: valuetext=', a.text, 'value=', a.val, '(screen reader reads "' + (a.text || a.val) + '" for year 2003)');
  const tabs = await page.evaluate(() => ({ tablist: !!document.querySelector('[role=tablist]'), controls: !!document.querySelector('[role=tab][aria-controls]'), tabindexes: [...document.querySelectorAll('[role=tab]')].map(t => t.tabIndex), pressed: [...document.querySelectorAll('[aria-pressed]')].length, yearLive: document.getElementById('year').getAttribute('aria-live'), futureDisabledNow: document.querySelector('[data-mode=future]').disabled }));
  console.log('tabs:', JSON.stringify(tabs));
  // checkbox label click
  const before = await page.isChecked('#newisl'); await page.click('#o-new'); const after = await page.isChecked('#newisl');
  check('clicking "New islands" label text toggles checkbox', before !== after, `${before}->${after}`);
  await page.click('#o-new');
  // keyboard-only tab walk
  await page.evaluate(() => document.activeElement.blur()); const order = [];
  for (let i = 0; i < 16; i++) { await page.keyboard.press('Tab'); order.push(await page.evaluate(() => { const e = document.activeElement; const cs = getComputedStyle(e); return (e.id || e.dataset.id || e.dataset.mode || e.dataset.view || e.textContent.trim().slice(0, 10) || e.tagName) + (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0 ? '' : '[NO-OUTLINE]'); })); }
  console.log('tab order:', order.join(' > '));
  // keyboard activate region tab, view toggle, Play with Space
  await page.focus('.tab[data-id="absheron"]'); await page.keyboard.press('Enter');
  check('Enter on region tab selects it', (await page.textContent('.tab[aria-pressed=true]')) === 'Absheron');
  await page.focus('[data-view=photo]'); await page.keyboard.press('Space');
  check('Space on Satellite photo toggles view', (await page.getAttribute('[data-view=photo]', 'aria-pressed')) === 'true');
  await page.focus('#play'); await page.keyboard.press('Space'); await sleep(900);
  const playing = await page.textContent('#play'); await page.keyboard.press('Space');
  check('Space on Play starts/stops playback', playing === 'Pause' && (await page.textContent('#play')) === 'Play', playing);
  // islands: keyboard reachable?
  const focusableBoxes = await page.evaluate(() => [...document.querySelectorAll('.box')].filter(b => b.tabIndex >= 0 || b.getAttribute('tabindex') !== null).length);
  console.log('island boxes keyboard focusable:', focusableBoxes, 'of', await page.locator('.box').count());
  // focus outline visible on slider/checkbox/play screenshot
  await page.focus('#slider'); await page.keyboard.press('Tab');
  await page.screenshot({ path: D + '/shots/focus_play.png', clip: { x: 0, y: 0, width: 1280, height: 200 } });
  // reduced motion? zoom 200% check overflow
  await ctx.close();
  // 200% zoom equivalent: viewport 640x360
  const c2 = await b.newContext({ viewport: { width: 640, height: 360 } }); const p2 = await c2.newPage(); await p2.goto(L.URL); await sleep(1200);
  const z = await p2.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: innerWidth, mapH: document.getElementById('canvas').getBoundingClientRect().height }));
  console.log('640x360 (≈200% zoom):', JSON.stringify(z));
  await c2.close(); await b.close();
  process.exitCode = L.results.some(r => !r.ok) ? 1 : 0;
})();
