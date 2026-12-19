// The whole-sea and Kura 1977 exhibits: they load only when scrolled to, show the figures of the two result files,
// the slider and the checkbox work, no sideways scroll, no console errors. Needs the site on L.URL (port 8765).
const fs = require('fs');
const L = require('./lib.js');
const { check, sleep } = L;
const R = require('path').join(__dirname, '..', 'research', '2026-12-17') + '/';
const rng = JSON.parse(fs.readFileSync(R + 'range_1995_2026.json')).range;
const g77 = JSON.parse(fs.readFileSync(R + 'ground_1977.json'));
const r100 = v => Math.round(v / 100) * 100;
const num = (v, lang) => String(v).replace(/\B(?=(\d{3})+(?!\d))/g, lang === 'az' ? '.' : ',');
const want = {
  whole: [r100(rng.whole.exposed_km2), r100(rng.whole.half_range_km2)],
  north: [r100(rng.north.exposed_km2), r100(rng.north.half_range_km2)],
  south: [r100(rng.south.exposed_km2), r100(rng.south.half_range_km2)],
  kura: [Math.round(g77.kura.new_ground_km2), Math.round(g77.kura.new_range_km2)],
};
const y = g77.stable.years[String(g77.stable.matching_year)];
const gauge = [Math.round(y.length_km), Math.ceil(Math.abs(y.median_shift_m)), Math.round(y.spread_s_m / 10) * 10];

