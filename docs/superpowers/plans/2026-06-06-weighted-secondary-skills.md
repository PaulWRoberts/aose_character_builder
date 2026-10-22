# Weighted Secondary Skills with "Roll for Two Skills" Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the uniform secondary-skill roll with the AOSE Advanced Fantasy non-uniform d100 distribution, support the "roll for two skills" outcome, and lock the roll under Strict Mode.

**Architecture:** A new `SecondarySkillEntry` model carries `{name, weight, roll_twice}`. The loader parses the weighted table and validates it. A new cycle-free engine module `aose/engine/secondary_skills.py` owns the weighted pick + roll-twice expansion. `CharacterSpec.secondary_skill` (str|None) becomes `secondary_skills` (list[str]); the wizard auto-rolls once, with re-roll/manual-pick available only in non-strict mode.

**Tech Stack:** Python 3.12, Pydantic v2, FastAPI, Jinja2, pytest. Windows PowerShell; run the venv interpreter explicitly: `.venv\Scripts\python.exe`.

**Design spec:** `docs/superpowers/specs/2026-06-06-weighted-secondary-skills-design.md`

---

## File Structure

- **Create** `aose/models/secondary_skill.py` — the `SecondarySkillEntry` model.
- **Modify** `aose/models/__init__.py` — export `SecondarySkillEntry`.
- **Create** `aose/engine/secondary_skills.py` — `selectable_names`, `roll`, `SecondarySkillError`.
- **Modify** `aose/data/loader.py` — `_load_secondary_skills` parses weighted mappings; `GameData.secondary_skills` typed `list[SecondarySkillEntry]`.
- **Modify** `aose/models/character.py` — rename field to `secondary_skills: list[str]` + legacy coercion validator.
- **Modify** `aose/sheet/view.py` — `CharacterSheet.secondary_skills: list[str]`; `build_sheet` populates it.
- **Modify** `aose/web/wizard.py` — helpers, GET/identity, skill-reroll, POST/identity, finalize.
- **Modify** `data/secondary_skills.yaml` — the book table with weights.
- **Modify** templates: `wizard/identity.html`, `sheet.html`, `sheet_print.html`, `wizard/review.html`.
- **Modify** `tests/test_secondary_skills.py`; **Create** `tests/test_engine_secondary_skills.py`.

---

## Task 1: `SecondarySkillEntry` model

**Files:**
- Create: `aose/models/secondary_skill.py`
- Modify: `aose/models/__init__.py`
- Test: `tests/test_engine_secondary_skills.py` (created here, extended in Task 3)

- [ ] **Step 1: Write the failing test**

Create `tests/test_engine_secondary_skills.py`:

```python
"""Tests for the SecondarySkillEntry model and the secondary-skill roll engine."""
import random

import pytest

from aose.models import SecondarySkillEntry


def test_entry_defaults_roll_twice_false():
    e = SecondarySkillEntry(name="Farmer", weight=11)
    assert e.name == "Farmer"
    assert e.weight == 11
    assert e.roll_twice is False


def test_entry_rejects_zero_weight():
    with pytest.raises(ValueError):
        SecondarySkillEntry(name="Farmer", weight=0)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv\Scripts\python.exe -m pytest tests/test_engine_secondary_skills.py -q`
Expected: FAIL with `ImportError: cannot import name 'SecondarySkillEntry'`.

- [ ] **Step 3: Create the model**

Create `aose/models/secondary_skill.py`:

```python
from pydantic import BaseModel, ConfigDict, Field


class SecondarySkillEntry(BaseModel):
    """One row of the Secondary Skills table.  ``weight`` is the number of d100
    faces the row spans (its share of the distribution).  Exactly one entry in a
    table carries ``roll_twice`` — the "roll for two skills" outcome, which is
    expanded to two distinct trades at roll time."""
    model_config = ConfigDict(extra="forbid")

    name: str
    weight: int = Field(ge=1)
    roll_twice: bool = False
```

- [ ] **Step 4: Export it**

In `aose/models/__init__.py`, add the import (after the `from .source import Source` line):

```python
from .secondary_skill import SecondarySkillEntry
```

And add `"SecondarySkillEntry",` to the `__all__` list (after `"Source",`).

- [ ] **Step 5: Run test to verify it passes**

Run: `.venv\Scripts\python.exe -m pytest tests/test_engine_secondary_skills.py -q`
Expected: PASS (2 passed).

- [ ] **Step 6: Commit**

```bash
git add aose/models/secondary_skill.py aose/models/__init__.py tests/test_engine_secondary_skills.py
git commit -m "feat(models): SecondarySkillEntry (name/weight/roll_twice)"
```

---

## Task 2: Book table data file

**Files:**
- Modify: `data/secondary_skills.yaml`

- [ ] **Step 1: Replace the file contents**

Overwrite `data/secondary_skills.yaml` with the AOSE Advanced Fantasy table. Weights sum to 100; exactly one `roll_twice` entry:

