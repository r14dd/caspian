/* The whole sea: seabed exposed from 1995 to 2026, one picture and its numbers.
   window.LAB_WHOLE(host, lang) builds the exhibit inside host and returns { setLang }.
   Nothing is fetched until it is called: whole.json and whole.png, both made by lab_whole.py.
   The picture has no text in it; the basin names, lines and the coast window are drawn here. */
(function () {
  'use strict';
  var BASE = (document.currentScript && document.currentScript.src || '').replace(/[^\/]*$/, '');
  var PLATE_INK = '#2b2b2b';   // ink for marks drawn on the map plate: its paper is light in both modes
  var SEABED = '#c8553d', WATER = '#3b6fb6', LAND = '#e9e6df', OTHER = '#9bb4d6', GREY = '#b4b2ac';
  var NS = 'http://www.w3.org/2000/svg';

  var T = {
    en: {
      loading: 'Loading the map…',
      error: 'This part could not be loaded.',
      big: function (p) { return 'About ' + p.v + ' km²'; },
      pm: function (p) { return 'give or take ' + p.h + ' km²'; },
      parts: ['North', 'Middle', 'South'],
      val: function (p) { return 'about ' + p.v + ' ± ' + p.h + ' km²'; },
      none: 'no number: too noisy for one',
      diff: function (p) { return 'This is not the coast figure at the top of the page. That one, about ' + p.c + ' km² (give or take ' + p.e + '), counts only the strip of coast inside the outlined box. The whole sea is a far larger area, so the two numbers cannot be compared.'; },
      keys: ['Seabed exposed', 'Water in both years', 'Not seen in one of the years', 'Kara-Bogaz-Gol, left out', 'Land'],
      keyBox: 'Window of the coast figure at the top of the page',
      keyLine: 'Line between the parts',
      chip: 'coast figure',
      notes: [
        'About 18% of the ground exposed by 2021 is reed beds, not bare seabed. The figure counts it as land.',
        '2026 shows less water than its sea level predicts, so the figure may be a little high, within the range.',
        'One block where the north meets the middle had no clear image in 1995 and is left out.',
        'The range is how far each year\u2019s water area strays from what the sea level predicts, plus one 60 m pixel of shoreline offset along the whole edge.',
        'The 1995 scenes were processed twice, on two different computers, and all 224 results were identical.'
      ],
      alt: 'Map of the Caspian Sea in three parts, north, middle and south. Red is seabed exposed from 1995 to 2026: wide flats in the shallow north, thin strips in the middle and south. Blue is water in both years.'
    },
    az: {
      loading: 'Xəritə yüklənir…',
      error: 'Bu hissə yüklənmədi.',
      big: function (p) { return 'Təxminən ' + p.v + ' km²'; },
      pm: function (p) { return 'xəta aralığı ± ' + p.h + ' km²'; },
      parts: ['Şimal', 'Orta', 'Cənub'],
      val: function (p) { return 'təxminən ' + p.v + ' ± ' + p.h + ' km²'; },
      none: 'rəqəm yoxdur: bir rəqəm üçün çox dəyişkəndir',
      diff: function (p) { return 'Bu, səhifənin yuxarısındakı sahil rəqəmi deyil. O rəqəm, təxminən ' + p.c + ' km² (xəta aralığı ± ' + p.e + '), yalnız çərçivənin içindəki sahil zolağını əhatə edir. Bütün dəniz qat-qat böyük sahədir, ona görə bu iki rəqəmi müqayisə etmək olmaz.'; },
      keys: ['Üzə çıxan dəniz dibi', 'Hər iki ildə su', 'İllərdən birində görünməyən sahə', 'Qaraboğazgöl, kənarda saxlanılıb', 'Quru'],
      keyBox: 'Səhifənin yuxarısındakı sahil rəqəminin pəncərəsi',
      keyLine: 'Hissələri ayıran xətt',
      chip: 'sahil rəqəmi',
      notes: [
        '2021-ci ilədək üzə çıxan ərazinin təxminən 18%-i çılpaq dəniz dibi deyil, qamışlıqdır. Rəqəm onu quru sayır.',
        '2026-cı il dəniz səviyyəsinin göstərdiyindən az su göstərir, ona görə rəqəm bir qədər yüksək ola bilər, amma aralığın daxilindədir.',
        'Şimal ilə orta hissənin birləşdiyi yerdə bir blokda 1995-ci il üçün aydın təsvir yox idi və o kənarda saxlanılıb.',
        'Aralıq hər ilin su sahəsinin dəniz səviyyəsinin göstərdiyindən nə qədər kənara çıxdığından və bütün sahil xətti boyu bir 60 m-lik pikselin yerdəyişməsindən hesablanıb.',
        '1995-ci il təsvirləri iki fərqli kompüterdə iki dəfə işlənib və 224 nəticənin hamısı eyni çıxdı.'
      ],
      alt: 'Xəzər dənizinin şimal, orta və cənub hissələrə bölünmüş xəritəsi. Qırmızı 1995–2026-cı illərdə üzə çıxan dəniz dibidir: dayaz şimalda geniş düzənliklər, orta və cənub hissədə nazik zolaqlar. Mavi hər iki ildə sudur.'
    }
  };

  var CSS = [
    '.lab-whole{display:grid;grid-template-columns:minmax(0,440px) minmax(0,1fr);gap:24px 40px;align-items:start;color:var(--ink);font:16px/1.5 var(--font)}',
    '.lab-whole *{box-sizing:border-box}',
    '.lab-whole-msg{margin:0;color:var(--mute);font-size:16px}',
    '.lab-whole-map{position:relative;width:100%;background:' + LAND + ';border:1px solid var(--border);border-radius:var(--radius-md)}',
    '.lab-whole-img{display:block;width:100%;height:auto;border-radius:calc(var(--radius-md) - 1px)}',
    '.lab-whole-svg{position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;overflow:hidden}',
    '.lab-whole-chip{position:absolute;padding:0 5px;background:rgba(252,252,251,.9);color:' + PLATE_INK + ';border-radius:var(--radius-sm);font-size:13px;line-height:20px;white-space:nowrap}',
    '.lab-whole-chip.up{transform:translateY(-100%)}',
    '.lab-whole-side{min-width:0}',
    '.lab-whole-big{margin:0;color:' + SEABED + ';font-size:32px;line-height:1.15;font-weight:650;letter-spacing:-0.015em}',
    '.lab-whole-pm{margin:2px 0 0;color:var(--mute);font-size:16px}',
    '.lab-whole-rows{margin:16px 0 0;padding:0;list-style:none;max-width:30em}',
    '.lab-whole-rows li{display:flex;flex-wrap:wrap;justify-content:space-between;gap:0 16px;padding:6px 0;border-top:1px solid var(--rule);font-size:16px}',
    '.lab-whole-rows li:last-child{border-bottom:1px solid var(--rule)}',
    '.lab-whole-rows b{font-weight:600}',
    '.lab-whole-rows .mute{color:var(--mute)}',
    '.lab-whole-diff{max-width:34em;margin:16px 0 0;padding-left:12px;border-left:3px solid var(--ink);font-size:16px}',
    '.lab-whole-legend{display:flex;flex-direction:column;gap:6px;margin:20px 0 0;padding:0;list-style:none;font-size:14px;color:var(--mute)}',
    '.lab-whole-legend li{display:flex;align-items:center;gap:8px}',
    '.lab-whole-sw{flex:none;width:18px;height:18px;border:1px solid var(--axis);border-radius:var(--radius-sm)}',
    '.lab-whole-notes{max-width:34em;margin:20px 0 0;padding:0 0 0 18px}',
    '.lab-whole-notes li{margin:0 0 8px;font-size:16px}',
    '@media (max-width:900px){.lab-whole{grid-template-columns:minmax(0,1fr)}.lab-whole-map{max-width:440px}}'
  ].join('\n');

  function el(tag, cls, parent) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (parent) parent.appendChild(e);
    return e;
  }
  function svg(tag, attrs, parent) {
    var e = document.createElementNS(NS, tag);
    Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (parent) parent.appendChild(e);
    return e;
  }

  window.LAB_WHOLE = function (host, lang) {
    lang = lang === 'az' ? 'az' : 'en';
    var data = null, ui = {};

    if (!document.getElementById('lab-whole-style')) {
      var st = document.createElement('style');
      st.id = 'lab-whole-style';
      st.textContent = CSS;
      document.head.appendChild(st);
    }
    host.textContent = '';
    var root = el('div', 'lab-whole', host);
    var msg = el('p', 'lab-whole-msg', root);
    msg.textContent = T[lang].loading;

    function grp(n) {
      var s = String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '\u0001');
      return s.replace(/\u0001/g, lang === 'az' ? '.' : ',');
    }

    fetch(BASE + 'whole.json').then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (d) {
      data = d;
      build();
      texts();
      host.dataset.ready = '1';   // final layout: the page holds a jump target until the exhibits above it say so
    }).catch(function () {
      root.textContent = '';
      el('p', 'lab-whole-msg', root).textContent = T[lang].error;
      host.dataset.ready = '1';
    });

    function build() {
      var W = data.width, H = data.height;
      root.textContent = '';
      var map = el('div', 'lab-whole-map', root);
      ui.img = el('img', 'lab-whole-img', map);
      ui.img.src = BASE + 'whole.png';
      ui.img.width = W; ui.img.height = H;
      var s = svg('svg', { 'class': 'lab-whole-svg', viewBox: '0 0 ' + W + ' ' + H, preserveAspectRatio: 'none', 'aria-hidden': 'true' }, map);
      var avg = {};
      Object.keys(data.lines).forEach(function (k) {
        var pts = data.lines[k];
        svg('polyline', { points: pts.map(function (p) { return p.join(','); }).join(' '), fill: 'none', stroke: PLATE_INK, 'stroke-width': 1.5,
          'stroke-dasharray': '5 4', 'vector-effect': 'non-scaling-stroke' }, s);
        avg[k] = pts.reduce(function (a, p) { return a + p[1]; }, 0) / pts.length;
      });
      svg('polygon', { points: data.coast_box.map(function (p) { return p.join(','); }).join(' '), fill: 'none', stroke: PLATE_INK, 'stroke-width': 2,
        'vector-effect': 'non-scaling-stroke' }, s);
      var mid = [avg.north_middle / 2, (avg.north_middle + avg.middle_south) / 2, (avg.middle_south + H) / 2];
      ui.chips = mid.map(function (y) {
        var c = el('span', 'lab-whole-chip', map);
        c.style.left = '2%'; c.style.top = (y / H * 100) + '%'; c.style.transform = 'translateY(-50%)';
        return c;
      });
      var top = Math.min.apply(null, data.coast_box.map(function (p) { return p[1]; })), left = Math.min.apply(null, data.coast_box.map(function (p) { return p[0]; }));
      ui.box = el('span', 'lab-whole-chip up', map);
      ui.box.style.left = (left / W * 100) + '%'; ui.box.style.top = (top / H * 100) + '%';

      var side = el('div', 'lab-whole-side', root);
      ui.big = el('p', 'lab-whole-big', side);
      ui.pm = el('p', 'lab-whole-pm', side);
      ui.rows = el('ul', 'lab-whole-rows', side);
      ui.diff = el('p', 'lab-whole-diff', side);
      var lg = el('ul', 'lab-whole-legend', side);
      ui.keys = [];
      [SEABED, WATER, 'hatch', OTHER, LAND, 'box', 'line'].forEach(function (c) {
        var li = el('li', '', lg), sw;
        if (c === 'hatch' || c === 'box' || c === 'line') {
          sw = svg('svg', { 'class': 'lab-whole-sw', viewBox: '0 0 18 18', 'aria-hidden': 'true' }, li);
          if (c === 'hatch') {
            svg('rect', { width: 18, height: 18, fill: '#f4f2ec' }, sw);
            [[-4, 6], [0, 10], [4, 14], [8, 18], [12, 22]].forEach(function (a) { svg('line', { x1: a[0], y1: a[1], x2: a[1], y2: a[0], stroke: GREY, 'stroke-width': 1.6 }, sw); });
          } else if (c === 'box') {
            svg('rect', { width: 18, height: 18, fill: LAND }, sw);   // a scrap of the plate, so the mark reads as it does on the map
            svg('rect', { x: 2, y: 2, width: 14, height: 14, fill: 'none', stroke: PLATE_INK, 'stroke-width': 2 }, sw);
          } else {
            svg('rect', { width: 18, height: 18, fill: LAND }, sw);
            svg('line', { x1: 0, y1: 9, x2: 18, y2: 9, stroke: PLATE_INK, 'stroke-width': 1.5, 'stroke-dasharray': '5 4' }, sw);
          }
          sw.style.border = '0';
        } else {
          sw = el('span', 'lab-whole-sw', li);
          sw.style.background = c;
        }
        ui.keys.push(el('span', '', li));
      });
      ui.notes = el('ul', 'lab-whole-notes', side);
    }

    function texts() {
      var L = T[lang], k = data.km2;
      ui.img.alt = L.alt;
      ui.big.textContent = L.big({ v: grp(k.whole.value) });
      ui.pm.textContent = L.pm({ h: grp(k.whole.half) });
      ui.chips.forEach(function (c, i) { c.textContent = L.parts[i]; });
      ui.box.textContent = L.chip;
      ui.rows.textContent = '';
      ['north', 'middle', 'south'].forEach(function (p, i) {
        var li = el('li', '', ui.rows);
        el('b', '', li).textContent = L.parts[i];
        var v = el('span', k[p] ? '' : 'mute', li);
        v.textContent = k[p] ? L.val({ v: grp(k[p].value), h: grp(k[p].half) }) : L.none;
      });
      ui.diff.textContent = L.diff({ c: data.coast_km2.value, e: data.coast_km2.half });
      var names = L.keys.concat([L.keyBox, L.keyLine]);
      ui.keys.forEach(function (e, i) { e.textContent = names[i]; });
      ui.notes.textContent = '';
      L.notes.forEach(function (n) { el('li', '', ui.notes).textContent = n; });
    }

    return {
      setLang: function (l) {
        lang = l === 'az' ? 'az' : 'en';
        if (!data) { msg.textContent = T[lang].loading; return; }
        texts();
      }
    };
  };
})();
