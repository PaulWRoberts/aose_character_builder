# The Sheaf — Stage 1: Foundations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every page of the app sits on the sheaf's desk under the brass plaque, on a parchment page, in the sheaf's fonts and colours. It uses self-hosted assets, and the overlays are reskinned as torn parchment cards with wax-seal close buttons. Page layouts are untouched.

**Architecture:**
- Three new stylesheets under `aose/web/static/sheaf/` load after the old ones on every page (SPA shell and Jinja `base.html`):
  - `tokens.css`: fonts, tokens, and aliases mapping the old zine tokens to sheaf values;
  - `chrome.css`: desk, plaque, parchment page, typography, forms, buttons, credits footer;
  - `parts.css`: parchment, banderole, gem, seal, rails, ink scroll rail, overlay skin.
- Re-pointing the old tokens (`--sheet`, `--stamp`, `--display`, `--body`…) restyles every existing page at once, with no layout edits.
- Deterministic helpers (torn-edge polygon, banner lean, scroll-rail state) live in `frontend/src/lib/sheaf.js`. They are pure functions tested with `node --test` and run from pytest.

**Tech Stack:** FastAPI + Jinja, Svelte 5 + Vite, pytest (SSR via Node), fontTools (in venv), node:test (no new dependencies).

**Spec:** `docs/superpowers/specs/2026-12-02-sheaf-ux-glowup-design.md` (§3 constraints, §4 visual system, §7 global chrome, §11 stage 1). Visual reference: `docs/redesign/glowup/c5-scrolls.html`; copy CSS values and SVG markup from it.

## Stage index (one plan per stage, each written just before it starts)

| Stage | Plan | Lands |
|---|---|---|
| **1 Foundations** | this file | global chrome + primitives + assets |
| 2 Sheaf, desktop | `…-sheaf-stage-2-desktop-sheet.md` (to write) | sheets I–IV, tabs, shuffle, fit, fixed areas, delete → roster |
| 3 Sheaf, phones | `…-stage-3-phones.md` | leaves, bottom tabs, swipe, list cap, full-screen overlays |
| 4 Companion mini sheets | `…-stage-4-companions.md` | |
| 5 Roster, wizard, settings, login, not-found | `…-stage-5-pages.md` | |
| 6 Campaign pages, read-only render, print | `…-stage-6-campaigns-print.md` | |
| 7 Retire the old design | `…-stage-7-retire.md` | delete zine CSS and old fonts, rewrite STYLE-GUIDE |

## Global Constraints

- **Tokens** (spec §4.1, exact):
  - `--ink:#1b1009`, `--ink-2:#3f2a18`, `--mute:#5e4428`, `--rule:#2a1a0e`;
  - `--paper:#ecdcb2`, `--paper-hi:#f6ebcc`, `--paper-lo:#d6bd86`;
  - `--stain:rgba(120,72,20,.16)`, `--burn:rgba(70,35,8,.55)`;
  - `--rubric:#a3160d`, `--rubric-dk:#6e0c06`.
- **Font tokens:**
  - `--unc:'Uncial Antiqua',serif`;
  - `--body:'IM Fell English',Georgia,serif`;
  - `--sc:'IM Fell English SC',Georgia,serif`;
  - `--num:'Alegreya',Georgia,serif`;
  - `--cap:'Alegreya Sans SC',sans-serif`.
- Every number uses `--num` with `font-variant-numeric: lining-nums tabular-nums` (class `.num`).
- **Text size floors:** 12px rendered for anything read during play, 10px for captions.
- **No goldenrod variant.**
- No `feTurbulence`, no `mix-blend-mode`.
- Closed overlays `pointer-events:none`; only `.on` gets `auto`.
- **Assets:**
  - No remote URL in any sheaf stylesheet or new markup; every asset is self-hosted under `aose/web/static/`.
  - Fonts are verified with fontTools.
  - Static files stay `no-cache`.
