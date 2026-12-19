const L = require('./lib'); const { check, sleep, D } = L;
(async () => {
  const b = await L.launch();
  for (const [vp, q] of [['phone', '?region=kura&year=2014&view=photo'], ['phone', '?region=coast'], ['phone', '?mode=future&step=3'], ['desktop', '?region=coast']]) {
    const { ctx, page } = await L.open(b, vp, L.URL + q); await sleep(1500);
    const r = await page.evaluate(() => {
      const vis = e => { const s = getComputedStyle(e), r = e.getBoundingClientRect(); return s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0; };
      const targets = [...document.querySelectorAll('button, input, label, a, [role=tab], svg[role=img]')].filter(vis).filter(e => !(e.tagName === 'svg' )).map(e => { const r = e.getBoundingClientRect(); const lab = e.tagName === 'INPUT' && e.labels && e.labels[0] ? e.labels[0].getBoundingClientRect() : r; return { t: (e.textContent || e.id || e.type).trim().slice(0, 18), w: Math.round(r.width), h: Math.round(r.height), lw: Math.round(lab.width), lh: Math.round(lab.height) }; });
      const small = []; const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
      while ((n = walker.nextNode())) { if (!n.textContent.trim()) continue; const e = n.parentElement; if (!vis(e)) continue; const fs = parseFloat(getComputedStyle(e).fontSize); if (fs < 12) small.push(e.className + ':' + fs + ':' + n.textContent.trim().slice(0, 20)); }
      const svgText = [...document.querySelectorAll('svg text')].filter(vis).map(t => parseFloat(getComputedStyle(t).fontSize));
      const c = document.getElementById('canvas').getBoundingClientRect(), sl = document.getElementById('slider').getBoundingClientRect();
      return { sw: document.documentElement.scrollWidth, iw: innerWidth, bsw: document.body.scrollWidth, targets, small: [...new Set(small)].slice(0, 8), svgMin: Math.min(...svgText), canvas: [Math.round(c.x), Math.round(c.y), Math.round(c.width), Math.round(c.height)], slider: [Math.round(sl.x), Math.round(sl.width), Math.round(sl.height)], ih: innerHeight, docH: document.documentElement.scrollHeight };
    });
    console.log(`== ${vp} ${q}: scrollWidth ${r.sw} vs viewport ${r.iw}; canvas x,y,w,h ${r.canvas} (viewport h ${r.ih}, page h ${r.docH}); slider x,w,h ${r.slider}; svg text min ${r.svgMin}px`);
    const small = r.targets.filter(t => (t.h < 44 || t.w < 44) && (t.lh < 44 || t.lw < 44));
    console.log('   tap targets <44 (' + small.length + '/' + r.targets.length + '): ' + small.map(t => `${t.t}[${t.w}x${t.h}${t.lw !== t.w || t.lh !== t.h ? ' label ' + t.lw + 'x' + t.lh : ''}]`).join(', '));
    console.log('   text <12px:', r.small.join(' | ') || 'none');
    if (vp === 'phone' && q.includes('kura')) await page.screenshot({ path: D + '/shots/phone_kura_photo_full.png', fullPage: true });
    if (vp === 'phone' && q === '?region=coast') await page.screenshot({ path: D + '/shots/phone_coast_full.png', fullPage: true });
    await ctx.close();
  }
  await b.close();
  process.exitCode = L.results.some(r => !r.ok) ? 1 : 0;
})();
