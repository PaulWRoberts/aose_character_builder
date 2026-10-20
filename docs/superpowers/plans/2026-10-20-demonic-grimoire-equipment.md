# Demonic Grimoire Equipment Implementation Plan

**Goal:** Add the supplied equipment and restore Cultist's full weapon permissions.

**Spec:** User-supplied `demonic-grimoire_equipment.md` (ritual equipment, three weapons and their qualities).

**Architecture:** Keep a single catalog identity for equipment shared with CC3. Add optional `ItemBase.additional_sources` and include an item when any of its sources is enabled. Retain existing source attribution and IDs. New brass brazier, ritual candle and weapon chain belong to `ose_demonic_grimoire`. Existing candles, chalk, paper/parchment, garotte and whip also belong to this source.

**Constraints:** Preserve existing uncommitted Demonic Grimoire work on its current branch. No class/race IDs in engine logic. Keep standard versus variable weapon damage behavior. Ritual gear uses the existing flat gear encumbrance rule; no invented weights. Entangling/strangling remain referee-adjudicated through descriptions and quality notes.

## Tasks

- [x] Add and run failing regressions for independent source toggles, bundle quantities, weapon stats, Cultist equip/proficiency, and other Demonic Grimoire classes.
- [x] Extend shared-source model/filter/category discovery; add missing equipment, shared-source metadata, full descriptions and complete entangle note; grant Cultist `garotte`.
- [x] Update prior Cultist tests to reflect three usable weapons; exercise wizard acquisition/equip and print/live sheets.
- [x] Run focused and full suites, review the diff, and update architecture/changelog.

## Review focus

- Turning off CC3 must not remove Demonic Grimoire equipment; turning off both must hide shared items without duplicate shop rows.
- Existing shared item IDs remain valid for inventory, proficiency and enchantments.
- Weapon chain is distinct from CC3's expensive utility `chain_10ft`; it is a melee weapon for attack ability modifiers.
- Cultist must gain only dagger/garotte/staff, with three proficiency choices and two-hand enforcement.
- Candles/chalk/parchment purchase 10/10/2 units at the listed bundle prices.

## Verification ledger

- Before implementation, the new engine/data regressions failed on missing items, missing Demonic Grimoire availability, missing descriptions/Entangle clauses and Cultist's restricted permissions (15 failed, 12 passed after correcting the test character fixture).
- After implementation, all 27 engine/data cases passed. The integration test covers the wizard's three proficiency choices, buying all eight items with CC3 disabled, live buy/equip, both sheet renders and the settings equipment checkbox.
- Sandboxed HTTP tests encountered Windows temporary-directory errors/stalls; run application checks outside the sandbox with a workspace-local `--basetemp`.
- Independent read-only equipment review found no actionable issues, including the acquisition/proficiency call sites and other Demonic Grimoire class/race dependencies.
- The full suite exposed `test_data_loading.py::test_magic_item_sources`'s explicit non-core source allowlist. Reproduced its failure on `brazier_brass`, then added the newly supported `ose_demonic_grimoire` source to that list.
- After the assertion correction, the full data-loading module plus all new equipment tests passed together: **58 passed**. The reviewer also checked this correction and found no issues.
- Final full-suite run: **2,189 passed, 1 failed** in 19m17s; its collected test module retained the old source allowlist while running. The sole failure was the already-corrected source assertion. A fresh final run of `tests/test_data_loading.py::test_magic_item_sources` passed, verifying all **2,190 current tests** across the suite and corrective rerun. No product code changed during the full run. Temporary test files were removed.
