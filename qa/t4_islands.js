const L = require('./lib'); const { check, sleep } = L;
// What the page boxes is islands.json with new === true. The line "In this view: N islands that appeared since 1995" counts those whose centre
// (the middle of the box in their last year) lies in the region; the boxes drawn in a year are those with a box that year touching the region.
const NEW = L.isl.islands.filter(it => it.new === true);
const centre = it => { const ys = Object.keys(it.years).map(Number).sort((a, b) => a - b); const b = it.years[ys[ys.length - 1]].box; return [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]; };
const expectLine = r => NEW.filter(it => { const [cx, cy] = centre(it); return cx >= r.x0 && cx < r.x0 + r.width * r.step && cy >= r.y0 && cy < r.y0 + r.height * r.step; }).length;
const expectBoxes = (r, y) => NEW.filter(it => { const e = it.years[y]; if (!e) return false; const b = e.box; return !((b[2] - r.x0) / r.step < 0 || (b[3] - r.y0) / r.step < 0 || (b[0] - r.x0) / r.step > r.width || (b[1] - r.y0) / r.step > r.height); }).length;
(async () => {
  const b = await L.launch();
  for (const vp of ['desktop', 'phone']) {
    const { ctx, page } = await L.open(b, vp, L.URL + '?year=2026&islands=1&lang=en');
    await sleep(1500);
    const summary = {};
    const issues = [];
    const bad = [];
    for (const r of L.data.regions) {
      await page.click(`.tab[data-id="${r.id}"]`);
      for (let y = 1990; y <= 2026; y++) {
        await page.evaluate(y => { const s = document.getElementById('slider'); s.value = y - 1990; s.dispatchEvent(new Event('input', { bubbles: true })); }, y);
        await page.waitForFunction(yy => document.getElementById('stage').dataset.drawnYear === String(yy), y, { timeout: 5000 }).catch(() => {});
        await sleep(40);
        const s = await page.evaluate(() => {
          const lay = document.getElementById('boxes'), lr = lay.getBoundingClientRect();
          const boxes = [...lay.querySelectorAll('.box')].map(e => { const q = e.getBoundingClientRect(); return [q.x - lr.x, q.y - lr.y, q.width, q.height]; });
          const pills = [...lay.querySelectorAll('.pill')].map(e => { const q = e.getBoundingClientRect(); return [q.x - lr.x, q.y - lr.y, q.width, q.height, e.textContent]; });
          return { line: document.getElementById('isl-line').textContent, nb: boxes.length, boxes, pills, W: lr.width, H: lr.height };
        });
        const m = s.line.match(/: (\d+) islands?/), N = m ? +m[1] : NaN;
        const key = r.id;
        summary[key] = summary[key] || { lineWrong: 0, boxesWrong: 0, years: 0 };
        summary[key].years++;
        if (N !== expectLine(r)) { summary[key].lineWrong++; bad.push(`${vp} ${r.id} ${y}: line "${s.line}", islands.json has ${expectLine(r)}`); }
        if (s.nb !== expectBoxes(r, y)) { summary[key].boxesWrong++; bad.push(`${vp} ${r.id} ${y}: ${s.nb} boxes drawn, islands.json has ${expectBoxes(r, y)}`); }
        // pills overlap/offmap
        for (let i = 0; i < s.pills.length; i++) {
          const p = s.pills[i];
          if (p[0] < -0.5 || p[1] < -0.5 || p[0] + p[2] > s.W + 0.5 || p[1] + p[3] > s.H + 0.5) issues.push(`${vp} ${r.id} ${y} pill ${p[4]} off map ${p.slice(0,4).map(Math.round)} map ${Math.round(s.W)}x${Math.round(s.H)}`);
          for (let j = i + 1; j < s.pills.length; j++) { const q = s.pills[j];
            if (p[0] < q[0] + q[2] && q[0] < p[0] + p[2] && p[1] < q[1] + q[3] && q[1] < p[1] + p[3]) issues.push(`${vp} ${r.id} ${y} pills overlap ${p[4]} / ${q[4]}`); }
        }
      }
    }
    console.log(vp, 'island line and boxes drawn against islands.json, per region:', JSON.stringify(summary));
    const uniq = [...new Set(issues)];
    console.log(vp, 'issues:', uniq.length); uniq.slice(0, 12).forEach(x => console.log('  ' + x));
    check(`${vp} island line count and boxes drawn match islands.json in every region and year`, bad.length === 0, bad.slice(0, 6).join(' | '));
    check(`${vp} island tags stay on the map and clear of each other`, uniq.length === 0, uniq.slice(0, 6).join(' | '));
    await ctx.close();
  }
  await b.close();
  process.exitCode = L.results.some(r => !r.ok) ? 1 : 0;
})();
