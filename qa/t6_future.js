const L = require('./lib'); const { check, sleep, D } = L;
const fmtArea = v => v.toLocaleString('en-US', { minimumFractionDigits: v >= 100 ? 0 : 1, maximumFractionDigits: v >= 100 ? 0 : 1 }) + ' km²';
const fmtLevel = v => (v < 0 ? '−' : '') + Math.abs(v).toFixed(2) + ' m';
const f = L.fut;
(async () => {
  const b = await L.launch();
  for (const vp of ['desktop', 'phone']) {
    const { ctx, page, log } = await L.open(b, vp, L.URL + '?year=2005', { cache: false });
    await sleep(1500);
    check(`${vp} Future button enabled`, !(await page.locator('[data-mode=future]').isDisabled()));
    await page.click('[data-mode=future]'); await sleep(300);
    let bad = [];
    for (const r of L.data.regions) {
      await page.click(`.tab[data-id="${r.id}"]`); 
      await page.waitForFunction(() => !document.getElementById('stage').classList.contains('loading'), null, { timeout: 8000 }).catch(() => bad.push('timeout loading ' + r.id));
      for (let i = 0; i <= f.steps.length; i++) {
        await page.evaluate(i => { const s = document.getElementById('slider'); s.value = i; s.dispatchEvent(new Event('input', { bubbles: true })); }, i);
        // wait for this step's picture; read pixels from a copy so the test's own reads raise no browser warning
        await page.waitForFunction(i => { const g = document.getElementById('stage'); return g.dataset.drawnYear === 'f' + i && !g.classList.contains('loading'); }, i, { timeout: 8000 }).catch(() => bad.push(`timeout ${r.id}#${i}`));
        const s = await page.evaluate(() => { const c = document.getElementById('canvas'); const k2 = document.createElement('canvas'); k2.width = c.width; k2.height = c.height; const x2 = k2.getContext('2d', { willReadFrequently: true }); x2.drawImage(c, 0, 0); const d = x2.getImageData(0, 0, c.width, c.height).data; let nz = 0; for (let k = 3; k < d.length; k += 4 * 101) if (d[k]) nz++; let hash = 0; for (let k = 0; k < d.length; k += 4 * 211) hash = (hash * 31 + d[k] + d[k+1]*3 + d[k+2]*7) | 0;
          return { yr: document.getElementById('year').textContent, land: document.querySelector('#n-land .value').textContent, lvl: document.querySelector('#n-level .value').textContent, when: document.getElementById('when').textContent, status: document.getElementById('status').textContent, nz, hash, url: location.search, ar: c.getAttribute('aria-label') }; });
        const st = i ? f.steps[i - 1] : null;
        const expYr = i ? '−' + st.drop_m + ' m' : 'Today';
        const expLand = fmtArea(st ? (st.more_seabed_by_region ? st.more_seabed_by_region[r.id] : st.more_seabed_km2) : 0), expLvl = fmtLevel(st ? st.level_m : f.now_level_m);
        const yrs = st ? (st.year_early === st.year_late ? '' + st.year_early : st.year_early + '–' + st.year_late) : '';
        if (s.yr !== expYr) bad.push(`${r.id}#${i} label ${s.yr}`);
        if (s.land !== expLand) bad.push(`${r.id}#${i} land ${s.land} want ${expLand}`);
        if (s.lvl !== expLvl) bad.push(`${r.id}#${i} level ${s.lvl} want ${expLvl}`);
        if (st && !s.when.includes('around ' + yrs)) bad.push(`${r.id}#${i} sentence "${s.when}"`);
        if (s.nz === 0) bad.push(`${r.id}#${i} canvas blank`);
        if (/No image/.test(s.status)) bad.push(`${r.id}#${i} status ${s.status}`);
        if (!s.url.includes('step=' + i) || !s.url.includes('mode=future')) bad.push(`${r.id}#${i} url ${s.url}`);
      }
    }
    check(`${vp} future: 4 regions x ${f.steps.length + 1} steps load, headline/level/sentence match future.json`, bad.length === 0, bad.slice(0, 5).join(' | '));
    check(`${vp} future no 4xx / console err`, log.bad.length === 0 && log.console.filter(c=>!/favicon|404/.test(c)).length===0, log.bad.concat(log.console).join('|'));
    // headline: does today's level in future equal 2026 level in past
    // Past<->Future state
    await page.evaluate(() => { const s = document.getElementById('slider'); s.value = 4; s.dispatchEvent(new Event('input', { bubbles: true })); });
    await page.click('.tab[data-id="kura"]'); await sleep(500);
    let st = await page.evaluate(() => ({ yr: document.getElementById('year').textContent, url: location.search }));
    console.log(vp, 'future step4, switch to kura:', JSON.stringify(st));
    await page.click('[data-mode=past]'); await sleep(300);
    st = await page.evaluate(() => ({ yr: document.getElementById('year').textContent, url: location.search, max: document.getElementById('slider').max, first: document.getElementById('y-first').textContent, last: document.getElementById('y-last').textContent, tit: [...document.querySelectorAll('#past-charts, #fut-chart')].map(e=>e.hidden), isl: document.getElementById('isl-line').textContent, boxes: document.querySelectorAll('.box').length, legend: document.getElementById('legend').textContent }));
    console.log(vp, 'back to past:', JSON.stringify(st));
    check(`${vp} Past after Future restores last past year (2005)`, st.yr === '2005', st.yr);
    // Future -> back to future remembers step
    await page.click('[data-mode=future]'); await sleep(300);
    st = await page.evaluate(() => document.getElementById('year').textContent); console.log(vp, 'future re-entered shows', st);
    // Play in future
    await page.evaluate(() => { const s = document.getElementById('slider'); s.value = 0; s.dispatchEvent(new Event('input', { bubbles: true })); });
    await page.click('#play'); const t0 = Date.now();
    await page.waitForFunction(() => document.getElementById('play').textContent === 'Play', null, { timeout: 15000 }).catch(() => {});
    st = await page.evaluate(() => document.getElementById('year').textContent);
    check(`${vp} future Play stops at the last step (${Date.now() - t0}ms)`, st === '−' + f.steps[f.steps.length - 1].drop_m + ' m', st);
    // Past play then switch to Future mid-play
    await page.click('[data-mode=past]'); await page.click('#play'); await sleep(700); await page.click('[data-mode=future]'); await sleep(1500);
    st = await page.evaluate(() => ({ yr: document.getElementById('year').textContent, btn: document.getElementById('play').textContent }));
    check(`${vp} switching mode mid-Play stops playback`, st.btn === 'Play', JSON.stringify(st));
    await page.screenshot({ path: `${D}/shots/future_${vp}.png`, fullPage: true });
    await ctx.close();
  }
  // Uncertainty band on the Future chart: the forecast's retest range (future.json hindcast) drawn around the line, English and Azerbaijani
  const hc = f.hindcast, [eLo, eHi] = hc.area_error_pct_range;
  const nums = d => (d.match(/-?\d+(?:\.\d+)?/g) || []).map(Number);
  for (const lang of ['en', 'az']) {
    const { ctx, page } = await L.open(b, 'desktop', L.URL + '?lang=' + lang, { cache: false });
    await sleep(1500);
    await page.click('[data-mode=future]'); await sleep(500);
    const lastI = f.steps.length, last = f.steps[lastI - 1];
    await page.evaluate(i => { const s = document.getElementById('slider'); s.value = i; s.dispatchEvent(new Event('input', { bubbles: true })); }, lastI);
    for (const id of L.data.regions.map(r => r.id)) {
      await page.click(`.tab[data-id="${id}"]`);
      await page.waitForFunction(() => !document.getElementById('stage').classList.contains('loading'), null, { timeout: 8000 }).catch(() => {});
      await sleep(300);
      const F = last.more_seabed_by_region && typeof last.more_seabed_by_region[id] === 'number' ? last.more_seabed_by_region[id] : last.more_seabed_km2;
      const g = await page.evaluate(() => { const h = document.getElementById('c-fut'); const bd = h.querySelectorAll('.band'); const se = h.querySelector('.series'); const sv = h.querySelector('svg'); return { n: bd.length, band: bd.length ? bd[0].getAttribute('d') : '', line: se ? se.getAttribute('d') : '', H: +sv.getAttribute('height') }; });
      const tag = `${lang} ${id}`;
      check(`desktop future ${tag}: band element inside #c-fut`, g.n === 1, 'count ' + g.n);
      if (g.n !== 1) continue;
      const lp = nums(g.line), bp = nums(g.band);
      const y0 = lp[1], yF = lp[lp.length - 1], xF = lp[lp.length - 2], k = (y0 - yF) / F;
      const atLast = []; for (let i = 0; i + 1 < bp.length; i += 2) if (Math.abs(bp[i] - xF) < 0.6) atLast.push(bp[i + 1]);
      const up = Math.min(...atLast), low = Math.max(...atLast);
      const wantUp = y0 - F / (1 + eLo / 100) * k, wantLow = y0 - F / (1 + eHi / 100) * k;
      check(`desktop future ${tag}: band edges at last step are F/(1+hi/100) and F/(1+lo/100) (+-1.5 px)`, atLast.length === 2 && Math.abs(up - wantUp) <= 1.5 && Math.abs(low - wantLow) <= 1.5, `up ${up} want ${wantUp.toFixed(1)}, low ${low} want ${wantLow.toFixed(1)}`);
      check(`desktop future ${tag}: band upper edge fits inside the chart`, Math.min(...bp.filter((_, i) => i % 2)) >= 0 && Math.max(...bp.filter((_, i) => i % 2)) <= g.H, `y ${Math.min(...bp.filter((_, i) => i % 2))}..${Math.max(...bp.filter((_, i) => i % 2))} of ${g.H}`);
    }
    const cap = await page.evaluate(() => { const e = document.getElementById('t-fut-band'); if (!e) return null; const r = e.getBoundingClientRect(); return { text: e.textContent, shown: !e.hidden && r.width > 0 && r.height > 0, cls: e.className, aria: document.querySelector('#c-fut svg').getAttribute('aria-label') }; });
    check(`desktop future ${lang}: caption visible with 26, 29 and 15, styled like the other caveat lines`, !!cap && cap.shown && /26/.test(cap.text) && /29/.test(cap.text) && /15/.test(cap.text) && /\bcaveat\b/.test(cap.cls), JSON.stringify(cap));
    if (lang === 'az') check('desktop future az: caption is Azerbaijani, not the English line', !!cap && cap.text.trim() !== '' && !/Shaded|retests/.test(cap.text), cap && cap.text);
    else check('desktop future en: caption reads as the agreed line', !!cap && cap.text === `Shaded: in ${hc.tests} retests the forecast's total area came out between ${-eLo}% under and ${eHi}% over what the satellite later showed. The band applies that range to this line.`, cap && cap.text);
    check(`desktop future ${lang}: chart aria-label carries the range`, !!cap && /26/.test(cap.aria) && /29/.test(cap.aria), cap && cap.aria);
    await ctx.close();
  }
  await b.close();
  process.exitCode = L.results.some(r => !r.ok) ? 1 : 0;
})();
