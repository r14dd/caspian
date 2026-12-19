const L = require('./lib'); const { check, sleep } = L;
const val = p => p.evaluate(() => ({ v: +document.getElementById('slider').value, y: document.getElementById('year').textContent, url: location.search }));
(async () => {
  const b = await L.launch();
  for (const vp of ['desktop', 'phone']) {
    const { ctx, page, log, cdp } = await L.open(b, vp, L.URL + '?region=kura');
    await sleep(1500);
    const box = await page.locator('#slider').boundingBox();
    // A mouse drag (desktop) / touch drag (phone)
    const seen = new Set();
    page.on('console', () => {});
    await page.exposeFunction('__seen', v => seen.add(v));
    await page.evaluate(() => document.getElementById('slider').addEventListener('input', e => window.__seen(+e.target.value)));
    if (vp === 'desktop') {
      await page.mouse.move(box.x + 2, box.y + box.height / 2); await page.mouse.down();
      await page.mouse.move(box.x + box.width - 1, box.y + box.height / 2, { steps: 60 }); await page.mouse.up();
    } else {
      const y = box.y + box.height / 2;
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: box.x + 8, y }] });
      for (let i = 1; i <= 40; i++) await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: box.x + 8 + (box.width - 9) * i / 40, y: y + (i % 2 ? 6 : -6) }] });
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    }
    await sleep(300);
    let v = await val(page);
    check(`${vp} drag reaches end (value=${v.v}, year=${v.y}, seen ${seen.size} values)`, v.v === 36 && v.y === '2026', JSON.stringify(v));
    // drag back to start
    if (vp === 'desktop') {
      await page.mouse.move(box.x + box.width - 2, box.y + box.height / 2); await page.mouse.down();
      await page.mouse.move(box.x - 40, box.y + box.height / 2, { steps: 30 }); await page.mouse.up();
    } else {
      const y = box.y + box.height / 2;
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: box.x + box.width - 8, y }] });
      for (let i = 1; i <= 40; i++) await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: box.x + box.width - 8 - (box.width) * i / 40, y }] });
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    }
    await sleep(300); v = await val(page);
    check(`${vp} drag back reaches start`, v.v === 0 && v.y === '1990', JSON.stringify(v));
    // keyboard
    await page.focus('#slider');
    await page.keyboard.press('ArrowRight'); await page.keyboard.press('ArrowRight'); v = await val(page);
    check(`${vp} slider ArrowRight x2 -> 1992`, v.y === '1992', v.y);
    await page.keyboard.press('End'); v = await val(page); check(`${vp} End -> 2026`, v.y === '2026', v.y);
    await page.keyboard.press('Home'); v = await val(page); check(`${vp} Home -> 1990`, v.y === '1990', v.y);
    await page.keyboard.press('ArrowLeft'); v = await val(page); check(`${vp} ArrowLeft at 1990 stays`, v.y === '1990', v.y);
    await page.keyboard.press('PageUp'); v = await val(page); console.log(`${vp} PageUp from 1990 -> ${v.y}`);
    // arrow on body (not focused slider)
    await page.evaluate(() => document.activeElement.blur());
    const y0 = +v.y;
    await page.keyboard.press('ArrowRight'); v = await val(page);
    check(`${vp} ArrowRight with no focus advances year`, +v.y === y0 + 1, `${y0} -> ${v.y}`);
    // Arrow on focused tab button
    await page.focus('.tab[data-id="kura"]'); const before = (await val(page)).y;
    await page.keyboard.press('ArrowRight'); v = await val(page);
    console.log(`${vp} arrow on focused region tab: year ${before} -> ${v.y}, region still ${await page.evaluate(()=>document.querySelector('.tab[aria-pressed=true]').textContent)}`);
    // Play to end
    await page.evaluate(() => { const s = document.getElementById('slider'); s.value = 30; s.dispatchEvent(new Event('input', { bubbles: true })); });
    await page.click('#play'); const t0 = Date.now();
    await page.waitForFunction(() => document.getElementById('play').textContent === 'Play', null, { timeout: 15000 }).catch(() => {});
    v = await val(page);
    check(`${vp} Play from 2020 stops at 2026 (${Date.now() - t0}ms), button=Play`, v.y === '2026' && await page.textContent('#play') === 'Play', JSON.stringify(v));
    await page.click('#play'); await sleep(250); v = await val(page);
    console.log(`${vp} Play at end: year after restart ${v.y}, button ${await page.textContent('#play')}`);
    await page.click('#play'); // pause
    // Play and then drag while playing
    // Play+scrub conflict: press play, move slider, check continues from the new position
    await page.evaluate(() => { const s = document.getElementById('slider'); s.value = 5; s.dispatchEvent(new Event('input', { bubbles: true })); });
    await page.click('#play'); await sleep(500);
    await page.evaluate(() => { const s = document.getElementById('slider'); s.value = 20; s.dispatchEvent(new Event('input', { bubbles: true })); });
    await sleep(900); v = await val(page);
    check(`${vp} Play continues from scrubbed position (${v.y})`, +v.y >= 2012 && +v.y <= 2014, v.y);
    await page.click('#play');
    await ctx.close();
  }
  await b.close();
  process.exitCode = L.results.some(r => !r.ok) ? 1 : 0;
})();
