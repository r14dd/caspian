// Page checks for the redesign: the photo fade between years, the counting headline numbers, the opening sequence,
// the place names on the picture, and the Shorelines year label. Runs on localhost.
// T12_URL points the run at another copy of the page (used to prove the checks can fail); T12_ONLY=AD runs only those groups.
const L = require('./lib'); const { check, sleep } = L;
const fs = require('fs');
const BASE = process.env.T12_URL || L.URL;
const ONLY = process.env.T12_ONLY || 'ABCDE';
const Q = s => BASE + s;
const DESK = L.VP.desktop;   // 1280 x 720 at 1x: no 30 m photos
const DESK2 = { viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 };
const PHONE = L.VP.phone;    // 390 x 844
const REDUCE = { ...DESK, reducedMotion: 'reduce' };
const reg = id => L.data.regions.find(r => r.id === id);
const placesAll = JSON.parse(fs.readFileSync(L.SITE + '/places.json')).places;
const second = JSON.parse(fs.readFileSync(L.SITE + '/second.json'));

// A timed-out wait is a failed check, not a crash.
async function until(page, fn, arg, ms = 10000) {
  try { await page.waitForFunction(fn, arg, { timeout: ms }); return true; } catch (e) { return false; }
}
// A browser context with its own viewport and error log, and the recorder (REC) installed. opts.setup: runs before goto.
async function mk(b, ctxOpts, url, opts = {}) {
  const ctx = await b.newContext(ctxOpts);
  const page = await ctx.newPage();
  const log = { errs: [] };
  page.on('pageerror', e => log.errs.push(e.message));
  await page.addInitScript(REC);
  if (opts.setup) await opts.setup(page);
  await page.goto(url, { waitUntil: 'load' });
  return { ctx, page, log };
}
// the picture for this year is on screen and nothing is loading or waiting to swap
const settled = (page, y, w) => until(page, ([y, w]) => {
  const s = document.getElementById('stage');
  return s.dataset.drawnYear === String(y) && !s.classList.contains('loading') && !s.dataset.swap && (!w || document.getElementById('pcv').width === w);
}, [y, w || 0], 12000);
async function group(name, fn) {
  if (![...name.match(/^[A-Z]+/)[0]].some(c => ONLY.includes(c))) return;   // 'AB4' belongs to both A and B
  try { await fn(); } catch (e) { check(name + ': ran to the end', false, String(e && e.stack || e).split('\n').slice(0, 3).join(' | ')); }
}
const step = async (page, key) => { await page.focus('#slider'); await page.keyboard.press(key); };

// Runs inside every page before its own script. A fade lasts 150 ms and a count 200 ms, too short to poll for,
// so one observer writes down what it sees at the end of each task: window.__rec.
//   x: #xcv going visible ({y, p, x, anims}: drawn year, hash of #pcv, hash of #xcv, running animations) or hidden ('h')
//   ov: every moving copy of a headline number that was added ({box, text, aria, val, first}: val is the real text next to it)
//   intro: the class "intro" going on or off on <html> ({on, rise}: the elements whose "rise" animation is running)
//   rise: every CSS "rise" animation that started; w: the widths #pcv had
function REC() {
  const rec = window.__rec = { x: [], ov: [], intro: [], rise: [], w: [] };
  window.__hash = c => { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let h = 2166136261; for (let i = 0; i < d.length; i++) { h ^= d[i]; h = Math.imul(h, 16777619); } return h >>> 0; };
  // what the stage shows of the photo right now, as the page layers it: photo, code tint (when the code view is on), outline
  window.__comp = () => {
    const p = document.getElementById('pcv'), w = p.width, h = p.height, c = document.createElement('canvas'); c.width = w; c.height = h;
    const g = c.getContext('2d'); g.drawImage(p, 0, 0);
    if (document.getElementById('stage').classList.contains('code')) { g.imageSmoothingEnabled = false; g.drawImage(document.getElementById('scv'), 0, 0, w, h); g.imageSmoothingEnabled = true; }
    g.drawImage(document.getElementById('ocv'), 0, 0, w, h);
    return window.__hash(c);
  };
  document.addEventListener('animationstart', e => { if (e.animationName === 'rise') rec.rise.push(e.target.id || e.target.className); }, true);
  let xvis = false, introOn = false;
  new MutationObserver(list => {
    for (const m of list) {
      if (m.type === 'childList') {
        for (const n of m.addedNodes) {
          if (n.nodeType !== 1 || !n.classList.contains('ov')) continue;
          const v = m.target.querySelector('.value');
          rec.ov.push({ box: m.target.id, text: n.textContent, aria: n.getAttribute('aria-hidden'), val: v && v.textContent, first: v && v.firstChild && v.firstChild.textContent });
        }
      } else if (m.attributeName === 'width' && m.target.id === 'pcv') {
        if (rec.w[rec.w.length - 1] !== m.target.width) rec.w.push(m.target.width);
      }
    }
    const xcv = document.getElementById('xcv');
    if (xcv) {
      const vis = getComputedStyle(xcv).visibility === 'visible';
      if (vis !== xvis) {
        xvis = vis;
        rec.x.push(vis ? { y: document.getElementById('stage').dataset.drawnYear, p: window.__hash(document.getElementById('pcv')), x: window.__hash(xcv), anims: xcv.getAnimations().length } : 'h');
      }
    }
    const on = document.documentElement.classList.contains('intro');
    if (on !== introOn) {
      introOn = on;
      rec.intro.push({ on, rise: on ? document.getAnimations().filter(a => a.animationName === 'rise').map(a => a.effect.target.id || a.effect.target.className) : [] });
    }
  }).observe(document, { subtree: true, childList: true, attributes: true, attributeFilter: ['style', 'class', 'width'] });
}
const rec = (page, key) => page.evaluate(k => window.__rec[k], key);
const hashOf = (page, id) => page.evaluate(i => window.__hash(document.getElementById(i)), id);
const xHidden = page => until(page, () => getComputedStyle(document.getElementById('xcv')).visibility === 'hidden' && document.getElementById('xcv').getAnimations().length === 0, null, 5000);
const fadesSeen = page => rec(page, 'x').then(x => x.filter(e => e !== 'h'));

