# Sheaf Stage 5: Roster, Wizard, Settings, Login, Not Found

**Spec:** `docs/superpowers/specs/2026-12-02-sheaf-ux-glowup-design.md` §7.1–7.3, 7.5, 7.6

## Tasks
1. `aose/web/static/sheaf/pages.css` (linked from `spa.py` and `base.html`): `.leafpage` furniture, desk headings, roster cards, wizard tabs, Select-one menu, ink checkboxes, lost/login cards, phone rules. Global `.mini` moves to `parts.css`.
2. Roster (`Index.svelte`): bare desk; slip with New Character + Import; `li.rcard[data-char]` small sheaf (two leaves beneath, torn top card, whole card opens the sheet); Export / Share with players / Strike from the record as gem actions.
3. Wizard: strip header; `ol.wizard-steps` keeps `li.{state}` (tests key on it), faces become tabs with roman numerals; locked steps carry a seal; cancel is a danger gem.
4. `CardGrid.svelte` → `SelectOne.svelte`: list + detail card; phone modal `#wizard-detail` kept.
5. Settings → "Rules of the Table"; NotFound → torn card; login → torn card with Google's button.

## Tests
`tests/test_sheaf_pages.py` (roster card + slip, tabs, Select one, unavailable reason, settings, CSS hygiene, login card).

## Rulings
- Server 404s stay FastAPI's default; the not-found card restyles `NotFound.svelte` (unknown page payloads) — adding an HTML 404 handler would change API responses for fetch clients. Cost if wrong: raw 404s still show JSON.
- Multiclass menus disable remaining rows at the cap instead of collapsing the grid.
- Upcoming wizard tabs keep their labels in the DOM (transparent ink) so screen readers and existing tests still read them; on phones the labels are dropped.
- Settings keeps "Ruleset Settings" as the strip's subtitle.
