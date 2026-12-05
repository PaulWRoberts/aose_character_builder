# AOSE Character Builder — architecture reference

The living design of each subsystem: where it lives, the key models, and the
hard-won invariants. This is the deep reference; [AGENTS.md](../AGENTS.md) is the
quick orientation and [CHANGELOG.md](CHANGELOG.md) is the dated landing ledger.
Full per-feature designs live in `docs/superpowers/{specs,plans}/`.

The engine modules are **pure derivations** and deliberately **cycle-free**. The
import DAG is roughly: `models → loader → magic → features → {armor_class,
saves, attacks}`, with `currency`, `valuables`, `encumbrance`, `ammo`,
`enchant`, `spells`, `spell_sources`, `secondary_skills`, `sources` hanging off
models/loader only.

---

## The modifier pipeline (the core abstraction)

Almost every numeric bonus in the app — magic items, class/race features, WIS
saves — flows through one shared pipeline.

- **`Modifier`** (`aose/models/modifier.py`) — `target` / `op`
  (`add`|`set`|`set_min`|`set_max`) / `value`, plus `condition: str | None` and
  `source: str` (feature/item name, for hover). Target families seen so far:
  `ac`, `thac0`, `attack`, `damage`, `save:<cat>`, `save:vs:<thing>`, `initiative`
  (inert — consumed only by `engine/initiative.py`), and ability targets.
- **`apply_modifiers`** (`aose/engine/magic.py`) applies ops in the fixed order
  `set → add → set_min → set_max`. This is the literal evaluation core.
- **`active_modifiers`** (magic.py) collects modifiers from equipped magic items;
  **`feature_modifiers`** (`aose/engine/features.py`) collects them from class
  features (gated by `gained_at_level`) and race features (all) — **except for a
  race-as-class character** (`is_race_as_class`: single class whose `race_locked`
  equals `race_id`), whose linked race is skipped entirely. Their union is
  **`all_modifiers`**, the single thing every consumer reads.
- **Consumers** (`armor_class`, `saves`, `attacks`) read `all_modifiers`. Saves
  apply `save:*` with a floor of 2; THAC0 applies `thac0` mods.
- **Conditions are inert-but-carried**: a modifier with a condition a consumer
  can't evaluate is *kept* in the data but *excluded* from the headline number,
  never inflating it. Known conditions are evaluated; unknown ones surface as
  breakdown lines (see next section). `unarmored` AC bonuses drop when armour is
  worn; `ranged`/`melee` attack/damage mods filter per weapon.

### `GrantedModifier` + `Scaling` (data-driven feature bonuses)

`GrantedModifier` (modifier.py) declares a modifier a class/race feature grants:
same `target`/`op`/`condition` grammar, plus exactly one of `value` (flat) or
`scale` (a `Scaling` with `by: level | ability:X` and a banded
`table: dict[int, int]`). `ClassFeature` and `RaceFeature` each carry
`granted_modifiers: list[GrantedModifier]`. `features.py` resolves them
(`_band_lookup` = greatest key ≤ input, 0 below the lowest band; level-scaling is
class-only). **No engine code references any class or race id** — all of it is
data. Examples encoded: barbarian Agile Fighting (`ac add unarmored`, level-
scaled), halfling Missile Attack Bonus (`attack +1 ranged`), dwarf/halfling/
duergar/gnome CON-scaled save resilience, Kineticist level-AC (a level-scaled
`ac set` granted modifier — the old `ClassLevelData.armor_class` column was
retired onto this path).

**`mechanical.requires_rule` — per-feature visibility gating:** a feature whose
`mechanical` dict carries `requires_rule: <flag>` is hidden from the sheet
when the named `RuleSet` flag is `False`. This is enforced in
`_feature_visible()` (view.py), called by both `_race_features` and
`_class_features`. Used for halfling's "Initiative Bonus (Optional Rule)" — shown
only when `individual_initiative` is on — while human's "Decisiveness" (no
`requires_rule`) always appears.

**`engine/initiative.py` — display-only breakdown:** `initiative_detail(spec,
data)` assembles `InitiativeDetail{base, total, lines, has_conditional}` from
the DEX initiative modifier (`ability_mods.initiative_modifier`) plus any
`initiative`-target grants in `all_modifiers`. It is only rendered when
`RuleSet.individual_initiative` is set; none of the core derivations (AC, saves,
attacks) import it. The `CharacterSheet` carries `initiative_modifier`,
`initiative_lines`, and `initiative_has_conditional` for the Combat box INIT
field and its breakdown modal.

**Generic `mechanical` keys beyond `granted_modifiers`:** `features.py` also
exposes collectors that read arbitrary `mechanical` dict keys off reached
features via `iter_reached` (the canonical "which features apply" generator —
class features gated by `gained_at_level`, chosen options, and race features /
chosen race options suppressed for race-as-class): `feature_weapons` reads
`mechanical["weapon"]` descriptors to produce synthetic always-on
`AttackProfile`s (the gargantua's thrown rock, Mutoid claws, Mycelian fists —
declared as `name`/`damage`/`melee`/`ranged`/etc. in the feature YAML; a
`damage_per_level_die` key resolves to `"{level}{die}"` at render time);
`open_doors_category_bonus` sums `mechanical["str_category_bonus"]` for the STR
ability table bump (gargantua Open Doors). Both follow the same race-as-class
guard, so a character who is race *and* class never double-counts.

**Feature choices (`FeatureChoice` / `ChoiceOption`):** A Race or CharClass can
declare `feature_choices: list[FeatureChoice]`, each being a "pick N (or roll)"
group. Selections live on `CharacterSpec.feature_choices: dict[str, list[str]]`
(group id → chosen option ids). Chosen `ChoiceOption`s are feature-shaped
(`mechanical`, `granted_modifiers`, `daily_uses`, `spell_id`), so they flow
through `iter_reached` / `feature_modifiers` / `feature_weapons` with no
per-option engine code. Engine: `aose/engine/feature_choices.py`
`roll_choice`/`validate_choice`/`effective_pick`. Selected features render on the sheet alongside
normal class/race features.

`ChoiceOption.roll_weight` defaults to 1. Unequal-weight tables sample without
replacement using these weights, equivalent to rerolling duplicate percentile
results. The Demonic Grimoire heritage tables use weights 1 and 2; each totals
100. Uniform existing tables retain their original sampling behavior.

*Level-banded pick count:* `FeatureChoice.pick_by_level: dict[int, int]` gives
the number of picks at each level band (e.g. `{1:1, 5:2, 10:3}`). `effective_pick(group,
level)` returns the right count; at creation (wizard) level is always 1.
Groups with `pick_by_level` feed the **unspent-capacity** mechanism below.

*Rule gating:* `FeatureChoice.requires_rule: str` hides a group unless
`spec.ruleset.<field>` is True. `ChoiceOption.excluded_when_rule: str` hides a
single option (Weapon specialist hides when `weapon_proficiency` is on).
All gating flows through the single chokepoint `_active_choice_groups` (wizard)
and the equivalent filter in `_level_choice_extras` (sheet).

*Parameterised options:* `ChoiceOption.param: OptionParam` declares a player-chosen
free value. `kind="text"` stores the value in `CharacterSpec.choice_params: dict[str,str]`
keyed by option id; `feature_modifiers` substitutes it into any `{param}` in a
modifier's `condition` (Slayer: `"vs {param}"` → `"vs dragons"`).
`kind="weapon"` writes the value directly into `spec.weapon_specialisations`
(Weapon specialist).

**Wizard feature-choices flow:** `class_setup` step shows a picker (roll-first
for groups with `roll_dice`; manual checkbox grid for groups without, like Combat
Talents). `POST /{id}/feature-choices/roll?group_id=X` rolls one table; Strict Mode
locks after the first roll; non-strict allows re-roll and manual override via
`POST /{id}/feature-choices` which calls `_apply_feature_overrides` (reads
`param_<option_id>` fields for parameterised options). Strict Mode only locks
*rolls*: pick-only groups (no `roll_dice`, e.g. Combat Talents) are a deliberate
selection and stay editable in every mode — `_apply_feature_overrides` skips only
rolled groups under Strict, and the picker always renders their checkbox grid
(submitted via the consolidated `POST /{id}/hp` `section=features`). Cascading clear in
`_apply_rule_changes` removes `feature_choices["combat_talents"]`,
`choice_params`, and any talent-granted `weapon_specialisations` when
`combat_talents` is toggled off.

**Unspent-capacity mechanism (`aose/engine/level_choices.py`):** A subsystem-agnostic
`Capacity(kind, group_id, label, earned, spent)` model tracks how many selections
a character has earned vs. spent for any pick-granting subsystem. Two providers:
`proficiency_capacity(spec, data)` (weapon-proficiency slots from THAC0 progression)
and `talent_capacities(spec, data)` (one entry per level-banded group whose rule is
active). `all_capacities` aggregates both and returns only those with `remaining > 0`.
The sheet exposes these as `level_choices`, with matching pickers rendered by
`pages/sheet/LevelupChoices.svelte` (proficiency: `POST /character/{id}/proficiency/add`;
talent: `POST /character/{id}/talent/add`). The level-up modal shows a reminder
note when any capacity is outstanding. `CharacterSheet.proficiency_weapon_options`
and `talent_options` carry the selectable choices for the pickers.

**Weapon specialisation gate:** `attacks.py:_profile_for` checks `spec.ruleset.weapon_proficiency OR spec.ruleset.combat_talents` for `is_specialised`. Under proficiency the weapon must also appear in `weapon_proficiencies`; under combat talents (Weapon specialist) it need not — the two subsystems are mutually exclusive via the `excluded_when_rule` gate.

**Race vs race-as-class are distinct stat blocks that share only a name.** A
race-as-class character is defined wholly by its `race_locked` `CharClass`; the
linked `Race` contributes *nothing* (no features, no feature-grants, no ability
modifiers — see `is_race_as_class` in features.py / `_race_features` in view.py).
The `Race` is read only in split mode. Consequently a grant a demihuman has in
*both* modes (Light Sensitivity, Defensive Bonus, Missile Bonus, …) is authored
on **both** the race file (split mode) *and* the race-locked class file
(race-as-class) — duplication is intentional, and the class's own `features:`
list is the source of truth for which grants a race-as-class receives. A feature
the class omits (e.g. Resilience / Magic Resistance, which are race-only Advanced
abilities) therefore does **not** apply to the race-as-class.

### Conditional / situational breakdowns

When a conditioned modifier can't fold into a headline, it surfaces as a
breakdown line. Three parallel implementations, all the same shape (registry of
condition → display note, with underscore fallback):

- **AC** — `armor_class.py`: shared `_compute_ac` helper feeds both
  `armor_class()` and `armor_class_detail() -> ACBreakdown` (`ACModLine`s).
  Headline excludes anything not `unarmored`. `_AC_CONDITION_NOTES`
  (`bright_light`, `large_attacker`). Sheet: `ac_lines` + `ac_has_conditional`,
  `★` opens `modal-ac`. Data: Light Sensitivity (`ac -1 bright_light`, drow/
  duergar/svirfneblin), Defensive Bonus (`ac +2 large_attacker`, gnome/
  svirfneblin/halfling).
- **Attack** — `attacks.py`: `attack_modifiers_detail() -> AttackBreakdown`
  (`AttackModLine`s; unconditional global mods first, then situational;
  `ranged`/`melee` excluded as those are per-weapon). `_ATTACK_CONDITION_NOTES`
  (`bright_light`, `mounted`). Sheet: `attack_lines` + `attack_has_conditional`,
  `★` opens the retitled `modal-matrix` ("Attack"), to-hit matrix gated to
  descending AC. Data: Light Sensitivity (`attack -2 bright_light`, on **both** the
  race file and the race-locked class file — race and race-as-class are separate
  self-contained stat blocks; see the `GrantedModifier` section), Knight Mounted
  Combat
  (`attack +1 mounted`). Per-weapon conditional bonuses (Sword +1, Giant Slayer)
  are separate: `Weapon.conditional_bonus` → `ConditionalAttack`, own row.
- **Saves** — `saves.py`: `saving_throws_detail() -> dict[str, SaveBreakdown]`
  (each carries `base` from class progression, `modified` headline = unconditional
  mods only floored at 2, and `lines: list[SaveModLine]`). `saving_throws()`
  delegates to it. Condition notes: `magical` → "magical effects only", `poison`
  → "poison only (not death magic)", `paralysis` → "paralysis only (not
  petrification)". Sheet `SheetSave` carries `base`/`modified`/`lines`; rows are
  clickable per-save modals.

### Situational "vs X" save bonuses (`save:vs:*`)

A distinct target family `save:vs:<thing>` (e.g. `save:vs:fire`). Collected via
the same `all_modifiers` pipeline but handled separately:
`situational_save_bonuses() -> list[SituationalSaveBonus]` (groups by
source+value, collects `things`; display registry `_VS_DISPLAY` with underscore
fallback). **Never** folded into a headline or a per-category modal — shown only
as smaller-font footnotes under the saving throws (`SheetSituationalSave`,
`.save-note`), also on the print sheet. Data: druid Energy Resistance
(`fire`/`lightning` +2), svirfneblin Illusion Resistance (`illusion` +2),
kineticist Mental Defence (`mental_powers` +2), knight Strength of Will
(`charm`/`hold` +4, `illusion` +2, at level 3).

