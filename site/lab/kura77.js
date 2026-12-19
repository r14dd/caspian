/* The Kura delta in 1977 and 2024 at the same water level: a before and after slider, the new ground shaded.
   window.LAB_KURA77(host, lang) builds the exhibit inside host and returns { setLang }.
   Nothing is fetched until it is called: kura77.json and three pictures, all made by lab_kura77.py.
   A native range input does the sliding; the 1977 picture is clipped to the left of the line. */
(function () {
  'use strict';
  var BASE = (document.currentScript && document.currentScript.src || '').replace(/[^\/]*$/, '');
  var PAPER = '#fcfcfb', PLATE_INK = '#2b2b2b';   // knob, thumb and year chips sit on the pictures, whose paper is light in both modes
  var SEABED = '#c8553d', SHORE = '#f0be00';

  var T = {
    en: {
      loading: 'Loading the pictures…',
      error: 'This part could not be loaded.',
      big: function (p) { return 'About ' + p.v + ' km²'; },
      pm: function (p) { return 'give or take ' + p.h + ' km²'; },
      lead: 'was sea in 1977 and is not water in 2024. The water stood at about the same level 47 years apart, so what differs is the ground.',
      slider: 'Slide between 1977 and 2024',
      value: function (p) { return p.a + '% 1977, ' + p.b + '% 2024'; },
      toggle: 'Mark the new ground',
      keys: ['New ground (shaded)', '1977 shoreline'],
      notes: [
        'Both pictures are drawn the same way from the same two bands of light, green and near-infrared: Landsat 2 on 21 August 1977 and Landsat 8 on 27 August 2024. The shading and the line come from a vote of three images in each year; the pictures show one of them.',
        function (p) { return 'The level was matched on coast that has not moved: along ' + p.km + ' km of the Absheron shore the typical shift between 1977 and 2024 is under ' + p.m + ' m; single stretches vary by about ' + p.s + ' m.'; },
        'The 1977 images were checked for position first: each one used sits within 25 m of a 2024 image on inland ground. The method was tested on a shift planted on purpose, 120 m west and 180 m south, and read back 120 and 180.',
        'Part of the new ground may be reeds or mud in shallow water, not dry land.',
        'We cannot tell river sediment from engineering such as dredging and building.',
        'In places the 1977 shore lies outside today\u2019s. Part of that may be a measuring offset on the flat shore, so we give no figure for lost ground.',
        'Strips narrower than 140 m are not counted.'
      ],
      alt: ['Satellite picture of the Kura delta in 1977', 'Satellite picture of the Kura delta in 2024']
    },
    az: {
      loading: 'Şəkillər yüklənir…',
      error: 'Bu hissə yüklənmədi.',
      big: function (p) { return 'Təxminən ' + p.v + ' km²'; },
      pm: function (p) { return 'xəta aralığı ± ' + p.h + ' km²'; },
      lead: '1977-ci ildə dəniz olub, 2024-cü ildə isə su deyil. Su 47 il fərqlə təxminən eyni səviyyədə idi, ona görə fərq yerin özündədir.',
      slider: '1977 və 2024-cü il şəkilləri arasında sürüşdürücü',
      value: function (p) { return p.a + '% 1977, ' + p.b + '% 2024'; },
      toggle: 'Yeni qurunu işarələ',
      keys: ['Yeni quru (kölgələnib)', '1977-ci il sahil xətti'],
      notes: [
        'İki şəkil eyni qaydada, eyni iki işıq kanalından, yaşıl və yaxın infraqırmızıdan çəkilib: 1977-ci il avqustun 21-də Landsat 2, 2024-cü il avqustun 27-də Landsat 8. Kölgələnmə və xətt hər ildən üç təsvirin səsverməsindən alınıb; şəkillər onlardan birini göstərir.',
        function (p) { return 'Səviyyə yerini dəyişməyən sahil üzrə uyğunlaşdırılıb: Abşeron sahilinin ' + p.km + ' km-lik hissəsində 1977 ilə 2024 arasında tipik yerdəyişmə ' + p.m + ' m-dən azdır; ayrı-ayrı hissələrdə təxminən ' + p.s + ' m fərqlənir.'; },
        '1977-ci il təsvirlərinin mövqeyi əvvəlcə yoxlanılıb: istifadə olunan hər biri sahildən uzaq quruda 2024-cü il təsvirindən 25 m-dən çox fərqlənmir. Metod qəsdən verilmiş 120 m qərbə və 180 m cənuba yerdəyişmə üzərində sınaqdan keçirilib: 120 və 180 ölçülüb.',
        'Yeni qurunun bir hissəsi quru yer deyil, dayaz suda qamışlıq və ya lil ola bilər.',
        'Çay çöküntülərini mühəndis işlərindən, məsələn, dərinləşdirmə və tikintidən ayırmaq mümkün deyil.',
        'Bəzi yerlərdə 1977-ci il sahili bugünkündən dəniz tərəfdədir. Bunun bir hissəsi düz sahildə ölçmə fərqi ola bilər, ona görə itirilmiş quru üçün rəqəm vermirik.',
        '140 m-dən nazik zolaqlar sayılmır.'
      ],
      alt: ['Kür deltasının 1977-ci il peyk şəkli', 'Kür deltasının 2024-cü il peyk şəkli']
    }
  };

  var CSS = [
    '.lab-k77{display:grid;grid-template-columns:minmax(0,560px) minmax(0,1fr);gap:24px 40px;align-items:start;color:var(--ink);font:16px/1.5 var(--font)}',
    '.lab-k77 *{box-sizing:border-box}',
    '.lab-k77-msg{margin:0;color:var(--mute);font-size:16px}',
    '.lab-k77-left,.lab-k77-side{min-width:0}',
    '.lab-k77-stage{position:relative;width:100%;overflow:hidden;touch-action:pan-y;background:#e9e6df;border:1px solid var(--border);border-radius:var(--radius-md);user-select:none;-webkit-user-select:none}',
    '.lab-k77-stage img{position:absolute;left:0;top:0;width:100%;height:100%;display:block;pointer-events:none}',
    '.lab-k77-range{position:absolute;left:0;top:0;width:100%;height:100%;margin:0;padding:0;background:transparent;-webkit-appearance:none;appearance:none;cursor:ew-resize;touch-action:pan-y}',
    '.lab-k77-range::-webkit-slider-runnable-track{height:100%;background:transparent}',
    '.lab-k77-range::-webkit-slider-thumb{-webkit-appearance:none;width:3px;height:var(--kh,400px);border:0;border-radius:0;background:' + PLATE_INK + ';box-shadow:0 0 0 1px ' + PAPER + '}',
    '.lab-k77-range::-moz-range-track{height:100%;background:transparent}',
    '.lab-k77-range::-moz-range-thumb{width:3px;height:var(--kh,400px);border:0;border-radius:0;background:' + PLATE_INK + ';box-shadow:0 0 0 1px ' + PAPER + '}',
    '@media (pointer:coarse){.lab-k77-range{pointer-events:none}}',   // a touch on the track would jump the value even when the finger is scrolling the page
    '.lab-k77-range:focus-visible{outline:2px solid ' + PLATE_INK + ';outline-offset:-2px}',
    '.lab-k77-knob{position:absolute;top:50%;width:36px;height:36px;margin:-18px 0 0 -18px;border-radius:50%;background:' + PAPER + ';border:2px solid ' + PLATE_INK + ';pointer-events:none}',
    '.lab-k77-knob::before,.lab-k77-knob::after{content:"";position:absolute;top:10px;width:0;height:0;border-top:6px solid transparent;border-bottom:6px solid transparent}',
    '.lab-k77-knob::before{left:4px;border-right:7px solid ' + PLATE_INK + '}',
    '.lab-k77-knob::after{right:4px;border-left:7px solid ' + PLATE_INK + '}',
    '.lab-k77-chip{position:absolute;top:8px;padding:0 6px;background:rgba(252,252,251,.9);color:' + PLATE_INK + ';border-radius:var(--radius-sm);font-size:15px;line-height:24px;font-weight:600;pointer-events:none}',
    '.lab-k77-tog{display:flex;align-items:center;gap:10px;min-height:44px;margin:4px 0 0;font-size:15px;cursor:pointer}',
    '.lab-k77-tog input{flex:none;width:22px;height:22px;margin:0;accent-color:var(--ink);cursor:pointer}',
    '.lab-k77-keys{display:flex;flex-wrap:wrap;gap:4px 20px;margin:0;padding:0;list-style:none;font-size:14px;color:var(--mute)}',
    '.lab-k77-keys li{display:flex;align-items:center;gap:8px}',
    '.lab-k77-sw{flex:none;width:18px;height:18px;border:1px solid var(--axis);border-radius:var(--radius-sm)}',
    '.lab-k77-sw.line{background:linear-gradient(' + SHORE + ',' + SHORE + ') center/3px 100% no-repeat,linear-gradient(90deg,#e9e6df 50%,#3b6fb6 50%)}',   // the line where land meets water, as on the plate
    '.lab-k77-big{margin:0;color:' + SEABED + ';font-size:32px;line-height:1.15;font-weight:650;letter-spacing:-0.015em}',
    '.lab-k77-pm{margin:2px 0 0;color:var(--mute);font-size:16px}',
    '.lab-k77-lead{max-width:34em;margin:12px 0 0;font-size:16px}',
    '.lab-k77-notes{max-width:34em;margin:20px 0 0;padding:0 0 0 18px}',
    '.lab-k77-notes li{margin:0 0 8px;font-size:16px}',
    '@media (max-width:900px){.lab-k77{grid-template-columns:minmax(0,1fr)}.lab-k77-left{max-width:560px}}'
  ].join('\n');

  function el(tag, cls, parent) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (parent) parent.appendChild(e);
    return e;
  }

  window.LAB_KURA77 = function (host, lang) {
    lang = lang === 'az' ? 'az' : 'en';
    var data = null, ui = {};

    if (!document.getElementById('lab-k77-style')) {
      var st = document.createElement('style');
      st.id = 'lab-k77-style';
      st.textContent = CSS;
      document.head.appendChild(st);
    }
    host.textContent = '';
    var root = el('div', 'lab-k77', host);
    var msg = el('p', 'lab-k77-msg', root);
    msg.textContent = T[lang].loading;

    fetch(BASE + 'kura77.json').then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (d) {
      data = d;
      build();
      texts();
      place();
      host.dataset.ready = '1';   // final layout: the page holds a jump target until the exhibits above it say so
    }).catch(function () {
      root.textContent = '';
      el('p', 'lab-k77-msg', root).textContent = T[lang].error;
      host.dataset.ready = '1';
    });

    function build() {
      root.textContent = '';
      var left = el('div', 'lab-k77-left', root);
      ui.stage = el('div', 'lab-k77-stage', left);
      ui.stage.style.aspectRatio = data.width + ' / ' + data.height;
      ui.b = el('img', '', ui.stage);       // 2024 underneath
      ui.a = el('img', '', ui.stage);       // 1977 on top, clipped to the left of the line
      ui.over = el('img', '', ui.stage);    // new ground and the 1977 shoreline, over both
      ui.b.src = BASE + 'kura77_2024.jpg';
      ui.a.src = BASE + 'kura77_1977.jpg';
      ui.over.src = BASE + 'kura77_over.png';
      [ui.a, ui.b].forEach(function (i) { i.width = data.width; i.height = data.height; });
      ui.over.setAttribute('aria-hidden', 'true');
      ui.range = el('input', 'lab-k77-range', ui.stage);
      ui.range.type = 'range'; ui.range.min = 0; ui.range.max = 100; ui.range.step = 1; ui.range.value = 50;
      ui.knob = el('div', 'lab-k77-knob', ui.stage);
      ui.knob.setAttribute('aria-hidden', 'true');
      ['1977', '2024'].forEach(function (y, i) {
        var c = el('span', 'lab-k77-chip', ui.stage);
        c.textContent = y;
        c.setAttribute('aria-hidden', 'true');
        c.style[i ? 'right' : 'left'] = '8px';
      });
      ui.range.addEventListener('input', place);
      // The thumb is 3 px wide, too thin for a finger: a touch that starts within 22 px of the line (a 44 px target) drags it.
      // Anywhere else the touch is left to the page, so scrolling down over the picture still works.
      var drag = null;
      function from(x) {
        var r = ui.stage.getBoundingClientRect();
        ui.range.value = Math.max(0, Math.min(100, Math.round((x - r.left - 1.5) / (r.width - 3) * 100)));
        place();
      }
      ui.stage.addEventListener('pointerdown', function (e) {
        if (e.pointerType !== 'touch') return;
        var r = ui.stage.getBoundingClientRect();
        if (Math.abs(e.clientX - (r.left + 1.5 + (r.width - 3) * ui.range.value / 100)) > 22) return;
        drag = e.pointerId;
        try { ui.stage.setPointerCapture(e.pointerId); } catch (err) { /* the move events still arrive over the picture */ }
      });
      ui.stage.addEventListener('pointermove', function (e) { if (e.pointerId === drag) from(e.clientX); });
      ['pointerup', 'pointercancel'].forEach(function (n) { ui.stage.addEventListener(n, function (e) { if (e.pointerId === drag) drag = null; }); });
      if (window.ResizeObserver) new ResizeObserver(function () { requestAnimationFrame(sizeThumb); }).observe(ui.stage); else window.addEventListener('resize', sizeThumb);
      var tog = el('label', 'lab-k77-tog', left);
      ui.check = el('input', '', tog);
      ui.check.type = 'checkbox'; ui.check.checked = true;
      ui.toggle = el('span', '', tog);
      ui.check.addEventListener('change', function () { ui.over.style.display = ui.check.checked ? '' : 'none'; });
      var keys = el('ul', 'lab-k77-keys', left);
      ui.keys = [];
      ['sw', 'sw line'].forEach(function (c, i) {
        var li = el('li', '', keys), sw = el('span', 'lab-k77-sw' + (i ? ' line' : ''), li);
        if (!i) sw.style.background = 'linear-gradient(rgba(200,85,61,.47),rgba(200,85,61,.47)), #e9e6df';   // the shading over the plate's paper, as on the picture
        ui.keys.push(el('span', '', li));
      });

      var side = el('div', 'lab-k77-side', root);
      ui.big = el('p', 'lab-k77-big', side);
      ui.pm = el('p', 'lab-k77-pm', side);
      ui.lead = el('p', 'lab-k77-lead', side);
      ui.notes = el('ul', 'lab-k77-notes', side);
    }

    function sizeThumb() { ui.stage.style.setProperty('--kh', Math.max(ui.stage.clientHeight, 1) + 'px'); }

    // the thumb is 3 px wide, so its centre runs from 1.5 px to 3 px short of the right edge
    function place() {
      if (!ui.range) return;
      var v = +ui.range.value, pos = '(1.5px + (100% - 3px) * ' + (v / 100) + ')';
      ui.a.style.clipPath = 'inset(0 calc(100% - ' + pos + ') 0 0)';
      ui.knob.style.left = 'calc' + pos;
      ui.range.setAttribute('aria-valuetext', T[lang].value({ a: Math.round(v), b: Math.round(100 - v) }));
      sizeThumb();
    }

    function texts() {
      var L = T[lang];
      ui.a.alt = L.alt[0];
      ui.b.alt = L.alt[1];
      ui.over.alt = '';
      ui.range.setAttribute('aria-label', L.slider);
      ui.toggle.textContent = L.toggle;
      ui.keys.forEach(function (e, i) { e.textContent = L.keys[i]; });
      ui.big.textContent = L.big({ v: data.new_km2 });
      ui.pm.textContent = L.pm({ h: data.new_half_km2 });
      ui.lead.textContent = L.lead;
      ui.notes.textContent = '';
      L.notes.forEach(function (n) { el('li', '', ui.notes).textContent = typeof n === 'function' ? n({ km: data.gauge_km, m: data.gauge_m, s: data.gauge_spread_m }) : n; });
      place();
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
