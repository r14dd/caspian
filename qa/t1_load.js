const L = require('./lib'); const { check, sleep } = L;
(async () => {
  const b = await L.launch();
  for (const vp of ['desktop', 'phone']) {
    const t0 = Date.now();
    const ctx = await b.newContext(L.VP[vp]); const page = await ctx.newPage();
    const log = { console: [], bad: [], bytes: 0, reqs: 0, byType: {} };
    page.on('console', m => { if (['error','warning'].includes(m.type())) log.console.push(m.text()); });
    page.on('pageerror', e => log.console.push('pageerror ' + e.message));
    page.on('response', r => { if (r.status() >= 400) log.bad.push(r.status() + ' ' + r.url()); });
    const cdp = await ctx.newCDPSession(page); await cdp.send('Network.enable'); await cdp.send('Network.setCacheDisabled',{cacheDisabled:true});
    cdp.on('Network.loadingFinished', e => { log.bytes += e.encodedDataLength; log.reqs++; });
    await page.addInitScript(() => { window.__t = performance.now(); });
    await page.goto(L.URL);
    // time to first map image drawn: poll canvas non-blank
    const t = await page.evaluate(() => new Promise(res => {
      // The page sets stage.dataset.drawnYear once the picture is painted, on #canvas (map, future, model test) or on #pcv (photo, shorelines).
      // Polling pixels instead makes Chrome warn about repeated readbacks, so wait for that mark and read the pixels once.
      const st = document.getElementById('stage'), cs = ['canvas', 'pcv'].map(id => document.getElementById(id));
      const inked = () => cs.some(c => { const d = c.getContext('2d').getImageData(0, 0, c.width, Math.min(c.height, 50)).data; for (let i = 3; i < d.length; i += 4) if (d[i] !== 0) return true; return false; });
      const chk = () => { if (st.dataset.drawnYear) return res(inked() ? Math.round(performance.now()) : Infinity); setTimeout(chk, 10); };
      chk();
    }));
    check(`${vp} first map image at ${t}ms`, t < 3000, t);
    await sleep(2500);
    const bFirst = log.bytes, rFirst = log.reqs;
    console.log(`${vp} first-load(after 2.5s settle): ${(bFirst/1e6).toFixed(2)} MB, ${rFirst} requests`);
    check(`${vp} no console errors`, log.console.length === 0, log.console.join(' | '));
    check(`${vp} no 4xx`, log.bad.length === 0, log.bad.join(' | '));
    // statuses
    // visit every region in photo view
    await page.click('[data-view="photo"]');
    for (const r of L.data.regions) {
      await page.click(`.tab[data-id="${r.id}"]`);
      await sleep(1500);
    }
    await sleep(2000);
    console.log(`${vp} after all regions photo view: ${(log.bytes/1e6).toFixed(2)} MB, ${log.reqs} requests`);
    check(`${vp} no 4xx after regions`, log.bad.length === 0, log.bad.join(' | '));
    check(`${vp} no console errors after regions`, log.console.length === 0, log.console.join(' | '));
    // status text
    console.log(`${vp} status text: "${await page.textContent('#status')}"`);
    await ctx.close();
  }
  await b.close();
  process.exitCode = L.results.some(r => !r.ok) ? 1 : 0;
})();