```yaml
# Secondary skills (AOSE Advanced Fantasy optional rule). Each entry has a
# `weight` = number of d100 faces its book range spans. The single
# `roll_twice: true` entry means "roll for two skills". Weights must sum to 100.
# Edit to match your rulebook of choice; the loader validates the sum and the
# single roll-twice entry on startup.
- {name: Animal Trainer,      weight: 3}    # 01-03
- {name: Armourer,            weight: 2}    # 04-05
- {name: Baker,               weight: 4}    # 06-09
- {name: Blacksmith,          weight: 3}    # 10-12
- {name: Bookbinder,          weight: 1}    # 13
- {name: Bowyer / Fletcher,   weight: 3}    # 14-16
- {name: Brewer,              weight: 4}    # 17-20
- {name: Butcher,             weight: 3}    # 21-23
- {name: Carpenter,           weight: 3}    # 24-26
- {name: Chandler,            weight: 2}    # 27-28
- {name: Cooper,              weight: 5}    # 29-33
- {name: Coppersmith,         weight: 2}    # 34-35
- {name: Farmer,              weight: 11}   # 36-46
- {name: Fisher,              weight: 4}    # 47-50
- {name: Furrier,             weight: 4}    # 51-54
- {name: Glassblower,         weight: 1}    # 55
- {name: Huntsman,            weight: 4}    # 56-59
- {name: Lapidary / Jeweller, weight: 3}    # 60-62
- {name: Lorimer,             weight: 4}    # 63-66
- {name: Mapmaker,            weight: 1}    # 67
- {name: Mason,               weight: 2}    # 68-69
- {name: Miner,               weight: 4}    # 70-73
- {name: Potter,              weight: 3}    # 74-76
- {name: Roper,               weight: 2}    # 77-78
- {name: Seafarer,            weight: 3}    # 79-81
- {name: Shipwright,          weight: 3}    # 82-84
- {name: Tailor,              weight: 3}    # 85-87
- {name: Tanner,              weight: 3}    # 88-90
- {name: Thatcher / Roofer,   weight: 3}    # 91-93
- {name: Woodcutter,          weight: 3}    # 94-96
- {name: Vintner,             weight: 2}    # 97-98
- {name: "Roll for two skills", weight: 2, roll_twice: true}  # 99-00
```

- [ ] **Step 2: Verify the weights sum to 100**

Run: `.venv\Scripts\python.exe -c "import yaml; d=yaml.safe_load(open('data/secondary_skills.yaml')); print(sum(e['weight'] for e in d), sum(1 for e in d if e.get('roll_twice')))"`
Expected: `100 1`

- [ ] **Step 3: Commit**

```bash
git add data/secondary_skills.yaml
git commit -m "data: AOSE Advanced secondary-skills table with d100 weights"
```

---

## Task 3: Engine — `selectable_names` and `roll`

**Files:**
- Create: `aose/engine/secondary_skills.py`
- Test: `tests/test_engine_secondary_skills.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_engine_secondary_skills.py`:

```python
from aose.engine.secondary_skills import (
    SecondarySkillError,
    roll,
    selectable_names,
)

TABLE = [
    SecondarySkillEntry(name="Farmer", weight=11),
    SecondarySkillEntry(name="Mason", weight=2),
    SecondarySkillEntry(name="Bookbinder", weight=1),
    SecondarySkillEntry(name="Roll for two skills", weight=2, roll_twice=True),
]


def test_selectable_names_excludes_roll_twice():
    assert selectable_names(TABLE) == ["Farmer", "Mason", "Bookbinder"]


def test_roll_normal_returns_single_trade():
    # Seed chosen so the weighted pick lands on a normal trade.
    out = roll(TABLE, rng=random.Random(0))
    assert len(out) == 1
    assert out[0] in selectable_names(TABLE)


def test_roll_twice_returns_two_distinct_trades():
    # Force the first pick onto the roll-twice row by using a table whose only
    # non-trade weight dominates, then confirm expansion yields two distinct
    # real trades.
    table = [
        SecondarySkillEntry(name="A", weight=1),
        SecondarySkillEntry(name="B", weight=1),
        SecondarySkillEntry(name="C", weight=1),
        SecondarySkillEntry(name="Roll for two skills", weight=97, roll_twice=True),
    ]
    # Try several seeds; every roll-twice expansion must give two distinct trades.
    for seed in range(50):
        out = roll(table, rng=random.Random(seed))
        if len(out) == 2:
            assert out[0] != out[1]
            assert "Roll for two skills" not in out
            return
    pytest.fail("never hit a roll-twice expansion in 50 seeds")


def test_roll_never_nests_roll_twice():
    # Two roll-twice rows; result must still be two real, distinct trades.
    table = [
        SecondarySkillEntry(name="A", weight=1),
        SecondarySkillEntry(name="B", weight=1),
        SecondarySkillEntry(name="RT1", weight=49, roll_twice=True),
        SecondarySkillEntry(name="RT2", weight=49, roll_twice=True),
    ]
    for seed in range(50):
        out = roll(table, rng=random.Random(seed))
        assert "RT1" not in out and "RT2" not in out
        assert len(set(out)) == len(out)


def test_roll_twice_raises_without_two_trades():
    table = [
        SecondarySkillEntry(name="Only", weight=1),
        SecondarySkillEntry(name="Roll for two skills", weight=99, roll_twice=True),
    ]
    with pytest.raises(SecondarySkillError):
        # Seed onto the roll-twice row; only one real trade -> cannot pick two.
        for seed in range(50):
            roll(table, rng=random.Random(seed))


def test_roll_empty_table_raises():
    with pytest.raises(SecondarySkillError):
        roll([], rng=random.Random(0))


def test_roll_distribution_tracks_weights():
    counts = {"Farmer": 0, "Mason": 0, "Bookbinder": 0}
    rng = random.Random(1234)
    table = [
        SecondarySkillEntry(name="Farmer", weight=11),
        SecondarySkillEntry(name="Mason", weight=2),
        SecondarySkillEntry(name="Bookbinder", weight=1),
    ]
    for _ in range(4000):
        counts[roll(table, rng=rng)[0]] += 1
    assert counts["Farmer"] > counts["Mason"] > counts["Bookbinder"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_engine_secondary_skills.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'aose.engine.secondary_skills'`.

