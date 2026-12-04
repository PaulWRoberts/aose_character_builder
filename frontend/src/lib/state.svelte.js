// App state + the whole request cycle. The server owns every rule; the client
// fetches page payloads and posts forms, never page reloads.
//
//   visit(url)            GET url as JSON → render that page (history push)
//   submit(form, button)  POST the form → server 303 → {redirect} → GET target
//
// Requests run one at a time through a queue so a quick second click always
// carries the revision produced by the first (hosted optimistic concurrency).
import { tick } from 'svelte';
import { closeOverlay, dropOrphanOverlay, kindOf, openOverlay, resetOverlay } from './overlay.svelte.js';
import { rollDice } from './dice.svelte.js';

const SPA_HEADERS = { 'X-AOSE-SPA': '1', Accept: 'application/json' };

class AppState {
  page = $state(null);
  data = $state.raw({});
  session = $state.raw({});
  versions = $state.raw({});
  /** current path + search the page was loaded from */
  url = $state('/');
  /** changes only when a different page is shown → remounts the page component */
  pageKey = $state('');
  /** bumps on every payload; pending picks (move/sell/qty) re-derive from it */
  dataVersion = $state(0);
  /** the shown page answered a POST (the address bar still has the form's URL) */
  fromPost = $state(false);
  busy = $state(false);
  toasts = $state([]);
}

export const app = new AppState();

// ── toasts ──────────────────────────────────────────────────────────────────
let toastSeq = 0;
export function toast(text, kind = 'error') {
  const id = ++toastSeq;
  app.toasts = [...app.toasts, { id, text, kind }];
  setTimeout(() => dismissToast(id), kind === 'error' ? 9000 : 4000);
}
export function dismissToast(id) {
  app.toasts = app.toasts.filter((t) => t.id !== id);
}

// ── page state ──────────────────────────────────────────────────────────────
function pathOf(url) {
  return new URL(url, 'http://local').pathname;
}

function apply(payload, url) {
  app.page = payload.page;
  app.data = payload.data ?? {};
  app.session = payload.session ?? {};
  app.versions = payload.versions ?? {};
  app.dataVersion += 1;
  const key = `${payload.page} ${pathOf(url)}`;
  if (key !== app.pageKey) app.pageKey = key;
}

/** Seed from the payload embedded in the shell (browser) or passed to SSR. */
export function init(initial) {
  resetOverlay();
  app.toasts = [];
  app.busy = false;
  const url = typeof window !== 'undefined'
    ? window.location.pathname + window.location.search
    : (initial?.url ?? '/');
  app.url = url;
  app.pageKey = '';
  if (initial) apply(initial, url);
}

export function currentPath() {
  return window.location.pathname + window.location.search;
}

// ── navigation helpers ──────────────────────────────────────────────────────
const NATIVE = [
  /^\/static\//, /^\/login(\/|$)/, /^\/logout$/, /^\/healthz$/,
  /\/export$/, /\/pdf$/, /\/print$/,
];

/** URLs the browser must load itself: downloads, print views, auth. */
export function isNative(url) {
  return NATIVE.some((re) => re.test(url.pathname)) || url.searchParams.get('print') === '1';
}

let chain = Promise.resolve();
function enqueue(task) {
  const run = chain.then(task, task);
  chain = run.catch(() => {});
  return run;
}

async function send(url, init) {
  app.busy = true;
  try {
    return await fetch(url, {
      credentials: 'same-origin',
      ...init,
      headers: { ...SPA_HEADERS, ...(init.headers || {}) },
    });
  } catch {
    toast('Network error — check the connection and try again.');
    return null;
  } finally {
    app.busy = false;
  }
}

function errorText(body, status) {
  const detail = body && body.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc, msg}, …]
    return detail.map((d) => `${(d.loc || []).slice(-1)[0] ?? 'field'}: ${d.msg}`).join('; ');
  }
  return `Request failed (${status}).`;
}

/**
 * history: 'push' | 'replace' | 'pop' (URL already changed by the browser)
 *          | 'none' (a POST answered with a page; keep the current URL)
 */
async function handle(res, ctx) {
  const type = res.headers.get('content-type') || '';
  if (type.includes('application/json')) {
    let body;
    try { body = await res.json(); } catch { body = null; }
    if (body && body.redirect) {
      // The server rolled dice for this action: throw them while the result
      // page loads, and show it only once they have settled.
      const settled = body.dice?.length ? rollDice(body.dice) : ctx.settled;
      return follow(body.redirect, { ...ctx, settled });
    }
    if (body && body.page) {
      if (ctx.settled) await ctx.settled;
      await commit(body, ctx);
      return true;
    }
    toast(errorText(body, res.status));
    return false;
  }
  if (type.includes('text/html') && res.ok) {
    // Not an app page (sign-in, a print view): let the browser take over.
    window.location.assign(res.url);
    return false;
  }
  toast(res.ok ? 'Unexpected response from the server.' : `Server error (${res.status}).`);
  return false;
}

