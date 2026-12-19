const L = require('../lib'); const { sleep, D } = L;
(async () => {
  const b = await L.launch();
  // stale-year proof
  let { ctx, page, cdp } = await L.open(b, 'desktop', L.URL + '?region=coast&year=2026', { cache: false });
  await sleep(2000);
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 120, downloadThroughput: 500 * 1024, uploadThroughput: 100000 });
  await page.click('.tab[data-id="kura"]'); await sleep(150);
  await page.evaluate(() => { const s = document.getElementById('slider'); s.value = 0; s.dispatchEvent(new Event('input', { bubbles: true })); });
  await sleep(100);
  await page.screenshot({ path: D + '/shots/BUG_stale_year_label1990_image2026.png' });
  console.log('stale', await page.evaluate(() => [document.getElementById('year').textContent, document.getElementById('status').textContent]));
  await ctx.close();
  // photo flash proof
  ({ ctx, page, cdp } = await L.open(b, 'desktop', L.URL + '?region=kura&year=2026&view=photo', { cache: false }));
  await sleep(2000);
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 150, downloadThroughput: 300 * 1024, uploadThroughput: 100000 });
  await page.evaluate(() => { const s = document.getElementById('slider'); s.value = 20; s.dispatchEvent(new Event('input', { bubbles: true })); });
  await sleep(200);
  await page.screenshot({ path: D + '/shots/BUG_photo_view_falls_back_to_flat_map_while_loading.png' });
  console.log('flash', await page.evaluate(() => [document.getElementById('year').textContent, document.getElementById('photo').hidden]));
  await ctx.close();
  // phone tooltip
  ({ ctx, page } = await L.open(b, 'phone', L.URL + '?region=kura&year=2014')); await sleep(1500);
  const bb = await page.locator('.box').first().boundingBox();
  await page.touchscreen.tap(bb.x + bb.width / 2, bb.y + bb.height / 2); await sleep(300);
  await page.screenshot({ path: D + '/shots/BUG_phone_tap_island_no_tooltip.png' });
  console.log('tip', await page.evaluate(() => document.getElementById('box-tip').style.display));
  await b.close();
})();
