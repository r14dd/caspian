const L = require('../lib'); const { sleep, D } = L;
(async () => {
  const b = await L.launch();
  const ctx = await b.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 3 });
  const page = await ctx.newPage();
  for (const view of ['map', 'photo']) {
    await page.goto(L.URL + `?region=kura&year=2014&view=${view}`); await sleep(1800);
    const bb = await page.locator('#stage').boundingBox();
    const f = `${D}/shots/crop_kura_2014_${view}.png`;
    await page.screenshot({ path: f, clip: { x: bb.x, y: bb.y + bb.height - 110, width: 150, height: 110 } });
    console.log(f, JSON.stringify(await page.evaluate(() => [...document.querySelectorAll('.box')].map(e => [e.style.left, e.style.top, e.style.width, e.style.height]))));
  }
  await b.close();
})();
