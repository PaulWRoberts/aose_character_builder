# Unidentified Magic Items Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Referee-awarded magic items arrive unidentified (disguised name, stats still apply, charges/actions hidden) until the referee identifies them.

**Architecture:** Spec keeps the truth plus `identified`/`appearance` on item instances. A new cycle-free `aose/engine/identify.py` produces a disguised presentation copy of a spec plus an overlay `GameData` whose synthetic per-instance entries carry the real modifiers/bonuses under a disguised name. `build_sheet(..., reveal=False)` applies it by default, so every sheet surface is covered at one chokepoint; the referee campaign view passes `reveal=True`.

**Tech Stack:** Python 3 / Pydantic v2 / FastAPI / SQLite; Svelte 5 front end.

**Spec:** `docs/superpowers/specs/2026-12-04-unidentified-magic-items-design.md`

## Global Constraints

- New fields default to identified (`identified: bool = True`, `appearance: str = ""`) — no SQLite migration.
- Disguised names: appearance → `"<appearance> (unidentified)"`; enchanted → `"Unidentified <base name>"`; catalog magic: `magic_potions` → `"Unidentified potion"`, `magic_rings` → `"Unidentified ring"`, `magic_rods_staves_wands` → `"Unidentified rod"`/`"staff"`/`"wand"` from the name's first word, else `"Unidentified rod, staff or wand"`; magic Weapon → `"Unidentified weapon"`, magic Armor → `"Unidentified armour"`; else `"Unidentified magic item"`.
- Generic description: `"An unidentified magic item. Ask your referee to identify it."`
- Grants default to unidentified; `appearance` ≤ 200 chars.
- Engine stays acyclic: `identify.py` imports only models, loader, enchant.

## Review Focus

- An unidentified ring's AC/save numbers on the disguised sheet equal those of the revealed sheet (test in Task 2).
- The serialized owner sheet payload contains neither the real name nor catalog/enchantment id (test in Task 2).
- Moving part of an unidentified potion stack onto an identified stack of the same potion must not merge (test in Task 1).
- An unidentified item moved to a retainer stays disguised and is identifiable (tests in Tasks 1 and 3).
- A peer's campaign view and the player's own receipt never show the real name (test in Task 3/4).

---

### Task 1: Model fields and identify engine

**Files:**
- Modify: `aose/models/character.py` (ItemInstance, MagicItemInstance)
- Modify: `aose/campaigns/projection.py` (allowlist `identified`, `appearance` on `items` and `magic_items`)
- Modify: `aose/engine/storage.py` (`_merge_target`, `add_item`)
- Modify: `aose/engine/inventory_actions.py` (`use_charge_thing`, `reset_charges_thing` refuse unidentified)
- Create: `aose/engine/identify.py`
- Test: `tests/test_identify.py`

**Interfaces — Produces:**
- `is_unidentified(inst) -> bool`
- `is_identifiable_catalog(item) -> bool` — magic catalog item (MagicItem or `magic=True`) that is not a Container
- `disguised_name(inst, data) -> str`
- `disguise(spec, data) -> tuple[CharacterSpec, GameData]` — deep copy; recurses into retainers; returns `data` itself when nothing is unidentified
- `identify(spec, instance_id) -> None` — raises `ValueError` if not found or already identified; searches PC + retainer worlds, `items` and `magic_items`
- `unidentified_entries(spec, data) -> list[dict]` with keys `instance_id, name (true), disguise, appearance, location, owner ("" or retainer name)`
- `export_spec(spec, data) -> CharacterSpec`
- `storage.add_item(spec, catalog_id, count, loc, data, *, identified=True, appearance="")`

