/* Three exhibits for the lab page: the sea-level line, the forecast model with its score, and the
   block bootstrap. Plain script, no libraries. Each of window.LAB_LEVEL, LAB_FOREST and LAB_BOOT is
   function (host, lang) -> { setLang(lang) }, builds inside host and fetches its own data when called. */
(function () {
  'use strict';

  var NS_SVG = 'http://www.w3.org/2000/svg';
  var NS_M = 'http://www.w3.org/1998/Math/MathML';
  var script = document.currentScript;
  var BASE = script && script.src ? script.src.replace(/lab\/stats\.js(\?.*)?$/, '') : '';
  // Chrome colours are page tokens, so the exhibits follow the theme with no redraw; sv() writes them as style, which takes var().
  // seaT and seabedT tint the two meaning colours toward the text colour for type, so small labels clear AA in both modes.
  var C = {
    ink: 'var(--ink)', mute: 'var(--mute)', rule: 'var(--rule)', paper: 'var(--bg)', bar: 'var(--bar-base)', band: 'var(--wash)',
    grid: 'var(--grid)', axis: 'var(--axis)', seaT: 'var(--st-sea)', seabedT: 'var(--st-seabed)',
    seabed: '#c8553d', sea: '#3b6fb6', hit: '#2e8b57', miss: '#b0308a', fa: '#e3a04f'
  };
  var REDUCED = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };

  /* ------------------------------------------------------------------ strings */
  var T = {
    en: {
      loading: 'Loading…',
      error: 'The data could not be loaded.',
      region: { coast: 'Whole coast', absheron: 'Absheron', kura: 'Kura delta', gizil: 'Gizil-Aghaj bay' },
      // exhibit 1
      lvX: 'sea level h (m)', lvFall: '← the sea falls', lvY: 'exposed seabed A (km²)',
      lvIn: 'Year used in the fit', lvOut: '2003, 2004, 2005 and 2014: thin or suspect years. Drawn hollow, left out of the fit.',
      lvHint: 'Hover, tap, or step through the years with the buttons or the arrow keys.',
      lvPrev: 'Earlier year', lvNext: 'Later year',
      lvSea: 'Sea level', lvSeabed: 'Exposed seabed', lvOnLine: 'The line says', lvOff: 'Off the line by',
      lvSuspect: 'Thin or suspect year: not in the fit.',
      lvLineH: 'The line',
      lvLineP: 'Exposed seabed A is a straight-line function of sea level h. The fit picks a and b so that the squared misses add up to the least possible.',
      lvFit: function (sd, n) { return 'The ' + n + ' years in the fit scatter around the line with a standard deviation s of ' + sd + ' km².'; },
      lvQual: 'How tightly the dots lie along the line:',
      lvA: 'The number a is where the line meets h = 0 m, far outside the data. Only b matters here.',
      lvWords: function (k) { return 'Each metre the sea falls has uncovered about ' + k + ' km² of seabed.'; },
      lvCaveat: function (r2) {
        return 'This line is fitted to years that already happened. Neighbouring years are close in time and much alike, so R² = ' + r2 +
          ' flatters it. It says how tightly the past lies along the line, not how well the line would predict a year it has not seen.';
      },
      lvAria: 'Scatter plot of exposed seabed against sea level, one dot per year, with the fitted line.',
      // exhibit 2
      fMethodH: 'The method',
      fMethod: 'Histogram gradient-boosted trees (scikit-learn): 150 rounds, up to 31 leaves per tree, log-loss. For each pixel of sea near the shore it gives a chance that the pixel turns into land.',
      fMono: 'Three inputs are held to a rule. A pixel nearer the shore, a bigger fall in the sea, and a shorter distance compared with the retreat that fall would bring can each only raise the chance.',
      fInH: 'Thirteen inputs, in five groups',
      fGroups: [
        ['Distance to the shore', ['How far the pixel is from the shoreline in the starting year.', 'How far it is from the 1995 shoreline.']],
        ['Retreat so far', ['How far this stretch of coast has retreated per metre of fall, over all earlier higher years.', 'The same, from the latest earlier higher year alone.']],
        ['Size of the fall', ['The fall in sea level being predicted.', 'The pixel’s distance divided by the retreat that fall would bring at the old rate.']],
        ['Shape of the bay', ['The share of open water within about 3 km around the pixel.', 'The same within about 9 km.']],
        ['Colour of the water', ['How bright the shallow water is in green light.', 'In red light.', 'In near-infrared light.', 'Green against red, as a ratio.', 'Red against near-infrared, as a ratio.']]
      ],
      fPlainH: 'Where the total area comes from',
      fPlain1: 'The model ranks where land is most likely to appear. The total area does not come from the model: it comes from a straight-line rule, the seabed uncovered per metre so far times the fall, and is not learned. The best-ranked pixels are taken until that area is filled.',
      fPlain2: 'The five water-colour inputs were added after the first results had been seen.',
      fPlain3: function (n, k) { return 'Retested on ' + n + ' cases, it passed ' + k + '. The verdict is fail.'; },
      fScoreH: 'Score for 2018 → 2026, a fall of 1.2 m',
      fWhere: 'Where',
      fLegend: 'Counts in km² of seabed',
      fTp: 'predicted and happened', fFp: 'false alarm', fFn: 'missed',
      fP: 'Precision', fPd: 'Of the land it predicted, the share that really appeared.',
      fR: 'Recall', fRd: 'Of the land that really appeared, the share it predicted.',
      fF: 'F1', fFd: 'One number from both. 1 is perfect, 0 is nothing found.',
      fCmpH: 'Against two simple rules, whole coast',
      fEven: 'Even retreat', fEvenD: 'The shoreline moves back the same distance everywhere.',
      fSlope: 'Each beach keeps its slope', fSlopeD: 'Each stretch retreats as much per metre as it did before.',
      fModel: 'The model', fModelD: 'The trained trees, with the 95% range.',
      fBar: 'pass bar 0.6'
    },
    az: {
      loading: 'Yüklənir…',
      error: 'Məlumat yüklənmədi.',
      region: { coast: 'Bütün sahil', absheron: 'Abşeron', kura: 'Kür deltası', gizil: 'Qızılağac körfəzi' },
      lvX: 'dəniz səviyyəsi h (m)', lvFall: '← dəniz səviyyəsi enir', lvY: 'üzə çıxan dəniz dibi A (km²)',
      lvIn: 'Xəttə daxil edilən il', lvOut: '2003, 2004, 2005 və 2014: az məlumatlı və ya şübhəli illər. Boş dairə ilə göstərilib, xəttə daxil edilməyib.',
      lvHint: 'Üzərinə aparın, toxunun, ya da düymələrlə və ya ox düymələri ilə illəri bir-bir gəzin.',
      lvPrev: 'Əvvəlki il', lvNext: 'Sonrakı il',
      lvSea: 'Dəniz səviyyəsi', lvSeabed: 'Üzə çıxan dəniz dibi', lvOnLine: 'Xəttə görə', lvOff: 'Xətdən fərq',
      lvSuspect: 'Az məlumatlı və ya şübhəli il: xəttə daxil edilməyib.',
      lvLineH: 'Xətt',
      lvLineP: 'Üzə çıxan dəniz dibi A ilə dəniz səviyyəsi h arasındakı asılılıq düz xətdir. a və b ədədləri elə seçilir ki, kənarlaşmaların kvadratları cəmi ən kiçik olsun.',
      lvFit: function (sd, n) { return 'Xəttə daxil edilən ' + n + ' ilin xətdən standart kənarlaşması s = ' + sd + ' km².'; },
      lvQual: 'Nöqtələr xəttin ətrafında nə qədər sıx yerləşir:',
      lvA: 'a ədədi xəttin h = 0 m nöqtəsindəki qiymətidir, bu nöqtə isə məlumatdan çox uzaqdadır. Burada yalnız b vacibdir.',
      lvWords: function (k) { return 'Dəniz səviyyəsi hər metr enəndə təxminən ' + k + ' km² dəniz dibi üzə çıxıb.'; },
      lvCaveat: function (r2) {
        return 'Bu xətt artıq baş vermiş illərə uyğunlaşdırılıb. Qonşu illər zamanca yaxındır və bir-birinə çox bənzəyir. Ona görə R² = ' + r2 +
          ' xətti olduğundan yaxşı göstərir. O, keçmişin xəttə nə qədər sıx düzüldüyünü göstərir. Xəttin görmədiyi ili nə qədər yaxşı proqnozlaşdıracağını göstərmir.';
      },
      lvAria: 'Üzə çıxan dəniz dibinin dəniz səviyyəsindən asılılığı: hər il bir nöqtə və uyğunlaşdırılmış xətt.',
      fMethodH: 'Metod',
      fMethod: 'Histoqram əsaslı qradient bustinq ağacları (scikit-learn): 150 mərhələ, hər ağacda ən çox 31 yarpaq, loqarifmik itki. Sahilin yaxınlığındakı hər dəniz pikseli üçün quruya çevrilmə ehtimalını hesablayır.',
      fMono: 'Üç giriş bir qaydaya tabedir. Pikselin sahilə daha yaxın olması, dənizin daha çox enməsi və məsafənin həmin enişin gətirəcəyi çəkilməyə nisbətən daha qısa olması: bunların hər biri ehtimalı yalnız artıra bilər.',
      fInH: 'On üç giriş, beş qrupda',
      fGroups: [
        ['Sahilə qədər məsafə', ['Başlanğıc ildə pikselin sahil xəttindən uzaqlığı.', 'Pikselin 1995-ci il sahil xəttindən uzaqlığı.']],
        ['İndiyədək çəkilmə', ['Bu sahil hissəsinin əvvəlki bütün daha yüksək illərdə hər metr enişə görə nə qədər geri çəkildiyi.', 'Eyni, yalnız ən son əvvəlki daha yüksək il üzrə.']],
        ['Enişin ölçüsü', ['Proqnozu verilən dəniz səviyyəsi enişi.', 'Pikselin məsafəsinin həmin enişin köhnə sürətlə gətirəcəyi çəkilməyə nisbəti.']],
        ['Körfəzin forması', ['Pikselin ətrafında təxminən 3 km daxilində açıq suyun payı.', 'Eyni, təxminən 9 km daxilində.']],
        ['Suyun rəngi', ['Dayaz suyun yaşıl işıqda parlaqlığı.', 'Qırmızı işıqda.', 'Yaxın infraqırmızı işıqda.', 'Yaşılın qırmızıya nisbəti.', 'Qırmızının yaxın infraqırmızıya nisbəti.']]
      ],
      fPlainH: 'Ümumi sahə haradan gəlir',
      fPlain1: 'Model yerləri yeni quru yaranma ehtimalına görə sıralayır. Ümumi sahə modeldən gəlmir və öyrənilmir. O, düz xətt qaydasından gəlir: indiyədək hər metr enişdə üzə çıxan dəniz dibi sahəsi enişə vurulur. Ən yaxşı sıralanan piksellər həmin sahə dolana qədər götürülür.',
      fPlain2: 'Suyun rəngi ilə bağlı beş giriş ilk nəticələr görüldükdən sonra əlavə edilib.',
      fPlain3: function (n, k) { return n + ' halda yenidən sınaqdan keçirilib, ' + k + ' halda uğurlu olub. Hökm: uğursuz.'; },
      fScoreH: '2018 → 2026 balı, 1,2 m eniş',
      fWhere: 'Harada',
      fLegend: 'Dəniz dibinin sahəsi, km²',
      fTp: 'model göstərdi və baş verdi', fFp: 'model göstərdi, amma hələ də sudur', fFn: 'baş verdi, amma model nəzərdən qaçırdı',
      fP: 'Dəqiqlik', fPd: 'Modelin göstərdiyi qurunun həqiqətən yaranan hissəsi.',
      fR: 'Tamlıq', fRd: 'Həqiqətən yaranan qurunun modelin göstərdiyi hissəsi.',
      fF: 'F1', fFd: 'İkisini birləşdirən tək ədəd. 1 mükəmməldir, 0 heç nə tapılmayıb.',
      fCmpH: 'İki sadə qayda ilə müqayisə, bütün sahil',
      fEven: 'Hər yerdə bərabər çəkilmə', fEvenD: 'Sahil xətti hər yerdə eyni məsafə geri çəkilir.',
      fSlope: 'Hər sahil öz mailliyini saxlayır', fSlopeD: 'Hər hissə enişin hər metrinə görə əvvəlki qədər geri çəkilir.',
      fModel: 'Öyrədilmiş model', fModelD: 'Öyrədilmiş ağaclar və 95%-lik aralıq.',
      fBar: 'uğur həddi 0,6'
    }
  };
  // exhibit 3 strings are kept apart because they are long
  T.en.bLede = function (f1, nb) {
    return 'The score of ' + f1 + ' comes from one map. To see how much it could move, the map is cut into ' + nb +
      ' blocks of 6 km by 6 km that hold sea near the shore. The score is then worked out again on blocks drawn at random, 1000 times.';
  };
  T.en.bWhyH = 'Why blocks, not pixels';
  T.en.bWhy = 'Blocks of 6 km are drawn instead of single pixels because neighbouring pixels are alike. Single pixels would make the range look too narrow.';
  T.en.bFormH = 'One resample';
  T.en.bFormP = function (n) {
    return 'Draw ' + n + ' blocks with replacement. A block drawn twice counts twice. Add up their counts and work out F1:';
  };
  T.en.bFormQ = 'The 95% range is the 2.5th to the 97.5th percentile of 1000 such scores.';
  T.en.bPub = 'Published run'; T.en.bPubSub = '1000 resamples, computed in Python';
  T.en.bYou = 'Your resample'; T.en.bYouSub = '1000 resamples, computed in this browser';
  T.en.bRun = 'Run 1000 resamples'; T.en.bAgain = 'Run 1000 fresh resamples';
  T.en.bEmpty = 'Press the button to draw them.';
  T.en.bRange = '95% range'; T.en.bCentre = 'whole map'; T.en.bProg = function (a) { return a + ' of 1000'; };
  T.en.bDone = 'Done. 1000 resamples drawn.';
  T.en.bX = 'F1 of a resample'; T.en.bY = 'resamples';
  T.en.bNote = 'Different random draws give a slightly different range each time.';
  T.en.bAria = function (who) { return 'Histogram of 1000 resampled F1 scores, ' + who + '.'; };
  T.en.bPubName = 'published run'; T.en.bYouName = 'your resample';

  T.az.bLede = function (f1, nb) {
    return f1 + ' balı bir xəritədən çıxıb. Onun nə qədər dəyişə biləcəyini görmək üçün xəritə, sahilə yaxın dəniz olan ' + nb +
      ' ədəd 6 km × 6 km-lik bloka bölünür. Sonra bal təsadüfi seçilmiş bloklarla 1000 dəfə yenidən hesablanır.';
  };
  T.az.bWhyH = 'Niyə piksel yox, blok';
  T.az.bWhy = 'Tək piksellər yox, 6 km-lik bloklar seçilir, çünki qonşu piksellər bir-birinə bənzəyir. Tək pikselləri seçsək, aralıq olduğundan dar görünərdi.';
  T.az.bFormH = 'Bir təkrar seçmə';
  T.az.bFormP = function (n) {
    return n + ' blok geri qaytarılmaqla seçilir. İki dəfə düşən blok iki dəfə sayılır. Bloklardakı saylar toplanır və F1 hesablanır:';
  };
  T.az.bFormQ = 'Belə 1000 balın 2,5-ci və 97,5-ci persentilləri arasındakı hissə 95%-lik aralıqdır.';
  T.az.bPub = 'Dərc olunmuş hesablama'; T.az.bPubSub = '1000 təkrar seçmə, Python ilə hesablanıb';
  T.az.bYou = 'Sizin təkrar seçməniz'; T.az.bYouSub = '1000 təkrar seçmə, bu brauzerdə hesablanır';
  T.az.bRun = '1000 təkrar seçməni işə sal'; T.az.bAgain = '1000 yeni təkrar seçməni işə sal';
  T.az.bEmpty = 'Təkrar seçmələri görmək üçün düyməni basın.';
  T.az.bRange = '95%-lik aralıq'; T.az.bCentre = 'bütün xəritə'; T.az.bProg = function (a) { return '1000-dən ' + a; };
  T.az.bDone = 'Hazırdır. 1000 təkrar seçmə tamamlandı.';
  T.az.bX = 'təkrar seçmənin F1 balı'; T.az.bY = 'təkrar seçmə';
  T.az.bNote = 'Hər yeni təsadüfi seçmə aralığı bir az fərqli verir.';
  T.az.bAria = function (who) { return '1000 təkrar seçmənin F1 balının histoqramı, ' + who + '.'; };
  T.az.bPubName = 'dərc olunmuş hesablama'; T.az.bYouName = 'sizin təkrar seçməniz';

  /* ------------------------------------------------------------------ helpers */
  function norm(l) { return l === 'az' ? 'az' : 'en'; }

  function fmt(x, d, l) {
    var s = Math.abs(x).toFixed(d);
    if (l === 'az') s = s.replace('.', ',');
    return (x < 0 && Number(s.replace(',', '.')) !== 0 ? '\u2212' : '') + s;
  }

  function mk(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function add(parent) {
    for (var i = 1; i < arguments.length; i++) {
      var c = arguments[i];
      if (c == null) continue;
      parent.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
    }
    return parent;
  }

  function sv(tag, attrs, parent, text) {
    var e = document.createElementNS(NS_SVG, tag);
    for (var k in attrs) if (Object.prototype.hasOwnProperty.call(attrs, k)) {
      if ((k === 'fill' || k === 'stroke') && String(attrs[k]).indexOf('var(') === 0) e.style.setProperty(k, attrs[k]);   // presentation attributes do not take var()
      else e.setAttribute(k, attrs[k]);
    }
    if (text != null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }

  // MathML: M(tag, kids, class); kids = string, node or array of those
  function M(tag, kids, cls) {
    var e = document.createElementNS(NS_M, tag);
    if (cls) e.setAttribute('class', cls);
    if (kids == null) return e;
    var list = Object.prototype.toString.call(kids) === '[object Array]' ? kids : [kids];
    for (var i = 0; i < list.length; i++) {
      var c = list[i];
      if (c == null) continue;
      e.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
    }
    return e;
  }
  function mi(t, cls) { return M('mi', t, cls); }
  function mo(t) { return M('mo', t); }
  function mn(t) { return M('mn', t); }
  function nu(t) { return M('mn', t, 'lab-stats-num'); }          // a substituted number
  function row() { return M('mrow', Array.prototype.slice.call(arguments)); }
  function frac(a, b) { return M('mfrac', [a, b]); }
  function sub(a, b) { return M('msub', [a, b]); }
  function sup(a, b) { return M('msup', [a, b]); }
  function bar(a) { return M('mover', [a, mo('\u00AF')]); }
  function sum() { return M('munderover', [mo('\u2211'), row(mi('i'), mo('='), mn('1')), mi('n')]); }
  function math(kids) {
    var m = M('math', kids);
    m.setAttribute('display', 'block');
    return m;
  }
  function mathBox(m) { var d = mk('div', 'lab-stats-math'); d.appendChild(m); return d; }

  var jsonCache = {};
  function getJSON(url) {
    if (!jsonCache[url]) {
      jsonCache[url] = fetch(url).then(function (r) {
        if (!r.ok) throw new Error(url + ' ' + r.status);
        return r.json();
      });
      jsonCache[url].then(null, function () { delete jsonCache[url]; });
    }
    return jsonCache[url];
  }

  function percentile(sorted, q) {   // linear interpolation, as numpy does
    var pos = (sorted.length - 1) * q, lo = Math.floor(pos), hi = Math.ceil(pos);
    return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
  }

  function watchWidth(root, fn) {
    var last = 0, pending = 0;
    function check() {
      pending = 0;
      var w = Math.round(root.clientWidth);
      if (w > 0 && Math.abs(w - last) >= 1) { last = w; fn(w); }
    }
    function sched() { if (!pending) pending = window.requestAnimationFrame(check); }
    if (window.ResizeObserver) new window.ResizeObserver(sched).observe(root);
    else window.addEventListener('resize', sched);
    sched();
    return function () { last = 0; sched(); };
  }

  // Two blocks side by side on a wide screen: kind is 'even', 'left' (wide left) or 'right' (wide right).
  function cols(root, kind) {
    var c = mk('div', 'lab-stats-cols ' + kind), a = mk('div'), b = mk('div');
    add(c, a, b);
    root.appendChild(c);
    return [a, b];
  }

  /* ------------------------------------------------------------------ style */
  function inject() {
    if (document.getElementById('lab-stats-style')) return;
    var s = document.createElement('style');
    s.id = 'lab-stats-style';
    s.textContent = [
      '.lab-stats{--st-sea:color-mix(in srgb,' + C.sea + ' 80%,var(--text));--st-seabed:color-mix(in srgb,' + C.seabed + ' 80%,var(--text));' +
        'box-sizing:border-box;margin:0;padding:0;background:' + C.paper + ';color:' + C.ink +
        ';font:17px/1.55 var(--font,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif)}',
      '.lab-stats *{box-sizing:border-box}',
      '.lab-stats-cols{display:grid;grid-template-columns:minmax(0,1fr);gap:8px 56px}',
      '.lab-stats-cols>div>h4:first-child{margin-top:0}',
      '.lab-stats-cols>div>p{max-width:40em}',
      '@media (min-width:900px){.lab-stats-cols.even{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}.lab-stats-cols.left{grid-template-columns:minmax(0,1.45fr) minmax(0,1fr)}' +
        '.lab-stats-cols.right{grid-template-columns:minmax(0,1fr) minmax(0,1.6fr)}' +
        '.lab-stats .lab-stats-groups{grid-template-columns:repeat(5,minmax(0,1fr));gap:0 28px}.lab-stats .lab-stats-groups>li{border-bottom:0}.lab-stats .lab-stats-groups ul{padding-left:0;list-style:none}.lab-stats .lab-stats-groups ul li{padding:4px 0}' +
        '.lab-stats-metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 32px}}',
      '.lab-stats h3{margin:0 0 10px;font-size:26px;line-height:1.2;font-weight:600;letter-spacing:-.01em}',
      '.lab-stats h4{margin:32px 0 10px;font-size:18px;line-height:1.3;font-weight:650}',
      '.lab-stats p{margin:0 0 14px}',
      '.lab-stats-mute{color:' + C.mute + '}',
      '.lab-stats-small{font-size:14px;line-height:1.45}',
      '.lab-stats-nw{white-space:nowrap}',
      '.lab-stats button{font:inherit;font-size:16px;color:' + C.ink + ';background:' + C.paper + ';border:1px solid var(--edge)' +
        ';border-radius:0;min-height:44px;min-width:44px;padding:8px 16px;cursor:pointer;touch-action:manipulation}',
      '.lab-stats button:hover{background:var(--wash)}',
      '.lab-stats button[aria-pressed="true"]{background:var(--overlay-strong);font-weight:600}',
      '.lab-stats button:disabled{color:' + C.mute + ';border-color:' + C.rule + ';cursor:default}',
      '.lab-stats :focus-visible{outline:2px solid ' + C.ink + ';outline-offset:2px}',
      '.lab-stats svg{display:block;max-width:100%;overflow:visible}',
      '.lab-stats svg text{font-family:inherit;font-size:13px;fill:' + C.mute + '}',
      '.lab-stats-plot{border-top:1px solid ' + C.rule + ';border-bottom:1px solid ' + C.rule + ';padding:12px 0 4px;margin:18px 0 12px;' +
        'outline-offset:4px;touch-action:pan-y}',
      '.lab-stats-plot svg{touch-action:pan-y}',
      '.lab-stats-key{display:flex;flex-wrap:wrap;gap:6px 22px;margin:0 0 10px;font-size:14px;line-height:1.4}',
      '.lab-stats-key span{display:inline-flex;align-items:flex-start;gap:8px}',
      '.lab-stats-dot{flex:none;width:12px;height:12px;margin-top:3px;border-radius:50%;border:2px solid ' + C.seabed + ';background:' + C.seabed + '}',
      '.lab-stats-dot.hollow{background:' + C.paper + '}',
      '.lab-stats-sq{flex:none;display:inline-block;width:12px;height:12px;margin-top:4px}',
      '.lab-stats-read{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:start;border:1px solid ' + C.rule + ';padding:12px 14px;min-height:140px}',
      '.lab-stats-year{margin:0;font-size:34px;line-height:1.1;font-weight:650;letter-spacing:-.02em}',
      '.lab-stats-rows{display:grid;grid-template-columns:auto minmax(0,1fr);gap:4px 12px;margin:8px 0 0;font-size:16px}',
      '.lab-stats-rows dt{display:flex;align-items:center;gap:8px;color:' + C.mute + '}',
      '.lab-stats-rows dd{margin:0}',
      '.lab-stats-step{display:flex;flex-direction:column;gap:6px}',
      '.lab-stats-step button{width:100%}',
      '.lab-stats-math{container-type:inline-size;overflow-x:auto;overflow-y:hidden;padding:2px 0;margin:6px 0}',
      '.lab-stats math{font-family:"STIX Two Math","Cambria Math","Latin Modern Math","Noto Sans Math",math;font-size:clamp(12.5px,4.2cqw,22px);text-align:left;display:block}',
      '.lab-stats math mi{text-transform:none;font-style:italic}',
      '.lab-stats math :is(msub,msup,munder,munderover,mover)>:nth-child(n+2),.lab-stats math :is(msub,msup,munder,munderover,mover)>:nth-child(n+2) *{font-size:13px;math-depth:0}',
      '.lab-stats math mi.lab-stats-up{font-style:normal}',
      '.lab-stats math .lab-stats-h{color:' + C.seaT + '}',
      '.lab-stats math .lab-stats-a{color:' + C.seabedT + '}',
      '.lab-stats-note{margin:14px 0}',
      '.lab-stats-note p{margin:0 0 8px}',
      '.lab-stats-note p:last-child{margin:0}',
      '.lab-stats-groups{display:grid;grid-template-columns:minmax(0,1fr);gap:0;margin:0;padding:0;list-style:none;border-top:1px solid ' + C.rule + '}',
      '.lab-stats-groups li{padding:10px 0;border-bottom:1px solid ' + C.rule + '}',
      '.lab-stats-groups b{display:block;font-weight:650}',
      '.lab-stats-groups ul{margin:2px 0 0;padding:0 0 0 18px}',
      '.lab-stats-groups ul li{border:0;padding:1px 0;font-size:16px;color:' + C.ink + '}',
      '.lab-stats-seg{display:flex;flex-wrap:wrap;gap:0;margin:0 0 14px}',
      '.lab-stats-seg button{margin:0 -1px -1px 0}',
      '.lab-stats-chips{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(180px,100%),1fr));gap:10px;margin:0 0 6px}',
      '.lab-stats-chip{padding:4px 0}',
      '.lab-stats-chip b{display:block;font-size:18px;line-height:1.3;font-weight:600}','.lab-stats-chip .lab-stats-sq{margin:0 8px 0 0}',
      '.lab-stats-chip span{font-size:14px;line-height:1.35;color:' + C.mute + '}',
      '.lab-stats-chip b span{font-size:1em;color:' + C.ink + '}',
      '.lab-stats-metric{padding:14px 0;border-top:1px solid ' + C.rule + '}',
      '.lab-stats-metric h5{margin:0 0 2px;font-size:17px;font-weight:650}',
      '.lab-stats-metric p{margin:0 0 4px}',
      '.lab-stats-cmp{margin:0;padding:0;list-style:none}',
      '.lab-stats-cmp li{padding:12px 0 6px}',
      '.lab-stats-cmp b{font-weight:650}',
      '.lab-stats-track{position:relative;height:38px;margin:8px 0 2px;border-left:1px solid ' + C.ink + '}',
      '.lab-stats-fill{position:absolute;left:0;top:12px;height:22px;background:' + C.bar + '}',
      '.lab-stats-fill.model{background:' + C.ink + '}',
      '.lab-stats-whisk{position:absolute;top:5px;height:2px;background:' + C.ink + '}',
      '.lab-stats-whisk i{position:absolute;top:-4px;width:2px;height:10px;background:' + C.ink + '}',
      '.lab-stats-pass{position:absolute;top:0;bottom:0;width:0;border-left:2px dashed ' + C.mute + '}',
      '.lab-stats-passl{position:relative;height:18px;font-size:13px;color:' + C.mute + '}',
      '.lab-stats-passl span{position:absolute;white-space:nowrap;transform:translateX(-50%)}',
      '.lab-stats-val{font-size:18px;font-weight:600}',
      '.lab-stats-panels{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:20px;margin:14px 0}',
      '.lab-stats-panel{border-top:1px solid ' + C.rule + ';padding-top:12px;min-width:0}',
      '.lab-stats-panel h4{margin:0 0 2px}',
      '.lab-stats-chart{position:relative;margin:10px 0 6px}',
      '.lab-stats-empty{position:absolute;left:0;right:0;top:40%;text-align:center;font-size:15px;color:' + C.mute + ';pointer-events:none}',
      '.lab-stats-cap{margin:0;font-size:15px;line-height:1.45;min-height:44px}',
      '.lab-stats-run{display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;margin:6px 0 4px}',
      '.lab-stats-visually{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}',
      '@media (max-width:480px){.lab-stats{font-size:16px}.lab-stats h3{font-size:23px}.lab-stats-read{grid-template-columns:minmax(0,1fr)}' +
        '.lab-stats-step{flex-direction:row}.lab-stats-step button{flex:1}}'
    ].join('\n');
    document.head.appendChild(s);
  }

  /* ------------------------------------------------------------------ exhibit 1: the line */
  var SKIP = [2003, 2004, 2005, 2014];

  function prepareLevel(data) {
    var pts = [], i;
    for (i = 0; i < data.series.length; i++) {
      var r = data.series[i];
      if (r.year >= 1995 && r.level_m != null && r.land_gained_km2 != null) {
        pts.push({ year: r.year, h: r.level_m, A: r.land_gained_km2, out: SKIP.indexOf(r.year) >= 0 });
      }
    }
    var used = pts.filter(function (p) { return !p.out; }), n = used.length, hb = 0, Ab = 0;
    used.forEach(function (p) { hb += p.h; Ab += p.A; });
    hb /= n; Ab /= n;
    var sxy = 0, sxx = 0, sse = 0, sst = 0;
    used.forEach(function (p) { sxy += (p.h - hb) * (p.A - Ab); sxx += (p.h - hb) * (p.h - hb); });
    var b = sxy / sxx, a = Ab - b * hb;
    used.forEach(function (p) { var e = p.A - (a + b * p.h); sse += e * e; sst += (p.A - Ab) * (p.A - Ab); });
    pts.forEach(function (p) { p.fit = a + b * p.h; p.res = p.A - p.fit; });
    pts.sort(function (p, q) { return p.year - q.year; });
    return { pts: pts, n: n, hb: hb, Ab: Ab, a: a, b: b, sse: sse, sst: sst, sd: Math.sqrt(sse / (n - 2)), r2: 1 - sse / sst, total: pts.length };
  }

  function makeLevel(host, lang) {
    var L = norm(lang), S = null, sel = -1, refs = {}, plotW = 0, redraw = null;
    var root = mk('section', 'lab-stats lab-stats-level');
    root.setAttribute('lang', L);
    root.appendChild(mk('p', 'lab-stats-mute', T[L].loading));
    host.appendChild(root);
    function tx(k) { return T[L][k]; }
    function f(x, d) { return fmt(x, d, L); }

    getJSON(BASE + 'data.json').then(function (d) {
      S = prepareLevel(d);
      build();
      redraw = watchWidth(root, function (w) { plotW = refs.plot.clientWidth || w; drawPlot(); });
      host.dataset.ready = '1';   // final layout: the page holds a jump target until the exhibits above it say so
    }, function () { root.textContent = tx('error'); host.dataset.ready = '1'; });

    function build() {
      root.innerHTML = '';
      root.setAttribute('lang', L);
      refs = {};
      var two = cols(root, 'even'), left = two[0], right = two[1];
      var key = mk('div', 'lab-stats-key');
      add(key, add(mk('span'), mk('i', 'lab-stats-dot'), tx('lvIn')),
        add(mk('span'), mk('i', 'lab-stats-dot hollow'), tx('lvOut')));
      left.appendChild(key);

      var plot = mk('div', 'lab-stats-plot');
      plot.tabIndex = 0;
      plot.setAttribute('role', 'group');
      plot.setAttribute('aria-label', tx('lvAria') + ' ' + tx('lvHint'));
      refs.plot = plot;
      left.appendChild(plot);
      plot.addEventListener('keydown', function (e) {
        var k = e.key, d = 0;
        if (k === 'ArrowLeft' || k === 'ArrowDown') d = -1;
        else if (k === 'ArrowRight' || k === 'ArrowUp') d = 1;
        else if (k === 'Home') { select(0); e.preventDefault(); return; }
        else if (k === 'End') { select(S.pts.length - 1); e.preventDefault(); return; }
        if (d) { select(sel < 0 ? (d > 0 ? 0 : S.pts.length - 1) : sel + d); e.preventDefault(); }
      });

      var read = mk('div', 'lab-stats-read');
      read.setAttribute('aria-live', 'polite');
      var info = mk('div'), step = mk('div', 'lab-stats-step');
      var prev = mk('button', null, tx('lvPrev')), next = mk('button', null, tx('lvNext'));
      prev.type = next.type = 'button';
      prev.addEventListener('click', function () { select(sel < 0 ? S.pts.length - 1 : sel - 1); });
      next.addEventListener('click', function () { select(sel < 0 ? 0 : sel + 1); });
      add(step, prev, next);
      add(read, info, step);
      refs.info = info; refs.prev = prev; refs.next = next;
      left.appendChild(read);

      // the line
      add(right, mk('h4', null, tx('lvLineH')), mk('p', null, tx('lvLineP')));
      var a = S.a, b = S.b, hLab = function () { return mi('h', 'lab-stats-h'); }, aLab = function () { return mi('A', 'lab-stats-a'); };
      var model = row(aLab(), mo('('), hLab(), mo(')'), mo('='), mi('a'), mo('+'), mi('b'), mo('\u00B7'), hLab());
      var modelN = row(aLab(), mo('('), hLab(), mo(')'), mo('='), nu(f(a, 1)), mo(b < 0 ? '\u2212' : '+'), nu(f(Math.abs(b), 2)), mo('\u00B7'), hLab());
      var hi = function () { return sub(hLab(), mi('i')); }, Ai = function () { return sub(aLab(), mi('i')); };
      var ls = row(mi('b'), mo('='), frac(
        row(sum(), mo('('), hi(), mo('\u2212'), bar(hLab()), mo(')'), mo('('), Ai(), mo('\u2212'), bar(aLab()), mo(')')),
        row(sum(), sup(row(mo('('), hi(), mo('\u2212'), bar(hLab()), mo(')')), mn('2')))),
        mo(','), mspace(), mi('a'), mo('='), bar(aLab()), mo('\u2212'), mi('b'), mo('\u00B7'), bar(hLab()));
      add(right, mathBox(math(model)), mathBox(math(modelN)), mathBox(math(ls)));
      add(right, mk('p', 'lab-stats-mute lab-stats-small', tx('lvA')));

      add(right, mk('p', null, tx('lvFit')(f(S.sd, 0), S.n)));
      add(right, mk('p', 'lab-stats-mute lab-stats-small', tx('lvQual')));
      var sdM = row(mi('s'), mo('='), M('msqrt', frac(row(sum(), sup(sub(mi('r'), mi('i')), mn('2'))), row(mi('n'), mo('\u2212'), mn('2')))),
        mo('='), M('msqrt', frac(nu(f(S.sse, 0)), nu(String(S.n - 2)))), mo('='), nu(f(S.sd, 1)));
      var r2M = row(sup(mi('R'), mn('2')), mo('='), mn('1'), mo('\u2212'), frac(row(sum(), sup(sub(mi('r'), mi('i')), mn('2'))),
        row(sum(), sup(row(mo('('), Ai(), mo('\u2212'), bar(aLab()), mo(')')), mn('2')))),
        mo('='), mn('1'), mo('\u2212'), frac(nu(f(S.sse, 0)), nu(f(S.sst, 0))), mo('='), nu(f(S.r2, 3)));
      add(right, mathBox(math(sdM)), mathBox(math(r2M)));

      var note = mk('div', 'lab-stats-note');
      add(note, mk('p', null, tx('lvWords')(f(Math.abs(S.b), 0))), mk('p', null, tx('lvCaveat')(f(S.r2, 3))));
      right.appendChild(note);

      drawPlot();
      showReadout();
    }

    function mspace() { var s = document.createElementNS(NS_M, 'mspace'); s.setAttribute('width', '1.5em'); return s; }

    function geom() {
      var w = Math.max(260, plotW || root.clientWidth || 320);
      var narrow = w < 460, h = Math.round(Math.max(280, Math.min(440, w * 0.64)));
      var g = { w: w, h: h, l: narrow ? 50 : 58, r: 12, t: 12, b: 58, narrow: narrow };
      var hs = S.pts.map(function (p) { return p.h; });
      g.x0 = Math.floor(Math.min.apply(null, hs) * 2) / 2 - 0.1;
      g.x1 = Math.ceil(Math.max.apply(null, hs) * 2) / 2 + 0.1;
      g.y0 = 0; g.y1 = 700;
      g.sx = function (v) { return g.l + (v - g.x0) / (g.x1 - g.x0) * (g.w - g.l - g.r); };
      g.sy = function (v) { return g.t + (1 - (v - g.y0) / (g.y1 - g.y0)) * (g.h - g.t - g.b); };
      return g;
    }

    function drawPlot() {
      if (!S || !refs.plot) return;
      var g = geom(), svg, i;
      refs.plot.innerHTML = '';
      refs.g = g;
      svg = sv('svg', { width: g.w, height: g.h, viewBox: '0 0 ' + g.w + ' ' + g.h, 'aria-hidden': 'true', focusable: 'false' }, refs.plot);
      refs.svg = svg;
      // grid and ticks
      var step = g.narrow ? 1 : 0.5, xt = Math.ceil(g.x0 / step) * step, yt;
      for (yt = 0; yt <= 700; yt += (g.h < 340 ? 200 : 100)) {
        sv('line', { x1: g.l, x2: g.w - g.r, y1: g.sy(yt), y2: g.sy(yt), stroke: yt === 0 ? C.axis : C.grid, 'stroke-width': 1 }, svg);
        sv('text', { x: g.l - 8, y: g.sy(yt) + 4, 'text-anchor': 'end' }, svg, String(yt));
      }
      for (; xt <= g.x1; xt += step) {
        sv('line', { x1: g.sx(xt), x2: g.sx(xt), y1: g.sy(0), y2: g.sy(0) + 5, stroke: C.axis }, svg);
        sv('text', { x: g.sx(xt), y: g.sy(0) + 20, 'text-anchor': 'middle' }, svg, f(xt, step === 1 ? 0 : 1));
      }
      sv('text', { x: g.l, y: g.h - 6, style: 'fill:' + C.seaT }, svg, tx('lvFall'));
      sv('text', { x: g.w - g.r, y: g.h - 6, 'text-anchor': 'end', style: 'fill:' + C.seaT }, svg, tx('lvX'));
      sv('text', { x: 0, y: 0, transform: 'translate(13,' + (g.t + (g.h - g.t - g.b) / 2) + ') rotate(-90)', 'text-anchor': 'middle', style: 'fill:' + C.seabedT }, svg, tx('lvY'));
      // fitted line, clipped to the plot
      var hA = function (A) { return (A - S.a) / S.b; };
      var xa = Math.max(g.x0, Math.min(hA(0), hA(700))), xb = Math.min(g.x1, Math.max(hA(0), hA(700)));
      sv('line', { x1: g.sx(xa), y1: g.sy(S.a + S.b * xa), x2: g.sx(xb), y2: g.sy(S.a + S.b * xb), stroke: C.ink, 'stroke-width': 2 }, svg);
      refs.mark = sv('g', {}, svg);
      for (i = 0; i < S.pts.length; i++) {
        var p = S.pts[i];
        if (p.out) sv('circle', { cx: g.sx(p.h), cy: g.sy(p.A), r: 5.5, fill: C.paper, stroke: C.seabed, 'stroke-width': 2 }, svg);
        else sv('circle', { cx: g.sx(p.h), cy: g.sy(p.A), r: 5, fill: C.seabed, stroke: C.paper, 'stroke-width': 1 }, svg);
      }
      refs.mark2 = sv('g', {}, svg);
      svg.addEventListener('pointerdown', function (e) { pick(e, 44); });
      svg.addEventListener('pointermove', function (e) { if (e.pointerType === 'mouse') pick(e, 26); });
      drawMark();
    }

    function pick(e, reach) {
      var box = refs.svg.getBoundingClientRect(), x = e.clientX - box.left, y = e.clientY - box.top, best = -1, bd = reach * reach;
      for (var i = 0; i < S.pts.length; i++) {
        var dx = refs.g.sx(S.pts[i].h) - x, dy = refs.g.sy(S.pts[i].A) - y, d = dx * dx + dy * dy;
        if (d < bd) { bd = d; best = i; }
      }
      if (best >= 0) select(best);
    }

    function select(i) {
      if (i < 0 || i >= S.pts.length) return;
      sel = i;
      drawMark();
      showReadout();
    }

    function drawMark() {
      if (!refs.mark2) return;
      refs.mark2.innerHTML = '';
      if (sel < 0) return;
      var p = S.pts[sel], g = refs.g;
      sv('line', { x1: g.sx(p.h), x2: g.sx(p.h), y1: g.sy(p.A), y2: g.sy(p.fit), stroke: C.ink, 'stroke-width': 2, 'stroke-dasharray': '3 3' }, refs.mark2);
      sv('circle', { cx: g.sx(p.h), cy: g.sy(p.A), r: 11, fill: 'none', stroke: C.ink, 'stroke-width': 2 }, refs.mark2);
    }

    function swatch(color) { var s = mk('i', 'lab-stats-sq'); s.style.background = color; return s; }

    function showReadout() {
      var info = refs.info;
      if (!info) return;
      info.innerHTML = '';
      refs.prev.disabled = sel === 0;
      refs.next.disabled = sel === S.pts.length - 1;
      if (sel < 0) { add(info, mk('p', 'lab-stats-mute', tx('lvHint'))); return; }
      var p = S.pts[sel], dl = mk('dl', 'lab-stats-rows');
      function r(label, color, val, unit) {
        var dt = mk('dt'), dd = mk('dd');
        if (color) dt.appendChild(swatch(color));
        dt.appendChild(document.createTextNode(label));
        add(dd, mk('span', 'lab-stats-num', val), ' ' + unit);
        add(dl, dt, dd);
      }
      r(tx('lvSea'), C.sea, f(p.h, 2), 'm');
      r(tx('lvSeabed'), C.seabed, f(p.A, 1), 'km²');
      r(tx('lvOnLine'), null, f(p.fit, 1), 'km²');
      r(tx('lvOff'), null, f(p.res, 1), 'km²');
      add(info, mk('p', 'lab-stats-year', String(p.year)), dl);
      if (p.out) add(info, mk('p', 'lab-stats-small', tx('lvSuspect')));
    }

    return {
      setLang: function (l) {
        L = norm(l);
        root.setAttribute('lang', L);
        if (S) build();
        if (S && redraw) redraw();
      }
    };
  }

  /* ------------------------------------------------------------------ exhibit 2: the model and its score */
  function makeForest(host, lang) {
    var L = norm(lang), H = null, region = 'coast', refs = {};
    var root = mk('section', 'lab-stats lab-stats-forest');
    root.setAttribute('lang', L);
    root.appendChild(mk('p', 'lab-stats-mute', T[L].loading));
    host.appendChild(root);
    function tx(k) { return T[L][k]; }
    function f(x, d) { return fmt(x, d, L); }

    getJSON(BASE + 'hindcast.json').then(function (d) { H = d; build(); host.dataset.ready = '1'; },
      function () { root.textContent = tx('error'); host.dataset.ready = '1'; });

    function build() {
      root.innerHTML = '';
      root.setAttribute('lang', L);
      refs = {};
      var two = cols(root, 'even'), left = two[0], right = two[1];
      add(right, mk('h4', null, tx('fMethodH')), mk('p', null, tx('fMethod')), mk('p', null, tx('fMono')));

      add(root, mk('h4', null, tx('fInH')));
      var ul = mk('ul', 'lab-stats-groups');
      tx('fGroups').forEach(function (g) {
        var li = mk('li'), inner = mk('ul');
        g[1].forEach(function (s) { inner.appendChild(mk('li', null, s)); });
        add(li, mk('b', null, g[0] + ' (' + g[1].length + ')'), inner);
        ul.appendChild(li);
      });
      root.appendChild(ul);

      var rt = H.retest;
      add(right, mk('h4', null, tx('fPlainH')));
      var note = mk('div', 'lab-stats-note');
      add(note, mk('p', null, tx('fPlain1')), mk('p', null, tx('fPlain2')),
        add(mk('p'), mk('b', null, tx('fPlain3')(rt.tests, rt.cleared))));
      right.appendChild(note);

      add(root, mk('h4', null, tx('fScoreH')));
      var seg = mk('div', 'lab-stats-seg');
      seg.setAttribute('role', 'group');
      seg.setAttribute('aria-label', tx('fWhere'));
      refs.btn = {};
      ['coast', 'absheron', 'kura', 'gizil'].forEach(function (id) {
        var b = mk('button', null, tx('region')[id]);
        b.type = 'button';
        b.setAttribute('aria-pressed', id === region ? 'true' : 'false');
        b.addEventListener('click', function () { region = id; paint(); });
        refs.btn[id] = b;
        seg.appendChild(b);
      });
      root.appendChild(seg);
      refs.score = mk('div');
      refs.score.setAttribute('aria-live', 'polite');
      root.appendChild(refs.score);

      add(left, mk('h4', null, tx('fCmpH')));
      left.appendChild(compare());
      paint();
    }

    function paint() {
      var id, b = refs.btn;
      for (id in b) if (Object.prototype.hasOwnProperty.call(b, id)) b[id].setAttribute('aria-pressed', id === region ? 'true' : 'false');
      var r = H.by_region[region], tp = r.hit_km2, fp = r.false_alarm_km2, fn = r.miss_km2;
      var P = tp / (tp + fp), R = tp / (tp + fn), F1 = 2 * tp / (2 * tp + fp + fn);
      var box = refs.score;
      box.innerHTML = '';
      add(box, mk('p', 'lab-stats-mute lab-stats-small', tx('fLegend') + ' · ' + tx('region')[region]));
      var chips = mk('div', 'lab-stats-chips');
      [[tp, C.hit, tx('fTp'), 'TP'], [fp, C.fa, tx('fFp'), 'FP'], [fn, C.miss, tx('fFn'), 'FN']].forEach(function (c) {
        var d = mk('div', 'lab-stats-chip');
        var sq = mk('i', 'lab-stats-sq');
        sq.style.background = c[1];
        add(d, add(mk('b'), sq, c[3] + ' = ', mk('span', 'lab-stats-num', f(c[0], 1))), mk('span', null, c[2]));
        chips.appendChild(d);
      });
      box.appendChild(chips);
      var trio = mk('div', 'lab-stats-metrics');
      box.appendChild(trio);

      var TP = function () { return mi('TP', 'lab-stats-up'); };
      var FP = function () { return mi('FP', 'lab-stats-up'); };
      var FN = function () { return mi('FN', 'lab-stats-up'); };
      var tpn = function () { return nu(f(tp, 1)); }, fpn = function () { return nu(f(fp, 1)); }, fnn = function () { return nu(f(fn, 1)); };

      function metric(name, desc, sym, num) {
        var d = mk('div', 'lab-stats-metric');
        add(d, mk('h5', null, name), mk('p', 'lab-stats-mute lab-stats-small', desc), mathBox(math(sym)), mathBox(math(num)));
        trio.appendChild(d);
      }
      metric(tx('fP'), tx('fPd'),
        row(mi('P'), mo('='), frac(TP(), row(TP(), mo('+'), FP()))),
        row(mi('P'), mo('='), frac(tpn(), row(tpn(), mo('+'), fpn())), mo('='), nu(f(P, 3))));
      metric(tx('fR'), tx('fRd'),
        row(mi('R'), mo('='), frac(TP(), row(TP(), mo('+'), FN()))),
        row(mi('R'), mo('='), frac(tpn(), row(tpn(), mo('+'), fnn())), mo('='), nu(f(R, 3))));
      metric(tx('fF'), tx('fFd'),
        row(sub(mi('F'), mn('1')), mo('='), frac(row(mn('2'), mi('P'), mi('R')), row(mi('P'), mo('+'), mi('R'))), mo('='),
          frac(row(mn('2'), mo('\u00B7'), TP()), row(mn('2'), mo('\u00B7'), TP(), mo('+'), FP(), mo('+'), FN()))),
        row(sub(mi('F'), mn('1')), mo('='), frac(row(mn('2'), mo('\u00B7'), tpn()),
          row(mn('2'), mo('\u00B7'), tpn(), mo('+'), fpn(), mo('+'), fnn())), mo('='), nu(f(F1, 3))));
    }

    function compare() {
      var base = H.baselines, lo = H.f1_interval[0], hi = H.f1_interval[1];
      var ul = mk('ul', 'lab-stats-cmp'), pass = 0.6;
      var rows = [[tx('fEven'), tx('fEvenD'), base.uniform_retreat_f1, false], [tx('fSlope'), tx('fSlopeD'), base.slope_rule_f1, false],
                  [tx('fModel'), tx('fModelD'), H.f1, true]];
      rows.forEach(function (r, i) {
        var li = mk('li'), track = mk('div', 'lab-stats-track'), fill = mk('div', 'lab-stats-fill' + (r[3] ? ' model' : ''));
        fill.style.width = (r[2] * 100) + '%';
        track.appendChild(fill);
        if (r[3]) {
          var w = mk('div', 'lab-stats-whisk'), a = mk('i'), z = mk('i');
          w.style.left = (lo * 100) + '%'; w.style.width = ((hi - lo) * 100) + '%';
          a.style.left = '0'; z.style.right = '0';
          add(w, a, z);
          track.appendChild(w);
        }
        var line = mk('div', 'lab-stats-pass');
        line.style.left = (pass * 100) + '%';
        track.appendChild(line);
        var head = mk('div');
        add(head, mk('b', null, r[0] + ' '), mk('span', 'lab-stats-val lab-stats-num', f(r[2], 3)));
        if (r[3]) add(head, mk('span', 'lab-stats-mute', '  ' + (L === 'az' ? '95%-lik aralıq ' : '95% range ')), mk('span', 'lab-stats-num lab-stats-nw', f(lo, 3) + '–' + f(hi, 3)));
        add(li, head, mk('div', 'lab-stats-mute lab-stats-small', r[1]), track);
        if (i === 0) {
          var pl = mk('div', 'lab-stats-passl'), sp = mk('span', null, tx('fBar'));
          sp.style.left = (pass * 100) + '%';
          pl.appendChild(sp);
          li.insertBefore(pl, track);
        }
        ul.appendChild(li);
      });
      return ul;
    }

    return { setLang: function (l) { L = norm(l); root.setAttribute('lang', L); if (H) build(); } };
  }

  /* ------------------------------------------------------------------ exhibit 3: the block bootstrap */
  function makeBoot(host, lang) {
    var L = norm(lang), B = null, refs = {}, yours = null, shown = 0, anim = 0, done = false, W = 0, redraw = null, bins = null;
    var root = mk('section', 'lab-stats lab-stats-boot');
    root.setAttribute('lang', L);
    root.appendChild(mk('p', 'lab-stats-mute', T[L].loading));
    host.appendChild(root);
    function tx(k) { return T[L][k]; }
    function f(x, d) { return fmt(x, d, L); }
    var NBIN = 44, STEP = 0.005;

    getJSON(BASE + 'lab/boot.json').then(function (d) {
      B = d;
      var s = d.boot_f1.slice().sort(function (a, b) { return a - b; });
      B.lo = percentile(s, 0.025); B.hi = percentile(s, 0.975);
      B.x0 = Math.floor((s[0] - 0.005) / STEP) * STEP;
      B.x1 = B.x0 + NBIN * STEP;
      if (B.x1 < s[s.length - 1] + 0.005) { B.x1 = Math.ceil((s[s.length - 1] + 0.005) / STEP) * STEP; }
      B.nbin = Math.round((B.x1 - B.x0) / STEP);
      B.pub = binned(d.boot_f1, d.boot_f1.length);
      var mx = 0; B.pub.forEach(function (c) { if (c > mx) mx = c; });
      B.ymax = Math.ceil(mx * 1.4 / 10) * 10;
      build();
      redraw = watchWidth(root, function (w) { W = w; drawAll(); });
      host.dataset.ready = '1';
    }, function () { root.textContent = tx('error'); host.dataset.ready = '1'; });

    function binned(vals, upto, into, from) {
      var c = into || [], i, k;
      if (!into) for (i = 0; i < B.nbin; i++) c.push(0);
      for (i = from || 0; i < upto; i++) {
        k = Math.floor((vals[i] - B.x0) / STEP);
        c[k < 0 ? 0 : k >= B.nbin ? B.nbin - 1 : k]++;
      }
      return c;
    }

    function build() {
      root.innerHTML = '';
      root.setAttribute('lang', L);
      refs = {};
      var two = cols(root, 'right'), left = two[0], right = two[1];
      add(left, mk('p', null, tx('bLede')(f(B.point_f1, 3), B.n_blocks)));

      add(left, mk('h4', null, tx('bWhyH')), mk('p', null, tx('bWhy')));

      add(left, mk('h4', null, tx('bFormH')), mk('p', null, tx('bFormP')(B.n_blocks)));
      var Sg = function () { return sup(mi('S'), mo('*')); };
      var tpM = function () { return sub(mi('TP', 'lab-stats-up'), mi('b')); }, fpM = function () { return sub(mi('FP', 'lab-stats-up'), mi('b')); }, fnM = function () { return sub(mi('FN', 'lab-stats-up'), mi('b')); };
      var under = function () { return M('munder', [mo('\u2211'), row(mi('b'), mo('\u2208'), Sg())]); };
      var fm = row(sup(sub(mi('F'), mn('1')), mo('*')), mo('='), frac(
        row(mn('2'), under(), tpM()),
        row(mn('2'), under(), tpM(), mo('+'), under(), fpM(), mo('+'), under(), fnM())));
      add(left, mathBox(math(fm)));
      add(left, mk('p', 'lab-stats-mute', tx('bFormQ')));

      var run = mk('div', 'lab-stats-run');
      var btn = mk('button', null, yours ? tx('bAgain') : tx('bRun'));
      btn.type = 'button';
      btn.addEventListener('click', start);
      var live = mk('span', 'lab-stats-visually');
      live.setAttribute('aria-live', 'polite');
      add(run, btn, live);
      refs.btn = btn; refs.live = live;
      right.appendChild(run);

      var panels = mk('div', 'lab-stats-panels');
      refs.pub = panel(tx('bPub'), tx('bPubSub'), 'pub');
      refs.you = panel(tx('bYou'), tx('bYouSub'), 'you');
      add(panels, refs.pub.el, refs.you.el);
      right.appendChild(panels);
      add(right, mk('p', 'lab-stats-mute lab-stats-small', tx('bNote')));
      drawAll();
    }

    function panel(title, subtitle, kind) {
      var el = mk('div', 'lab-stats-panel'), chart = mk('div', 'lab-stats-chart'), cap = mk('p', 'lab-stats-cap');
      add(el, mk('h4', null, title), mk('p', 'lab-stats-mute lab-stats-small', subtitle), chart, cap);
      var empty = null;
      if (kind === 'you') { empty = mk('div', 'lab-stats-empty', tx('bEmpty')); chart.appendChild(empty); }
      return { el: el, chart: chart, cap: cap, empty: empty };
    }

    function drawAll() {
      if (!B || !refs.pub) return;
      hist(refs.pub, B.pub, true, C.bar, B.lo, B.hi, tx('bPubName'));
      if (yours) hist(refs.you, bins, done, C.ink, yours.lo, yours.hi, tx('bYouName'));
      else hist(refs.you, null, false, C.ink, 0, 0, tx('bYouName'));
      caps();
    }

    function caps() {
      var p = refs.pub.cap, y = refs.you.cap;
      p.innerHTML = '';
      add(p, tx('bRange') + ' ', mk('span', 'lab-stats-num', f(B.lo, 3) + '–' + f(B.hi, 3)), '; ' + tx('bCentre') + ' ',
        mk('span', 'lab-stats-num', f(B.point_f1, 3)));
      y.innerHTML = '';
      if (!yours) return;
      if (!done) { add(y, mk('span', 'lab-stats-num', tx('bProg')(String(shown)))); return; }
      add(y, tx('bRange') + ' ', mk('span', 'lab-stats-num', f(yours.lo, 3) + '–' + f(yours.hi, 3)));
    }

    function hist(pn, counts, showRange, fill, lo, hi, who) {
      var w = Math.max(240, pn.chart.clientWidth || W || 300), h = w < 420 ? 200 : 230;
      var m = { l: 40, r: 8, t: 36, b: 42 }, iw = w - m.l - m.r, ih = h - m.t - m.b;
      var sx = function (v) { return m.l + (v - B.x0) / (B.x1 - B.x0) * iw; };
      var sy = function (v) { return m.t + ih - Math.min(v, B.ymax) / B.ymax * ih; };
      var old = pn.chart.querySelector('svg');
      if (old) pn.chart.removeChild(old);
      var svg = sv('svg', { width: w, height: h, viewBox: '0 0 ' + w + ' ' + h, role: 'img', 'aria-label': tx('bAria')(who) }, null);
      pn.chart.insertBefore(svg, pn.chart.firstChild);
      var i, t;
      if (showRange) sv('rect', { x: sx(lo), y: m.t, width: sx(hi) - sx(lo), height: ih, fill: C.band }, svg);
      for (i = 0; i <= 2; i++) {
        t = B.ymax / 2 * i;
        sv('line', { x1: m.l, x2: w - m.r, y1: sy(t), y2: sy(t), stroke: i ? C.grid : C.axis }, svg);
        sv('text', { x: m.l - 6, y: sy(t) + 4, 'text-anchor': 'end' }, svg, String(t));
      }
      var xs = w < 420 ? 0.1 : 0.05, xt = Math.ceil(B.x0 / xs - 1e-9) * xs;
      for (; xt <= B.x1 + 1e-9; xt += xs) {
        sv('line', { x1: sx(xt), x2: sx(xt), y1: m.t + ih, y2: m.t + ih + 5, stroke: C.axis }, svg);
        sv('text', { x: sx(xt), y: m.t + ih + 19, 'text-anchor': 'middle' }, svg, f(xt, 2));
      }
      sv('text', { x: m.l + iw / 2, y: h - 6, 'text-anchor': 'middle' }, svg, tx('bX'));
      sv('text', { x: m.l, y: 11 }, svg, tx('bY'));
      if (counts) {
        var bw = iw / B.nbin;
        for (i = 0; i < B.nbin; i++) {
          if (!counts[i]) continue;
          sv('rect', { x: m.l + i * bw + 0.5, y: sy(counts[i]), width: Math.max(1, bw - 1), height: m.t + ih - sy(counts[i]), fill: fill }, svg);
        }
      }
      if (showRange) {
        [[lo, 'end'], [hi, 'start']].forEach(function (e) {
          sv('line', { x1: sx(e[0]), x2: sx(e[0]), y1: m.t - 4, y2: m.t + ih, stroke: C.ink, 'stroke-width': 2 }, svg);
          sv('text', { x: sx(e[0]) + (e[1] === 'end' ? -4 : 4), y: m.t - 8, 'text-anchor': e[1], style: 'fill:' + C.ink }, svg, f(e[0], 3));
        });
      }
      if (pn.empty) pn.empty.style.display = counts ? 'none' : '';
    }

    function start() {
      if (anim) { window.cancelAnimationFrame(anim); anim = 0; }
      var n = B.n_blocks, tp = B.blocks.hit, fp = B.blocks.false_alarm, fn = B.blocks.miss, vals = [], r, j, i, a, b, c;
      for (r = 0; r < B.nboot; r++) {
        a = b = c = 0;
        for (j = 0; j < n; j++) { i = Math.floor(Math.random() * n); a += tp[i]; b += fp[i]; c += fn[i]; }
        vals.push(2 * a / (2 * a + b + c));
      }
      var sorted = vals.slice().sort(function (p, q) { return p - q; });
      yours = { vals: vals, lo: percentile(sorted, 0.025), hi: percentile(sorted, 0.975) };
      bins = binned([], 0); shown = 0; done = false;
      refs.btn.textContent = tx('bAgain');
      var total = vals.length;
      function finish() {
        shown = total; bins = binned(vals, total);
        done = true; anim = 0;
        drawAll();
        refs.live.textContent = tx('bDone') + ' ' + tx('bRange') + ' ' + f(yours.lo, 3) + '–' + f(yours.hi, 3);
      }
      if (REDUCED.matches) { finish(); return; }
      refs.live.textContent = '';
      var t0 = null, dur = 1600;
      function frame(now) {
        if (t0 === null) t0 = now;
        var x = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - x, 2), upto = Math.round(total * e);
        if (x >= 1) { finish(); return; }
        if (upto > shown) { binned(vals, upto, bins, shown); shown = upto; }
        drawAll();
        anim = window.requestAnimationFrame(frame);
      }
      anim = window.requestAnimationFrame(frame);
    }

    return {
      setLang: function (l) {
        L = norm(l);
        root.setAttribute('lang', L);
        if (B) { build(); if (redraw) redraw(); }
      }
    };
  }

  /* ------------------------------------------------------------------ public */
  function expose(make) {
    return function (host, lang) {
      inject();
      return make(host, lang);
    };
  }
  window.LAB_LEVEL = expose(makeLevel);
  window.LAB_FOREST = expose(makeForest);
  window.LAB_BOOT = expose(makeBoot);
})();
