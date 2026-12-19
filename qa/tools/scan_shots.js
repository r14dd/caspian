const L = require('../lib');
(async () => { const b = await L.launch();
  const { ctx, page, log } = await L.open(b, 'desktop', L.URL + '?region=kura&view=photo&year=2009&islands=1');
  await page.waitForFunction(() => document.getElementById('stage').classList.contains('code'), null, { timeout: 10000 });
  await L.sleep(900); await page.screenshot({ path: process.argv[2] + '/scan_mid.png' });
  await L.sleep(2500); await page.screenshot({ path: process.argv[2] + '/scan_end.png' });
  console.log(await page.evaluate(() => document.getElementById('readout').textContent), log.console);
  await page.goto(L.URL + '?region=gizil&view=rings&islands=1'); await L.sleep(4500); await page.screenshot({ path: process.argv[2] + '/scan_rings.png' });
  await b.close(); })();