- [ ] **Step 3: Create the engine module**

Create `aose/engine/secondary_skills.py`:

```python
"""Secondary-skill rolling (AOSE optional rule).

Cycle-free: imports only ``random`` and the ``SecondarySkillEntry`` model.
A table is a list of weighted entries; exactly one may be ``roll_twice``.
"""
import random

from aose.models import SecondarySkillEntry


class SecondarySkillError(Exception):
    """Raised when a table cannot satisfy a roll (empty, or a roll-twice with
    fewer than two real trades to draw from)."""


def selectable_names(entries: list[SecondarySkillEntry]) -> list[str]:
    """Trade names a player may hand-pick — excludes the roll-twice entry."""
    return [e.name for e in entries if not e.roll_twice]


def _weighted_pick(
    entries: list[SecondarySkillEntry], rng: random.Random
) -> SecondarySkillEntry:
    total = sum(e.weight for e in entries)
    r = rng.randint(1, total)
    upto = 0
    for e in entries:
        upto += e.weight
        if r <= upto:
            return e
    return entries[-1]  # unreachable with positive integer weights


def roll(
    entries: list[SecondarySkillEntry],
    rng: random.Random | None = None,
) -> list[str]:
    """Weighted pick over the table.  A normal pick returns ``[trade]``; the
    roll-twice outcome expands to two distinct real trades (never nesting).
    Raises ``SecondarySkillError`` on an empty table or a roll-twice that cannot
    draw two distinct trades."""
    rng = rng or random
    if not entries:
        raise SecondarySkillError("No secondary skills configured.")
    picked = _weighted_pick(entries, rng)
    if not picked.roll_twice:
        return [picked.name]
    if len(selectable_names(entries)) < 2:
        raise SecondarySkillError(
            "Roll-for-two needs at least two real trades in the table."
        )
    chosen: list[str] = []
    while len(chosen) < 2:
        e = _weighted_pick(entries, rng)
        if e.roll_twice or e.name in chosen:
            continue
        chosen.append(e.name)
    return chosen
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_engine_secondary_skills.py -q`
Expected: PASS (all tests in the file).

- [ ] **Step 5: Commit**

```bash
git add aose/engine/secondary_skills.py tests/test_engine_secondary_skills.py
git commit -m "feat(engine): weighted secondary-skill roll + roll-for-two"
```

---

## Task 4: Loader parses the weighted table

**Files:**
- Modify: `aose/data/loader.py:8-18` (imports), `:62-83` (`_load_secondary_skills`), `:187` (field type)
- Test: `tests/test_secondary_skills.py` (loader section)

- [ ] **Step 1: Update the loader tests**

In `tests/test_secondary_skills.py`, replace the four loader tests (`test_loader_reads_real_skills_file`, `test_loader_returns_empty_when_file_missing`, `test_loader_strips_blanks_and_dedupes`, `test_loader_rejects_non_list`) and `test_game_data_exposes_skills` with:

```python
def test_loader_reads_real_skills_file():
    skills = _load_secondary_skills(DATA_DIR)
    names = [e.name for e in skills]
    assert "Blacksmith" in names
    assert "Farmer" in names
    assert sum(e.weight for e in skills) == 100
    assert sum(1 for e in skills if e.roll_twice) == 1


def test_loader_returns_empty_when_file_missing(tmp_path):
    assert _load_secondary_skills(tmp_path) == []


def test_loader_dedupes_by_name(tmp_path):
    (tmp_path / "secondary_skills.yaml").write_text(
        yaml.safe_dump([
            {"name": "Healer", "weight": 50},
            {"name": "Healer", "weight": 10},  # dropped (dup name)
            {"name": "Mason", "weight": 48},
            {"name": "Roll for two skills", "weight": 2, "roll_twice": True},
        ]),
        encoding="utf-8",
    )
    skills = _load_secondary_skills(tmp_path)
    assert [e.name for e in skills] == ["Healer", "Mason", "Roll for two skills"]


def test_loader_rejects_non_list(tmp_path):
    (tmp_path / "secondary_skills.yaml").write_text("foo: bar", encoding="utf-8")
    with pytest.raises(ValueError):
        _load_secondary_skills(tmp_path)


def test_loader_rejects_bad_weight_sum(tmp_path):
    (tmp_path / "secondary_skills.yaml").write_text(
        yaml.safe_dump([
            {"name": "Healer", "weight": 50},
            {"name": "Roll for two skills", "weight": 2, "roll_twice": True},
        ]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        _load_secondary_skills(tmp_path)


def test_loader_rejects_no_roll_twice(tmp_path):
    (tmp_path / "secondary_skills.yaml").write_text(
        yaml.safe_dump([{"name": "Healer", "weight": 100}]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        _load_secondary_skills(tmp_path)


def test_game_data_exposes_skills():
    data = GameData.load(DATA_DIR)
    assert "Blacksmith" in [e.name for e in data.secondary_skills]
```

