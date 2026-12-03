# 3D Dice Roller Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Server-rolled dice are replayed as 3D dice (with sound) before the page shows the result.

**Architecture:** A contextvar "tray" in `aose/engine/dice.py` records every real die; `SpaRedirectMiddleware` attaches it to the `{"redirect"}` JSON. The Svelte request cycle plays the dice (predetermined, `@3d-dice/dice-box-threejs`) in parallel with fetching the target page, and commits after both.

**Tech Stack:** Python/FastAPI, Svelte 5, Vite, `@3d-dice/dice-box-threejs@0.0.12` (three, cannon-es).

**Spec:** `docs/superpowers/specs/2026-12-03-3d-dice-roller-design.md`

## Global Constraints

- Dice colour ≈ `#7a1414`, numerals black, font IM Fell English, material `plastic`, surface sound `wood_table`.
- Recorded sides only ∈ {2,3,4,6,8,10,12,20,100}.
- Library never imported during SSR; loaded via dynamic `import()`.
- Overlay canvas `position:fixed`, `pointer-events:none`, mounted outside the transformed stage.

## Review Focus

- Library load failure / WebGL unavailable → page still commits, no error toast.
- Roll request that redirects with no dice → no delay, no library load.
- `roll_hp` reroll house rule → only the kept value is recorded.
- Many dice (ability 18d6, retainer hire) → all thrown, animation still resolves.
- Rapid double-click on a roll button → queue serializes, second roll waits for first animation.

---

### Task 1: Server dice tray

**Files:** Modify `aose/engine/dice.py`, `aose/web/spa.py`; Test `tests/test_dice_tray.py`

**Interfaces — Produces:** `dice.tray() -> ContextManager[list[dict]]`; `dice.record(sides: int, value: int) -> None`; redirect JSON `{"redirect": str, "dice": [{"sides": int, "value": int}, ...]}` (key absent when empty).

- [ ] Tests: `with tray() as t: roll("3d6+2")` → `len(t)==3`, all sides 6, `sum(values)+2 == result`; `roll("1d7")` records nothing; `roll_hp("1d8", min_die=3)` records exactly one value ≥3; outside a tray `roll` records nothing; SPA POST to `/wizard/{id}/hp/roll` returns `dice` with one d-hit-die entry; non-SPA POST still 303.
- [ ] Implement: route every die draw in `dice.py` through `_die(r, sides)`; `roll_hp` records after the reroll loop. Middleware wraps `call_next` in `tray()` (shared list survives the child task).
- [ ] Run `pytest tests/test_dice_tray.py -q` → pass. Commit.

### Task 2: Client roller + request-cycle hook

**Files:** Create `frontend/src/lib/dice.js`, `frontend/src/components/DiceToggle.svelte`; Modify `frontend/src/lib/state.svelte.js`, `frontend/src/App.svelte`, `frontend/package.json`; Add `aose/web/static/dice/sounds/**`; CSS in sheaf `chrome.css`.

**Interfaces — Produces:** `rollDice(dice: {sides,value}[]) -> Promise<void>` (always resolves); `diceMode` (`'sound'|'silent'|'off'`) store with `setDiceMode()`.

- [ ] `handle()`/`follow()`: when body has `dice` and mode ≠ off, `Promise.all([rollDice(dice), fetchTarget])` then commit.
- [ ] `dice.js`: lazy-create container + DiceBox (custom colorset, font patch via `box.DiceFactory.constructor.dice`, `document.fonts.load`), group by sides into notation `NdS@v,…` joined with `+`, timeout guard, fade/clear.
- [ ] Build: `npm --prefix frontend run build` succeeds; SSR bundle doesn't include three.
- [ ] Verify in browser: wizard ability roll shows dice, values match page, sound plays. Commit.

### Task 3: Docs

- [ ] CHANGELOG row, ARCHITECTURE section (dice tray + roller), STYLE-GUIDE note on overlay. Full test suite green. Commit.
