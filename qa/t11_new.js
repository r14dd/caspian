// Page checks for the newer features: sharp 30 m photos, scan magnifier, probe magnifier, legend toggles,
// play flash, slider strip, second opinion. Runs on localhost, so download speed is not tested.
// T11_URL points the run at another copy of the page (used to prove the checks can fail).
const L = require('./lib'); const { check, sleep } = L;
const fs = require('fs');
const BASE = process.env.T11_URL || L.URL;
const Q = s => BASE + s;
const PHONE3 = { viewport: { width: 390, height: 844 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true };
const DESK2 = { viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 };

// A timed-out wait is a failed check, not a crash.
async function until(page, fn, arg, ms = 10000) {
  try { await page.waitForFunction(fn, arg, { timeout: ms }); return true; } catch (e) { return false; }
}
// A browser context with its own viewport, request log and error log. opts.init: script run before the page's own.
async function mk(b, ctxOpts, url, opts = {}) {
  const ctx = await b.newContext(ctxOpts);
  const page = await ctx.newPage();
  const log = { reqs: [], bad: [], errs: [] };
  page.on('request', r => log.reqs.push(r.url()));
  page.on('response', r => { if (r.status() >= 400) log.bad.push(r.status() + ' ' + r.url()); });
  page.on('pageerror', e => log.errs.push(e.message));
  if (opts.init) await page.addInitScript(opts.init);
  if (opts.setup) await opts.setup(page);
  await page.goto(url, { waitUntil: 'load' });
  return { ctx, page, log };
}
const state = page => page.evaluate(() => {
  const s = document.getElementById('stage');
  return { w: document.getElementById('pcv').width, y: s.dataset.drawnYear, kind: s.dataset.kind, loading: s.classList.contains('loading'), swap: s.dataset.swap || '' };
});
// the picture for this year is on screen and nothing is loading or waiting to swap
const settled = (page, y, w) => until(page, ([y, w]) => {
  const s = document.getElementById('stage');
  return s.dataset.drawnYear === String(y) && !s.classList.contains('loading') && !s.dataset.swap && (!w || document.getElementById('pcv').width === w);
}, [y, w || 0], 12000);
const idle = page => page.waitForLoadState('networkidle', { timeout: 20000 }).then(() => true, () => false);
const reg = id => L.data.regions.find(r => r.id === id);
const sharp = JSON.parse(fs.readFileSync(L.SITE + '/sharp.json'));
async function group(name, fn) {
  try { await fn(); } catch (e) { check(name + ': ran to the end', false, String(e && e.stack || e).split('\n').slice(0, 3).join(' | ')); }
}

// page-side helpers, sent as source text and rebuilt inside the page
const PIXSRC = `({
  opaque: c => { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i]) n++; return n; },
  colours: c => { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, s = new Set(); for (let i = 0; i < d.length; i += 4) if (d[i + 3]) { s.add((d[i] << 16 | d[i + 1] << 8 | d[i + 2]) + ':' + d[i + 3]); if (s.size > 1) break; } return s.size; },
  hash: c => { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let h = 2166136261; for (let i = 0; i < d.length; i++) { h ^= d[i]; h = Math.imul(h, 16777619); } return h >>> 0; },
})`;

(async () => {
  const b = await L.launch();
  try {
    // ---------- A. sharp 30 m photos ----------
    const kw = reg('kura').width, aw = reg('absheron').width;

    await group('A1', async () => {
      const { ctx, page } = await mk(b, DESK2, Q('?region=kura&year=2010&view=photo'));
      const ok = await settled(page, 2010, kw * 2);
      const s = await state(page);
      check('A1 2x desktop: kura photo canvas is twice the region width', ok && s.w === kw * 2, `${s.w} vs ${kw * 2}, year ${s.y}`);
      check('A1 2x desktop: drawn year 2010, kind photo', s.y === '2010' && s.kind === 'photo', JSON.stringify(s));
      await ctx.close();
    });

    await group('A2', async () => {
      // sharp.json is held back too: when it arrives before the first photo paints, the 60 m photo is skipped and there is nothing to swap from
      const init = () => {
        window.__seq = []; window.__dim = 0; let painted = false, last = '';
        setInterval(() => {
          const s = document.getElementById('stage'), p = document.getElementById('pcv'); if (!s || !p) return;
          const row = { y: s.dataset.drawnYear, w: p.width, k: s.dataset.kind, sw: s.dataset.swap || '' };
          if (row.y) painted = true;
          if (painted && s.classList.contains('loading')) window.__dim++;
          const key = JSON.stringify(row); if (key !== last) { last = key; window.__seq.push(row); }
        }, 5);
      };
      const setup = async page => {
        await page.route('**/sharp.json', async r => { await sleep(600); r.continue(); });
        await page.route('**/*@2x.jpg', async r => { await sleep(700); r.continue(); });
      };
      const { ctx, page } = await mk(b, DESK2, Q('?region=kura&year=2010&view=photo'), { init, setup });
      const ok = await until(page, w => window.__seq.some(r => r.y === '2010' && r.w === w), kw * 2, 15000);
      await sleep(100);
      const { seq, dim } = await page.evaluate(() => ({ seq: window.__seq, dim: window.__dim }));
      const first60 = seq.findIndex(r => r.y === '2010' && r.w === kw);
      const sharpAt = seq.findIndex(r => r.y === '2010' && r.w === kw * 2);
      check('A2 slow sharp photo: the 60 m photo is on screen first, then the sharp one', ok && first60 >= 0 && sharpAt > first60, JSON.stringify(seq));
      check('A2 slow sharp photo: never "loading" after the first paint', ok && dim === 0, 'loading samples ' + dim);
      check('A2 slow sharp photo: stage stays on the photo and swaps quietly', ok && seq.filter(r => r.y).every(r => r.k === 'photo') && seq.some(r => r.sw === '1'), JSON.stringify(seq));
      await ctx.close();
    });

    await group('A3', async () => {
      const { ctx, page } = await mk(b, DESK2, Q('?region=kura&year=2010&view=photo'), {
        setup: async p => { p.on('requestfailed', r => { if (/2010@2x/.test(r.url())) p.__failed = true; }); await p.route('**/2010@2x.jpg', r => r.abort()); },
      });
      const t0 = Date.now(); while (!page.__failed && Date.now() - t0 < 8000) await sleep(50);
      const failed = !!page.__failed;
      check('A3 the sharp 2010 photo was asked for and failed', failed);
      const ok = await settled(page, 2010, kw);
      const s = await state(page);
      check('A3 failed sharp photo: falls back to the 60 m photo, kind photo, year 2010', ok && s.kind === 'photo' && s.w === kw && s.y === '2010', JSON.stringify(s));
      await page.focus('#slider'); await page.keyboard.press('ArrowRight');
      const ok2 = await settled(page, 2011, kw * 2);
      const s2 = await state(page);
      check('A3 after the failure the next year is sharp again', ok2 && s2.w === kw * 2 && s2.y === '2011', JSON.stringify(s2));
      await ctx.close();
    });

    await group('A4', async () => {
      const { ctx, page, log } = await mk(b, PHONE3, Q('?region=kura&year=2010&view=photo'));
      const ok = await settled(page, 2010);
      const quiet = await idle(page);
      const s = await state(page);
      const n2 = log.reqs.filter(u => /@2x/.test(u)).length;
      check('A4 phone: sharp list was fetched and the 60 m photo is drawn', ok && quiet && log.reqs.some(u => /sharp\.json/.test(u)) && s.w === kw && s.y === '2010', JSON.stringify(s));
      check('A4 phone (3x screen): no @2x request at all', n2 === 0, n2 + ' requests');
      await ctx.close();
    });

    await group('A5', async () => {
      const { ctx, page } = await mk(b, { viewport: { width: 700, height: 800 }, deviceScaleFactor: 1 }, Q('?region=kura&year=2010&view=photo'));
      await settled(page, 2010); await idle(page);
      const a = await state(page);
      check('A5 700 px wide at 1x: 60 m photo', a.w === kw && a.y === '2010', JSON.stringify(a));
      await page.setViewportSize({ width: 1800, height: 1300 });
      const ok = await settled(page, 2010, kw * 2);
      const c = await state(page);
      check('A5 resized to 1800 x 1300: sharp photo loads', ok && c.w === kw * 2, JSON.stringify(c));
      await ctx.close();
    });

    await group('A6', async () => {
      const missing = [];
      for (const id of ['kura', 'absheron', 'gizil']) for (const y of sharp.years) {
        const f = `${L.SITE}/photos/${id}/${y}@2x.jpg`;
        if (!fs.existsSync(f) || fs.statSync(f).size < 1000) missing.push(id + '/' + y);
      }
      check(`A6 sharp.json lists ${sharp.years.length} years and all three regions have every file`, sharp.years.length > 0 && missing.length === 0, 'missing ' + missing.slice(0, 5).join(','));
      const { ctx, page, log } = await mk(b, DESK2, Q('?region=absheron&year=1990&view=photo'));
      await settled(page, 1990, aw * 2);
      await page.click('#play');
      const ok = await until(page, () => document.getElementById('stage').dataset.drawnYear === '2026', null, 60000);
      await idle(page);
      const s = await state(page);
      check('A6 2x play-through of Absheron from 1990 reaches 2026', ok, JSON.stringify(s));
      check('A6 play-through at 2026 shows the sharp photo', s.w === aw * 2, JSON.stringify(s));
      check('A6 play-through: no 4xx/5xx response and no page error', log.bad.length === 0 && log.errs.length === 0, log.bad.slice(0, 3).concat(log.errs.slice(0, 2)).join(' | '));
      await ctx.close();
    });

    // ---------- B. magnifier beside the scan line ----------
    await group('B', async () => {
      const { ctx, page } = await L.open(b, 'desktop', Q('?region=kura&view=photo'));
      // #mag is shown by class "on" (opacity), so read its pixels in the same frame that sees it on
      const seen = await page.waitForFunction(() => {
        const m = document.getElementById('mag');
        if (!m.classList.contains('on')) return false;
        const d = m.getContext('2d').getImageData(0, 0, m.width, m.height).data, s = new Set();
        for (let i = 0; i < d.length; i += 4) if (d[i + 3]) { s.add((d[i] << 16 | d[i + 1] << 8 | d[i + 2]) + ':' + d[i + 3]); if (s.size > 1) break; }
        const r = m.getBoundingClientRect();
        return { colours: s.size, opacity: +getComputedStyle(m).opacity, w: Math.round(r.width), sweepHidden: document.getElementById('sweep').hidden };
      }, null, { timeout: 12000 }).then(h => h.jsonValue(), () => null);
      check('B magnifier appears beside the scan line during the scan', !!seen && seen.opacity > 0.5 && seen.w >= 60 && !seen.sweepHidden, JSON.stringify(seen));
      check('B magnifier canvas is not blank (more than one colour)', !!seen && seen.colours > 1, JSON.stringify(seen));
      const gone = await until(page, () => document.getElementById('sweep').hidden && !document.getElementById('mag').classList.contains('on') && getComputedStyle(document.getElementById('mag')).opacity === '0', null, 12000);
      check('B magnifier is gone after the scan', gone);
      await ctx.close();
    });

    // ---------- C. probe card magnifier ----------
    // the shoreline outline canvas tells where the shore is on screen, independent of the page's own arrays
    const shorePoint = page => page.evaluate(() => {
      const o = document.getElementById('ocv'), d = o.getContext('2d').getImageData(0, 0, o.width, o.height).data, hits = [];
      for (let y = 0; y < o.height; y += 3) for (let x = 0; x < o.width; x += 3) if (d[(y * o.width + x) * 4 + 3] > 200) hits.push([x, y]);
      if (!hits.length) return null;
      const h = hits[Math.floor(hits.length / 2)], r = o.getBoundingClientRect();
      return { x: r.left + (h[0] + 0.5) / o.width * r.width, y: r.top + (h[1] + 0.5) / o.height * r.height };
    });
    const probeInfo = page => page.evaluate(PIXSRC => {
      const P = new Function('return ' + PIXSRC)();
      const card = document.getElementById('probe'), c = card.querySelector('canvas');
      if (card.hidden) return { open: false };
      const r = c ? c.getBoundingClientRect() : null;
      return { open: true, canvas: !!c, w: r && r.width, h: r && r.height, colours: c ? P.colours(c) : 0, hash: c ? P.hash(c) : 0, text: card.textContent.slice(0, 60) };
    }, PIXSRC);

    for (const [vp, expect] of [['desktop', 120], ['phone', 96]]) {
      await group('C ' + vp, async () => {
        const { ctx, page } = await L.open(b, vp, Q('?region=kura&view=photo&year=2010&scan=0'));
        await until(page, () => document.getElementById('stage').classList.contains('probe-on'), null, 12000);
        await settled(page, 2010);
        await until(page, () => { const o = document.getElementById('ocv'); return o.getContext('2d').getImageData(0, 0, o.width, o.height).data.some((v, i) => i % 4 === 3 && v > 200); }, null, 8000);
        const pt = await shorePoint(page);
        check(`C ${vp} a shoreline point was found on screen`, !!pt);
        if (!pt) { await ctx.close(); return; }
        if (vp === 'desktop') { await page.mouse.move(pt.x, pt.y); await page.mouse.click(pt.x, pt.y); } else await page.touchscreen.tap(pt.x, pt.y);
        const open = await until(page, () => !document.getElementById('probe').hidden && !!document.querySelector('#probe canvas'), null, 5000);
        const p1 = await probeInfo(page);
        check(`C ${vp} probe card opens with a magnifier canvas`, open && p1.open && p1.canvas, JSON.stringify(p1));
        check(`C ${vp} magnifier canvas is not blank`, p1.colours > 1, JSON.stringify(p1));
        check(`C ${vp} magnifier is about ${expect} CSS px square`, Math.abs(p1.w - expect) <= 2 && Math.abs(p1.h - expect) <= 2, `${p1.w} x ${p1.h}`);
        await page.focus('#slider'); await page.keyboard.press('ArrowRight');
        await settled(page, 2011);
        const changed = await until(page, ([h, PIXSRC]) => { const c = document.querySelector('#probe canvas'); return !!c && new Function('return ' + PIXSRC)().hash(c) !== h; }, [p1.hash, PIXSRC], 6000);
        const p2 = await probeInfo(page);
        check(`C ${vp} changing the year changes the magnifier pixels`, changed && p2.open && p2.canvas && p2.hash !== p1.hash, `${p1.hash} -> ${p2.hash}`);
        await ctx.close();
      });
    }
    await group('C map', async () => {
      const { ctx, page } = await L.open(b, 'desktop', Q('?region=kura&view=map&year=2010'));
      await until(page, () => document.getElementById('stage').classList.contains('probe-on'), null, 12000);
      await settled(page, 2010);
      const bb = await page.locator('#canvas').boundingBox();
      await page.mouse.move(bb.x + bb.width * 0.5, bb.y + bb.height * 0.5);
      const open = await until(page, () => !document.getElementById('probe').hidden, null, 5000);
      const p = await probeInfo(page);
      check('C map view: card opens with no magnifier canvas', open && p.open && !p.canvas && /\d{4}/.test(p.text), JSON.stringify(p));
      await ctx.close();
    });

    // ---------- D. legend toggles ----------
    const TOG = ['shore', 'newisl', 'codeview'];
    await group('D1', async () => {
      const { ctx, page } = await L.open(b, 'desktop', Q('?region=kura&view=photo&year=2010&scan=0'));
      await until(page, () => !document.getElementById('o-code').hidden, null, 12000);
      await settled(page, 2010);
      const inside = await page.evaluate(ids => ids.map(i => document.querySelectorAll(`#legend input[type=checkbox]#${i}`).length), TOG);
      check('D toggles #shore, #newisl, #codeview are checkboxes inside #legend', inside.every(n => n === 1), inside.join(','));
      await page.evaluate(ids => ids.forEach(i => { document.getElementById(i).__t11 = 'tag-' + i; }), TOG);
      const keep = async () => page.evaluate(ids => ids.every(i => document.getElementById(i).__t11 === 'tag-' + i && document.getElementById(i).closest('#legend') && document.querySelectorAll('#' + i).length === 1), TOG);
      await page.click('[data-view=map]'); await until(page, () => document.getElementById('stage').dataset.kind === 'map', null, 8000);
      check('D same toggle nodes after a view change (photo to map)', await keep());
      await page.click('[data-view=photo]'); await until(page, () => document.getElementById('stage').dataset.kind === 'photo', null, 8000);
      check('D same toggle nodes after a view change (map to photo)', await keep());
      await page.click('#tabs [data-id=absheron]');
      await until(page, () => document.querySelector('#tabs [data-id=absheron]').getAttribute('aria-pressed') === 'true' && document.getElementById('stage').dataset.kind === 'photo' && !!document.getElementById('stage').dataset.drawnYear, null, 12000);
      await settled(page, await page.evaluate(() => document.getElementById('stage').dataset.drawnYear));
      check('D same toggle nodes after a region change', await keep());
      const rows = await page.evaluate(() => {
        const s = document.getElementById('l-shore').textContent.trim();
        return { s, inToggles: [...document.querySelectorAll('#legend li')].filter(li => li.textContent.trim() === s).length, inRows: [...document.querySelectorAll('#legend-rows li')].filter(li => li.textContent.trim() === s).length, rowsText: [...document.querySelectorAll('#legend-rows li')].map(li => li.textContent.trim()) };
      });
      check('D legend has no second row repeating the shoreline toggle label', rows.s.length > 0 && rows.inToggles === 1 && rows.inRows === 0, JSON.stringify(rows));
      await ctx.close();
    });
    await group('D2', async () => {
      const { ctx, page } = await L.open(b, 'desktop', Q('?region=kura&view=photo&year=2010&scan=0'));
      await settled(page, 2010);
      const ink = () => page.evaluate(() => { const o = document.getElementById('ocv'), d = o.getContext('2d').getImageData(0, 0, o.width, o.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i]) n++; return n; });
      const on = await until(page, () => { const o = document.getElementById('ocv'); return o.getContext('2d').getImageData(0, 0, o.width, o.height).data.some((v, i) => i % 4 === 3 && v > 0); }, null, 8000);
      check('D shoreline toggle on: outline canvas is drawn', on && (await ink()) > 0);
      await page.uncheck('#shore');
      const cleared = await until(page, () => { const o = document.getElementById('ocv'); return !o.getContext('2d').getImageData(0, 0, o.width, o.height).data.some((v, i) => i % 4 === 3 && v > 0); }, null, 8000);
      check('D unticking #shore clears the outline canvas', cleared, 'opaque ' + (await ink()));
      await page.check('#shore');
      const back = await until(page, () => { const o = document.getElementById('ocv'); return o.getContext('2d').getImageData(0, 0, o.width, o.height).data.some((v, i) => i % 4 === 3 && v > 0); }, null, 8000);
      check('D reticking #shore draws the outline again', back);
      await ctx.close();
    });
    await group('D3', async () => {
      const { ctx, page } = await L.open(b, 'desktop', Q('?region=kura&view=photo&year=2010&scan=0&lang=az'));
      await until(page, () => !document.getElementById('o-code').hidden, null, 12000);
      const lab = await page.evaluate(() => ['l-shore', 'l-new', 'l-code'].map(i => document.getElementById(i).textContent.trim()));
      check('D lang=az: every toggle label is non-empty', lab.every(t => t.length > 0), JSON.stringify(lab));
      await ctx.close();
    });
    for (const vp of ['desktop', 'phone']) {
      await group('D size ' + vp, async () => {
        const { ctx, page } = await L.open(b, vp, Q('?region=kura&view=photo&year=2010&scan=0'));
        await until(page, () => !document.getElementById('o-code').hidden, null, 12000);
        const r = await page.evaluate(() => [...document.querySelectorAll('#tg > li')].filter(li => !li.hidden && li.getBoundingClientRect().height > 0).map(li => ({
          id: li.id, fs: parseFloat(getComputedStyle(li.querySelector('span')).fontSize), h: li.getBoundingClientRect().height, lh: li.querySelector('label').getBoundingClientRect().height })));
        check(`D ${vp}: three toggle rows are visible`, r.length === 3, JSON.stringify(r));
        check(`D ${vp}: toggle label font is at least 12px`, r.length > 0 && r.every(x => x.fs >= 12), JSON.stringify(r));
        if (vp === 'phone') check('D phone: each toggle row is at least 44px tall', r.length > 0 && r.every(x => x.h >= 44 && x.lh >= 44), JSON.stringify(r));
        await ctx.close();
      });
    }

    // ---------- E. play flash ----------
    await group('E', async () => {
      const { ctx, page } = await L.open(b, 'desktop', Q('?region=kura&view=photo&year=2005'));
      await until(page, () => !document.getElementById('o-code').hidden, null, 12000);
      await settled(page, 2005);
      const still = await page.evaluate(() => { const f = document.getElementById('fcv'), d = f.getContext('2d').getImageData(0, 0, f.width, f.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i]) n++; return { go: f.classList.contains('go'), n, op: getComputedStyle(f).opacity }; });
      check('E still picture: no flash drawn', !still.go && still.n === 0 && still.op === '0', JSON.stringify(still));
      await page.click('#play');
      // the flash canvas is never cleared, only faded: look for the fade running over drawn pixels
      const seen = await page.waitForFunction(() => {
        const f = document.getElementById('fcv');
        if (!f.classList.contains('go')) return false;
        const op = +getComputedStyle(f).opacity; if (!(op > 0)) return false;
        const d = f.getContext('2d').getImageData(0, 0, f.width, f.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i]) n++;
        return n > 0 ? { n, op, year: document.getElementById('stage').dataset.drawnYear } : false;
      }, null, { timeout: 12000 }).then(h => h.jsonValue(), () => null);
      check('E during Play a year step flashes changed pixels on #fcv', !!seen && seen.year !== '2005', JSON.stringify(seen));
      await page.click('#play');
      await sleep(1000);
      const rest = await until(page, () => getComputedStyle(document.getElementById('fcv')).opacity === '0', null, 3000);
      const after = await page.evaluate(() => ({ op: getComputedStyle(document.getElementById('fcv')).opacity, label: document.getElementById('play').textContent }));
      check('E about a second after Pause the flash canvas is fully faded out', rest && after.op === '0' && /play/i.test(after.label), JSON.stringify(after));
      await ctx.close();
    });

    // ---------- F. slider strip ----------
    await group('F', async () => {
      const { ctx, page } = await L.open(b, 'desktop', Q('?region=kura&view=photo&year=2010&scan=0'));
      const spark = await until(page, () => document.querySelector('.scrub').classList.contains('spark'), null, 12000);
      await settled(page, 2010);
      check('F past mode: .scrub has class spark', spark);
      const info = () => page.evaluate(PIXSRC => { const P = new Function('return ' + PIXSRC)(), c = document.getElementById('strip'); return { opaque: P.opaque(c), colours: P.colours(c), hash: P.hash(c), shown: getComputedStyle(c).display !== 'none', w: c.clientWidth }; }, PIXSRC);
      const s1 = await info();
      check('F past mode: strip is drawn (visible, has content in more than one colour)', s1.shown && s1.w > 0 && s1.opaque > 0 && s1.colours > 1, JSON.stringify(s1));
      await page.focus('#slider'); await page.keyboard.press('ArrowRight');
      await settled(page, 2011);
      const ch = await until(page, ([h, PIXSRC]) => new Function('return ' + PIXSRC)().hash(document.getElementById('strip')) !== h, [s1.hash, PIXSRC], 6000);
      check('F past mode: strip changes when the year changes', ch, JSON.stringify(await info()));
      await ctx.close();
      const f = await L.open(b, 'desktop', Q('?region=kura&mode=future&step=3'));
      const inFuture = await until(f.page, () => /^f/.test(document.getElementById('stage').dataset.drawnYear), null, 12000);
      const cls = await f.page.evaluate(() => document.querySelector('.scrub').classList.contains('spark'));
      check('F future mode: .scrub has no spark class', inFuture && !cls, 'future ' + inFuture + ' spark ' + cls);
      await f.ctx.close();
    });

    // ---------- G. second opinion ----------
    // The figure comes from second.py's run, recorded in LIMITS.md (Kura 99.2%); site/second/ holds only the model's mask images.
    const VIOLET = 'rgb(125, 60, 200)';
    const secRow = page => page.evaluate(V => [...document.querySelectorAll('#legend-rows li')].filter(li => getComputedStyle(li.querySelector('.swatch')).backgroundColor === V).map(li => li.textContent.trim()), VIOLET);
    await group('G', async () => {
      const { ctx, page } = await L.open(b, 'desktop', Q('?region=kura&view=photo&year=2026&scan=0'));
      const left = await until(page, () => document.getElementById('stage').dataset.second !== 'wait', null, 12000);
      const flag = await page.evaluate(() => document.getElementById('stage').dataset.second);
      check('G 2026: second opinion leaves "wait" and is loaded', left && flag === '1', 'second=' + flag);
      const txt = await until(page, () => document.getElementById('readout').textContent.includes('99.2%'), null, 8000);
      check('G 2026 Kura: readout says 99.2% agree', txt, JSON.stringify(await page.evaluate(() => document.getElementById('readout').textContent)));
      const rows = await secRow(page);
      check('G 2026: legend has the violet "second model" row', rows.length === 1 && /second/i.test(rows[0]), JSON.stringify(rows));
      await page.focus('#slider'); await page.keyboard.press('ArrowLeft');
      await settled(page, 2025);
      await until(page, () => !document.getElementById('readout').textContent.includes('agrees'), null, 5000);
      const r25 = await page.evaluate(() => document.getElementById('readout').textContent);
      check('G stepping to 2025 drops the row and the agreement line', (await secRow(page)).length === 0 && !/agrees/.test(r25), r25);
      await ctx.close();
      const q = await L.open(b, 'desktop', Q('?region=kura&view=photo&year=2010&scan=0'));
      await until(q.page, () => document.getElementById('stage').dataset.second === '1', null, 12000);
      await settled(q.page, 2010);
      await until(q.page, () => document.getElementById('readout').textContent.length > 10, null, 5000);
      const r10 = await q.page.evaluate(() => document.getElementById('readout').textContent);
      check('G 2010: no agreement line and no violet row', !/agrees/.test(r10) && r10.length > 10 && (await secRow(q.page)).length === 0, r10);
      await q.ctx.close();
    });
  } finally {
    await b.close();
  }
  const bad = L.results.filter(r => !r.ok).length;
  console.log(`${L.results.length - bad} passed, ${bad} failed`);
  process.exit(bad ? 1 : 0);
})().catch(e => { console.log('FAIL t11 crashed: ' + (e && e.stack || e)); process.exit(1); });
