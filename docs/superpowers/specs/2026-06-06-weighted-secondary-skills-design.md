# Weighted Secondary Skills with "Roll for Two Skills" — Design

**Date:** 2026-06-06
**Status:** Approved (design)

## Problem

The Secondary Skills optional rule currently rolls a **uniform** pick over a
flat `data/secondary_skills.yaml` list whose entries don't match the AOSE
Advanced Fantasy book table. The book table is **non-uniform** (d100 ranges of
differing width) and includes a `99–00 → "Roll for two skills"` outcome that the
current implementation cannot represent.

Goals:

1. Bake the book's non-uniform distribution into the data + roll.
2. Support the "roll for two skills" outcome, yielding **two distinct** trades
   (never nesting another roll-twice).
3. Respect Strict Mode: roll once, locked (no re-roll, no manual edit).
4. In non-strict mode: same roll logic, plus free re-roll and free manual pick of
   any single trade (never "roll twice").

## Decisions (from brainstorming)

- **Data source:** replace the flat list with the exact Advanced Fantasy book
  table (31 trades + the roll-twice outcome), using the book's d100 weights.
- **Weight format:** integer `weight` per entry = number of d100 faces.
- **Storage:** a character stores a **list** of secondary skills (1 normally,
  2 from a roll-twice).
- **Manual editing (non-strict):** manual selection always collapses to exactly
  **one** skill. Re-rolling is the only path to a two-skill result.
- **Back-navigation:** rolling the secondary skill does **not** lock breadcrumb
  back-navigation (unlike abilities/HP). Strict Mode only freezes the field
  itself. The skill is cosmetic with no downstream stat dependency.

## Roll algorithm

Given the weighted table:

1. Weighted-pick one entry (probability ∝ `weight`).
2. If the picked entry is a normal trade → result is `[trade]`.
3. If the picked entry is the `roll_twice` entry → draw **two distinct** trades:
   repeatedly weighted-pick, skipping the roll-twice entry and skipping any trade
   already chosen, until two distinct trades are collected. Result is
   `[trade_a, trade_b]`. Never nests (a second roll-twice is simply re-drawn).

The same algorithm is used for the first auto-roll and every re-roll, in both
Strict and non-strict mode. Strict Mode differs only in that the roll is taken
**once** and the controls to change it are removed.

## Data format

`data/secondary_skills.yaml` becomes a list of mappings:

```yaml
# Secondary skills (AOSE Advanced Fantasy optional rule). Each entry has a
# `weight` = number of d100 faces (the span of its book range). The single
# `roll_twice: true` entry means "roll for two skills". Weights must sum to 100.
- {name: Animal Trainer,      weight: 3}   # 01–03
- {name: Armourer,            weight: 2}   # 04–05
- {name: Baker,               weight: 4}   # 06–09
- {name: Blacksmith,          weight: 3}   # 10–12
- {name: Bookbinder,          weight: 1}   # 13
- {name: Bowyer / Fletcher,   weight: 3}   # 14–16
- {name: Brewer,              weight: 4}   # 17–20
- {name: Butcher,             weight: 3}   # 21–23
- {name: Carpenter,           weight: 3}   # 24–26
- {name: Chandler,            weight: 2}   # 27–28
- {name: Cooper,              weight: 5}   # 29–33
- {name: Coppersmith,         weight: 2}   # 34–35
- {name: Farmer,              weight: 11}  # 36–46
- {name: Fisher,              weight: 4}   # 47–50
- {name: Furrier,             weight: 4}   # 51–54
- {name: Glassblower,         weight: 1}   # 55
- {name: Huntsman,            weight: 4}   # 56–59
- {name: Lapidary / Jeweller, weight: 3}   # 60–62
- {name: Lorimer,             weight: 4}   # 63–66
- {name: Mapmaker,            weight: 1}   # 67
- {name: Mason,               weight: 2}   # 68–69
- {name: Miner,               weight: 4}   # 70–73
- {name: Potter,              weight: 3}   # 74–76
- {name: Roper,               weight: 2}   # 77–78
- {name: Seafarer,            weight: 3}   # 79–81
- {name: Shipwright,          weight: 3}   # 82–84
- {name: Tailor,              weight: 3}   # 85–87
- {name: Tanner,              weight: 3}   # 88–90
- {name: Thatcher / Roofer,   weight: 3}   # 91–93
- {name: Woodcutter,          weight: 3}   # 94–96
- {name: Vintner,             weight: 2}   # 97–98
- {name: "Roll for two skills", weight: 2, roll_twice: true}  # 99–00
```

Weights sum to 100. (The `weight` is the loaded distribution; the `# 01–03`
comments are documentation only — the loader does not parse ranges.)

## Models

### New: `SecondarySkillEntry` (`aose/models/`)

```python
class SecondarySkillEntry(BaseModel):
    name: str
    weight: int = Field(ge=1)
    roll_twice: bool = False
```

- `GameData.secondary_skills` changes from `list[str]` to
  `list[SecondarySkillEntry]`.

### `CharacterSpec` (`aose/models/character.py`)

- Rename `secondary_skill: str | None` → `secondary_skills: list[str]`
  (default `[]`).