---

## Abilities, magic items & charges

- **Magic items are data-driven.** `MagicItem` is an `Item` union variant
  (`item_type: magic`, `equippable`, `modifiers`, `max_charges`/`charge_dice`);
  `ItemBase` carries `description` + a cross-cutting `magic` flag. Per-instance
  state on `CharacterSpec.magic_items` (mirrors `ContainerInstance`); modifiers
  apply only when `equipped`.
- **`aose/engine/magic.py`** is the cycle-free core (imports only models + loader
  + dice): `apply_modifiers`, `active_modifiers`, `effective_abilities`,
  `carry_capacity_bonus`, `needs_instance`, plus instance/charge helpers
  (`new_magic_instance`, `add_free_magic_item`, `equip_magic`/`unequip_magic`,
  `use_charge`/`reset_charges`, `remove_magic`, `set_magic_note`).
- **Effective abilities** flow everywhere: AC over effective DEX, attacks use
  effective abilities, HP recomputes from effective CON. A `*` marks modified
  abilities on the sheet.
- **`RolledModifier`** (modifier.py) + `MagicItem.rolled_modifiers`: dice rolled
  at acquisition time and baked into `extra_modifiers` — e.g. Bracers of Armour
  (AC `8 − 1d4`).
- **Native magic weapons/armour** stay `Weapon`/`Armor` with a `magic_bonus`
  field (Armor also `weight_multiplier` for half-weight enchanted armour). A
  synthetic always-first **Unarmed** profile (1d2, STR) leads the attack list.
- Acquisition is **Add-only** (GM grant, no Buy/gold). Escape hatch: free-text
  `note` + homebrew `extra_modifiers`. No magic-item drag-and-drop.
- Seed: `data/equipment/magic_items.yaml` (auto-loaded by the equipment glob —
  there is no `ITEM_FILES` list). `demonic_grimoire_magic_items.yaml` adds 48
  source-gated entries alongside 27 Demonic Grimoire enchantments. Supported
  modifiers/counters are automated; timed effects, triggers, curse consequences
  and item spell execution remain descriptive. The per-item coverage and missing
  rules are tracked in [the automation audit](superpowers/specs/2026-10-20-demonic-grimoire-magic-items-automation.md).
  Nonwearable charged items expose use controls while carried; wearable powers
  expose them while equipped. Manual `Reset uses (GM)` restores the stored
  ceiling; it does not imply daily rest recovery or finite-item recharging.
- **Unidentified magic** (`aose/engine/identify.py`). `ItemInstance` and
  `MagicItemInstance` carry `identified` (default True) + `appearance`. The spec
  always keeps the truth and every derivation uses it, so bonuses apply while
  unidentified. Presentation is disguised at one chokepoint:
  `build_sheet(spec, data, reveal=False)` calls `disguise()`, which swaps each
  unidentified instance onto a synthetic per-instance overlay entry
  (`unid:<instance_id>` item or enchantment) with the same modifiers/bonuses, a
  disguised name ("Unidentified ring", "Unidentified Sword", or
  "<appearance> (unidentified)"), a generic description and no charges. Only the
  referee's campaign view passes `reveal=True`. Charge use/reset is refused while
  unidentified; unidentified stacks never merge with identified ones
  (`storage._merge_target` keys on both fields); JSON export goes through
  `export_spec` (enchanted → plain base, other magic → a possession line).
  `identify()` clears the appearance and folds an identified stackable into a
  matching known stack at the same location (equippables never merge).

### Enchantment composition

Magic weapons/armour/ammo are **composed**, not hand-authored. An `Enchantment`
registry (`data/enchantments.yaml` → `GameData.enchantments`) is independent of
any base; a per-character `EnchantedInstance` pairs `base_id` + `enchantment_id`.
`aose/engine/enchant.py` resolves the pair to a synthetic `Weapon`/`Armor` on the
fly. Tag-based matching (`groups`, `Armor.ac_bonus`, kind wildcards
`any_weapon`/`any_armour`/`any_shield`/`any_ammunition`) means a new base is
adopted by every compatible enchantment with no YAML changes. Shield `ac_bonus`
is a data field, not a constant.

Ammunition participates in the same Enchant picker and grant path (one unit per
grant), resolves to a synthetic `Ammunition` for its special-rule detail card,
and appears only in ammunition inventory rows, including inside containers and
on print sheets. Loading and additive launcher/ammo bonuses remain in `ammo.py`.

Equipping an enchanted item enforces the **same class weapon/armour allowances**
as mundane gear: the `equip-enchanted` route resolves the synthetic
`Weapon`/`Armor` and checks its `base_weapon_id`/`base_armor_id` against the
class's allowed sets. Weapons/shields go through `equip()` (slot-resident);
body armour is flag-resident (`EnchantedInstance.equipped`) so the route applies
the `allowed_armor_ids` gate itself before flipping the flag.