(async () => {
  const b = await L.launch();
  try {
    for (const vp of ['desktop', 'phone']) for (const lang of ['en', 'az']) {
      const T = `${vp} ${lang}: `;
      const { ctx, page, log, cdp } = await L.open(b, vp, L.URL + '?lang=' + lang);
      const reqs = []; page.on('request', r => reqs.push(r.url()));
      await sleep(1500);
      const before = await page.evaluate(() => ({ w: !!document.querySelector('.lab-whole'), k: !!document.querySelector('.lab-k77') }));
      // the whole-sea exhibit sits within the 300 px look-ahead of a short desktop window, so it is only held to this on a phone
      check(T + 'exhibits are not built before they are near', !before.k && !reqs.some(u => /lab\/kura77/.test(u)) && (vp === 'desktop' || (!before.w && !reqs.some(u => /lab\/whole/.test(u)))), JSON.stringify(before));
      await (await page.$('#lab-whole')).scrollIntoViewIfNeeded();
      await page.waitForSelector('.lab-whole-big', { timeout: 10000 });
      check(T + 'whole-sea files fetched once scrolled to', reqs.some(u => /lab\/whole\.json/.test(u)) && reqs.some(u => /lab\/whole\.png/.test(u)));
      const w = await page.evaluate(() => ({ big: document.querySelector('.lab-whole-big').textContent, pm: document.querySelector('.lab-whole-pm').textContent,
        rows: [...document.querySelectorAll('.lab-whole-rows li')].map(li => li.textContent), diff: document.querySelector('.lab-whole-diff').textContent }));
      const row = k => w.rows.find(r => r.includes(num(want[k][0], lang)) && r.includes(num(want[k][1], lang)));
      check(T + 'whole-sea headline matches range_1995_2026.json', w.big.includes(num(want.whole[0], lang)) && w.pm.includes(num(want.whole[1], lang)), JSON.stringify([w.big, w.pm, want.whole]));
      check(T + 'north and south rows match the file', !!row('north') && !!row('south'), JSON.stringify([w.rows, want]));
      check(T + 'middle row shows no number', w.rows.length === 3 && !/\d/.test(w.rows[1]), w.rows[1]);
      check(T + 'coast figure paragraph names 640 and 150', /640/.test(w.diff) && /150/.test(w.diff), w.diff);
      await (await page.$('#lab-kura77')).scrollIntoViewIfNeeded();
      await page.waitForSelector('.lab-k77-range', { timeout: 10000 });
      await sleep(800);
      check(T + 'Kura files fetched once scrolled to', ['kura77.json', 'kura77_1977.jpg', 'kura77_2024.jpg', 'kura77_over.png'].every(f => reqs.some(u => u.endsWith('lab/' + f))));
      const k = await page.evaluate(() => ({ big: document.querySelector('.lab-k77-big').textContent, pm: document.querySelector('.lab-k77-pm').textContent,
        notes: [...document.querySelectorAll('.lab-k77-notes li')].map(li => li.textContent) }));
      check(T + 'new ground matches ground_1977.json', k.big.includes(String(want.kura[0])) && k.pm.includes(String(want.kura[1])), JSON.stringify([k.big, k.pm, want.kura]));
      check(T + 'gauge note carries 51 km, under 4 m, about 50 m', gauge.every(v => k.notes[1].includes(String(v))), JSON.stringify([k.notes[1], gauge]));
      check(T + 'no lost-ground figure anywhere in the exhibit', !k.notes.some(n => /\b18[.,]9\b|\b19 km/.test(n)) && k.notes.length === 7, k.notes.length);
      const rg = await page.$('.lab-k77-range'), stage = await page.$('.lab-k77-stage');
      const v0 = await rg.evaluate(e => e.value), a0 = await stage.screenshot();
      await rg.focus(); for (let i = 0; i < 12; i++) await page.keyboard.press('ArrowLeft');
      await sleep(200);
      const v1 = await rg.evaluate(e => e.value), clip = await page.$eval('.lab-k77-stage img:nth-of-type(2)', e => e.style.clipPath), a1 = await stage.screenshot();
      check(T + 'keyboard moves the slider and the picture changes', +v1 === +v0 - 12 && !a0.equals(a1) && /inset/.test(clip), JSON.stringify([v0, v1, clip]));
      const disp = () => page.$eval('.lab-k77-stage img:nth-of-type(3)', e => getComputedStyle(e).display);
      const d0 = await disp(); await page.click('.lab-k77-tog'); const d1 = await disp(); await page.click('.lab-k77-tog'); const d2 = await disp();
      check(T + 'checkbox hides and shows the marking', d0 !== 'none' && d1 === 'none' && d2 !== 'none', [d0, d1, d2].join());
      const ov = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth, document.querySelector('#more').scrollWidth, document.querySelector('#more').clientWidth]);
      check(T + 'no sideways scroll', ov[0] <= ov[1] && ov[2] <= ov[3], JSON.stringify(ov));
      check(T + 'no console errors, no failed or 4xx requests', log.console.length === 0 && log.failed.length === 0 && log.bad.length === 0, JSON.stringify([log.console, log.failed, log.bad]));
      if (vp === 'phone') {  // a real touch sequence (CDP): from the knob it drags, away from it the page scrolls and the slider stays
        const st = await page.evaluate(() => { const r = document.querySelector('.lab-k77-stage').getBoundingClientRect(); const kn = document.querySelector('.lab-k77-knob').getBoundingClientRect();
          return { top: r.top, left: r.left, w: r.width, h: r.height, kx: kn.left + kn.width / 2, ky: kn.top + kn.height / 2, vh: innerHeight }; });
        await page.evaluate(() => { document.querySelector('.lab-k77-stage').scrollIntoView({ block: 'center' }); });
        await sleep(300);
        const geo = await page.evaluate(() => { const kn = document.querySelector('.lab-k77-knob').getBoundingClientRect(); const r = document.querySelector('.lab-k77-stage').getBoundingClientRect(); return { kx: kn.left + kn.width / 2, ky: kn.top + kn.height / 2, left: r.left, top: r.top, w: r.width, h: r.height }; });
        const touch = async (type, x, yy) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x, y: yy }] });
        const val = () => page.$eval('.lab-k77-range', e => +e.value);
        const t0 = await val();
        await touch('touchStart', geo.kx, geo.ky);
        for (let i = 1; i <= 6; i++) { await touch('touchMove', geo.kx - i * 15, geo.ky); await sleep(30); }
        await touch('touchEnd');
        const t1 = await val();
        check(T + 'touch drag from the knob moves the slider', t1 < t0 - 15, JSON.stringify([t0, t1]));
        const y0 = await page.evaluate(() => scrollY);
        const sx = geo.left + geo.w * 0.75, sy = geo.top + geo.h * 0.7;
        await touch('touchStart', sx, sy);
        for (let i = 1; i <= 8; i++) { await touch('touchMove', sx, sy - i * 25); await sleep(30); }
        await touch('touchEnd');
        await sleep(500);
        const y1 = await page.evaluate(() => scrollY), t2 = await val();
        check(T + 'a vertical swipe on the picture scrolls the page and leaves the slider', y1 > y0 + 50 && t2 === t1, JSON.stringify([y0, y1, t1, t2]));
      }
      await ctx.close();
    }
    // Safari has no scroll anchoring: with it off, the exhibits above Methods must not push it down as they load
    for (const vp of ['desktop', 'phone']) for (const lang of ['en', 'az']) {
      const T = `${vp} ${lang}: `;
      const ctx = await b.newContext(L.VP[vp]);
      await ctx.addInitScript(() => { const st = document.createElement('style'); st.textContent = 'html,body,*{overflow-anchor:none !important}'; document.addEventListener('DOMContentLoaded', () => document.head.appendChild(st)); });
      const page = await ctx.newPage();
      await page.goto(L.URL + '?lang=' + lang, { waitUntil: 'load' });
      await sleep(2500);
      await page.click('#to-lab');
      await page.waitForFunction(() => document.querySelector('.lab-whole-notes li') && document.querySelector('.lab-k77-notes li'), null, { timeout: 15000 }).catch(() => {});
      await sleep(2500);
      const top = await page.evaluate(() => ({ sec: document.querySelector('#lab').getBoundingClientRect().top, h: document.querySelector('#lab-h').getBoundingClientRect().top, loaded: !!document.querySelector('.lab-k77-notes li') }));
      check(T + 'Methods link lands with the heading at the top once the exhibits above have loaded (anchoring off)', top.loaded && Math.abs(top.sec) < 40 && top.h >= 0 && top.h < 80, JSON.stringify(top));
      await ctx.close();
    }
    // A pasted link to #more or #lab, and a click on the header buttons at two more widths: each lands with its section at the top (anchoring off)
    const noAnchor = () => { const st = document.createElement('style'); st.textContent = 'html,body,*{overflow-anchor:none !important}'; document.addEventListener('DOMContentLoaded', () => document.head.appendChild(st)); };
    const landed = async (page, id) => {
      if (id === 'lab') await page.waitForFunction(() => document.querySelector('.lab-whole-notes li') && document.querySelector('.lab-k77-notes li'), null, { timeout: 15000 }).catch(() => {});
      await sleep(3000);
      return page.evaluate(i => ({ sec: document.getElementById(i).getBoundingClientRect().top, h: document.getElementById(i + '-h').getBoundingClientRect().top, loaded: i === 'more' || !!document.querySelector('.lab-k77-notes li') }), id);
    };
    const fits = t => t.loaded && Math.abs(t.sec) <= 10 && t.h >= 0 && t.h < 80;
    for (const [vpn, ctxo] of [['1280', L.VP.desktop], ['390', L.VP.phone]]) for (const lang of ['en', 'az']) for (const id of ['more', 'lab']) {
      const ctx = await b.newContext(ctxo);
      await ctx.addInitScript(noAnchor);
      const page = await ctx.newPage();
      await page.goto(L.URL + '?lang=' + lang + '#' + id, { waitUntil: 'load' });
      const t = await landed(page, id);
      check(`${vpn} ${lang}: a pasted link to #${id} lands with its heading at the top (anchoring off)`, fits(t), JSON.stringify(t));
      await ctx.close();
    }
    for (const w of [1024, 1366]) for (const lang of ['en', 'az']) for (const id of ['more', 'lab']) {
      const ctx = await b.newContext({ viewport: { width: w, height: 720 } });
      await ctx.addInitScript(noAnchor);
      const page = await ctx.newPage();
      await page.goto(L.URL + '?lang=' + lang, { waitUntil: 'load' });
      await sleep(2500);
      await page.click('#to-' + id);
      const t = await landed(page, id);
      check(`${w} ${lang}: the header button for #${id} lands with its heading at the top (anchoring off)`, fits(t), JSON.stringify(t));
      await ctx.close();
    }
    // A reader who flicks down past the two exhibits before they have loaded (anchoring off, as in Safari 26): when they then grow above
    // the window, the Methods heading the reader stopped at must stay put. Their files are held back until the reader stops, so they always
    // grow after arrival, on any machine.
    for (const [vpn, ctxo] of [['1280', L.VP.desktop], ['390', L.VP.phone]]) for (const lang of ['en', 'az']) {
      const ctx = await b.newContext(ctxo);
      await ctx.addInitScript(noAnchor);
      let go; const gate = new Promise(r => { go = r; });
      await ctx.route(/\/lab\/(whole|kura77)[^/]*$/, async route => { await gate; await route.continue(); });
      const page = await ctx.newPage();
      await page.goto(L.URL + '?lang=' + lang, { waitUntil: 'load' });
      await page.waitForSelector('#stage[data-drawn-year]:not([data-drawn-year=""])', { timeout: 15000 });
      await sleep(1000);
      const arr = await page.evaluate(() => new Promise(done => {
        const h = document.getElementById('lab-h'), hosts = ['whole', 'kura77'].map(i => document.querySelector('#lab-' + i + ' .lab-host'));
        const fl = setInterval(() => {
          if (h.getBoundingClientRect().top > 200 || hosts[1].getBoundingClientRect().bottom > 0) { window.scrollBy(0, 600); return; }   // past both, heading near the top
          clearInterval(fl);
          const t0 = h.getBoundingClientRect().top;
          window.__push = 0;
          setInterval(() => { window.__push = Math.max(window.__push, Math.abs(h.getBoundingClientRect().top - t0)); }, 100);
          done({ ready: hosts.map(e => !!e.dataset.ready), kuraBottom: Math.round(hosts[1].getBoundingClientRect().bottom), top: Math.round(t0) });
        }, 100);
      }));
      go();
      await sleep(8000);
      const end = await page.evaluate(() => ({ push: +window.__push.toFixed(1), ready: ['whole', 'kura77'].map(i => !!document.querySelector('#lab-' + i + ' .lab-host').dataset.ready) }));
      check(`${vpn} ${lang}: a fast scroll past the exhibits before they load leaves the Methods heading in place as they grow (anchoring off)`,
        !arr.ready.some(Boolean) && arr.kuraBottom <= 0 && end.ready.every(Boolean) && end.push <= 5, JSON.stringify({ arr, end }));
      await ctx.close();
    }
    // An exhibit wholly above the window that grows and then shrinks (anchoring off): the Methods heading must stay put both ways.
    // Only the Kura host's height is changed, from inside the page, so nothing else reflows (a width change would reflow the whole page).
    for (const [vpn, ctxo] of [['1280', L.VP.desktop], ['390', L.VP.phone]]) for (const lang of ['en', 'az']) {
      const ctx = await b.newContext(ctxo);
      await ctx.addInitScript(noAnchor);
      const page = await ctx.newPage();
      await page.goto(L.URL + '?lang=' + lang, { waitUntil: 'load' });
      await page.waitForSelector('#stage[data-drawn-year]:not([data-drawn-year=""])', { timeout: 15000 });
      await sleep(1000);
      const res = await page.evaluate(async () => {
        const wait = ms => new Promise(r => setTimeout(r, ms));
        const frames = async () => { await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); await wait(300); };
        const h = document.getElementById('lab-h'), hosts = ['whole', 'kura77'].map(i => document.querySelector('#lab-' + i + ' .lab-host')), kura = hosts[1];
        const ready = () => hosts.every(e => !!e.dataset.ready);
        for (const e of hosts) { e.scrollIntoView({ block: 'center' }); for (let i = 0; i < 100 && !e.dataset.ready; i++) await wait(100); }
        const loaded = ready();
        await document.fonts.ready;   // late faces refit the stage above and would move the heading on their own
        window.scrollBy(0, kura.getBoundingClientRect().bottom + 20);   // the Kura host just above the window, the heading just below its edge
        await wait(300);
        const kuraBottom = Math.round(kura.getBoundingClientRect().bottom);
        const hs = () => hosts.map(e => e.getBoundingClientRect().height).join();
        let last = hs(), since = Date.now();
        for (let i = 0; i < 100 && Date.now() - since < 500; i++) { await wait(50); const now = hs(); if (now !== last) { last = now; since = Date.now(); } }
        const stable = Date.now() - since >= 500;
        const ht = () => h.getBoundingClientRect().top, kh = () => kura.getBoundingClientRect().height;
        const t0 = ht(), k0 = kh();
        kura.style.minHeight = (k0 + 200) + 'px';
        await frames();
        const t1 = ht(), k1 = kh();
        kura.style.minHeight = '';
        await frames();
        const t2 = ht(), k2 = kh();
        return { loaded, kuraBottom, stable, t0, t1, t2, k0, k1, k2, anchor: getComputedStyle(document.documentElement).overflowAnchor };
      });
      const r = n => +n.toFixed(1);
      check(`${vpn} ${lang}: an exhibit above the window that grows and then shrinks leaves the Methods heading in place (anchoring off)`,
        res.loaded && res.anchor === 'none' && res.kuraBottom <= 0 && res.stable && Math.abs(res.k1 - res.k0 - 200) <= 1 && Math.abs(res.k2 - res.k0) <= 1 && Math.abs(res.t1 - res.t0) <= 5 && Math.abs(res.t2 - res.t0) <= 5,
        JSON.stringify({ loaded: res.loaded, anchor: res.anchor, kuraBottom: res.kuraBottom, stable: res.stable, top: [r(res.t0), r(res.t1), r(res.t2)], height: [r(res.k0), r(res.k1), r(res.k2)] }));
      await ctx.close();
    }
    // A reload keeps #lab in the address (syncUrl), but it must not throw the reader back to the heading (anchoring on, as the page has it)
    {
      const ctx = await b.newContext({ viewport: { width: 1280, height: 720 } });
      const page = await ctx.newPage();
      await page.goto(L.URL + '?lang=en#lab', { waitUntil: 'load' });
      await landed(page, 'lab');
      await page.evaluate(() => window.scrollTo(0, 0));
      await sleep(500);
      await page.reload({ waitUntil: 'load' });
      await sleep(4000);
      const r = await page.evaluate(() => ({ y: scrollY, lab: document.getElementById('lab').getBoundingClientRect().top, hash: location.hash }));
      check('1280 en: a reload with #lab in the address leaves the page where it was, not at the heading', r.y < 50 && r.lab > 300 && r.hash === '#lab', JSON.stringify(r));
      await ctx.close();
    }
  } finally { await b.close(); }
  const bad = L.results.filter(r => !r.ok).length;
  console.log(`${L.results.length - bad} passed, ${bad} failed`);
  process.exit(bad ? 1 : 0);
})().catch(e => { console.log('FAIL whole_qa crashed: ' + (e && e.stack || e)); process.exit(1); });
