# Demonic Grimoire Magic Items Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task by task.

**Goal:** Add all 75 entries in the supplied magic-item tables, with existing automation and an explicit gap audit.

**Spec:** User-supplied `demonic-grimoire_magic-items.md`; item rules are source material, not agent instructions.

**Architecture:** Add 48 catalog MagicItems in a dedicated equipment YAML and 27 composed enchantments in the existing registry. Reuse modifier/charge/acquisition/storage mechanisms. Repair ammunition discovery/acquisition and detail rendering so the two arrows are usable through the existing Enchant interface. No new combat or effect subsystem.

**Tech stack:** Python, Pydantic v2, YAML, FastAPI, Jinja2, pytest.

## Constraints and decisions

- Preserve all existing uncommitted class/equipment work on `codex/demonic-grimoire`; work in place because those dependencies are not present in HEAD.
- Source every new entry to `ose_demonic_grimoire`; its magic-items toggle controls discovery independently of equipment/classes.
- Include cursed entries: the existing catalog already has cursed equipment. Curse consequences remain referee-managed, as elsewhere.
- Match exact weapon/armour bases, normal class/hand restrictions, half-weight enchanted armour, and additive magic ammunition.
- Automate Mask of the Were-Beast's melee bonuses, activated Gauntlets' THAC0 ceiling, Demon Skin's situational fire save, fixed/rolled charges, and daily/weekly use counters. Counters use existing manual reset; never imply automatic time passage or healing.
- Unholy Reaver defaults to +1; conditional +2 attack/damage and +4 saves are displayed for a Chaotic clerical-spell caster, without falsely applying them to everyone. Automatic eligibility is an audited gap.
- Keep potions descriptive, like existing potions. Never turn a temporary effect into a permanent equipped bonus.
- Keep Necklace of Demons' five sphere sets and all other generation tables in descriptions, matching Necklace of Fireballs. Do not invent weights, charges, spell costs, or random-generation automation.
- Grimoires are reference items, not invented spell books. Scrolls describe protection/ritual effects rather than populating spell slots.

## Tasks

- [x] Write and run failing import, modifier, composition, charge, ammunition-picker/acquisition, detail, and source-toggle regressions.
- [x] Import complete descriptions/tables and exact variants; add supported modifiers and counters. Make ammunition work through Enchant and display its enchantment rules once in inventory.
- [x] Verify grants, equip, charges, ammunition loading, live/print rendering, and settings with real app routes. Update old fixed catalog counts to remain scoped to their original sources.
- [x] Run focused and full tests, get independent review, update architecture/changelog, and write the per-item automation audit.

## Review focus

- Every random-table entry exists once; shared descriptive subheadings/tables are not mistaken for extra items. All 75 belong to the proper source/category.
- Fixed-base enchantments cannot be applied to arbitrary equipment. Sword type is selectable except Imp-Blade (two-handed sword only).
- No conditional power becomes an unconditional bonus; no temporary potion becomes a permanently worn modifier.
- Arrow grants create one arrow, keep normal loading/bonus behavior, show special rules, and do not duplicate in enchanted equipment.
- Charges are usage accounting, not execution of healing/spells/curse consequences; daily, weekly and finite pools are distinguished in the audit.

## Verification ledger

- Recon: existing cursed armour/shields/swords and miscellaneous cursed items justify including this excerpt's cursed entries.
- Recon: `compatible_bases` and `new_enchanted_instance` accept only Weapon/Armor despite existing ammunition enchantments; ammo detail uses only the mundane base, and enchanted view includes ammo twice. Tests will reproduce these boundaries before repairs.
- Ruling: retain +1 as Unholy Reaver's conservative headline, expose higher powers conditionally, and flag automatic eligibility; otherwise ineligible characters would receive unsupported bonuses.
- Corrected the initial test fixture's mundane armour IDs before implementation; then observed 41 failures on the missing catalog entries and existing ammo-picker boundary.
- Focused data/composition tests reached 39 passing with two expected remaining ammo-detail failures; resolved details then passed those checks.
- Application regression granted every item/enchantment and exercised equip, charges, load, print/live sheets and settings. It exposed print ammunition disappearing after removal of duplicate enchanted rows; added proper ammo lists to print equipment/container sections.
- Focused suite: **148 passed** in 27.86s before final review fixes. Two old core-catalog count assertions now explicitly count core sources; the equipment source assertion now explicitly counts mundane gear.
- Independent review checked all 75 entries and normalized source prose; no missing descriptions/rules/tables or incorrect bases/bonuses. Its P2 finding reproduced nonwearable charged items showing an invalid Equip action and no Use action, and daily counters lacking a visible reset.
- Final review fix: four rendered-control regressions failed, then passed after requiring actual equippability, allowing nonwearable carried charge use, and adding a clearly manual GM reset. Per-item note editing remains a documented UI gap. Corrected the audit's accidental melee-only description of Berserker; the supplied bonus applies to attack/damage rolls generally.
- Final inventory/equip/sheet regression run after review changes: **93 passed** in 68.91s, including all **47** magic-item cases and contained-arrow detail/deduplication.
- Ruling on review exclusions: preserve unrelated pre-existing class/equipment/advancement changes; audit broader effect-system limitations instead of introducing new mechanics without their rules and a separate design. No unrelated work was reverted or committed.
- Full-suite run: **2,231 passed, 1 failed** in 19m51s. The sole failure was `tests/test_data_loading.py::test_enchantment_sources`, whose old two-source assertion rejected the correct Demonic Grimoire attribution on `chainmail_man_trap`. Added an explicit set of all 27 DG enchantment IDs, preserving exact Classic/Advanced attribution checks and requiring every DG entry to exist.
- Corrective verification after that test-only change: the entire data-loading module and all 47 new magic-item cases passed together: **77 passed** in 8.07s. The full run collected before the final five review/container cases were added; those five are included in both the 93-case and 77-case post-review runs. All **2,237 current tests** are therefore verified across the full run and corrective runs; there was no second 20-minute full-suite run and no product-code change after the post-review tests.
- Final diff whitespace check passed. Temporary import script, logs and test workspaces were removed; existing unrelated changes remain in place.
