import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fitScale, stepSheet, sheetFromHash, pileOrder, toHitRow, encMarks } from '../src/lib/sheaf.js';

test('fitScale follows the spec formula and clamps to [0.8, 1.25]', () => {
  // k = min((W - 40) / 1180, (H - plaque - 34) / 890)
  assert.equal(fitScale(1220, 2000, 60), 1);
  assert.equal(fitScale(5000, 890 + 60 + 34, 60), 1);
  assert.equal(fitScale(5000, 5000, 60), 1.25);
  assert.equal(fitScale(600, 600, 60), 0.8);
  const k = fitScale(1440, 900, 60);
  assert.ok(Math.abs(k - (900 - 60 - 34) / 890) < 1e-9);
});

test('stepSheet walks sheets in order, not pile order, and stops at the ends', () => {
  const ids = ['s1', 's2', 's3', 's4'];
  assert.equal(stepSheet(ids, 's1', 1), 's2');
  assert.equal(stepSheet(ids, 's3', -1), 's2');
  assert.equal(stepSheet(ids, 's4', 1), null);
  assert.equal(stepSheet(ids, 's1', -1), null);
});

test('sheetFromHash reads #sheet-n within range only', () => {
  const ids = ['s1', 's2', 's3'];
  assert.equal(sheetFromHash('#sheet-2', ids), 's2');
  assert.equal(sheetFromHash('#sheet-3', ids), 's3');
  assert.equal(sheetFromHash('#sheet-4', ids), null);
  assert.equal(sheetFromHash('#sheet-0', ids), null);
  assert.equal(sheetFromHash('', ids), null);
  assert.equal(sheetFromHash('#nope', ids), null);
});

test('pileOrder lifts the chosen sheet and keeps the rest in their pile order', () => {
  assert.deepEqual(pileOrder(['s1', 's2', 's3', 's4'], 's3'), ['s3', 's1', 's2', 's4']);
  assert.deepEqual(pileOrder(['s3', 's1', 's2'], 's2'), ['s2', 's3', 's1']);
  assert.deepEqual(pileOrder(['s1', 's2'], 'zz'), ['s1', 's2']);
});

test('toHitRow gives the roll needed against descending AC 9..0 (= ascending 10..19)', () => {
  const row = toHitRow(19);
  assert.deepEqual(row.map((c) => c.desc), [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]);
  assert.deepEqual(row.map((c) => c.asc), [10, 11, 12, 13, 14, 15, 16, 17, 18, 19]);
  assert.deepEqual(row.map((c) => c.roll), [10, 11, 12, 13, 14, 15, 16, 17, 18, 19]);
  assert.equal(toHitRow(17)[0].roll, 8);
});

test('encMarks places thresholds as percentages of the maximum load', () => {
  const marks = encMarks([400, 600, 800, 1600], 1600);
  assert.deepEqual(marks.map((m) => m.pct), [25, 37.5, 50, 100]);
  assert.deepEqual(encMarks([], 1600), []);
  assert.deepEqual(encMarks([400], 0), []);
});

test('capState caps a phone list at its clip and counts the rows hidden below it', async () => {
  const { capState } = await import('../src/lib/sheaf.js');
  // content fits: no cap
  assert.deepEqual(capState(180, 186, [0, 31, 62], 186), { capped: false, hidden: 0 });
  // 9 rows of 31px starting at 0, clipped at 186 (6 rows): 3 hidden
  const rows = Array.from({ length: 9 }, (_, i) => i * 31);
  assert.deepEqual(capState(279, 186, rows, 186), { capped: true, hidden: 3 });
  // a row straddling the clip counts as hidden
  assert.deepEqual(capState(300, 186, [0, 170, 200], 186), { capped: true, hidden: 2 });
});
