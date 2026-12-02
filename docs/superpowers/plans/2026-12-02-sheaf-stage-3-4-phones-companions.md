# Sheaf Stages 3–4: Phones and Companion Mini Sheets

**Spec:** `docs/superpowers/specs/2026-12-02-sheaf-ux-glowup-design.md` · **Reference:** `docs/redesign/glowup/c5-scrolls.html`

## Stage 3 — phones (≤ 900px)
- `components/sheaf/InkRail.svelte`: shared inked rail (arrows 93px, track pages 0.85, knot drag in scaled px).
- `ScrollArea.svelte` uses InkRail; on phones `capState` (in `lib/sheaf.js`, unit-tested) decides "… n more ☞", which opens the area full-screen with a wax-seal close (Esc too).
- `Sheaf.svelte`: each leaf carries an InkRail `leafbar` over its folio; `--ph` is the plaque bottom.
- `sheet.css` `@media (max-width:900px)`: stage untransformed, folio scrolls, bottom tabs, single column, weapons table trims columns, list caps 6 rows.

## Stage 4 — companion mini sheets
- `CompanyList.svelte` replaces the embedded Companions box: grouped ruled lines, each `data-modal="modal-companion-{id}"`.
- `CompanionSheets.svelte`: one `mini-sheet` overlay per retainer/animal/vehicle with every existing control/route; `data-keep-open` keeps it open across stepper posts (`state.svelte.js` treats it like a drawer).
- `HireRetainer` gains `bare`; `modal-hire` wraps it. `Companions.svelte` removed.

## Tests
`frontend/tests/sheaf-sheet.test.js` (capState); `tests/test_sheaf_sheet.py` (phone CSS, company rows → mini sheets with keep-open and HP routes, hire modal).

## Rulings
- Mini sheets show what the companions payload carries today (no new engine fields) — cheaper; cost if wrong: a later payload addition.
- Keep-open is opt-in per overlay via `data-keep-open`, not a global change — other modals still close on submit.
- Phone list cap is six rows at 31px; rows straddling the cap count as hidden.
