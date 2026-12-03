const { chromium } = require('playwright');
const OUT = process.argv[2];
(async () => {
  const b = await chromium.launch({ channel: 'msedge' });
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  for (const [id, n] of [['ux-fighter',1],['ux-fighter',2],['ux-fighter',3],['ux-mage',4]]) {
    await p.goto('about:blank'); await p.goto(`http://localhost:8150/character/${id}#sheet-${n}`); await p.waitForTimeout(1000);
    await p.screenshot({ path: `${OUT}/after-${id}-${n}.png` });
  }
  await b.close();
})();
