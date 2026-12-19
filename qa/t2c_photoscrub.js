const L = require('./lib'); const { check, sleep } = L;
(async () => {
  const b = await L.launch();
  for (const vp of ['desktop']) for (const net of ['fast', 'slow']) {
    const { ctx, page, cdp } = await L.open(b, vp, L.URL + '?region=kura&year=2026&view=photo', { cache: false });
    await sleep(2500);
    if (net === 'slow') await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 100, downloadThroughput: 1000 * 1024, uploadThroughput: 100000 });
    const rec = await page.evaluate(async () => {
      const s = document.getElementById('slider'), st = document.getElementById('stage'); const out = [];
      // the photo is drawn on #pcv and the shoreline overlay on #ocv; drawnYear says which year the stage shows
      const inked = id => { const c = document.getElementById(id), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; for (let i = 3; i < d.length; i += 4 * 97) if (d[i]) return true; return false; };
      const step = v => { s.value = v; s.dispatchEvent(new Event('input', { bubbles: true })); };
      for (let i = 36; i >= 0; i--) {
        step(i); await new Promise(r => setTimeout(r, 80));
        out.push({ label: +document.getElementById('year').textContent, drawn: st.dataset.drawnYear, blank: !inked('pcv'), ohidden: !inked('ocv') });
      }
      return out;
    });
    const hid = rec.filter(r => r.blank).length, wrong = rec.filter(r => !r.blank && +r.drawn !== r.label).length, ohid = rec.filter(r=>r.ohidden).length;
    console.log(`${vp}/${net} photo scrub 37 steps@80ms: photo blank ${hid}/37; shown but different year ${wrong}/37; overlay blank ${ohid}/37`);
    check(`${vp}/${net} photo scrub: label matches the year on the stage in all 37 samples`, wrong === 0, JSON.stringify(rec.filter(r => !r.blank && +r.drawn !== r.label).slice(0, 3)));
    await sleep(net==='slow'?6000:1500);
    const fin = await page.evaluate(() => { const inked = id => { const c = document.getElementById(id), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; for (let i = 3; i < d.length; i += 4 * 97) if (d[i]) return true; return false; };
      return { label: document.getElementById('year').textContent, drawn: document.getElementById('stage').dataset.drawnYear, photo: inked('pcv'), overlay: inked('ocv') }; });
    console.log(net, JSON.stringify(fin));
    check(`${vp}/${net} photo scrub: after settle photo and shoreline are drawn for the label year`, fin.drawn === fin.label && fin.photo && fin.overlay, JSON.stringify(fin));
    await ctx.close();
  }
  await b.close();
  process.exitCode = L.results.some(r => !r.ok) ? 1 : 0;
})();
