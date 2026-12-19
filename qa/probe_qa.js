// Point probe: hover and tap the picture, check the card against site/history bits read independently.
const L = require('./lib'); const { check, sleep } = L;
const fs = require('fs');
const H = JSON.parse(fs.readFileSync(L.SITE + '/history.json'));
(async () => {
  const b = await L.launch();
  for (const vp of ['desktop', 'phone']) {
    const { ctx, page, log } = await L.open(b, vp, L.URL + '?region=kura&view=photo&year=2020');
    await page.waitForFunction(() => document.getElementById('stage').classList.contains('probe-on'), null, { timeout: 10000 });
    check(vp + ' hint shown', await page.evaluate(() => !document.getElementById('probe-hint').hidden));
    const box = await page.locator('#canvas').boundingBox();
    const pts = { sea: [0.9, 0.5], land: [0.15, 0.08], shelf: [0.47, 0.62] };
    const seen = {};
    for (const [name, [fx, fy]] of Object.entries(pts)) {
      const x = box.x + 1 + (box.width - 2) * fx, y = box.y + 1 + (box.height - 2) * fy;
      if (vp === 'desktop') await page.mouse.move(x, y); else await page.touchscreen.tap(x, y);
      await sleep(150);
      const r = await page.evaluate(() => { const c = document.getElementById('probe'); return { hidden: c.hidden, verdict: (c.querySelector('.verdict') || {}).textContent, now: (c.querySelector('.now') || {}).textContent,
        cells: [...c.querySelectorAll('.strip i')].map(i => i.classList.contains('w') ? 1 : 0).join(''), cur: [...c.querySelectorAll('.strip i')].findIndex(i => i.classList.contains('cur')),
        inside: (() => { const a = c.getBoundingClientRect(), s = document.getElementById('stage').getBoundingClientRect(); return a.left >= s.left - 1 && a.right <= s.right + 1 && a.top >= s.top - 1 && a.bottom <= s.bottom + 1; })() }; });
      seen[name] = r;
      check(`${vp} ${name} card open, ${H.years.length} cells, inside the picture`, !r.hidden && r.cells.length === H.years.length && r.inside, JSON.stringify(r));
      check(`${vp} ${name} current year marked`, r.cur === H.years.indexOf(2020) && r.now.startsWith('2020: '), r.cur + ' ' + r.now);
    }
    check(vp + ' open sea reads water every year', /^1+$/.test(seen.sea.cells) && seen.sea.verdict === 'Water in all ' + H.years.length + ' years', seen.sea.verdict);
    check(vp + ' inland reads land every year', /^0+$/.test(seen.land.cells) && seen.land.verdict === 'Land in all ' + H.years.length + ' years', seen.land.verdict);
    console.log(vp, 'shelf:', seen.shelf.verdict, seen.shelf.cells);
    await page.screenshot({ path: require('path').join(__dirname, '..', 'out', 'qa-probe', 'probe_' + vp + '.png') });
    await page.click('[data-view=test]'); await sleep(400);
    check(vp + ' probe off in model test', await page.evaluate(() => document.getElementById('probe').hidden && document.getElementById('probe-hint').hidden));
    check(vp + ' no console errors', log.console.length === 0, log.console.join('|'));
    await ctx.close();
  }

  // Scan view: the readout's final numbers against the mask on the canvas, the island count against the boxes drawn.
  {
    const { ctx, page, log } = await L.open(b, 'desktop', L.URL + '?region=kura&view=photo&year=2009&islands=1');
    await page.waitForFunction(() => document.getElementById('stage').classList.contains('code') && !document.getElementById('sweep').hidden, null, { timeout: 10000 });
    const mid = await page.evaluate(() => ({ p: +getComputedStyle(document.getElementById('stage')).getPropertyValue('--scan'), clip: getComputedStyle(document.getElementById('scv')).clipPath }));
    check('scan sweep runs and clips the mask', mid.p < 1 && mid.clip.startsWith('inset('), JSON.stringify(mid));
    await page.waitForFunction(() => document.getElementById('sweep').hidden, null, { timeout: 6000 });
    const end = await page.evaluate(() => {
      const c = document.getElementById('scv'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let wet = 0, dry = 0;
      for (let i = 0; i < d.length; i += 4) if (d[i + 3]) { if (d[i] < d[i + 2]) wet++; else dry++; }
      return { text: document.getElementById('readout').textContent, wet, dry, px: c.width * c.height, boxes: document.querySelectorAll('#boxes .box').length, line: document.getElementById('isl-line').textContent };
    });
    const num = s => +s.replace(/[^0-9]/g, '');
    const rows = end.text.split('\n');
    check('scan readout: every pixel scanned', num(rows[1]) === end.px, rows[1] + ' vs ' + end.px);
    check('scan readout: water count is the mask on screen', num(rows[2].split('px')[0]) === end.wet && end.wet > 0, rows[2] + ' vs ' + end.wet);
    const m = /islands (\d+) of (\d+) present/.exec(rows[3] || '');
    check('scan readout: islands present equal the boxes drawn', !!m && +m[1] === end.boxes && end.boxes > 0, rows[3] + ' vs ' + end.boxes);
    check('scan readout: island total equals the panel line', !!m && end.line.includes(': ' + m[2] + ' island'), rows[3] + ' vs ' + end.line);
    check('scan readout: dried-since-1995 count is the red mask on screen', /^dried /.test(rows[4] || '') && num(rows[4].split('px')[0]) === end.dry && end.dry > 0, rows[4] + ' vs ' + end.dry);
    await page.click('#rescan');
    check('scan again restarts the sweep', await page.evaluate(() => !document.getElementById('sweep').hidden));
    await page.goto(L.URL + '?region=kura&view=photo&year=2026&islands=1&scan=0'); await sleep(1200);
    check('year with no island left reads 0 of 3', (await page.evaluate(() => document.getElementById('readout').textContent)).split('\n')[3] === 'islands 0 of 3 present');
    await page.goto(L.URL + '?region=kura&view=photo&year=2026&code=0'); await sleep(1200);
    check('code=0 hides mask, readout and scan-again', await page.evaluate(() => document.getElementById('readout').hidden && document.getElementById('rescan').hidden && getComputedStyle(document.getElementById('scv')).visibility === 'hidden'));
    check('scan view no console errors', log.console.length === 0, log.console.join('|'));
    await ctx.close();
  }
  await b.close();
  process.exitCode = L.results.some(r => !r.ok) ? 1 : 0;
})();