async function follow(location, ctx) {
  const target = new URL(location, window.location.href);
  if (target.origin !== window.location.origin || isNative(target)) {
    window.location.assign(target.href);
    return false;
  }
  const path = target.pathname + target.search;
  const res = await send(path, { method: 'GET' });
  if (!res) return false;
  return handle(res, {
    ...ctx,
    url: path,
    history: path === currentPath() ? 'replace' : 'push',
    hash: target.hash ? decodeURIComponent(target.hash.slice(1)) : null,
  });
}

async function commit(body, ctx) {
  const before = app.pageKey;
  if (ctx.history === 'push' && ctx.url !== currentPath()) window.history.pushState({}, '', ctx.url);
  // same address: keep the entry's state (a retainer view lives in it)
  else if (ctx.history === 'replace') {
    window.history.replaceState(ctx.url === currentPath() ? (window.history.state ?? {}) : {}, '', ctx.url);
  }
  if (ctx.history !== 'none') app.url = ctx.url;
  app.fromPost = ctx.history === 'none';
  apply(body, ctx.history === 'none' ? (body.url ?? app.url) : app.url);
  const changedPage = app.pageKey !== before;
  if (changedPage) {
    closeOverlay({ restoreFocus: false, back: false });
    window.scrollTo(0, 0);
  }
  await tick();
  if (ctx.hash) {
    // e.g. POST …/level-up/fighter/roll → #modal-levelup-fighter stays open
    const panel = document.getElementById(ctx.hash);
    if (panel && panel.classList.contains('overlay')) openOverlay(ctx.hash, kindOf(panel));
  } else if (ctx.submitted && !ctx.submitted.inDrawer) {
    // A finished action closes its modal/popover, as the old reload did;
    // drawers (bulk management) stay open at the same tab and scroll.
    closeOverlay({ restoreFocus: false });
  }
  dropOrphanOverlay();
}

// ── public API ──────────────────────────────────────────────────────────────
export function visit(url, { history = 'push' } = {}) {
  return enqueue(async () => {
    const res = await send(url, { method: 'GET' });
    if (!res) return false;
    return handle(res, { url, history });
  });
}

export function refresh() {
  return visit(currentPath(), { history: 'replace' });
}

function stampVersion(formData, action) {
  const path = new URL(action, window.location.href).pathname;
  const match = path.match(/^\/character\/([^/]+)(?:\/|$)/);
  if (!match || formData.has('revision')) return;
  const version = app.versions[decodeURIComponent(match[1])];
  if (!version) return;
  formData.set('revision', String(version.revision));
  formData.set('character_identity', version.identity);
}

/**
 * Remember a page's in-progress selections (JSON POST → 204) without leaving
 * or re-rendering it. Queued with every other request, so a roll pressed
 * right after a pick sees the pick saved first.
 */
export function savePicks(url, picks) {
  return enqueue(async () => {
    let res;
    try {
      res = await fetch(url, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { ...SPA_HEADERS, 'Content-Type': 'application/json' },
        body: JSON.stringify(picks),
      });
    } catch {
      toast('Network error — your last choice was not saved.');
      return false;
    }
    if (res.ok) return true;
    let body = null;
    try { body = await res.json(); } catch { /* not JSON */ }
    toast(errorText(body, res.status));
    return false;
  });
}

/** …/roll, …/roll-gold, …/skill-roll: actions whose answer is thrown as dice. */
export function isRollAction(action) {
  const last = new URL(action, 'http://local').pathname.split('/').filter(Boolean).pop() || '';
  return /(^|-)roll(-|$)/.test(last);
}

/**
 * A pressed roll button leaves the page until its result is shown, so it can't
 * look pressable (or be pressed again) while the dice tumble. It keeps its
 * space — nothing jumps — and comes back if the result page still has it.
 */
function putAway(button) {
  if (!button) return null;
  const { visibility } = button.style;
  const { disabled } = button;
  button.style.visibility = 'hidden';
  button.disabled = true;
  return () => {
    button.style.visibility = visibility;
    button.disabled = disabled;
  };
}

export function submit(form, submitter = null) {
  const method = (submitter?.getAttribute('formmethod') || form.getAttribute('method') || 'get').toLowerCase();
  const action = submitter?.getAttribute('formaction') || form.getAttribute('action') || currentPath();
  const formData = submitter ? new FormData(form, submitter) : new FormData(form);
  if (method !== 'post') {
    const query = new URLSearchParams(formData).toString();
    return visit(action.split('?')[0] + (query ? `?${query}` : ''));
  }
  // drawers and keep-open cards (companion mini sheets) stay open across their own actions
  const inDrawer = !!form.closest('.overlay.drawer, .overlay[data-keep-open]');
  const restore = isRollAction(action) ? putAway(submitter) : null;
  return enqueue(async () => {
    try {
      stampVersion(formData, action);
      const res = await send(action, { method: 'POST', body: formData });
      if (!res) return false;
      const ok = await handle(res, { url: currentPath(), history: 'none', submitted: { inDrawer } });
      if (ok && form.isConnected && form.hasAttribute('data-reset')) form.reset();
      return ok;
    } finally {
      restore?.();
    }
  });
}