- [ ] **Step 2: Run loader tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_secondary_skills.py -k loader -q`
Expected: FAIL (loader still returns `list[str]`, no validation).

- [ ] **Step 3: Update the loader imports**

In `aose/data/loader.py`, add `SecondarySkillEntry` to the `from aose.models import (...)` block (keep alphabetical-ish ordering, e.g. after `Race,`):

```python
from aose.models import (
    CharClass,
    Enchantment,
    Item,
    LanguageData,
    Race,
    SecondarySkillEntry,
    Source,
    Spell,
    SpellList,
    WeaponQuality,
)
```

- [ ] **Step 4: Rewrite `_load_secondary_skills`**

Replace the whole function body (`aose/data/loader.py:62-83`):

```python
def _load_secondary_skills(data_dir: Path) -> list[SecondarySkillEntry]:
    """Read ``secondary_skills.yaml`` as a weighted table of skill entries.

    Each item is a mapping ``{name, weight, [roll_twice]}``.  Returns an empty
    list if the file is absent (keeps minimal test data dirs usable).  When
    present, weights must sum to 100 and exactly one entry must be ``roll_twice``.
    """
    path = data_dir / "secondary_skills.yaml"
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or []
    if not isinstance(raw, list):
        raise ValueError("secondary_skills.yaml must be a YAML list of mappings")
    entries: list[SecondarySkillEntry] = []
    seen: set[str] = set()
    for obj in raw:
        if not isinstance(obj, dict):
            raise ValueError(
                "secondary_skills.yaml entries must be mappings with name/weight"
            )
        entry = SecondarySkillEntry.model_validate(obj)
        if entry.name in seen:
            continue
        seen.add(entry.name)
        entries.append(entry)
    if not entries:
        return []
    total = sum(e.weight for e in entries)
    if total != 100:
        raise ValueError(
            f"secondary_skills.yaml weights must sum to 100 (got {total})"
        )
    roll_twice_count = sum(1 for e in entries if e.roll_twice)
    if roll_twice_count != 1:
        raise ValueError(
            "secondary_skills.yaml must have exactly one roll_twice entry "
            f"(got {roll_twice_count})"
        )
    return entries
```

- [ ] **Step 5: Update the `GameData` field type**

In `aose/data/loader.py:187`, change:

```python
    secondary_skills: list[str] = field(default_factory=list)
```

to:

```python
    secondary_skills: list[SecondarySkillEntry] = field(default_factory=list)
```

- [ ] **Step 6: Run loader tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_secondary_skills.py -k loader -q`
Expected: PASS. Also run `.venv\Scripts\python.exe -m pytest tests/test_secondary_skills.py::test_game_data_exposes_skills -q` → PASS.

- [ ] **Step 7: Commit**

```bash
git add aose/data/loader.py tests/test_secondary_skills.py
git commit -m "feat(data): load secondary skills as weighted entries; validate sum/roll-twice"
```

---

## Task 5: `CharacterSpec.secondary_skills` (list) + legacy coercion

**Files:**
- Modify: `aose/models/character.py:208` (field), `:233-251` area (add validator)
- Test: `tests/test_secondary_skills.py` (new model unit tests)

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_secondary_skills.py` (top-level, after the imports/fixture — `CharacterSpec` import needed):

```python
from aose.models import CharacterSpec, ClassEntry


def _minimal_spec_kwargs(**over):
    base = dict(
        name="X",
        abilities={"STR": 10, "INT": 10, "WIS": 10, "DEX": 10, "CON": 10, "CHA": 10},
        race_id="dwarf",
        classes=[ClassEntry(class_id="fighter", level=1, hp_rolls=[6])],
        alignment="law",
    )
    base.update(over)
    return base


def test_spec_secondary_skills_defaults_empty():
    spec = CharacterSpec(**_minimal_spec_kwargs())
    assert spec.secondary_skills == []


def test_spec_accepts_list_of_skills():
    spec = CharacterSpec(**_minimal_spec_kwargs(secondary_skills=["Farmer", "Mason"]))
    assert spec.secondary_skills == ["Farmer", "Mason"]


def test_spec_migrates_legacy_singular_none():
    spec = CharacterSpec(**_minimal_spec_kwargs(secondary_skill=None))
    assert spec.secondary_skills == []


