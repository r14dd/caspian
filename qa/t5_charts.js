const L = require('./lib'); const { check, sleep, D } = L;
const by = {}; L.data.series.forEach(s => by[s.year] = s);
const fmtLevel = v => (v < 0 ? '−' : '') + Math.abs(v).toFixed(2) + ' m';
const fmtArea = v => v.toLocaleString('en-US', { minimumFractionDigits: v >= 100 ? 0 : 1, maximumFractionDigits: v >= 100 ? 0 : 1 }) + ' km²';
(async () => {
  const b = await L.launch();
  for (const vp of ['desktop', 'phone']) {
    const { ctx, page } = await L.open(b, vp, L.URL + '?region=coast&year=2010');
    await sleep(1200);
    // the land chart plots the open region's series (the whole coast here, which is land_gained_km2) and the level chart the change against the 1995 level
    for (const [cid, get, fmt] of [['c-land', s => s.land_gained_km2, fmtArea], ['c-level', s => s.level_change_m, fmtLevel]]) {
      await page.locator('#' + cid).scrollIntoViewIfNeeded();
      let bad = [];
      for (let y = 1990; y <= 2026; y++) {
        // compute x of year from marker geometry: use svg rect, plot m.l=48, m.r=16
        const g = await page.evaluate(([cid]) => { const r = document.querySelector('#' + cid + ' svg').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }, [cid]);
        const x = g[0] + 48 + (g[2] - 64) * (y - 1990) / 36, yy = g[1] + g[3] / 2;
        await page.mouse.move(x, yy);
        const tip = await page.evaluate(cid => { const t = document.querySelector('#' + cid + ' .tip'); return t.style.display === 'none' ? null : t.textContent; }, cid);
        const v = get(by[y]);
        const exp = y + ': ' + (v === null ? 'no data' : fmt(v));
        if (tip !== exp) bad.push(`${y}: got "${tip}" want "${exp}"`);
      }
      check(`${vp} ${cid} hover tooltip matches data.json for all 37 years`, bad.length === 0, bad.slice(0, 3).join(' | '));
    }
    // tooltip within chart bounds?
    // click sets year
    for (const [cid, y] of [['c-land', 2000], ['c-level', 1992], ['c-level', 2026], ['c-land', 1990]]) {
      const g = await page.evaluate(cid => { const r = document.querySelector('#' + cid + ' svg').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }, cid);
      const x = g[0] + 48 + (g[2] - 64) * (y - 1990) / 36, yy = g[1] + g[3] / 2;
      if (vp === 'phone') await page.touchscreen.tap(x, yy); else await page.mouse.click(x, yy);
      await sleep(80);
      const s = await page.evaluate(() => ({ yr: document.getElementById('year').textContent, sl: +document.getElementById('slider').value, lv: document.querySelector('#n-level .value').textContent, land: document.querySelector('#n-land .value').textContent,
        marks: [...document.querySelectorAll('.mark line')].map(l => +(+l.getAttribute('x1')).toFixed(1)), W: [...document.querySelectorAll('#past-charts svg')].map(s=>+s.getAttribute('width')) }));
      const expx = s.W.map(w => +(48 + (w - 64) * (y - 1990) / 36).toFixed(1));
      check(`${vp} click ${cid} @${y} sets year and both markers`, s.yr == y && s.sl === y - 1990 && s.marks.slice(0,2).every((m, i) => Math.abs(m - expx[i]) < 0.2), JSON.stringify({ s, expx }));
      if (y <= 1992) console.log(`${vp} year ${y}: level shows "${s.lv}", land "${s.land}"`);
    }
    // null-data year: marker dot hidden, no NaN
    await page.evaluate(() => { const s = document.getElementById('slider'); s.value = 1; s.dispatchEvent(new Event('input', { bubbles: true })); });
    const dot = await page.evaluate(() => { const d = document.querySelectorAll('.mark circle')[1]; return d.style.display + '|' + d.getAttribute('cx'); });
    console.log(vp, '1991 level marker dot (display|cx):', dot);
    const nan = await page.evaluate(() => document.getElementById('past-charts').innerHTML.includes('NaN'));
    check(`${vp} no NaN in chart svg`, !nan);
    // slider drive marker
    await page.evaluate(() => { const s = document.getElementById('slider'); s.value = 20; s.dispatchEvent(new Event('input', { bubbles: true })); });
    const m = await page.evaluate(() => [...document.querySelectorAll('.mark line')].slice(0,2).map(l => +(+l.getAttribute('x1')).toFixed(1)));
    const W = await page.evaluate(() => [...document.querySelectorAll('#past-charts svg')].map(s=>+s.getAttribute('width')));
    check(`${vp} marker follows slider (2010)`, m.every((x, i) => Math.abs(x - (48 + (W[i] - 64) * 20 / 36)) < 0.2), JSON.stringify([m, W]));
    // resize: chart width follows
    if (vp === 'desktop') { await page.setViewportSize({ width: 900, height: 700 }); await sleep(400);
      const W2 = await page.evaluate(() => [...document.querySelectorAll('#past-charts svg')].map(s=>+s.getAttribute('width')));
      const host = await page.evaluate(() => [...document.querySelectorAll('#past-charts .chart')].map(s=>s.clientWidth));
      check('desktop chart redraws to host width after resize', W2.every((w, i) => w === Math.max(host[i], 200)), JSON.stringify([W2, host]));
      await page.screenshot({path: D+'/shots/chart_900.png'}); }
    await ctx.close();
  }
  await b.close();
  process.exitCode = L.results.some(r => !r.ok) ? 1 : 0;
})();
