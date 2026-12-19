const L = require('./lib'); const { check, sleep } = L;
(async () => {
  const b = await L.launch();
  for (const vp of ['desktop', 'phone']) {
    const { ctx, page, log } = await L.open(b, vp, L.URL + '?year=2014&view=photo');
    let fails = 0, n = 0;
    for (const r of L.data.regions) {
      await page.click(`.tab[data-id="${r.id}"]`);
      for (const view of ['map', 'photo']) {
        await page.click(`[data-view="${view}"]`);
        for (const y of [1990, 1995, 2003, 2014, 2026]) {
          await page.evaluate(y => { const s = document.getElementById('slider'); s.value = y - 1990; s.dispatchEvent(new Event('input', { bubbles: true })); }, y);
          await page.waitForFunction(([v, yy]) => { const st = document.getElementById('stage'); return st.dataset.kind === v && st.dataset.drawnYear === String(yy); }, [view, y], { timeout: 5000 }).catch(() => {});   // the stage reports the kind and year it has drawn
          await sleep(120);
          const s = await page.evaluate(() => {
            // the photo is the #pcv layer and the shoreline overlay the #ocv layer, both the size of the region; the map view hides them
            const q = id => document.getElementById(id), c = q('canvas'), p = q('pcv'), o = q('ocv'), st = q('stage');
            const cr = c.getBoundingClientRect(), pr = p.getBoundingClientRect(), orr = o.getBoundingClientRect();
            const inked = cv => { const dd = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data; for (let i = 3; i < dd.length; i += 4 * 97) if (dd[i]) return true; return false; };
            let nonblank = false; const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; for (let i = 3; i < d.length; i += 4 * 97) if (d[i]) { nonblank = true; break; }
            return { cw: c.width, ch: c.height, cr: [cr.x, cr.y, cr.width, cr.height], photoHidden: getComputedStyle(p).visibility === 'hidden', kind: st.dataset.kind, drawn: st.dataset.drawnYear, pinked: inked(p), oinked: inked(o), pnat: [p.width, p.height], onat: [o.width, o.height], pr: [pr.x, pr.y, pr.width, pr.height], or: [orr.x, orr.y, orr.width, orr.height], ohid: getComputedStyle(o).visibility === 'hidden', year: q('year').textContent, status: q('status').textContent, nonblank, scrollW: document.documentElement.scrollWidth, iw: innerWidth };
          });
          n++;
          const errs = [];
          if (s.year != y) errs.push('year label ' + s.year);
          if (s.cw !== r.width || s.ch !== r.height) errs.push('canvas dims');
          if (s.kind !== view || s.drawn !== String(y)) errs.push('stage shows ' + s.kind + ' ' + s.drawn);
          if (!s.nonblank && view === 'map') errs.push('canvas blank');
          if (Math.abs(s.cr[2] / s.cr[3] - r.width / r.height) > 0.01) errs.push('canvas aspect ' + (s.cr[2] / s.cr[3]).toFixed(3));
          if (view === 'photo') {
            if (s.photoHidden || !s.pinked) errs.push('photo hidden or blank status=' + s.status);
            else {
              if (s.pnat[0] !== r.width || s.pnat[1] !== r.height) errs.push('photo natural ' + s.pnat);
              if (s.onat[0] !== r.width || s.onat[1] !== r.height) errs.push('overlay natural ' + s.onat);
              if (Math.abs(s.pr[2] - (s.cr[2] - 2)) > 1 || Math.abs(s.pr[3] - (s.cr[3] - 2)) > 1 || Math.abs(s.pr[0] - s.cr[0] - 1) > 1.01 || Math.abs(s.pr[1] - s.cr[1] - 1) > 1.01) errs.push('photo rect ' + s.pr.map(Math.round) + ' vs canvas ' + s.cr.map(Math.round));
              if (!s.ohid && (Math.abs(s.or[2] - s.pr[2]) > 0.5 || Math.abs(s.or[3] - s.pr[3]) > 0.5 || Math.abs(s.or[0] - s.pr[0]) > 0.5)) errs.push('overlay rect ' + s.or.map(Math.round));
              if (s.ohid || !s.oinked) errs.push('overlay hidden or blank');
            }
          } else if (!s.photoHidden) errs.push('photo visible in map view');
          if (s.scrollW > s.iw) errs.push('h-scroll ' + s.scrollW + '>' + s.iw);
          if (errs.length) { fails++; console.log(`FAIL ${vp} ${r.id} ${view} ${y}: ${errs.join('; ')}`); }
        }
      }
    }
    check(`${vp} region x view x year grid (${n} combos)`, fails === 0, fails + ' failing combos');
    check(`${vp} grid no 4xx`, log.bad.length === 0, log.bad.join('|'));
    await ctx.close();
  }
  await b.close();
  process.exitCode = L.results.some(r => !r.ok) ? 1 : 0;
})();
