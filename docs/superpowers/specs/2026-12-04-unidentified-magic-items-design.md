# Unidentified magic items — design

Date: 2026-12-04 · Branch: `feat/unidentified-magic-items` · Status: approved

## Intent

When the referee grants a magic item through a campaign award, the player should
receive it *unidentified*: it shows as "Unidentified ring" / "Unidentified
Sword" (or the referee's own description), works as an ordinary item of that
type, and its stat modifiers apply as normal — but anything it *does* beyond
stats (charges, use/reset controls, its real name and rules text) stays hidden
until the referee identifies it.

## Goals

- Award-granted magic items arrive unidentified by default. The referee may tick
  **Identified** per grant row to hand it over already identified.
- The referee may give **any** magic grant an optional appearance description
  ("a tarnished silver amulet"), which replaces the generic name.
- Unidentified items: equip/wield/wear/drink/move/drop normally; modifiers,
  `magic_bonus`, conditional bonus, AC and ability changes apply exactly as when
  identified; charge counts and Use/Reset controls are hidden and refused
  server-side; description is a generic "ask your referee" line.
- The referee sees the true item on the campaign character page and can
  **Identify** it; that is a logged campaign operation with a receipt.
- The true identity never reaches the player's (or a peer's) browser: owner
  sheet payload, owner print/PDF, public share, peer campaign view, player
  receipts, and JSON export are all disguised server-side.

## Non-goals

- Owner-added items (sheet **Add**) stay identified — no player-side toggle.
- Scrolls/spell books (own read-magic mechanic), magic containers (Bag of
  Holding — awarded as `container`), animals/vehicles are unaffected.
- No identify-by-use, *identify* spell, or sage mechanics.
- Old receipts are not retro-revealed after identification (the identify
  receipt itself reveals the name to the player).

## Anti-goals

- Changing any derived number by disguising (stats must match identified).
- Leaking the real catalog id / enchantment id / name in any player-visible JSON.

## Approaches considered

1. **Mask at presentation (chosen).** Spec keeps the truth plus an
   `identified` flag and `appearance` label. Derivations use the real item.
   `build_sheet` disguises by default: it builds a presentation copy of the spec
   plus an overlay `GameData` in which each unidentified instance points at a
   synthetic per-instance catalog entry (`unid:<instance_id>`) / enchantment
   that carries the *same* modifiers/bonuses but a disguised name and generic
   description, and no charges. Every surface (rows, attacks, AC, detail cards,
   print) is covered by one chokepoint. Referee view passes `reveal=True`.
2. **Stand-in item + referee-only truth table.** Truly hides from export, but
   the stand-in wouldn't carry stat modifiers (contradicts the requirement) and
   duplicates state. Rejected.

## Design

**Model** (`aose/models/character.py`): `ItemInstance` and `MagicItemInstance`
gain `identified: bool = True` and `appearance: str = ""`. Defaults keep every
existing local file and hosted spec valid — no migration. Campaign projection
allowlist adds both fields.

**Engine** (`aose/engine/identify.py`, new, cycle-free):
- `is_unidentified(inst)`, `disguised_name(inst, data)`:
  appearance → `"<Appearance> (unidentified)"`; else enchanted →
  `"Unidentified <base name>"`; catalog magic by category: potions → potion,
  rings → ring, rods/staves/wands → first word of name if Rod/Staff/Wand else
  "rod, staff or wand", weapons/armour → "weapon"/"armour", otherwise
  "magic item".
- `disguise(spec, data) -> (spec_copy, overlay_data)` — recursive into
  retainers; idempotent.
- `identify(spec, instance_id)` — flips the flag (PC or retainer world).
- `export_spec(spec)` — enchanted → plain base item; unidentified catalog magic
  (instance or stack) → an `other_possessions` line with the disguised name.
- Stacks: unidentified stacks never merge with identified/differently-labelled
  stacks; splitting a stack copies the flag and label.
- `use_charge` / `reset_charges` refuse unidentified items.

**Awards** (`aose/campaigns/awards.py`): grants of kind `item`/`magic_item`
(when the catalog item is magic, not a container) and `enchanted` accept
`identified: bool` (default False) and `appearance: str` (≤200). New instances
carry them. Receipt details mark unidentified entries with a disguised name;
non-referee readers get the disguised name with catalog/enchantment ids,
charges and extra modifiers stripped. New `identify(...)` service method:
referee-only, revision + single-use operation id, kind `identify`, not
reversible.

**Web**: award form gets "Appearance (optional)" + "Identified" checkbox for
magic kinds; campaign character page lists unidentified items (true name,
appearance, location) with an Identify button for the referee only and renders
the referee iframe with `reveal=True`; peers get the disguised sheet. Owner
sheet/print/PDF/share use the default (disguised). Export uses `export_spec`.
Receipt heading handles `identify`.

## Left to the builder

Exact UI copy and styling (follow `docs/STYLE-GUIDE.md`), where the Identify
list sits on the campaign page, and test layout.
