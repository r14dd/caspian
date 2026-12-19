// Layout between phone and 1280 px: laptop and tablet windows, English and Azerbaijani, whole coast and Kura close-up, Past and Future.
// Per page: no horizontal overflow, map and slider above the fold, no two header pieces overlapping, view buttons on one line,
// no text under 12 px, no console errors or warnings. Overflow and small-text tests are the ones page2_qa.js uses; header overlap compares bounding boxes pairwise.
const L = require('./lib'); const { sleep } = L;
const check = (name, ok, detail) => L.check(name, ok, JSON.stringify(detail));

const SIZES = [[820, 1180], [1024, 768], [1366, 768], [1440, 900]];
const LANGS = ['en', 'az'];
const REGIONS = [['coast', 'whole coast'], ['kura', 'Kura']];
const MODES = ['past', 'future'];

// Everything is measured inside the page, one call per view.
function measure() {
  const box = e => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom }; };
  const shown = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const out = {};
  out.sw = document.documentElement.scrollWidth; out.iw = innerWidth; out.ih = innerHeight;
  const c = box(document.getElementById('canvas')), s = box(document.getElementById('slider'));
  out.canvas = c; out.slider = s;
  // header pieces: the back link and eyebrow row, the title, the Past/Future switch, the EN/AZ switch, the two links;
  // inside the row the back link and the eyebrow are compared with each other
  const pieces = [['row', '.frame-top'], ['title', '#h1'], ['switch', '#mode-seg'], ['lang', '#lang-seg'], ['more', '#to-more'], ['lab', '#to-lab']];
  const inner = [['back', '.frame-back'], ['eyebrow', '#frame-eyebrow']];
  const grab = list => list.map(([n, q]) => { const e = document.querySelector(q); return e && shown(e) ? { n, ...box(e) } : null; }).filter(Boolean);
  out.head = grab(pieces); out.row = grab(inner);
  out.headMissing = pieces.concat(inner).filter(([n, q]) => { const e = document.querySelector(q); return !e || !shown(e); }).map(p => p[0]);
  out.lang = document.documentElement.lang; out.kind = document.getElementById('stage').dataset.kind;
  out.viewSeg = [...document.querySelectorAll('#view-seg button')].filter(shown).length;
  out.modeSeg = [...document.querySelectorAll('#mode-seg button')].filter(shown).length;
  // a button label is on one line when all its text rects share one top
  out.wrapped = [...document.querySelectorAll('#view-seg button, #mode-seg button')].filter(shown).map(b => {
    const rg = document.createRange(); rg.selectNodeContents(b);
    const tops = new Set([...rg.getClientRects()].filter(r => r.width > 0).map(r => Math.round(r.top)));
    return { t: b.textContent.trim(), lines: tops.size };
  }).filter(o => o.lines !== 1);
  out.small = [];
  document.querySelectorAll('body *').forEach(e => {
    if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) return;
    const f = parseFloat(getComputedStyle(e).fontSize);
    if (f < 12 && e.getBoundingClientRect().width > 0) out.small.push(e.tagName + (e.id ? '#' + e.id : '') + ':' + f);
  });
  return out;
}

const overlap = (a, b) => Math.min(a.r, b.r) - Math.max(a.l, b.l) > 0.5 && Math.min(a.b, b.b) - Math.max(a.t, b.t) > 0.5;

(async () => {
  const b = await L.launch();
  for (const [w, h] of SIZES) {
    const ctx = await b.newContext({ viewport: { width: w, height: h } });
    for (const lg of LANGS) for (const [rid, rname] of REGIONS) for (const mode of MODES) {
      const tag = `${w}x${h} ${lg} ${rname} ${mode}`;
      const page = await ctx.newPage();
      const con = [];
      page.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') con.push(m.type() + ': ' + m.text()); });
      page.on('pageerror', e => con.push('pageerror: ' + e.message));
      await page.goto(L.URL + `?lang=${lg}&region=${rid}` + (mode === 'future' ? '&mode=future' : ''), { waitUntil: 'load' });
      await sleep(2500);
      if (process.env.WIDTHS_PROBE) await page.addStyleTag({ content: process.env.WIDTHS_PROBE });   // used to prove the checks can fail
      const m = await page.evaluate(measure);

      // the page really is in the requested state, so the checks below look at the right thing
      check(`${tag}: page is in the requested language and view`, m.lang === lg && (mode === 'future' ? m.kind === 'future' && m.modeSeg === 2 : m.kind !== 'future' && m.viewSeg > 0 && m.modeSeg === 2), { lang: m.lang, kind: m.kind, viewSeg: m.viewSeg, modeSeg: m.modeSeg });

      check(`${tag}: no horizontal overflow`, m.sw <= m.iw, [m.sw, m.iw]);
      check(`${tag}: map and slider above the fold`, m.canvas.t >= 0 && m.canvas.b <= m.ih && m.slider.t >= 0 && m.slider.b <= m.ih, { canvasBottom: Math.round(m.canvas.b), sliderBottom: Math.round(m.slider.b), innerHeight: m.ih });
      const hit = [];
      for (const set of [m.head, m.row]) for (let i = 0; i < set.length; i++) for (let j = i + 1; j < set.length; j++) if (overlap(set[i], set[j])) hit.push(set[i].n + ' x ' + set[j].n);
      check(`${tag}: header pieces do not overlap`, hit.length === 0 && m.headMissing.length === 0, { overlap: hit, missing: m.headMissing });
      check(`${tag}: view button labels on one line`, m.wrapped.length === 0, { wrapped: m.wrapped });
      check(`${tag}: no text under 12px`, m.small.length === 0, m.small);
      check(`${tag}: no console errors or warnings`, con.length === 0, con);
      await page.close();
    }
    await ctx.close();
  }
  await b.close();
  const bad = L.results.filter(r => !r.ok).length;
  console.log(bad ? bad + ' FAILED' : 'ALL PASS');
  process.exitCode = bad ? 1 : 0;
})().catch(e => { console.log('FAIL widths_qa crashed: ' + (e && e.stack || e)); process.exit(1); });
