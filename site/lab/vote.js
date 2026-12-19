/* How one pixel is decided: index, one pass, vote, open sea.
   Everything is computed here, in the browser, from the raw bands in vote-NN.png
   (see lab_vote.py for the file layout). Plain script, no libraries. */
(function () {
  'use strict';
  // where this script came from: vote.json and the images sit beside it
  var BASE = (document.currentScript && document.currentScript.src || '').replace(/[^\/]*$/, '');
  var WATER = [0x3b, 0x6f, 0xb6], LAND = [0xe9, 0xe6, 0xdf], CLOUD = [0xb4, 0xb2, 0xaa], NODATA = [0xfc, 0xfc, 0xfb];
  var OTHER = [0x9b, 0xb4, 0xd6], FRONT = [0x1e, 0x3c, 0x6e], SHORE = [0xff, 0xe1, 0x4d];
  var NEUTRAL = [0xf4, 0xf2, 0xec], SAND = [0xb5, 0x9a, 0x6a];
  var SCALE = 0.6;            // |MNDWI| at which the colours are fully saturated
  var SIZE = 160, BIG = 640;  // pixels per side; backing store of the picture

  var MONTHS = {
    en: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
    az: ['yan', 'fev', 'mar', 'apr', 'may', 'iyun', 'iyul', 'avq', 'sen', 'okt', 'noy', 'dek']
  };

  var T = {
    en: {
      loading: 'Loading the satellite passes…',
      error: 'This part could not be loaded.',
      stages: ['Index', 'One pass', 'Vote', 'Open sea'],
      stageGroup: 'Step',
      cap: [
        'Each pass turns two bands of light, green and shortwave infrared, into one number per pixel: the water index MNDWI. Blue is water-like, sand is land-like.',
        'One pass decides on its own: water where MNDWI is above 0, or where the USGS water flag is set. Grey is cloudy.',
        'Each of these passes votes wherever it saw the pixel clearly. A pixel is water when more than half of its clear passes say water. A tie is land.',
        'The open sea is the largest connected patch of water. A fill starts in the sea and spreads to every touching water pixel. Water it cannot reach is not open sea.'
      ],
      pass: 'Pass',
      replay: 'Replay the fill',
      moveGroup: 'Move the pixel',
      move: ['Left', 'Up', 'Down', 'Right'],
      pic: function (p) { return 'Satellite window of the Kura delta spit, ' + p.n + ' by ' + p.n + ' pixels. Use the arrow keys to choose a pixel.'; },
      pixel: function (p) { return 'Pixel ' + p.x + ', ' + p.y + '. Each pixel is 60 by 60 m.'; },
      th: ['Date', 'Green', 'SWIR', 'MNDWI', 'Vote'],
      tableCap: 'One row per satellite pass that saw this pixel. Green and SWIR are reflectance.',
      water: 'water', land: 'land', cloudy: 'cloudy', flag: 'water (flag)',
      unseen: function (n) { return n + (n === 1 ? ' pass' : ' passes') + ' did not cover this pixel.'; },
      tally: function (p) {
        if (!p.c) return 'No clear pass saw this pixel → no vote. Last year\u2019s answer stays.';
        var s = p.w + ' of ' + p.c + ' clear passes say water → ' + (p.water ? 'water' : 'land');
        return s + (p.c && 2 * p.w === p.c ? ' (a tie is land)' : '');
      },
      sea: ['part of the open sea', 'water, but not part of the open sea', 'land'],
      fh: 'Index', fpass: 'One pass says', fvote: 'Vote',
      withPixel: function (d) { return 'With this pixel, ' + d + ':'; },
      cloudyHere: 'This pass is cloudy here, so it takes no part.',
      noneHere: 'This pass did not cover this pixel.',
      lowSum: 'The sum is not above zero, so the code divides by 0.000001 instead. Only the sign of the result counts.',
      passLine: function (p) {
        if (p.flagOnly) return 'MNDWI is ' + p.m + ', not above 0, but the QA flag is set → water.';
        return 'MNDWI = ' + p.m + (p.m0 ? ' is above 0 → water.' : ' is not above 0, and the QA flag is not set → land.');
      },
      defs: 'w is 1 when pass i says water. c is 1 when pass i is clear.',
      voteWord: function (p) { return p.ok ? (p.water ? 'water' : 'land') : 'no vote'; },
      flagWords: 'The index alone can call deep water land on newer satellites. So a pass also says water when the USGS QA water flag is set.',
      rounded: 'Numbers are rounded to three decimals.',
      legendIndex: ['land-like', '0', 'water-like'],
      legendVote: ['all say land', 'tie', 'all say water'],
      keyCloud: 'cloudy', keyNone: 'outside the pass', keyNoClear: 'no clear pass',
      keySea: 'open sea', keyOther: 'other water', keyLand: 'land', keyShore: 'shoreline',
      keyLandPass: 'land', keyWaterPass: 'water', keyFront: 'fill front',
      seaCount: function (p) { return p.water + ' water pixels. ' + p.sea + ' connected to the sea. ' + p.other + ' are other water.'; },
      scope: function (p) {
        return 'This is summer 2026 on the Kura delta. The same steps ran for ' + p.years + ' summers over ' + p.px + ' pixels.';
      },
      scopeNote: function (p) { return 'In this window the vote shown here matches the project\u2019s stored water map, before the open-sea step, on all ' + p.px + ' pixels.'; },
      num: function (n) { return n; }
    },
    az: {
      loading: 'Peyk keçidləri yüklənir…',
      error: 'Bu hissə yüklənmədi.',
      stages: ['İndeks', 'Bir keçid', 'Səsvermə', 'Açıq dəniz'],
      stageGroup: 'Addım',
      cap: [
        'Hər keçid iki işıq kanalını, yaşıl və qısadalğalı infraqırmızını, hər piksel üçün bir ədədə çevirir: su indeksi MNDWI. Mavi su kimidir, qum rəngi quru kimi.',
        'Bir keçid təkbaşına qərar verir: MNDWI 0-dan böyükdürsə və ya USGS su işarəsi varsa, piksel sudur. Boz rəng buludlu deməkdir.',
        'Bu keçidlərin hər biri pikseli buludsuz gördüyü yerdə səs verir. Buludsuz keçidlərin yarıdan çoxu su deyirsə, piksel sudur. Səslər bərabər olarsa, piksel quru sayılır.',
        'Açıq dəniz ən böyük bitişik su sahəsidir. Dənizdən başlayan doldurma toxunan hər su pikselinə yayılır. Çatmadığı su açıq dəniz sayılmır.'
      ],
      pass: 'Keçid',
      replay: 'Doldurmanı yenidən oynat',
      moveGroup: 'Pikseli sürüşdür',
      move: ['Sola', 'Yuxarı', 'Aşağı', 'Sağa'],
      pic: function (p) { return 'Kür deltasındakı qum dilinin ' + p.n + ' × ' + p.n + ' piksellik peyk görüntüsü. Piksel seçmək üçün ox düymələrindən istifadə edin.'; },
      pixel: function (p) { return 'Piksel ' + p.x + ', ' + p.y + '. Hər piksel 60 × 60 m-dir.'; },
      th: ['Tarix', 'Yaşıl', 'SWIR', 'MNDWI', 'Səs'],
      tableCap: 'Bu pikseli görən hər peyk keçidi üçün bir sətir. Yaşıl və SWIR əks olunma əmsalıdır.',
      water: 'su', land: 'quru', cloudy: 'buludlu', flag: 'su (işarə)',
      unseen: function (n) { return n + ' keçid bu pikseli əhatə etmədi.'; },
      tally: function (p) {
        if (!p.c) return 'Heç bir buludsuz keçid bu pikseli görmədi → səs yoxdur. Keçən ilin cavabı qalır.';
        var s = p.c + ' buludsuz keçiddən ' + p.w + ' keçid su deyir → ' + (p.water ? 'su' : 'quru');
        return s + (2 * p.w === p.c ? ' (bərabərlik quru sayılır)' : '');
      },
      sea: ['açıq dənizin hissəsi', 'su, amma açıq dənizin hissəsi deyil', 'quru'],
      fh: 'İndeks', fpass: 'Bir keçid deyir', fvote: 'Səsvermə',
      withPixel: function (d) { return 'Bu piksel üçün, ' + d + ':'; },
      cloudyHere: 'Bu keçid burada buludludur, ona görə iştirak etmir.',
      noneHere: 'Bu keçid bu pikseli əhatə etmədi.',
      lowSum: 'Cəm sıfırdan böyük deyil, ona görə kod bunun əvəzinə 0,000001-ə bölür. Yalnız nəticənin işarəsi sayılır.',
      passLine: function (p) {
        if (p.flagOnly) return 'MNDWI ' + p.m + ', yəni 0-dan böyük deyil, amma QA işarəsi var → su.';
        return 'MNDWI = ' + p.m + (p.m0 ? ', 0-dan böyükdür → su.' : ', 0-dan böyük deyil və QA işarəsi yoxdur → quru.');
      },
      defs: 'i-ci keçid su deyirsə, w 1-dir. i-ci keçid buludsuzdursa, c 1-dir.',
      voteWord: function (p) { return p.ok ? (p.water ? 'su' : 'quru') : 'səs yoxdur'; },
      flagWords: 'Təkcə indeks yeni peyklərdə dərin suyu quru hesab edə bilər. Ona görə USGS QA su işarəsi varsa, keçid də su deyir.',
      rounded: 'Ədədlər vergüldən sonra üç rəqəmə qədər yuvarlaqlaşdırılıb.',
      legendIndex: ['quru kimi', '0', 'su kimi'],
      legendVote: ['hamısı quru deyir', 'bərabər', 'hamısı su deyir'],
      keyCloud: 'buludlu', keyNone: 'keçiddən kənar', keyNoClear: 'buludsuz keçid yoxdur',
      keySea: 'açıq dəniz', keyOther: 'digər su', keyLand: 'quru', keyShore: 'sahil xətti',
      keyLandPass: 'quru', keyWaterPass: 'su', keyFront: 'doldurmanın kənarı',
      seaCount: function (p) { return p.water + ' su pikseli. ' + p.sea + ' piksel dənizlə birləşir. ' + p.other + ' piksel digər sudur.'; },
      scope: function (p) {
        return 'Bu, Kür deltasında 2026-cı ilin yayıdır. Eyni addımlar ' + p.px + ' piksel üzərində ' + p.years + ' yay üçün aparılıb.';
      },
      scopeNote: function (p) { return 'Bu pəncərədə göstərilən səsvermə, açıq dəniz addımından əvvəl, bütün ' + p.px + ' pikseldə layihənin saxlanmış su xəritəsi ilə üst-üstə düşür.'; }
    }
  };

  var CSS = [
    '.lab-vote-root{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1fr);gap:24px 40px;align-items:start;color:var(--ink);font:16px/1.5 var(--font)}',
    '.lab-vote-root *{box-sizing:border-box}',
    '.lab-vote-root[hidden],.lab-vote-root [hidden]{display:none}',
    '.lab-vote-msg{margin:0;color:var(--mute);font-size:16px}',
    '.lab-vote-left,.lab-vote-side{min-width:0}',
    '.lab-vote-steps{display:flex;flex-wrap:wrap;gap:0;margin:0 0 12px;padding:0;border:0}',
    '.lab-vote-btn{min-height:44px;min-width:44px;padding:0 16px;background:var(--surface);color:var(--ink);border:1px solid var(--edge);border-radius:0;font:inherit;font-size:16px;cursor:pointer}',
    '.lab-vote-steps .lab-vote-btn{margin:0 -1px -1px 0;font-size:15px}',
    '.lab-vote-btn:hover{border-color:var(--ink)}',
    '.lab-vote-btn[aria-pressed="true"]{background:var(--ink);color:var(--bg);font-weight:600}',
    '.lab-vote-btn:focus-visible,.lab-vote-sel:focus-visible,.lab-vote-stage:focus-visible,.lab-vote-rowbtn:focus-visible{outline:2px solid var(--ink);outline-offset:2px}',
    '.lab-vote-cap{max-width:38em;margin:0 0 12px;font-size:16px;line-height:1.5}',
    '.lab-vote-ctl{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;margin:0 0 12px;min-height:44px}',
    '.lab-vote-ctl label{font-size:15px;color:var(--mute)}',
    '.lab-vote-sel{min-height:44px;max-width:100%;padding:0 10px;background:var(--surface);color:var(--ink);border:1px solid var(--edge);border-radius:0;font:inherit;font-size:16px}',
    '.lab-vote-stage{position:relative;width:100%;aspect-ratio:1;background:var(--plate-bg, #fcfcfb);border:1px solid var(--frame);border-radius:var(--radius-md);touch-action:pan-y;cursor:crosshair;user-select:none;-webkit-user-select:none}',
    '.lab-vote-cv{display:block;width:100%;height:100%;border-radius:calc(var(--radius-md) - 1px);image-rendering:pixelated;image-rendering:crisp-edges}',
    '.lab-vote-cur{position:absolute;width:4.375%;aspect-ratio:1;border:2px solid var(--plate-ink, #2b2b2b);outline:2px solid var(--plate-bg, #fcfcfb);transform:translate(-50%,-50%);pointer-events:none}',
    '.lab-vote-pad{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 0;padding:0;border:0}',
    '.lab-vote-legend{display:flex;flex-wrap:wrap;align-items:center;gap:6px 18px;margin:12px 0 0;font-size:14px;color:var(--mute)}',
    '.lab-vote-key{display:inline-flex;align-items:center;gap:6px}',
    '.lab-vote-sw{display:inline-block;width:16px;height:16px;border:1px solid var(--plate-land-edge, #cfccc3)}',
    '.lab-vote-bar{display:flex;align-items:center;gap:8px}',
    '.lab-vote-grad{display:inline-block;width:120px;height:16px;border:1px solid var(--plate-land-edge, #cfccc3)}',
    '.lab-vote-count{margin:8px 0 0;font-size:14px;color:var(--mute)}',
    '.lab-vote-px{margin:0 0 4px;font-size:15px;color:var(--mute)}',
    '.lab-vote-tally{margin:0 0 4px;font-size:18px;line-height:1.3;font-weight:600;letter-spacing:-0.01em;text-wrap:balance}',
    '.lab-vote-seaword{margin:0 0 16px;font-size:16px;color:var(--mute);min-height:24px}',
    '.lab-vote-tbl{width:100%;table-layout:fixed;border-collapse:collapse;font-size:15px}',
    '.lab-vote-tbl caption{caption-side:bottom;padding-top:8px;text-align:left;font-size:14px;color:var(--mute)}',
    '.lab-vote-tbl th{padding:4px 4px;border-bottom:1px solid var(--ink);text-align:left;font-size:13px;font-weight:600;color:var(--mute)}',
    '.lab-vote-tbl td{padding:0 4px;border-bottom:1px solid var(--rule);vertical-align:middle;overflow-wrap:anywhere}',
    '.lab-vote-tbl .lab-vote-n{font:14px/1.2 var(--font);text-align:right}',
    '.lab-vote-tbl th.lab-vote-n{font:600 13px/1.2 var(--font);text-align:right}',
    '.lab-vote-tbl col.lab-vote-cd{width:31%}.lab-vote-tbl col.lab-vote-cn{width:15%}.lab-vote-tbl col.lab-vote-cv2{width:24%}',
    '.lab-vote-tbl th:last-child,.lab-vote-tbl td:last-child{padding-left:8px}',
    '.lab-vote-tbl tr.lab-vote-on td{background:var(--overlay-strong)}',
    '.lab-vote-rowbtn{display:block;width:100%;min-height:44px;padding:2px 0;background:none;color:inherit;border:0;border-radius:0;font:inherit;font-size:15px;text-align:left;cursor:pointer}',
    '.lab-vote-rowbtn small{display:block;font-size:12px;line-height:1.2;color:var(--mute)}',
    '.lab-vote-vd{display:inline-flex;align-items:center;gap:6px}',
    '.lab-vote-math{margin:20px 0 0}',
    '.lab-vote-math h4{margin:0 0 4px;font-size:15px;font-weight:600;color:var(--mute)}',
    '.lab-vote-math .lab-vote-f{margin:0;padding:6px 0 2px;overflow-x:auto;overflow-y:hidden}',
    '.lab-vote-math .lab-vote-s{margin:0;padding:2px 0 12px;border-bottom:1px solid var(--rule);font-size:16px;overflow-x:auto;overflow-y:hidden}',
    '.lab-vote-math .lab-vote-s p{margin:0 0 4px}',
    '.lab-vote-root math{font-family:var(--font);font-size:18px;text-align:left}',
    '.lab-vote-math .lab-vote-w{margin:12px 0 0;font-size:16px}',
    '.lab-vote-math .lab-vote-defs{margin:6px 0 0;font-size:14px;color:var(--mute)}',
    '.lab-vote-scope{grid-column:1/-1;max-width:44em;margin:8px 0 0;padding-top:16px;border-top:1px solid var(--rule);font-size:17px;line-height:1.5}',
    '.lab-vote-sr{position:absolute;width:1px;height:1px;margin:-1px;padding:0;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0}',
    '@media (max-width:520px){.lab-vote-tbl .lab-vote-n,.lab-vote-tbl td,.lab-vote-tbl th{padding-left:2px;padding-right:2px}.lab-vote-tbl .lab-vote-n{font-size:12px}.lab-vote-tbl col.lab-vote-cd{width:25%}.lab-vote-tbl col.lab-vote-cn{width:17%}.lab-vote-tbl col.lab-vote-cv2{width:24%}.lab-vote-tbl{font-size:14px}.lab-vote-rowbtn{font-size:14px}}',
    '@media (max-width:900px){.lab-vote-root{grid-template-columns:minmax(0,1fr);gap:24px}.lab-vote-tally{font-size:20px}}'
  ].join('\n');

  function lerp(a, b, u) {
    return [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u];
  }
  function css(c) { return 'rgb(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ')'; }
  function diverge(m) {
    var u = Math.max(-1, Math.min(1, m / SCALE));
    return u >= 0 ? lerp(NEUTRAL, WATER, u) : lerp(NEUTRAL, SAND, -u);
  }
  function el(tag, cls, parent) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (parent) parent.appendChild(e);
    return e;
  }

  window.LAB_VOTE = function (host, lang) {
    lang = lang === 'az' ? 'az' : 'en';
    var data = null, scenes = [], agg = null;
    var stage = 0, passIx = 0, sel = { x: 0, y: 0 };
    var anim = null, fillDone = 0;
    var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)');
    var ui = {};

    if (!document.getElementById('lab-vote-style')) {
      var st = document.createElement('style');
      st.id = 'lab-vote-style';
      st.textContent = CSS;
      document.head.appendChild(st);
    }
    host.textContent = '';
    var root = el('div', 'lab-vote-root', host);
    var msg = el('p', 'lab-vote-msg', root);
    msg.textContent = T[lang].loading;

    var voteOk = false;
    function tx(k, p) { var v = T[lang][k]; return typeof v === 'function' ? v(p) : v; }
    function grp(n) {
      var s = String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, '\u0001');
      return s.replace(/\u0001/g, lang === 'az' ? '.' : ',');
    }
    function fx(v, d) {
      var s = Math.abs(v).toFixed(d);
      if (lang === 'az') s = s.replace('.', ',');
      return (v < 0 && Number(Math.abs(v).toFixed(d)) !== 0 ? '\u2212' : '') + s;
    }
    function fdate(iso) {
      var p = iso.split('-');
      return Number(p[2]) + ' ' + MONTHS[lang][Number(p[1]) - 1];
    }
    function pathRow(id) { return id.slice(10, 13) + '/' + id.slice(13, 16); }
    function sensor(s) { return s.replace('Landsat ', 'L'); }

    // ---- load and compute ----
    function loadImage(src) {
      return new Promise(function (ok, no) {
        var im = new Image();
        im.onload = function () { ok(im); };
        im.onerror = function () { no(new Error(src)); };
        im.src = src;
      });
    }
    function decode(im) {
      var c = document.createElement('canvas');
      c.width = im.naturalWidth; c.height = im.naturalHeight;
      var cx = c.getContext('2d', { willReadFrequently: true });
      cx.drawImage(im, 0, 0);
      var d = cx.getImageData(0, 0, c.width, c.height).data, n = SIZE * SIZE;
      var s = { g: new Float64Array(n), s: new Float64Array(n), m: new Float64Array(n), clear: new Uint8Array(n),
        qaw: new Uint8Array(n), none: new Uint8Array(n), water: new Uint8Array(n), lowSum: new Uint8Array(n) };
      for (var y = 0; y < SIZE; y++) {
        for (var x = 0; x < SIZE; x++) {
          var i = y * SIZE + x, a = (y * c.width + x) * 4, b = (y * c.width + x + SIZE) * 4;
          var f = d[a + 2];
          s.clear[i] = f & 1; s.qaw[i] = (f >> 1) & 1; s.none[i] = (f >> 2) & 1;
          if (!s.clear[i]) continue;
          var g = ((d[a] << 8) | d[a + 1]) * data.scale + data.offset;
          var sw = ((d[b] << 8) | d[b + 1]) * data.scale + data.offset;
          var sum = g + sw;
          s.g[i] = g; s.s[i] = sw;
          s.lowSum[i] = sum > 1e-6 ? 0 : 1;
          s.m[i] = (g - sw) / Math.max(sum, 1e-6);
          s.water[i] = (s.m[i] > 0 || s.qaw[i]) ? 1 : 0;
        }
      }
      return s;
    }
    function aggregate() {
      var n = SIZE * SIZE, W = new Uint8Array(n), C = new Uint8Array(n), V = new Uint8Array(n), k, i;
      for (k = 0; k < scenes.length; k++) {
        for (i = 0; i < n; i++) { if (scenes[k].clear[i]) { C[i]++; W[i] += scenes[k].water[i]; } }
      }
      var nw = 0;
      for (i = 0; i < n; i++) { V[i] = 2 * W[i] > C[i] ? 1 : 0; nw += V[i]; }
      // largest 4-connected component of V, labelled the way ndimage.label does
      var lab = new Int32Array(n), sizes = [0], stack = new Int32Array(n), nl = 0;
      for (i = 0; i < n; i++) {
        if (!V[i] || lab[i]) continue;
        nl++; var top = 0, cnt = 0;
        stack[top++] = i; lab[i] = nl;
        while (top) {
          var p = stack[--top], px = p % SIZE, py = (p - px) / SIZE; cnt++;
          if (px > 0 && V[p - 1] && !lab[p - 1]) { lab[p - 1] = nl; stack[top++] = p - 1; }
          if (px < SIZE - 1 && V[p + 1] && !lab[p + 1]) { lab[p + 1] = nl; stack[top++] = p + 1; }
          if (py > 0 && V[p - SIZE] && !lab[p - SIZE]) { lab[p - SIZE] = nl; stack[top++] = p - SIZE; }
          if (py < SIZE - 1 && V[p + SIZE] && !lab[p + SIZE]) { lab[p + SIZE] = nl; stack[top++] = p + SIZE; }
        }
        sizes.push(cnt);
      }
      var big = 0;
      for (i = 1; i <= nl; i++) { if (sizes[i] > sizes[big]) big = i; }
      var seed = -1, sx = -1;   // easternmost pixel of the sea, middle of ties
      for (i = 0; i < n; i++) {
        if (lab[i] === big && (i % SIZE) > sx) { sx = i % SIZE; seed = i; }
      }
      // the animated fill: a breadth-first flood from the seed, recording the order it reaches pixels
      var order = new Int32Array(sizes[big]), seen = new Uint8Array(n), head = 0, tail = 0;
      order[tail++] = seed; seen[seed] = 1;
      while (head < tail) {
        var q = order[head++], qx = q % SIZE, qy = (q - qx) / SIZE;
        if (qx > 0 && V[q - 1] && !seen[q - 1]) { seen[q - 1] = 1; order[tail++] = q - 1; }
        if (qx < SIZE - 1 && V[q + 1] && !seen[q + 1]) { seen[q + 1] = 1; order[tail++] = q + 1; }
        if (qy > 0 && V[q - SIZE] && !seen[q - SIZE]) { seen[q - SIZE] = 1; order[tail++] = q - SIZE; }
        if (qy < SIZE - 1 && V[q + SIZE] && !seen[q + SIZE]) { seen[q + SIZE] = 1; order[tail++] = q + SIZE; }
      }
      var sea = seen, shore = new Uint8Array(n);
      for (i = 0; i < n; i++) {
        if (!sea[i]) continue;
        var ix = i % SIZE, iy = (i - ix) / SIZE;
        if ((ix > 0 && !sea[i - 1]) || (ix < SIZE - 1 && !sea[i + 1]) || (iy > 0 && !sea[i - SIZE]) || (iy < SIZE - 1 && !sea[i + SIZE])) shore[i] = 1;
      }
      return { W: W, C: C, V: V, sea: sea, shore: shore, order: order, nWater: nw, nSea: tail, seed: seed };
    }
    function startPixel() {
      // a pixel where the passes disagree, with as many clear passes as possible, nearest a split
      var best = -1, bs = -1e9;
      for (var i = 0; i < SIZE * SIZE; i++) {
        var w = agg.W[i], c = agg.C[i];
        if (w === 0 || w === c) continue;
        var sc = c * 100 - Math.abs(2 * w - c) * 10 + ((w * 2 > c) ? 1 : 0);
        for (var k = 0; k < scenes.length; k++) { if (scenes[k].clear[i] && scenes[k].qaw[i] && scenes[k].m[i] <= 0) { sc += 5; break; } }
        if (sc > bs) { bs = sc; best = i; }
      }
      return best < 0 ? { x: 80, y: 80 } : { x: best % SIZE, y: (best - best % SIZE) / SIZE };
    }

    // ---- build the page ----
    function build() {
      root.textContent = '';
      var left = el('div', 'lab-vote-left', root), side = el('div', 'lab-vote-side', root);

      ui.steps = el('div', 'lab-vote-steps', left);
      ui.steps.setAttribute('role', 'group');
      ui.stepBtn = [];
      for (var s = 0; s < 4; s++) {
        (function (s) {
          var b = el('button', 'lab-vote-btn', ui.steps);
          b.type = 'button';
          b.addEventListener('click', function () { setStage(s); });
          ui.stepBtn.push(b);
        })(s);
      }
      ui.cap = el('p', 'lab-vote-cap', left);

      ui.ctl = el('div', 'lab-vote-ctl', left);
      ui.passLab = el('label', '', ui.ctl);
      ui.passLab.htmlFor = 'lab-vote-pass-' + uid;
      ui.sel = el('select', 'lab-vote-sel', ui.ctl);
      ui.sel.id = 'lab-vote-pass-' + uid;
      ui.sel.addEventListener('change', function () { setPass(Number(ui.sel.value)); });
      ui.replay = el('button', 'lab-vote-btn', ui.ctl);
      ui.replay.type = 'button';
      ui.replay.addEventListener('click', function () { runFill(); });

      ui.stage = el('div', 'lab-vote-stage', left);
      ui.stage.tabIndex = 0;
      ui.stage.setAttribute('role', 'group');
      ui.cv = el('canvas', 'lab-vote-cv', ui.stage);
      ui.cv.width = BIG; ui.cv.height = BIG;
      ui.cx = ui.cv.getContext('2d');
      ui.cx.imageSmoothingEnabled = false;
      ui.off = document.createElement('canvas');
      ui.off.width = SIZE; ui.off.height = SIZE;
      ui.ox = ui.off.getContext('2d');
      ui.img = ui.ox.createImageData(SIZE, SIZE);
      ui.cur = el('div', 'lab-vote-cur', ui.stage);

      ui.pad = el('div', 'lab-vote-pad', left);
      ui.pad.setAttribute('role', 'group');
      ui.padBtn = [];
      var glyph = ['\u2190', '\u2191', '\u2193', '\u2192'], dxy = [[-1, 0], [0, -1], [0, 1], [1, 0]];
      for (var m = 0; m < 4; m++) {
        (function (m) {
          var b = el('button', 'lab-vote-btn', ui.pad);
          b.type = 'button'; b.textContent = glyph[m];
          b.addEventListener('click', function () { move(dxy[m][0], dxy[m][1], true); });
          ui.padBtn.push(b);
        })(m);
      }
      ui.legend = el('div', 'lab-vote-legend', left);
      ui.count = el('p', 'lab-vote-count', left);

      ui.px = el('p', 'lab-vote-px', side);
      ui.tally = el('p', 'lab-vote-tally', side);
      ui.seaword = el('p', 'lab-vote-seaword', side);
      ui.sr = el('p', 'lab-vote-sr', side);
      ui.sr.setAttribute('aria-live', 'polite');
      ui.sr.setAttribute('role', 'status');

      var tbl = el('table', 'lab-vote-tbl', side);
      ui.cap2 = el('caption', '', tbl);
      var cg = el('colgroup', '', tbl);
      ['cd', 'cn', 'cn', 'cn', 'cv2'].forEach(function (c) { el('col', 'lab-vote-' + c, cg); });
      var thead = el('thead', '', tbl), hr = el('tr', '', thead);
      ui.th = [];
      for (var h = 0; h < 5; h++) { var th = el('th', h > 0 && h < 4 ? 'lab-vote-n' : '', hr); th.scope = 'col'; ui.th.push(th); }
      ui.tbody = el('tbody', '', tbl);
      ui.rows = [];
      scenes.forEach(function (sc, k) {
        var tr = el('tr', '', ui.tbody), r = { tr: tr };
        var td0 = el('td', '', tr);
        r.btn = el('button', 'lab-vote-rowbtn', td0);
        r.btn.type = 'button';
        r.btn.addEventListener('click', function () { setPass(k); });
        r.d = el('span', '', r.btn); r.sub = el('small', '', r.btn);
        r.g = el('td', 'lab-vote-n', tr); r.s = el('td', 'lab-vote-n', tr); r.m = el('td', 'lab-vote-n', tr);
        r.v = el('td', '', tr);
        ui.rows.push(r);
      });
      ui.unseen = el('p', 'lab-vote-count', side);

      var math = el('div', 'lab-vote-math', side);
      ui.fh = []; ui.f = []; ui.s = [];
      for (var f = 0; f < 3; f++) {
        ui.fh.push(el('h4', '', math));
        ui.f.push(el('p', 'lab-vote-f', math));
        ui.s.push(el('div', 'lab-vote-s', math));
      }
      ui.defs = el('p', 'lab-vote-defs', math);
      ui.flagWords = el('p', 'lab-vote-w', math);
      ui.rounded = el('p', 'lab-vote-defs', math);
      ui.scope = el('p', 'lab-vote-scope', root);

      ui.stage.addEventListener('pointerdown', function (e) { pick(e, true); });
      ui.stage.addEventListener('pointermove', function (e) { if (e.pointerType === 'mouse' || e.buttons) pick(e, false); });
      root.addEventListener('keydown', function (e) { if (e.key.indexOf('Arrow') === 0) e.stopPropagation(); });
      ui.stage.addEventListener('keydown', function (e) {
        var d = e.shiftKey ? 10 : 1, k = e.key;
        if (k === 'ArrowLeft') move(-d, 0, true);
        else if (k === 'ArrowRight') move(d, 0, true);
        else if (k === 'ArrowUp') move(0, -d, true);
        else if (k === 'ArrowDown') move(0, d, true);
        else return;
        e.preventDefault();
      });
    }
    var uid = Math.floor(Math.random() * 1e6);

    function pick(e, speak) {
      var r = ui.stage.getBoundingClientRect();
      var x = Math.floor((e.clientX - r.left - 1) / (r.width - 2) * SIZE), y = Math.floor((e.clientY - r.top - 1) / (r.height - 2) * SIZE);
      setPixel(x, y, speak);
    }
    function move(dx, dy, speak) { setPixel(sel.x + dx, sel.y + dy, speak); }
    function setPixel(x, y, speak) {
      x = Math.max(0, Math.min(SIZE - 1, x)); y = Math.max(0, Math.min(SIZE - 1, y));
      if (x === sel.x && y === sel.y) return;
      sel.x = x; sel.y = y;
      renderSide();
      if (speak) ui.sr.textContent = ui.tally.textContent;
    }
    function setPass(k) {
      passIx = k;
      ui.sel.value = String(k);
      if (stage < 2) drawPicture();
      renderSide();
    }
    function setStage(s) {
      stage = s;
      if (anim) { cancelAnimationFrame(anim); anim = null; }
      if (s === 3) runFill(); else drawPicture();
      renderChrome();
      renderSide();
    }

    // ---- drawing ----
    function put(i, c) {
      var d = ui.img.data, o = i * 4;
      d[o] = c[0]; d[o + 1] = c[1]; d[o + 2] = c[2]; d[o + 3] = 255;
    }
    function blit() {
      ui.ox.putImageData(ui.img, 0, 0);
      ui.cx.imageSmoothingEnabled = false;
      ui.cx.drawImage(ui.off, 0, 0, BIG, BIG);
    }
    function drawPicture() {
      var n = SIZE * SIZE, i, sc = scenes[passIx];
      for (i = 0; i < n; i++) {
        var c;
        if (stage === 0 || stage === 1) {
          if (sc.none[i]) c = NODATA;
          else if (!sc.clear[i]) c = CLOUD;
          else c = stage === 0 ? diverge(sc.m[i]) : (sc.water[i] ? WATER : LAND);
        } else if (stage === 2) {
          c = agg.C[i] ? lerp(LAND, WATER, agg.W[i] / agg.C[i]) : CLOUD;
        } else {
          c = agg.V[i] ? OTHER : LAND;
        }
        put(i, c);
      }
      if (stage === 3) paintFill(fillDone);
      else blit();
    }
    // sea pixels reached so far, with the newest ones darker as the fill's front
    function paintFill(upto) {
      var o = agg.order, total = o.length, front = upto < total ? upto - 260 : total, i;
      for (i = 0; i < upto; i++) put(o[i], i >= front ? FRONT : WATER);
      if (upto >= total) {
        for (i = 0; i < SIZE * SIZE; i++) { if (agg.shore[i]) put(i, SHORE); }
      }
      blit();
    }
    function runFill() {
      if (anim) cancelAnimationFrame(anim);
      anim = null;
      var total = agg.order.length;
      for (var i = 0; i < SIZE * SIZE; i++) put(i, agg.V[i] ? OTHER : LAND);
      fillDone = 0;
      if (reduced && reduced.matches) { fillDone = total; paintFill(total); return; }
      var t0 = null, dur = 1000;
      function frame(t) {
        if (t0 === null) t0 = t;
        var u = Math.min(1, (t - t0) / dur);
        fillDone = Math.round(total * u);
        paintFill(fillDone);
        anim = u < 1 ? requestAnimationFrame(frame) : null;
      }
      paintFill(0);
      anim = requestAnimationFrame(frame);
    }

    // ---- text ----
    function swatch(c) { return '<span class="lab-vote-sw" style="background:' + css(c) + '"></span>'; }
    function key(c, label) { return '<span class="lab-vote-key">' + swatch(c) + label + '</span>'; }
    function bar(a, lab) {
      var g = 'linear-gradient(to right,' + a.join(',') + ')';
      return '<span class="lab-vote-bar">' + lab[0] + ' <span class="lab-vote-grad" style="background:' + g + '"></span> ' + lab[2] + '</span>';
    }
    function renderChrome() {
      var L = T[lang];
      ui.steps.setAttribute('aria-label', L.stageGroup);
      ui.pad.setAttribute('aria-label', L.moveGroup);
      for (var s = 0; s < 4; s++) {
        ui.stepBtn[s].textContent = L.stages[s];
        ui.stepBtn[s].setAttribute('aria-pressed', s === stage ? 'true' : 'false');
      }
      ui.cap.textContent = L.cap[stage];
      ui.sr.textContent = '';
      ui.passLab.hidden = stage > 1; ui.sel.hidden = stage > 1; ui.replay.hidden = stage !== 3;
      ui.ctl.style.visibility = stage === 2 ? 'hidden' : '';
      ui.passLab.textContent = L.pass;
      ui.replay.textContent = L.replay;
      for (var m = 0; m < 4; m++) ui.padBtn[m].setAttribute('aria-label', L.move[m]);
      ui.stage.setAttribute('aria-label', L.pic({ n: SIZE }));
      var i, opt;
      ui.sel.textContent = '';
      for (i = 0; i < scenes.length; i++) {
        opt = el('option', '', ui.sel);
        opt.value = String(i);
        opt.textContent = fdate(data.scenes[i].date) + ' \u00b7 ' + data.scenes[i].sensor + ' \u00b7 ' + pathRow(data.scenes[i].id);
      }
      ui.sel.value = String(passIx);
      var h = '';
      if (stage === 0) {
        h = bar([css(SAND), css(NEUTRAL), css(WATER)], L.legendIndex) + key(CLOUD, L.keyCloud) + key(NODATA, L.keyNone);
      } else if (stage === 1) {
        h = key(WATER, L.keyWaterPass) + key(LAND, L.keyLandPass) + key(CLOUD, L.keyCloud) + key(NODATA, L.keyNone);
      } else if (stage === 2) {
        h = bar([css(LAND), css(WATER)], L.legendVote) + key(CLOUD, L.keyNoClear);
      } else {
        h = key(WATER, L.keySea) + key(FRONT, L.keyFront) + key(OTHER, L.keyOther) + key(LAND, L.keyLand) + key(SHORE, L.keyShore);
      }
      ui.legend.innerHTML = h;
      ui.count.textContent = stage === 3 ? L.seaCount({ water: grp(agg.nWater), sea: grp(agg.nSea), other: grp(agg.nWater - agg.nSea) }) : '';
      ui.count.hidden = stage !== 3;
      ui.scope.textContent = L.scope({ years: data.years, px: grp(data.pixels_total) }) +
        (voteOk ? ' ' + L.scopeNote({ px: grp(data.size * data.size) }) : '');
      ui.cap2.textContent = L.tableCap;
      for (i = 0; i < 5; i++) ui.th[i].textContent = L.th[i];
      ui.fh[0].textContent = L.fh; ui.fh[1].textContent = L.fpass; ui.fh[2].textContent = L.fvote;
      ui.flagWords.textContent = L.flagWords;
      ui.defs.textContent = L.defs;
      ui.rounded.textContent = L.rounded;
      var mi = function (s) { return '<mi>' + s + '</mi>'; };
      var gname = lang === 'az' ? 'yaşıl' : 'green';
      var sub = function (b, s) { return '<msub><mi>' + b + '</mi><mtext>' + s + '</mtext></msub>'; };
      ui.f[0].innerHTML = '<math display="block"><mi>MNDWI</mi><mo>=</mo><mfrac><mrow>' + sub('ρ', gname) + '<mo>−</mo>' + sub('ρ', 'SWIR') + '</mrow><mrow>' +
        sub('ρ', gname) + '<mo>+</mo>' + sub('ρ', 'SWIR') + '</mrow></mfrac></math>';
      ui.f[1].innerHTML = '<math display="block"><mtable columnalign="left"><mtr><mtd><msub><mi>w</mi><mi>i</mi></msub><mo>=</mo><mn>1</mn><mspace width="0.5em"></mspace><mtext>' +
        (lang === 'az' ? 'əgər' : 'if') + '</mtext><mspace width="0.5em"></mspace><msub><mi>MNDWI</mi><mi>i</mi></msub><mo>&gt;</mo><mn>0</mn></mtd></mtr>' +
        '<mtr><mtd><mo>∨</mo><mspace width="0.5em"></mspace><msub><mi>QA</mi><mtext>' + (lang === 'az' ? 'su' : 'water') + '</mtext></msub><mo>=</mo><mn>1</mn></mtd></mtr></mtable></math>';
      ui.f[2].innerHTML = '<math display="block"><mtext>' + L.water + '</mtext><mo>⇔</mo><mn>2</mn><mo>·</mo><munder><mo>∑</mo><mi>i</mi></munder>' +
        '<msub><mi>w</mi><mi>i</mi></msub><mo>&gt;</mo><munder><mo>∑</mo><mi>i</mi></munder><msub><mi>c</mi><mi>i</mi></msub></math>';
      host.lang = lang === 'az' ? 'az' : 'en';
    }
    function numM(v, d) {
      var s = fx(v, d);
      return v < 0 && s.charAt(0) === '\u2212' ? '<mo>(</mo><mn>' + s + '</mn><mo>)</mo>' : '<mn>' + s + '</mn>';
    }
    function renderSide() {
      var L = T[lang], i = sel.y * SIZE + sel.x, k, c = agg.C[i], w = agg.W[i];
      ui.cur.style.left = (sel.x + 0.5) / SIZE * 100 + '%';
      ui.cur.style.top = (sel.y + 0.5) / SIZE * 100 + '%';
      ui.px.textContent = L.pixel({ x: sel.x, y: sel.y });
      var isWater = agg.V[i] === 1;
      ui.tally.textContent = L.tally({ w: w, c: c, water: isWater });
      ui.seaword.textContent = stage === 3 ? L.sea[agg.sea[i] ? 0 : (isWater ? 1 : 2)] : '';
      ui.seaword.hidden = stage !== 3;
      var unseen = 0;
      for (k = 0; k < scenes.length; k++) {
        var sc = scenes[k], r = ui.rows[k];
        r.d.textContent = fdate(data.scenes[k].date);
        r.sub.textContent = sensor(data.scenes[k].sensor) + ' \u00b7 ' + pathRow(data.scenes[k].id);
        r.tr.className = k === passIx ? 'lab-vote-on' : '';
        r.btn.setAttribute('aria-pressed', k === passIx ? 'true' : 'false');
        r.tr.hidden = !!sc.none[i];
        if (sc.none[i]) { unseen++; continue; }
        if (!sc.clear[i]) {
          r.g.textContent = r.s.textContent = r.m.textContent = '\u2013';
          r.v.innerHTML = '<span class="lab-vote-vd">' + swatch(CLOUD) + L.cloudy + '</span>';
        } else {
          r.g.textContent = fx(sc.g[i], 3); r.s.textContent = fx(sc.s[i], 3); r.m.textContent = fx(sc.m[i], 2 + 1);
          var flagOnly = sc.m[i] <= 0 && sc.qaw[i];
          r.v.innerHTML = '<span class="lab-vote-vd">' + swatch(sc.water[i] ? WATER : LAND) + (sc.water[i] ? (flagOnly ? L.flag : L.water) : L.land) + '</span>';
        }
      }
      ui.unseen.textContent = unseen ? L.unseen(unseen) : '';
      ui.unseen.hidden = !unseen;

      // the formulas with this pixel's numbers, for the chosen pass
      var p = scenes[passIx], pd = fdate(data.scenes[passIx].date) + ', ' + sensor(data.scenes[passIx].sensor);
      var intro = '<p>' + L.withPixel(pd) + '</p>';
      if (p.none[i] || !p.clear[i]) {
        var why = '<p>' + (p.none[i] ? L.noneHere : L.cloudyHere) + '</p>';
        ui.s[0].innerHTML = intro + why; ui.s[1].innerHTML = intro + why;
      } else {
        var g = p.g[i], s = p.s[i], m = p.m[i];
        var sumv = g + s;
        var line = '<math display="block"><mo>=</mo><mfrac><mrow>' + numM(g, 3) + '<mo>−</mo>' + numM(s, 3) + '</mrow><mrow>' +
          (sumv > 1e-6 ? numM(g, 3) + '<mo>+</mo>' + numM(s, 3) : '<mn>' + fx(1e-6, 6) + '</mn>') + '</mrow></mfrac><mo>=</mo><mn>' + fx(m, 3) + '</mn></math>';
        ui.s[0].innerHTML = intro + '<p>' + line + '</p>' + (sumv > 1e-6 ? '' : '<p>' + L.lowSum + '</p>');
        ui.s[1].innerHTML = intro + '<p>' + L.passLine({ m: fx(m, 3), m0: m > 0, flagOnly: m <= 0 && p.qaw[i] }) + '</p>';
      }
      var sj = c ? '<math display="block"><mn>2</mn><mo>×</mo><mn>' + w + '</mn><mo>=</mo><mn>' + 2 * w + '</mn><mo>' + (2 * w > c ? '&gt;' : '≤') + '</mo><mn>' + c + '</mn><mo>→</mo><mtext>' +
        L.voteWord({ ok: true, water: isWater }) + '</mtext></math>' : '<p>' + L.voteWord({ ok: false }) + '</p>';
      ui.s[2].innerHTML = sj;
    }

    function render() {
      renderChrome();
      if (stage === 3 && !fillDone) runFill(); else drawPicture();
      renderSide();
    }

    // ---- start ----
    var ready = fetch(BASE + 'vote.json').then(function (r) {
      if (!r.ok) throw new Error('vote.json');
      return r.json();
    }).then(function (j) {
      data = j;
      return Promise.all(j.scenes.map(function (s) { return loadImage(BASE + s.file); }));
    }).then(function (ims) {
      scenes = ims.map(decode);
      agg = aggregate();
      voteOk = agg.nWater === data.expect.water && agg.nSea === data.expect.sea;   // the scope note claims the stored mask, so it shows only on a match
      host.dataset.voteCheck = voteOk ? 'ok' : 'mismatch';
      sel = startPixel();
      for (var k = 0; k < scenes.length; k++) { var q = sel.y * SIZE + sel.x; if (scenes[k].clear[q]) { passIx = k; break; } }
      build();
      render();
      host.dataset.ready = '1';   // final layout: the page holds a jump target until the exhibits above it say so
    }).catch(function () {
      root.textContent = '';
      var m = el('p', 'lab-vote-msg', root);
      m.textContent = T[lang].error;
      host.dataset.ready = '1';
    });

    return {
      setLang: function (l) {
        lang = l === 'az' ? 'az' : 'en';
        if (!agg) { msg.textContent = T[lang].loading; return; }
        render();
      },
      // vote and open-sea masks, for checking the browser's answer against the stored mask
      masks: function () { return ready.then(function () { return { vote: Array.prototype.slice.call(agg.V), sea: Array.prototype.slice.call(agg.sea) }; }); }
    };
  };
})();
