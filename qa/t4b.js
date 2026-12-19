const L = require('./lib'); const { check, sleep, D } = L;
(async () => {
  const b = await L.launch();
  for (const vp of ['desktop', 'phone']) {
    const { ctx, page } = await L.open(b, vp, L.URL + '?region=kura&year=2003&islands=1&lang=en');
    await sleep(1500);
    // example: line count vs boxes in kura 2003 (two boxes; the 2014 ones are gone since only eye-checked islands are boxed)
    console.log(vp, 'kura 2003 line:', await page.textContent('#isl-line'), 'boxes:', await page.locator('.box').count());
    // hover tooltip
    const bx = page.locator('.box').first(); const nb = await page.locator('.box').count();
    if (vp === 'desktop' && nb) {
      const bb = await bx.boundingBox();
      await page.mouse.move(bb.x + bb.width / 2, bb.y + bb.height / 2);
      await sleep(100);
      const tip = await page.evaluate(() => { const t = document.getElementById('box-tip'); return { disp: t.style.display, text: t.textContent }; });
      check('desktop box hover tooltip shows', tip.disp === '' && /First seen \d{4} · .+ in 2003/.test(tip.text), JSON.stringify(tip));
      await page.mouse.move(2, 2); await sleep(100);
      check('desktop tooltip hides on leave', await page.evaluate(() => document.getElementById('box-tip').style.display) === 'none');
    }
    if (vp === 'phone' && nb) {
      const bb = await bx.boundingBox();
      await page.touchscreen.tap(bb.x + bb.width / 2, bb.y + bb.height / 2); await sleep(200);
      const tip = await page.evaluate(() => { const t = document.getElementById('box-tip'); return { disp: t.style.display, text: t.textContent }; });
      console.log('phone tap on box -> tooltip', JSON.stringify(tip));
      const yb = await page.locator('#year').boundingBox(); await page.touchscreen.tap(yb.x + 4, yb.y + yb.height / 2); await sleep(200);   // plain text beside the map (the page corner is the riad.cc link now)
      console.log('phone tap elsewhere -> tooltip display', await page.evaluate(() => document.getElementById('box-tip').style.display));
    }
    // resize test: box rect / layer rect ratio before/after
    // the page pads every island box by a fixed 6 px (PAD in index.html): take the pad off, so the ratios are those of the island itself
    const ratio = () => page.evaluate(() => { const lay = document.getElementById('boxes').getBoundingClientRect(); const bx = document.querySelector('.box'); if (!bx) return null; const q = bx.getBoundingClientRect(); const c = document.getElementById('canvas').getBoundingClientRect(); return [ (q.x - lay.x + 6) / lay.width, (q.y - lay.y + 6) / lay.height, (q.width - 12) / lay.width, lay.width, c.width ]; });
    const r1 = await ratio();
    if (vp === 'desktop') { await page.setViewportSize({ width: 1000, height: 600 }); } else { await page.setViewportSize({ width: 320, height: 640 }); }
    await sleep(500); const r2 = await ratio();
    if (vp === 'desktop') await page.setViewportSize({ width: 1500, height: 900 }); else await page.setViewportSize({ width: 844, height: 390 });
    await sleep(500); const r3 = await ratio();
    const same = r1 && r2 && r3 && [0,1,2].every(i => Math.abs(r1[i]-r2[i]) < 0.004 && Math.abs(r1[i]-r3[i]) < 0.004);
    check(`${vp} box relative position stable across resize`, same, JSON.stringify([r1, r2, r3]));
    await ctx.close();
  }
  await b.close();
  process.exitCode = L.results.some(r => !r.ok) ? 1 : 0;
})();
