# Svelte front end — no page reloads

Date: 2026-12-01 · Branch: `svelte-frontend`

## Intent

The user asked for the whole site to be reactive, built with Svelte, so that no
action needs a page reload: "the entire site all actions". They left the approach
open: convert in place, or build a new front end using the existing site and tests
as the requirements. The approach below was chosen during the build.

## Goals

- Every page (index, settings, character sheet, creation wizard, all hosted
  campaign pages) renders in Svelte, and every action (navigation, form posts,
  overlays, rolls) happens without a document reload.
- Server rules stay where they are. The engine, routes, validation, storage,
  hosted revision checks, CSRF and campaign privacy are unchanged; the client
  never re-implements a rule.
- The existing test suite stays the spec. HTML assertions keep running against
  the real Svelte markup.

## Non-goals

- No new features or visual redesign. Components are ports of the Jinja
  templates and their vanilla JS, with the same classes, ids, field names and
  zine styling.
- No client-side routing table or REST API. URLs stay as they were.
- Print, PDF, public share and login stay server-rendered Jinja. The print
  sheet is form-free by design, and shares must stay read-only by structure.

## Design (decided)

**Same URLs, content negotiation.** Each page route builds the same context and
calls `aose.web.spa.page(request, name, context)`. A request with `X-AOSE-SPA: 1`
gets JSON `{page, url, data, session, versions}`; any other request gets an HTML
shell with that payload embedded, so first paint needs no second request.
`Vary: X-AOSE-SPA` and `no-store` stop Back from resurrecting JSON as a document.

**POSTs unchanged.** Routes still mutate and 303. `SpaRedirectMiddleware` turns a
3xx on an app request into `200 {"redirect": location}`, so the client sees the
target, including a `#modal-…` fragment that reopens an overlay (the level-up roll).
It sits outside the session/auth middleware so the auth gate's `/login` redirect
is handled the same way.

**Client cycle** (`frontend/src/lib/state.svelte.js`, `lib/events.js`). Links and
form submits are intercepted at the document. A POST sends `FormData`, follows the
redirect with a GET, and renders the payload. Requests go one at a time through a
queue, so a fast second click carries the revision produced by the first. Hosted
forms get `revision` + `character_identity` from `versions`, which replaces the
old HTML form rewriter. Downloads, print views, share links, static files and
auth pages load natively.

**Reload semantics.** Because the DOM persists, state that a reload used to
reset is reset on purpose. Every payload bumps `app.dataVersion`. Pending picks
are writable `$derived`s keyed on it. Forms with static defaults opt into
`data-reset`. Two forms (hire retainer, spell-source staging) remount under
`{#key}`. After a submit a modal or popover closes, as the reload did. A drawer
stays open on the same tab and scroll, which is better than the reload.

**Test-time SSR.** `tests/conftest.py` sets `AOSE_SSR=1`. `aose/web/ssr.py` keeps
one Node process (`frontend/ssr-server.mjs`) that renders each payload into the
shell. Hydration comment anchors are stripped so regex assertions keep working.
The bundle rebuilds when front-end sources are newer. Production does not SSR.

**Build.** Vite writes `aose/web/static/app/app.{js,css}` (fixed names, since
static is served no-cache) and `frontend/dist-ssr/ssr.js`. Both are gitignored.
The Dockerfile builds the client bundle in a `node:22-slim` stage.

## Builder's calls (made during the build, not by the user)

- Svelte 5 + Vite rather than SvelteKit. SvelteKit would have meant taking over
  routing and the server; this keeps FastAPI as the only server.
- `LevelChoice.remaining` became a `computed_field`, because `jsonable_encoder`
  drops plain properties.
- Wizard Review's save rows read `s.modified`. The old template referenced a
  `s.target` field that does not exist, so those values were blank.
- Two tests that rendered the `_inv_row_actions.html` macro directly now assert
  on the rendered sheet's magic-item modal. `test_web` expects Svelte attribute
  escaping (`&lt;table`; Svelte does not escape `>` in attributes).
- Deleted: every page/partial template except `sheet_print.html`,
  `campaigns/_sheet_gameplay.html`, `auth/login.html` and `base.html`, plus
  `sheet_overlays.js`, `inventory.js`, `companions.js`, `spell_source_add.js`,
  `wizard_cards.js` and `campaigns.js`. CSS files stay; the shell links them.
