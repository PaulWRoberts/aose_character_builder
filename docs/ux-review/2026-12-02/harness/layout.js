// usage: node layout.js <outdir>
const { chromium } = require('playwright');
const fs = require('fs');
const out = process.argv[2] || 'layout-after';
fs.mkdirSync(out, { recursive: true });

const measure = () => {
  const folio = document.querySelector('.leaf.top .folio');
  const res = { clip: folio.scrollHeight - folio.clientHeight, sideways: document.documentElement.scrollWidth - document.documentElement.clientWidth, overlaps: [], overflow: [] };
  const textRect = (el) => { const r = document.createRange(); r.selectNodeContents(el); const rs = [...r.getClientRects()].filter(x => x.width > 0); if (!rs.length) return null;
    return { l: Math.min(...rs.map(x => x.left)), r: Math.max(...rs.map(x => x.right)), t: Math.min(...rs.map(x => x.top)), b: Math.max(...rs.map(x => x.bottom)) }; };
  document.querySelectorAll('.leaf.top .abrow').forEach((row) => {
    const name = row.querySelector('.L').textContent.trim();
    const spans = [...row.querySelectorAll('.subs .cap, .subs .num')];
    const rects = spans.map((s) => ({ s, t: textRect(s), box: s.getBoundingClientRect() }));
    for (let i = 0; i < rects.length; i++) {
      const a = rects[i]; if (!a.t) continue;
      // text ink must stay in its own box
      if (a.t.l < a.box.left - 1 || a.t.r > a.box.right + 1 || a.t.t < a.box.top - 1 || a.t.b > a.box.bottom + 1)
        res.overflow.push(`${name}: "${a.s.textContent}" ink ${a.t.l.toFixed(0)}-${a.t.r.toFixed(0)} box ${a.box.left.toFixed(0)}-${a.box.right.toFixed(0)}`);
      for (let j = i + 1; j < rects.length; j++) {
        const b = rects[j]; if (!b.t) continue;
        const ov = Math.min(a.t.r, b.t.r) - Math.max(a.t.l, b.t.l), ovy = Math.min(a.t.b, b.t.b) - Math.max(a.t.t, b.t.t);
        if (ov > 0.5 && ovy > 0.5) res.overlaps.push(`${name}: "${a.s.textContent}" x "${b.s.textContent}"`);
      }
    }
  });
  res.xp = [...document.querySelectorAll('.leaf.top .xp-track')].map((t) => Math.round(t.getBoundingClientRect().height));
  return res;
};

(async () => {
  const b = await chromium.launch({ channel: 'msedge' });
  const desk = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  for (const c of ['ux-multi', 'ux-fighter', 'ux-mage', 'ux-rac']) {
    await desk.goto('about:blank');
    await desk.goto(`http://localhost:8150/character/${c}`); await desk.waitForTimeout(1200);
    console.log('desk', c, JSON.stringify(await desk.evaluate(measure)));
    await desk.screenshot({ path: `${out}/desk-${c}.png` });
  }
  const ph = await (await b.newContext({ viewport: { width: 375, height: 812 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 })).newPage();
  for (const c of ['ux-fighter', 'ux-multi']) {
    await ph.goto('about:blank');
    await ph.goto(`http://localhost:8150/character/${c}`); await ph.waitForTimeout(1200);
    const m = await ph.evaluate(measure); delete m.clip;
    console.log('phone', c, JSON.stringify(m));
    await ph.evaluate(() => { const f = document.querySelector('.leaf.top .folio'); const t = document.querySelector('.leaf.top .xprow'); f.scrollTop = t.offsetTop - 20; });
    await ph.waitForTimeout(200);
    await ph.screenshot({ path: `${out}/phone-${c}-xp.png` });
    await ph.evaluate(() => { const f = document.querySelector('.leaf.top .folio'); const t = document.querySelector('.leaf.top .core'); f.scrollTop = t.offsetTop - 20; });
    await ph.waitForTimeout(200);
    await ph.screenshot({ path: `${out}/phone-${c}-abil.png` });
  }
  await b.close();
})();
