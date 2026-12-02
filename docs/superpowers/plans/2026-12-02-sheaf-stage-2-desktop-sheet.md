# Sheaf Stage 2 — the desktop sheet (lean plan, executed)

**Spec:** `docs/superpowers/specs/2026-12-02-sheaf-ux-glowup-design.md` §5, §6.1–6.4, §6.6.
**Reference:** `docs/redesign/glowup/c5-scrolls.html`.
**Goal:** replace the zine sheet with the sheaf on desktop (≥ 901px); every overlay id and route keeps working.

## Tasks

1. **Pure helpers** (`frontend/src/lib/sheaf.js`, tests `frontend/tests/sheaf-sheet.test.js`):
   `fitScale(W,H,plaque)` (spec formula, clamp [0.8,1.25]), `stepSheet(ids,top,d)`,
   `sheetFromHash(hash,ids)`, `pileOrder(order,id)`, `toHitRow(thac0)` (desc 9..0 / asc 10..19),
   `encMarks(limits,max)`.
2. **Thresholds from data** — `EncumbranceTable.thresholds` (detailed: band upper limits below
   `MAX_LOAD`; basic: `[]`); test in `tests/test_encumbrance.py`.
3. **Components** — `components/sheaf/Sheaf.svelte` (tabs, shuffle with timeout guard, fit,
   keys, swipe, inert, hash on load), `ScrollArea.svelte` (rail from `railState`),
   `Ribbon.svelte` (`lean`).
4. **Sheets** — `pages/sheet/{Record,Particulars,Possessions,Grimoire}Sheet.svelte`; `Sheet.svelte`
   recomposed; new overlays `pop-share`, `modal-rules`, `modal-wealth`, `modal-levelchoices`.
5. **Delete to the roster** — `components/DeleteCharacter.svelte` on `Index.svelte`
   (`modal-delete-{id}`, typed-name confirmation, same route); removed from `SheetModals`.
6. **Styles** — `aose/web/static/sheaf/sheet.css`, all rules under `.sheaf`; added to
   `spa._STYLESHEETS`; `.page-lay.bare` on the sheet page.
7. **Tests** — `tests/test_sheaf_sheet.py` (3 vs 4 sheets, inert/aria, overlays + triggers,
   seal grey/live, delete on roster, purse, self-hosted sketch, scoped CSS).

## Rulings

- Possessions reuses `InvPane` inside one scroll area (all groups open) rather than a new row
  renderer — keeps every location-aware overlay id; cost: pane heads look like headings, not C5 rows exactly.
- Company embeds the existing `Companions` component until stage 4's mini sheets.
- Weapons table: roll needed = THAC0 − descending AC, unclamped (matches the existing matrix modal).
- No separate "Missile" field: ranged weapons carry their own to-hit row.
- `#sheet-n` is read on load only; shuffles never rewrite the URL (POST re-renders drop hashes anyway).
- A demihuman multiclass shows XP tracks one row each (`.xps.multi`) so three fit.
