const L = require('./lib'); const { check, sleep, D } = L;
(async () => {
  const b = await L.launch();
  const ctx = await b.newContext(L.VP.desktop); 
  const state = p => p.evaluate(() => ({ yr: document.getElementById('year').textContent, tab: (document.querySelector('.tab[aria-pressed=true]') || {}).textContent, view: document.querySelector('#view-seg [aria-pressed=true]').textContent, mode: document.querySelector('#mode-seg [aria-pressed=true]').textContent, isl: document.getElementById('newisl').checked, shore: document.getElementById('shore').checked, shoreVisible: !document.getElementById('o-shore').hidden, photoHidden: getComputedStyle(document.getElementById('pcv')).visibility === 'hidden', url: location.search, slider: document.getElementById('slider').value, max: document.getElementById('slider').max, status: document.getElementById('status').textContent }));
  async function load(q) {
    const page = await ctx.newPage(); const errs = []; const dialogs = [];
    page.on('pageerror', e => errs.push(e.message)); page.on('dialog', d => { dialogs.push(d.message()); d.dismiss(); });
    await page.goto(L.URL + q); await sleep(1500);
    const s = await state(page); const injected = await page.evaluate(() => document.querySelectorAll('script:not(:first-of-type), img[src="x"], svg[onload]').length + document.querySelectorAll('[onerror]').length);
    return { page, s, errs, dialogs, injected };
  }
  // exact restore
  for (const q of ['?region=gizil&year=2003&view=photo&islands=0&shore=0', '?region=absheron&year=1995&view=photo', '?region=kura&year=2014&islands=0', '?region=coast&mode=future&step=5', '?region=absheron&mode=future&step=0']) {
    const { page, s, errs } = await load(q);
    console.log('restore', q, '->', JSON.stringify({ ...s, status: undefined, photoHidden: s.photoHidden }), errs.length ? 'ERRS ' + errs : '');
    // reload from the rewritten URL should be idempotent
    await page.close();
  }
  // roundtrip: build state, read URL, reload, compare
  {
    const page = await ctx.newPage(); await page.goto(L.URL); await sleep(1000);
    await page.click('.tab[data-id="kura"]'); await page.click('[data-view=photo]'); await page.uncheck('#shore'); await page.uncheck('#newisl');
    await page.evaluate(() => { const s = document.getElementById('slider'); s.value = 13; s.dispatchEvent(new Event('input', { bubbles: true })); });
    await sleep(1500); const a = await state(page); await page.reload(); await sleep(1500); const c = await state(page);
    check('roundtrip past state (region,year,photo,shore=0,islands=0) via reload', JSON.stringify({ ...a, status: 0, photoHidden: 0 }) === JSON.stringify({ ...c, status: 0, photoHidden: 0 }), JSON.stringify([a, c]));
    await page.click('[data-mode=future]'); await sleep(300);
    await page.evaluate(() => { const s = document.getElementById('slider'); s.value = 6; s.dispatchEvent(new Event('input', { bubbles: true })); });
    await sleep(1500); const a2 = await state(page); await page.reload(); await sleep(1500); const c2 = await state(page);
    check('roundtrip future state via reload', JSON.stringify({ ...a2, status: 0, photoHidden: 0 }) === JSON.stringify({ ...c2, status: 0, photoHidden: 0 }), JSON.stringify([a2, c2]));
    // back button / history
    await page.close();
  }
  // garbage
  const garbage = ['?year=1800', '?year=abc', '?year=2026.9', '?year=-1', '?year=', '?region=xyz', '?region=__proto__', '?region=constructor', '?step=99&mode=future', '?step=-3&mode=future', '?step=abc&mode=future', '?step=1e9&mode=future', '?mode=<script>alert(1)</script>', '?mode=future<img src=x onerror=alert(1)>', '?region=<img src=x onerror=alert(1)>&year="><svg onload=alert(1)>', '?view=<b>x</b>&islands=<i>&shore=<u>', '?year=2000&year=1995', '?mode=FUTURE', '?mode=future&step=0x3', '#year=1995&region=kura', '?year=2026#year=1991', '?year=__proto__&view=photo&mode=future&step=NaN'];
  let badG = [];
  for (const q of garbage) {
    const { page, s, errs, dialogs, injected } = await load(q);
    const sane = !errs.length && !dialogs.length && !injected && s.yr !== '' && s.yr !== 'NaN' && !/undefined|NaN|null/.test(s.yr + s.tab) && s.tab;
    console.log((sane ? 'ok   ' : 'ODD  ') + q.slice(0, 60).padEnd(60), '->', s.tab, '|', s.yr, '|', s.mode, '|', s.url.slice(0, 50), errs.length ? 'ERR ' + errs[0] : '', dialogs.length ? 'DIALOG' : '');
    if (!sane) badG.push(q);
    await page.close();
  }
  check('garbage URL params: no errors, dialogs or injected nodes', badG.length === 0, badG.join(' ; '));
  await b.close();
  process.exitCode = L.results.some(r => !r.ok) ? 1 : 0;
})();