- [ ] **Step 1: Write failing tests** in `tests/test_identify.py`:
  - `test_defaults_identified` — `ItemInstance(instance_id="a", catalog_id="sword").identified is True` and `appearance == ""`.
  - `test_disguised_names` — ring_protection_plus_1 → `"Unidentified ring"`; wand_cold → `"Unidentified wand"`; potion_clairaudience → `"Unidentified potion"`; sword+sword_plus_1 → `"Unidentified Sword"`; appearance `"a tarnished silver amulet"` → `"a tarnished silver amulet (unidentified)"`.
  - `test_disguise_hides_and_keeps_modifiers` — unidentified equipped ring instance: disguised spec's instance has `catalog_id == "unid:<iid>"`, overlay item name disguised, description generic, same `modifiers`, `max_charges is None`; instance `charges_max is None`.
  - `test_disguise_enchanted_keeps_bonus` — unidentified sword+`sword_plus_1_vs_undead`: overlay enchantment `unid:<iid>` has same `magic_bonus`/`conditional_bonus`, `name_template == "Unidentified {base}"`.
  - `test_disguise_noop_returns_same_data` — fully identified spec → returned data `is data`.
  - `test_identify_flips_flag_and_in_retainer` — flips PC item; flips an item living in `spec.retainers[0].spec.items`; second call raises `ValueError`.
  - `test_unidentified_stacks_do_not_merge` — `add_item(..., identified=False)` potion then identified `add_item` of same potion → two stacks; moving 1 unit from the unidentified stack to stashed then the identified stack to stashed → still two stashed stacks.
  - `test_charge_use_refused_when_unidentified` — `use_charge_thing(spec, "magic", iid)` on unidentified wand raises `InventoryActionError`.
  - `test_export_spec` — unidentified enchanted sword → plain `sword` item, `enchantment_id None`, `identified True`; unidentified ring instance removed and `"Unidentified ring"` appended to `other_possessions`; identified items untouched.
- [ ] **Step 2: Run** `.venv\Scripts\python.exe -m pytest tests/test_identify.py -q` — expect failures (module missing).
- [ ] **Step 3: Implement.** Model fields; projection allowlist; `_merge_target` key adds `identified` and `appearance`; `add_item` stamps them and passes them to the merge lookup; inventory_actions checks `identify.is_unidentified` on the found instance before charging. In `disguise`, overlay = `dataclasses.replace(data, items={**data.items, ...}, enchantments={**data.enchantments, ...})`; synthetic MagicItem / plain magic item via `model_copy(update={id, name, description, max_charges: None, charge_dice: None, rolled_modifiers: []})`; synthetic Enchantment via `model_copy(update={id, name_template, description, max_charges: None, charge_dice: None})`; presentation instance gets `identified=True` (so disguise is idempotent), `charges_max/remaining=None`, `note` kept. Enchanted ammo: same enchantment overlay.
- [ ] **Step 4: Run** the test file — PASS.
- [ ] **Step 5: Commit** `feat(identify): unidentified flag, disguise engine, stack keys`.

### Task 2: Disguised sheet by default; export

**Files:**
- Modify: `aose/sheet/view.py` (`build_sheet(spec, data, *, reveal: bool = False)`; retainer recursion passes `reveal=True` on already-disguised input)
- Modify: `aose/web/routes.py` (`character_export` uses `identify.export_spec`)
- Test: `tests/test_identify_sheet.py`

**Interfaces — Consumes:** `disguise`, `export_spec` (Task 1). **Produces:** `build_sheet(..., reveal=False)`.

- [ ] **Step 1: Failing tests:**
  - `test_sheet_stats_match_when_disguised` — fighter wearing unidentified ring_protection_plus_1 and wielding unidentified sword+sword_plus_1: `build_sheet(spec, data)` vs `build_sheet(spec, data, reveal=True)` have equal AC, saves and attack to-hit/damage values.
  - `test_sheet_payload_has_no_true_identity` — `build_sheet(spec, data).model_dump_json()` contains none of `"Ring of Protection"`, `"ring_protection_plus_1"`, `"sword_plus_1"`, `"+1"` in attack names; contains `"Unidentified ring"` and `"Unidentified Sword"`; wand row has `charges_max is None`.
  - `test_reveal_shows_truth` — `reveal=True` payload contains `"Ring of Protection +1"`.
  - `test_export_route_disguises` — owner client (existing `tests/test_web.py` client pattern) export JSON lacks `ring_protection_plus_1`.
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement** — at top of `build_sheet`, `if not reveal: spec, data = disguise(spec, data)`.
- [ ] **Step 4: Run** new tests plus `tests/test_web.py tests/test_magic_items.py` — PASS.
- [ ] **Step 5: Commit** `feat(identify): sheets and export disguise unidentified items`.

### Task 3: Awards grant flags, receipts, identify operation

**Files:**
- Modify: `aose/campaigns/awards.py`
- Test: `tests/test_campaign_identify.py` (reuse the `party` fixture shape from `tests/test_campaign_awards.py`)

