# Wizard buy-only shop + "Not usable" equip indicator — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the wizard equipment shop hide magic items and offer Buy only, and show a "Not usable" indicator (in both the wizard and live-sheet shop drawers) for equippable items the character's class cannot use.

**Architecture:** The shop listing is built by `shop_categories(...)` in `aose/engine/shop.py` (→ `ShopItem` rows) and rendered by the shared partial `aose/web/templates/_equipment_ui.html`. We extend `shop_categories` with an `include_magic` filter and class-allowance parameters (computing each row's `class_allowed` via the existing `class_allows()` helper), thread the already-computed allowance sets in from both routes, and gate the template's `add` button and render the existing "Not usable" convention.

**Tech Stack:** Python 3, FastAPI, Pydantic v2, Jinja2, pytest. Run commands with the venv Python: `.venv\Scripts\python.exe`.

---

### Task 1: Engine — `ShopItem.class_allowed`, `include_magic`, and allowance params

**Files:**
- Modify: `aose/engine/shop.py` (the `ShopItem` model ~lines 27-35; `shop_categories` ~lines 145-177)
- Test: `tests/test_bundle_purchases.py` (append new tests; reuses the existing `_fake_data()` helper there)

- [ ] **Step 1: Write failing tests**

Append to `tests/test_bundle_purchases.py`. These need equippable items, so build a small data set inline (the file's `_fake_data()` only has gear). Add at the end of the file:

```python
def _fake_data_with_gear_and_arms():
    """Gear + one weapon + one armour, for class-allowance / magic filtering tests."""
    from aose.models import Weapon, Armor
    return GameData(items={
        "torch": AdventuringGear(
            id="torch", name="Torch", category="adventuring_gear",
            item_type="gear", cost_gp=1, bundle_count=6,
        ),
        "dagger": Weapon(
            id="dagger", name="Dagger", category="weapons",
            item_type="weapon", cost_gp=3, damage="1d4",
        ),
        "plate_mail": Armor(
            id="plate_mail", name="Plate Mail", category="armour",
            item_type="armor", cost_gp=60, ac=3,
        ),
    })


def test_shop_categories_include_magic_default_true_keeps_magic():
    from aose.models import AdventuringGear as _AG
    data = GameData(items={
        "torch": _AG(id="torch", name="Torch", category="adventuring_gear",
                     item_type="gear", cost_gp=1),
        "ring": _AG(id="ring", name="Ring of X", category="magic_items",
                    item_type="gear", cost_gp=0, magic=True),
    })
    ids = {i.id for c in shop_categories(data) for i in c.items}
    assert "ring" in ids


def test_shop_categories_include_magic_false_drops_magic():
    from aose.models import AdventuringGear as _AG
    data = GameData(items={
        "torch": _AG(id="torch", name="Torch", category="adventuring_gear",
                     item_type="gear", cost_gp=1),
        "ring": _AG(id="ring", name="Ring of X", category="magic_items",
                    item_type="gear", cost_gp=0, magic=True),
    })
    ids = {i.id for c in shop_categories(data, include_magic=False) for i in c.items}
    assert "torch" in ids
    assert "ring" not in ids


def test_shop_item_class_allowed_defaults_true():
    cats = shop_categories(_fake_data_with_gear_and_arms())
    items = {i.id: i for c in cats for i in c.items}
    assert items["plate_mail"].class_allowed is True  # no allowance args → all allowed
    assert items["torch"].class_allowed is True


def test_shop_item_class_allowed_flags_disallowed_arms():
    data = _fake_data_with_gear_and_arms()
    cats = shop_categories(
        data,
        allowed_weapons={"dagger"},   # base weapon id set
        allowed_armor=set(),          # no armour allowed (e.g. magic-user)
        allow_shields=False,
    )
    items = {i.id: i for c in cats for i in c.items}
    assert items["plate_mail"].class_allowed is False
    assert items["dagger"].class_allowed is True
    assert items["torch"].class_allowed is True   # non-equippable gear always True
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_bundle_purchases.py -q`
Expected: the four new tests FAIL (`shop_categories() got an unexpected keyword argument 'include_magic'` / `ShopItem` has no `class_allowed`). Pre-existing tests still pass.

- [ ] **Step 3: Add `class_allowed` to `ShopItem`**

In `aose/engine/shop.py`, in the `ShopItem` model add the field (next to `magic`):

```python
class ShopItem(BaseModel):
    id: str
    name: str
    category: str
    cost_gp: float
    weight_cn: int = 0
    magic: bool = False
    class_allowed: bool = True
    bundle_count: int = 1
    detail: DetailCard | None = None
```

- [ ] **Step 4: Extend `shop_categories` with the new parameters**

Replace the `shop_categories` signature and body (lines ~145-177) with:

```python
def shop_categories(data: GameData, ruleset: RuleSet | None = None,
                    include_magic: bool = True,
                    allowed_weapons: "set[str] | str" = "all",
                    allowed_armor: "set[str] | str" = "all",
                    allow_shields: bool = True) -> list[ShopCategory]:
    """Group every item in ``data.items`` by its ``category`` field, sorted
    alphabetically.  Within a category, items are sorted by cost then name so
    the cheap stuff is at the top.  When ``ruleset`` is given, items from a
    disabled source are omitted.  ``include_magic=False`` drops magic items
    entirely (the wizard's buy-with-starting-gold shop).  The allowance args
    mirror :func:`class_allows`; each emitted ``ShopItem`` carries the
    resulting ``class_allowed`` flag (non-equippable gear is always True)."""
    by_cat: dict[str, list[Item]] = {}
    for item in data.items.values():
        is_magic = getattr(item, "item_type", None) == "magic" or getattr(
            item, "magic", False
        )
        if not include_magic and is_magic:
            continue
        if ruleset is not None:
            category = "magic_items" if is_magic else "equipment"
            if not content_enabled(item.source, category, ruleset):
                continue
        by_cat.setdefault(item.category, []).append(item)

    out: list[ShopCategory] = []
    for cid in sorted(by_cat):
        items = sorted(by_cat[cid], key=lambda i: (i.cost_gp, i.name))
        out.append(ShopCategory(
            id=cid,
            name=_category_label(cid),
            items=[
                ShopItem(
                    id=i.id, name=i.name, category=i.category,
                    cost_gp=i.cost_gp, weight_cn=i.weight_cn,
                    magic=i.magic, bundle_count=_bundle_count(i),
                    class_allowed=class_allows(
                        i, allowed_weapons, allowed_armor, allow_shields),
                    detail=item_card(i),
                )
                for i in items
            ],
        ))
    return out
```

Note: the `is_magic` computation moved above the `ruleset` check so it can drive the magic filter; the ruleset branch reuses it.

- [ ] **Step 5: Run the tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_bundle_purchases.py tests/test_containers.py -q`
Expected: PASS (new tests + existing `test_shop_categories_includes_adventuring_gear_and_magic` in test_containers.py still green).

- [ ] **Step 6: Commit**

```bash
git add aose/engine/shop.py tests/test_bundle_purchases.py
git commit -m "feat(shop): ShopItem.class_allowed + include_magic/allowance params"
```

---

### Task 2: Template — gate the `add` button and render "Not usable"

**Files:**
- Modify: `aose/web/templates/_equipment_ui.html` (shop row action cell, lines ~56-69; header doc comment lines ~3-15)

No standalone test here — defaults keep the partial backward-compatible (`shop_allow_add | default(True)`), and the behaviour is asserted by the route integration tests in Tasks 3 and 4.

- [ ] **Step 1: Update the partial's header doc comment**

In the `Caller must supply:` block near the top, add a line documenting the new flag (after the `magic_acquisition` line):

```
     - magic_acquisition   bool
     - shop_allow_add      bool   (optional, default True; False = Buy-only, no free "add")
```

- [ ] **Step 2: Replace the shop row action cell**

Replace the `<td class="n">` action cell (the block currently spanning the Buy form and the `add` form, lines ~56-69) with:

```html
            <td class="n">
                {% if not item.magic %}
                <form method="post" action="{{ target_url_prefix }}/buy" class="inline-form">
                    <input type="hidden" name="item_id" value="{{ item.id }}">
                    <button class="btn tool dark" type="submit"
                            {% if item.cost_gp > gold %}disabled{% endif %}>Buy</button>
                </form>
                {% endif %}
                {% if shop_allow_add | default(True) %}
                <form method="post" action="{{ target_url_prefix }}/add" class="inline-form">
                    <input type="hidden" name="item_id" value="{{ item.id }}">
                    <button class="btn link" type="submit"
                            title="Add to inventory without spending gold">add</button>
                </form>
                {% endif %}
                {% if not item.class_allowed %}
                <span class="muted small" title="Your class cannot use this item">Not usable</span>
                {% endif %}
            </td>
```

- [ ] **Step 3: Sanity-check the template parses**

Run: `.venv\Scripts\python.exe -c "from jinja2 import Environment, FileSystemLoader; Environment(loader=FileSystemLoader('aose/web/templates')).get_template('_equipment_ui.html'); print('ok')"`
Expected: prints `ok` (no `TemplateSyntaxError`).

- [ ] **Step 4: Commit**

```bash
git add aose/web/templates/_equipment_ui.html
git commit -m "feat(shop): gate add button + render Not usable indicator"
```

---

### Task 3: Wizard route — buy-only, no magic, allowance-aware shop

**Files:**
- Modify: `aose/web/wizard.py` (`_equipment_context`, ~lines 1626-1680)
- Test: `tests/test_wizard.py` (append; reuses `_start_draft`, `_advance_to_equipment`, `_override_abilities`)

- [ ] **Step 1: Write failing integration tests**

Append to `tests/test_wizard.py`:

```python
def test_wizard_shop_hides_magic_and_is_buy_only(client, tmp_path):
    draft_id = _start_draft(client)
    _advance_to_equipment(client, tmp_path, draft_id)
    client.post(f"/wizard/{draft_id}/equipment/roll-gold")
    r = client.get(f"/wizard/{draft_id}/equipment")
    assert r.status_code == 200
    # Magic items are gone from the wizard shop.
    assert "Potion of Clairaudience" not in r.text
    # Buy-only: no free "add" action targets the wizard equipment endpoint.
    assert f"/wizard/{draft_id}/equipment/add" not in r.text
    # Buy is still present.
    assert f"/wizard/{draft_id}/equipment/buy" in r.text


def test_wizard_shop_flags_not_usable_for_class(client, tmp_path):
    draft_id = _start_draft(client)
    # Magic-user: no armour, daggers only — plate mail must be "Not usable".
    _override_abilities(tmp_path, draft_id, {
        "STR": 10, "INT": 10, "WIS": 10, "DEX": 10, "CON": 10, "CHA": 10
    })
    client.post(f"/wizard/{draft_id}/abilities", data={})
    client.post(f"/wizard/{draft_id}/race", data={"race_id": "human"})
    client.post(f"/wizard/{draft_id}/class", data={"class_id": "magic_user"})
    client.post(f"/wizard/{draft_id}/adjust", data={})
    client.post(f"/wizard/{draft_id}/hp/roll")
    client.post(f"/wizard/{draft_id}/hp")
    client.post(f"/wizard/{draft_id}/identity",
                data={"name": "Magus", "alignment": "neutral"})
    client.post(f"/wizard/{draft_id}/equipment/roll-gold")
    r = client.get(f"/wizard/{draft_id}/equipment")
    assert r.status_code == 200
    assert "Not usable" in r.text
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_wizard.py -k "buy_only or not_usable" -q`
Expected: FAIL (magic items still rendered / `add` route still present / no "Not usable").

- [ ] **Step 3: Wire allowance + buy-only into `_equipment_context`**

In `aose/web/wizard.py`, inside `_equipment_context`, locate the returned dict (the `return {...}` near line 1669). Just before the `return`, compute the class list and allowance sets:

```python
    ruleset = _ruleset_of(draft)
    classes = [game_data.classes[cid] for cid in _class_ids(draft)
               if cid in game_data.classes]
```

Then change the `shop` and add the `shop_allow_add` entries in the returned dict:

```python
        "shop": shop_categories(
            game_data, ruleset, include_magic=False,
            allowed_weapons=allowed_weapon_ids(classes, game_data, ruleset),
            allowed_armor=allowed_armor_ids(classes, game_data),
            allow_shields=shields_allowed(classes),
        ),
        "shop_allow_add": False,
```

(Remove the old `"shop": shop_categories(game_data, _ruleset_of(draft)),` line — it is replaced by the call above. `allowed_weapon_ids`, `allowed_armor_ids`, `shields_allowed`, `_class_ids`, and `_ruleset_of` are already imported/defined in this module.)

- [ ] **Step 4: Run the tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_wizard.py -k "buy_only or not_usable" -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add aose/web/wizard.py tests/test_wizard.py
git commit -m "feat(wizard): buy-only shop, no magic items, Not usable indicator"
```

---

### Task 4: Sheet route — allowance-aware shop, keep add + magic

**Files:**
- Modify: `aose/web/routes.py` (`character_sheet`, the context dict ~lines 183-206)
- Test: `tests/test_web.py` (append a render test; reuses its module-scoped `client` fixture and the `thorin` example character)

- [ ] **Step 1: Write the failing test (regression guard)**

Append to `tests/test_web.py` (the file's module-scoped `client` fixture serves the example characters dir, which includes `thorin`):

```python
def test_sheet_shop_keeps_magic_and_add(client):
    # Live sheet shop still lists magic items and offers the free "add" action.
    r = client.get("/character/thorin")
    assert r.status_code == 200
    assert "Potion of Clairaudience" in r.text
    assert "/equipment/add" in r.text
```

- [ ] **Step 2: Run the test to confirm the baseline**

Run: `.venv\Scripts\python.exe -m pytest tests/test_web.py -k "keeps_magic_and_add" -q`
Expected: PASS already — sheet behaviour is unchanged so far, so this guards against accidentally dropping magic/add on the sheet when wiring Step 3.

- [ ] **Step 4: Make the sheet shop allowance-aware (and explicit about add)**

In `aose/web/routes.py`, in `character_sheet`, just before the `TemplateResponse`, build the class list:

```python
    classes = [game_data.classes[e.class_id] for e in spec.classes
               if e.class_id in game_data.classes]
```

Replace the `"shop": shop_categories(game_data, spec.ruleset),` context entry with:

```python
            "shop": shop_categories(
                game_data, spec.ruleset,
                allowed_weapons=allowed_weapon_ids(classes, game_data, spec.ruleset),
                allowed_armor=allowed_armor_ids(classes, game_data),
                allow_shields=shields_allowed(classes),
            ),
            "shop_allow_add": True,
```

(`allowed_weapon_ids`, `allowed_armor_ids`, `shields_allowed` are already imported in `routes.py` — they're used by `_equip_gates`. `include_magic` defaults to `True`, so magic stays.)

- [ ] **Step 5: Run the test to verify it still passes**

Run: `.venv\Scripts\python.exe -m pytest tests/test_web.py -k "keeps_magic_and_add" -q`
Expected: PASS (magic + add preserved).

- [ ] **Step 6: Commit**

```bash
git add aose/web/routes.py tests/test_web.py
git commit -m "feat(sheet): allowance-aware shop with Not usable indicator"
```

---

### Task 5: Full suite + docs

**Files:**
- Modify: `docs/CHANGELOG.md` (one-line row at top)
- Modify: `docs/ARCHITECTURE.md` (update the spells/equipment/shop subsystem note in place)

- [ ] **Step 1: Run the whole test suite**

Run: `.venv\Scripts\python.exe -m pytest tests/ -q`
Expected: PASS. (Ignore the trailing `PermissionError` on `pytest-current` — a known Windows-tempdir quirk.)

- [ ] **Step 2: Add the CHANGELOG row**

Add a single dated row to the top of `docs/CHANGELOG.md`:

```
| 2026-06-29 | Wizard buy-only shop (no magic items) + "Not usable" equip indicator in both shop drawers | wizard-buy-only-shop | 2026-06-29-wizard-buy-only-shop-and-not-usable-indicator |
```

(Match the existing column layout in that file — adjust to its actual header/format.)

- [ ] **Step 3: Update ARCHITECTURE.md in place**

Find the shop/equipment subsystem section in `docs/ARCHITECTURE.md` and edit it to note: `shop_categories` now takes `include_magic` and class-allowance args; the wizard shop is buy-only with magic filtered out, and both shop drawers surface a `class_allowed` "Not usable" indicator via the shared `_equipment_ui.html`. Edit the existing topic — do not append a dated entry.

- [ ] **Step 4: Commit**

```bash
git add docs/CHANGELOG.md docs/ARCHITECTURE.md
git commit -m "docs: wizard buy-only shop + Not usable indicator"
```

---

## Notes for the implementer

- Run Python via `.venv\Scripts\python.exe` (the venv is not auto-activated). `uvicorn` bare won't work.
- Model imports for tests (`Weapon`, `Armor`, `AdventuringGear`) come from `aose.models`. If a model's required fields differ from the examples above (e.g. `Weapon`/`Armor` need other fields), open `aose/models/` and supply the minimal valid set — the test only needs the item to be a `Weapon`/`Armor` instance for `class_allows()` to classify it.
- `class_allows()` keys on base weapon/armour ids (`base_weapon_id`/`base_armor_id`). For the Task 1 unit test, the allowance set must contain the item's base id; for plain catalog ids like `dagger`/`plate_mail` the base id is the id itself.
- No data migrations (project convention — app isn't deployed).