- `prefers-reduced-motion: reduce` turns off the candle flicker.
- **Phone breakpoint:** `max-width: 900px`.
- Page layouts, routes, POSTs and the overlay contract (`data-modal`/`data-pop`/`data-drawer`, `[data-close]`, scrim, Esc, `lib/overlay.svelte.js`) are unchanged.
- **Run commands:**
  - Tests: `.venv\Scripts\python.exe -m pytest tests/ -q`. Ignore the trailing pytest-current PermissionError.
  - Build: `npm --prefix frontend run build`.
- **Downloads** (Task 1) are exactly the files listed there. The owner approves them at plan review.

## Review Focus

1. **Text that lands directly on the dark desk is illegible.** Any page content outside a parchment surface must still read. Pinned by Task 4's parchment `main.page` and its browser walk-through of every page.
2. **The overlay wrapper change re-introduces the invisible-modal click trap**, or breaks the modal body's internal scroll. Pinned by Task 5's CSS invariant test and its browser check of a long modal (spell list) scrolling.
3. **Glyphs silently fall back to Georgia/serif.** At risk: `′` in "120′", `×` in "×7", `–`, `—`, `’`, `“`, `”`, `·`. Pinned by Task 1's per-face glyph test.
4. **A long sign-out email breaks the plaque on phones.** Pinned by Task 4's ≤900px menu and the 375px browser check.
5. **Printing a page from the browser prints the desk, plaque and glow.** Pinned by Task 3's `@media print` test.

---

### Task 1: Self-hosted fonts, icons, images and credits

**Files:**
- Create: `aose/web/static/fonts/`:
  - `uncial-antiqua-400.woff2`
  - `im-fell-english-400.woff2`
  - `im-fell-english-400italic.woff2`
  - `im-fell-english-sc-400.woff2`
  - `alegreya-variable.woff2`
  - `alegreya-sans-sc-500.woff2`
  - `alegreya-sans-sc-700.woff2`
  - `alegreya-sans-sc-800.woff2`
- Create: `aose/web/static/icons/`:
  - `wizard-staff.svg`
  - `lantern-flame.svg`
  - `backpack.svg`
  - `evil-book.svg`
  - `scroll-unfurled.svg`
- Create: `aose/web/static/img/`:
  - `desk-wood.jpg`
  - `sketch-placeholder.jpg`
  - `banderole.svg`
  - `rail-v.svg`
  - `rail-h.svg`
  - `ink-arrow.svg`
  - `ink-knot.svg`
- Create: `aose/web/static/CREDITS.md`
- Test: `tests/test_sheaf_assets.py`

**Interfaces:**
- Produces:
  - static URLs `/static/fonts/<file>`, `/static/icons/<name>.svg`, `/static/img/<file>`;
  - the `REQUIRED_GLYPHS` mapping in the test, which documents which face must carry which marks.

- [ ] **Step 1: Write the failing test** `tests/test_sheaf_assets.py`

