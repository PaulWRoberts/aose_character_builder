# Sheaf Stage 6: Campaign Ledger Sheets, Read-only Render, Print

**Spec:** `docs/superpowers/specs/2026-12-02-sheaf-ux-glowup-design.md` §6.7, §7.4, §9

## Tasks
1. `sheaf/ledger.css` (linked from `spa.py`), `Shell.svelte` gains `leafpage ledger`: banderole section bars, ruled lists/tables, gem `.btn`, danger in rubric. Markup unchanged (campaign tests key on it).
2. `sheet_print.html`: sections moved into `.pg[data-sheet]` sheets I–III, IV Grimoire (spell lists by level + mental powers, new), and the Campaign Ledger sheet wrapping `_sheet_gameplay.html`.
3. `print.css` rewritten: desk + parchment sheets on screen; `@page letter landscape`, `break-after: page`, ink-only banners in print.

## Tests
`tests/test_sheaf_print.py`: saves print numbers (was RED: template read a missing `target` field), sheets I–III / IV for casters, landscape page rule, ledger CSS linked and clean. Existing share tests keep the no-form/no-link property.

## Rulings
- Campaign pages are restyled by CSS over the existing markup, not rewritten — their tests and danger-confirmation flows stay intact. Cost if wrong: less faithful to C5 than a rewrite.
- The print Grimoire lists spells by level with ready counts; it is new content for shares/print (they had no spells before).
- Print fonts load from `/static/fonts` via the inlined CSS (a stylesheet url is not a link); the PDF renderer falls back to serif if it can't fetch them.
- Fixed in passing: print/share/campaign saves were blank (`s.target` → `s.modified`).
