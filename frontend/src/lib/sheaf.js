// Pure, deterministic helpers for the Sheaf look. SSR-safe: no DOM access.

/** Unsigned 32-bit FNV-1a hash of a string — a stable seed per key. */
export function seedFrom(key) {
  let h = 0x811c9dc5;
  const s = String(key);
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return h >>> 0;
}

/** mulberry32 — the same stream the C5 mockup's tear() used. */
function rng(seed) {
  let s = seed | 0;
  return () => {
    s = (s + 0x6d2b79f5) | 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * A torn-edge CSS polygon(): 4 × (points + 1) vertices, walking
 * top → right → bottom → left, each inset 1…depth px (rarely ×2.6).
 */
export function tornPolygon(seed, { points = 90, depth = 7 } = {}) {
  const r = rng(seed || 1);
  const j = () => ((r() < 0.05 ? depth * 2.6 : depth) * r() + 1).toFixed(1);
  const at = (i) => ((i / points) * 100).toFixed(2);
  const p = [];
  for (let i = 0; i <= points; i++) p.push(`${at(i)}% ${j()}px`);
  for (let i = 0; i <= points; i++) p.push(`calc(100% - ${j()}px) ${at(i)}%`);
  for (let i = points; i >= 0; i--) p.push(`${at(i)}% calc(100% - ${j()}px)`);
  for (let i = points; i >= 0; i--) p.push(`${j()}px ${at(i)}%`);
  return `polygon(${p.join(',')})`;
}

/** A banner's hand-placed tilt: degrees in [-0.4, 0.4], 2 decimals, stable per key. */
export function lean(key) {
  return Math.round((rng(seedFrom(key))() * 0.8 - 0.4) * 100) / 100;
}

/** Ink scroll-rail state for a fixed list area. */
export function railState(scrollTop, scrollHeight, clientHeight) {
  const max = scrollHeight - clientHeight;
  if (!(max > 2)) return { on: false, ratio: 0, above: false, below: false };
  return {
    on: true,
    ratio: Math.min(1, Math.max(0, scrollTop / max)),
    above: scrollTop > 2,
    below: scrollTop < max - 2,
  };
}
