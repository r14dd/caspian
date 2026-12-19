/* The project's small U-Net, run live in the visitor's browser, drawing its own internal maps.
   window.LAB_NET(host, lang) builds the exhibit inside host and returns { setLang }.
   Nothing is fetched until it is called: net.json, net.bin, net-worker.js, one photo and one water map. */
(function () {
  'use strict';

  var cs = document.currentScript && document.currentScript.src;
  var BASE = cs ? cs.replace(/[^\/]*$/, '') : 'lab/';           // folder of this file
  var SITE = BASE.replace(/lab\/$/, '');                        // site root, for photos/ and history/
  var T = 128, GAP = 2, WIDE_FROM = 840, WAVE_STEP = 190;
  var WATER = '#3b6fb6', VIOLET = '#7d3cc8';
  var PALE = '#f0efeb';   // an empty map tile: the paper of the plate it is drawn on, the same in both modes
  var REGIONS = ['kura', 'gizil'];
  var SVGNS = 'http://www.w3.org/2000/svg';

  var CSS = [
    '.lab-net { color: var(--ink); font: 14px/1.5 var(--font, system-ui, sans-serif); max-width: 1200px; }',
    '.lab-net *, .lab-net *::before, .lab-net *::after { box-sizing: border-box; }',
    '.lab-net-top { display: grid; grid-template-columns: minmax(0, 440px) minmax(0, 1fr); gap: 24px 36px; align-items: start; margin-bottom: 40px; }',
    '.lab-net-seg { display: inline-flex; border: 1px solid var(--edge); max-width: 100%; }',
    '.lab-net-seg button { min-height: 44px; min-width: 44px; padding: 0 16px; border: 0; border-radius: 0; background: var(--surface); color: var(--ink); cursor: pointer; font-size: 14px; }',
    '.lab-net-seg button + button { border-left: 1px solid var(--edge); }',
    '.lab-net-seg button[aria-pressed="true"] { background: var(--ink); color: var(--bg); font-weight: 600; }',
    '.lab-net-photo { position: relative; margin: 12px 0 8px; background: var(--land); border: 1px solid var(--frame); border-radius: var(--radius-md); overflow: hidden; line-height: 0; cursor: crosshair; touch-action: pan-y; user-select: none; -webkit-user-select: none; }',
    '.lab-net-photo canvas { display: block; width: 100%; height: auto; }',
    '.lab-net-photo:focus-visible { outline: 2px solid var(--ink); outline-offset: 3px; }',
    '.lab-net-frame { position: absolute; border: 2px solid var(--plate-bg, #fcfcfb); outline: 1.5px solid var(--plate-ink, #2b2b2b); pointer-events: none; }',
    '.lab-net-hint { margin: 0; max-width: 52ch; color: var(--mute); font-size: 13px; }',
    '.lab-net-pair { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }',
    '.lab-net-fig { margin: 0; min-width: 0; }',
    '.lab-net-fig canvas { display: block; width: 100%; height: auto; aspect-ratio: 1; image-rendering: pixelated; border: 1px solid var(--frame); border-radius: var(--radius-md); background: var(--land); }',
    '.lab-net-fig figcaption { margin-top: 6px; font-size: 13px; line-height: 1.35; }',
    '.lab-net-stats { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin: 20px 0 14px; }',
    '.lab-net-num { font-size: 20px; line-height: 1.1; font-weight: 600; }',
    '.lab-net-numlab { margin-top: 4px; color: var(--mute); font-size: 13px; line-height: 1.35; }',
    '.lab-net-key { display: flex; flex-wrap: wrap; gap: 6px 18px; margin: 0; padding: 0; list-style: none; font-size: 13px; }',
    '.lab-net-key li { display: flex; align-items: center; gap: 7px; }',
    '.lab-net-sw { display: inline-block; width: 14px; height: 14px; flex: none; border: 1px solid var(--plate-land-edge, #cfccc3); }',
    '.lab-net-status { margin: 10px 0 0; min-height: 20px; color: var(--mute); font-size: 13px; }',
    '.lab-net-u { position: relative; margin: 0 0 14px; }',
    '.lab-net-u-wide { display: grid; grid-template-columns: 1fr 2.8fr 1fr 2.8fr 1fr; column-gap: 12px; row-gap: 44px; align-items: start; }',
    '.lab-net-u-stack { display: flex; flex-direction: column; gap: 30px; padding-left: 22px; }',
    '.lab-net-blk { min-width: 0; }',
    '.lab-net-u-wide .lab-net-blk[data-id="in"] { grid-area: 1 / 1; align-self: center; }',
    '.lab-net-u-wide .lab-net-blk[data-id="d1"] { grid-area: 1 / 2; }',
    '.lab-net-u-wide .lab-net-blk[data-id="u1"] { grid-area: 1 / 4; }',
    '.lab-net-u-wide .lab-net-blk[data-id="out"] { grid-area: 1 / 5; align-self: center; }',
    '.lab-net-u-wide .lab-net-blk[data-id="d2"] { grid-area: 2 / 2; }',
    '.lab-net-u-wide .lab-net-blk[data-id="u2"] { grid-area: 2 / 4; }',
    '.lab-net-u-wide .lab-net-blk[data-id="d3"] { grid-area: 3 / 2 / 4 / 5; justify-self: center; }',
    '.lab-net-head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 0 10px; margin-bottom: 6px; min-height: 40px; }',
    '.lab-net-name { font-size: 14px; font-weight: 600; }',
    '.lab-net-shape { font-size: 13px; color: var(--mute); }',
    '.lab-net-shown { flex-basis: 100%; color: var(--mute); font-size: 12px; line-height: 1.3; }',
    '.lab-net-cvh { width: 100%; }',
    '.lab-net-cvh canvas { display: block; }',
    '.lab-net-wires { position: absolute; left: 0; top: 0; pointer-events: none; overflow: visible; }',
    '.lab-net-wires text { font: 12px var(--font, system-ui, sans-serif); fill: var(--ink); paint-order: stroke; stroke: var(--bg); stroke-width: 4px; }',
    '.lab-net-wa { stroke: var(--mute); }',
    '.lab-net-wk { stroke: var(--ink); }',
    '.lab-net-ha { fill: var(--mute); }',
    '.lab-net-hk { fill: var(--ink); }',
    '.lab-net-legend { margin: 0 0 24px; max-width: 78ch; color: var(--mute); font-size: 13px; }',
    '.lab-net-cap { margin: 0; max-width: 70ch; padding-top: 14px; border-top: 1px solid var(--rule); font-size: 15px; }',
    '@media (max-width: 840px) {',
    '  .lab-net-top { grid-template-columns: minmax(0, 1fr); margin-bottom: 32px; }',
    '  .lab-net-num { font-size: 20px; }',
    '}'
  ].join('\n');

  var STR = {
    en: {
      region: 'Region',
      regions: { kura: 'Kura delta', gizil: 'Gizil-Aghaj bay' },
      hint: 'Click, tap or use the arrow keys to move the frame (Shift for bigger steps).',
      photoLabel: function (p) { return '2026 satellite photo of ' + p.r + '. Frame at x ' + p.x + ', y ' + p.y + '. Arrow keys move it.'; },
      loading: 'Loading the network and the photo…',
      running: 'Running…',
      done: 'Done.',
      failed: 'The network could not run here: ',
      answer: 'The network\'s answer',
      project: 'The project\'s water map (from the infrared test)',
      iou: 'Agreement between the two (IoU)',
      time: 'Run time in this browser',
      none: 'no water in either',
      ms: ' ms',
      kWater: 'Water in both', kLand: 'Land in both', kDiff: 'The two disagree',
      inName: 'Input patch', outName: 'Water probability',
      step: function (n) { return 'Step ' + n; },
      shown: function (n, c) { return 'Showing ' + n + ' of ' + c + ' maps, the ones with most contrast'; },
      skip: 'skip',
      legend: 'Each small square is one map the network made. Grey shows how strongly that map responds at each pixel, each map scaled on its own. A pale flat square is a map that is the same everywhere on this patch. Steps 1 to 3 shrink the picture and add maps; steps 4 and 5 grow it back. Dark lines copy the early maps straight across to the later ones (skip connections).',
      cap: function (p) {
        return 'The network has ' + p.params + ' parameters. The author trained it on ' + p.tiles + ' tiles. It learned to copy the water rule\'s own maps from colour alone, on ground north of here. On ground it never saw, it scored an IoU of ' + p.a + ', and a simple colour rule with 4 parameters scored ' + p.b + '. That difference is within noise. The frame opens on a shoreline, the hardest place, so its agreement there is lower. Absheron is not offered here because the network trained on ground that includes it. In the browser it gives the same outputs as the original PyTorch model, to within 0.0000032 on a test patch. No area or shoreline on this page comes from it.';
      }
    },
    az: {
      region: 'Bölgə',
      regions: { kura: 'Kür deltası', gizil: 'Qızılağac körfəzi' },
      hint: 'Çərçivəni sürüşdürmək üçün klikləyin, toxunun və ya ox düymələrini basın (böyük addım üçün Shift).',
      photoLabel: function (p) { return '2026-cı il peyk şəkli: ' + p.r + '. Çərçivə: x ' + p.x + ', y ' + p.y + '. Ox düymələri onu sürüşdürür.'; },
      loading: 'Şəbəkə və şəkil yüklənir…',
      running: 'İşləyir…',
      done: 'Hazırdır.',
      failed: 'Şəbəkə burada işləmədi: ',
      answer: 'Şəbəkənin cavabı',
      project: 'Layihənin su xəritəsi (infraqırmızı sınaqdan)',
      iou: 'İkisinin üst-üstə düşməsi (IoU)',
      time: 'Bu brauzerdə işləmə vaxtı',
      none: 'heç birində su yoxdur',
      ms: ' ms',
      kWater: 'İkisində də su', kLand: 'İkisində də quru', kDiff: 'İkisi üst-üstə düşmür',
      inName: 'Giriş fraqmenti', outName: 'Su ehtimalı',
      step: function (n) { return 'Addım ' + n; },
      shown: function (n, c) { return 'Göstərilən xəritə: ' + n + ' / ' + c + ', ən çox kontrastlı olanlar'; },
      skip: 'ötürmə',
      legend: 'Hər kiçik kvadrat şəbəkənin çıxardığı bir xəritədir. Boz rəng xəritənin hər pikseldə nə qədər güclü cavab verdiyini göstərir, hər xəritənin miqyası ayrıca götürülür. Solğun düz kvadrat bu fraqmentdə hər yerdə eyni olan xəritədir. 1–3-cü addımlar şəkli kiçildir və xəritələrin sayını artırır, 4 və 5-ci addımlar onu yenidən böyüdür. Tünd xətlər ilk xəritələri ara addımları keçərək birbaşa sonrakılara köçürür (ötürmə əlaqələri).',
      cap: function (p) {
        return 'Neyron şəbəkədə ' + p.params + ' parametr var. Müəllif onu ' + p.tiles + ' parça üzərində öyrədib. O, su qaydasının öz xəritələrini yalnız rəngə baxaraq təkrar etməyi buradan şimaldakı ərazidə öyrənib. Heç görmədiyi ərazidə IoU ' + p.a + ' oldu, 4 parametrli sadə rəng qaydasında isə ' + p.b + '. Bu fərqi təsadüfdən ayırmaq olmur. Çərçivə ən çətin yerdə, sahil xəttində açılır, ona görə orada üst-üstə düşmə daha azdır. Abşeron burada təklif olunmur, çünki şəbəkə onu da əhatə edən ərazidə öyrədilib. Brauzerdə şəbəkə orijinal PyTorch modeli ilə eyni nəticələri verir: sınaq fraqmentində fərq 0,0000032-dən çox deyil. Səhifədəki heç bir sahə və ya sahil xətti ondan götürülməyib.';
      }
    }
  };

  var ORDER = ['in', 'd1', 'd2', 'd3', 'u2', 'u1', 'out'];
  var INFO = {
    in: { c: 3, s: T },
    d1: { c: 16, s: 128, step: 1 }, d2: { c: 32, s: 64, step: 2 }, d3: { c: 64, s: 32, step: 3 },
    u2: { c: 32, s: 64, step: 4 }, u1: { c: 16, s: 128, step: 5 },
    out: { c: 1, s: T }
  };

  var styled = false;
  function addStyle() {
    if (styled || document.getElementById('lab-net-style')) { styled = true; return; }
    var st = document.createElement('style');
    st.id = 'lab-net-style';
    st.textContent = CSS;
    document.head.appendChild(st);
    styled = true;
  }

  function el(tag, cls, parent, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  function svg(tag, attrs, parent) {
    var e = document.createElementNS(SVGNS, tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  /* colour tables: 0..255 -> r, g, b */
  function ramp(a, b) {
    var t = new Uint8Array(768), i, k;
    for (i = 0; i < 256; i++) for (k = 0; k < 3; k++) t[i * 3 + k] = a[k] + (b[k] - a[k]) * i / 255 + 0.5;
    return t;
  }
  var GREY = ramp([246, 245, 241], [43, 43, 43]);
  var BLUE = ramp([246, 245, 241], [59, 111, 182]);
  var FLAT = [235, 234, 230];

  function tileFrom(w, h, fill) {
    var c = document.createElement('canvas'), x, im;
    c.width = w; c.height = h;
    x = c.getContext('2d');
    im = x.createImageData(w, h);
    fill(im.data);
    x.putImageData(im, 0, 0);
    return c;
  }
  function mapTile(a, ch) {
    var w = a.w, h = a.h, hw = w * h, off = ch * hw;
    return tileFrom(w, h, function (d) {
      var i, v, f = a.flat[ch];
      for (i = 0; i < hw; i++) {
        if (f) { d[i * 4] = FLAT[0]; d[i * 4 + 1] = FLAT[1]; d[i * 4 + 2] = FLAT[2]; }
        else { v = a.u8[off + i] * 3; d[i * 4] = GREY[v]; d[i * 4 + 1] = GREY[v + 1]; d[i * 4 + 2] = GREY[v + 2]; }
        d[i * 4 + 3] = 255;
      }
    });
  }

  function iouOf(a, b) {
    var i, both = 0, any = 0;
    for (i = 0; i < a.length; i++) { if (a[i] && b[i]) both++; if (a[i] || b[i]) any++; }
    return { iou: any ? both / any : null, any: any };
  }

  window.LAB_NET = function (host, lang) {
    addStyle();
    lang = lang === 'az' ? 'az' : 'en';
    var S = function () { return STR[lang]; };
    function nf(v, d) {
      var s = v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
      return lang === 'az' ? s.replace(/[.,]/g, function (c) { return c === '.' ? ',' : '.'; }) : s;
    }
    var dpr = Math.min(2, window.devicePixelRatio || 1);
    var calm = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    /* state */
    var meta = null, worker = null, ready = false, failed = null;
    var region = 'kura', photos = {}, waters = {}, frame = { x: 0, y: 0 }, ranAt = null;
    var runSeq = 0, busy = false, queued = false, R = null, wave = null, mode = '', lastW = 0, laidOut = false;

    /* ---- DOM ---- */
    host.textContent = '';
    var root = el('div', 'lab-net', host);
    root.setAttribute('data-lab-net', 'loading');
    var top = el('div', 'lab-net-top', root);
    var left = el('div', '', top), right = el('div', '', top);

    var seg = el('div', 'lab-net-seg', left);
    seg.setAttribute('role', 'group');
    var segBtn = {};
    REGIONS.forEach(function (r) {
      var b = el('button', '', seg);
      b.type = 'button';
      b.addEventListener('click', function () { setRegion(r); });
      segBtn[r] = b;
    });
    var photoBox = el('div', 'lab-net-photo', left);
    photoBox.tabIndex = 0;
    photoBox.setAttribute('role', 'group');
    var photoCv = el('canvas', '', photoBox);
    var frameEl = el('div', 'lab-net-frame', photoBox);
    var hint = el('p', 'lab-net-hint', left);

    var pair = el('div', 'lab-net-pair', right);
    var figA = el('figure', 'lab-net-fig', pair), figB = el('figure', 'lab-net-fig', pair);
    var ansCv = el('canvas', '', figA), projCv = el('canvas', '', figB);
    ansCv.width = ansCv.height = projCv.width = projCv.height = T;
    var ansCap = el('figcaption', '', figA), projCap = el('figcaption', '', figB);
    var stats = el('div', 'lab-net-stats', right);
    var st1 = el('div', '', stats), st2 = el('div', '', stats);
    var numIou = el('div', 'lab-net-num', st1), labIou = el('div', 'lab-net-numlab', st1);
    var numMs = el('div', 'lab-net-num', st2), labMs = el('div', 'lab-net-numlab', st2);
    var key = el('ul', 'lab-net-key', right);
    var keyEl = [WATER, 'var(--land)', VIOLET].map(function (c) {
      var li = el('li', '', key), sw = el('span', 'lab-net-sw', li);
      sw.style.background = c;
      return el('span', '', li);
    });
    var status = el('p', 'lab-net-status', right);
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');

    var u = el('div', 'lab-net-u', root);
    var wires = svg('svg', { 'class': 'lab-net-wires', 'aria-hidden': 'true' }, u);
    var uid = 'lab-net-' + Math.floor(Math.random() * 1e6);
    var defs = svg('defs', {}, wires);
    ['a', 'k'].forEach(function (m) {
      var mk = svg('marker', { id: uid + m, viewBox: '0 0 10 10', refX: '9', refY: '5', markerWidth: '7', markerHeight: '7', orient: 'auto' }, defs);
      svg('path', { d: 'M0 1 L9 5 L0 9 z', 'class': 'lab-net-h' + m }, mk);
    });
    var wireG = svg('g', {}, wires);
    var blocks = {};
    ORDER.forEach(function (id) {
      var b = { id: id, info: INFO[id], el: el('div', 'lab-net-blk', u) };
      b.el.setAttribute('data-id', id);
      b.head = el('div', 'lab-net-head', b.el);
      b.name = el('span', 'lab-net-name', b.head);
      b.shape = el('span', 'lab-net-shape', b.head);
      b.shown = el('span', 'lab-net-shown', b.head);
      b.holder = el('div', 'lab-net-cvh', b.el);
      b.cv = el('canvas', '', b.holder);
      b.cv.setAttribute('aria-hidden', 'true');
      b.cx = b.cv.getContext('2d');
      b.cols = b.rows = b.tile = 0;
      b.idx = [];
      blocks[id] = b;
      var sh = id === 'in' ? '3 × 128 × 128' : id === 'out' ? '1 × 128 × 128' : b.info.c + ' × ' + b.info.s + ' × ' + b.info.s;
      b.shape.textContent = sh;
    });
    var legend = el('p', 'lab-net-legend', root);
    var cap = el('p', 'lab-net-cap', root);

    /* ---- texts ---- */
    function texts() {
      var s = S();
      root.lang = lang === 'az' ? 'az' : 'en';
      seg.setAttribute('aria-label', s.region);
      REGIONS.forEach(function (r) {
        segBtn[r].textContent = s.regions[r];
        segBtn[r].setAttribute('aria-pressed', r === region ? 'true' : 'false');
      });
      photoBox.setAttribute('aria-label', s.photoLabel({ r: s.regions[region], x: frame.x, y: frame.y }));
      hint.textContent = s.hint;
      ansCap.textContent = s.answer;
      projCap.textContent = s.project;
      labIou.textContent = s.iou;
      labMs.textContent = s.time;
      keyEl[0].textContent = s.kWater; keyEl[1].textContent = s.kLand; keyEl[2].textContent = s.kDiff;
      ORDER.forEach(function (id) {
        var b = blocks[id];
        b.name.textContent = id === 'in' ? s.inName : id === 'out' ? s.outName : s.step(b.info.step);
      });
      legend.textContent = s.legend;
      cap.textContent = meta ? s.cap({ params: nf(meta.params, 0), tiles: nf(3330, 0), a: nf(0.81, 2), b: nf(0.82, 2) }) : '';
      numbers();
      shownTexts();
      if (failed) status.textContent = s.failed + failed;
      else if (busy) status.textContent = s.running;
      else if (R) status.textContent = s.done;
      else status.textContent = s.loading;
      skipLabels();
    }
    function numbers() {
      var s = S();
      numIou.textContent = R ? (R.iou === null ? '–' : nf(R.iou, 2)) : '–';
      labIou.textContent = s.iou + (R && R.iou === null ? ' (' + s.none + ')' : '');
      numMs.textContent = R ? nf(Math.round(R.ms), 0) + s.ms : '–';
    }
    function shownTexts() {
      var s = S();
      ORDER.forEach(function (id) {
        var b = blocks[id], n = b.idx.length;
        b.shown.hidden = !(b.info.step && mode === 'stack' && n < b.info.c);
        b.shown.textContent = b.shown.hidden ? '' : s.shown(n, b.info.c);
      });
    }

    /* ---- photo and the project's own water map ---- */
    function loadPhoto(r) {
      if (photos[r]) return photos[r];
      photos[r] = new Promise(function (ok, bad) {
        var img = new Image();
        img.onload = function () {
          var c = document.createElement('canvas');
          c.width = img.naturalWidth; c.height = img.naturalHeight;
          var cx = c.getContext('2d', { willReadFrequently: true });
          cx.drawImage(img, 0, 0);
          ok({ c: c, cx: cx, w: c.width, h: c.height });
        };
        img.onerror = function () { bad(new Error('photo')); };
        img.src = SITE + 'photos/' + r + '/' + meta.year + '.jpg';
      });
      photos[r].catch(function () { delete photos[r]; });   // a failed download may be tried again
      return photos[r];
    }
    function loadWater(r) {
      if (waters[r]) return waters[r];
      waters[r] = fetch(SITE + 'history.json').then(function (x) { return x.json(); }).then(function (h) {
        var k = h.years.indexOf(meta.year);
        if (k < 0) throw new Error('year');
        return new Promise(function (ok, bad) {
          var img = new Image();
          img.onload = function () {
            // history.py packs year k of a part into colour k div 8, bit k mod 8
            var c = document.createElement('canvas'), w = img.naturalWidth, h2 = img.naturalHeight, kk = k % 24;
            c.width = w; c.height = h2;
            var cx = c.getContext('2d', { willReadFrequently: true });
            cx.drawImage(img, 0, 0);
            var px = cx.getImageData(0, 0, w, h2).data, d = new Uint8Array(w * h2), i, ch = kk >> 3, bit = kk & 7;
            for (i = 0; i < d.length; i++) d[i] = (px[i * 4 + ch] >> bit) & 1;
            ok({ d: d, w: w, h: h2 });
          };
          img.onerror = function () { bad(new Error('water map')); };
          img.src = SITE + 'history/' + r + '_' + (k < 24 ? 'a' : 'b') + '.png';
        });
      });
      waters[r].catch(function () { delete waters[r]; });
      return waters[r];
    }
    var photoData = null;
    function showPhoto(p) {
      photoData = p;
      photoCv.width = p.w; photoCv.height = p.h;
      photoCv.getContext('2d').drawImage(p.c, 0, 0);
      moveFrame(frame.x, frame.y);
    }
    function clampFrame(x, y) {
      var w = photoData ? photoData.w : 878, h = photoData ? photoData.h : 573;
      return { x: Math.max(0, Math.min(w - T, Math.round(x))), y: Math.max(0, Math.min(h - T, Math.round(y))) };
    }
    function moveFrame(x, y) {
      var c = clampFrame(x, y);
      frame = c;
      if (photoData) {
        frameEl.style.left = (c.x / photoData.w * 100) + '%';
        frameEl.style.top = (c.y / photoData.h * 100) + '%';
        frameEl.style.width = (T / photoData.w * 100) + '%';
        frameEl.style.height = (T / photoData.h * 100) + '%';
      }
      photoBox.setAttribute('aria-label', S().photoLabel({ r: S().regions[region], x: c.x, y: c.y }));
    }

    function setRegion(r) {
      if (r === region || !meta) return;
      region = r;
      REGIONS.forEach(function (k) { segBtn[k].setAttribute('aria-pressed', k === r ? 'true' : 'false'); });
      var f = meta.regions[r].frame;
      frame = { x: f[0], y: f[1] };
      photoData = null;
      status.textContent = S().loading;
      Promise.all([loadPhoto(r), loadWater(r)]).then(function (v) {
        if (region !== r) return;
        showPhoto(v[0]);
        run();
      }, fail);
    }

    /* ---- pointer and keyboard ---- */
    var dragging = false, lastRan = { x: -1, y: -1 };
    function toNatural(ev) {
      var rc = photoBox.getBoundingClientRect();
      return { x: (ev.clientX - rc.left) / rc.width * photoData.w - T / 2, y: (ev.clientY - rc.top) / rc.height * photoData.h - T / 2 };
    }
    photoBox.addEventListener('pointerdown', function (ev) {
      if (!photoData || (ev.pointerType === 'mouse' && ev.button !== 0)) return;
      dragging = true;
      try { photoBox.setPointerCapture(ev.pointerId); } catch (e) { /* not capturable */ }
      var p = toNatural(ev);
      moveFrame(p.x, p.y);
    });
    photoBox.addEventListener('pointermove', function (ev) {
      if (!dragging) return;
      var p = toNatural(ev);
      moveFrame(p.x, p.y);
    });
    photoBox.addEventListener('pointerup', function () {
      if (!dragging) return;
      dragging = false;
      run();
    });
    photoBox.addEventListener('pointercancel', function () {
      if (!dragging) return;
      dragging = false;
      moveFrame(lastRan.x, lastRan.y);   // the touch turned into a page scroll: put the frame back
    });
    var keyMoved = false;
    photoBox.addEventListener('keydown', function (ev) {
      var d = ev.shiftKey ? 32 : 8, dx = 0, dy = 0;
      if (ev.key === 'ArrowLeft') dx = -d; else if (ev.key === 'ArrowRight') dx = d;
      else if (ev.key === 'ArrowUp') dy = -d; else if (ev.key === 'ArrowDown') dy = d;
      else return;
      ev.preventDefault();
      if (!photoData) return;
      keyMoved = true;
      moveFrame(frame.x + dx, frame.y + dy);
    });
    photoBox.addEventListener('keyup', function (ev) {
      if (!keyMoved || ev.key.indexOf('Arrow') !== 0) return;
      keyMoved = false;
      run();
    });

    /* ---- the worker ---- */
    function startWorker() {
      try { worker = new Worker(BASE + 'net-worker.js'); } catch (e) { fail(e); return; }
      worker.onerror = function (e) { fail(new Error(e.message || 'worker')); };
      worker.onmessage = function (ev) {
        var m = ev.data;
        if (m.type === 'ready') { meta = m.meta; ready = true; boot2(); }
        else if (m.type === 'error') fail(new Error(m.message));
        else if (m.type === 'result') got(m);
      };
      worker.postMessage({ type: 'init', base: BASE });
    }
    function fail(e) {
      failed = (e && e.message) || String(e);
      root.setAttribute('data-lab-net', 'failed');
      busy = false;
      status.textContent = S().failed + failed;
      host.dataset.ready = '1';
    }
    function boot2() {
      var r = region, f = meta.regions[r].frame;
      frame = { x: f[0], y: f[1] };
      texts();
      Promise.all([loadPhoto(r), loadWater(r)]).then(function (v) {
        if (region !== r) return;   // the other region was chosen meanwhile
        showPhoto(v[0]);
        run();
      }, fail);
    }

    var job = null;
    function run() {
      if (!ready || !photoData) return;
      if (busy) { queued = true; return; }
      busy = true;
      failed = null;
      lastRan = { x: frame.x, y: frame.y };
      var img = photoData.cx.getImageData(frame.x, frame.y, T, T);
      job = { id: ++runSeq, region: region, x: frame.x, y: frame.y, rgba: img.data };
      stopWave();
      status.textContent = S().running;
      root.setAttribute('data-lab-net', 'running');
      R = null;
      numbers();
      clearOutputs();
      layoutBlocks();
      worker.postMessage({ type: 'run', id: job.id, rgba: img.data });
    }
    function got(m) {
      if (!job || m.id !== job.id) return;   // a late answer to an earlier frame
      var j = job, proj = new Uint8Array(T * T), net = new Uint8Array(T * T), prob = new Float32Array(T * T), i, w = waters[j.region];
      busy = false;
      w.then(function (wm) {
        for (i = 0; i < T * T; i++) {
          proj[i] = wm.d[(j.y + (i >> 7)) * wm.w + j.x + (i & 127)];
          net[i] = m.logits[i] > 0 ? 1 : 0;
          prob[i] = 1 / (1 + Math.exp(-m.logits[i]));
        }
        var q = iouOf(net, proj);
        if (queued) { queued = false; run(); return; }
        R = { ms: m.ms, iou: q.iou, rgba: j.rgba, acts: {}, net: net, proj: proj, prob: prob, tiles: {}, region: j.region };
        m.acts.forEach(function (a) { R.acts[a.id] = a; });
        root.setAttribute('data-lab-net', 'done');
        status.textContent = S().done;
        numbers();
        drawAnswer();
        layoutBlocks();
        startWave();
      });
    }

    /* ---- answer panels ---- */
    function drawAnswer() {
      var a = ansCv.getContext('2d'), p = projCv.getContext('2d'), ia = a.createImageData(T, T), ip = p.createImageData(T, T), i, o, c;
      var WC = [59, 111, 182], LC = [233, 230, 223], VC = [125, 60, 200];
      for (i = 0; i < T * T; i++) {
        o = i * 4;
        c = R.net[i] !== R.proj[i] ? VC : R.net[i] ? WC : LC;
        ia.data[o] = c[0]; ia.data[o + 1] = c[1]; ia.data[o + 2] = c[2]; ia.data[o + 3] = 255;
        c = R.proj[i] ? WC : LC;
        ip.data[o] = c[0]; ip.data[o + 1] = c[1]; ip.data[o + 2] = c[2]; ip.data[o + 3] = 255;
      }
      a.putImageData(ia, 0, 0);
      p.putImageData(ip, 0, 0);
    }
    function clearOutputs() {
      [ansCv, projCv].forEach(function (c) { c.getContext('2d').clearRect(0, 0, T, T); });
    }

    /* ---- the U ---- */
    function pickIdx(id) {
      var b = blocks[id], c = b.info.c, all = [], i;
      if (id === 'in' || id === 'out') return [0];
      for (i = 0; i < c; i++) all.push(i);
      if (mode !== 'stack') return all;
      if (!R) return all.slice(0, 8);
      var a = R.acts[id], hw = a.w * a.h, sc = [];
      for (i = 0; i < c; i++) {
        var s = 0, s2 = 0, j, v;
        if (!a.flat[i]) for (j = 0; j < hw; j += 3) { v = a.u8[i * hw + j]; s += v; s2 += v * v; }
        sc.push({ i: i, v: s2 / (hw / 3) - Math.pow(s / (hw / 3), 2) });
      }
      sc.sort(function (p, q) { return q.v - p.v; });
      return sc.slice(0, 8).map(function (p) { return p.i; }).sort(function (p, q) { return p - q; });
    }
    function tileCanvas(id, ch) {
      var t = R.tiles[id] || (R.tiles[id] = {});
      if (t[ch]) return t[ch];
      if (id === 'in') t[ch] = tileFrom(T, T, function (d) { d.set(R.rgba); });
      else if (id === 'out') t[ch] = tileFrom(T, T, function (d) {
        var i, v;
        for (i = 0; i < T * T; i++) { v = Math.round(R.prob[i] * 255) * 3; d[i * 4] = BLUE[v]; d[i * 4 + 1] = BLUE[v + 1]; d[i * 4 + 2] = BLUE[v + 2]; d[i * 4 + 3] = 255; }
      });
      else t[ch] = mapTile(R.acts[id], ch);
      return t[ch];
    }

    function setSize(b, cssW) {
      var tile = Math.max(8, Math.floor((cssW - GAP * (b.cols - 1)) / b.cols));
      b.tile = tile;
      var w = b.cols * tile + GAP * (b.cols - 1), h = b.rows * tile + GAP * (b.rows - 1);
      b.cv.style.width = w + 'px'; b.cv.style.height = h + 'px';
      b.cv.width = Math.round(w * dpr); b.cv.height = Math.round(h * dpr);
      b.cw = w; b.ch = h;
    }
    function layoutBlocks() {
      var wide = root.clientWidth >= WIDE_FROM;
      mode = wide ? 'wide' : 'stack';
      u.className = 'lab-net-u ' + (wide ? 'lab-net-u-wide' : 'lab-net-u-stack');
      ORDER.forEach(function (id) {
        var b = blocks[id];
        b.idx = pickIdx(id);
        if (id === 'in' || id === 'out') { b.cols = b.rows = 1; }
        else if (!wide) { b.cols = 4; b.rows = 2; }
        else if (id === 'd1' || id === 'u1') { b.cols = 4; b.rows = 4; }
        else if (id === 'd2' || id === 'u2') { b.cols = 8; b.rows = 4; }
        if (id !== 'd3' || !wide) b.holder.style.width = '';
      });
      ORDER.forEach(function (id) {
        var b = blocks[id];
        if (id === 'd3' && wide) return;
        var avail = b.holder.clientWidth;
        if (id === 'in' || id === 'out') avail = Math.min(avail, 190);
        setSize(b, avail);
      });
      if (wide) {
        // the bottom of the U spans the gap between the two columns above it
        var d3 = blocks.d3;
        var l = blocks.d2.cv.getBoundingClientRect(), r = blocks.u2.cv.getBoundingClientRect();
        var span = (r.left + r.width / 2) - (l.left + l.width / 2) - 36;
        span = Math.max(240, Math.min(span, 600));
        d3.holder.style.width = span + 'px';
        var big = span >= 16 * 26 + GAP * 15;
        d3.cols = big ? 16 : 8; d3.rows = big ? 4 : 8;
        setSize(d3, span);
        d3.holder.style.width = d3.cw + 'px';
      }
      shownTexts();
      paintAll();
      wireUp();
    }

    function paintTile(b, n) {
      var x = (n % b.cols) * (b.tile + GAP) * dpr, y = Math.floor(n / b.cols) * (b.tile + GAP) * dpr, sz = b.tile * dpr;
      var t = tileCanvas(b.id, b.idx[n]);
      b.cx.imageSmoothingEnabled = t.width > sz;   // shrinking: smooth; enlarging: keep the pixels
      b.cx.imageSmoothingQuality = 'high';
      b.cx.drawImage(t, x, y, sz, sz);
    }
    function paintPale(b) {
      var n, sz = b.tile * dpr;
      b.cx.clearRect(0, 0, b.cv.width, b.cv.height);
      b.cx.fillStyle = PALE;
      for (n = 0; n < b.idx.length; n++) b.cx.fillRect((n % b.cols) * (b.tile + GAP) * dpr, Math.floor(n / b.cols) * (b.tile + GAP) * dpr, sz, sz);
    }
    function paintAll() {
      ORDER.forEach(function (id) {
        var b = blocks[id], n;
        paintPale(b);
        if (R) for (n = 0; n < b.idx.length; n++) paintTile(b, n);
      });
    }

    function startWave() {
      if (calm) { wave = null; paintAll(); return; }
      var t0 = performance.now(), w = { shown: ORDER.map(function () { return 0; }), raf: 0 };
      wave = w;
      ORDER.forEach(function (id) { paintPale(blocks[id]); });
      function frameStep(now) {
        if (wave !== w) return;
        var t = now - t0, done = true;
        ORDER.forEach(function (id, bi) {
          var b = blocks[id], total = b.idx.length, want, n;
          want = t >= (bi + 1) * WAVE_STEP ? total : t <= bi * WAVE_STEP ? 0 : Math.ceil(total * (t - bi * WAVE_STEP) / WAVE_STEP);
          if (want < total) done = false;
          for (n = w.shown[bi]; n < want; n++) paintTile(b, n);
          w.shown[bi] = want;
        });
        if (done) { wave = null; return; }
        w.raf = requestAnimationFrame(frameStep);
      }
      w.raf = requestAnimationFrame(frameStep);
    }
    function stopWave() {
      if (wave) { cancelAnimationFrame(wave.raf); wave = null; }
    }

    /* wires: grey arrows for the order of work, ink lines for the skip connections */
    function rectOf(node) {
      var a = node.getBoundingClientRect(), o = u.getBoundingClientRect();
      return { l: a.left - o.left, r: a.right - o.left, t: a.top - o.top, b: a.bottom - o.top, cx: (a.left + a.right) / 2 - o.left, cy: (a.top + a.bottom) / 2 - o.top };
    }
    var skipLabelEls = [];
    function line(d, ink) {
      svg('path', {
        d: d, fill: 'none', 'class': ink ? 'lab-net-wk' : 'lab-net-wa', 'stroke-width': '1.5',
        'marker-end': ink ? 'url(#' + uid + 'k)' : 'url(#' + uid + 'a)'
      }, wireG);
    }
    function wireUp() {
      var ur = u.getBoundingClientRect(), id;
      wires.setAttribute('width', ur.width); wires.setAttribute('height', ur.height);
      while (wireG.firstChild) wireG.removeChild(wireG.firstChild);
      skipLabelEls = [];
      var c = {}, k = {};
      ORDER.forEach(function (i) { c[i] = rectOf(blocks[i].cv); k[i] = rectOf(blocks[i].el); });
      var wide = mode === 'wide';
      if (wide) {
        line('M' + (c.in.r + 3) + ' ' + c.in.cy + ' H' + (c.d1.l - 3));
        line('M' + c.d1.cx + ' ' + (c.d1.b + 3) + ' V' + (k.d2.t - 3));
        line('M' + c.d2.cx + ' ' + (c.d2.b + 3) + ' V' + c.d3.cy + ' H' + (c.d3.l - 3));
        line('M' + (c.d3.r + 3) + ' ' + c.d3.cy + ' H' + c.u2.cx + ' V' + (c.u2.b + 3));
        line('M' + c.u2.cx + ' ' + (c.u2.t - 3) + ' V' + (c.u1.b + 3));
        line('M' + (c.u1.r + 3) + ' ' + c.u1.cy + ' H' + (c.out.l - 3));
        [['d1', 'u1'], ['d2', 'u2']].forEach(function (p) {
          var a = c[p[0]], b = c[p[1]], y = a.cy;
          line('M' + (a.r + 3) + ' ' + y + ' H' + (b.l - 3), true);
          var tx = svg('text', { x: (a.r + b.l) / 2, y: y - 7, 'text-anchor': 'middle' }, wireG);
          skipLabelEls.push(tx);
        });
      } else {
        for (id = 0; id < ORDER.length - 1; id++) {
          var a = c[ORDER[id]], b = k[ORDER[id + 1]];
          line('M' + a.cx + ' ' + (a.b + 3) + ' V' + (b.t - 3));
        }
        [['d1', 'u1', 3], ['d2', 'u2', 10]].forEach(function (p) {
          var a = c[p[0]], b = c[p[1]];
          line('M' + (a.l - 3) + ' ' + a.cy + ' H' + p[2] + ' V' + b.cy + ' H' + (b.l - 3), true);
        });
      }
      skipLabels();
    }
    function skipLabels() {
      skipLabelEls.forEach(function (t) { t.textContent = S().skip; });
    }

    /* ---- resize ---- */
    function onResize() {
      var w = root.clientWidth;
      if (w === lastW || !laidOut) return;
      lastW = w;
      stopWave();
      layoutBlocks();
    }
    if (window.ResizeObserver) new ResizeObserver(function () { window.requestAnimationFrame(onResize); }).observe(root);
    else window.addEventListener('resize', onResize);

    /* ---- go ---- */
    texts();
    mode = root.clientWidth >= WIDE_FROM ? 'wide' : 'stack';
    layoutBlocks();
    laidOut = true;
    lastW = root.clientWidth;
    fetch(BASE + 'net.json').then(function (r) { return r.json(); }).then(function (m) {
      meta = m;
      texts();
      startWorker();
      host.dataset.ready = '1';   // final layout: the page holds a jump target until the exhibits above it say so
    }).catch(fail);

    return {
      setLang: function (l) {
        lang = l === 'az' ? 'az' : 'en';
        texts();
      }
    };
  };
})();
