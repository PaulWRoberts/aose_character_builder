# Wizard buy-only shop + "Not usable" equip indicator — design

**Date:** 2026-06-29
**Status:** approved, pending implementation plan

## Problem

Two refinements to the equipment acquisition drawer (`_equipment_ui.html`,
shared by the creation wizard and the live sheet):

1. **Wizard shop noise.** During character creation the shop lists *every*
   catalog item, including magic items (rendered with a `—` cost and only an
   `add` button, no Buy). Magic items have no place in starting purchases, and
   the free `add` action is a sheet-side affordance (GM grants) that doesn't
   belong in the wizard's buy-with-starting-gold flow.

2. **No equip feedback in the shop.** The shop doesn't tell the player whether
   their class can actually wield/wear an item. The inventory already surfaces
   this ("Not usable"); the shop should too, in both the wizard and the sheet.

## Requirements

### R1 — Wizard shop hides magic items and is buy-only
- The wizard equipment step shows only priced (non-magic) items.
- The wizard shop offers **Buy only** — no free `add` action.
- The live sheet shop is unchanged: it still lists magic items and keeps both
  `Buy` (priced items) and `add` (GM grant).

### R2 — "Not usable" indicator in both shop drawers
- Any equippable item (weapon / armour / shield) the character's class cannot
  use shows a muted **"Not usable"** label, matching the existing inventory
  convention.
- Non-equippable gear never shows the indicator (it isn't equippable).
- Buy (and `add`, on the sheet) stay enabled — the label only informs. A player
  may still buy gear to sell or to hand to a retainer.

## Design

The shop pane is the shared partial `aose/web/templates/_equipment_ui.html`.
The shop listing is built by `shop_categories(...)` in `aose/engine/shop.py`,
producing `ShopCategory` → `ShopItem` rows. The equip-eligibility decision
already has a single source of truth: `class_allows(item, allowed_weapons,
allowed_armor, allow_shields)` in `shop.py`, also used by the inventory rows.

### Engine — `aose/engine/shop.py`

1. **`ShopItem`**: add `class_allowed: bool = True`.

2. **`shop_categories(...)`**: extend the signature with
   - `include_magic: bool = True`
   - `allowed_weapons: "set[str] | str" = "all"`
   - `allowed_armor: "set[str] | str" = "all"`
   - `allow_shields: bool = True`

   When `include_magic=False`, skip items detected as magic (the function
   already computes `is_magic` for the source-disable check; reuse it). For each
   emitted `ShopItem`, set `class_allowed=class_allows(item, allowed_weapons,
   allowed_armor, allow_shields)` (non-equippable items return `True`).

   Defaults preserve current behaviour for any caller that doesn't pass the new
   args.

### Routes — pass the allowance sets (both already compute them)

- **Wizard** `_equipment_context` (`aose/web/wizard.py`): call
  `shop_categories(game_data, _ruleset_of(draft), include_magic=False,
  allowed_weapons=allowed_weapon_ids(classes, data, ruleset),
  allowed_armor=allowed_armor_ids(classes, data),
  allow_shields=shields_allowed(classes))`, where `classes` is built from the
  draft's class ids (same construction used by `wiz_inventory_equip`). Add
  `shop_allow_add: False` to the returned context.

- **Sheet** `character_sheet` (`aose/web/routes.py`): call `shop_categories`
  with the allowance sets from `spec.classes` (same values `_equip_gates`
  computes). Keep `include_magic=True` (default). Add `shop_allow_add: True`.

### Template — `aose/web/templates/_equipment_ui.html`

- Gate the `add` form on `{% if shop_allow_add | default(True) %}` so the wizard
  drops it while the sheet keeps it. (Default `True` keeps the partial safe for
  any other includer.)
- In the shop row's action cell, when `not item.class_allowed`, render the
  existing convention verbatim:
  `<span class="muted small" title="Your class cannot use this item">Not usable</span>`
  (mirrors `_inv_row_actions.html`). Buy/add remain rendered and enabled.
- The existing `is_magic_cat` / `—` cost / magic-no-Buy branches stay (the sheet
  still needs them); they simply never fire in the wizard now that magic is
  filtered engine-side.

## Testing

In `tests/` (extend `test_bundle_purchases.py` / `test_equip_enforcement.py`
style):
- `shop_categories(data, include_magic=False)` yields no magic items; the
  default still includes them.
- With a thief's allowance sets, an armour item like plate and a shield come
  back `class_allowed=False`; leather and dagger `class_allowed=True`.
- A non-equippable gear item is always `class_allowed=True` regardless of
  allowance sets.

## Non-goals / notes

- No data migrations (app isn't deployed; per project convention).
- No change to buy/sell mechanics, pricing, or the Enchant/Scribe/Treasure
  tabs.
- "Magic" and "priced" coincide in the catalog (magic items carry the magic
  flag and `cost_gp` 0); filtering on the magic flag satisfies "only items with
  a price".
