// Renders the share clip and stills from the local site into out/share/.
// Usage: node qa/tools/share.js   (from the repo root; site served at QA_URL, default http://localhost:8765/)
const fs = require('fs');
const os = require('os');
const path = require('path');
const http = require('http');
const { spawn, spawnSync } = require('child_process');
const { chromium } = require('../node_modules/playwright-core');

const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const FFMPEG = '/usr/local/bin/ffmpeg';
const BASE = process.env.QA_URL || 'http://localhost:8765/';
const ROOT = path.join(__dirname, '..', '..');
const SITE = path.join(ROOT, 'site');
const OUT = path.join(ROOT, 'out', 'share');
const TMP = fs.mkdtempSync(path.join(process.env.SHARE_TMP || os.tmpdir(), 'share-'));

const FIRST = 1995;
const LAST = 2026;
const STEP_S = 0.3;   // seconds per year in the clip
const HOLD_S = 2;     // final frame hold

function up() {
  return new Promise((res) => {
    const r = http.get(BASE, (m) => { m.resume(); res(m.statusCode === 200); });
    r.on('error', () => res(false));
    r.setTimeout(1500, () => { r.destroy(); res(false); });
  });
}

async function ensureServer() {
  if (await up()) return;
  const p = spawn('python3', ['-m', 'http.server', '8765', '--directory', SITE], { detached: true, stdio: 'ignore' });
  p.unref();
  for (let i = 0; i < 20; i++) {
    await new Promise((r) => setTimeout(r, 250));
    if (await up()) return;
  }
  throw new Error('site server did not start');
}

function run(cmd, args) {
  const r = spawnSync('nice', ['-n', '19', cmd, ...args], { stdio: ['ignore', 'ignore', 'pipe'], encoding: 'utf8' });
  if (r.status !== 0) throw new Error(cmd + ' failed: ' + (r.stderr || '').slice(-600));
}

// Capture-time layout: hides the page chrome, sizes the map, moves the pieces to keep.
// Width and height of the region's map in pixels (its aspect ratio).
async function mapDims(page) {
  return page.evaluate(async () => {
    const d = await (await fetch('data.json')).json();
    const id = new URLSearchParams(location.search).get('region');
    const r = d.regions.find((x) => x.id === id);
    return { w: r.width, h: r.height };
  });
}

// Header band: region name, then the two headline figures. Colours are the page's own variables
// (--seabed = exposed seabed, --water = water); the typeface is inherited from the page.
const BAND_CSS = `
  #band { order: 1; flex: none; display: flex; align-items: flex-end; gap: 40px; white-space: nowrap; }
  #b-name { font-size: 46px; line-height: 1; font-weight: 600; letter-spacing: -0.01em; color: var(--ink); }
  .b-label { font-size: 18px; line-height: 1.3; color: var(--mute); }
  .b-value { font-size: 40px; line-height: 1.1; font-weight: 600; }
  .b-rel { margin-left: 8px; font-size: 18px; font-weight: 400; color: var(--mute); }
  #b-land { min-width: 230px; }
  #b-land .b-value { color: var(--seabed); }
  #b-level .b-num { color: var(--water); }`;