- Add a field validator coercing legacy values so old saves / `examples/thorin.json`
  still load: `None` → `[]`, `str` → `[str]`, list passes through. (This is a
  defensive coercion, not a persisted migration — consistent with the project's
  "no migrations needed" stance.)

### `CharacterSheet` (`aose/sheet/view.py`)

- `secondary_skill: str | None` → `secondary_skills: list[str]`.
- `build_sheet` populates from `spec.secondary_skills`.

## Engine: `aose/engine/secondary_skills.py` (new, cycle-free)

Imports only `random` + the `SecondarySkillEntry` model. No imports from `web/`,
`sheet/`, or other engine modules.

```python
def selectable_names(entries: list[SecondarySkillEntry]) -> list[str]:
    """Trade names a player may hand-pick — excludes the roll-twice entry."""

def roll(entries: list[SecondarySkillEntry],
         rng: random.Random | None = None) -> list[str]:
    """Weighted pick; roll-twice expands to two distinct trades. Returns a
    1- or 2-element list. Raises SecondarySkillError if fewer than two distinct
    trades exist (config guard, only relevant to roll-twice expansion)."""
```

- A module-level `SecondarySkillError(Exception)`.
- `roll` uses `rng or random` so tests can seed it.

## Loader (`aose/data/loader.py`)

`_load_secondary_skills` changes:

- Parse each YAML item into a `SecondarySkillEntry` (accept the existing scalar
  string form? **No** — the new format is mappings only; a bare string is a
  config error). Strip blank names, drop duplicate names (by `name`).
- Validate weights sum to **100**; raise `ValueError` otherwise.
- Validate **exactly one** `roll_twice` entry; raise `ValueError` otherwise.
- Missing file → `[]` (preserves the minimal-test-dir behaviour).

## Wizard (`aose/web/wizard.py`)

### Helpers

- `_available_skills(request)` → returns the `selectable_names(...)` list (used by
  both the dropdown and POST validation).
- `_roll_skill(request)` → returns `roll(entries)` (a list), or `None` when no
  entries configured.

### `GET /{draft_id}/identity`

- When the rule is active and `"secondary_skill"` not in draft, auto-roll once and
  store the **list** in `draft["secondary_skill"]`.
- Context flags:
  - `skill_locked = ruleset.strict_mode` — template hides re-roll + dropdown.
  - `current_skills = draft["secondary_skill"]` (list) for display.
  - `skills = selectable_names(...)` for the dropdown (non-strict only).

### `POST /{draft_id}/identity/skill-reroll`

- If `ruleset.strict_mode` → HTTP 400 ("Secondary skill is locked in Strict
  Mode."). Otherwise re-roll and store the new list. (Keeps the existing
  name/alignment/language carry-over behaviour.)

### `POST /{draft_id}/identity`

- Strict: ignore any submitted skill; keep the locked `draft["secondary_skill"]`.
- Non-strict: read `secondary_skill` form field (single value). If present and in
  `selectable_names`, store `[value]`. If absent/empty, keep the current draft
  value. Unknown value → HTTP 400.

### Finalize

- `finalize_draft` writes `secondary_skills=draft.get("secondary_skill") or []`
  into the `CharacterSpec`.

## Templates

- `wizard/identity.html`:
  - Strict: render the rolled skill(s) as read-only text
    (`", ".join(current_skills)`), no controls.
  - Non-strict: read-only display of `current_skills` + a "Re-roll skill" button +
    a single `<select name="secondary_skill">` of `skills` (no roll-twice option),
    labelled "or choose a skill". Both controls always available together.
- `sheet.html`, `sheet_print.html`, `wizard/review.html`: render
  `", ".join(sheet.secondary_skills)`; show the section only when the list is
  non-empty.

## Tests

`tests/test_secondary_skills.py` updated; new engine tests added.

**Loader**
- Reads the real file into `SecondarySkillEntry` objects; weights sum to 100;
  exactly one roll-twice entry.
- Rejects a non-list, a weights-sum ≠ 100, zero or multiple roll-twice entries.
- Missing file → `[]`.

**Engine (`roll` / `selectable_names`, seeded RNG)**
- `selectable_names` excludes the roll-twice entry.
- A normal pick returns a 1-element list whose name is a selectable trade.
- A roll-twice pick returns exactly two **distinct** trades, neither being the
  roll-twice entry (force via seed or a small synthetic table).
- Never nests: a synthetic table with two roll-twice entries still resolves to
  two real trades.
- Over many seeded rolls, observed frequencies track weights roughly (e.g.
  Farmer ≫ Bookbinder).

**Wizard**
- First `GET /identity` auto-rolls; `draft["secondary_skill"]` is a list of known
  trades.
- Strict: `GET` shows no re-roll control; `/skill-reroll` POST → 400;
  `POST /identity` ignores a submitted skill and keeps the locked value.
- Non-strict: `/skill-reroll` changes the skill; manual `POST /identity` with a
  trade stores `[trade]`; unknown trade → 400.
- Two-skill result persists to the character and renders (comma-joined) on the
  sheet, print page, and review page.
- Section hidden when the rule is off / list empty.

## Out of scope

- Per-entry content-source tagging (the whole rule is gated by the existing
  `RuleSet.secondary_skills` flag).
- Hand-picking a two-skill combo manually (only re-roll yields two).
- Any post-creation editing of secondary skills on the live sheet (creation-time
  only, as today).
