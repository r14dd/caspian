const L = require('./lib'); const { check, sleep } = L;
const SAMPLER = `
window.__hashes = {};
window.__hash = (src) => { const d = src; let h = 0; for (let i = 0; i < d.length; i += 4*37) h = (h*31 + d[i] + d[i+1]*7 + d[i+2]*13) | 0; return h; };
window.__canvasHash = () => { const c = document.getElementById('canvas'); return window.__hash(c.getContext('2d').getImageData(0,0,c.width,c.height).data); };
window.__prep = async (rid, w, h) => { // hash true frames by drawing at canvas size
  window.__hashes = {};
  for (let y = 1990; y <= 2026; y++) {
    const im = new Image(); im.src = 'frames/' + rid + '/' + y + '.png'; await im.decode();
    const c = document.createElement('canvas'); c.width = w; c.height = h; const x = c.getContext('2d'); x.drawImage(im, 0, 0, w, h);
    window.__hashes[window.__hash(x.getImageData(0,0,w,h).data)] = y;
  }
};
`;
(async () => {
  const b = await L.launch();
  for (const vp of ['desktop','phone']) for (const net of ['fast', 'slow']) {
    const { ctx, page, cdp } = await L.open(b, vp, L.URL + '?region=coast&year=2026', { cache: false });
    await sleep(2500);
    const r = L.data.regions[0];
    await page.evaluate(SAMPLER);
    await page.evaluate(([id, w, h]) => window.__prep(id, w, h), [r.id, r.width, r.height]);
    // fresh load of region kura under network condition, then scrub
    if (net === 'slow') await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 120, downloadThroughput: 400 * 1024 / 8 * 8, uploadThroughput: 100000 });
    const rk = L.data.regions[2];
    await page.evaluate(([id, w, h]) => { window.__want = [id, w, h]; }, [rk.id, rk.width, rk.height]);
    // prep for kura needs network: do before throttling instead
    await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
    await page.evaluate(([id, w, h]) => window.__prep(id, w, h), [rk.id, rk.width, rk.height]);
    if (net === 'slow') await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 120, downloadThroughput: 500 * 1024, uploadThroughput: 100000 });
    await page.click('.tab[data-id="kura"]');
    // scrub fast: 37 steps, 25ms apart, 0->36 then random
    const rec = await page.evaluate(async () => {
      const s = document.getElementById('slider'); const out = [];
      const step = v => { s.value = v; s.dispatchEvent(new Event('input', { bubbles: true })); };
      const seq = []; for (let i = 0; i <= 36; i++) seq.push(i); for (let i = 0; i < 25; i++) seq.push(Math.floor(Math.random() * 37));
      for (const v of seq) {
        step(v); await new Promise(r => setTimeout(r, 25));
        const label = +document.getElementById('year').textContent;
        const drawn = window.__hashes[window.__canvasHash()];
        out.push({ label, drawn, status: document.getElementById('status').textContent });
      }
      return out;
    });
    const mism = rec.filter(o => o.drawn !== o.label);
    const blank = rec.filter(o => o.drawn === undefined).length;
    console.log(`${vp}/${net} map scrub: ${mism.length}/${rec.length} samples where drawn year != label (blank/unknown ${blank}); e.g. ${JSON.stringify(mism.slice(0, 2))}`);
    await sleep(net === 'slow' ? 15000 : 1500);
    const fin = await page.evaluate(() => ({ label: +document.getElementById('year').textContent, drawn: window.__hashes[window.__canvasHash()], status: document.getElementById('status').textContent }));
    check(`${vp}/${net} after settle drawn==label`, fin.drawn === fin.label, JSON.stringify(fin));
    await ctx.close();
  }
  await b.close();
  process.exitCode = L.results.some(r => !r.ok) ? 1 : 0;
})();