// o: { w, h, pad, yearPx, kind, mapH (max), reserveBottom, legendW, band (header band height, rings only) }
async function layout(page, o) {
  const dims = await mapDims(page);
  const test = o.kind === 'test';
  await page.evaluate((t) => {
    const app = document.querySelector('.app');
    const controls = document.getElementById('controls');
    const legend = document.getElementById('legend');
    app.insertBefore(controls, document.getElementById('content'));   // on the page the year row sits inside the panel, which the card hides
    if (t) {
      const score = document.getElementById('t-score');
      controls.insertBefore(score, controls.firstChild);
      app.appendChild(legend);
    } else {
      controls.appendChild(legend);
    }
  }, test);

  const gap = 20;
  const header = o.header;
  const band = o.band || 0;
  const avail = o.h - o.pad - band - header - (band ? 2 * gap : gap) - o.reserveBottom;
  const ratio = dims.w / dims.h;
  const mh = Math.floor(Math.min(avail, (o.w - 2 * o.pad) / ratio, o.mapH || 1e9));
  const mw = Math.floor(mh * ratio);
  const padX = band ? o.pad : Math.max(o.pad, Math.floor((o.w - mw) / 2));
  const css = `
    html, body { overflow: hidden; background: #fcfcfb; }
    .head, .opts, .method, .lab, footer, #panel, .play, .scrub, .note, #y-first, #y-last { display: none !important; }
    .app { display: flex !important; flex-direction: column; height: 100vh !important; max-width: none !important;
           padding: ${o.pad + Math.floor((avail - mh) / 2)}px ${padX}px 0 !important; gap: 0 !important; }
    .controls { flex: none; display: flex; flex-wrap: nowrap; align-items: flex-end; justify-content: space-between; height: ${header}px; gap: 24px; }
    ${band ? `${BAND_CSS}
    #band { height: ${band}px; }
    .content { order: 2; }
    .controls { order: 3; margin-top: ${gap}px; }` : ''}
    .year { min-width: 0 !important; font-size: ${o.yearPx}px !important; line-height: 1 !important; letter-spacing: -0.01em; }
    #legend { margin: 0 !important; width: ${o.legendW}px; color: #444; }
    .ramp-title { font-size: 20px; color: #2b2b2b; margin-bottom: 6px; }
    .ramp-bar { height: 16px; }
    .ramp-ticks { height: 24px; }
    .ramp-ticks span { font-size: 16px; }
    .ramp-note { font-size: 15px; }
    .legend ul { gap: 6px 26px; }
    ${TOGGLE_CSS}
    .legend li { font-size: 19px; }
    .legend.test li { align-items: center; }
    .legend .swatch { width: 18px; height: 18px; }
    .legend .swatch.line { height: 0; width: 28px; }
    .content { flex: none !important; height: ${mh}px; margin-top: ${gap}px; justify-content: flex-start !important; gap: 0 !important; }
    .map { align-self: flex-start; }
    #canvas { width: ${mw}px !important; height: ${mh}px !important; }
    .pic { width: ${mw - 2}px !important; height: ${mh - 2}px !important; }
    #t-score { font-size: 46px; line-height: 1.1; margin: 0 0 8px; }
    ${test ? `.controls { flex-direction: column; align-items: flex-start; justify-content: flex-start; gap: 0; }
    .year { color: #6c6c68; font-weight: 500 !important; }
    #legend { width: auto; max-width: ${mw}px; margin-top: 22px !important; }
    .legend.test ul { flex-direction: row !important; flex-wrap: wrap; }` : ''}
  `;
  await page.addStyleTag({ content: css });
  return { mw, mh, padX };
}

// The credit line is the page's own footer text, read at capture time.
async function credit(page, pad) {
  await page.evaluate((p) => {
    const f = document.getElementById('foot');
    const t = f ? f.textContent.trim() : '';
    if (!t) throw new Error('page footer is empty');
    const c = document.createElement('div');
    c.id = 'cap';
    c.textContent = t;
    c.style.cssText = 'position:fixed;left:' + p + 'px;right:' + p + 'px;bottom:24px;font-size:18px;line-height:1.3;color:#555;background:#fcfcfb';
    document.body.appendChild(c);
  }, pad);
}

// Writes the band from the page's own side-panel numbers (#n-land, #n-level) and the active region tab.
// Call it again after the page moves to another year so the band never trails the picture.
async function fillBand(page) {
  const r = await page.evaluate(() => {
    const txt = (e) => (e ? e.textContent.replace(/\s+/g, ' ').trim() : '');
    const part = (id) => {
      const root = document.getElementById(id);
      const v = root.querySelector('.value');
      const rel = v.querySelector('.rel');
      const num = Array.from(v.childNodes).filter((n) => n !== rel).map((n) => n.textContent).join('').trim();
      return { label: txt(root.querySelector('.label')), num, rel: txt(rel), cls: v.className, sub: txt(root.querySelector('.sub')) };
    };
    return { name: txt(document.querySelector('.tab[aria-pressed="true"]')), land: part('n-land'), level: part('n-level') };
  });
  for (const [k, p] of [['land', r.land], ['level', r.level]]) {
    if (!/\d/.test(p.num) || /\b(none|grey)\b/.test(p.cls)) throw new Error('band figure ' + k + ' is not a measured value: "' + p.num + '" (' + p.cls + ')');
    if (!p.label) throw new Error('band figure ' + k + ' has no label');
  }
  // an uncertainty the page prints under the figure (whole coast) travels with it
  const unc = r.land.sub.match(/^±\s*[\d.,]+\s*km²/);
  if (unc) r.land.num += ' ' + unc[0];
  await page.evaluate((d) => {
    let b = document.getElementById('band');
    if (!b) {
      b = document.createElement('div');
      b.id = 'band';
      const app = document.querySelector('.app');
      app.insertBefore(b, app.firstChild);
    }
    b.textContent = '';
    const el = (tag, id, cls, text, parent) => {
      const e = document.createElement(tag);
      if (id) e.id = id;
      if (cls) e.className = cls;
      if (text) e.textContent = text;
      parent.appendChild(e);
      return e;
    };
    el('div', 'b-name', '', d.name, b);
    for (const [id, p] of [['b-land', d.land], ['b-level', d.level]]) {
      const s = el('div', id, 'b-stat', '', b);
      el('div', id + '-label', 'b-label', p.label, s);
      const v = el('div', id + '-value', 'b-value', '', s);
      el('span', '', 'b-num', p.num, v);
      if (p.rel) el('span', '', 'b-rel', p.rel, v);
    }
  }, r);
  return r;
}

// Top-to-bottom order check: each selector's box must end before the next one starts.
async function assertStack(page, sels) {
  const bad = await page.evaluate((ss) => {
    const out = [];
    let prev = null;
    for (const s of ss) {
      const e = document.querySelector(s);
      if (!e) { out.push(s + ' missing'); continue; }
      const r = e.getBoundingClientRect();
      if (prev && prev.bottom > r.top + 0.5) out.push(prev.sel + ' overlaps ' + s);
      prev = { sel: s, bottom: r.bottom };
    }
    const b = document.getElementById('band');
    if (b && b.scrollWidth > b.clientWidth + 1) out.push('band wider than its box');
    return out;
  }, sels);
  if (bad.length) throw new Error('layout problem: ' + bad.join('; '));
}

async function settle(page, kind, year) {
  await page.waitForFunction(([k, y]) => {
    const s = document.getElementById('stage');
    return s.dataset.kind === k && (y == null || s.dataset.drawnYear === String(y)) && !s.classList.contains('loading') && !s.dataset.swap && s.dataset.drawnYear !== '' && s.dataset.second !== 'wait' && ((k !== 'photo' && k !== 'rings') || s.classList.contains('code'));
  }, [kind, year], { timeout: 30000 });
  await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
}

async function assertInside(page, sels, w, h) {
  const bad = await page.evaluate(([ss, W, H]) => {
    const out = [];
    for (const s of ss) {
      const e = document.querySelector(s);
      if (!e) { out.push(s + ' missing'); continue; }
      const r = e.getBoundingClientRect();
      if (r.width === 0 || r.left < 0 || r.top < 0 || r.right > W + 0.5 || r.bottom > H + 0.5) out.push(s + ' ' + [r.left, r.top, r.right, r.bottom].map(Math.round));
    }
    const de = document.documentElement;
    if (de.scrollWidth > W || de.scrollHeight > H) out.push('scroll ' + de.scrollWidth + 'x' + de.scrollHeight);
    return out;
  }, [sels, w, h]);
  if (bad.length) throw new Error('layout problem: ' + bad.join('; '));
}

async function open(browser, w, h, query) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1, locale: 'en-US', reducedMotion: 'reduce' });
  const page = await ctx.newPage();
  await page.goto(BASE + '?' + query + '&lang=en&scan=0', { waitUntil: 'load' });
  await page.waitForFunction(() => document.getElementById('stage') && document.getElementById('stage').dataset.drawnYear);
  return { ctx, page };
}

