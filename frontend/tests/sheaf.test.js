import { test } from 'node:test';
import assert from 'node:assert/strict';
import { seedFrom, tornPolygon, lean, railState } from '../src/lib/sheaf.js';

test('seedFrom is stable and distinguishes keys', () => {
  assert.equal(seedFrom('s1'), seedFrom('s1'));
  assert.notEqual(seedFrom('s1'), seedFrom('s2'));
  assert.ok(Number.isInteger(seedFrom('x')) && seedFrom('x') >= 0);
});

test('tornPolygon is deterministic with 4*(n+1) vertices inside the tear depth', () => {
  const a = tornPolygon(42), b = tornPolygon(42);
  assert.equal(a, b);
  assert.notEqual(a, tornPolygon(43));
  assert.ok(a.startsWith('polygon(') && a.endsWith(')'));
  assert.equal(a.slice(8, -1).split(',').length, 4 * 91);
  const px = [...a.matchAll(/(\d+(?:\.\d+)?)px/g)].map((m) => +m[1]);
  assert.equal(px.length, 4 * 91);
  assert.ok(px.every((d) => d >= 1 && d <= 7 * 2.6 + 1));
});

test('tornPolygon honours points and depth', () => {
  const p = tornPolygon(7, { points: 10, depth: 2 });
  assert.equal(p.slice(8, -1).split(',').length, 4 * 11);
  const px = [...p.matchAll(/(\d+(?:\.\d+)?)px/g)].map((m) => +m[1]);
  assert.ok(px.every((d) => d >= 1 && d <= 2 * 2.6 + 1));
});

test('lean stays within ±0.4deg and is stable', () => {
  const seen = new Set();
  for (const k of ['Equipment', 'Treasure', 'Company', 'Spells', 'Notes', 'Coins']) {
    const v = lean(k);
    assert.ok(v >= -0.4 && v <= 0.4, `${k} → ${v}`);
    assert.equal(v, lean(k));
    assert.equal(v, Math.round(v * 100) / 100);
    seen.add(v);
  }
  assert.ok(seen.size > 1);
});

test('railState reports overflow and edges', () => {
  assert.deepEqual(railState(0, 300, 300), { on: false, ratio: 0, above: false, below: false });
  assert.deepEqual(railState(0, 301, 300), { on: false, ratio: 0, above: false, below: false });
  assert.deepEqual(railState(0, 600, 300), { on: true, ratio: 0, above: false, below: true });
  assert.deepEqual(railState(150, 600, 300), { on: true, ratio: 0.5, above: true, below: true });
  assert.deepEqual(railState(300, 600, 300), { on: true, ratio: 1, above: true, below: false });
  assert.deepEqual(railState(400, 600, 300), { on: true, ratio: 1, above: true, below: false });
});
