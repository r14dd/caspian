// The dark and light modes shared with riad.cc: the saved choice (portfolio-theme) read before first paint, the toggle, the event for the exhibits,
// readable text in both modes at all four times of day, and a map that does not change with the mode. Builds its own contexts and ignores QA_THEME.
const L = require('./lib'); const { check, sleep } = L;
const KEY = 'portfolio-theme';
const DARK_BG = 'rgb(5, 5, 5)', LIGHT_BG = 'rgb(255, 255, 255)';
const SUN = '\u2600\uFE0F', MOON = '\uD83C\uDF19';
const Q = '?region=kura&year=2010&view=map&scan=0';
// the saved choice is written once per tab, so a reload keeps what the page itself saved instead of being seeded again
const seedLight = () => { try { if (!sessionStorage.__seeded) { sessionStorage.__seeded = '1'; localStorage.setItem('portfolio-theme', 'light'); } } catch (e) { /* storage blocked */ } };
// records the state the moment <body> first exists (the head script has run by then) and every later change of html's class
const probe = () => {
  window.__ev = []; window.__cls = [];
  document.addEventListener('caspian:theme', e => window.__ev.push(e.detail.theme));
  const light = () => document.documentElement.classList.contains('light');
  new MutationObserver(() => {   // <html> may not exist yet when this runs, so watch the document
    if (document.body && window.__atBody === undefined) window.__atBody = light();
    else if (window.__atBody !== undefined) window.__cls.push(light());
  }).observe(document, { attributes: true, attributeFilter: ['class'], childList: true, subtree: true });
  document.addEventListener('DOMContentLoaded', () => { window.__dcl = { light: light(), bg: getComputedStyle(document.body).backgroundColor }; });
};
const state = page => page.evaluate(() => ({
  light: document.documentElement.classList.contains('light'),
  key: (() => { try { return localStorage.getItem('portfolio-theme'); } catch (e) { return 'blocked'; } })(),
  label: document.getElementById('theme-toggle').getAttribute('aria-label'),
  icon: document.querySelector('#theme-toggle .theme-icon').textContent,
  meta: document.getElementById('theme-color-meta').getAttribute('content'),
  bg: getComputedStyle(document.body).backgroundColor,
  helper: window.caspianTheme && window.caspianTheme(),
  events: window.__ev.slice(),
}));
const MAPHASH = `(() => {
  const hash = id => { const c = document.getElementById(id), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let h = 0, n = 0; for (let i = 0; i < d.length; i += 4) { h = (h * 31 + d[i] + d[i + 1] * 7 + d[i + 2] * 13) | 0; if (d[i + 3]) n++; } return { h, n }; };
  return { canvas: hash('canvas'), photo: hash('pcv'), year: document.getElementById('stage').dataset.drawnYear };
})()`;
const drawn = async page => { for (let i = 0; i < 200; i++) { if (await page.evaluate(() => !!document.getElementById('stage').dataset.drawnYear)) return true; await sleep(50); } return false; };