const RINGS = { w: 1080, h: 1080, pad: 48, yearPx: 60, band: 72, header: 100, reserveBottom: 92, legendW: 330, kind: 'rings' };

async function ringsPage(browser, region, year) {
  const { ctx, page } = await open(browser, 1080, 1080, 'view=rings&region=' + region + '&year=' + year);
  await settle(page, 'rings', year);
  const dims = await layout(page, RINGS);
  const name = await page.evaluate(() => document.querySelector('.tab[aria-pressed="true"]').textContent.trim());
  await fillBand(page);
  await credit(page, RINGS.pad);
  await settle(page, 'rings', year);
  return { ctx, page, dims, name };
}

const RINGS_BOXES = ['#band', '#b-name', '#b-land-value', '#b-level-value', '#cap'];
const RINGS_STACK = ['#band', '#content', '#legend', '#cap'];

function ringLabel(y) { return y === FIRST ? String(FIRST) : FIRST + '–' + y; }

async function check(page, kind, year, label) {
  const k = await page.evaluate(() => document.getElementById('stage').dataset.kind);
  if (k !== kind) throw new Error('stage kind ' + k + ', wanted ' + kind);
  if (label != null) {
    const t = await page.evaluate(() => document.getElementById('year').textContent);
    if (t !== label) throw new Error('year label "' + t + '", wanted "' + label + '"');
  }
}

