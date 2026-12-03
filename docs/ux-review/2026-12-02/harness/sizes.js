const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch({ channel: 'msedge' });
  const p = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
  for (const id of ['ux-fighter']) for (const n of [1,2,3]) {
    await p.goto('about:blank'); await p.goto(`http://localhost:8150/character/${id}#sheet-${n}`); await p.waitForTimeout(900);
    const r = await p.evaluate(() => { const k = parseFloat(getComputedStyle(document.querySelector('.sheaf')).getPropertyValue('--k')) || 1; const out = {};
      for (const el of document.querySelectorAll('.leaf.top *')) { if (!el.childNodes.length || ![...el.childNodes].some(c => c.nodeType === 3 && c.textContent.trim())) continue;
        const px = parseFloat(getComputedStyle(el).fontSize) * k; if (el.getBoundingClientRect().width === 0) continue; const key = px < 8 ? '<8' : px < 10 ? '8-10' : px < 12 ? '10-12' : '>=12'; out[key] = (out[key] || 0) + 1;
        if (px < 8) (out.samples = out.samples || new Set()).add(el.textContent.trim().slice(0, 20) + '@' + px.toFixed(1)); }
      out.samples = out.samples ? [...out.samples].slice(0, 12) : []; return { k, ...out }; });
    console.log(id, n, JSON.stringify(r));
  }
  await b.close();
})();