```python
from pathlib import Path
from xml.etree import ElementTree
from fontTools.ttLib import TTFont

STATIC = Path(__file__).parent.parent / "aose" / "web" / "static"
FONTS = ["uncial-antiqua-400", "im-fell-english-400", "im-fell-english-400italic",
         "im-fell-english-sc-400", "alegreya-variable", "alegreya-sans-sc-500",
         "alegreya-sans-sc-700", "alegreya-sans-sc-800"]
REQUIRED_GLYPHS = {  # marks the sheet prints in each face
    "im-fell-english-400": "’“”–—·×",
    "alegreya-variable": "′×·–—",
}
ICONS = ["wizard-staff", "lantern-flame", "backpack", "evil-book", "scroll-unfurled"]
IMAGES = ["desk-wood.jpg", "sketch-placeholder.jpg", "banderole.svg", "rail-v.svg",
          "rail-h.svg", "ink-arrow.svg", "ink-knot.svg"]

def test_every_font_covers_printable_ascii():
    for name in FONTS:
        cmap = TTFont(STATIC / "fonts" / f"{name}.woff2").getBestCmap()
        missing = [chr(c) for c in range(32, 127) if c not in cmap]
        assert not missing, f"{name} lacks {missing}"

def test_faces_carry_the_marks_the_sheet_uses():
    for name, marks in REQUIRED_GLYPHS.items():
        cmap = TTFont(STATIC / "fonts" / f"{name}.woff2").getBestCmap()
        assert [m for m in marks if ord(m) not in cmap] == [], name

def test_alegreya_is_variable():
    assert "fvar" in TTFont(STATIC / "fonts" / "alegreya-variable.woff2")

def test_svgs_parse_and_images_exist():
    for name in ICONS:
        ElementTree.parse(STATIC / "icons" / f"{name}.svg")
    for name in IMAGES:
        path = STATIC / "img" / name
        assert path.stat().st_size > 0
        if name.endswith(".svg"):
            ElementTree.parse(path)

def test_credits_name_every_third_party_source():
    text = (STATIC / "CREDITS.md").read_text(encoding="utf-8")
    for needle in ["Uncial Antiqua", "IM Fell", "Alegreya", "SIL Open Font License",
                   "game-icons.net", "CC BY 3.0", "Poly Haven", "CC0",
                   "Howard Pyle", "public domain"]:
        assert needle in text
```

- [ ] **Step 2: Run it to verify it fails**

Run: `.venv\Scripts\python.exe -m pytest tests/test_sheaf_assets.py -q`
Expected: FAIL (`FileNotFoundError` on the first font).

- [ ] **Step 3: Download the third-party files**

Approved downloads only:
- **Fonts:**
  - Google Fonts CSS2 API with a modern desktop User-Agent, requesting `family=Uncial+Antiqua&family=IM+Fell+English:ital@0;1&family=IM+Fell+English+SC&family=Alegreya:wght@400..900&family=Alegreya+Sans+SC:wght@500;700;800`.
  - Save the `latin` woff2 for each face. If `latin` lacks a `REQUIRED_GLYPHS` mark, merge in `latin-ext` with `fontTools.merge`, or fetch with the `&text=` parameter.
  - Re-run the test until it passes. Never accept fallback.
- **Icons:** `https://raw.githubusercontent.com/game-icons/icons/master/<author>/<name>.svg`:
  - `lorc/wizard-staff`
  - `lorc/lantern-flame`
  - `delapouite/backpack`
  - `lorc/evil-book`
  - `lorc/scroll-unfurled`
- **Wood:** `https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/dark_wood/dark_wood_diff_1k.jpg` → `desk-wood.jpg`.
- **Sketch:** `https://commons.wikimedia.org/wiki/Special:FilePath/Arthur-Pyle_Mounted_Knight.JPG?width=800` → `sketch-placeholder.jpg`.

- [ ] **Step 4: Author the five SVGs**

Copy the markup verbatim from `docs/redesign/glowup/c5-scrolls.html`'s inline script:
- `band`;
- the rail `g` tile, in two variants: `rail-v.svg` at 24×72 and `rail-h.svg` at 72×24 rotated −90°;
- `arrow`;
- `knot`.

Make each a standalone file with real `#` colours. Keep `preserveAspectRatio='none'` on `banderole.svg`.

- [ ] **Step 5: Write `aose/web/static/CREDITS.md`**

One line per source: name, author, licence, source URL. Fonts are SIL Open Font License, game-icons.net icons are CC BY 3.0 (with each author: Lorc, Delapouite), the Poly Haven "dark_wood" texture is CC0, and the Howard Pyle illustration (1903) is public domain.

- [ ] **Step 6: Run the test to verify it passes**

Run: `.venv\Scripts\python.exe -m pytest tests/test_sheaf_assets.py -q`
Expected: 5 passed.

- [ ] **Step 7: Commit**

```bash
git add aose/web/static/fonts aose/web/static/icons aose/web/static/img aose/web/static/CREDITS.md tests/test_sheaf_assets.py
git commit -m "feat(sheaf): self-host fonts, icons, textures and credits"
```