const BA = { w: 1600, h: 900, top: 36, band: 72, yearPx: 52, yearRow: 60, legendRow: 60, reserveBottom: 90, gap: 16, between: 64 };

// On a card the shoreline toggle reads as a plain legend row; the two toggles with no data colour are left out.
const TOGGLE_CSS = `
    #o-new, #o-code { display: none !important; }
    #legend { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 26px; }
    .legend .tg { margin: 0 !important; padding: 0; }
    .legend .tg label { cursor: default; }
    .legend .tg:not(:has(> #o-shore:not([hidden]))) { display: none !important; }
    #legend-rows { margin: 0 !important; flex: 1 1 100%; }`;
// CSS that hides the page chrome and fixes the map's size.
function mapCss(mw, mh) {
  return `
    html, body { overflow: hidden; background: #fcfcfb; }
    .head, .opts, .method, .lab, footer, #panel, .play, .scrub, .note, #y-first, #y-last { display: none !important; }
    #canvas { width: ${mw}px !important; height: ${mh}px !important; }
    .pic { width: ${mw - 2}px !important; height: ${mh - 2}px !important; }`;
}

async function beforeAfter(browser) {
  const years = [1995, 2026];
  const shots = [];
  let size = null;
  for (const y of years) {
    const { ctx, page } = await open(browser, BA.w, BA.h, 'view=photo&region=kura&year=' + y);
    await settle(page, 'photo', y);
    if (!size) {
      const dims = await mapDims(page);
      const avail = BA.h - BA.top - BA.band - BA.yearRow - BA.legendRow - 3 * BA.gap - BA.reserveBottom;
      const mh = Math.floor(Math.min(avail, ((BA.w - 2 * 48 - BA.between) / 2) / (dims.w / dims.h)));
      const mw = Math.floor(mh * dims.w / dims.h);
      // band, maps, legend and credit share one left edge: the pair of maps, centred on the card
      size = { mw, mh, avail, left: Math.floor((BA.w - 2 * mw - BA.between) / 2) };
    }
    const { mw, mh } = size;
    await page.addStyleTag({ content: mapCss(mw, mh) + ' .app { display: block !important; max-width: none !important; padding: 0 !important; } .controls { display: none !important; } .content { margin: 0 !important; }' });
    await settle(page, 'photo', y);
    await check(page, 'photo', y, String(y));
    if (!(await page.evaluate(() => document.getElementById('shore').checked))) throw new Error('shoreline overlay is off');
    if (y === years[0]) {
      const box = await page.evaluate(() => { const r = document.getElementById('stage').getBoundingClientRect(); return { x: r.left, y: r.top, width: r.width, height: r.height }; });
      shots.push((await page.screenshot({ clip: box })).toString('base64'));
      await ctx.close();
      continue;
    }
    // 2026: the live page becomes the card
    await page.evaluate(([b0, mw, mh]) => {
      const $ = (id) => document.getElementById(id);
      const app = document.querySelector('.app'), content = $('content'), map = $('map');
      const col = (id) => { const d = document.createElement('div'); d.id = id; d.className = 'col'; return d; };
      map.insertBefore($('year'), $('stage'));
      map.classList.add('col');
      const fig = col('fig0');
      const y0 = document.createElement('p');
      y0.id = 'year0';
      y0.className = 'year';
      y0.textContent = '1995';
      const img = document.createElement('img');
      img.id = 'img0';
      img.width = mw; img.height = mh;
      img.src = 'data:image/png;base64,' + b0;
      fig.append(y0, img);
      const rule = document.createElement('div');
      rule.id = 'rule';
      content.insertBefore(fig, map);
      content.insertBefore(rule, map);
      app.appendChild($('legend'));
      return img.decode();   // the 1995 picture must be decoded before the capture
    }, [shots[0], mw, mh]);
    const top = BA.top + Math.floor((size.avail - mh) / 2);
    await page.addStyleTag({ content: BAND_CSS + `
      .app { display: flex !important; flex-direction: column; height: 100vh !important; padding: ${top}px ${size.left}px 0 !important; }
      #band { height: ${BA.band}px; }
      .content { order: 2; flex: none !important; display: flex !important; justify-content: flex-start !important; gap: ${(BA.between - 2) / 2}px !important; margin-top: ${BA.gap}px !important; height: ${BA.yearRow + mh}px; }
      .col { display: flex; flex-direction: column; align-items: flex-start; gap: ${BA.yearRow - BA.yearPx}px; align-self: flex-start; }
      .year { min-width: 0 !important; margin: 0 !important; font-size: ${BA.yearPx}px !important; line-height: 1 !important; letter-spacing: -0.01em; }
      #img0 { display: block; }
      #rule { width: 2px; align-self: stretch; background: #e4e2dd; }
      #legend { order: 3; flex: none; margin: ${BA.gap}px 0 0 !important; color: #444; }
      .legend ul { flex-direction: row; flex-wrap: wrap; gap: 6px 26px; }
      ${TOGGLE_CSS}
      .legend .tg:has(> li:not([hidden])), #legend-rows, #legend-rows > ul { display: contents; }
      #legend { margin-bottom: 14px !important; }
      .legend li { font-size: 17px; }
      .legend .swatch { width: 18px; height: 18px; }
      .legend .swatch.line { height: 0; width: 28px; }` });
    await settle(page, 'photo', y);
    await check(page, 'photo', y, String(y));
    await fillBand(page);
    await credit(page, size.left);
    const sels = ['#canvas', '#pcv', '#ocv', '#year', '#year0', '#img0', '#legend', '#band', '#b-name', '#b-land-value', '#b-level-value', '#cap'];
    await assertInside(page, sels, BA.w, BA.h);
    await assertStack(page, ['#band', '#content', '#legend', '#cap']);
    await page.screenshot({ path: path.join(OUT, 'kura_before_after.png') });
    await ctx.close();
  }
  return size;
}

