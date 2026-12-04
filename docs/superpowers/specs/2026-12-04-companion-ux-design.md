# Companion UX — where companions live, and whose gear is whose

**Status:** landed 2026-12-04 · branch `claude/peaceful-planck-27hi3n`

## Problem

Companions were reachable only from the Company list on Possessions. Clicking one
opened a stat card that pointed back to Possessions for its load ("listed under
its name"), and an empty carrier had no section there. Retainer gear appeared in
the PC's own location list, though it is theirs (not in the PC's wealth, DM-gated
equip, display-only treasure). Several backed actions had no UI at all: retainer
XP and level-up, animal/vehicle rename and sell/release. Selling a carrier also
stranded anything stored on it (and destroyed worn barding).

## Model

| | Possessions location list | Companion card (overlay) | Retainer sheet |
|---|---|---|---|
| Carried / Stashed | ✓ | — | — |
| Animal / vehicle | ✓ always (empty too), header `card ☞` | stats + its load + rename + sell/refund/release | — |
| Retainer | ✗ (theirs, not yours) | at-a-glance play card + **Full sheet ☞** | Record + Possessions |

- **Your Possessions list shows everything you own, wherever it is.** Animals and
  vehicles are your storage, so they appear there *and* on their own card — the
  same `InvPane` and the same per-item overlays, not a second implementation.
- **A retainer's sheet shows what that retainer carries.** Giving is *Move* on your
  item to the retainer; taking back is *Move* on theirs to you.

## Interaction details

- **Card → item → card.** An overlay opened from inside a `[data-keep-open]` card
  returns to that card when it closes (×, Esc, scrim, or a successful action).
  Still one surface at a time (`lib/overlay.svelte.js` `parent`); a sheet change or
  page change drops the return.
- **Retainer sheet is a client-side view**, not a route: `Sheet.svelte` swaps its
  `Sheaf` for `RetainerSheet.svelte` (its own two-leaf sheaf). Every retainer route
  303s to `/character/{id}`; the re-render keeps `pageKey`, so the view survives its
  own posts. Opening pushes a same-URL history entry (`{aoseRetainer}`) so browser
  Back returns to the PC (landing on Possessions); same-URL `replaceState` keeps
  that entry's state.
- **Sell / refund / release** are refused (400, and disabled in the card) while the
  carrier holds anything (`storage.holdings_count`); worn barding returns to the
  PC on sale. Confirmed with `confirm()`, as Dismiss is.
- **Hire** offers only the class's allowed alignments (`retainer_class_options[].
  alignments`; the route re-checks). At the Charisma limit the Hire tool reads
  "at Charisma limit" instead of vanishing.
- **Shop** labels Animals/Vehicles "joins your Company, and carries its own load".

## Payload

`RetainerCard.sheet` carries the retainer's own `build_sheet` dump minus
`_RETAINER_SHEET_EXCLUDE` (≈8 KB each). Animal/vehicle cards gain `custom_name`,
`cost_gp`, `holds`. Retainer worn rows now carry the instance id in `item_id`
(the `EquippedRow` contract), and retainer loose rows no longer repeat equipped
gear.

## Follow-ups (landed the same day)

- **Retainer treasure** is live: coins, gems and jewellery on a retainer's sheet
  open the usual modals. `storage.world_location` maps a location to (owning spec,
  where in it), so coin/gem/jewellery moves work from either side — this also
  fixed coins and gems handed *to* a retainer landing at `kind="retainer"` inside
  their spec, where nothing read them (a `Retainer` after-validator recovers any
  already stranded). Gem/jewellery routes act in the owning world
  (`storage.treasure_world`): selling a retainer's gem pays the retainer.
  Containers in a retainer's world now show their stowed treasure, magic and
  sources too.
- **Barding from the item**: *Put on {animal}* in a carried barding's modal; worn
  barding sits in the animal's Equipped and unequips from its own modal (its row
  id was a catalog id, so it opened nothing before). The card's select is gone.
- **Company at a glance**: a *Company* button in the Record's Combat heading opens
  one keep-open card of every companion's AC and HP/hull stepper (the Record sheet
  has no room for a strip at 1100×850).
- **give/take routes removed** — they called engine functions deleted by the
  item-identity refactor and would have 500'd. Move is the transfer path.