---

### Task 2: Deterministic sheaf helpers

**Files:**
- Create: `frontend/src/lib/sheaf.js`
- Create: `frontend/tests/sheaf.test.js`
- Create: `tests/test_frontend_unit.py`

**Interfaces:**
- Produces, all pure and SSR-safe:
  - `seedFrom(key: string) -> number`: unsigned 32-bit FNV-1a hash of `key`.
  - `tornPolygon(seed: number, opts?: {points?: number = 90, depth?: number = 7}) -> string`. Returns a CSS `polygon(...)` with `4 × (points + 1)` vertices walking top → right → bottom → left. Each vertex sits inset `depth × r + 1` px from its edge, where `r` comes from mulberry32(seed). With probability 0.05 the depth is ×2.6 (the C5 `tear()` algorithm, made pure).
  - `lean(key: string) -> number`: degrees in `[-0.4, 0.4]`, rounded to 2 decimals, derived from `seedFrom(key)`.
  - `railState(scrollTop: number, scrollHeight: number, clientHeight: number) -> {on: boolean, ratio: number, above: boolean, below: boolean}`:
    - `on` when `scrollHeight - clientHeight > 2`;
    - `ratio` is `scrollTop / (scrollHeight - clientHeight)` clamped to `[0, 1]`, or 0 when off;
    - `above` when on and `scrollTop > 2`;
    - `below` when on and `scrollTop < max - 2`.

- [ ] **Step 1: Write the failing tests** `frontend/tests/sheaf.test.js`

```js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { seedFrom, tornPolygon, lean, railState } from '../src/lib/sheaf.js';

test('seedFrom is stable and distinguishes keys', () => {
  assert.equal(seedFrom('s1'), seedFrom('s1'));
  assert.notEqual(seedFrom('s1'), seedFrom('s2'));
});
test('tornPolygon is deterministic with 4*(n+1) vertices inside the tear depth', () => {
  const a = tornPolygon(42), b = tornPolygon(42);
  assert.equal(a, b);
  assert.notEqual(a, tornPolygon(43));
  assert.ok(a.startsWith('polygon(') && a.endsWith(')'));
  assert.equal(a.slice(8, -1).split(',').length, 4 * 91);
  const px = [...a.matchAll(/(\d+(?:\.\d+)?)px/g)].map((m) => +m[1]);
  assert.ok(px.every((d) => d >= 1 && d <= 7 * 2.6 + 1));
});
test('lean stays within ±0.4deg and is stable', () => {
  for (const k of ['Equipment', 'Treasure', 'Company', 'Spells']) {
    const v = lean(k);
    assert.ok(v >= -0.4 && v <= 0.4);
    assert.equal(v, lean(k));
  }
});
test('railState reports overflow and edges', () => {
  assert.deepEqual(railState(0, 300, 300), { on: false, ratio: 0, above: false, below: false });
  assert.deepEqual(railState(0, 600, 300), { on: true, ratio: 0, above: false, below: true });
  assert.deepEqual(railState(150, 600, 300), { on: true, ratio: 0.5, above: true, below: true });
  assert.deepEqual(railState(300, 600, 300), { on: true, ratio: 1, above: true, below: false });
});
```

`tests/test_frontend_unit.py` runs `node --test frontend/tests` (via `shutil.which("node")`, cwd = project root). It asserts return code 0 and shows stdout on failure.

- [ ] **Step 2: Run to verify failure**

Run: `.venv\Scripts\python.exe -m pytest tests/test_frontend_unit.py -q`
Expected: FAIL (module `../src/lib/sheaf.js` not found).

- [ ] **Step 3: Implement the four functions in `frontend/src/lib/sheaf.js`**

Use exactly the signatures above. `tornPolygon` must match C5's `tear()` output for the same RNG stream, so torn edges look identical.

- [ ] **Step 4: Run to verify it passes**