**Interfaces — Consumes:** Task 1. **Produces:** grant keys `identified: bool` (default False), `appearance: str`; `AwardsService.identify(campaign_id, uid, assignment_id, instance_id, revision, operation_id) -> receipt dict` (kind `"identify"`); `AwardsService.unidentified(campaign_id, uid, assignment_id) -> list[dict]` (referee only, from `unidentified_entries`).

- [ ] **Step 1: Failing tests:**
  - `test_magic_grants_arrive_unidentified` — preview+confirm `magic_item` ring, `enchanted` sword, `magic_item` potion ×2 → all instances `identified False`; potion is one stack of 2.
  - `test_identified_grant_and_appearance` — `identified: True` → identified; `appearance: "bone wand"` stored; appearance > 200 chars → `CampaignError` 400; non-bool identified → 400.
  - `test_mundane_and_container_grants_unaffected` — sword item / bag of holding container stay identified.
  - `test_player_receipt_disguised_referee_true` — `service.receipt(id, "alice")` item names are disguised and lack `catalog_id`/`enchantment_id`/charges; `service.receipt(id, "ref")` shows true names.
  - `test_identify_operation` — referee identifies → spec flag True, revision +1, history has kind `identify`, alice's receipt shows true name; stale revision → 409; non-referee → 403/404; reused operation id returns the same receipt; already identified → 400.
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement.** `_validate_grant` checks the two keys for kinds `item`/`magic_item`/`enchanted`; `_apply_grant` stamps new instances (`add_item(..., identified=, appearance=)` for stacks, set fields on new `MagicItemInstance`/enchanted instances) only when `is_identifiable_catalog` or kind `enchanted`. `_details` adds `"unidentified": True, "disguise": <name>` to entries whose after-instance is unidentified. `_receipt` for non-referee readers replaces `name` with `disguise` and pops `catalog_id, enchantment_id, charges_max, charges_remaining, extra_modifiers`. `identify` mirrors `health` (transaction, `_referee`, `_existing`, revision check, `_recipient`, `_write_operation`).
- [ ] **Step 4: Run** new file plus `tests/test_campaign_awards.py` — PASS.
- [ ] **Step 5: Commit** `feat(campaigns): unidentified awards and referee identify`.

### Task 4: Web routes and Svelte UI

**Files:**
- Modify: `aose/web/campaign_routes.py` (grant parsing fields `appearance`, `identified`; `POST /campaigns/{cid}/characters/{aid}/identify`; character page: referee → `reveal=True` + `unidentified` list + csrf + revision + fresh operation id)
- Modify: `frontend/src/pages/campaigns/AwardAllocate.svelte` (for kinds `item magic_item enchanted`: "Appearance shown until identified (optional)" input `appearance`, checkbox `identified` value `1` "Already identified")
- Modify: `frontend/src/pages/campaigns/Character.svelte` (referee-only "Unidentified items" group: true name, disguise, location, Identify form per item)
- Modify: `frontend/src/pages/campaigns/Receipt.svelte` (heading `"Identification receipt"` for kind `identify`)
- Test: `tests/test_campaign_routes.py` (extend)

- [ ] **Step 1: Failing route tests** (existing campaign route client pattern): award form with `grant_<aid>_appearance` + checkbox parses into grant; referee character page payload includes `unidentified` with true name and the iframe HTML contains the true name; peer page HTML lacks it and shows the disguise; identify POST redirects to receipt and flips the flag.
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement** routes and Svelte; checkbox parsing: `identified` present for that row index — post per-row hidden `grant_<aid>_identified` value via a select (`Unidentified`/`Identified`) instead of a checkbox so `getlist` stays index-aligned.
- [ ] **Step 4: Build** `npm --prefix frontend run build`; run `tests/test_campaign_routes.py` — PASS.
- [ ] **Step 5: Commit** `feat(campaigns): award identification UI and referee identify page`.

### Task 5: Docs, full suite, live check

- [ ] Update `docs/ARCHITECTURE.md` (magic items + campaign play actions sections in place), add CHANGELOG row.
- [ ] Run `.venv\Scripts\python.exe -m pytest tests/ -q -n auto` — all pass.
- [ ] Dev server (`aose-app-auth`): as Referee award a ring with appearance + an enchanted sword to Player's character; as Player confirm disguise and AC change; as Referee identify; as Player confirm reveal.
- [ ] Commit `docs: unidentified magic items`.
