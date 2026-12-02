// Ports of the Jinja filters the templates leaned on, kept output-identical
// where tests or layout depend on it.
import { marked } from 'marked';

/** Python '%+d': +0, +3, -2 (integers, truncated). */
export function signed(n) {
  const v = Math.trunc(Number(n) || 0);
  return v < 0 ? `-${Math.abs(v)}` : `+${v}`;
}

/** Jinja |int (truncation toward zero). */
export function int(n) {
  return Math.trunc(Number(n) || 0);
}

/** Jinja |capitalize: first letter upper, the rest lower. */
export function capitalize(s) {
  const str = String(s ?? '');
  return str.charAt(0).toUpperCase() + str.slice(1).toLowerCase();
}

/** Jinja |title. */
export function title(s) {
  return String(s ?? '').replace(/\w\S*/g, (w) => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase());
}

/** 's' unless n == 1. */
export function plural(n, suffix = 's') {
  return n === 1 ? '' : suffix;
}

/** campaign_time filter: unix seconds → 'YYYY-MM-DD HH:MM UTC'. */
export function campaignTime(value) {
  const d = new Date(Number(value) * 1000);
  const pad = (x) => String(x).padStart(2, '0');
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())} `
    + `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())} UTC`;
}

/** Python range(n) for {#each}. */
export function range(n) {
  return Array.from({ length: Math.max(0, n | 0) }, (_, i) => i);
}

const mdCache = new Map();
/** Trusted game-data Markdown → HTML (the old |markdown filter). */
export function md(text) {
  if (!text) return '';
  let html = mdCache.get(text);
  if (html === undefined) {
    html = marked.parse(String(text), { async: false, gfm: true });
    mdCache.set(text, html);
  }
  return html;
}