Run: `.venv\Scripts\python.exe -m pytest tests/test_frontend_unit.py -q`
Expected: 1 passed (node reports 4 tests ok).

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/sheaf.js frontend/tests/sheaf.test.js tests/test_frontend_unit.py
git commit -m "feat(sheaf): deterministic tear, lean and scroll-rail helpers"
```

---

### Task 3: Sheaf stylesheets, loaded on every page

**Files:**
- Create: `aose/web/static/sheaf/tokens.css`
- Create: `aose/web/static/sheaf/chrome.css`
- Create: `aose/web/static/sheaf/parts.css`
- Modify: `aose/web/spa.py:33` (`_STYLESHEETS`)
- Modify: `aose/web/templates/base.html:7`
- Test: `tests/test_sheaf_chrome.py`

**Interfaces:**
- Produces:
  - the CSS custom properties in Global Constraints;
  - **classes for later stages:**
    - `.parch` (parchment texture and burn);
    - `.lay` (drop-shadow wrapper);
    - `.ribbon` (banderole via `border-image: url(/static/img/banderole.svg) 0 64 fill / 0 46px stretch`);
    - `.gem` (gem inside a button);
    - `.gbtn` (gem button: Uncial label plus `.gem`);
    - `.seal` (wax seal);
    - `.rail.l/.t/.b` (vine rails via `rail-v.svg`/`rail-h.svg`);
    - `.qbar`, `.qa.up/.dn`, `.qt`, `.qk` (ink scroll rail via `ink-arrow.svg`/`ink-knot.svg`, C5 dimensions);
    - `.sa`, `.scroller` (fixed area + fades);
    - `.num`, `.cap`, `.f .k/.v` (ink fields);
    - `.gi` (icon mask: `mask: var(--i) center/contain no-repeat; mask-mode: luminance; background: currentColor`).
  - **Stylesheet order** (`_STYLESHEETS`): `/static/sheet.css`, `/static/wizard_cards.css`, `/static/campaigns.css`, `/static/sheaf/tokens.css`, `/static/sheaf/chrome.css`, `/static/sheaf/parts.css`.

- [ ] **Step 1: Write the failing tests** `tests/test_sheaf_chrome.py`

They use a `client` fixture shaped like `tests/test_pdf.py:26` (local mode, one seeded character).

```python
SHEAF = ["/static/sheaf/tokens.css", "/static/sheaf/chrome.css", "/static/sheaf/parts.css"]
CSS_DIR = Path(__file__).parent.parent / "aose" / "web" / "static" / "sheaf"

def _css():
    return "".join((CSS_DIR / f).read_text(encoding="utf-8") for f in ("tokens.css", "chrome.css", "parts.css"))

def test_sheaf_stylesheets_load_last_on_spa_pages(client):
    html = client.get("/").text
    positions = [html.index(href) for href in ["/static/sheet.css", *SHEAF]]
    assert positions == sorted(positions)

def test_sheaf_stylesheets_load_on_jinja_pages(tmp_path):
    # login page via the auth-flow app factory (tests/test_auth_flow.py:_make)
    html = _auth_client(tmp_path).get("/login").text
    assert all(href in html for href in SHEAF)

def test_tokens_match_the_spec():
    css = _css()
    for decl in ["--ink:#1b1009", "--paper:#ecdcb2", "--rubric:#a3160d", "--rubric-dk:#6e0c06",
                 "--mute:#5e4428", "--unc:'Uncial Antiqua'", "--num:'Alegreya'"]:
        assert decl in css.replace(" ", "")

def test_old_tokens_alias_to_sheaf_values():
    css = _css().replace(" ", "")
    for decl in ["--stamp:var(--rubric)", "--stamp-dk:var(--rubric-dk)", "--display:var(--cap)",
                 "--sheet:var(--paper-hi)", "--gray:var(--mute)"]:
        assert decl in css

def test_no_remote_urls_or_forbidden_effects():
    css = _css()
    assert "http://" not in css and "https://" not in css
    assert "feTurbulence" not in css and "mix-blend-mode" not in css