async function main() {
  await ensureServer();
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ['--disable-gpu-vsync'] });
  try {
    // 1. Kura reveal, one PNG per year
    const frames = [];
    {
      const { ctx, page, dims } = await ringsPage(browser, 'kura', FIRST);
      console.log('kura map', dims.mw + 'x' + dims.mh);
      await assertInside(page, ['#canvas', '#pcv', '#rcv', '#year', '#legend', '.ramp-bar', ...RINGS_BOXES], 1080, 1080);
      await assertStack(page, RINGS_STACK);
      const years = await page.evaluate(async () => (await (await fetch('data.json')).json()).years);
      for (let y = FIRST; y <= LAST; y++) {
        if (y > FIRST) {
          await page.evaluate((i) => {
            const s = document.getElementById('slider');
            s.value = i;
            s.dispatchEvent(new Event('input', { bubbles: true }));
          }, years.indexOf(y));
        }
        await settle(page, 'rings', y);
        await check(page, 'rings', y, ringLabel(y));
        await fillBand(page);
        const f = path.join(TMP, 'f' + String(y) + '.png');
        await page.screenshot({ path: f });
        frames.push(f);
      }
      await assertInside(page, ['#canvas', '#year', '#legend', ...RINGS_BOXES], 1080, 1080);
      await assertStack(page, RINGS_STACK);
      fs.copyFileSync(frames[frames.length - 1], path.join(OUT, 'kura_rings.png'));
      await ctx.close();
    }

    // 4. final frames for the other two regions
    for (const region of ['gizil', 'absheron']) {
      const { ctx, page, dims, name } = await ringsPage(browser, region, LAST);
      console.log(region, name, dims.mw + 'x' + dims.mh);
      await assertInside(page, ['#canvas', '#pcv', '#rcv', '#year', '#legend', ...RINGS_BOXES], 1080, 1080);
      await assertStack(page, RINGS_STACK);
      await check(page, 'rings', LAST, ringLabel(LAST));
      await page.screenshot({ path: path.join(OUT, region + '_rings.png') });
      await ctx.close();
    }

    // 5. before / after: one 1600x900 card; the 2026 page is the card, the 1995 map is pasted in beside it
    {
      const maps = await beforeAfter(browser);
      console.log('before/after map', maps.mw + 'x' + maps.mh);
    }

    // 6. model test
    {
      const { ctx, page } = await open(browser, 1080, 1080, 'view=test&region=kura');
      await settle(page, 'test', null);
      await layout(page, { w: 1080, h: 1080, pad: 52, yearPx: 36, header: 112, reserveBottom: 110, legendW: 0, kind: 'test' });
      await settle(page, 'test', null);
      const score = await page.evaluate(() => { const e = document.getElementById('t-score'); return e.hidden ? '' : e.textContent; });
      if (!score.startsWith('Match score')) throw new Error('test headline: "' + score + '"');
      console.log('test headline:', score);
      await assertInside(page, ['#canvas', '#year', '#legend', '#t-score'], 1080, 1080);
      await page.screenshot({ path: path.join(OUT, 'kura_model_test.png') });
      await ctx.close();
    }

    // 2/3. video and gif from the 32 stills
    const list = path.join(TMP, 'list.txt');
    const lines = [];
    frames.forEach((f, i) => {
      lines.push("file '" + f + "'", 'duration ' + (i === frames.length - 1 ? HOLD_S / 2 : STEP_S));
    });
    // the demuxer counts the last duration twice when the final file is repeated
    lines.push("file '" + frames[frames.length - 1] + "'");
    fs.writeFileSync(list, lines.join('\n') + '\n');
    run(FFMPEG, ['-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', list,
      '-vf', 'fps=30,format=yuv420p', '-c:v', 'libx264', '-preset', 'slow', '-crf', '20', '-pix_fmt', 'yuv420p',
      '-an', '-threads', '4', '-movflags', '+faststart', path.join(OUT, 'kura_rings.mp4')]);
    const pal = path.join(TMP, 'pal.png');
    const gv = 'fps=10,scale=720:720:flags=lanczos';
    run(FFMPEG, ['-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', list, '-vf', gv + ',palettegen=stats_mode=full', pal]);
    run(FFMPEG, ['-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', list, '-i', pal, '-lavfi',
      gv + '[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle', '-loop', '0', path.join(OUT, 'kura_rings.gif')]);
  } finally {
    await browser.close();
    fs.rmSync(TMP, { recursive: true, force: true });
  }
}

main().catch((e) => { console.error(e); process.exit(1); });
