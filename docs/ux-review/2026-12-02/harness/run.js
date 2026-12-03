// Sheaf UX test run: Playwright driving the installed Edge against the isolated server.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const BASE = 'http://localhost:8150';
const OUT = process.argv[2];
fs.rmSync(OUT, { recursive: true, force: true });
fs.mkdirSync(OUT, { recursive: true });
const results = [];
const consoleErrors = [];

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const openId = (page) => page.evaluate(() => document.querySelector('.overlay.on')?.id ?? null);
const topSheet = (page) => page.evaluate(() => document.querySelector('.leaf.top')?.id ?? null);
async function settle(page, ms = 450) { await page.waitForLoadState('networkidle').catch(() => {}); await sleep(ms); }
async function closeOverlay(page) { await page.keyboard.press('Escape'); await sleep(300); }
async function gotoSheet(page, id, n = 1) {
  await page.goto('about:blank');
  await page.goto(`${BASE}/character/${id}${n > 1 ? `#sheet-${n}` : ''}`);
  await settle(page, 700);
}
async function clickOpen(page, sel) {
  const el = page.locator(sel).first();
  await el.scrollIntoViewIfNeeded().catch(() => {});
  await el.click();
  await sleep(500);
  return openId(page);
}

async function test(page, id, name, fn) {
  let shot = `${id}.png`;
  let status = 'PASS', note = '';
  try {
    const r = await fn();
    if (r && r.status) { status = r.status; note = r.note || ''; }
    else if (r && r.note) note = r.note;
  } catch (e) {
    status = 'FAIL'; note = String(e.message || e).split('\n')[0].slice(0, 300);
  }
  if (fs.existsSync(path.join(OUT, shot))) shot = `${id}-end.png`;
  try { await page.screenshot({ path: path.join(OUT, shot) }); } catch {}
  results.push({ id, name, status, note, shot });
  console.log(`${status.padEnd(5)} ${id} ${name}${note ? ' — ' + note : ''}`);
}
const expect = (cond, msg) => { if (!cond) throw new Error(msg); };

(async () => {
  const browser = await chromium.launch({ channel: 'msedge' });

  // ───────────────────────── desktop ─────────────────────────
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(`${page.url()} :: ${m.text()}`); });
  page.on('pageerror', (e) => consoleErrors.push(`${page.url()} :: pageerror ${e.message}`));
  page.on('response', (r) => { if (r.status() >= 400) consoleErrors.push(`HTTP ${r.status()} ${r.url()}`); });

  await test(page, 'D01', 'Roster', async () => {
    await page.goto(BASE + '/'); await settle(page);
    const n = await page.locator('.rcard').count();
    const slip = await page.locator('.slip a[href="/wizard/new"]').count() + await page.locator('.slip form[action="/import"]').count();
    expect(n >= 5, `only ${n} cards`); expect(slip === 2, 'slip incomplete');
    return { note: `${n} cards` };
  });

  await test(page, 'D02', 'Roster card opens the sheet', async () => {
    const box = await page.locator('.rcard[data-char="ux-mage"] .char-meta').first().boundingBox();
    await page.mouse.click(box.x + 10, box.y + box.height / 2); await settle(page);
    expect(page.url().endsWith('/character/ux-mage'), `landed on ${page.url()}`);
  });

  await test(page, 'D03', 'Strike from the record (refuse wrong name)', async () => {
    await page.goto(BASE + '/'); await settle(page);
    expect(await clickOpen(page, '.rcard[data-char="ux-bare"] .char-delete') === 'modal-delete-ux-bare', 'modal did not open');
    await page.fill('#modal-delete-ux-bare input[type=text]', 'Wrong');
    await page.click('#modal-delete-ux-bare button[type=submit]'); await sleep(500);
    const still = await openId(page);
    const err = await page.locator('#modal-delete-ux-bare').innerText();
    await page.screenshot({ path: path.join(OUT, 'D03-refused.png') });
    await closeOverlay(page);
    const closed = await openId(page);
    const exists = (await page.request.get(BASE + '/character/ux-bare')).status();
    expect(still === 'modal-delete-ux-bare', 'modal closed on wrong name');
    expect(closed === null, 'Esc did not close');
    expect(exists === 200, 'character was deleted!');
    return { note: /match|wrong|type/i.test(err) ? 'refusal message shown' : 'no visible refusal message' };
  });

  await test(page, 'D04', 'Sheet fits the window', async () => {
    await gotoSheet(page, 'ux-mage');
    const m = await page.evaluate(() => {
      const st = document.querySelector('.stage').getBoundingClientRect();
      const f = document.querySelector('.leaf.top .folio');
      return { pageScroll: document.documentElement.scrollHeight - innerHeight, stageBottom: Math.round(st.bottom), vh: innerHeight,
               clipped: f.scrollHeight - f.clientHeight, k: getComputedStyle(document.querySelector('.sheaf')).getPropertyValue('--k') };
    });
    expect(m.stageBottom <= m.vh + 2, `stage bottom ${m.stageBottom} > ${m.vh}`);
    expect(m.clipped <= 1, `Sheet I clips ${m.clipped}px`);
    return { note: `scale ${m.k}, page scroll ${m.pageScroll}px` };
  });

  await test(page, 'D05', 'Divider tabs shuffle', async () => {
    const seen = [];
    for (const n of [2, 3, 4, 1]) {
      await page.click(`#sheet-${n}-tab`); await sleep(900);
      const s = await page.evaluate(() => ({ top: document.querySelector('.leaf.top')?.id,
        sel: [...document.querySelectorAll('.ltab[aria-selected="true"]')].map((t) => t.id),
        inert: [...document.querySelectorAll('.folio[inert]')].length }));
      seen.push(s.top);
      expect(s.top === `sheet-${n}`, `tab ${n} → top ${s.top}`);
      expect(s.sel.length === 1 && s.sel[0] === `sheet-${n}-tab`, 'aria-selected wrong');
      expect(s.inert === 3, `inert count ${s.inert}`);
      if (n === 3) await page.screenshot({ path: path.join(OUT, 'D05-sheet3.png') });
    }
    return { note: seen.join(' → ') };
  });

  await test(page, 'D06', 'Keyboard ← → stepping', async () => {
    await page.locator('body').click({ position: { x: 5, y: 5 } }).catch(() => {});
    await page.keyboard.press('ArrowRight'); await sleep(900);
    const a = await topSheet(page);
    await page.keyboard.press('ArrowRight'); await sleep(900);
    const b = await topSheet(page);
    await page.keyboard.press('ArrowLeft'); await sleep(900);
    const c = await topSheet(page);
    expect(a === 'sheet-2' && b === 'sheet-3' && c === 'sheet-2', `${a}, ${b}, ${c}`);
  });

  await test(page, 'D07', 'Deep link #sheet-3', async () => {
    await page.goto(BASE + '/'); await settle(page);
    await gotoSheet(page, 'ux-fighter', 3);
    const t = await topSheet(page);
    expect(t === 'sheet-3', `top is ${t}`);
  });

  await test(page, 'D08', 'Level-up seal', async () => {
    await gotoSheet(page, 'ux-fighter');
    const o = await clickOpen(page, '.levelup.live');
    expect(o === 'modal-levelup-fighter', `opened ${o}`);
    await page.screenshot({ path: path.join(OUT, 'D08.png') }); await closeOverlay(page);
  });

  await test(page, 'D09', 'Ability breakdown', async () => {
    const o = await clickOpen(page, '.leaf.top .score');
    expect(o && o.startsWith('modal-ability-'), `opened ${o}`);
    await page.screenshot({ path: path.join(OUT, 'D09.png') });
    await closeOverlay(page); expect(await openId(page) === null, 'Esc did not close');
  });

  await test(page, 'D10', 'HP popover + damage', async () => {
    const trig = page.locator('[data-pop="pop-hp"]').first();
    const before = (await trig.innerText()).replace(/\s+/g, ' ');
    const tb = await trig.boundingBox();
    expect(await clickOpen(page, '[data-pop="pop-hp"]') === 'pop-hp', 'popover not open');
    const pb = await page.locator('#pop-hp').boundingBox();
    await page.screenshot({ path: path.join(OUT, 'D10-open.png') });
    await page.click('#pop-hp form[action$="/hp/damage"] button'); await settle(page, 700);
    const after = (await page.locator('[data-pop="pop-hp"]').first().innerText()).replace(/\s+/g, ' ');
    const top = await topSheet(page);
    expect(before !== after, `HP unchanged (${before})`);
    expect(top === 'sheet-1', `sheet changed to ${top}`);
    const anchored = pb.y >= tb.y + tb.height - 4 || pb.y + pb.height <= tb.y + 4;
    // put the HP back
    if (await openId(page) !== 'pop-hp') await clickOpen(page, '[data-pop="pop-hp"]');
    await page.click('#pop-hp form[action$="/hp/heal"] button'); await settle(page);
    await closeOverlay(page);
    return { note: `"${before}" → "${after}"; ${anchored ? 'anchored at trigger' : 'NOT anchored at trigger'}`, status: anchored ? 'PASS' : 'FAIL' };
  });

  await test(page, 'D11', 'Weapon row → item modal', async () => {
    const o = await clickOpen(page, '.leaf.top [data-modal^="modal-item-equipped-"]');
    expect(o && o.startsWith('modal-item-equipped-'), `opened ${o}`);
    await page.screenshot({ path: path.join(OUT, 'D11.png') }); await closeOverlay(page);
  });

  await test(page, 'D12', 'To-hit matrix', async () => {
    const o = await clickOpen(page, '.leaf.top [data-modal="modal-matrix"]');
    expect(o === 'modal-matrix', `opened ${o}`);
    await page.screenshot({ path: path.join(OUT, 'D12.png') }); await closeOverlay(page);
  });

  await test(page, 'D13', 'Save + AC modals', async () => {
    const a = await clickOpen(page, '.leaf.top .sv'); await closeOverlay(page);
    const b = await clickOpen(page, '.leaf.top [data-modal="modal-ac"]');
    await page.screenshot({ path: path.join(OUT, 'D13.png') }); await closeOverlay(page);
    expect(a && a.startsWith('modal-save-'), `save opened ${a}`); expect(b === 'modal-ac', `AC opened ${b}`);
  });

  await test(page, 'D14', 'Rules in play', async () => {
    const o = await clickOpen(page, '.leaf.top [data-modal="modal-rules"]');
    expect(o === 'modal-rules', `opened ${o}`); await page.screenshot({ path: path.join(OUT, 'D14.png') }); await closeOverlay(page);
  });

  await test(page, 'D15', 'Particulars: feature + notes', async () => {
    await page.click('#sheet-2-tab'); await sleep(900);
    await page.screenshot({ path: path.join(OUT, 'D15-sheet2.png') });
    const a = await clickOpen(page, '.leaf.top [data-modal="modal-feature"]');
    await page.screenshot({ path: path.join(OUT, 'D15-feature.png') }); await closeOverlay(page);
    const b = await clickOpen(page, '.leaf.top .notes-body');
    await closeOverlay(page);
    expect(a === 'modal-feature', `feature opened ${a}`); expect(b === 'modal-notes', `notes opened ${b}`);
  });

  await test(page, 'D16', 'Shop drawer: buy keeps drawer open', async () => {
    await gotoSheet(page, 'ux-fighter', 3);
    const purse = async () => page.evaluate(() => [...document.querySelectorAll('.leaf.top .purse .coin')].map((c) => c.textContent.trim()).join(' '));
    const p0 = await purse();
    expect(await clickOpen(page, '.leaf.top [data-drawer="drawer-equip"]') === 'drawer-equip', 'drawer not open');
    const buy = page.locator('#drawer-equip form[action$="/buy"]').filter({ has: page.locator('input[value="dagger"]') }).locator('button').first();
    await buy.scrollIntoViewIfNeeded(); await buy.click(); await settle(page, 800);
    const p1 = await purse(); const still = await openId(page);
    await page.screenshot({ path: path.join(OUT, 'D16.png') });
    await closeOverlay(page);
    expect(p0 !== p1, `purse unchanged ${p0}`); expect(still === 'drawer-equip', `drawer closed (${still})`);
    return { note: `${p0} → ${p1}` };
  });

  await test(page, 'D17', 'Purse coin modal', async () => {
    const o = await clickOpen(page, '.leaf.top .purse .coin[data-modal]');
    expect(o && o.startsWith('modal-coin-'), `opened ${o}`); await page.screenshot({ path: path.join(OUT, 'D17.png') }); await closeOverlay(page);
  });

  await test(page, 'D18', 'Encumbrance bar', async () => {
    const o = await clickOpen(page, '.leaf.top button.enc');
    expect(o === 'modal-encumbrance', `opened ${o}`); await page.screenshot({ path: path.join(OUT, 'D18.png') }); await closeOverlay(page);
  });

  await test(page, 'D19', 'Retainer mini sheet: HP + stays open', async () => {
    const o = await clickOpen(page, '.leaf.top li[data-kind="retainer"]');
    expect(o && o.startsWith('modal-companion-'), `opened ${o}`);
    const v = async () => page.locator(`#${o} .mstep .trap`).first().innerText();
    const before = await v();
    await page.click(`#${o} .mstep button[value="-1"]`); await settle(page, 700);
    const mid = await v(); const still = await openId(page);
    await page.screenshot({ path: path.join(OUT, 'D19.png') });
    await page.click(`#${o} .mstep button[value="1"]`); await settle(page, 500);
    await closeOverlay(page);
    expect(still === o, `card closed after stepper (${still})`); expect(before !== mid, `HP unchanged ${before}`);
    return { note: `${before.replace(/\s/g, '')} → ${mid.replace(/\s/g, '')}` };
  });

  await test(page, 'D20', 'Animal + vehicle mini sheets', async () => {
    const a = await clickOpen(page, '.leaf.top li[data-kind="animal"]');
    await page.screenshot({ path: path.join(OUT, 'D20-animal.png') }); await closeOverlay(page);
    const nv = await page.locator('.leaf.top li[data-kind="vehicle"]').count();
    let b = null;
    if (nv) { b = await clickOpen(page, '.leaf.top li[data-kind="vehicle"]'); await page.screenshot({ path: path.join(OUT, 'D20-vehicle.png') }); await closeOverlay(page); }
    expect(a && a.startsWith('modal-companion-'), `animal opened ${a}`);
    if (!nv) return { status: 'WARN', note: 'no vehicle row (cart purchase did not seed?)' };
    expect(b && b.startsWith('modal-companion-'), `vehicle opened ${b}`);
  });

  await test(page, 'D21', 'Hire modal', async () => {
    const o = await clickOpen(page, '.leaf.top [data-modal="modal-hire"]');
    expect(o === 'modal-hire', `opened ${o}`);
    expect(await page.locator('#modal-hire form[action$="/retainer/add"]').count() === 1, 'no hire form');
    await page.screenshot({ path: path.join(OUT, 'D21.png') }); await closeOverlay(page);
  });

  await test(page, 'D22', 'Sheet I with many weapons', async () => {
    await gotoSheet(page, 'ux-fighter');
    const m = await page.evaluate(() => {
      const f = document.querySelector('.leaf.top .folio');
      const foot = f.querySelector('.foot').getBoundingClientRect(), fr = f.getBoundingClientRect();
      return { clipped: f.scrollHeight - f.clientHeight, rows: f.querySelectorAll('[data-modal^="modal-item-equipped-"], [data-modal="modal-matrix"]').length, footInside: foot.bottom <= fr.bottom + 1 };
    });
    if (m.clipped > 1 || !m.footInside) return { status: 'FAIL', note: `content overflows the sheet by ${m.clipped}px` };
    return { note: `no overflow (${m.rows} weapon rows/links)` };
  });

  await test(page, 'D23', 'Grimoire', async () => {
    await gotoSheet(page, 'ux-mage');
    const dot = await page.locator('#sheet-4-tab .dot').count();
    await page.click('#sheet-4-tab'); await sleep(900);
    await page.screenshot({ path: path.join(OUT, 'D23-grimoire.png') });
    const a = await clickOpen(page, '.leaf.top .spell-lines li.row [data-modal]');
    await page.screenshot({ path: path.join(OUT, 'D23-spell.png') }); await closeOverlay(page);
    const b = await clickOpen(page, '.leaf.top [data-drawer="drawer-spells"]');
    await page.screenshot({ path: path.join(OUT, 'D23-drawer.png') }); await closeOverlay(page);
    expect(a, 'spell row opened nothing'); expect(b === 'drawer-spells', `drawer ${b}`);
    return { note: dot ? 'unmemorised dot shown' : 'no dot on tab', status: dot ? 'PASS' : 'WARN' };
  });

  await test(page, 'D24', 'Multiclass XP lines', async () => {
    await gotoSheet(page, 'ux-multi');
    const m = await page.evaluate(() => ({ tracks: document.querySelectorAll('.leaf.top .xp-track').length,
      clipped: (() => { const f = document.querySelector('.leaf.top .folio'); return f.scrollHeight - f.clientHeight; })() }));
    expect(m.tracks === 2, `${m.tracks} XP tracks`); expect(m.clipped <= 1, `clips ${m.clipped}px`);
  });

  await test(page, 'D25', 'Race-as-class identity', async () => {
    await gotoSheet(page, 'ux-rac');
    const t = await page.locator('.leaf.top .f4').innerText();
    const n = (t.match(/Dwarf/g) || []).length;
    expect(n === 1, `"Dwarf" appears ${n}× in: ${t.replace(/\s+/g, ' ')}`);
  });

  await test(page, 'D26', 'Bare character empty states', async () => {
    await gotoSheet(page, 'ux-bare', 3);
    const t = await page.locator('.leaf.top').innerText();
    return { note: /none sworn|no company/i.test(t) ? 'empty company reads "none sworn"/"no company yet"' : 'no empty-state wording found' };
  });

  await test(page, 'D27', 'Print render', async () => {
    const r = await page.request.get(BASE + '/character/ux-mage/print');
    const html = (await r.text()).replace(' onload="window.print()"', '');
    await page.setContent(html, { waitUntil: 'load' }); await sleep(500);
    const m = await page.evaluate(() => ({ sheets: [...document.querySelectorAll('.pg')].map((p) => p.dataset.sheet),
      saves: [...document.querySelectorAll('td.num')].length, links: document.querySelectorAll('[href], form').length }));
    await page.screenshot({ path: path.join(OUT, 'D27.png'), fullPage: true });
    expect(m.sheets.join() === 'I,II,III,IV', `sheets ${m.sheets}`); expect(m.links === 0, `${m.links} links/forms`);
    return { note: `sheets ${m.sheets.join(' ')}` };
  });

  let draft = null;
  await test(page, 'D28', 'Wizard tabs + locked seal', async () => {
    await page.goto(BASE + '/wizard/new'); await settle(page);
    draft = page.url().split('/')[4];
    await page.click('form[action$="/rules"] button'); await settle(page);
    await page.click('form[action$="/abilities/roll"] button'); await settle(page);   // roll
    await page.screenshot({ path: path.join(OUT, 'D28-rolled.png') });
    await page.click('form[action$="/abilities"] button[type=submit]'); await settle(page);   // continue
    const s = await page.evaluate(() => ({ tabs: document.querySelectorAll('.wizard-steps li').length,
      seal: document.querySelectorAll('.wizard-steps li.locked .seal').length, links: document.querySelectorAll('.wizard-steps li.done a').length,
      cur: document.querySelector('[aria-current="step"]')?.textContent.trim() }));
    expect(page.url().endsWith('/race'), `at ${page.url()}`);
    return { note: `${s.tabs} tabs, ${s.links} back-links, ${s.seal} sealed, current "${s.cur}"`, status: s.seal ? 'PASS' : 'WARN' };
  });

  await test(page, 'D29', 'Select one: race', async () => {
    const rows = page.locator('.so-opt:not(.disabled)');
    const n = await rows.count(); expect(n > 0, 'no available race (bad roll)');
    const row = rows.first(); const name = (await row.locator('.so-name').innerText()).trim();
    await row.click(); await sleep(300);
    const card = (await page.locator('.so-card h3').innerText()).trim();
    const checked = await row.locator('input').isChecked();
    await page.locator('.select-one').scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(OUT, 'D29-menu.png') });
    await page.click('.step-form button[type=submit]'); await settle(page);
    expect(card === name, `card shows ${card}, row ${name}`); expect(checked, 'row radio not checked');
    expect(page.url().endsWith('/class'), `Next went to ${page.url()}`);
    return { note: `${name} chosen; ${n} races available` };
  });

  await test(page, 'D30', 'Unavailable class reason', async () => {
    const dis = page.locator('.so-opt.disabled');
    const n = await dis.count();
    if (!n) return { status: 'WARN', note: 'no unavailable class for this roll' };
    { const bb = await dis.first().boundingBox(); await page.mouse.click(bb.x + 20, bb.y + bb.height / 2); } await sleep(300);
    const reason = await page.locator('.so-card .so-reason').innerText().catch(() => '');
    const radioDisabled = await dis.first().locator('input').isDisabled();
    const deco = await dis.first().locator('.so-name').evaluate((e) => getComputedStyle(e).textDecorationLine);
    await page.locator('.select-one').scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(OUT, 'D30.png') });
    expect(radioDisabled, 'radio enabled'); expect(reason, 'no reason in card');
    return { note: `${n} unavailable; strike-through: ${deco}`, status: deco.includes('line-through') ? 'PASS' : 'WARN' };
  });

  await test(page, 'D31', 'Rules of the Table', async () => {
    await page.goto(BASE + '/settings'); await settle(page);
    const cb = page.locator('.rules-page input[type=checkbox]:not(:disabled)').first();
    const was = await cb.isChecked();
    await cb.click(); const now = await cb.isChecked();
    const tick = await cb.evaluate((e) => getComputedStyle(e, '::before').transform);
    await page.screenshot({ path: path.join(OUT, 'D31-toggled.png') });
    await cb.click();   // restore
    await page.click('.rules-page button[type=submit]'); await settle(page);
    const saved = await page.locator('text=Settings saved').count();
    await page.screenshot({ path: path.join(OUT, 'D31-saved.png') });
    expect(was !== now, 'checkbox did not toggle'); expect(saved, 'no "Settings saved"');
    return { note: `tick transform when checked: ${tick}` };
  });

  results.push({ id: 'D33', name: 'Share popover', status: 'SKIP', note: 'hosted (sign-in) mode only', shot: null });
  console.log('SKIP  D33 Share popover — hosted only');
  await ctx.close();

  // ───────────────────────── phone ─────────────────────────
  const phone = await browser.newContext({ viewport: { width: 375, height: 812 }, hasTouch: true, isMobile: true, deviceScaleFactor: 2 });
  const p = await phone.newPage();
  p.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(`[phone] ${p.url()} :: ${m.text()}`); });
  p.on('pageerror', (e) => consoleErrors.push(`[phone] ${p.url()} :: pageerror ${e.message}`));

  await test(p, 'P01', 'Phone sheet layout', async () => {
    await gotoSheet(p, 'ux-fighter');
    const m = await p.evaluate(() => {
      const f = document.querySelector('.leaf.top .folio');
      return { sideways: document.documentElement.scrollWidth - innerWidth, scrolls: f.scrollHeight > f.clientHeight && getComputedStyle(f).overflowY,
        rails: getComputedStyle(document.querySelector('.leaf.top .rail')).display, ink: getComputedStyle(document.querySelector('.leaf.top .leafbar')).display };
    });
    expect(m.sideways <= 0, `scrolls sideways by ${m.sideways}px`); expect(m.rails === 'none', 'rails visible');
    return { note: `folio overflow ${m.scrolls}, leaf rail ${m.ink}` };
  });

  await test(p, 'P02', 'Bottom tabs', async () => {
    const r = await p.evaluate(() => [...document.querySelectorAll('.ltab')].map((t) => { const b = t.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.right), Math.round(b.top), Math.round(b.bottom)]; }));
    const inside = r.every(([l, rt, , b]) => l >= 0 && rt <= 375 && b <= 812);
    const overlap = r.slice(1).map((x, i) => r[i][1] - x[0]).filter((d) => d > 0);
    const tops = r.map((x) => x[2]);
    if (!inside) return { status: 'FAIL', note: `tab outside screen ${JSON.stringify(r)}` };
    return { status: overlap.length || Math.max(...tops) - Math.min(...tops) > 4 ? 'WARN' : 'PASS',
      note: `overlaps ${overlap.join(',') || 'none'}px; tops ${tops.join('/')}` };
  });

  await test(p, 'P03', 'Tab tap', async () => {
    await p.tap('#sheet-3-tab'); await sleep(1000);
    expect(await topSheet(p) === 'sheet-3', `top ${await topSheet(p)}`);
  });

  await test(p, 'P04', 'Swipe to next sheet', async () => {
    await p.tap('#sheet-1-tab'); await sleep(1000);
    await p.evaluate(async () => {
      const st = document.querySelector('.stage');
      const t = (x, y) => new Touch({ identifier: 1, target: st, clientX: x, clientY: y });
      st.dispatchEvent(new TouchEvent('touchstart', { touches: [t(300, 400)], changedTouches: [t(300, 400)], bubbles: true }));
      await new Promise((r) => setTimeout(r, 120));
      st.dispatchEvent(new TouchEvent('touchend', { touches: [], changedTouches: [t(80, 410)], bubbles: true }));
    });
    await sleep(1100);
    const t = await topSheet(p);
    expect(t === 'sheet-2', `after swipe top is ${t}`);
  });

  await test(p, 'P05', 'List cap + full-screen list', async () => {
    await p.tap('#sheet-3-tab'); await sleep(1000);
    const more = p.locator('.leaf.top .sa > .more').filter({ visible: true }).first();
    if (!(await more.count())) return { status: 'WARN', note: 'no capped list on Possessions' };
    const label = (await more.innerText()).trim();
    await more.scrollIntoViewIfNeeded(); await p.screenshot({ path: path.join(OUT, 'P05-capped.png') });
    await more.tap(); await sleep(500);
    const r = await p.evaluate(() => { const s = document.querySelector('.sa.open'); if (!s) return null; const b = s.getBoundingClientRect(); return [b.left, b.top, b.width, b.height].map(Math.round); });
    await p.screenshot({ path: path.join(OUT, 'P05-open.png') });
    expect(r, 'did not open');
    await p.tap('.sa.open .seal-x'); await sleep(400);
    const closed = await p.evaluate(() => !document.querySelector('.sa.open'));
    expect(closed, 'seal did not close');
    const full = r[2] >= 370 && r[3] >= 800;
    return { status: full ? 'PASS' : 'WARN', note: `"${label}" → opened at ${r.join(',')} (${full ? 'full screen' : 'fills the sheet, not the screen'})` };
  });

  await test(p, 'P06', 'Modal on phone', async () => {
    await p.tap('#sheet-1-tab'); await sleep(1000);
    await p.locator('.leaf.top .score').first().tap(); await sleep(500);
    const o = await openId(p);
    const b = o && await p.locator(`#${o}`).boundingBox();
    await p.screenshot({ path: path.join(OUT, 'P06.png') });
    await p.tap(`#${o} [data-close]`); await sleep(400);
    expect(o, 'no modal'); expect(await openId(p) === null, 'did not close');
    return { status: b.width >= 360 ? 'PASS' : 'WARN', note: `modal ${Math.round(b.width)}×${Math.round(b.height)}` };
  });

  await test(p, 'P07', 'Plaque ☰ menu', async () => {
    await p.tap('.plaque .menu summary'); await sleep(300);
    const open = await p.evaluate(() => document.querySelector('.plaque .menu').open);
    await p.screenshot({ path: path.join(OUT, 'P07.png') });
    await p.tap('.plaque .menu summary');
    expect(open, 'menu did not open');
  });

  await test(p, 'P08', 'Roster on phone', async () => {
    await p.goto(BASE + '/'); await settle(p);
    const m = await p.evaluate(() => ({ cols: getComputedStyle(document.querySelector('.roster')).gridTemplateColumns.split(' ').length, side: document.documentElement.scrollWidth - innerWidth }));
    expect(m.cols === 1, `${m.cols} columns`); expect(m.side <= 0, `sideways ${m.side}px`);
  });

  await test(p, 'P09', 'Wizard race on phone', async () => {
    await p.goto(`${BASE}/wizard/${draft}/race`); await settle(p);
    const row = p.locator('.so-opt').first();
    await row.scrollIntoViewIfNeeded(); await row.tap(); await sleep(500);
    const o = await openId(p);
    await p.screenshot({ path: path.join(OUT, 'P09.png') });
    expect(o === 'wizard-detail', `opened ${o}`);
    expect(await p.locator('#wizard-detail [data-role="select"]').count() === 1, 'no Select button');
  });

  await phone.close();

  const tab = await browser.newContext({ viewport: { width: 768, height: 1024 }, hasTouch: true });
  const t = await tab.newPage();
  await test(t, 'P10', 'Tablet 768', async () => {
    await gotoSheet(t, 'ux-mage');
    const m = await t.evaluate(() => ({ tr: getComputedStyle(document.querySelector('.stage')).transform, side: document.documentElement.scrollWidth - innerWidth }));
    expect(m.tr === 'none', 'desktop layout at 768'); expect(m.side <= 0, `sideways ${m.side}px`);
  });
  await tab.close();

  results.push({ id: 'D32', name: 'Console errors', status: consoleErrors.length ? 'FAIL' : 'PASS', note: consoleErrors.length ? consoleErrors.slice(0, 8).join(' | ') : 'none', shot: null });
  console.log(`${consoleErrors.length ? 'FAIL' : 'PASS'}  D32 Console errors — ${consoleErrors.length}`);
  fs.writeFileSync(path.join(OUT, 'results.json'), JSON.stringify({ results, consoleErrors }, null, 2));
  await browser.close();
})();