def test_closed_overlays_do_not_capture_clicks():
    css = _css().replace(" ", "")
    assert re.search(r"\.overlay\{[^}]*pointer-events:none", css)
    assert re.search(r"\.overlay\.on\{[^}]*pointer-events:auto", css)

def test_print_hides_desk_chrome_and_reduced_motion_stops_flicker():
    css = _css().replace(" ", "")
    assert re.search(r"@mediaprint\{[^@]*\.plaque[^}]*display:none", css)
    assert re.search(r"@media\(prefers-reduced-motion:reduce\)\{[^@]*\.glow\{animation:none", css)
```

`_auth_client(tmp_path)` copies `_make` from `tests/test_auth_flow.py:14-35` and returns its client.

- [ ] **Step 2: Run to verify failure**

Run: `.venv\Scripts\python.exe -m pytest tests/test_sheaf_chrome.py -q`
Expected: FAIL on missing stylesheet links / files.

- [ ] **Step 3: Write `tokens.css`**

- `@font-face` for each Task 1 font. Alegreya is one variable face `font-weight: 400 900`; the others are per file. All `font-display: swap`.
- `:root` with the Global Constraints tokens.
- **The alias block**, re-pointing the old zine tokens used by `sheet.css`/`campaigns.css`/`wizard_cards.css`:

  | Old token | New value |
  |---|---|
  | `--sheet` | `var(--paper-hi)` |
  | `--box` | `#f8efd4` |
  | `--box-sunk` | `#e3d0a0` |
  | `--gray` | `var(--mute)` |
  | `--faint` | `#8a7354` |
  | `--hair` | `#b89d6c` |
  | `--stamp` | `var(--rubric)` |
  | `--stamp-dk` | `var(--rubric-dk)` |
  | `--display` | `var(--cap)` |

  `--ink`, `--ink-2`, `--paper` and `--body` are redefined by name.

- [ ] **Step 4: Write `chrome.css` and `parts.css`**

- **`chrome.css`:**
  - body desk: C5 `body` gradients, but `url(/static/img/desk-wood.jpg) 0 0/820px repeat`, `background-attachment: fixed`;
  - `.glow` with the flicker keyframes and the reduced-motion rule;
  - `.plaque` / `.brass` / `.plaque nav`;
  - `main.page` (Task 4 fills it);
  - base typography: `body{font-family:var(--body);font-size:16.5px;line-height:1.35;color:var(--ink)}`, `h1–h3` in `--unc`;
  - forms: inputs and selects as ink underlines on parchment, with `outline: 2px solid rgba(163,22,13,.35)` on focus;
  - `.btn` restyle (C5 overlay `.btn`) and `.gbtn`;
  - `.credits`;
  - `@media print` hiding `.plaque`, `.glow` and `.credits` and dropping the desk background.
- **`parts.css`:** the primitives listed in Interfaces, with values copied from C5.

- [ ] **Step 5: Wire the stylesheets**

- Append the three hrefs to `_STYLESHEETS` in `aose/web/spa.py`.
- Add the same three `<link>`s after `sheet.css` in `base.html`.

- [ ] **Step 6: Run the new tests, then the full suite**

Run: `.venv\Scripts\python.exe -m pytest tests/test_sheaf_chrome.py -q` → all pass.
Then: `.venv\Scripts\python.exe -m pytest tests/ -q` → no new failures.

- [ ] **Step 7: Commit**

```bash
git add aose/web/static/sheaf aose/web/spa.py aose/web/templates/base.html tests/test_sheaf_chrome.py
git commit -m "feat(sheaf): tokens, chrome and primitives on every page"
```

---

### Task 4: Desk, plaque, parchment page and credits in the app shell

**Files:**
- Modify: `frontend/src/App.svelte:21-33` (the topbar becomes the plaque; add `.glow`, the parchment `main.page`, and the credits footer)
- Modify: `aose/web/templates/base.html` (same structure for Jinja pages)
- Modify: `aose/web/static/sheaf/chrome.css`
- Test: `tests/test_sheaf_chrome.py` (add tests)