(async () => {
  const b = await L.launch();
  try {
    // ---------- A. photo fade between years ----------
    const kw = reg('kura').width;
    await group('A1', async () => {
      const { ctx, page } = await mk(b, DESK, Q('?region=kura&year=2010&view=photo&scan=0'));
      check('A1 #fcv (the Play flash) comes after #xcv in the page, so it shows on top', await page.evaluate(() => {
        const x = document.getElementById('xcv'), f = document.getElementById('fcv');
        return !!(x.compareDocumentPosition(f) & Node.DOCUMENT_POSITION_FOLLOWING) && x.parentNode === f.parentNode && getComputedStyle(x).zIndex === getComputedStyle(f).zIndex;
      }));
      await settled(page, 2010, kw);
      await until(page, () => document.getElementById('stage').classList.contains('code') && !document.getElementById('o-code').hidden, null, 12000);   // history loaded: tint and outline are in
      const before = await hashOf(page, 'pcv');
      const comp0 = await page.evaluate(() => window.__comp());
      check('A1 still picture: #xcv hidden and nothing recorded', (await page.evaluate(() => getComputedStyle(document.getElementById('xcv')).visibility)) === 'hidden' && (await rec(page, 'x')).length === 0);
      await step(page, 'ArrowRight');
      const shown = await until(page, () => window.__rec.x.length >= 2, null, 8000);
      await settled(page, 2011, kw);
      const after = await hashOf(page, 'pcv');
      const comp1 = await page.evaluate(() => window.__comp());
      const x = await rec(page, 'x');
      check('A1 stepping 2010 to 2011: #xcv becomes visible and then hidden again', shown && typeof x[0] === 'object' && x[1] === 'h', JSON.stringify(x));
      const f = x[0] || {};
      check('A1 while it fades the drawn year is already 2011 and #pcv already holds the new photo', f.y === '2011' && f.p === after && f.p !== before, `fade saw year ${f.y}, pcv ${f.p}, new ${after}, old ${before}`);
      check('A1 the fading copy is the 2010 picture as it was on screen (photo, tint, outline), not the new one, and an animation runs on it', f.x === comp0 && comp0 !== comp1 && f.anims === 1, JSON.stringify({ f, comp0, comp1 }));
      check('A1 after the fade #xcv is hidden and has no running animation', await xHidden(page));
      await step(page, 'ArrowLeft');
      await settled(page, 2010, kw);
      check('A1 stepping back fades again', (await fadesSeen(page)).length === 2 && await xHidden(page), JSON.stringify(await rec(page, 'x')));
      await ctx.close();
    });

    await group('A2', async () => {
      // the same year arriving as the 30 m file: sharp.json and the @2x files are held back so the 60 m photo is on screen first
      const setup = async page => {
        await page.route('**/sharp.json', async r => { await sleep(600); r.continue(); });
        await page.route('**/*@2x.jpg', async r => { await sleep(700); r.continue(); });
      };
      const { ctx, page } = await mk(b, DESK2, Q('?region=kura&year=2010&view=photo&scan=0'), { setup });
      const ok = await settled(page, 2010, kw * 2);
      const w = await rec(page, 'w');
      check('A2 the 60 m photo was on screen first and the 30 m file replaced it in the same year', ok && w.indexOf(kw) >= 0 && w.indexOf(kw * 2) > w.indexOf(kw), JSON.stringify(w));
      check('A2 the 60 m to 30 m swap does not fade', (await rec(page, 'x')).length === 0, JSON.stringify(await rec(page, 'x')));
      await step(page, 'ArrowRight');
      await settled(page, 2011, kw * 2);
      check('A2 on the same page the next year does fade (the swap check can fail)', (await fadesSeen(page)).length === 1 && await xHidden(page), JSON.stringify(await rec(page, 'x')));
      await ctx.close();
    });

    await group('A3', async () => {
      const { ctx, page } = await mk(b, REDUCE, Q('?region=kura&year=2010&view=photo&scan=0'));
      check('A3 the page sees reduced motion', await page.evaluate(() => matchMedia('(prefers-reduced-motion: reduce)').matches));
      await settled(page, 2010, kw);
      await step(page, 'ArrowRight');
      await settled(page, 2011, kw);
      await step(page, 'ArrowRight');
      await settled(page, 2012, kw);
      check('A3 reduced motion: two year steps and #xcv never shows', (await rec(page, 'x')).length === 0 && await xHidden(page), JSON.stringify(await rec(page, 'x')));
      await ctx.close();
    });

    // one Play run from 1990 serves A and B: the picture fades, the numbers do not count
    await group('AB4', async () => {
      const { ctx, page, log } = await mk(b, DESK, Q('?region=kura&year=1990&view=photo&scan=0'));
      await settled(page, 1990, kw);
      await page.click('#play');
      const end = await until(page, () => document.getElementById('stage').dataset.drawnYear === '2026' && /play/i.test(document.getElementById('play').textContent), null, 60000);
      check('A4 Play from 1990 reaches 2026 and stops', end);
      check('A4 after the run #xcv is hidden, the drawn year is 2026', await xHidden(page) && (await page.evaluate(() => document.getElementById('stage').dataset.drawnYear)) === '2026');
      const x = await rec(page, 'x');
      const n = x.filter(e => e !== 'h').length;
      check('A4 during Play the steps fade (every fade ends hidden)', n >= 30 && x[x.length - 1] === 'h', n + ' fades, ' + JSON.stringify(x.map(e => e === 'h' ? 'h' : e.y)));
      check('B4 during Play the headline numbers never get a moving copy', (await rec(page, 'ov')).length === 0, JSON.stringify(await rec(page, 'ov')));
      // Play pressed on the last year rewinds to the first and plays on: still Play, so still no count
      const seen = (await rec(page, 'ov')).length;
      await page.click('#play');
      await until(page, () => document.getElementById('stage').dataset.drawnYear === '1990', null, 10000);
      await page.click('#play');
      const wrap = await rec(page, 'ov');
      check('B4 Play pressed at 2026 rewinds to 1990 without a moving copy on the numbers', wrap.length === seen, JSON.stringify(wrap.slice(seen)));
      check('A4 no page error', log.errs.length === 0, log.errs.join(' | '));
      await ctx.close();
    });

    // ---------- B. headline numbers ----------
    // two years of Kura where both numbers are real and both differ
    const series = y => L.data.series.find(s => s.year === y);
    const Y0 = 2010, Y1 = 2011;
    const landText = y => '≈ ' + Math.round(series(y).by_region.kura).toLocaleString('en-US') + ' km²';
    const levelText = y => Math.abs(series(y).level_change_m).toFixed(2) + ' m';
    const valuesOf = page => page.evaluate(() => ['n-land', 'n-level'].map(id => { const v = document.querySelector('#' + id + ' .value'); return { id, text: v.textContent, first: v.firstChild.textContent }; }));
    const countsOver = page => until(page, () => !document.querySelector('.num .ov') && !document.querySelector('.num.tw'), null, 4000);
    await group('B1', async () => {
      check('B the two test years have different real numbers', Math.round(series(Y0).by_region.kura) !== Math.round(series(Y1).by_region.kura) && levelText(Y0) !== levelText(Y1));
      const { ctx, page } = await mk(b, DESK, Q(`?region=kura&year=${Y0}&view=photo&scan=0`));
      await settled(page, Y0, kw);
      const v0 = await valuesOf(page);
      check('B1 first load: the numbers show the real values and there is no moving copy', v0[0].first === landText(Y0) && v0[1].first === levelText(Y0) && (await rec(page, 'ov')).length === 0, JSON.stringify(v0));
      await step(page, 'ArrowRight');
      await until(page, () => window.__rec.ov.length >= 2, null, 8000);
      await settled(page, Y1, kw);
      const ov = await rec(page, 'ov');
      const gone = await countsOver(page);
      const v1 = await valuesOf(page);
      check('B1 after a year step each number gets a moving copy', ov.length === 2 && ov.map(o => o.box).sort().join() === 'n-land,n-level', JSON.stringify(ov));
      check('B1 the moving copy is aria-hidden', ov.length > 0 && ov.every(o => o.aria === 'true'), JSON.stringify(ov));
      check('B1 right after the step the real text is already the final value', ov.length === 2 && ov.every(o => o.val === v1.find(v => v.id === o.box).text), JSON.stringify({ ov, v1 }));
      check('B1 and the final value is the true one for 2011', v1[0].first === landText(Y1) && v1[1].first === levelText(Y1), JSON.stringify(v1));
      check('B1 the moving copy starts at the old value', ov.length === 2 && ov.find(o => o.box === 'n-land').text === landText(Y0) && ov.find(o => o.box === 'n-level').text === levelText(Y0), JSON.stringify(ov));
      check('B1 afterwards the moving copy is gone and the real number is visible', gone && await page.evaluate(() => ['n-land', 'n-level'].every(id => getComputedStyle(document.querySelector('#' + id + ' .value')).color !== 'rgba(0, 0, 0, 0)')));
      await ctx.close();
    });
    await group('B2', async () => {
      const { ctx, page } = await mk(b, REDUCE, Q(`?region=kura&year=${Y0}&view=photo&scan=0`));
      await settled(page, Y0, kw);
      await step(page, 'ArrowRight');
      await settled(page, Y1, kw);
      const v1 = await valuesOf(page);
      check('B2 reduced motion: the numbers change at once and no moving copy is made', (await rec(page, 'ov')).length === 0 && v1[0].first === landText(Y1) && v1[1].first === levelText(Y1), JSON.stringify(v1));
      await ctx.close();
    });
    await group('B3', async () => {
      const { ctx, page } = await mk(b, DESK, Q(`?region=kura&year=${Y0}&view=photo&scan=0&lang=az`));
      await settled(page, Y0, kw);
      await step(page, 'ArrowRight');
      await until(page, () => window.__rec.ov.length >= 2, null, 8000);
      await settled(page, Y1, kw);
      const ov = await rec(page, 'ov');
      await countsOver(page);
      const v1 = await valuesOf(page);
      const az = x => x.replace('.', ',');
      check('B3 lang=az: the real level text ends with a decimal comma figure', v1[1].first === az(levelText(Y1)) && /^\d+,\d\d m$/.test(v1[1].first), JSON.stringify(v1));
      const lv = ov.find(o => o.box === 'n-level');
      check('B3 lang=az: the moving copy also counts with a decimal comma', !!lv && /^\d+,\d\d m$/.test(lv.text), JSON.stringify(ov));
      await ctx.close();
    });

    // ---------- C. opening sequence ----------
    const BLOCKS = () => [document.getElementById('stage'), document.getElementById('controls'), ...document.querySelectorAll('.opts > *, .panel > :not(.opts)')];
    await group('C1', async () => {
      const { ctx, page } = await mk(b, DESK, Q('?region=kura&view=photo&year=2010&scan=0'));
      const done = await until(page, () => window.__rec.intro.length >= 2, null, 8000);
      const intro = await rec(page, 'intro');
      check('C1 first load: the intro class goes on once and off once', done && intro.length === 2 && intro[0].on && !intro[1].on, JSON.stringify(intro));
      check('C1 the picture, the year row and the panel blocks all rise', done && ['stage', 'controls'].every(n => intro[0].rise.includes(n)) && intro[0].rise.length >= 6, JSON.stringify(intro[0]));
      await until(page, () => document.getAnimations().filter(a => a.animationName === 'rise').length === 0, null, 4000);
      const end = await page.evaluate(src => {
        const blocks = new Function('return (' + src + ')()')();
        return { n: blocks.length, off: blocks.filter(e => { const c = getComputedStyle(e); return c.opacity !== '1' || c.transform !== 'none' || e.style.getPropertyValue('--d') !== ''; }).map(e => e.id || e.className) };
      }, BLOCKS.toString());
      check('C1 when it ends every animated block is at opacity 1, with no transform and no leftover delay', end.n >= 8 && end.off.length === 0, JSON.stringify(end));
      const started = (await rec(page, 'rise')).length;
      check('C1 the animation started on at least the blocks that were shown', started >= 6, started + ' started');
      // a region switch and a view switch that shows blocks again (the numbers are hidden in the Model test view)
      await page.click('[data-view=test]');
      await until(page, () => document.getElementById('numbers').hidden, null, 6000);
      await page.click('[data-view=photo]');
      const back = await until(page, () => !document.getElementById('numbers').hidden, null, 6000);
      await page.click('#tabs [data-id=absheron]');
      await until(page, () => document.querySelector('#tabs [data-id=absheron]').getAttribute('aria-pressed') === 'true' && document.getElementById('stage').dataset.kind === 'photo', null, 8000);
      await settled(page, await page.evaluate(() => document.getElementById('stage').dataset.drawnYear));
      await page.click('[data-mode=future]');
      await until(page, () => /^f/.test(document.getElementById('stage').dataset.drawnYear), null, 8000);
      await page.click('[data-mode=past]');
      await until(page, () => /^\d/.test(document.getElementById('stage').dataset.drawnYear) && !document.getElementById('numbers').hidden, null, 8000);
      const intro2 = await rec(page, 'intro'), rise2 = (await rec(page, 'rise')).length;
      check('C1 a block shown again after a view switch is back', back);
      check('C1 no replay after view, region and mode switches: intro class not set again, no animation started', intro2.length === 2 && rise2 === started && !(await page.evaluate(() => document.documentElement.classList.contains('intro'))), `${intro2.length} class changes, ${rise2} vs ${started} animations`);
      await ctx.close();
    });
    await group('C2', async () => {
      const { ctx, page } = await mk(b, REDUCE, Q('?region=kura&view=photo&year=2010&scan=0'));
      await settled(page, 2010, kw);
      await sleep(1500);   // longer than the intro lasts
      const r = await page.evaluate(() => ({ intro: window.__rec.intro.length, rise: window.__rec.rise.length, cls: document.documentElement.className, anims: document.getAnimations().filter(a => a.animationName === 'rise').length }));
      check('C2 reduced motion: no opening sequence', r.intro === 0 && r.rise === 0 && r.anims === 0 && !/intro/.test(r.cls), JSON.stringify(r));
      await ctx.close();
    });

    // ---------- D. place names ----------
    const listed = placesAll.filter(p => p.measurable && p.retreat_m > 0).slice(0, 12);
    const expected = (id, max, lang) => {
      const r = reg(id);
      return listed.filter(p => { const x = p.x - r.x0, y = p.y - r.y0; return x >= 0 && y >= 0 && x < r.width * r.step && y < r.height * r.step; })
        .sort((a, c) => c.retreat_m - a.retreat_m).slice(0, max).map(p => lang === 'az' ? p.name_az : p.name_en);
    };
    // island boxes inside a region in a year, and the year with the most
    const boxesIn = (id, y) => {
      const r = reg(id);
      const inR = it => { const b = it.years[Object.keys(it.years).pop()].box; const cx = (b[0] + b[2]) / 2, cy = (b[1] + b[3]) / 2; return cx >= r.x0 && cx < r.x0 + r.width * r.step && cy >= r.y0 && cy < r.y0 + r.height * r.step; };
      return L.isl.islands.filter(it => it.new === true && inR(it) && it.years[y]).length;
    };
    const boxYear = id => { let best = [0, 2026]; for (let y = 1996; y <= 2026; y++) { const n = boxesIn(id, y); if (n > best[0]) best = [n, y]; } return best[1]; };
    // everything the checks need from the page, in one go
    const MEASURE = () => {
      const R = e => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom }; };
      const ro = document.getElementById('readout');
      return {
        names: [...document.querySelectorAll('#names .nm-t')].map(e => ({ text: e.textContent, hot: e.classList.contains('hot'), fw: getComputedStyle(e).fontWeight, ...R(e) })),
        readout: !ro.hidden && ro.offsetWidth > 0 ? { text: ro.textContent, ...R(ro) } : null,
        boxes: [...document.querySelectorAll('#boxes > *')].filter(e => e.offsetWidth > 0).map(e => ({ cls: e.className, ...R(e) })),
        side: [...document.querySelectorAll('#places-list .place .nm')].map(e => e.textContent),
        pe: [document.getElementById('names'), ...document.querySelectorAll('#names *')].map(e => getComputedStyle(e).pointerEvents),
        vis: getComputedStyle(document.getElementById('names')).visibility,
      };
    };
    const meet = (a, c) => a.l < c.r - 0.5 && c.l < a.r - 0.5 && a.t < c.b - 0.5 && c.t < a.b - 0.5;
    const clashes = m => {
      const out = [];
      m.names.forEach((a, i) => {
        m.names.forEach((c, j) => { if (j > i && meet(a, c)) out.push(`${a.text} x ${c.text}`); });
        if (m.readout && meet(a, m.readout)) out.push(a.text + ' x readout');
        m.boxes.forEach(bx => { if (meet(a, bx)) out.push(a.text + ' x ' + bx.cls); });
      });
      return out;
    };
    // a region and a view fully drawn: the picture, the side list, the names layer, and (for the code view) the readout
    const drawn = (page, id, view, year, boxes) => until(page, ([id, view, w, year, boxes]) => {
      const s = document.getElementById('stage');
      return document.querySelector(`#tabs [data-id=${id}]`).getAttribute('aria-pressed') === 'true' && s.dataset.kind === view && !s.classList.contains('loading') && !s.dataset.swap &&
        document.getElementById('pcv').width === w && !document.getElementById('places').hidden && !!document.querySelector('#names .nm-lines') &&
        !!document.getElementById('readout').textContent.match(/\d/) && !document.getElementById('readout').hidden &&
        (!year || s.dataset.drawnYear === String(year)) && (!boxes || document.querySelectorAll('#boxes .box').length > 0);
    }, [id, view, reg(id).width, year || 0, !!boxes], 15000);
    const switchTo = async (page, id, view) => {
      if (await page.evaluate(i => document.querySelector(`#tabs [data-id=${i}]`).getAttribute('aria-pressed') !== 'true', id)) await page.click(`#tabs [data-id=${id}]`);
      if (await page.evaluate(v => document.querySelector(`[data-view=${v}]`).getAttribute('aria-pressed') !== 'true', view)) await page.click(`[data-view=${view}]`);
    };

    for (const [vpName, vp, max, isl] of [['1280', DESK, 6, false], ['390', PHONE, 3, false], ['1280 + islands', DESK, 6, true], ['390 + islands', PHONE, 3, true]]) {
      await group('D1 ' + vpName, async () => {
        const { ctx, page } = await mk(b, vp, Q('?region=absheron&view=photo&scan=0' + (isl ? '&islands=1&year=' + boxYear('absheron') : '')));
        for (const id of ['absheron', 'gizil', 'coast', 'kura']) {
          for (const view of ['photo', 'rings']) {
            if (isl && view === 'rings') continue;   // no boxes in Shorelines
            await switchTo(page, id, view);
            await drawn(page, id, view);
            if (isl) await page.evaluate(y => { const s = document.getElementById('slider'); s.value = y; s.dispatchEvent(new Event('input', { bubbles: true })); }, L.data.years.indexOf(boxYear(id)));   // the slider holds the position in the list of years
            const ok = await drawn(page, id, view, isl ? boxYear(id) : 0, isl);
            await sleep(50);
            const m = await page.evaluate(MEASURE);
            const want = expected(id, max, 'en'), tag = `D1 ${vpName} ${id} ${view}`;
            check(`${tag}: drawn (readout up)`, ok && !!m.readout, JSON.stringify(m.readout));
            if (id === 'kura') check(`${tag}: no names (no listed place inside the picture)`, m.names.length === 0 && want.length === 0, m.names.map(n => n.text).join());
            else {
              // absheron at 390 px with island boxes on has no room left for a name beside the readout and the boxes: it is dropped, never overlapped
              const thin = isl && vpName.startsWith('390') && id === 'absheron';
              check(`${tag}: ${m.names.length} names, ${thin ? 'at most' : 'at least 1 and at most'} ${max}, all from the places in this picture`, (thin || m.names.length >= 1) && m.names.length <= max && m.names.every(n => want.includes(n.text)), JSON.stringify({ got: m.names.map(n => n.text), want }));
              check(`${tag}: every name is in the side list`, m.names.every(n => m.side.includes(n.text)), JSON.stringify({ names: m.names.map(n => n.text), side: m.side }));
              check(`${tag}: no name touches another name, the readout, or an island box or tag`, clashes(m).length === 0, clashes(m).join(' | '));
              check(`${tag}: names layer and every name ignore the pointer`, m.pe.length > 1 && m.pe.every(v => v === 'none'), m.pe.join());
            }
            if (isl) check(`${tag}: island boxes are on the picture (so the clash check has something to hit)`, (m.boxes.length > 0) === (boxesIn(id, boxYear(id)) > 0) && (id === 'kura' || m.boxes.length > 0), m.boxes.length + ' boxes at year ' + boxYear(id));
          }
        }
        await ctx.close();
      });
    }

    // the readout arrives late: history files held 1.2 s, the second-model masks 2.6 s, so it appears and then grows its agreement line
    for (const [vpName, vp, max, id] of [['1280', DESK, 6, 'absheron'], ['390', PHONE, 3, 'absheron'], ['390 gizil', PHONE, 3, 'gizil']]) {
      await group('D2 ' + vpName, async () => {
        const setup = async page => {
          await page.route('**/history/*', async r => { await sleep(1200); r.continue(); });
          await page.route('**/second/*.png', async r => { await sleep(2600); r.continue(); });
        };
        const y = second.year;
        if (!second.regions.includes(id)) throw new Error(id + ' has no second-model mask');
        const { ctx, page } = await mk(b, vp, Q(`?region=${id}&view=photo&scan=0&year=${y}&islands=1`), { setup });
        await until(page, () => !!document.querySelector('#names .nm-t'), null, 8000);
        const early = await page.evaluate(MEASURE);
        check(`D2 ${vpName}: names are up before the readout`, !early.readout && early.names.length >= 1, JSON.stringify({ readout: early.readout && early.readout.text, names: early.names.length }));
        const up = await until(page, () => { const r = document.getElementById('readout'); return !r.hidden && /\d/.test(r.textContent); }, null, 10000);
        const m1 = await page.evaluate(MEASURE);
        const needNames = vpName !== '390';   // absheron at 390 px has no room left beside the readout and the island boxes: its names are dropped, never overlapped
        check(`D2 ${vpName}: readout arrives late, names are clear of it`, up && !!m1.readout && (!needNames || m1.names.length >= 1) && clashes(m1).length === 0, clashes(m1).join(' | ') + ' ' + JSON.stringify(m1.readout && m1.readout.text));
        const grown = await until(page, () => document.getElementById('stage').dataset.second === '1' && /agree/i.test(document.getElementById('readout').textContent), null, 12000);
        await sleep(50);
        const m2 = await page.evaluate(MEASURE);
        check(`D2 ${vpName}: the second-model line makes the readout taller, and the names are still clear`, grown && !!m2.readout && !!m1.readout && (m2.readout.b - m2.readout.t) > (m1.readout.b - m1.readout.t) && (!needNames || m2.names.length >= 1) && clashes(m2).length === 0, JSON.stringify({ h1: m1.readout && m1.readout.b - m1.readout.t, h2: m2.readout && m2.readout.b - m2.readout.t, c: clashes(m2) }));
        check(`D2 ${vpName}: at most ${max} names, all in the side list`, m2.names.length <= max && m2.names.every(n => m2.side.includes(n.text)), m2.names.map(n => n.text).join());
        check(`D2 ${vpName}: island boxes are on the picture when this region has any in ${y}`, (m2.boxes.length > 0) === (boxesIn(id, y) > 0), m2.boxes.length + ' boxes, expected ' + boxesIn(id, y) + ', year ' + y);
        await ctx.close();
      });
    }

    await group('D3', async () => {
      // views and modes with no names (each page shows names in the photo view first, so zero is not "places.json still loading")
      const { ctx, page } = await mk(b, DESK, Q('?region=absheron&view=photo&scan=0'));
      await drawn(page, 'absheron', 'photo');
      const on = await page.evaluate(MEASURE);
      check('D3 Photo view: names shown', on.names.length >= 1);
      await page.click('[data-view=map]');
      await until(page, () => document.getElementById('stage').dataset.kind === 'map', null, 8000);
      const map = await page.evaluate(MEASURE);
      check('D3 Map view: no names', map.names.length === 0 && map.side.length > 0, map.names.length + ' names, side ' + map.side.length);
      await page.click('[data-view=test]');
      await until(page, () => document.getElementById('stage').dataset.kind === 'test', null, 8000);
      const test = await page.evaluate(MEASURE);
      check('D3 Model test view: no names', test.names.length === 0 && test.side.length > 0, test.names.length + ' names');
      await page.click('[data-view=rings]');
      await drawn(page, 'absheron', 'rings');
      check('D3 back in Shorelines: names are back', (await page.evaluate(MEASURE)).names.length >= 1);
      await page.click('[data-mode=future]');
      await until(page, () => /^f/.test(document.getElementById('stage').dataset.drawnYear), null, 8000);
      const fut = await page.evaluate(MEASURE);
      check('D3 Future: no names', fut.names.length === 0 && fut.side.length > 0, fut.names.length + ' names');
      await ctx.close();
      const f = await mk(b, DESK, Q('?region=absheron&mode=future&step=3'));
      await until(f.page, () => /^f/.test(document.getElementById('stage').dataset.drawnYear) && !document.getElementById('places').hidden, null, 12000);
      check('D3 Future opened from the address: no names', (await f.page.evaluate(MEASURE)).names.length === 0);
      await f.ctx.close();
      const t = await mk(b, DESK, Q('?region=absheron&view=test'));
      await until(t.page, () => document.getElementById('stage').dataset.kind === 'test' && !document.getElementById('places').hidden, null, 12000);
      check('D3 Model test opened from the address: no names', (await t.page.evaluate(MEASURE)).names.length === 0);
      await t.ctx.close();
    });

    await group('D4', async () => {
      // the sweep: names are hidden while it runs (so they never sit on a readout that is still growing) and come back after
      const init = () => {
        window.__sw = { sweeping: 0, hiddenWithNames: 0, visibleWhileSweeping: 0, after: null };
        setInterval(() => {
          const sw = document.getElementById('sweep'), n = document.getElementById('names'); if (!sw || !n) return;
          const vis = getComputedStyle(n).visibility, k = n.querySelectorAll('.nm-t').length;
          if (!sw.hidden) { window.__sw.sweeping++; if (vis === 'visible' && k > 0) window.__sw.visibleWhileSweeping++; if (vis === 'hidden' && k > 0) window.__sw.hiddenWithNames++; }
          else if (window.__sw.sweeping) window.__sw.after = { vis, k };
        }, 10);
      };
      const { ctx, page } = await mk(b, DESK, Q('?region=absheron&view=photo&year=2026'), { setup: p => p.addInitScript(init) });
      const end = await until(page, () => window.__sw.sweeping > 5 && window.__sw.after && window.__sw.after.k >= 1 && window.__sw.after.vis === 'visible', null, 20000);
      const sw = await page.evaluate(() => window.__sw);
      check('D4 the scan ran and names were drawn while it ran', sw.sweeping > 5 && sw.hiddenWithNames > 0, JSON.stringify(sw));
      check('D4 no name is visible while the scan sweeps', sw.visibleWhileSweeping === 0, JSON.stringify(sw));
      check('D4 names are back and visible when the sweep is over, clear of the final readout', end && clashes(await page.evaluate(MEASURE)).length === 0 && !!(await page.evaluate(MEASURE)).readout, JSON.stringify(sw));
      await ctx.close();
    });

    await group('D5', async () => {
      // the side list and the names: hover, focus, and leaving. Re-read each time, because every redraw makes new nodes.
      const { ctx, page } = await mk(b, DESK, Q('?region=absheron&view=photo&scan=0'));
      await drawn(page, 'absheron', 'photo');
      const names = (await page.evaluate(MEASURE)).names.map(n => n.text);
      check('D5 there are names to point at', names.length >= 1, names.join());
      const fw = async text => (await page.evaluate(MEASURE)).names.find(n => n.text === text);
      const heavy = n => !!n && n.hot && +n.fw >= 700;
      const calm = n => !!n && !n.hot && +n.fw < 700;
      const rowOf = text => page.locator('#places-list .place', { has: page.locator('.nm', { hasText: new RegExp('^' + text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '$') }) });
      const text = names[0], other = names[names.length - 1];
      check('D5 at rest no name is bold', (await page.evaluate(MEASURE)).names.every(calm));
      await rowOf(text).hover();
      check('D5 hovering a side-list row makes its name bold (and only that one)', heavy(await fw(text)) && (await page.evaluate(MEASURE)).names.filter(n => n.text !== text).every(calm), JSON.stringify(await fw(text)));
      await page.mouse.move(5, 5);
      check('D5 moving the pointer away undoes it', calm(await fw(text)), JSON.stringify(await fw(text)));
      await rowOf(other).focus();
      check('D5 focusing a side-list row makes its name bold', heavy(await fw(other)), JSON.stringify(await fw(other)));
      await page.evaluate(() => document.activeElement.blur());
      check('D5 leaving the row undoes it', calm(await fw(other)), JSON.stringify(await fw(other)));
      await ctx.close();
    });

    await group('D6', async () => {
      // language: coast shows Gobustan in English and Qobustan in Azerbaijani
      const { ctx, page } = await mk(b, DESK, Q('?region=coast&view=photo&scan=0'));
      await drawn(page, 'coast', 'photo');
      const en = (await page.evaluate(MEASURE)).names.map(n => n.text);
      check('D6 English names are the English set, with Gobustan', en.length >= 1 && en.every(n => expected('coast', 6, 'en').includes(n)) && en.includes('Gobustan') && !en.includes('Qobustan'), en.join());
      await page.click('[data-lang=az]');
      await until(page, () => [...document.querySelectorAll('#names .nm-t')].some(e => e.textContent === 'Qobustan'), null, 6000);
      const az = await page.evaluate(MEASURE);
      check('D6 switching to Azerbaijani changes the names and the side list follows', az.names.length >= 1 && az.names.every(n => expected('coast', 6, 'az').includes(n.text) && az.side.includes(n.text)) && az.names.some(n => n.text === 'Qobustan') && !az.names.some(n => n.text === 'Gobustan'), az.names.map(n => n.text).join());
      await page.click('[data-lang=en]');
      await until(page, () => [...document.querySelectorAll('#names .nm-t')].some(e => e.textContent === 'Gobustan'), null, 6000);
      check('D6 and back to English', (await page.evaluate(MEASURE)).names.some(n => n.text === 'Gobustan'));
      await ctx.close();
      const u = await mk(b, DESK, Q('?region=coast&view=photo&scan=0&lang=az'));
      await drawn(u.page, 'coast', 'photo');
      check('D6 opened with lang=az: Azerbaijani names', (await u.page.evaluate(MEASURE)).names.some(n => n.text === 'Qobustan'));
      await u.ctx.close();
    });

    // ---------- E. Shorelines year label ----------
    for (const [name, vp] of [['1440', { viewport: { width: 1440, height: 900 } }], ['820', { viewport: { width: 820, height: 1000 } }], ['390', PHONE]]) {
      await group('E ' + name, async () => {
        const { ctx, page } = await mk(b, vp, Q('?region=kura&view=rings&year=1995&scan=0'));
        await page.evaluate(() => document.fonts.ready);
        await settled(page, 1995);
        const edge = () => page.evaluate(() => { const r = document.getElementById('slider').getBoundingClientRect(); return { l: r.left, w: r.width, label: document.getElementById('year').textContent }; });
        const a = await edge();
        await step(page, 'ArrowRight');
        await settled(page, 1996);
        await until(page, () => document.getElementById('year').textContent.includes('–'), null, 5000);
        const c = await edge();
        check(`E ${name}: the label changes from 1995 to a range`, a.label === '1995' && c.label === '1995–1996', a.label + ' -> ' + c.label);
        check(`E ${name}: stepping 1995 to 1996 does not move the left edge of the slider`, Math.abs(a.l - c.l) < 0.5, `${a.l} -> ${c.l}`);
        await ctx.close();
      });
    }
  } finally {
    await b.close();
  }
  const bad = L.results.filter(r => !r.ok).length;
  console.log(`${L.results.length - bad} passed, ${bad} failed`);
  process.exit(bad ? 1 : 0);
})().catch(e => { console.log('FAIL t12 crashed: ' + (e && e.stack || e)); process.exit(1); });
