// Side-by-side sheet of every English and Azerbaijani page text: node qa/tools/az_review.js (from the repo root) -> out/az_review.html
const fs = require('fs');
const src = fs.readFileSync('site/index.html', 'utf8').split('\n');
const a = src.findIndex(l => /^  var T = \{/.test(l));
let b = a; while (!/^  \};/.test(src[b])) b++;
const azFn = src.slice(src.findIndex(l => /^  function az\(/.test(l)));
let e = 0; while (!/^  \}/.test(azFn[e])) e++;
const nf = (v, d) => typeof v === 'number' ? v.toLocaleString('en-US', { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 }) : String(v);
const dropDigits = v => v % 1 === 0 ? 0 : Math.round(v * 10) === v * 10 ? 1 : 2;
const T = new Function('nf', 'dropDigits', azFn.slice(0, e + 1).join('\n') + '\n' + src.slice(a, b + 1).join('\n') + '\nreturn T;')(nf, dropDigits);
const sample = { h: 3000, c: 640, e: 150, a: 1995, b: 2026, y: 2026, v: 75, n: 15, k: 12, m: 1, d: 1.2, r: 'Kura', f: '0.75', lo: '0.63', hi: '0.74', room: true, one: false, x: 3, born: 2012, area: '1.4 km²', km: 10, res: 60, min: 120, pc: 99.2, s: '825,320', w: '563,929', i: null, d: null, own: true, c: '0.69', water: '17,000', sea: '16,900', other: '100', years: 37, px: '19,480,125', params: '118,913', tiles: '3,330' };
const show = (f, lang) => { if (typeof f === 'string') return f; if (typeof f !== 'function') return JSON.stringify(f);
  const P = Object.assign({}, sample, lang === 'az' ? { r: 'Kür deltası' } : {});
  for (const args of [[P], [2], [0.5], [15, 12, 2026, 37]]) { try { let o = f(...args); if (Array.isArray(o)) o = o.join(' '); if (typeof o === 'string' && !/undefined|NaN|\[object/.test(o)) return o; } catch (_) {} } return '(could not render) ' + String(f).slice(0, 160); };
const rows = [];
const walk = (en, az, pre) => { for (const k of Object.keys(en)) { const x = en[k], y = az ? az[k] : undefined;
  if (x && typeof x === 'object') walk(x, y || {}, pre + k + '.'); else rows.push([pre + k, show(x, 'en'), y === undefined ? '(MISSING)' : show(y, 'az')]); } };
walk(T.en, T.az, '');
// The exhibits under "Methods": their headings live in the page, the rest in each file. All rows from here on are new since the 2026-12-17 approval.
const firstNew = rows.length + 1;
const block = (file, name) => { const L = fs.readFileSync(file, 'utf8').split('\n'); const i = L.findIndex(l => l.startsWith('  var ' + name + ' = {')); let j = i; while (!/^  \};/.test(L[j])) j++;
  const more = L.findIndex((l, k) => k > j && l.startsWith('  /* ---'));   // stats.js adds its longest strings after the object
  if (L[j + 1] && /^  \/\/ exhibit 3 strings/.test(L[j + 1])) j = more - 1;
  return new Function('nf', 'fmt', L.slice(i, j + 1).join('\n') + '\nreturn ' + name + ';')(nf, nf); };
for (const [f, n, pre] of [['site/index.html', 'LAB_T', 'lab.'], ['site/lab/net.js', 'STR', 'net.'], ['site/lab/vote.js', 'T', 'vote.'], ['site/lab/stats.js', 'T', 'stats.'], ['site/lab/whole.js', 'T', 'whole.'], ['site/lab/kura77.js', 'T', 'kura77.']]) { const t = block(f, n); walk(t.en, t.az, pre); }
// Rows added 2026-12-18 with the whole-sea and 1977 exhibits, the outside-check lines and the two credits: none read yet.
const added = rows.map((r, i) => /^(whole|kura77)\.|^lab\.(more|whole\.|kura77\.|checks|credit)/.test(r[0]) ? i + 1 : 0).filter(Boolean);
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
const places = JSON.parse(fs.readFileSync('site/places.json')).places;
const fut = JSON.parse(fs.readFileSync('site/future.json'));
rows.push(['future.json method', fut.method, fut.method_az]);
let h = '<!doctype html><meta charset="utf-8"><title>Azerbaijani review</title><style>body{font:15px/1.45 -apple-system,sans-serif;margin:24px;max-width:1200px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:6px 8px;vertical-align:top;text-align:left}td:first-child{color:#777;font-size:12px;width:130px}th{background:#f3f3f0}h2{margin-top:32px}</style>';
h += '<h1>Azerbaijani text to check</h1><p>' + rows.length + ' page texts and ' + places.length + ' place names. The rows from ' + firstNew + ' on are new. Numbers, years and "Kura" are sample values. Tell me the row and the fix.</p><p>Added 2026-12-18 and not yet read: rows ' + added.join(', ') + '.</p>';
h += '<h2>Page text</h2><table><tr><th>#</th><th>English</th><th>Azerbaijani</th></tr>' + rows.map((r, i) => `<tr><td>${i + 1} ${esc(r[0])}</td><td>${esc(r[1])}</td><td>${esc(r[2])}</td></tr>`).join('') + '</table>';
h += '<h2>Place names (from OpenStreetMap)</h2><table><tr><th>#</th><th>Shown in English</th><th>Shown in Azerbaijani</th></tr>' + places.map((p, i) => `<tr><td>P${i + 1} ${p.kind}${p.measurable ? '' : ' (not listed)'}</td><td>${esc(p.name_en)}</td><td>${esc(p.name_az)}</td></tr>`).join('') + '</table>';
fs.writeFileSync('out/az_review.html', h);
console.log('added rows', added.join(','));
console.log(rows.length, 'rows;', rows.filter(r => /MISSING|could not render/.test(r[1] + r[2])).map(r => r[0]).join(', ') || 'all rendered');