**Interfaces:**
- **Markup contract** (both shells):

  ```html
  <div class="glow" aria-hidden="true"></div>
  <header class="plaque">
    <a class="brass" href="/">Character Management</a>
    <nav>…links…</nav>
  </header>
  <main class="page parch">…</main>
  <footer class="credits">…</footer>
  ```

  - **Nav** keeps today's links: Campaigns (when `uid`), Settings, and Sign out (email).
  - **At ≤900px** the nav collapses into `<details class="menu"><summary aria-label="Menu">☰</summary>…links…</details>`, with the current page's link shown beside it. Render both, and hide one per breakpoint in CSS.
  - **Credits text:** "Fonts: Uncial Antiqua, IM Fell English, Alegreya (SIL OFL) · Icons: game-icons.net by Lorc & Delapouite (CC BY 3.0) · Desk: Poly Haven (CC0) · Illustration: Howard Pyle, 1903 (public domain)".
- Stage 2 relies on `main.page` accepting an extra class. App.svelte computes `class={['page', app.page === 'sheet' ? 'bare' : 'parch']}`. In this stage every page is `parch`, so the ternary is added in Stage 2, not now.

- [ ] **Step 1: Write the failing tests** (append to `tests/test_sheaf_chrome.py`)

```python
def test_spa_shell_has_plaque_parchment_page_and_credits(client):
    html = client.get("/").text
    assert 'class="plaque"' in html and 'class="brass" href="/"' in html
    assert re.search(r'<main class="page parch"', html)
    assert "game-icons.net" in html and "CC BY 3.0" in html and "Howard Pyle" in html
    assert 'class="topbar"' not in html

def test_phone_menu_is_present(client):
    assert '<details class="menu">' in client.get("/settings").text

def test_jinja_shell_matches(tmp_path):
    html = _auth_client(tmp_path).get("/login").text
    assert 'class="plaque"' in html and 'class="page parch"' in html and "CC BY 3.0" in html
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv\Scripts\python.exe -m pytest tests/test_sheaf_chrome.py -q` → the three new tests fail.

- [ ] **Step 3: Implement the markup in `App.svelte` and `base.html`, plus the CSS in `chrome.css`**

- **`main.page.parch`:** `max-width: 1180px; margin: 6px auto 0; padding: 40px 54px 34px 66px` (24px on all sides at ≤900px), `.parch` texture.
- **Torn edge:** via `style="clip-path:{tornPolygon(seedFrom(app.page))}"` in App.svelte (import from `lib/sheaf.js`), wrapped in a `.lay` div for the shadow. `base.html` uses a static class with no tear.

- [ ] **Step 4: Rebuild and run the tests**

Run: `npm --prefix frontend run build`, then `.venv\Scripts\python.exe -m pytest tests/ -q` → green.

- [ ] **Step 5: Browser walk-through** (the `aose-app` launch config, port 8138) at 1440×900 and 375×812

Pages: `/` (roster), a character sheet, `/wizard/new` through two steps, `/settings`. In auth mode: `/campaigns` and `/login`.

Expected on each:
- all text legible: no text directly on the wood;
- plaque on one line at 1440, ☰ at 375;
- the email doesn't overflow;
- no console errors.