The **UI** equip-eligibility decision has a single source of truth so the two
rendering paths can't diverge: `shop.class_allows(item, allowed_weapons,
allowed_armor, allow_shields)` is consumed by both `_build_row` (mundane
`InventoryRow.class_allowed`) and `enchanted_items_view`
(`MagicItemView.class_allowed`). The enchanted/magic modal hides the Equip
button (→ "Not usable") whenever `class_allowed` is false, mirroring the mundane
row and preventing a server error on submit. `equip()` remains the server-side
backstop. (Retainer gear is DM-controlled, so its enchanted view keeps the
`"all"` default — unrestricted, matching `OwnerCaps.class_filter_equip=False`.)

---

## Attacks & ammunition

- **Weapon qualities are the source of truth for weapon mechanics.** `Weapon.qualities: list[QualityRef]` — authored in YAML as bare ids (`melee`, `two_handed`) or one-key parametric dicts (`{missile: [s,m,l]}`, `{versatile: "die"}`). Computed properties (`melee`, `ranged`, `hands`, `versatile`, `range_*`, `two_handed_damage`, `deals_damage`) are derived from qualities; nothing is stored. The loader validates every quality ref against the `WeaponQuality` registry (`_validate_weapon_qualities`). No-damage weapons (`net`, `blowgun`) have `damage.default == ""`. Under the variable-damage rule, a `{versatile: "die"}` weapon emits a second `(Two-handed)` attack profile in `attacks.py`.
- **`aose/engine/attacks.py`** uses effective abilities, `magic_bonus`, global
  `attack`/`damage` mods, the conditional variant, and the synthetic Unarmed
  profile. A second synthetic profile category — **feature weapons** — is emitted
  by `_feature_weapon_profile` for each descriptor in `feature_weapons(spec,
  data)`: always proficient, no manage link, no catalog entry; ranged ⇒ DEX to
  hit + flat damage, melee ⇒ STR to hit and damage. The gargantua's thrown rock
  is the first example (range 50/100/150 ft, 1d6, ranged/blunt).
- **Ammo is *not* a weapon.** `Ammunition` item variant (`item_type:
  ammunition`, `groups`, `bundle_count`, **`weight_cn: 0` always** — the missile
  weapon's listed weight already includes ammo, so ammo never touches
  `encumbrance.py`). Buyable table in `data/equipment/ammunition.yaml`.
- Launchers carry `Weapon.accepts_ammo` (non-empty ⇔ needs ammo; bows `[arrow]`,
  crossbow `[crossbow_bolt]`, sling `[sling_stone]`, blowgun `[blowgun_dart]`;
  thrown weapons stay empty).
- Per-character `CharacterSpec.ammo: list[AmmoStack]` (`{instance_id, base_id,
  enchantment_id, count}`, stacks combine on `(base_id, enchantment_id)`; counts
  adjusted manually — no auto-shooting) + `loaded_ammo: dict[weapon_key,
  instance_id]` (weapon_key = resolved weapon `.id`, i.e. catalog id or
  `ench:<instance_id>`).
- Magic ammo is enchantment composition (`arrows_plus_1/2`, `arrow_slaying`,
  etc.). `aose/engine/ammo.py` owns stacks/loading/bonus. Loaded ammo's
  `magic_bonus` adds **additively** with the weapon's own bonus (+1 arrow in +1
  bow = +2); an empty launcher is flagged `unloaded`.
- **Quality-based weapon allowance** — `CharClass.weapon_qualities_allowed: list[str]`
  grants a class permission to use any weapon that carries a matching quality id.
  `aose/engine/proficiency.py` expands `allowed_weapon_ids` to include every
  catalog weapon whose qualities include any listed id. Cleric and Acolyte carry
  `weapon_qualities_allowed: [blunt]`, which automatically covers all current and
  future blunt weapons (club, mace, flail, blackjack, etc.) without enumerating
  individual ids.

---

## Spells, spell books & mental powers

- **`SpellList` registry** (`aose/models/spell_list.py`, `data/spell_lists.yaml`:
  id → `caster_type` arcane|divine|mental) is the single home for the
  known-vs-prepared distinction. A class derives behaviour from the list(s) in
  `CharClass.spell_lists` — no per-class flag.
- **`ClassEntry`** carries `spellbook` (known; arcane *and* mental reuse it as the
  "chosen subset"), `slots: list[SpellSlot]` (prepared daily — spell + reversed +
  spent), and `powers_used` (mental daily-use counter; pool = `2 × level`).
- **`aose/engine/spells.py`** (cycle-free): `caster_type_of` (raises on mixed/
  unknown lists), `accessible_levels`, `memorizable_slots`, `known_spells`
  (arcane=spellbook, divine=full accessible list, mental=all on-list not yet
  known), `learnable_spells`, `beginning_spell_count`, the `learn`/`forget`/
  `prepare`/`unprepare` mutators, slot ops (`assign_slot`/`cast_slot`/etc.), and
  the power-pool ops (`power_pool`/`spend_power`/`restore_power`/`reset_powers`).
- **Standard vs advanced books** = the `advanced_spell_books` rule. Off: book
  capped at memorizable, free learn-on-level-up. On: INT beginning spells,
  uncapped book, copy-only — except that `learn(..., int_score=)` fills a book
  still short of its beginning spells/cantrips (`starting_spells_left`; the
  wizard fills a PC's exactly and a hire rolls a retainer's, so in practice this
  is a retainer hired before random books). `SpellClassView.starting_left` drives
  the drawer's "Starting spell" pick.
- `ClassLevelData.allowed_spell_ids` optionally narrows learning, copying and
  memorisation at a class level, without narrowing scroll use. Demon Hunter
  levels 4–7 allow only Detect Magic or Read Magic; level 8 restores the normal
  magic-user pool. `CharClass.magic_item_min_level` gates the caster-type lookup
  used by scroll access (Demon Hunter: level 4; other classes default to 1).
- **Cantrips (CC5, `cantrips` rule)** are level-0 arcane spells for *dedicated
  arcane casters* (`spells.is_dedicated_arcane`: arcane caster type + a L1 spell
  slot at level 1). They ride the normal spellbook/slots — `memorizable_slots` /
  `accessible_levels` inject `{0: cantrip_count(level)}` (2/3/4 by level) when
  passed `data`+`ruleset`, so the sheet renders a "Cantrips" group and
  prepare/cast reuse the spell path. Cantrips obey the active book rule: standard
  = free learn, book cap = memorise cap = the cantrip table; advanced = copy-only
  from books/scrolls, uncapped book; the memorise cap stays 2/3/4 in both. The
  dependent `read_magic_cantrip` rule hides the L1 read magic
  (`DEMOTED_READ_MAGIC_IDS`) and auto-grants a level-0 `read_magic_cantrip`
  (beyond the cap) to dedicated arcane casters. Cantrip spells:
  `data/spells/carcass_crawler_5_cantrips.yaml`. Additional magic-user spells
  from *Carcass Crawler* issue 4 are in `data/spells/carcass_crawler_4_magic_user_spells.yaml`.
  Source rules wired in `SOURCE_RULES["carcass_crawler_5"]` and `["carcass_crawler_4"]`.
- **Arcane reversed** is fixed at memorize time; **divine reversed** is a cast-
  time button only (not stored).
- **Spell books & scrolls** — owned documents as a per-instance `SpellSource`
  (`kind` spellbook|scroll, `caster_type`, `language`, `unlocked`, `entries` each
  with a `copy_failed` flag, `location: StorageLocation` default Carried) on
  `CharacterSpec.spell_sources`. `aose/engine/spell_sources.py`: create/add/remove,
  `cast_from_scroll` (expends one charge; empties → dropped; gated by
  `scroll_cast_block_reason`), `copy_spell` (Advanced rule; rolls 1d100 vs
  `copy_chance_for_int(effective INT)`; **failure is recorded on the source entry,
  never the character** — same spell stays copyable from another source).
  **Copying requires the arcane source to be deciphered** (`unlocked`) — both an
  arcane scroll's magical script and a captured spell book are unreadable until
  Read Magic is used (`copyable_spell_ids` returns ∅ for a sealed source).
  **Cast/decipher/copy are all gated on the document being Carried** by the PC
  (`location.kind == "carried"`); a stashed or carrier-stored scroll shows the
  block reason and cannot be used. Movement uses `move_thing(spec, "source", ...)`.
  Spell sources bucket by location in `inventory_groups` (`group.spell_sources`);
  container-stowed sources appear in `ContainerView.stowed_spell_sources`. Modals
  show Move ▾ + Drop for every source. Sheet-only, Add-only. Protection scrolls live
  as `MagicItem` catalog data in `data/equipment/scrolls.yaml`.
  - **Scribe Add form** — `spell_source_add_options(data, ruleset)` is
    ruleset-filtered: only spell lists whose source content is enabled appear,
    level-0 cantrips show only under the Cantrips rule, and the `advanced` flag
    (Advanced Spell Book rule) gates the Spell Book document type (hidden in the
    template otherwise, since books are useless without copying). The JS hides the
    per-charge quantity stepper for books.
  - **Arcane documents** (scrolls and spell books) carry `unlocked: bool`
    (default False). Must be deciphered by casting Read Magic —
    `ready_read_magic_slot` finds a memorized unspent slot, `decipher_source`
    burns it and sets `unlocked=True` (works on any arcane source, not just
    scrolls). Casting from a sealed arcane scroll is blocked
    (`scroll_cast_block_reason` → "needs Read Magic"); copying from a sealed
    arcane scroll *or* spell book is blocked too.
  - **Divine scrolls** carry `language: str` (default "Common"). Casting requires
    the character to know the scroll's language (case-insensitive, via
    `known_languages`). `scroll_cast_block_reason` returns "unknown language: X".
  - **Duplicate charges** — scrolls may list the same `spell_id` more than once
    (each entry = one charge); spellbooks still reject duplicates.
  - **Scroll rows in the unified spell list** — `spell_lists_view` folds scrolls
    via `_scroll_spell_rows` into the same `SpellRow` model used for class spells
    and innate abilities. `ready` = charge count, `castable`/`block_reason` from
    `scroll_cast_block_reason`. Locked pips + block reason render for non-castable rows.
- **Rest** (`/rest/night`, `/rest/full-day`) calls `reset_powers` + slot restore
  + innate reset (`_rest_spells`) for the PC **and every living retainer**;
  full-day adds 1d3 healing (the PC's only); rest blocked when dead.
- **Retainer twins** — every spell, power, innate and spell-source action route
  (not Scribe's `spell-sources/add`) is also mounted at
  `/character/{id}/retainer/{rid}/…` (stacked decorators, `_RET` + `_caster` in
  `routes.py`): the same engine call on the retainer's embedded spec, saved with
  the PC. A retainer-held book/scroll's modal (`SourceModal owner=`) uses them;
  Move stays the PC's world-aware route.

### Mental powers caster type

`mental` is a third caster type. No slot levels — a daily-use pool counter.
`spells_view`/`spell_lists_view` skip mental; a separate `mental_powers_view` →
`MentalPowersBlock` drives the Mental Powers section (pool pips, Use/Restore/
Reset, known-power list). Routes `/powers/{learn,forget,spend,restore,reset}`.
Kineticist is the only mental class (`data/classes/kineticist.yaml`, source
`carcass_crawler_1`, all on `data/spells/carcass_crawler_kineticist_powers.yaml`).

### Innate daily-use abilities (`aose/engine/innate.py`)

Non-caster analogue of the mental-power pool. A `ClassFeature` or `RaceFeature`
(or chosen `ChoiceOption`) carries `daily_uses: DailyUses` (`per_day: int`,
`scales_with_level: bool`, or `per_day_by_level: dict[int,int]` thresholds).
The banded count takes precedence and keeps a single counter across level-ups
(Chaos Knight's Hellish Strike: 1/day, 2/day at L5, 3/day at L10).
`innate_abilities(spec, data)` iterates `iter_reached`
and collects every feature with `daily_uses`, resolving the max against the
granting class's level. `CharacterSpec.innate_uses: dict[str, int]` tracks
uses-spent; `spend_innate`/`restore_innate`/`reset_innate` mutate it.
Routes `/character/{id}/innate/{spend,restore,reset}` mirror the powers routes.
`rest_night` and `rest_full_day` call `reset_innate`. Innate abilities that carry
a `spell_id` pointing to an arcane or divine spell are **routed into the unified
spell list** (`_routed_innate` → `spell_lists_view`) as `SpellRow` entries with
`source_kind="innate"`, labelled by their source (class/race). Non-spell innate
and mental-only spells remain in the "Innate Abilities" block. The sheet renders
each innate row as a pip row (ready/spent) that opens a `modal-innate-{id}`
overlay carrying Use/Restore forms. The actions **must** live in that standalone
modal, not inline in the row — the global overlay click handler intercepts any
click inside a `[data-modal]` trigger with `preventDefault`, so an inline Use
button would never submit.

### Carcass Crawler 2 / 4 / 5 content (`source: carcass_crawler_{2,4,5}`)

Pure-data import (no new mechanics — same shape as the CC1 duals). **Classes:**
Wood Elf (CC2, 10-level race-as-class, `spell_lists: [druid]` from L1, missile
`attack +1 ranged`, detect-secret-doors / ghoul-immunity / hiding text), Halfling
Hearthsinger (CC4, 8-level, `race_locked: halfling`, no caster, Foster-Friendship /
Lore / Read-Languages skill tables as feature text, Defensive Bonus `ac +2
large_attacker`), Halfling Reeve (CC4, 8-level, `race_locked: halfling`,
`allowed_alignments: [law]`, `spell_lists: [druid]` from L4, Goblin Slayer /
Wolf Hunter as conditional `attack`/`damage +1` grants — surfaced in the
conditional-attack breakdown), Arcane Bard (CC4, 14-level, **not** race-locked,
`spell_lists: [magic_user]` from L2, CS/HN/PP/RL skill tables), Ratling (CC5,
8-level race-as-class, semi-martial, skill tables, Prehensile Tail / Rat Affinity
text), Changeling (CC5, 10-level race-as-class, Back-Stab + Shape-Stealing text,
BE/HN/HS/MS skill tables). **Races:** Wood Elf (–1 CHA +1 WIS), Ratling (–1 CHA
+1 DEX), Changeling (–1 CON +1 CHA) — split-mode duals carrying their own grants.
New language: `dryad` (Wood Elf). The percentage/d6 skill tables are **feature
text only** (no skills engine), matching the acrobat/thief precedent.

### Carcass Crawler 3 content (`source: carcass_crawler_3`)

**Classes:** Beast Master (14-level, no race-lock, animal companion / speak-with-
animals), Dragonborn (10-level, breath weapon ×3/day, Scales +1 AC, `feature_choices:
draconic_bloodline` — pick/roll 1 from 5 colour options, each granting a
`save:vs:<type>` bonus), Mutoid (8-level race-as-class, `feature_choices: mutations`
— pick/roll 2 from 8, some granting synthetic weapons, one granting +2 AC),
Mycelian (6-level race-as-class, no armour, natural AC table via level-scaled `ac
set`, `fists` with `damage_per_level_die: d4`, `fungal_spores` with
`scales_with_level: true`), Tiefling (10-level race-as-class, `feature_choices:
fiendish_gifts` — pick/roll 2 from 10 innate spell-grants with `daily_uses`,
`feature_choices: fiendish_appearance` — 2 cosmetic-only flavour traits). **Races:**
Dragonborn, Mutoid, Mycelian, Tiefling — mirrors of the race-as-class content for
`separate_race_class` mode; no new languages beyond `deepcommon` (already present).

### Carcass Crawler 1 content (`source: carcass_crawler_1`)

**Classes:** Acolyte (scroll-only divine, `spell_lists: [cleric]`, no slots),
Mage (scroll-only arcane, `spell_lists: [magic_user]`, no slots, +2 AC
`granted_modifier`), Gargantua / Goblin / Hephaestan (race-as-class via
`race_locked`). **Races (Advanced):** Gargantua (–1 INT +1 STR, Resilience,
classes Assassin/Barbarian/Cleric*/Fighter/Thief), Goblin (+1 DEX –1 STR,
infravision 60', Resilience, Defensive Bonus, classes Acrobat/Assassin/
Cleric*/Fighter/Magic-user/Thief), Hephaestan (–1 STR +1 CHA, Listening /
Neuropressure only per races.md, classes Acrobat/Assassin/Cleric*/Fighter/
Illusionist/Magic-user/Thief). New languages: `hephaestan`, `language_of_wolves`.

---

## Inventory, containers & encumbrance

- **Inventory shapes** — `CharacterSpec.items: list[ItemInstance]` is the single
  flat list for all owned gear (plain, enchanted, and ammo). Each `ItemInstance`
  carries: `instance_id: str` (uuid4 hex), `catalog_id: str`, `location:
  StorageLocation` (default `carried`), `equip: str | None` (`"armor"`,
  `"main_hand"`, `"off_hand"`), `count: int`, `enchantment_id: str | None` (non-None
  → enchanted item), `loaded_ammo_id: str | None` (ranged weapon with loaded ammo).
  The old `inventory: list[str]` / `stashed: list[str]` / `equipped: dict[str, str]`
  / `loaded_ammo: dict` / `armor_tailored: bool` / `spec.enchanted` / `spec.ammo`
  side-tables are gone — equip-state, stack count, and location are fields on the
  instance. `armor_tailored` is now `ItemInstance.tailored: bool = True` on the
  body-armour instance. A weapon is equippable into `main_hand` when an instance with
  that `catalog_id` exists at `carried` and the slot is empty (or into `off_hand` with
  the `two_weapon_fighting` rule + `two_weapon_eligible` + `off_hand_eligible`). Hand
  budget: each item costs 1 or 2 hands (`hand_cost`); total cannot exceed 2. Gargantua's
  `one_handed_two_handed_melee` feature flag reduces two-handed melee weapons to 1 hand.
  Equip/unequip/validation go through `aose/engine/equip.py` (`equip()`, `unequip()`,
  `validate_wield()`). Slot accessors: `equipped_instance(spec, slot)`, `slot_item(spec,
  slot, data)`, `equipped_ref(spec)`. Sheet renders Equipped / Carried / Stashed by location.
- **StorageLocation** — `aose/models/storage.py` defines `StorageLocation(kind, id)`
  (`LocationKind = Literal["carried","stashed","animal","vehicle","container"]`) as a
  frozen pointer to where a value-stack (coins/gems/jewellery) or a container lives.
  `id` is the carrier/container `instance_id`; None for person-level buckets. Moving
  the container moves its contents for free — no per-item bookkeeping.
- **Containers** — `Container` catalog variant (`item_type: container`,
  `capacity_cn`, `weight_multiplier`) + per-instance `ContainerInstance`
  (`instance_id`, `catalog_id`, `location: StorageLocation`) on
  `CharacterSpec.containers`. Container's location may be carried/stashed/animal/vehicle —
  never "container" (no nesting). Carried containers contribute `own_weight +
  int(multiplier × raw_contents)` — a Bag of Holding (×0.06) at 10 000 cn weighs
  600 cn. Container contents now include coins/gems/jewellery stowed inside (counted
  via container, not as top-level treasure). Capacity uses raw item weight.
  `move_container(spec, id, dest)` in `storage.py`. UI: inline collapsible rows,
  button/dropdown-only.
- **Movement engine** — `aose/engine/storage.py` is the single movement vocabulary
  and the single front door for all owned-thing movement. Public API:
  `move_thing(spec, category, ref_id, dest, *, count=None, src=None, data=None)` —
  dispatches on `category` (`item`, `container`, `coin`, `gem`, `jewellery`, `magic`,
  `enchanted`, `ammo`, `source`). Also: `add_item` (the single stackable-aware add
  front door — `add_item(spec, catalog_id, count, loc, data)` appends or merges into
  an existing same-`catalog_id` stack at `loc`, used by buy/grant/kit so the merge rule
  lives in one place), `consume_item(spec, instance_id)` (removes exactly one unit from
  a stacking item and prunes the stack at zero, clearing any weapon's `loaded_ammo_id`
  when its last ammo is spent — searches the PC world then every retainer world),
  `move_container`, `move_coins`, `add_coins`, `convert_coins`, `move_valuable`. All
  mutate `spec` in place. `StorageError(ValueError)` routes to HTTP 400.
- **World-aware container resolution** — a container's contents and capacity are read
  in the *world that owns the container*, not always the PC's. `_container_owner(spec,
  container_id, data)` finds whether a `StorageLocation(kind="container")` target lives
  in `spec` or in some `retainer.spec`, and returns that owning spec; capacity checks
  and content listing run against it, and a cross-world move (PC item → a
  retainer-owned backpack, or back) lands the item in the destination's owning world.
  This is what fixed bug 3 (`no container with id` / over-fill counted against the wrong
  world). `_check_capacity(spec, dest, added_cn, data)` is the single
  capacity gate: validates container/animal/vehicle load against the resolved owner;
  skips when `dest.kind` is `carried`/`stashed`/`retainer` or when `data is None`.
  `location_load_cn(spec, loc, data)` is the shared carrier-load helper used by both
  `_check_capacity` and the encumbrance container loop. The old per-category helpers in `shop.py`
  (`stash`/`unstash`/`stow`/`take_out`/`stash_container`/`unstash_container`) and
  the companions load/unload helpers (`load_onto_animal` etc.) are deleted; every
  move goes through `move_thing`. HTTP front door: `POST /inventory/move` (character
  sheet) and `POST /wizard/{id}/inventory/move` (wizard). Imports only models +
  currency — no cycle risk. `encumbrance` ↔ `storage` cross-imports stay
  function-local to avoid cycles.
- **Stackable gear** — `AdventuringGear.bundle_count: int = 1`. `buy_item()` grants
  `bundle_count` units for one price (auto-merges into an existing carried stack);
  `add_free_item()` grants one bundle free. Sell removes 1 unit, returns
  `int((cost_gp / bundle_count) / 2)`; refund removes a full bundle, returns
  `cost_gp`. Gear data is book-faithful; the encumbrance engine uses a flat **80 cn**
  for any `AdventuringGear` item, so per-item `weight_cn` is dead data and is not
  fabricated.
- **Encumbrance** (`aose/engine/encumbrance.py`) — two AOSE-faithful modes.
  **Basic** = `_BASIC_TABLE{(armour_cls, carrying_treasure)} → move` (over-1600
  treasure → immobile; `CharacterSpec.carrying_treasure` toggle). **Detailed** =
  single-axis by total weight (bands 400/600/800/1600 → 120/90/60/30/0'); total =
  `treasure_weight_cn` + `equipment_weight_cn`. Encumbrance counts only **Carried**
  coins and valuables (not stashed, not on carriers). Container weight calculated via
  `location_load_cn(spec, carried_loc, data)` from `storage.py` — same helper used
  by `_check_capacity`, so container load is a single definition. Magic items band on
  `banding_weight_cn` (raw − `carry_capacity_bonus`) while displaying raw carried
  weight; enchanted armour weighs half. `EncumbranceTable` reshaped accordingly.

---

## Currency, treasure & valuables

- **Located coin stacks** — `CharacterSpec.coins: list[CoinStack]`. Each
  `CoinStack(denom, count, location: StorageLocation)` is at most one stack per
  `(denom, location)` — empty stacks are pruned by the movement engine.
  `aose/engine/currency.py`: `DENOMINATIONS`/`RATES`,
  `carried_coins`, `total_value_cp`, `total_value_gp` (all locations, for wealth
  readout), `coin_count(carried_only=True)` (encumbrance weight — Carried bucket
  only), `convert_amount` (pure: raises `CurrencyError` on non-whole result). Routes:
  `/coins/add` (grants into a location), `/coins/convert` (per-stack conversion),
  `/inventory/move-coins` (transfer between locations).
- **Shop spend** — `shop.spend(spec, cost_gp)` debits **Carried** coins only,
  lowest-denomination-first. Tries exact payment first; if unavailable, pays the
  smallest whole-gp overshoot and returns change in gp. Raises `InsufficientFunds`
  (HTTP 400) when total carried value < cost. `buy_item`/`add_free_item`/`sell_instance`/
  `sell_container` are spec-mutating helpers that operate on `spec.items` (and
  `spec.containers` for containers). `sell_instance` is instance-keyed; the old
  catalog-keyed `sell_item`/`sell_from_stash` have been deleted.
- **Treasure weight** — gems 1 cn, jewellery 10 cn (**Carried only** — stashed /
  on-carrier treasure adds zero to PC encumbrance). Carried treasure magic items:
  potions 10 / wands 10 / rods 20 / staves 40 / scrolls 1, derived by category +
  id-prefix in `treasure_item_weight`. Magic items, enchanted gear, and ammo are also
  **Carried-only** for encumbrance: only instances at `StorageLocation(kind="carried")`
  or stowed inside a carried container count toward PC load.
- **Gems & jewellery** — `GemStack` + `JewelleryPiece` each carry a
  `location: StorageLocation` (default Carried). `add_gem`/`add_jewellery` accept an
  optional `location` param. `valuables_weight_cn` counts only Carried gems/jewellery.
  `total_value` sums all locations (for the wealth readout). `total_wealth_gp` (in
  `valuables.py`) = `total_value_gp(spec)` + `total_value(spec)`, excluding retainers
  (they own their own purse). Route `/inventory/move` re-homes gem stacks
  (merging same-value/label stacks at destination) or jewellery pieces via `move_thing`.
- **Top-level inventory groups** — `sheet.inventory_groups: list[TopLevelGroup]`
  (Carried, Stashed, one per animal, one per vehicle, one per retainer) with
  `loose`, `coins`, `treasure_gems`, `treasure_jewellery`, `containers`, `magic_items`,
  `enchanted`, `spell_sources`, `ammo` sub-lists, plus rich display lists
  `equipped_attacks` (AttackProfile), `equipped_worn` (EquippedRow), `equipped_magic`
  (MagicItemView). `magic_items`/`enchanted`/`ammo` are **location-bucketed**: each
  group contains only the instances whose `StorageLocation` matches that group's owner.
  Container views (`ContainerView`) additionally carry `stowed_magic`, `stowed_enchanted`,
  `stowed_ammo`, `stowed_coins`, `stowed_gems`, `stowed_jewellery`, `stowed_spell_sources`
  sub-lists for pointer types stored inside that container. Each group carries an `OwnerCaps` descriptor
  (`has_equipped`, `can_wield`, `can_stash`, `class_filter_equip`, `bucket_label`) that
  drives the three-section pane layout (Equipped · Coins · Carried/Stowed) without any
  per-owner template branches. `build_inventory_groups(spec, data)` in
  `aose/sheet/view.py` builds this. `sheet.total_wealth_gp: int` for the wealth
  readout. The inventory box is the single interaction hub: every owned-item action
  (equip/unequip, stash/unstash, move, use-as-container) is performed from here;
  `use_as_container(spec, owner, item_id, data)` in `aose/engine/storage.py` promotes
  a loose Container string to a `ContainerInstance`. The box renders as a collapsible
  accordion (one `<details class="inv-pane">` per group, Carried open by default).
  Spells / Mental Powers / Innate Abilities in a full-width `.spells-fullwidth` grid
  below. The Possessions accordion lists the PC's own locations only (Carried,
  Stashed, each animal/vehicle — carriers always, even empty, with a `card ☞`
  header link); a retainer's group renders on their own sheet instead (see
  Companions & Holdings). All container/item/pointer-type moves go through the
  single route `POST /inventory/move`. Retainer containers are handled via
  `_find_container_anywhere` (searches `spec.containers` then all
  `retainer.spec.containers`). Per-item modals (`pages/sheet/ItemModal.svelte`)
  expose **Sell ▾ + Drop** for the person buckets (carried/stashed) on top of the
  gated equip/move actions; carrier & retainer loose rows keep Move + their gated
  equip only.
- **Coin / gem / jewellery modals** — coin stacks, gem stacks, and jewellery pieces
  in the box are **clickable → per-stack modals** (`CoinModal` / `GemModal` /
  `JewelleryModal` in `pages/sheet/`), rendered for every group (a retainer's too) by
  `InventoryModals.svelte`. Coin modal: Convert ▾ (`/coins/convert`), Move ▾ (`/inventory/move`),
  Adjust / Drop-all (`/coins/add`, signed). Gem modal: Sell one / Sell all
  (`/gems/sell`, `/gems/sell-all`), ±1 (`/gems/adjust`), Move ▾ (`/inventory/move`),
  Drop (`/gems/remove`). Jewellery modal: Mark damaged/intact
  (`/jewellery/toggle-damaged`), Sell (`/jewellery/sell`), Move ▾, Drop
  (`/jewellery/remove`). All Move controls use the unified `ActMove.svelte`; destination list comes from `move_targets(spec, data)` (a flat
  `[{kind, id, label}]` covering all carriers + containers + stash). Magic item modals
  also gain Move ▾ for unequipped/stowed items. Coin weight still appears only for
  Carried; the pane summary bar shows a `count denom` inline tally. The wizard box
  passes `manageTreasure={false}` to `InvPane.svelte` (no draft-scoped treasure routes), so
  its treasure rows stay non-clickable. A retainer's treasure (in `retainer.spec`)
  uses the same routes: `loc_kind="retainer"` / the gem's own id resolve to their
  world (see Retainers engine).
- **Action dispatcher** — `aose/engine/inventory_actions.py` is the single code path
  for equip/unequip/sell/charge/note across all three item substrates (`item` plain,
  `enchanted`, `magic`). The five POST routes `/inventory/{equip,unequip,sell,charge,note}`
  (plus `/inventory/move`) are registered on both the character-sheet router and the
  wizard router; the old `/equipment/equip|unequip|equip-magic|…|equip-enchanted|…`
  routes have been deleted. Forms post `category` + `instance_id` (+ `mode`/`op`/`note`);
  the dispatcher branches on `category`. `consume_item` has its own `POST
  /inventory/consume` route (remove one unit of a stacking item). A contract test
  (`tests/test_inventory_box_contract.py`) guards the rendered-form↔route field contract so
  the silent-404 class of bug cannot recur; it also asserts that every per-instance
  action form rendered for container/animal/retainer contents carries a **non-empty**
  `instance_id`/`item_id`/`denom` (the regression guard for the bug where a contents row
  submitted `no item instance ''`).
- **Single per-instance row + `StackActions` component** — `_instance_row(inst, data, …)`
  in `aose/sheet/view.py` is the *one* function that builds a per-instance row view; the
  same source feeds loose rows, carrier/retainer rows, and container contents, so equip
  eligibility and action wiring are defined once. On the client side, `pages/sheet/StackActions.svelte`
  is the canonical stackable UI: one qty number-box bound into the hidden `count` of
  the chosen action, then a Move dropdown (auto-submits) plus
  optional Sell / Drop / Consume forms. Items, ammo, coins, and gems all render through
  it — there is no per-substrate stack UI. **Known boundary:** gems support move-by-count
  through `StackActions`, but `/gems/sell` still sells the whole stack (the route takes
  no `count`), so gem sell-by-count is not yet wired.
- **Move-route robustness** — `_loc(kind, id)` in `routes.py` builds the
  `StorageLocation` for `POST /inventory/move` (and `/coins/add`, `/coins/convert`),
  mapping a bad/empty kind to HTTP 400 (Pydantic `ValidationError` would otherwise
  surface as 500). The single `move_thing(spec, category, …)` dispatcher in
  `aose/engine/storage.py` handles all owned-thing categories (`item`, `container`,
  `coin`, `gem`, `jewellery`, `magic`, `enchanted`, `ammo`).
- **Shared action controls** — `pages/sheet/ActMove.svelte` (move form over the flat
  `move_targets` list from the sheet's `inv` context; auto-submits on pick, or a count
  box + Move for stackables) and `MoveDest.svelte` (the destination picker). One-shot
  buttons and ±1 steppers are plain inline forms. Button sizes follow a CSS scale: `.btn` (modal default 10px), `.btn-inline`
  (row/inline-form 9px), `.btn-tool` (toolbar 9px, light-on-dark), `.btn-cta` (wizard
  CTA 11px); `.btn.tool` is aliased to `.btn-tool` for call-site compatibility.

---

## Identity: languages, literacy, secondary skills

- **Language registry** — `LanguageData.names: dict[str, str]` maps every id to
  its book-authoritative display name; `display_name(id, lang_data)` does registry
  lookup with a title-case fallback. `data/languages.yaml` `additional:` is a list
  of ids.
- **Granted languages** — `granted_languages(spec, data)` walks race features (all)
  and class features (level-gated) collecting `feature.mechanical["languages"]`
  ids (gnome burrowing-mammals tongue, druid's `druidic`). Granted tongues appear
  in the known list but never in the INT-pick learnable list; the wizard shows them
  under "Granted:".
- **Literacy** — `literacy(spec, data)` → `illiterate` (INT ≤ 5) / `basic`
  (6–8) / `literate` (≥ 9). `mechanical.illiterate_below_level` forces illiterate
  until that level (barbarian: `2` → illiterate at level 1 only).
- **WIS magic-save modifiers** — `wisdom_save_modifiers(spec, data)` builds
  synthetic `Modifier`s from effective WIS: unconditional on `save:spells`/
  `save:wands`; conditional (`magical`) on `save:death`/`save:paralysis`; never on
  `save:breath`.
- **Secondary skills** — `SecondarySkillEntry` (`{name, weight≥1, roll_twice}`),
  `data/secondary_skills.yaml` is the exact d100 table (loader validates the sum =
  100 and exactly one roll-twice). `aose/engine/secondary_skills.py`:
  `selectable_names` (excludes roll-twice), `roll(entries, rng)` (weighted; roll-
  twice expands to two distinct trades, never nests), and the press-at-a-time
  `roll_step(entries, history)` / `resolved(history)` the wizard uses (the d100 is
  a real recorded die). `CharacterSpec.secondary_skills: list[str]`. Roll-first:
  `GET /identity` never auto-rolls; each `POST /identity/skill-roll` rolls once
  into `draft["skill_rolls"]` (`{value, name, status: kept|roll_twice|reroll}`);
  "roll for two skills" asks for two more presses, and a repeat trade or a further
  roll-twice is shown struck and rolled again. `draft["secondary_skill"]` appears
  only once settled (strict locks it then; non-strict re-roll starts over). `POST /identity` requires the skill to be present before
  advancing; non-strict accepts a manual dropdown override.

---

## Characters, leveling & play state

- **Multi-classing** — free-form (Multiple Classes optional rule; no combo
  allowlist). Wizard offers up to 3 classes when `multiclassing` +
  `separate_race_class` are on, each gated by ability requirements +
  `demihuman_class_restrictions`. **XP is per class** (`ClassEntry.xp`, not a
  global). `grant_xp(spec, data, amount)` (`leveling.py`) splits evenly, scales
  each share by that class's prime-requisite multiplier, floors, clamps ≥ 0;
  clawbacks split evenly without the multiplier.
- **Prime-requisite XP bonus** — `prime_req_bonus_pct(cls, abilities)`
  (`leveling.py`) is the single source of the +5%/+10% experience adjustment
  (`_prime_req_multiplier` = `1 + pct/100`; `ClassAdvancement.xp_bonus_pct`
  surfaces it on the sheet's XP track). AOSE states this rule *per class*, and
  multi-prime classes vary (one ≥13 vs both ≥13 vs a specific ability ≥16, …),
  so it is **data-driven**: each multi-prime `CharClass` carries
  `xp_bonus_tiers: list[XpBonusTier]`, an ordered list of `{bonus_pct, any_of}`
  tiers where `any_of` is OR-of-AND requirement sets (`{AB: min, …}`). The
  highest satisfied tier wins; no match → no adjustment (tiered classes carry
  **no** low-score penalty — the book states only bonuses for them). Classes
  with no tiers (single-prime, or none) fall back to the standard single-ability
  XP table on the lowest prime score — the only path that still applies the
  −10%/−20% low-score penalty. **HP** recomputes from raw rolls + effective CON: per gain-event
  `max(1, event_roll_sum / N + CON_mod)` summed as exact `Fraction`s, floored once
  (order-independent; N=1 = the old single-class formula). `hp_remainder` exposes
  the leftover. Saves/THAC0 take the best across classes.
- **Current HP** — `CharacterSpec.damage_taken` (current = `max(0, max_hp −
  damage_taken)`, dead derived from current 0). `aose/engine/hp.py`: `current_hp`/
  `is_dead`/`apply_damage`/`apply_healing`/`set_current_hp`. Routes `/hp/{damage,
  heal,set}`.

---

## Content sources & optional rules

- **Sources** — `Source` model + `data/sources.yaml` (OSE Classic Fantasy + OSE
  Advanced Fantasy + Carcass Crawler 1–5 + Demonic Grimoire, Necrotic Gnome). A
  `source` field on `ItemBase`/`Race`/`CharClass`/`SpellList`/`Enchantment`/
  `Spell` defaults to `ose_classic_fantasy`; only non-Classic entries carry their
  own id. `ItemBase.additional_sources` records identical reprints under the
  same catalog ID; the shop includes an item when any listed source is enabled,
  and category discovery counts every listed source. This keeps shared
  inventories, proficiencies and enchantments on one identity without duplicate
  shop rows. `CONTENT_CATEGORIES = ("classes", "equipment", "magic_items")` in
  `aose/models/ruleset.py`. `RuleSet.disabled_content: list[str]` stores
  `"{source_id}:{category}"` keys for disabled content; Classic is never added.
  `aose/engine/sources.py`:
  `CLASSIC_SOURCE_ID`, `content_enabled(source_id, category, ruleset)`,
  `source_content_categories(data)` (derives categories from loaded data — no
  per-item tagging). Gated in wizard race/class steps, spell candidates,
  `shop_categories`, `_enchant_choices`. Mid-wizard, changing `disabled_content`
  clears orphaned race/class picks via `_apply_rule_changes`.
- **Demonic Grimoire** (`ose_demonic_grimoire`) adds Chaos Knight, Cultist,
  Demon Hunter and `tiefling_demonic_grimoire` as both race and race-as-class.
  The latter is labelled “Tiefling (Demonic Grimoire)” alongside the unchanged
  CC3 Tiefling. Class data includes complete XP/combat/save/spell progressions,
  commanding and skill tables, alignment restrictions and feature text. Demonic
  heritage grants two distinct weighted appearance traits and two gifts; daily
  gifts use innate counters and supported spell references. Hunter attack/damage
  bonuses remain conditional against demons; resistance is a situational save
  note. Standard HD apply; optional Advanced HD are documented in feature text.
  The supplied equipment excerpt adds brass brazier, ritual candle and weapon
  chain in `data/equipment/demonic_grimoire.yaml`; candles, chalk, parchment
  (`paper`), garotte and whip share their existing CC3 catalog IDs via
  `additional_sources`. Gear retains the flat encumbrance allowance and bundle
  purchases grant 10 candles, 10 chalk sticks or 2 sheets. The weapon chain is
  distinct from utility gear `chain_10ft`; its melee/blunt qualities supply STR
  modifiers and cleric access. Entangle's reference includes -2 AC, a save each
  round and no attacking while entangling; chain/whip descriptions require a
  choice of damage or entanglement. Cultist now permits dagger, garotte and
  staff throughout proficiency, shop and equip flows. Unprovided spells and
  ritual procedures remain book references. Creation
  proficiency requirements are capped at the choices the catalog can offer;
  any remaining earned slots stay unspent on the sheet. Once all available
  proficiencies/specialisations are known, the sheet explains the reserved
  capacity instead of showing an unusable picker.
- **Optional rules** — every flag in `RuleSet` is integrated end-to-end. The
  settings page never renders a "pending" badge (a regression test guards this).
- **Manual rolls + Strict Mode** — abilities, HP, starting gold, per-table feature
  choices, and the secondary skill each require a deliberate Roll press. Strict Mode
  (default `True`) locks each roll after one press; off = free re-rolls. A hopeless
  ability set (`subpar` or any score 3) re-enables the Roll button under strict.
  Back-nav gates: rolling abilities locks the rules step; rolling HP locks every
  step before HP (`class_setup`) — gates show a 🔒 breadcrumb state.
  HP is rolled a press at a time (`_roll_hp_step` in `wizard.py`): a set is one
  hit die per class; Blessed humans roll a second set on a second press and keep
  the larger sum (ties keep the first); under *re-roll 1s & 2s* each press first
  re-rolls only the latest set's dice still under 3, so the player sees every low
  die. `draft["hp_sets"]` (draft-only) keeps each die's result history (last value
  counts); `hp_roll` / `hp_rolls` appear only once every set is settled, and a
  partial roll already locks the earlier steps under Strict Mode. Non-strict
  *Re-roll HP* starts over from the first set.
- **Class Setup — consolidated advance** — `POST /{id}/hp` is the single "Next"
  handler. Sections present in the consolidated form declare themselves via hidden
  `<input name="section" value="...">` markers (values: `proficiencies`, `spells`,
  `features`); the handler runs `_apply_proficiencies` / `_apply_spells` /
  `_apply_feature_overrides` for each declared section, then saves and advances via
  `_next_incomplete_step`. The per-section routes (`/proficiencies`, `/spells`,
  `/feature-choices`) remain for backward-compat. Client-side `csValidate` enables
  the Next button only when all selection counts match their server-declared
  requirements (`data-required` attributes on `.prof-table` and `.card-grid`).
  `draft["_feature_choice_group_ids"]` (set at class-pick time) lets
  `_feature_choices_complete` determine completeness without threading `data` into
  `_next_incomplete_step`. `feature_choices_done` is retired.
- **Pending picks (remembered as made)** — on the multi-section steps every
  selection is posted as it is made (`savePicks` in `lib/state.svelte.js`, a queued
  JSON `POST /{id}/picks/{step}` → 204, no re-render), so a roll that refreshes the
  page, or leaving and returning, keeps it. Class Setup picks can't touch the
  canonical keys early (their presence marks a section done), so they wait in
  `draft["picks"]["class_setup"]`, keyed like the form fields (`weapon`,
  `specialise`, `spell_<cid>`, `cantrip_<cid>`, `choice_<gid>`, `param_<opt>`; a
  present key is authoritative, `[]` = none) and `_overlay_class_setup_picks` lays
  them over the page. Next validates and saves for real, then drops them; a feature
  roll drops its group's pick; downstream clears and any rules change drop all.
  Identity writes name/alignment/languages straight through (as the skill roll
  did) and holds only the skill dropdown pending. Rules is a single settings form
  and deliberately not auto-saved (each save can cascade-clear later steps).
- **Next gating** — every step's Next is disabled until the step is complete:
  Race/Class until a pick (`SelectOne`'s bindable `count`), Adjust until balanced,
  Class Setup until HP settles and every section is exactly spent (incl. option
  parameters), Identity until name + alignment (+ the skill roll when on).

---

## Sheet & UI

### Front end (Svelte, no page reloads)

- **Shape** — every page is a Svelte 5 component in `frontend/src/pages/`
  (`Sheet.svelte` + `pages/sheet/*`, `Wizard.svelte` + `pages/wizard/*`,
  `pages/campaigns/*`, `Index`, `Settings`), registered by name in
  `pages/registry.js`; shared pieces live in `frontend/src/components/`. Vite
  builds the browser bundle straight into `aose/web/static/app/` (`app.js`,
  `app.css`, fixed names — static is served `no-cache`) and a Node SSR module into
  `frontend/dist-ssr/`. Both are build output (gitignored); the Docker image builds
  them in a Node stage. Without a build the shell shows a "front end not built" notice.
- **Server contract** (`aose/web/spa.py`) — routes keep their URLs and contexts
  and call `page(request, name, context)` instead of a template. A request with
  `X-AOSE-SPA: 1` gets the JSON payload `{page, url, data, session, versions}`;
  anything else gets the HTML shell with that payload embedded
  (`<script id="aose-initial">`), so first paint needs no second request.
  Responses carry `Vary: X-AOSE-SPA` + `no-store` (Back must never resurrect JSON
  as a document). POST routes still mutate and 303; `SpaRedirectMiddleware` turns a
  3xx on an app request into `200 {"redirect": location}` so the client sees the
  target and its `#modal-…` fragment. Payloads go through `jsonable_encoder`, which
  drops plain `@property` values — expose derived model values as `computed_field`.
- **Client cycle** (`frontend/src/lib/state.svelte.js`) — `visit(url)` GETs a
  payload and pushes history; `submit(form)` POSTs `FormData`, follows the
  redirect, and renders the result. Requests run one at a time through a queue,
  and hosted forms are stamped with the character's `revision`/`identity` from
  `versions` (optimistic concurrency without the old HTML rewriter).
- **3D dice** — the server stays authoritative. `aose/engine/dice.py` keeps a
  request-scoped *tray* (`contextvars`): every physical die the engine draws
  (`roll`, `roll_die`, `roll_hp` — the kept die only, `roll_3d6_*`) is recorded
  as `{sides, value}` when sides ∈ {2,3,4,6,8,10,12,20,100}; odd table picks
  (`1d7` rows, weighted `random.choices`) are not dice and are not recorded.
  Roll code must draw through `dice._die`/`dice.record`, not bare `randint`, to be
  shown; `dice.unrecorded()` suspends the tray for rolls with no on-screen readout
  (retainer hire and promotion). `SpaRedirectMiddleware` opens the tray per app request and adds
  `"dice"` to `{"redirect"}`. On the client, `handle()` starts
  `rollDice(dice)` (`lib/dice.svelte.js`) in parallel with GETting the target and
  commits only once the dice settle. The library (`@3d-dice/dice-box-threejs`,
  three.js + cannon-es; predetermined `NdS@v,…` notation, d100 = tens die + d10)
  is a lazy chunk warmed on idle, never imported in SSR; any failure or a 9 s
  timeout just skips the show. Two library patches live there: the forced-d4
  result is cleared (0.0.12 bug) and d4 numerals are drawn larger. Mode
  (`sound`/`silent`/`off`, `localStorage aose.dice`, default off under
  `prefers-reduced-motion`) is the plaque's `DiceToggle`. Sounds are self-hosted
  in `aose/web/static/dice/sounds/`. So only 3d6 tumble at a time, the wizard
  rolls abilities one score per press (`POST …/abilities/roll` rolls the next of
  STR→CHA into `draft["ability_dice"]`; `draft["abilities"]` appears only with all
  six, so downstream code sees a full set or none). *Roll again*
  (`POST …/abilities/reset`) shows once all six are in, wipes them and restarts at
  STR; under Strict Mode only a hopeless set may start over, and the first roll
  already locks the rules step. HP and the secondary skill follow the same rule: any
  extra or re-rolled die (Blessed's second set, 1s & 2s, "roll for two skills")
  is a press of its own, so the player throws it.
  `lib/events.js` installs the document listeners: same-origin links and every
  form submit go through the cycle (a component vetoes with `preventDefault`,
  e.g. a confirm), Back/Forward re-fetch. Native URLs — `/static`, login/logout,
  `…/export`, `…/pdf`, `…/print`, `?print=1` — load normally.
- **Reload semantics** — the DOM persists across actions, so state the old full
  reload reset is reset explicitly: `app.dataVersion` bumps on every payload and
  pending picks (qty, move destination, sell mode, wizard card picks) are writable
  `$derived`s keyed on it; forms with static defaults opt into `data-reset`
  (`form.reset()` after success); a few forms remount under `{#key app.dataVersion}`.
  A different page (name + path) remounts the page component and scrolls to top.
- **Overlay controller** (`frontend/src/lib/overlay.svelte.js` +
  `components/Overlay.svelte`) — single-open drawer/modal/popover, triggered by
  `data-drawer`/`data-modal`/`data-pop`, dismissed by Esc/scrim/`data-close`.
  After a successful submit a modal/popover closes (as the reload did) but a
  **drawer stays open** at the same tab and scroll; a redirect fragment
  (`#modal-levelup-fighter` after a level-up roll) reopens that overlay.
  `Overlay.svelte` wraps its content in `<div class="ov-card parch">`, torn by a
  clip-path seeded from the overlay id; the outer element keeps every class/id the
  controller reads. Closed overlays are `pointer-events:none`.
- **Look: the Sheaf** (mid-transition, spec `2026-12-02-sheaf-ux-glowup-design`) —
  `aose/web/static/sheaf/{tokens,chrome,parts}.css` load after the old zine sheets in
  both shells (`spa._STYLESHEETS`, `base.html`). `tokens.css` re-points the old zine
  tokens (`--sheet`, `--stamp`, `--display`, …) to sheaf values, so pages not yet
  redesigned still read as parchment; stage 7 drops the aliases with the zine CSS.
  Both shells render the brass `.plaque` (phone ☰ `details.menu`), a `.page-lay`
  holding a backing `.page-paper` parchment layer behind an unstyled `main.page`
  (never put filter/clip-path/z-index on main or its wrapper — overlays are fixed
  inside it), and the `.credits` footer. Deterministic helpers (`seedFrom`,
  `tornPolygon`, `lean`, `railState`) live in `frontend/src/lib/sheaf.js`, unit-tested
  by `node --test` via `tests/test_frontend_unit.py`. Fonts/icons/images are
  self-hosted; credits in `aose/web/static/CREDITS.md`.
- **Test-time SSR** (`aose/web/ssr.py`, `frontend/ssr-server.mjs`) — with
  `AOSE_SSR=1` (set by `tests/conftest.py`) one long-lived Node process renders
  each payload into the shell, so HTML assertions check the real components.
  Hydration anchors are stripped. `conftest` rebuilds the bundle when any
  front-end source is newer, so the suite needs Node/npm. Production never SSRs.
  Svelte escapes only `&`, `"` and `<` in attributes (assert `&lt;table`, not
  `&lt;table&gt;`).
- **Jinja that remains** — `sheet_print.html` (+ `campaigns/_sheet_gameplay.html`)
  for print/PDF, public shares and the read-only campaign sheet (embedded via
  `iframe srcdoc`), and `auth/login.html` (+ `base.html`).
  `sheet_print.html` groups its sections into `.pg` sheets (`data-sheet` I The Record,
  II Particulars, III Possessions, IV Grimoire when `spell_lists`/`mental_powers`, and
  `ledger` — the Campaign Ledger, from `_sheet_gameplay.html` — in campaign view). Its
  inlined `print.css` lays the sheets on the desk on screen (no tabs, no script) and
  prints one landscape Letter page per sheet, ink only. Still no form, no link.
- **Campaign ledger sheets** — `pages/campaigns/Shell.svelte` adds `.leafpage.ledger`;
  `aose/web/static/sheaf/ledger.css` re-skins the existing campaign markup (`.group`
  → banderole banner over ruled lines, `.btn` → gem action, ruled tables).

### Sheet

- **The sheaf** — `frontend/src/pages/Sheet.svelte` composes fixed 1100 × 850 sheets in
  `components/sheaf/Sheaf.svelte`: I The Record (`pages/sheet/RecordSheet.svelte`), II
  Particulars, III Possessions, IV Grimoire (only with `spell_lists` or `mental_powers`).
  The stage (1180 × 890) is scaled by `fitScale` to the window; each sheet has its own
  divider tab (`role=tab`, staggered); choosing one plays the C5 pull-out/lay-down
  shuffle (WAAPI, with a timeout guard so a stalled timeline never locks the sheaf);
  ←/→ PgUp/PgDn step in reading order; lower sheets are `inert`; `#sheet-n` opens a
  sheet on load (read only, never written). Overlays stay outside the stage (it is
  transformed). Lists whose length depends on play sit in `components/sheaf/ScrollArea.svelte`
  (inked rail via `railState`; blank ruled lines fill the rest); banderole headings are
  `Ribbon.svelte` (`lean`). Styles: `aose/web/static/sheaf/sheet.css`, every rule scoped
  under `.sheaf`; the sheet page sets `.page-lay.bare` so the backing parchment hides.
  Possessions reuses `InvPane` per location (all overlay ids unchanged); the purse shows
  Carried coins only; the encumbrance bar marks `EncumbranceTable.thresholds`. Delete
  lives on the roster (`components/DeleteCharacter.svelte`, `modal-delete-{id}`), not the sheet.
  **Phones** (≤ 900px): the stage is untransformed, each folio scrolls itself with an
  `InkRail` (`class=leafbar`) down its right edge, divider tabs sit along the bottom, grids
  go single-column and list areas cap at six rows; `ScrollArea` measures the cap
  (`capState`) and offers "… n more ☞", which opens the list full-screen (`.sa.open`).
  **Company** (Possessions) is `pages/sheet/CompanyList.svelte`; each row lays a companion
  card (`pages/sheet/CompanionSheets.svelte`, `modal-companion-{id}`, `data-keep-open`
  so its own forms post without closing it). Hiring is `modal-hire` (`HireRetainer bare`).
  A retainer's full sheet replaces the PC's sheaf in place — see Companions & Holdings.
- **Design system** — one language, the sheaf: stylesheets under
  `aose/web/static/sheaf/` (`components.css`, `tokens.css`, `chrome.css`, `parts.css`,
  `sheet.css`, `pages.css`, `ledger.css`), fonts self-hosted under
  `aose/web/static/fonts/` (Uncial Antiqua, IM Fell English, Alegreya, Alegreya Sans SC).
  The zine sheet, `wizard_cards.css`, `campaigns.css` and the Oswald/Bitter fonts are
  gone. **Read `docs/STYLE-GUIDE.md` before any sheet/UI work.**
- **Acquisition drawer** — `components/EquipmentUI.svelte` is acquisition-only: Shop
  (always, default open), Enchant (gated `magic_acquisition`), Scribe (gated
  `spell_sources`, `components/SpellSourceAdd.svelte`), Treasure (gated `valuables`;
  **acquisition only** — Add-coins / Add-gem / Add-jewellery forms; management of
  existing stacks lives in the box's per-stack modals).
  An "Other Possessions" add-form in the Shop footer adds custom text items to Carried.
  All owned-item management (equip/stash/move/sell) is in the inventory box, not the
  drawer. The wizard equipment step renders the inventory box above the drawer and a
  "Next: Review" continue button below (only the Shop tab is available in the wizard).
  The wizard shop is **buy-only** (`shop_allow_add=False` suppresses the free "add"
  button) and **hides magic items** (`include_magic=False` passed to
  `shop_categories`). Both shops surface a `class_allowed` "Not usable" indicator on
  equippable items the character's class cannot use.
- **Print sheet** — `sheet_print.html` mirrors the live sheet; conditional AC/
  attack/save lines and situational `vs:*` bonuses appear as footnotes.
- **`build_sheet(spec, data) -> CharacterSheet`** (`aose/sheet/view.py`) assembles
  every derivation. Block models (`SpellListBlock`, `SpellListLevel`, `SpellRow`,
  `MentalPowersBlock`, `ACBreakdown`, `AttackBreakdown`, `SaveBreakdown`,
  `EncumbranceTable`, etc.) live alongside it / in their engine modules.
  `spell_lists_view` returns one `SpellListBlock` per caster type (arcane/divine),
  merging class spells, scrolls, and spell-backed innate abilities into a single
  `SpellRow` list per level. Source labels show only when a block has 2+ distinct
  sources (`show_labels`). `pages/sheet/SpellRow.svelte` / `SpellModal.svelte`
  render every row uniformly.
- **Per-item modals** — every clickable entry in the inventory section (carried/
  stashed/equipped gear, containers, ammo, worn magic items) opens a dedicated
  `overlay modal` (`pages/sheet/InventoryModals.svelte` → `ItemModal`,
  `ContainerModal`, `MagicModal`, `AmmoModal`, …) showing properties via
  `components/DetailCard.svelte` (`item_card()` stats + markdown description) and
  safe management actions (equip/unequip, stow, stash/unstash, load/unload ammo,
  use-charge). Destructive actions (drop/sell/refund) are **drawer-only** — never in
  a sheet modal.
- **`showRemove` boundary** — `pages/sheet/InvRowActions.svelte` accepts
  `showRemove` (default true). Sheet modals pass `false`; the management drawer uses
  the default. Move/sell/drop/consume all ride `StackActions.svelte`.
- **Launcher modals** — equipped weapons that accept ammo expose a Load
  `<select>` + Unload form in their modal, keyed by `manageable_item_id` /
  `ammo_load_options` (both use the plain catalog weapon id).
- **Shop expander** — `ShopItem.detail` (populated by `item_card(i)` in
  `shop_categories`) renders in a `row-detail` expander row toggled locally (same
  pattern as drawer inventory rows); the toggle ignores clicks inside
  forms/buttons. `shop_categories` accepts `include_magic`, `allowed_weapons`,
  `allowed_armor`, and `allow_shields`; each `ShopItem` carries `class_allowed`
  (via `class_allows()`).
- **Wizard "Select one" menus** — race/class choices (`pages/wizard/SelectOne.svelte`) are a
  parchment list of radio (or checkbox, multiclass) rows with gem markers beside a sticky
  detail card for the highlighted row; its body is built by `aose/web/book.py`
  (`class_entry`/`race_entry`/`spell_entry`) and rendered by `components/BookEntry.svelte`.
  Unavailable rows are struck through and carry their reason; a multiclass menu disables
  the rest at the cap. On phones the card is hidden and a row opens `#wizard-detail` (a
  modal with Select). The spells step renders the same entries inline as expanders with a
  Learn/Forget toggle and slot cap.
- **Other pages in the sheaf** — styles in `aose/web/static/sheaf/pages.css`, pages scoped
  under `.leafpage`. The roster (`pages/Index.svelte`) is small sheafs on the bare desk
  (`.page-lay.bare`) with New/Import on a slip; the wizard breadcrumb is divider tabs
  (done → link, current → `aria-current="step"`, todo → blank, locked → wax seal); Settings
  is "Rules of the Table" (shared `RulesetFields`, ink checkboxes); `NotFound.svelte` and
  `auth/login.html` are single torn cards on the desk (`base.html` takes a `lay_class`
  block). Login keeps Google's own white sign-in button.

---

## Hosting & auth

All auth behaviour is **off by default**. When `AOSE_AUTH` is not set (or `0`)
the app is identical to the local-only single-user build — zero behaviour
change. Auth is enabled by setting `AOSE_AUTH=1`.

- **`AuthConfig.from_env()`** (`aose/web/auth/`) returns `None` (auth off) or an
  `AuthConfig` instance (auth on). The `create_app()` factory accepts an optional
  `auth_verifier` keyword for testing; production uses `GoogleIdTokenVerifier`.
- **`WorkspaceAuthMiddleware`** resolves `request.state.{characters_dir,
  drafts_dir, settings_path}` from the session. Local mode uses the existing
  JSON directories. Hosted `characters_dir` is an owner-scoped
  `HostedCharacters(database, uid)` handle; existing storage helpers dispatch
  through it for index, wizard, import/export, print/PDF and every owner edit.
  Hosted POSTs acquire `BEGIN IMMEDIATE` before reading mutable character state;
  nested service calls reuse that connection. Busy acquisition runs away from
  the event loop, has a bounded wait, and returns recoverable 503 on contention.
  Owner character forms carry immutable UUID and revision, captured with the
  rendered spec; missing/stale versions return 409. This also prevents an old
  form changing a replacement character that reused an address.
  Hosted wizard completion stores a durable draft-to-character UUID marker
  in the same transaction and removes the draft only after commit; failed
  commits preserve the draft and repeated completion returns the saved result.
- **Hosted state** — one `state_dir()/aose.sqlite3` holds
  `characters(id, owner_uid, spec, revision, shared)`: `id` is the permanent
  uuid4 hex that is also the URL key (`/character/<id>`; no slug, renaming
  never changes it), `spec` the validated `CharacterSpec` JSON. `_migrate_characters`
  (`aose/characters/database.py`) upgrades older DBs in place at startup —
  idempotent, re-checked under the write lock. Drafts/settings remain under
  `users/<uid>/`. `safe_uid` validates the session before path construction.
  Examples seed once per user using a database marker. Local JSON storage is
  `<id>.json`; the portable export format is unchanged.
- **Usernames** — `aose/web/auth/usernames.py`, table `usernames`: one
  site-wide, immutable, unique handle per user, chosen at `/welcome` on first
  sign-in. The auth gate redirects any signed-in user without one to
  `/welcome`. It is the Player shown on sheets and the plaque (never the
  email); campaign `members`/`join_requests.display_name` are a denormalized
  copy, and campaign create/join no longer ask for a name.
- **GCIP Google-only sign-in** — the `/login` page loads the Firebase JS SDK
  from CDN (the one exception to the server-rendered-only ethos) and triggers a
  Google OAuth pop-up. The resulting ID token is POSTed to `/login/session`,
  which calls the verifier → `Whitelist` check → sets a signed
  `SessionMiddleware` cookie (itsdangerous).
- **Keyless token verification** — `GoogleIdTokenVerifier` checks the JWT
  against Google's public certificates via `google-auth`, then rejects it
  unless `aud` and `iss` both name this project. That binding is what does the
  security work: the signing key is shared across every Google project, so a
  valid signature alone says nothing about origin. **Not firebase-admin** —
  its `auth.verify_id_token` resolves Application Default Credentials while
  constructing its API client, before inspecting the token at all, so a
  keyless container rejects every sign-in with `DefaultCredentialsError`
  (valid and forged tokens fail identically). Verifying against public certs
  needs no credentials, which is what keeps a service-account key off the
  deployment entirely.
- **Whitelist** — `whitelist.txt` under `state_dir()` (gitignored). Read fresh
  per request, so edits need no restart. Lines starting with `#` and blank
  lines are ignored. Every Google-authenticated user whose email is not listed
  receives a 403. This is the sole invite gate — no email is sent at any point,
  no SMTP/DNS dependency. A lone `*` line opens sign-up to any Google account:
  the gate off, in the same file that turns it back on, and never appropriate
  for a public hostname.
- **`FakeVerifier` test seam** — inject via `create_app(auth_verifier=FakeVerifier({email: uid, ...}))`.
  `google-auth` is imported lazily inside the decode helper, so tests never
  need it installed and the auth-off path stays import-free.
- **Firebase emulator for offline dev** — set
  `FIREBASE_AUTH_EMULATOR_HOST=localhost:9099`; the Firebase JS SDK (frontend)
  routes to the emulator and `build_verifier` selects `EmulatorTokenVerifier`,
  which reads the payload directly because emulator tokens are unsigned. The
  project `aud`/`iss` checks still apply.
- **Dev sign-in (`/dev/login`)** — `python -m aose.devserver` (launch config
  `aose-app-auth`, port 8139) runs auth-on against a throwaway `.devstate/` and
  seeds "Dev Campaign": `Referee` runs it, `Player` is a member with one
  character, `Player2` has a pending join request. `GET /dev/login?as=<Name>`
  signs in as uid `dev-<name>` with username `<Name>`, seeding the workspace
  like a real first sign-in and bypassing the whitelist. Three guards: the
  router mounts only with `AuthConfig.dev_login` (`AOSE_DEV_LOGIN=1`),
  `from_env` refuses that without `AOSE_COOKIE_INSECURE=1`, and the route 404s
  for non-loopback clients. Cookies are per host name, so two users side by
  side need two hosts (`referee.localhost:8139`, `player.localhost:8139`).
- **Export / import** — `GET /character/{id}/export` returns a JSON download of
  the full `CharacterSpec`. `POST /import` accepts a JSON file upload, validates
  it as a `CharacterSpec`, saves it under a new id, and redirects to the sheet.
  These routes work in both auth-on and auth-off modes and provide a self-serve
  backup / escape hatch.

### Character sharing

Read-only sharing lets an owner hand out a view of one character without an
account or whitelist entry on the viewer's side. Hosted only.

- **State** — a `shared` flag on the `characters` row (`aose/characters/shares.py`:
  `set_shared`, `is_shared`, `load_shared`), outside `CharacterSpec` so exports
  never say whether a character is public. There is no token and no `/share/…`
  route; toggling sharing off and on keeps the same URL.
- **One address** — `GET /character/<id>` (`character_sheet` in `routes.py`):
  the owner gets the editable sheet; anyone else gets the read-only print sheet
  (`_shared_sheet`, no forms, no links back into the app) while it is shared;
  anonymous + unshared redirects to `/login`; signed-in non-owner + unshared
  gets the gone page (`share_routes.gone`) — one message for unshared, deleted
  and nonexistent, so probing ids confirms nothing.
- **Mutation** — `share_enable`/`share_disable` (`share_routes.py`, registered
  only with auth on) are ordinary owner-scoped POSTs; owner routes never accept
  a destination owner or UID. `safe_character_id()` (`storage.py`) validates
  every id used to build a storage path.
- **UI** — Share gem on the sheet (`pop-share`) shows the link and Stop sharing;
  the index badges shared characters; the shared view adds a read-only banner.

### Sheet identity

The sheet header carries Player (username, or "Local player" with auth off) and
Campaign rows, also shown on the print/shared view. Campaign is free text
`CharacterSpec.campaign`, or the active campaign's name when assigned. Inline
editing uses `frontend/src/components/sheaf/InlineEdit.svelte` against
`POST /character/<id>/name`, `POST /character/<id>/campaign` and the referee's
`POST /campaigns/<cid>/name` (its `next` is restricted to a local
`/character/<id>`).

### Campaign management

- **Hosted only.** `/campaigns` registers only with authentication enabled.
  `aose/campaigns/service.py` handles invitations (hashed tokens, seven-day
  expiry), referee-approved admission, opaque member/assignment IDs, one
  assignment per character, owner-controlled peer sharing, withdrawal,
  removal, archive and accepted referee handover. One referee UID on the
  campaign is the role's source of truth. Nominations expire after seven days;
  handover/archive revoke invitations and previews. Assignment deletion
  invalidates previews, including character deletion via foreign-key cascade.
- **GM policy and character origin.** Campaigns store a canonical `RuleSet`
  and separate `rules_revision`. A CSRF-protected campaign action grants a
  one-use wizard start; the bound draft inherits those rules and skips rule
  editing. Every draft load checks active membership and policy freshness;
  finalization creates the PC and private assignment in one transaction.
  Completed/imported characters cannot be attached. The GM can edit policy;
  `policy.py` applies changes to every assigned character atomically, preserving
  required existing race/class/spell/feature choices via server-managed
  `rules_overrides`. Original equipment IDs preserve removed optional wield
  permissions without allowing later purchases to gain those permissions.
  Character revisions and previews are invalidated together. `content.py`
  separately validates new choices/acquisition deltas against canonical policy,
  allowing old possessions to be moved, used or removed. Established
  grandfathered classes retain normal progression and their normal spell lists;
  new optional choices and physical acquisitions still follow canonical policy.
  Owner saves cannot
  replace effective campaign rules; forged wizard source IDs are rejected.
- **Authorization and privacy.** Every service resolves membership/role again
  inside its transaction. Unrelated users receive 404; members lacking a
  capability receive 403. Minimal rosters show character and campaign display
  names, never account IDs/emails or private statistics. `projection.py`
  explicitly allowlists gameplay fields and recursively excludes personal and
  nested notes before sheet rendering. Peers can view only shared assignments;
  referees can view all assigned game sheets and change HP, while full owner
  controls remain owner-scoped. Campaign POSTs require session-bound CSRF;
  campaign responses, including errors, are private/no-store.
- **Play actions.** `awards.py` reuses the HP, XP, storage, enchantment, magic,
  spell-source and valuables engines. HP submissions carry revision and a
  single-use operation ID. Awards select explicit recipients, allocate XP
  (each/party total/individual) and coins (each/pool), assign remainders and
  specify each recipient's item quantities. Units and catalog bundles are
  explicit. Source restrictions apply independently to each recipient;
  possession does not imply class eligibility to wield. Awards arrive Carried
  and unequipped, with no automatic treasure XP or level-up.
- **Atomic preview and history.** Thirty-minute previews persist exact resolved
  instances/random charges, campaign revision and recipient revisions. Confirm
  checks current authority, assignments, content and versions, then updates all
  characters and immutable operation/recipient receipts in one transaction.
  Operation IDs deduplicate retries across restart. Stale previews return 409.
  Referees see campaign history; players see only their own entries, including
  personal receipts after departure. Mixed receipts never include other
  owners' entries or aggregate awards. Magic grants (`item`/`magic_item` with
  a magic catalog entry, `enchanted`) arrive unidentified unless the grant sets
  `identified`, with an optional referee `appearance`; non-referee receipt
  readers get disguised names with catalog/enchantment ids and charges
  stripped. `AwardsService.identify` (referee-only, revision + single-use
  operation id per Identify form, optional reason, kind `identify`, not
  reversible) is driven from the campaign character page, which lists
  unidentified items for the referee and renders
  peers a disguised sheet. Conservative reversal requires all
  assignments active and every target still at its exact post-award revision;
  it restores stored pre-award state atomically and appends a linked reversal.
  Reads use coherent deferred snapshots, avoiding unnecessary writer locks.
- **Web surfaces.** `campaign_routes.py` and `templates/campaigns/` provide the
  roster, campaign creation/sharing controls, GM policy forms, HP forms, invitations/settings,
  allocation/preview/receipt pages and activity. Character index/sheet link to
  their campaigns; the index exposes owner sharing controls. Pages reuse the
  zine tokens and self-hosted fonts. Explicit roster refresh replaces live
  push. Campaign print/detail views supplement the ordinary print sheet with
  current HP, full spell/slot and document state, magic charges and other play
  data using the sanitized projection. Public/owner print defaults are unchanged.
  No party bank, item transfers, calendar, chat, or retainer awards.
  Character withdrawal and member departure use a danger confirmation; an
  exited character retains its saved state/effective rules independently and
  cannot be re-added. Players can create another campaign character instead.

---

## Deployment

The app ships as a single Docker image and is deployed by building on the target
host (`git pull && docker compose up -d --build`) — no registry, no CI.

- **`aose/paths.py`** — `state_dir()` returns `AOSE_STATE_DIR` or, unset, the
  project root. Every mutable path (`characters/`, `drafts/`, `settings.json`,
  `users/`, `whitelist.txt`, `aose.sqlite3`) hangs off it, so one volume mount persists all
  state. `data/` and `examples/` stay anchored to the source tree: they are
  read-only content that ships with the code.
- **`create_app()` defaults are resolved at call time**, not as function default
  arguments, because default arguments freeze at import and would capture the
  environment too early. Explicit arguments still win, which is what lets tests
  inject `tmp_path`.
- **Image** (`Dockerfile`) — a `node:22-slim` stage runs `npm ci` + `npm run
  build:client` and the `python:3.12-slim` stage copies `aose/web/static/app/` in;
  editable install so `PROJECT_ROOT` lands at `/app` and templates/static/data
  resolve normally. Node is not in the runtime image.
    Runs as uid 1000. `HEALTHCHECK` polls `/healthz`. The web extra installs
    `google-auth[requests]` so production ID-token verification has its HTTP transport.
    WeasyPrint is deliberately
  absent; server-side PDF stays dormant.
- **uvicorn runs with `--proxy-headers`** so the app sees the real scheme behind
  a TLS-terminating proxy; the port is published only on `127.0.0.1`.
- **`docker-compose.yml`** — the app is the only default service. A `caddy`
  service sits behind `profiles: ["proxy"]` for hosts with no proxy of their
  own; on the production EC2 box the profile is never activated, so it cannot
  contend for :80/:443 with the host Caddy that already serves Foundry VTT.
- **`aose/web/ops_routes.py`** — `/healthz` and `/robots.txt`, both listed in
  `_PUBLIC_PREFIXES` so they answer without a session.
- **`aose/web/security_headers.py`** — `SecurityHeadersMiddleware` stamps
  `X-Robots-Tag: noindex, nofollow, noarchive, nosnippet` on every response.
  Registered last in `create_app`, so it is outermost and also covers auth
  redirects and `/static`. Kept in the app rather than the proxy so the
  guarantee travels to any host.
- **`deploy/backup.sh` + `backup_state.py`** — SQLite online backup and integrity
  check before adding a standalone database snapshot to the nightly state
  tarball; live database/sidecars are excluded. Local files are archived too.
  Fourteen-day rotation and optional S3 copy via `AOSE_BACKUP_S3` remain in
  the shell wrapper. Restore into a clean state directory with the app stopped.
- **`deploy/deploy.sh` + `deploy.ps1`** — `deploy.sh` runs on the box:
  preflight (`.env`, session secret, `deploy/data` owned by uid 1000, clean
  checkout), fast-forward to `origin/<branch>`, pre-deploy `backup.sh`,
  `docker compose up -d --build app`, then waits on the container healthcheck.
  The prior image is kept as `aose-builder:previous`; an unhealthy new
  container restores that image and the old commit. The body is one brace
  group so the `git merge` that rewrites the script can't corrupt the running
  copy. `deploy.ps1` is the Windows-side wrapper: refuses unpushed/dirty work,
  then runs `deploy.sh` over SSH (`-SshHost` or `AOSE_DEPLOY_HOST`).

The operator runbook is [`DEPLOYMENT.md`](DEPLOYMENT.md).

---

## Companions & Holdings

Animals and vehicles are first-class storage locations owned by a character,
each with its own capacity that never contributes to the PC's encumbrance.

**Item variants** (`aose/models/item.py`): three new discriminated-union members —
`Animal` (hd, hp, ac, attacks, morale, load limits), `Vehicle` (hull_points,
cargo_capacity_cn, vehicle_category), and `AnimalArmor` (sets_ac, fits list).
All three are catalog items purchasable through the existing shop machinery.

**Roster instances** (`aose/models/character.py`): `AnimalInstance` and
`VehicleInstance` mirror `ContainerInstance`. Each has `instance_id`,
`catalog_id`, a mutable `name`, damage/hull fields, and a `contents: list[str]`
of loaded item ids. `ContainerInstance` gains `location` + `location_id` so a
container can be placed *on* an animal or vehicle (excluded from PC encumbrance).
`CharacterSpec` carries `animals: list[AnimalInstance]` and
`vehicles: list[VehicleInstance]`.

**Monster-stats engine** (`aose/engine/monster_stats.py`): HD string → THAC0,
attack bonus, and all five save scores. Two YAML lookup tables are loaded by
`GameData`: `data/monster_attack_matrix.yaml` (16 HD bands) and
`data/monster_saves.yaml` (9 HD bands). The engine imports only `models` and
`loader` — no cycle risk.

**Catalog data**: `data/equipment/animals.yaml` (7 animals: camel, draft/riding/
war horse, mule, hunting/war dog), `data/equipment/vehicles.yaml` (16 land and
water vehicles), `data/equipment/tack.yaml` (dog armour, horse barding,
saddle & bridle, saddle bags container).

**Companions engine** (`aose/engine/companions.py`): buy/remove animals &
vehicles (deducting/refunding gold), assign/clear animal armour, load/unload
loose gear onto a carrier (capacity-checked), move a container between person
and carrier. `encumbrance.py` and `shop.py` skip containers whose `location !=
"person"`.

**Sheet view** (`aose/sheet/companions_view.py`): `companions_block(spec, data)`
assembles `AnimalCard` and `VehicleCard` view models — derives ascending AC
(overridden by equipped armour), THAC0/attack bonus, and saves from catalog stats
— and attaches resolved `InventoryRow` contents. Returns `None` when the
character has no companions. `CharacterSheet.companions` carries this block.

**Acquisition**: animals/vehicles share the normal shop catalog (grouped by their
`category`), so the generic `POST /character/{id}/equipment/buy` route is the buy
path. `equipment_buy` dispatches on item type — `Animal` → `buy_animal`,
`Vehicle` → `buy_vehicle` — creating a roster instance instead of an inventory id
(alongside the existing `Ammunition`/`Container` branches). Without that dispatch
a purchased carrier would fall through to `shop_buy` and land in carried
inventory. Dedicated `POST /character/{id}/animal/{buy,remove,rename,hp,armor,unequip}`
routes and the parallel vehicle set (hull, extra-animals toggle) handle play-state
mutation. All follow the standard `_load_spec_or_404` → mutate → `save_character`
→ 303 pattern. **Removal invariant:** `animal/remove` and `vehicle/remove` refuse
(400) while `storage.holdings_count(spec, loc) > 0` — anything left would be
stranded at a location that no longer exists; worn barding is returned to Carried
(`clear_armor`) before an animal is removed.

**Sheet UI** — whose gear is whose: the PC's Possessions list shows everything the
PC owns wherever it is stored (animals and vehicles included); a companion's card
or sheet shows what that companion carries. Retainers' gear is theirs, so it is
not in the PC's list (nor the Wealth modal's rows).
- **Company list** (`CompanyList.svelte`, Possessions) — Retainers → Animals →
  Vehicles, one ruled row each; the Hire tool reads "at Charisma limit" when full.
- **Animal / vehicle card** (`CompanionSheets.svelte`, `modal-companion-{id}`,
  `data-keep-open`): stats, HP/hull stepper, barding select / double-team toggle,
  rename (`InlineEdit` → `…/rename`), what it carries (the same `InvPane` as
  Possessions, wrapped in `.sheaf` for the ledger styles), and Sell / Refund /
  Release (`…/remove` modes; disabled while `holds > 0`). An item opened from the
  card returns to the card when it closes (`lib/overlay.svelte.js` `parent`).
  **Barding** is handled from the item: a carried `AnimalArmor` row's modal offers
  *Put on {animal}* for each animal it fits (`inv.bardingFor`, from each card's
  `armor_options`) → `animal/{id}/armor`; worn barding shows in the animal's
  Equipped (row id `{animal}_barding`) and its modal's Unequip → `animal/{id}/unequip`
  (no Move: `ItemModal movable={false}`).
  View model: `AnimalCard`/`VehicleCard` add `custom_name`, `cost_gp`, `holds`.
- **Company at a glance** (`modal-company`, `data-keep-open`) — the Record's
  Combat heading has a *Company* button: every companion's AC and HP/hull
  stepper in one card; a name opens that companion's card (which returns here).
- **Retainer card** — the at-a-glance play card (HP stepper, AC, THAC0, saves,
  loyalty, worn gear) with **Full sheet ☞**.
- **Retainer sheet** (`RetainerSheet.svelte`) — a client-side view, not a route:
  `Sheet.svelte` holds `retainerId` and swaps its `Sheaf` for the retainer's own
  two-leaf sheaf (Record: class/race/alignment, role and loyalty inline edits, XP
  bar, Grant (½) → `retainer/{rid}/xp`, Level up → `…/levelup` when `can_level`,
  Promote for a normal human, abilities, saves, AC, HP stepper, weapons, movement;
  Possessions: their `InvPane` group, give/take guidance, Dismiss; and a third
  leaf, Grimoire, for a caster or a retainer with daily abilities — the PC's
  `GrimoireSheet` with `base` = `retainer/{rid}`, their group's books, innate
  list, and its `SpellsDrawer`/`PowersDrawer`/`SpellModal`/`InnateModal` beside the
  sheaf under a `ret-{rid}-` overlay-id prefix (`idp`)). Retainer routes
  303 to the PC's sheet; the re-render keeps `pageKey`, so the view survives its
  own posts. Opening pushes a same-URL history entry (`{aoseRetainer: id}`) so
  Back returns to the PC (on Possessions, via `Sheaf`'s `start` prop); same-URL
  `replaceState` in `commit()` preserves that state. Data: `RetainerCard.sheet` is
  the retainer's `build_sheet` dump minus `_RETAINER_SHEET_EXCLUDE` in `view.py`.
- **Hire** (`HireRetainer.svelte`) offers only the class's allowed alignments
  (`retainer_class_options[].alignments`; `retainer/add` re-checks).
Print sheet includes a static text block in `sheet_print.html`.

### Phase B — Retainers

Hired classed NPCs (and 0-level normal humans) stored as embedded `CharacterSpec`s
inside the hiring PC's `CharacterSpec.retainers: list[Retainer]`. Each `Retainer`
carries a `spec`, `loyalty: int`, `role: str`, and a uuid4 `id`.

**`Retainer` model** (`aose/models/character.py`): defined after `CharacterSpec`
with `CharacterSpec.model_rebuild()` to resolve the forward reference.

**`RetainerHiringRule`** (`aose/models/character_class.py`): `{min_level, allows}`
entries on `CharClass.retainer_hiring`. `allows` is `"any"`, `"none"`, or a list
of class ids. Only `assassin.yaml` carries non-default rules; all other classes
default to unrestricted hiring.

**`normal_human` class** (`data/classes/normal_human.yaml`): max_level 1, 1d4 HP,
THAC0 20, weakest saves. Excluded from the wizard class list. Used as the starting
class for 0-level retainer hirelings; `promote_normal_human` replaces it with a
real class at L1 (keeping accumulated XP).

**Retainers engine** (`aose/engine/retainers.py`):
- `allowed_retainer_classes(hiring_spec, data)` — returns `"any"` or a `set` of
  class ids (empty = may not hire) derived from `retainer_hiring` rules on the PC's
  class. This is the AOSE per-class hiring tier, orthogonal to content/edition gates.
- `retainer_class_ids(hiring_spec, data)` — the single source of truth for what a
  retainer may be hired as: `normal_human` always, plus every class that is
  content/edition-available (`class_available` from `engine/sources`) AND permitted
  by `allowed_retainer_classes`. Used by the sheet option builder and the hire route.
- `initial_loyalty(hiring_spec, retainer_race_id, data)` — CHA base + racial
  modifiers (`retainer_loyalty_modifier` in race/class features; `except_same_race`
  flag for half-orc). Race-as-class double-counting is prevented in `_features_with`.
- `generate_retainer(...)` — rolls baseline-10 abilities, applies racial mods (in
  Advanced/split mode only; optional human benefits applied when `human_racial_abilities`
  is on), bumps to class minimums, rolls HP per level, assigns quick-equipment kit,
  and draws a random spell book (`roll_starting_spells`: the wizard spell step's
  candidates; arcane = one spell per slot at each level, topped up to the INT
  beginning count under advanced books, plus beginning cantrips; mental = powers
  known; divine unchanged). All of it inside `dice.unrecorded()` — no dice tray.
  Retainers are always single-class regardless of the `multiclassing` rule.
- `grant_retainer_xp(retainer, data, amount)` — halves positive XP (−50% rule)
  then delegates to `leveling.grant_xp`.
- `promote_normal_human(retainer, new_class_id, data)` — replaces the normal_human
  ClassEntry in-place, re-rolls HP (unrecorded), rolls a starting spell book.
- Giving and taking is `storage.move_thing` (`/inventory/move`) to/from
  `StorageLocation(kind="retainer", id=rid)`; there are no retainer-specific
  transfer helpers. **Worlds:** a retainer's things live in `retainer.spec` at
  `kind="carried"`; `storage.world_location(spec, loc)` maps any PC-scoped
  location to (owning spec, location inside it) and every coin/gem/jewellery
  move, grant, drop and convert goes through it, from either side.
  `storage.treasure_world` finds whose record holds a gem/jewellery piece; the
  gem/jewellery routes act there, so selling a retainer's gem pays the retainer.
  `Retainer`'s after-validator moves any stray `kind="retainer"` entries inside
  a retainer's spec (left by the pre-2026-12-04 coin/gem move) back to Carried.

**Hiring follows the PC's edition and content rules:**
- **Basic** (`separate_race_class` off): all classes offered including race-as-class
  demihuman entries; no separate race is chosen (race-as-class entries carry their own
  race via `race_locked`; standard classes are human).
- **Advanced** (`separate_race_class` on): class and race are chosen separately;
  race-as-class entries are excluded; demihuman `allowed_classes` and `class_level_caps`
  are enforced at the route (governed by `lift_demihuman_restrictions`); optional human
  benefits apply to human retainers when `human_racial_abilities` is on.
- **Content gate**: classes and races from a `disabled_content` source are excluded.
  Shared predicates in `engine/sources.py` (`class_available`, `race_available`,
  `class_allowed_for_race`, `class_level_cap`) are consumed by both the wizard and
  the retainer layer — one source of truth.

**CHA accessors** (`aose/engine/ability_mods.py`): `max_retainers(cha)` and
`base_loyalty(cha)` read from the existing `_CHA_RETAINERS_MAX` and
`_CHA_RETAINERS_LOYALTY` tables.

**Sheet view**: `_retainer_cards(spec, data)` recursively calls `build_sheet` on
each retainer spec (safe because `retainer.spec.retainers` is always empty).
`_with_retainers` attaches cards and `max_retainers` to `CompanionsBlock`; it
also returns a non-None block when `retainer_class_options` exist (so the add
form is visible even for PCs with no existing companions). `CharacterSheet`
gains `race_id`, `retainer_class_options: list[dict]`, and
`retainer_race_options: list[dict]` (non-empty in Advanced only; drives the
race `<select>` in the hire form).

**Routes**: 10 POST routes under `/character/{id}/retainer/` — `add`, `{rid}/remove`,
`{rid}/hp`, `{rid}/loyalty`, `{rid}/role`, `{rid}/xp`, `{rid}/levelup`, `{rid}/promote`,
`{rid}/equip`, `{rid}/unequip`. `{rid}/hp` adjusts the
retainer spec's `damage_taken` via the `hp` engine (the ledger HP stepper); `delta`
is signed (−1 damage, +1 heal), clamped to `[0, max_hp]`.

`{rid}/equip` reuses `equip.equip` (same engine as the PC), omitting
`allowed_weapons`/`allowed_armor` (NPCs — DM controls gear). `{rid}/unequip`
reuses `equip.unequip`. Both redirect to the character sheet on success.

**Animal barding unequip**: `POST /character/{id}/animal/{inst_id}/unequip`
wraps `companions_engine.clear_armor`, returning the barding to the PC's
carried inventory (same as setting `armor_id=""` via the armor select form).

**Live-sheet click-to-modal**: equipped rows in retainer and animal inventory
panes are now clickable (was only the PC's carried pane). `InvPane.svelte`
computes the equipped-modal prefix per group kind (`"equipped"` for carried,
`"retainer-{id}-eq"` / `"animal-{id}-eq"` otherwise). Modals are emitted by
`InventoryModals.svelte`; retainer loose-item modals use a per-retainer URL prefix so
the Equip action in `InvRowActions.svelte` targets the retainer's equip route.
