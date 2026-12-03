const { chromium } = require('playwright');
const OUT = process.argv[2];
(async () => {
  const b = await chromium.launch({ channel: 'msedge' });
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  const probe = async (label, sel) => {
    const el = p.locator(sel).first();
    if (!(await el.count())) { console.log('MISSING', label, sel); return; }
    const read = () => el.evaluate((e) => { const s = getComputedStyle(e); const g = e.querySelector('.gem'); const ga = g && getComputedStyle(g, '::after');
      return `bg=${s.backgroundColor} color=${s.color} shadow=${s.boxShadow.slice(0,40)} filter=${s.filter}` + (ga ? ` gem=${ga.boxShadow.slice(0,30)}` : ''); });
    const before = await read(); await el.hover(); await p.waitForTimeout(250); const after = await read();
    console.log(`${label}\n   off: ${before}\n   on:  ${after}`);
    await el.screenshot({ path: `${OUT}/hover-${label}.png` }).catch(() => {});
    await p.mouse.move(2, 2);
  };
  await p.goto('http://localhost:8150/character/ux-fighter'); await p.waitForTimeout(900);
  for (const [l, s] of [['save', '.leaf.top .sv'], ['ability', '.leaf.top .score'], ['levelup', '.leaf.top .levelup.live'], ['hp', '.leaf.top .hpw'], ['ac', '.leaf.top .acw'],
    ['weapon', '.leaf.top .weap tr.w'], ['rules', '.leaf.top [data-modal="modal-rules"]'], ['print-mini', '.leaf.top .mini'], ['plaque-btn', '.plaque .gbtn, .plaque a'], ['tab', '.leaf:not(.top) .ltab'], ['hot', '.leaf.top .hot']]) await probe(l, s);
  await p.goto('about:blank'); await p.goto('http://localhost:8150/character/ux-fighter#sheet-3'); await p.waitForTimeout(900);
  for (const [l, s] of [['coin', '.leaf.top button.coin'], ['company', '.leaf.top li[data-kind="retainer"]'], ['inv', '.leaf.top .inv-list li.clickable'], ['enc', '.leaf.top button.enc'], ['shop', '.leaf.top [data-drawer="drawer-equip"]']]) await probe(l, s);
  await p.goto('http://localhost:8150/'); await p.waitForTimeout(600);
  for (const [l, s] of [['roster-card', '.rcard .rname'], ['new-char', '.slip .gbtn'], ['roster-export', '.rcard .mini']]) await probe(l, s);
  await b.close();
})();