Screenshot the sheet and the wizard for the record.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/App.svelte aose/web/templates/base.html aose/web/static/sheaf/chrome.css tests/test_sheaf_chrome.py
git commit -m "feat(sheaf): desk, brass plaque, parchment page and credits on every page"
```

---

### Task 5: Overlay skin — torn parchment cards and wax-seal close

**Files:**
- Modify: `frontend/src/components/Overlay.svelte`
- Modify: `aose/web/static/sheaf/parts.css` (overlay section)
- Modify: `frontend/src/app.css` (toasts/progress use the sheaf tokens: `--rubric`, `--paper-hi`, `--ink`, `--body`)
- Test: `tests/test_sheaf_chrome.py` (add test)

**Interfaces:**
- **Consumes:** `tornPolygon`, `seedFrom` (Task 2).
- **Produces (markup, for all later stages):** `Overlay.svelte` renders
  `<{tag} class="overlay {kind} lay …" id role=dialog aria-label><div class="ov-card parch" style="clip-path:{tornPolygon(seedFrom(id))}">{children}</div></{tag}>`.
  The outer element keeps every existing class, id and attribute, so `lib/overlay.svelte.js` (`document.getElementById(id)`, `kindOf`) is unaffected.
- **CSS contract:**
  - `.ov-card` is `display:flex; flex-direction:column; max-height:inherit`, so existing `.ov-head`/`.ov-body` scrolling still works;
  - `.overlay [data-close].x` is a 30px wax seal (C5 `.ov .hd .x`);
  - drawers are a wide modal centred at `min(860px, 94vw)`, not a side drawer;
  - at ≤900px, modals and drawers are `inset: 0` full-screen with the tear off, and popovers anchor to the bottom (`left: 8px; right: 8px; bottom: 8px; top: auto`);
  - pointer-events per Global Constraints.

- [ ] **Step 1: Write the failing test**

```python
def test_overlays_render_as_torn_parchment_cards(client):
    html = client.get("/character/thorin").text   # fixture character
    card = re.search(r'id="modal-rest"[^>]*>\s*<div class="ov-card parch" style="clip-path:polygon\(', html)
    assert card, "modal-rest should wrap its content in a torn .ov-card"
```

- [ ] **Step 2: Run to verify failure** → FAIL (no `.ov-card`).

- [ ] **Step 3: Implement `Overlay.svelte` and the CSS**

Use the markup and CSS contracts above.

- [ ] **Step 4: Rebuild, run the full suite** → green.

- [ ] **Step 5: Browser check at 1440×900 and 375×812, on a sheet with spells**

Open and close each of: HP popover, Rest modal, a spell modal (its body must scroll), the Manage equipment drawer (now a wide card), and the coin popover.

Expected:
- the wax seal, the scrim and Esc each close;
- **after closing, every sheet control is clickable** (the click-trap check);
- at 375 the modals are full-screen and the popover sits at the bottom.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/Overlay.svelte aose/web/static/sheaf/parts.css frontend/src/app.css tests/test_sheaf_chrome.py
git commit -m "feat(sheaf): overlays become torn parchment cards with wax-seal close"
```

---

### Task 6: Land Stage 1 — docs

**Files:**
- Modify: `docs/CHANGELOG.md` (top row)
- Modify: `docs/ARCHITECTURE.md` (the "Sheet & UI → Front end" section, edited in place)
- Modify: `docs/STYLE-GUIDE.md` (banner at the top)

- [ ] **Step 1: Add the CHANGELOG row**

`2026-12-02 | Sheaf stage 1: foundations (desk, plaque, parchment, fonts, overlay skin) | sheaf-ux-glowup | specs/2026-12-02-sheaf-ux-glowup-design, plans/2026-12-02-sheaf-stage-1-foundations`.

- [ ] **Step 2: Update ARCHITECTURE in place**

Edit the stylesheet-order and Overlay.svelte description to say:
- the three sheaf files load last;
- old tokens are aliased;
- `.ov-card` wraps overlay content;
- helpers live in `lib/sheaf.js`.

- [ ] **Step 3: Add the STYLE-GUIDE banner**

"Transition in progress: the Sheaf design (spec 2026-12-02) replaces this guide; new UI uses `aose/web/static/sheaf/*` and the reference `docs/redesign/glowup/c5-scrolls.html`. Invariants in §6 still bind."

- [ ] **Step 4: Run the full suite and the build**

Run: `npm --prefix frontend run build` and `.venv\Scripts\python.exe -m pytest tests/ -q` → green.

- [ ] **Step 5: Commit**

```bash
git add docs/CHANGELOG.md docs/ARCHITECTURE.md docs/STYLE-GUIDE.md
git commit -m "docs: record sheaf stage 1"
```