def test_spec_migrates_legacy_singular_string():
    spec = CharacterSpec(**_minimal_spec_kwargs(secondary_skill="Blacksmith"))
    assert spec.secondary_skills == ["Blacksmith"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_secondary_skills.py -k "secondary_skills_defaults or list_of_skills or migrates_legacy" -q`
Expected: FAIL (field is still `secondary_skill`; legacy key rejected by `extra="forbid"`).

- [ ] **Step 3: Rename the field**

In `aose/models/character.py:208`, replace:

```python
    secondary_skill: str | None = None
```

with:

```python
    secondary_skills: list[str] = Field(default_factory=list)
```

- [ ] **Step 4: Add the legacy coercion validator**

In `aose/models/character.py`, after the `_migrate_legacy_global_xp` validator (ends at line ~251, inside `CharacterSpec`), add:

```python
    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_secondary_skill(cls, data):
        """Coerce the pre-roll-for-two singular ``secondary_skill`` (str|None)
        into the list-valued ``secondary_skills`` so old saves load under
        ``extra='forbid'``."""
        if isinstance(data, dict) and "secondary_skill" in data:
            legacy = data["secondary_skill"]
            data = {k: v for k, v in data.items() if k != "secondary_skill"}
            if "secondary_skills" not in data:
                if legacy is None:
                    data["secondary_skills"] = []
                elif isinstance(legacy, str):
                    data["secondary_skills"] = [legacy]
                else:
                    data["secondary_skills"] = legacy
        return data
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_secondary_skills.py -k "secondary_skills_defaults or list_of_skills or migrates_legacy" -q`
Expected: PASS (4 passed).

- [ ] **Step 6: Confirm the example still loads**

Run: `.venv\Scripts\python.exe -c "import json; from aose.models import CharacterSpec; CharacterSpec.model_validate(json.load(open('examples/thorin.json'))); print('ok')"`
Expected: `ok` (thorin.json has legacy `secondary_skill: null`).

- [ ] **Step 7: Commit**

```bash
git add aose/models/character.py tests/test_secondary_skills.py
git commit -m "feat(models): CharacterSpec.secondary_skills list + legacy coercion"
```

---

## Task 6: Sheet view exposes `secondary_skills`

**Files:**
- Modify: `aose/sheet/view.py:334` (field), `:1079` (populate)
- Test: covered by Task 8's end-to-end sheet tests; no isolated test here.

- [ ] **Step 1: Rename the sheet field**

In `aose/sheet/view.py:334`, replace:

```python
    secondary_skill: str | None
```

with:

```python
    secondary_skills: list[str]
```

- [ ] **Step 2: Populate it in `build_sheet`**

In `aose/sheet/view.py:1079`, replace:

```python
        secondary_skill=spec.secondary_skill,
```

with:

```python
        secondary_skills=list(spec.secondary_skills),
```

- [ ] **Step 3: Smoke-check imports compile**

Run: `.venv\Scripts\python.exe -c "import aose.sheet.view; print('ok')"`
Expected: `ok`.

- [ ] **Step 4: Commit**

```bash
git add aose/sheet/view.py
git commit -m "feat(sheet): CharacterSheet.secondary_skills (list)"
```

---

## Task 7: Wizard roll/lock behaviour

**Files:**
- Modify: `aose/web/wizard.py:910-920` (helpers), `:971-995` (GET), `:998-1022` (reroll), `:1041-1045` (POST), `:1887` (finalize)
- Test: `tests/test_secondary_skills.py` (wizard section)

- [ ] **Step 1: Update wizard tests**

In `tests/test_secondary_skills.py`, the helper `_drive_to_identity` already lands on identity with Strict Mode default-on. The fixture uses `RuleSet(secondary_skills=True)` which leaves `strict_mode=True` (its default). Update/replace the auto-roll, reroll, and POST tests as follows.

Replace `test_identity_get_auto_rolls_skill_on_first_visit`:

```python
def test_identity_get_auto_rolls_skill_on_first_visit(client):
    draft_id = _drive_to_identity(client)
    draft = load_draft(draft_id, client._drafts_dir)
    assert "secondary_skill" not in draft

    r = client.get(f"/wizard/{draft_id}/identity")
    assert r.status_code == 200

    draft = load_draft(draft_id, client._drafts_dir)
    rolled = draft["secondary_skill"]
    assert isinstance(rolled, list) and len(rolled) >= 1
    names = [e.name for e in GameData.load(DATA_DIR).secondary_skills]
    assert all(s in names for s in rolled)
```

Replace `test_skill_reroll_changes_skill` and `test_skill_reroll_redirects_to_identity` with non-strict variants, and add strict-lock tests:

```python
def _disable_strict(client):
    save_settings(client._settings_path, RuleSet(secondary_skills=True, strict_mode=False))


def test_skill_reroll_changes_skill_when_not_strict(client):
    _disable_strict(client)
    draft_id = _drive_to_identity(client)
    client.get(f"/wizard/{draft_id}/identity")
    before = load_draft(draft_id, client._drafts_dir)["secondary_skill"]
    for _ in range(20):
        client.post(f"/wizard/{draft_id}/identity/skill-reroll")
        after = load_draft(draft_id, client._drafts_dir)["secondary_skill"]
        if after != before:
            return
    pytest.fail("Re-roll never changed the skill after 20 tries")


def test_skill_reroll_redirects_to_identity_when_not_strict(client):
    _disable_strict(client)
    draft_id = _drive_to_identity(client)
    client.get(f"/wizard/{draft_id}/identity")
    r = client.post(f"/wizard/{draft_id}/identity/skill-reroll")
    assert r.status_code == 303
    assert r.headers["location"] == f"/wizard/{draft_id}/identity"


def test_skill_reroll_rejected_when_strict(client):
    # Fixture default: strict_mode=True
    draft_id = _drive_to_identity(client)
    client.get(f"/wizard/{draft_id}/identity")
    r = client.post(f"/wizard/{draft_id}/identity/skill-reroll")
    assert r.status_code == 400


def test_identity_get_hides_controls_when_strict(client):
    draft_id = _drive_to_identity(client)
    r = client.get(f"/wizard/{draft_id}/identity")
    assert "Re-roll skill" not in r.text


def test_identity_get_shows_controls_when_not_strict(client):
    _disable_strict(client)
    draft_id = _drive_to_identity(client)
    r = client.get(f"/wizard/{draft_id}/identity")
    assert "Re-roll skill" in r.text
```

Replace `test_post_identity_persists_skill_and_advances` and `test_post_identity_rejects_unknown_skill`:

```python
def test_post_identity_manual_pick_collapses_to_one_when_not_strict(client):
    _disable_strict(client)
    draft_id = _drive_to_identity(client)
    client.get(f"/wizard/{draft_id}/identity")
    r = client.post(
        f"/wizard/{draft_id}/identity",
        data={"name": "Gloin", "alignment": "law", "secondary_skill": "Healer"},
    )
    assert r.status_code == 303
    assert r.headers["location"] == f"/wizard/{draft_id}/equipment"
    assert load_draft(draft_id, client._drafts_dir)["secondary_skill"] == ["Healer"]


def test_post_identity_strict_ignores_submitted_skill(client):
    draft_id = _drive_to_identity(client)
    client.get(f"/wizard/{draft_id}/identity")
    locked = load_draft(draft_id, client._drafts_dir)["secondary_skill"]
    client.post(
        f"/wizard/{draft_id}/identity",
        data={"name": "Gloin", "alignment": "law", "secondary_skill": "Healer"},
    )
    assert load_draft(draft_id, client._drafts_dir)["secondary_skill"] == locked


def test_post_identity_rejects_unknown_skill_when_not_strict(client):
    _disable_strict(client)
    draft_id = _drive_to_identity(client)
    client.get(f"/wizard/{draft_id}/identity")
    r = client.post(
        f"/wizard/{draft_id}/identity",
        data={"name": "X", "alignment": "law", "secondary_skill": "Astronaut"},
    )
    assert r.status_code == 400
```

Note: `_drive_to_identity` posts HP under strict by default; `_disable_strict` must be called **before** `_drive_to_identity` so the whole draft uses the non-strict ruleset (settings are snapshotted into the draft at `/wizard/new`).

- [ ] **Step 2: Run wizard tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_secondary_skills.py -k "reroll or auto_rolls or manual_pick or strict or controls or unknown_skill" -q`
Expected: FAIL (helpers still return a single string; no strict gating).

- [ ] **Step 3: Update the skill helpers**

In `aose/web/wizard.py:912-920`, replace `_available_skills` and `_roll_skill`:

```python
def _available_skills(request: Request) -> list[str]:
    from aose.engine.secondary_skills import selectable_names
    return selectable_names(request.app.state.game_data.secondary_skills)


def _roll_skill(request: Request) -> list[str] | None:
    from aose.engine.secondary_skills import roll
    entries = request.app.state.game_data.secondary_skills
    if not entries:
        return None
    return roll(entries)
```

- [ ] **Step 4: Update `GET /identity`**

In `aose/web/wizard.py:981-993`, replace the skill block:

```python
    ctx["show_skill"] = rs.secondary_skills
    if rs.secondary_skills:
        skills = _available_skills(request)
        if not skills:
            raise HTTPException(
                500,
                "Secondary Skills rule is active but data/secondary_skills.yaml is empty.",
            )
        if "secondary_skill" not in draft:
            draft["secondary_skill"] = random.choice(skills)
            save_draft(draft_id, draft, _drafts_dir(request))
        ctx["skills"] = skills
        ctx["current_skill"] = draft.get("secondary_skill")
```

with:

```python
    ctx["show_skill"] = rs.secondary_skills
    if rs.secondary_skills:
        skills = _available_skills(request)
        if not skills:
            raise HTTPException(
                500,
                "Secondary Skills rule is active but data/secondary_skills.yaml is empty.",
            )
        if "secondary_skill" not in draft:
            rolled = _roll_skill(request)
            if rolled is None:
                raise HTTPException(500, "No secondary skills configured.")
            draft["secondary_skill"] = rolled
            save_draft(draft_id, draft, _drafts_dir(request))
        ctx["skills"] = skills
        ctx["skill_locked"] = rs.strict_mode
        ctx["current_skills"] = draft.get("secondary_skill") or []
```

- [ ] **Step 5: Update the reroll route**

In `aose/web/wizard.py:998-1022`, change `post_identity_skill_reroll` to reject under strict and store a list. Replace the body from the `skill = _roll_skill(request)` line onward (keep the name/alignment/language carry-over above it), and add the strict check right after `draft = _load(...)`:

```python
@router.post("/{draft_id}/identity/skill-reroll")
async def post_identity_skill_reroll(request: Request, draft_id: str):
    draft = _load(request, draft_id)
    if _ruleset_of(draft).strict_mode:
        raise HTTPException(400, "Secondary skill is locked in Strict Mode.")
    form = await request.form()

    name = (form.get("name") or "").strip()
    if name:
        draft["name"] = name

    data = request.app.state.game_data
    alignment = form.get("alignment")
    allowed = {o["id"] for o in _identity_alignment_options(draft, data)}
    if alignment in allowed:
        draft["alignment"] = alignment

    chosen_languages = list(dict.fromkeys(form.getlist("language")))
    if chosen_languages:
        draft["languages"] = chosen_languages

    skill = _roll_skill(request)
    if skill is None:
        raise HTTPException(500, "No secondary skills configured.")
    draft["secondary_skill"] = skill
    save_draft(draft_id, draft, _drafts_dir(request))
    return _redirect(f"/wizard/{draft_id}/identity")
```

- [ ] **Step 6: Update `POST /identity`**

In `aose/web/wizard.py:1041-1045`, replace the skill block:

```python
    if rs.secondary_skills:
        secondary_skill = form.get("secondary_skill")
        if secondary_skill not in _available_skills(request):
            raise HTTPException(400, f"Unknown skill: {secondary_skill!r}")
        draft["secondary_skill"] = secondary_skill
```

with:

```python
    if rs.secondary_skills:
        if rs.strict_mode:
            # Locked: keep whatever was rolled on first visit; ignore the form.
            draft.setdefault("secondary_skill", [])
        else:
            submitted = form.get("secondary_skill")
            if submitted:
                if submitted not in _available_skills(request):
                    raise HTTPException(400, f"Unknown skill: {submitted!r}")
                draft["secondary_skill"] = [submitted]  # manual collapses to one
            # No submission -> keep the current draft value (re-rolled list).
```

- [ ] **Step 7: Update finalize**

In `aose/web/wizard.py:1887`, replace:

```python
        secondary_skill=draft.get("secondary_skill"),
```

with:

```python
        secondary_skills=list(draft.get("secondary_skill") or []),
```

- [ ] **Step 8: Run wizard tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_secondary_skills.py -k "reroll or auto_rolls or manual_pick or strict or controls or unknown_skill" -q`
Expected: PASS (note: `test_identity_get_shows_controls_when_not_strict` depends on Task 8's template; it will pass after Task 8 — run it then).

- [ ] **Step 9: Commit**

```bash
git add aose/web/wizard.py tests/test_secondary_skills.py
git commit -m "feat(wizard): weighted skill roll; strict lock; manual pick collapses to one"
```

---

## Task 8: Templates

**Files:**
- Modify: `aose/web/templates/wizard/identity.html:22-39`, `sheet.html:200-203`, `sheet_print.html:109-113`, `wizard/review.html:51-53`
- Test: `tests/test_secondary_skills.py` (sheet/print/review end-to-end, updated)

- [ ] **Step 1: Update the end-to-end render tests**

In `tests/test_secondary_skills.py`, the existing `test_skill_persists_to_character_and_sheet`, `test_skill_appears_on_print_page`, `test_review_page_includes_skill`, and `test_skill_does_not_render_when_absent` POST a single `secondary_skill` value. Under strict mode (fixture default) the POST is now ignored, so set non-strict and assert against the rolled value, or assert the section renders. Replace them with:

```python
def test_two_skill_result_persists_and_renders(client):
    _disable_strict(client)
    draft_id = _drive_to_identity(client)
    client.get(f"/wizard/{draft_id}/identity")
    # Force a known two-skill result directly in the draft.
    from aose.characters import save_draft
    draft = load_draft(draft_id, client._drafts_dir)
    draft["secondary_skill"] = ["Farmer", "Mason"]
    save_draft(draft_id, draft, client._drafts_dir)
    client.post(
        f"/wizard/{draft_id}/identity",
        data={"name": "Gloin", "alignment": "law"},  # no skill field -> keep list
    )
    char_id = _finish_wizard(client, draft_id)

    spec = load_character(char_id, client._characters_dir)
    assert spec.secondary_skills == ["Farmer", "Mason"]

    r = client.get(f"/character/{char_id}")
    assert "Secondary Skill" in r.text
    assert "Farmer, Mason" in r.text


def test_skill_appears_on_print_page(client):
    _disable_strict(client)
    draft_id = _drive_to_identity(client)
    client.get(f"/wizard/{draft_id}/identity")
    client.post(
        f"/wizard/{draft_id}/identity",
        data={"name": "Gloin", "alignment": "law", "secondary_skill": "Scribe"},
    )
    char_id = _finish_wizard(client, draft_id)
    r = client.get(f"/character/{char_id}/print")
    assert "Secondary Skill" in r.text
    assert "Scribe" in r.text


def test_review_page_includes_skill(client):
    _disable_strict(client)
    draft_id = _drive_to_identity(client)
    client.get(f"/wizard/{draft_id}/identity")
    client.post(
        f"/wizard/{draft_id}/identity",
        data={"name": "Gloin", "alignment": "law", "secondary_skill": "Mason"},
    )
    client.post(f"/wizard/{draft_id}/equipment/roll-gold")
    client.post(f"/wizard/{draft_id}/equipment")
    r = client.get(f"/wizard/{draft_id}/review")
    assert "Mason" in r.text


def test_skill_does_not_render_when_absent(client):
    save_settings(client._settings_path, RuleSet(secondary_skills=False))
    draft_id = _drive_to_identity(client)
    client.post(
        f"/wizard/{draft_id}/identity",
        data={"name": "Gloin", "alignment": "law"},
    )
    char_id = _finish_wizard(client, draft_id)
    r = client.get(f"/character/{char_id}")
    assert "Secondary Skill" not in r.text
```

Note: `test_skill_appears_on_print_page` / `test_review_page_includes_skill` use a manual pick under non-strict, so the asserted trade is deterministic. `Scribe`/`Mason` must be selectable names — `Scribe` is **not** in the new book table, so use `Mason` for both. Update the print test to use `Mason` as well:

```python
def test_skill_appears_on_print_page(client):
    _disable_strict(client)
    draft_id = _drive_to_identity(client)
    client.get(f"/wizard/{draft_id}/identity")
    client.post(
        f"/wizard/{draft_id}/identity",
        data={"name": "Gloin", "alignment": "law", "secondary_skill": "Mason"},
    )
    char_id = _finish_wizard(client, draft_id)
    r = client.get(f"/character/{char_id}/print")
    assert "Secondary Skill" in r.text
    assert "Mason" in r.text
```

Also: the manual-pick path requires `secondary_skill` already present in the draft (auto-rolled on the GET). The GET call is included in each test.

- [ ] **Step 2: Run render tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_secondary_skills.py -k "two_skill_result or print_page or review_page or does_not_render" -q`
Expected: FAIL (templates still read `sheet.secondary_skill`; identity template references `current_skill`).

- [ ] **Step 3: Update `wizard/identity.html`**

Replace the `{% if show_skill %}` fieldset (`aose/web/templates/wizard/identity.html:22-39`):

```html
    {% if show_skill %}
    <fieldset class="wfield">
        <legend>Secondary Skill</legend>
        {% if skill_locked %}
        <p class="muted">A humble trade rolled at character creation (Strict Mode — locked).</p>
        <p style="margin:0">{{ current_skills | join(", ") if current_skills else "—" }}</p>
        {% else %}
        <p class="muted">A humble trade from before adventuring — we've rolled one;
           re-roll, or choose a single skill instead.</p>
        <p style="margin:0 0 6px"><strong>Rolled:</strong>
           {{ current_skills | join(", ") if current_skills else "—" }}</p>
        <div class="skill-row">
            <label class="wfield">
                <span>Or choose a skill</span>
                <select name="secondary_skill">
                    <option value="">— keep rolled —</option>
                    {% for s in skills %}
                    <option value="{{ s }}"
                        {% if current_skills | length == 1 and s == current_skills[0] %}selected{% endif %}>{{ s }}</option>
                    {% endfor %}
                </select>
            </label>
            <button type="submit" formaction="/wizard/{{ draft_id }}/identity/skill-reroll" formnovalidate>Re-roll skill</button>
        </div>
        {% endif %}
    </fieldset>
    {% endif %}
```

- [ ] **Step 4: Update `sheet.html`**

Replace `aose/web/templates/sheet.html:200-203`:

```html
          {% if sheet.secondary_skills %}
          <div class="subhead">Secondary Skill</div>
          <p style="margin:0 0 4px">{{ sheet.secondary_skills | join(", ") }}</p>
          {% endif %}
```

- [ ] **Step 5: Update `sheet_print.html`**

Replace `aose/web/templates/sheet_print.html:109-113`:

```html
    {% if sheet.secondary_skills %}
    <section class="section">
        <h2>Secondary Skill</h2>
        <p style="margin:2pt 0; font-size:9pt;">{{ sheet.secondary_skills | join(", ") }}</p>
    </section>
    {% endif %}
```

- [ ] **Step 6: Update `wizard/review.html`**

Replace `aose/web/templates/wizard/review.html:51-53`:

```html
            {% if sheet.secondary_skills %}
            <div class="stat-row"><span>Skill</span><span>{{ sheet.secondary_skills | join(", ") }}</span></div>
            {% endif %}
```

- [ ] **Step 7: Run render tests + the deferred control test to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_secondary_skills.py -k "two_skill_result or print_page or review_page or does_not_render or controls" -q`
Expected: PASS.

- [ ] **Step 8: Commit**

```bash
git add aose/web/templates/wizard/identity.html aose/web/templates/sheet.html aose/web/templates/sheet_print.html aose/web/templates/wizard/review.html tests/test_secondary_skills.py
git commit -m "feat(ui): render secondary skills list; strict lock + manual-pick controls"
```

---

## Task 9: Full-suite regression + manual smoke

**Files:** none (verification only)

- [ ] **Step 1: Run the secondary-skills tests in full**

Run: `.venv\Scripts\python.exe -m pytest tests/test_secondary_skills.py tests/test_engine_secondary_skills.py -q`
Expected: PASS (no failures).

- [ ] **Step 2: Run the whole suite**

Run: `.venv\Scripts\python.exe -m pytest tests/ -q`
Expected: PASS except the two pre-existing breadcrumb-label failures in `test_wizard_class_setup` / `test_wizard_identity` documented in CLAUDE.md, and the known trailing `pytest-current` PermissionError on Windows. Confirm no **new** failures, and specifically confirm no failures referencing `secondary_skill` outside the two known cases. If `test_wizard_identity` gains a *new* failure (not the known breadcrumb-label one), investigate — it touches the identity page.

- [ ] **Step 3: Manual smoke (optional but recommended)**

Start the app: `.venv\Scripts\python.exe -m uvicorn aose.web.app:app --reload`
- New character with Strict Mode + Secondary Skills on → identity page shows a rolled skill, no re-roll/select controls.
- New character with Strict Mode off → re-roll changes the skill; choosing one from the dropdown and advancing stores exactly that one; occasionally a re-roll yields two comma-joined skills.
- Sheet + print page show the skill(s).

- [ ] **Step 4: Update CLAUDE.md "Current state" note**

Add a short bullet under a new dated "Current state" heading summarising: weighted secondary-skills table (book-faithful d100 weights), `SecondarySkillEntry` model, `aose/engine/secondary_skills.py`, `CharacterSpec.secondary_skills` list + roll-for-two, Strict-Mode lock. Reference the spec/plan paths.

- [ ] **Step 5: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: note weighted secondary-skills feature in CLAUDE.md"
```

---

## Self-Review Notes

- **Spec coverage:** data format (Task 2), `SecondarySkillEntry` (Task 1), loader validation sum/roll-twice (Task 4), engine `roll`/`selectable_names`/no-nest/distinct (Task 3), `CharacterSpec` list + coercion (Task 5), sheet field (Task 6), strict lock + non-strict re-roll + manual-collapse-to-one (Task 7), templates incl. comma-join + hidden-when-empty (Task 8), tests across all (each task). No back-nav lock added — matches the design decision.
- **Type consistency:** `secondary_skills` (list[str]) on both `CharacterSpec` and `CharacterSheet`; draft dict key stays `secondary_skill` (value is a list) end-to-end; `GameData.secondary_skills` is `list[SecondarySkillEntry]`; `_available_skills` returns trade-name strings; `_roll_skill` returns `list[str] | None`.
- **Naming caution:** `RuleSet.secondary_skills` (bool flag) and `CharacterSpec.secondary_skills` (list) coexist on different models — intentional, no clash.
- **Data caveat:** the old list had names (Scribe, Healer, Gambler…) absent from the book table; tests were updated to use book-table names (Mason, Farmer, Healer only where a temp table defines it).