(async () => {
  const b = await L.launch({ seed: false });
  for (const vp of ['desktop', 'phone']) {
    const T = vp === 'desktop' ? '1280 ' : '390 ';
    const urls = [];

    // nothing saved: dark, from the first moment
    let ctx = await b.newContext(L.VP[vp]); await ctx.addInitScript(probe);
    let page = await ctx.newPage();
    page.on('request', r => urls.push(r.url()));
    await page.goto(L.URL + Q, { waitUntil: 'domcontentloaded' });
    await page.waitForLoadState('load'); await drawn(page);
    let st = await state(page);
    const early = await page.evaluate(() => ({ atBody: window.__atBody, dcl: window.__dcl, later: window.__cls.length }));
    check(T + 'nothing saved: html has no light class and the background is the site\'s dark', !st.light && st.bg === DARK_BG && st.helper === 'dark' && early.atBody === false && early.dcl && early.dcl.light === false && early.dcl.bg === DARK_BG, JSON.stringify([st, early]));
    check(T + 'nothing saved: toggle offers light mode, shows the sun, theme-color is #050505', st.label === 'Switch to light mode' && st.icon === SUN && st.meta === '#050505', JSON.stringify(st));
    check(T + 'nothing saved: nothing is written until the visitor chooses', st.key === null, String(st.key));

    // toggle: light, then dark again; the key is written the way riad.cc writes it ('light' / 'dark', never removed)
    const afterClick = async () => { await sleep(450); return state(page); };
    await page.click('#theme-toggle');
    st = await afterClick();
    check(T + 'toggle to light: class, key, label, icon, meta, helper, event, background', st.light && st.key === 'light' && st.label === 'Switch to dark mode' && st.icon === MOON && st.meta === '#ffffff' && st.helper === 'light' && JSON.stringify(st.events) === '["light"]' && st.bg === LIGHT_BG, JSON.stringify(st));
    await page.reload({ waitUntil: 'load' }); await drawn(page);
    st = await state(page);
    check(T + 'the choice survives a reload (light)', st.light && st.key === 'light' && st.bg === LIGHT_BG && st.icon === MOON, JSON.stringify(st));
    await page.click('#theme-toggle');
    st = await afterClick();
    check(T + 'toggle back to dark: class, key written as dark, label, icon, meta, helper, event, background', !st.light && st.key === 'dark' && st.label === 'Switch to light mode' && st.icon === SUN && st.meta === '#050505' && st.helper === 'dark' && JSON.stringify(st.events) === '["dark"]' && st.bg === DARK_BG, JSON.stringify(st));
    await page.reload({ waitUntil: 'load' }); await drawn(page);
    st = await state(page);
    check(T + 'the choice survives a reload (dark, saved)', !st.light && st.key === 'dark' && st.bg === DARK_BG, JSON.stringify(st));
    // the label follows the language and says what the press will do; the language switch keeps its own key
    await page.click('#lang-seg [data-lang=az]'); await sleep(300);
    st = await state(page);
    const lang = await page.evaluate(() => localStorage.getItem('lang'));
    check(T + 'AZ: the toggle says what it will do, and the theme key is untouched', st.label === 'İşıqlı temaya keç' && st.key === 'dark' && lang === 'az', JSON.stringify([st.label, st.key, lang]));
    await page.click('#theme-toggle'); st = await afterClick();
    check(T + 'AZ: light label', st.light && st.label === 'Qaranlıq temaya keç', st.label);
    await page.click('#lang-seg [data-lang=en]'); await sleep(200);
    // the keyboard shortcut of riad.cc
    await page.evaluate(() => document.activeElement && document.activeElement.blur());
    await page.keyboard.press('Backslash'); st = await afterClick();
    check(T + 'backslash toggles the theme', !st.light && st.key === 'dark', JSON.stringify([st.light, st.key]));
    await page.keyboard.press('Backslash'); await afterClick();   // left in light for the contrast checks

    // readable text and marks in both modes, at every time of day
    for (const mode of ['light', 'dark']) {
      if ((await state(page)).light !== (mode === 'light')) { await page.click('#theme-toggle'); await sleep(450); }
      for (const period of ['night', 'morning', 'afternoon', 'evening']) {
        await page.evaluate(p => { document.documentElement.dataset.period = p; }, period); await sleep(100);
        const bad = (await L.contrast(page)).filter(p => p.missing || p.ratio < p.bar).map(p => p.missing ? p.name + ' missing' : `${p.name} ${p.ratio}<${p.bar} (${p.fg} on ${p.bg})`);
        check(`${T}${mode} ${period}: text, links, eyebrow and series colours meet their contrast bar`, bad.length === 0, bad.join('; '));
      }
    }
    // the accent follows the period in both modes: the six rules differ from the default
    const acc = {};
    for (const mode of ['light', 'dark']) {
      if ((await state(page)).light !== (mode === 'light')) { await page.click('#theme-toggle'); await sleep(450); }
      for (const period of ['night', 'morning', 'afternoon', 'evening']) {
        await page.evaluate(p => { document.documentElement.dataset.period = p; }, period);
        acc[mode + period] = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--accent').trim());
      }
    }
    check(T + 'accent per period matches riad.cc in both modes', JSON.stringify(acc) === JSON.stringify({ lightnight: '#5a6ea0', lightmorning: '#8a7030', lightafternoon: '#876c30', lightevening: '#925c2e', darknight: '#8ca0d2', darkmorning: '#d2aa5a', darkafternoon: '#c9a55a', darkevening: '#d28c50' }), JSON.stringify(acc));
    const c2 = await b.newContext(L.VP[vp]); const p2 = await c2.newPage();
    await p2.goto(L.URL, { waitUntil: 'domcontentloaded' });
    const stamped = await p2.evaluate(() => document.documentElement.dataset.period);
    await c2.close();
    check(T + 'data-period is stamped at load', ['night', 'morning', 'afternoon', 'evening'].includes(stamped), String(stamped));

    // the film: present, nothing fetched, captions, its box reserved
    await page.evaluate(() => { document.documentElement.classList.remove('light'); });
    const film = await page.evaluate(() => {
      const v = document.querySelector('#film video'), r = v && v.getBoundingClientRect();
      return { h2: (document.getElementById('film-h') || {}).textContent, lead: (document.getElementById('film-lead') || {}).textContent, preload: v && v.getAttribute('preload'), controls: v && v.hasAttribute('controls'), poster: v && v.getAttribute('poster'),
        cap: v && !!v.querySelector('track[kind="captions"][srclang="en"]'), src: v && !!v.querySelector('source[type="video/mp4"]'), ratio: r && +(r.width / r.height).toFixed(3), link: document.getElementById('to-film').getAttribute('href'), linkText: document.getElementById('to-film').textContent,
        before: document.getElementById('more').previousElementSibling.id, state: v && v.readyState, net: v && v.networkState };
    });
    check(T + 'film block: heading, sentence, video with preload=none, controls, poster and a captions track', film.h2 === 'The film' && /^Two minutes, narrated/.test(film.lead) && film.preload === 'none' && film.controls && film.poster === 'film/poster.jpg' && film.cap && film.src, JSON.stringify(film));
    check(T + 'film block: 16:9 box reserved before play, sits right before #more, header link points at it', Math.abs(film.ratio - 16 / 9) < 0.01 && film.before === 'film' && film.link === '#film' && film.linkText === 'Film', JSON.stringify(film));
    check(T + 'film is not fetched on load (no .mp4 request, nothing buffered)', !urls.some(u => /\.mp4(\?|$)/.test(u)) && film.state === 0, JSON.stringify([urls.filter(u => /film/.test(u)), film.state]));
    await ctx.close();

    // saved light: light before first paint, no dark frame
    ctx = await b.newContext(L.VP[vp]); await ctx.addInitScript(seedLight); await ctx.addInitScript(probe);
    page = await ctx.newPage();
    await page.goto(L.URL + Q, { waitUntil: 'domcontentloaded' });
    const px = await page.screenshot({ clip: { x: 2, y: 2, width: 2, height: 2 }, type: 'png' });
    await page.waitForLoadState('load'); await drawn(page);
    st = await state(page);
    const e2 = await page.evaluate(() => ({ atBody: window.__atBody, dcl: window.__dcl, later: window.__cls }));
    check(T + 'saved light: light when <body> first exists and at DOMContentLoaded, and the class never changes after', st.light && e2.atBody === true && e2.dcl && e2.dcl.light === true && e2.dcl.bg === LIGHT_BG && e2.later.every(v => v === true), JSON.stringify([st, e2]));
    check(T + 'saved light: first screenshot is white, not a dark frame', await (async () => { const p = await ctx.newPage(); await p.setContent(`<img src="data:image/png;base64,${px.toString('base64')}">`); const v = await p.evaluate(() => new Promise(r => { const i = document.querySelector('img'); const f = () => { const c = document.createElement('canvas'); c.width = i.naturalWidth; c.height = i.naturalHeight; const g = c.getContext('2d'); g.drawImage(i, 0, 0); r([...g.getImageData(0, 0, 1, 1).data]); }; i.complete ? f() : (i.onload = f); })); await p.close(); return v[0] > 245 && v[1] > 245 && v[2] > 245; })(), 'pixel not white');
    check(T + 'saved light: toggle shows the moon and offers dark mode', st.icon === MOON && st.label === 'Switch to dark mode' && st.meta === '#ffffff', JSON.stringify(st));
    await ctx.close();
  }

  // the map is a plate: the same picture in both modes, for the same year and view
  for (const [vp, view] of [['desktop', 'map'], ['desktop', 'photo'], ['phone', 'map']]) {
    const T = (vp === 'desktop' ? '1280 ' : '390 ') + view + ': ';
    const ctx = await b.newContext(L.VP[vp]);
    const page = await ctx.newPage();
    await page.goto(L.URL + Q.replace('view=map', 'view=' + view), { waitUntil: 'load' }); await drawn(page); await sleep(2000);
    const dark = await page.evaluate(MAPHASH);
    await page.click('#theme-toggle'); await sleep(600);
    const light = await page.evaluate(MAPHASH);
    const key = view === 'map' ? 'canvas' : 'photo';
    check(T + 'map pixels are identical in dark and light (same year, same view)', dark[key].n > 1000 && JSON.stringify(dark) === JSON.stringify(light) && dark.year === light.year, JSON.stringify([dark, light]));
    const frame = await page.evaluate(() => { const s = document.getElementById('stage'), c = getComputedStyle(document.getElementById('canvas')); return { radius: getComputedStyle(s).borderTopLeftRadius, bg: c.backgroundColor, border: c.borderTopWidth }; });
    check(T + 'plate keeps paper in light mode and has the site radius', frame.bg === 'rgb(255, 255, 255)' && frame.radius === '10px', JSON.stringify(frame));
    await page.click('#theme-toggle'); await sleep(600);
    const frameDark = await page.evaluate(() => getComputedStyle(document.getElementById('canvas')).backgroundColor);
    check(T + 'plate keeps paper in dark mode', frameDark === 'rgb(255, 255, 255)', frameDark);
    await ctx.close();
  }

  // what is drawn over the map keeps paper and ink in both modes: the island tip, the readout and the island tags
  const OVER = [{ name: 'island tip', sel: '#box-tip', bar: 4.5 }, { name: 'readout', sel: '#readout', bar: 4.5 }, { name: 'island tag', sel: '.pill', bar: 4.5 }];
  for (const mode of ['dark', 'light']) {
    const ctx = await b.newContext(L.VP.desktop);
    if (mode === 'light') await ctx.addInitScript(seedLight);
    const page = await ctx.newPage();
    await page.goto(L.URL + '?region=absheron&year=2026&view=photo&islands=1&scan=0', { waitUntil: 'load' }); await drawn(page); await sleep(2500);
    const box = page.locator('.box').first();
    const n = await page.locator('.box').count();
    if (n) { await box.hover(); await sleep(400); }
    const rows = await L.contrast(page, OVER);
    const bad = rows.filter(r => r.missing || r.ratio < r.bar).map(r => r.missing ? r.name + ' not shown' : `${r.name} ${r.ratio}<${r.bar} (${r.fg} on ${r.bg})`);
    check(`${mode}: ${n} island boxes; the tip, readout and tags over the map are readable (paper under ink)`, n > 0 && bad.length === 0, bad.join('; '));
    await ctx.close();
  }

  // the header after the new links and controls: nothing overlaps or runs off the window, in both languages, at a phone, two tablet widths and a laptop
  const HEAD = ['.frame-top', '#h1', '#to-film', '#to-more', '#to-lab', '#mode-seg', '#theme-toggle', '#lang-seg'];
  for (const w of [390, 760, 1000, 1280]) for (const lang of ['en', 'az']) {
    const ctx = await b.newContext({ viewport: { width: w, height: 800 } });
    const page = await ctx.newPage();
    await page.goto(L.URL + '?lang=' + lang, { waitUntil: 'load' }); await sleep(2500);
    const m = await page.evaluate(sels => ({
      rects: sels.map(q => { const e = document.querySelector(q), r = e && e.getBoundingClientRect(); return e && r.width > 0 ? { n: q, l: r.left, r: r.right, t: r.top, b: r.bottom } : { n: q, missing: true }; }),
      over: document.documentElement.scrollWidth - innerWidth,
    }), HEAD);
    const miss = m.rects.filter(r => r.missing).map(r => r.n), got = m.rects.filter(r => !r.missing), hit = [];
    for (let i = 0; i < got.length; i++) for (let j = i + 1; j < got.length; j++) if (Math.min(got[i].r, got[j].r) - Math.max(got[i].l, got[j].l) > 0.5 && Math.min(got[i].b, got[j].b) - Math.max(got[i].t, got[j].t) > 0.5) hit.push(got[i].n + ' x ' + got[j].n);
    check(`${w} ${lang}: header pieces (Film link, theme toggle and the rest) are all there, do not overlap and do not widen the page`, miss.length === 0 && hit.length === 0 && m.over <= 0, JSON.stringify({ miss, hit, over: m.over }));
    await ctx.close();
  }

  // the control group is fixed like riad.cc's .lang-switcher: it stays on screen while the page scrolls, blurs what is behind it at laptop widths,
  // glows on hover, and the toggle's click sound is made by the first press and not before
  for (const vp of ['desktop', 'phone']) {
    const T = (vp === 'desktop' ? '1280 ' : '390 ');
    const ctx = await b.newContext(L.VP[vp]);
    await ctx.addInitScript(() => {
      const Orig = window.AudioContext || window.webkitAudioContext; window.__ac = { made: 0, started: 0 };
      if (!Orig) return;
      window.AudioContext = function (...a) {
        const c = new Orig(...a); window.__ac.made++;
        const mk = c.createOscillator.bind(c);
        c.createOscillator = () => { const o = mk(), st = o.start.bind(o); o.start = (...x) => { window.__ac.started++; return st(...x); }; return o; };
        return c;
      };
    });
    const page = await ctx.newPage();
    await page.goto(L.URL, { waitUntil: 'load' }); await drawn(page); await sleep(2500);
    const grp = () => page.evaluate(() => { const g = document.getElementById('ctl'), r = g.getBoundingClientRect(), c = getComputedStyle(g); return { pos: c.position, top: Math.round(r.top), right: Math.round(innerWidth - r.right), z: c.zIndex, inView: r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth }; });
    const g0 = await grp();
    const want = vp === 'desktop' ? { top: 24, right: 24 } : { top: 16, right: 16 };
    check(T + 'control group is position: fixed at the site\'s offsets (top, right) with z-index 200', g0.pos === 'fixed' && g0.top === want.top && g0.right === want.right && g0.z === '200', JSON.stringify(g0));
    const blur = await page.evaluate(() => ['theme-toggle', 'lang-seg'].map(id => { const c = getComputedStyle(document.getElementById(id)); return [c.backdropFilter, c.webkitBackdropFilter]; }));
    if (vp === 'desktop') check(T + 'pills blur what is behind them (backdrop-filter blur(10px))', blur.every(x => x[0] === 'blur(10px)'), JSON.stringify(blur));
    else check(T + 'on a phone the blur is dropped for the near-opaque panel, as on riad.cc', blur.every(x => x[0] === 'none'), JSON.stringify(blur));
    await page.click('#to-lab'); await sleep(3500);
    const g1 = await grp();
    check(T + 'control group stays in the viewport at the same place after scrolling to #lab', g1.pos === 'fixed' && g1.inView && g1.top === g0.top && g1.right === g0.right, JSON.stringify(g1));
    await page.evaluate(() => window.scrollTo(0, 0)); await sleep(300);
    if (vp === 'desktop') {
      const sh = () => page.evaluate(() => { const c = getComputedStyle(document.getElementById('theme-toggle')); return [c.boxShadow, c.borderTopColor]; });
      const before = await sh();
      await page.hover('#theme-toggle'); await sleep(500);
      const after = await sh();
      check(T + 'hovering the toggle adds the accent glow (box-shadow 0 0 18px) and brightens its border', before[0] === 'none' && /18px/.test(after[0]) && after[0] !== 'none' && after[1] !== before[1], JSON.stringify([before, after]));
      await page.mouse.move(600, 400);
    }
    const a0 = await page.evaluate(() => window.__ac);
    check(T + 'no audio context is made or played before the first press', a0.made === 0 && a0.started === 0, JSON.stringify(a0));
    await page.click('#theme-toggle'); await sleep(300);
    const a1 = await page.evaluate(() => window.__ac);
    check(T + 'the first press makes the audio context and plays one tone', a1.made === 1 && a1.started === 1, JSON.stringify(a1));
    await page.click('#theme-toggle'); await sleep(300);
    const a2 = await page.evaluate(() => window.__ac);
    check(T + 'every press plays one tone on the same context', a2.made === 1 && a2.started === 2, JSON.stringify(a2));
    await ctx.close();
    // the visitor's mute on riad.cc (portfolio-muted = 1) carries over: the toggle still works, and is silent
    const mctx = await b.newContext(L.VP[vp]);
    await mctx.addInitScript(() => { try { localStorage.setItem('portfolio-muted', '1'); } catch (e) { /* storage blocked */ } window.__ac = { made: 0 }; const Orig = window.AudioContext; window.AudioContext = function (...a) { window.__ac.made++; return new Orig(...a); }; });
    const mp = await mctx.newPage();
    await mp.goto(L.URL, { waitUntil: 'load' }); await sleep(1500);
    await mp.click('#theme-toggle'); await sleep(400);
    const mu = await mp.evaluate(() => ({ made: window.__ac.made, light: document.documentElement.classList.contains('light') }));
    check(T + 'muted on riad.cc: the press toggles the theme and makes no sound', mu.made === 0 && mu.light === true, JSON.stringify(mu));
    await mctx.close();
  }

  // with the group fixed, a heading that a link lands on, and the film's picture, are not under it
  for (const vp of ['desktop', 'phone']) for (const lang of ['en', 'az']) for (const id of ['film', 'more', 'lab']) {
    const T = `${vp === 'desktop' ? '1280 ' : '390 '}${lang} #${id}: `;
    const ctx = await b.newContext(L.VP[vp]);
    const page = await ctx.newPage();
    await page.goto(L.URL + '?lang=' + lang, { waitUntil: 'load' }); await sleep(2500);
    await page.click('#to-' + id);
    if (id === 'lab') await page.waitForFunction(() => document.querySelector('.lab-whole-notes li') && document.querySelector('.lab-k77-notes li'), null, { timeout: 15000 }).catch(() => {});
    await sleep(3500);
    const m = await page.evaluate(i => {
      // the text's own lines (a heading's box spans the column, its words do not), and the video's box
      const rects = e => { if (e.tagName === 'VIDEO') return [e.getBoundingClientRect()]; const rg = document.createRange(); rg.selectNodeContents(e); return [...rg.getClientRects()]; };
      const g = document.getElementById('ctl').getBoundingClientRect(), sec = document.getElementById(i);
      const hit = [...sec.querySelectorAll('.lab-head h2, .lab-head p, video')].filter(e => rects(e).some(p => Math.min(p.right, g.right) - Math.max(p.left, g.left) > 0.5 && Math.min(p.bottom, g.bottom) - Math.max(p.top, g.top) > 0.5)).map(e => e.tagName + (e.id ? '#' + e.id : ''));
      return { top: sec.getBoundingClientRect().top, hit };
    }, id);
    check(T + 'lands at the top and nothing in its head (heading, sentence, video) is under the control group', Math.abs(m.top) <= 10 && m.hit.length === 0, JSON.stringify(m));
    await ctx.close();
  }

  // the header link lands on the film, cold and by click
  for (const [vp, hash] of [['desktop', true], ['desktop', false], ['phone', false]]) {
    const T = (vp === 'desktop' ? '1280 ' : '390 ') + (hash ? 'pasted #film link' : 'Film header link') + ': ';
    const ctx = await b.newContext(L.VP[vp]);
    const page = await ctx.newPage();
    await page.goto(L.URL + (hash ? '#film' : ''), { waitUntil: 'load' });
    if (!hash) await page.click('#to-film');
    let top = null;
    for (let i = 0; i < 40; i++) { await sleep(300); top = await page.evaluate(() => document.getElementById('film').getBoundingClientRect().top); if (i > 6 && Math.abs(top) < 40) break; }
    await sleep(900);
    top = await page.evaluate(() => document.getElementById('film').getBoundingClientRect().top);
    check(T + 'lands with the film section at the top of the window', Math.abs(top) < 40, String(Math.round(top)));
    await ctx.close();
  }
  await b.close();
  const failed = L.results.filter(r => !r.ok).length;
  console.log(`${L.results.length - failed} passed, ${failed} failed`);
  process.exitCode = failed ? 1 : 0;
})();
