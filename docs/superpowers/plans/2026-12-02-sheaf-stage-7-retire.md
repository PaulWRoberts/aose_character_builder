# Sheaf Stage 7: Retire the Old Design

**Spec:** `docs/superpowers/specs/2026-12-02-sheaf-ux-glowup-design.md` §10, §11.7

## Tasks
1. Prune `static/sheet.css`, `wizard_cards.css`, `campaigns.css` with a class-usage audit (a rule survives only if every class in a selector appears in `frontend/src`, the templates or the web Python; interpolated prefixes such as `tag-${…}` are kept). 176 selectors dropped from the zine sheet.
2. Fold what remains into `static/sheaf/components.css` (loads first; tokens.css sets the component token names). Delete the three old files and the Oswald/Bitter woff2s; link `components.css` from `spa.py` and `base.html`.
3. Rewrite `docs/STYLE-GUIDE.md` for the sheaf; freeze `c5-scrolls.html`; update AGENTS orientation and ARCHITECTURE.

## Verification
Full suite; browser check of the roster, wizard, sheet drawer and an inventory modal after the prune.

## Rulings
- The component token names (`--sheet`, `--stamp`, `--box`, `--display`…) stay, set by `tokens.css` to the sheaf palette, rather than renaming them across 45KB of component CSS. Cost if wrong: two vocabularies for the same colours until a later rename.
- Components that keep their own markup (drawers, inventory panes, shop, spell tables, wizard step bodies) are restyled through tokens, not rebuilt — the spec's "kept; restyled".
