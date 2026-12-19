const L = require('../lib'); const { launch, open, sleep } = L;
(async () => {
  const br = await launch();
  for (const u of ['?region=kura&islands=1&view=map', '?region=kura&islands=1&view=rings&year=2010', '?region=kura&islands=1&view=map&year=2020']) {
  const { page } = await open(br, 'desktop', L.URL + u);
  await sleep(2500);
  console.log(u, await page.evaluate(() => [document.querySelectorAll('#boxes .box').length, document.getElementById('boxes').clientWidth, document.getElementById('boxes').clientHeight, document.getElementById('stage').dataset.kind]));
  }
  await br.close();
})();
