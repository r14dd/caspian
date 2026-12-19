const L = require('../lib'); const { sleep, D } = L;
(async () => {
  const b = await L.launch();
  const { ctx, page } = await L.open(b, 'desktop', L.URL);
  await sleep(1000);
  const out = [];
  for (const [rid, y, view] of [['kura', 2003, 'photo'], ['kura', 2014, 'map'], ['absheron', 2003, 'photo'], ['absheron', 2014, 'photo'], ['kura',2026,'photo'], ['absheron',2026,'map']]) {
    await page.goto(L.URL + `?region=${rid}&year=${y}&view=${view}`); await sleep(1800);
    const n = await page.locator('.box').count(), line = await page.textContent('#isl-line');
    const f = `${D}/shots/isl_${rid}_${y}_${view}.png`;
    await page.locator('#stage').screenshot({ path: f });
    console.log(f, 'boxes', n, line);
  }
  await b.close();
})();
