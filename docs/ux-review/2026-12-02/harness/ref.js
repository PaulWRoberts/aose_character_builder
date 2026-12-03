const { chromium } = require('playwright');
const OUT = process.argv[2], REF = 'file:///' + process.argv[3];
(async () => {
  const b = await chromium.launch({ channel: 'msedge' });
  const d = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  await d.goto(REF); await d.waitForTimeout(1500);
  await d.screenshot({ path: OUT + '/ref-desktop-1.png' });
  const tabs = await d.locator('.tab').count(); console.log('tabs', tabs);
  for (let i = 1; i < Math.min(tabs, 4); i++) { await d.locator('.tab').nth(i).click({ force: true }).catch(() => {}); await d.waitForTimeout(900); await d.screenshot({ path: `${OUT}/ref-desktop-${i + 1}.png` }); }
  const p = await (await b.newContext({ viewport: { width: 375, height: 812 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 })).newPage();
  await p.goto(REF); await p.waitForTimeout(1500); await p.screenshot({ path: OUT + '/ref-phone-1.png' });
  await b.close();
})();
