const L = require('./lib'); const { sleep, D } = L;
(async () => {
  const b = await L.launch();
  for (const [w, h] of [[1280, 300], [820, 600], [819, 600], [844, 390], [1920, 1080], [320, 568], [1280,720]]) {
    const ctx = await b.newContext({ viewport: { width: w, height: h } }); const p = await ctx.newPage();
    for (const q of ['?region=absheron&year=2014&view=photo', '?region=coast&year=2014']) {
      await p.goto(L.URL + q); await sleep(1200);
      const r = await p.evaluate(() => { const c = document.getElementById('canvas').getBoundingClientRect(), pn = document.getElementById('panel'); const ph = document.getElementById('pcv').getBoundingClientRect(); const lay = document.getElementById('boxes').getBoundingClientRect(); return { canvas: [Math.round(c.width), Math.round(c.height)], photoMatch: Math.abs(ph.width - (c.width - 2)) < 1.5 && Math.abs(ph.height - (c.height - 2)) < 1.5, layerMatch: Math.abs(lay.width-(c.width-2))<1.5, sw: document.documentElement.scrollWidth, sh: document.documentElement.scrollHeight, panelScroll: pn.scrollHeight > pn.clientHeight + 1, panelH: pn.clientHeight, panelSH: pn.scrollHeight, canvasBottom: Math.round(c.bottom) }; });
      console.log(`${w}x${h} ${q.slice(8, 16)}`, JSON.stringify(r));
    }
    await ctx.close();
  }
  await b.close();
  process.exitCode = L.results.some(r => !r.ok) ? 1 : 0;
})();
