# Character Sharing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a character's owner mint an unlisted read-only link that anyone can open without signing in, while keeping "only the owner can change a character" true by construction.

**Architecture:** A single JSON registry at `$AOSE_STATE_DIR/shares.json` maps an opaque token to `{uid, character_id}`. One new public GET route resolves a token and renders `sheet_print.html` — a template with no `<form>` and no `href`, so read-only is structural rather than a matter of hidden buttons. Two new owner-scoped POST routes mint and revoke. No mutating route anywhere gains an owner parameter.

**Tech Stack:** Python 3, FastAPI, Jinja2, pytest, `secrets.token_urlsafe`.

**Spec:** [`docs/superpowers/specs/2026-08-03-character-sharing-design.md`](../specs/2026-08-03-character-sharing-design.md)

---

## File Structure

**Created:**

| Path | Responsibility |
|---|---|
| `aose/characters/shares.py` | The share registry. Pure functions over one JSON file. No FastAPI import. |
| `aose/web/print_render.py` | Single render path for `sheet_print.html` + its CSS. Used by print, PDF, and share routes. |
| `aose/web/share_routes.py` | The three share routes. Only router that reads outside the caller's workspace. |
| `tests/test_shares.py` | Registry unit tests. |
| `tests/test_share_routes.py` | Route + end-to-end sharing tests, including the structural read-only assertion. |
| `tests/test_storage_paths.py` | Path-safety tests for `safe_character_id`. |

**Modified:**

| Path | Change |
|---|---|
| `aose/characters/storage.py` | Add `safe_character_id`; route every path build through it. |
| `aose/web/auth/workspace.py` | Add `current_uid(request)`. |
| `aose/web/auth/middleware.py` | Add `/share` to `_PUBLIC_PREFIXES`. |
| `aose/web/app.py` | Add `shares_path` param + `app.state.shares_path`; register `share_router` when auth is on. |
| `aose/web/routes.py` | Catch `ValueError` alongside `FileNotFoundError`; use `print_render`; revoke on delete; pass share context to sheet and index. |
| `aose/web/templates/sheet_print.html` | Optional read-only banner. |
| `aose/web/templates/sheet.html` | Share control in `.sheet-actions`. |
| `aose/web/templates/index.html` | Shared badge. |
| `aose/web/static/sheet.css` | Styles for the share control and badge. |
| `tests/test_auth_flow.py` | `_make` passes `shares_path` (keeps tests off the repo root). |
| `docs/CHANGELOG.md`, `docs/ARCHITECTURE.md` | Landing docs. |

---

## Task 1: Path-safe character ids

`character_id` is currently interpolated straight into a filesystem path with no validation. Task 4 makes a value read from a JSON file feed that same path, so this guard comes first.

**Files:**
- Modify: `aose/characters/storage.py`
- Modify: `aose/web/routes.py:174-293`
- Test: `tests/test_storage_paths.py` (create)

- [ ] **Step 1: Write the failing tests**

Create `tests/test_storage_paths.py`:

```python
import pytest

from aose.characters.storage import (
    delete_character,
    load_character,
    safe_character_id,
)


@pytest.mark.parametrize("cid", ["fighter", "grim-the-bold", "a_b-2", "X" * 128])
def test_safe_character_id_accepts_slugs(cid):
    assert safe_character_id(cid) == cid


@pytest.mark.parametrize(
    "cid",
    ["../secrets", "..", "a/b", "a\\b", "", "with space", "X" * 129, "dot.dot"],
)
def test_safe_character_id_rejects_path_tricks(cid):
    with pytest.raises(ValueError):
        safe_character_id(cid)


def test_load_character_rejects_traversal(tmp_path):
    with pytest.raises(ValueError):
        load_character("../../etc/passwd", tmp_path)


def test_delete_character_rejects_traversal(tmp_path):
    victim = tmp_path / "victim.json"
    victim.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        delete_character("../victim", tmp_path / "sub")
    assert victim.exists()
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
.venv/Scripts/python.exe -m pytest tests/test_storage_paths.py -q
```

Expected: FAIL — `ImportError: cannot import name 'safe_character_id'`.

- [ ] **Step 3: Add the guard and route every path build through it**

In `aose/characters/storage.py`, add after the `slugify` function:

```python
_CHARACTER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def safe_character_id(character_id: str) -> str:
    """Return ``character_id`` if it is a path-safe token, else raise ``ValueError``.

    Ids are normally slugs from :func:`slugify`, but they also arrive from URL
    path params and from the share registry — both untrusted. Validating here,
    at the one place paths are built, means no call site can forget.

    Lives here rather than beside ``safe_uid`` in ``aose/web/auth/identity.py``
    because ``aose/characters/`` must not import from ``aose/web/``, and
    character ids exist with auth off too.
    """
    if not _CHARACTER_ID_RE.match(character_id or ""):
        raise ValueError(f"unsafe character id: {character_id!r}")
    return character_id


def _character_path(character_id: str, characters_dir: Path) -> Path:
    return characters_dir / f"{safe_character_id(character_id)}.json"
```

Then replace the bodies of the four path-building functions so they all go through `_character_path`:

```python
def unique_character_id(base: str, characters_dir: Path = DEFAULT_CHARACTERS_DIR) -> str:
    if not _character_path(base, characters_dir).exists():
        return base
    i = 2
    while _character_path(f"{base}-{i}", characters_dir).exists():
        i += 1
    return f"{base}-{i}"


def load_character(
    character_id: str, characters_dir: Path = DEFAULT_CHARACTERS_DIR,
) -> CharacterSpec:
    path = _character_path(character_id, characters_dir)
    if not path.exists():
        raise FileNotFoundError(f"No character at {path}")
    with path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    return CharacterSpec.model_validate(raw)


def save_character(
    character_id: str,
    spec: CharacterSpec,
    characters_dir: Path = DEFAULT_CHARACTERS_DIR,
) -> Path:
    path = _character_path(character_id, characters_dir)
    characters_dir.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(spec.model_dump(mode="json"), f, indent=2)
    return path


def delete_character(
    character_id: str, characters_dir: Path = DEFAULT_CHARACTERS_DIR
) -> None:
    path = _character_path(character_id, characters_dir)
    if path.exists():
        path.unlink()
```

Note `_character_path` is computed **before** `characters_dir.mkdir` in `save_character`, so an unsafe id raises without creating a directory.

- [ ] **Step 4: Run tests to verify they pass**

```bash
.venv/Scripts/python.exe -m pytest tests/test_storage_paths.py -q
```

Expected: PASS (8 tests).

- [ ] **Step 5: Turn the new `ValueError` into a 404 at the routes**

Without this, a URL like `/character/..%2Ffoo` becomes a 500. Five places in `aose/web/routes.py` load by id — change each `except FileNotFoundError:` to `except (FileNotFoundError, ValueError):`.

`character_sheet` (~line 176):

```python
    try:
        spec = load_character(character_id, request.state.characters_dir)
    except (FileNotFoundError, ValueError):
        raise HTTPException(status_code=404, detail=f"Character '{character_id}' not found")
```

Apply the identical change in `character_print` (~line 235), `character_pdf` (~line 258), and `_load_spec_or_404` (~line 290).

In `_character_summaries` (~line 141) the loop already has a bare `except Exception: continue`, so no change is needed there.

Finally, `character_delete` (~line 220) calls `delete_character` with no guard. Wrap it:

```python
@router.post("/character/{character_id}/delete")
async def character_delete(request: Request, character_id: str):
    try:
        delete_character(character_id, request.state.characters_dir)
    except ValueError:
        raise HTTPException(status_code=404, detail=f"Character '{character_id}' not found")
    return RedirectResponse("/", status_code=303)
```

- [ ] **Step 6: Run the full suite**

```bash
.venv/Scripts/python.exe -m pytest tests/ -q
```

Expected: all pass. (A trailing `PermissionError` on `pytest-current` is a known Windows tempdir quirk — ignore it.)

- [ ] **Step 7: Commit**

```bash
git add aose/characters/storage.py aose/web/routes.py tests/test_storage_paths.py
git commit -m "fix(storage): validate character ids before building paths"
```

---

## Task 2: The share registry

**Files:**
- Create: `aose/characters/shares.py`
- Test: `tests/test_shares.py` (create)

- [ ] **Step 1: Write the failing tests**

Create `tests/test_shares.py`:

```python
import json

from aose.characters import shares


def test_mint_returns_a_token_and_resolves_back(tmp_path):
    reg = tmp_path / "shares.json"
    token = shares.mint(reg, "uid-alice", "grim")
    assert token
    target = shares.resolve(reg, token)
    assert target == shares.ShareTarget(uid="uid-alice", character_id="grim")


def test_mint_is_idempotent(tmp_path):
    """Re-clicking Share must not invalidate a URL already sent to someone."""
    reg = tmp_path / "shares.json"
    first = shares.mint(reg, "uid-alice", "grim")
    second = shares.mint(reg, "uid-alice", "grim")
    assert first == second
    assert len(json.loads(reg.read_text(encoding="utf-8"))["shares"]) == 1


def test_mint_gives_different_characters_different_tokens(tmp_path):
    reg = tmp_path / "shares.json"
    assert shares.mint(reg, "uid-alice", "grim") != shares.mint(reg, "uid-alice", "vera")


def test_same_character_id_for_two_users_is_two_shares(tmp_path):
    reg = tmp_path / "shares.json"
    a = shares.mint(reg, "uid-alice", "grim")
    b = shares.mint(reg, "uid-bob", "grim")
    assert a != b
    assert shares.resolve(reg, a).uid == "uid-alice"
    assert shares.resolve(reg, b).uid == "uid-bob"


def test_revoke_kills_the_token(tmp_path):
    reg = tmp_path / "shares.json"
    token = shares.mint(reg, "uid-alice", "grim")
    shares.revoke(reg, "uid-alice", "grim")
    assert shares.resolve(reg, token) is None


def test_revoking_again_is_a_no_op(tmp_path):
    reg = tmp_path / "shares.json"
    shares.mint(reg, "uid-alice", "grim")
    shares.revoke(reg, "uid-alice", "grim")
    shares.revoke(reg, "uid-alice", "grim")
    assert shares.token_for(reg, "uid-alice", "grim") is None


def test_re_enabling_mints_a_fresh_token(tmp_path):
    reg = tmp_path / "shares.json"
    old = shares.mint(reg, "uid-alice", "grim")
    shares.revoke(reg, "uid-alice", "grim")
    new = shares.mint(reg, "uid-alice", "grim")
    assert new != old
    assert shares.resolve(reg, old) is None


def test_revoke_leaves_other_shares_alone(tmp_path):
    reg = tmp_path / "shares.json"
    keep = shares.mint(reg, "uid-bob", "vera")
    shares.mint(reg, "uid-alice", "grim")
    shares.revoke(reg, "uid-alice", "grim")
    assert shares.resolve(reg, keep) is not None


def test_drop_token_removes_one_entry(tmp_path):
    reg = tmp_path / "shares.json"
    token = shares.mint(reg, "uid-alice", "grim")
    keep = shares.mint(reg, "uid-bob", "vera")
    shares.drop_token(reg, token)
    assert shares.resolve(reg, token) is None
    assert shares.resolve(reg, keep) is not None


def test_token_for_finds_and_misses(tmp_path):
    reg = tmp_path / "shares.json"
    token = shares.mint(reg, "uid-alice", "grim")
    assert shares.token_for(reg, "uid-alice", "grim") == token
    assert shares.token_for(reg, "uid-alice", "vera") is None
    assert shares.token_for(reg, "uid-bob", "grim") is None


def test_shared_character_ids_is_scoped_to_one_user(tmp_path):
    reg = tmp_path / "shares.json"
    shares.mint(reg, "uid-alice", "grim")
    shares.mint(reg, "uid-alice", "vera")
    shares.mint(reg, "uid-bob", "zed")
    assert shares.shared_character_ids(reg, "uid-alice") == frozenset({"grim", "vera"})
    assert shares.shared_character_ids(reg, "uid-nobody") == frozenset()


def test_missing_registry_reads_as_empty(tmp_path):
    reg = tmp_path / "nope.json"
    assert shares.resolve(reg, "anything") is None
    assert shares.shared_character_ids(reg, "uid-alice") == frozenset()


def test_corrupt_registry_reads_as_empty_and_does_not_raise(tmp_path):
    """A broken registry must never take down an owner's own sheet."""
    reg = tmp_path / "shares.json"
    reg.write_text("{not json at all", encoding="utf-8")
    assert shares.resolve(reg, "anything") is None
    assert shares.token_for(reg, "uid-alice", "grim") is None


def test_registry_with_wrong_shape_reads_as_empty(tmp_path):
    reg = tmp_path / "shares.json"
    reg.write_text(json.dumps({"shares": ["not", "a", "dict"]}), encoding="utf-8")
    assert shares.resolve(reg, "anything") is None


def test_malformed_entry_resolves_to_none(tmp_path):
    reg = tmp_path / "shares.json"
    reg.write_text(json.dumps({"shares": {"tok": {"uid": "uid-alice"}}}), encoding="utf-8")
    assert shares.resolve(reg, "tok") is None


def test_write_leaves_no_temp_file_behind(tmp_path):
    reg = tmp_path / "shares.json"
    shares.mint(reg, "uid-alice", "grim")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["shares.json"]


def test_tokens_are_long_and_url_safe(tmp_path):
    reg = tmp_path / "shares.json"
    token = shares.mint(reg, "uid-alice", "grim")
    assert len(token) >= 40
    assert "/" not in token and "+" not in token and "=" not in token
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
.venv/Scripts/python.exe -m pytest tests/test_shares.py -q
```

Expected: FAIL — `ModuleNotFoundError: No module named 'aose.characters.shares'`.

- [ ] **Step 3: Write the registry**

Create `aose/characters/shares.py`:

```python
"""Read-only share links: token -> (owner uid, character id).

One registry file for the whole deployment, so resolving a link is a single
lookup rather than a scan of every user's workspace.

Share state deliberately lives outside :class:`CharacterSpec`: a character's
exported JSON must never carry a live share token, or mailing someone your
character file would hand them a working link.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

# 32 bytes -> 256 bits of entropy, ~43 URL-safe characters.
_TOKEN_BYTES = 32


@dataclass(frozen=True)
class ShareTarget:
    """Where a share token points. Both fields are untrusted until validated."""

    uid: str
    character_id: str


def _read(registry_path: Path) -> dict[str, dict[str, str]]:
    """Return the token map, or an empty one if unreadable.

    Degrades to "nothing is shared" rather than raising: a corrupt registry
    must not take down an owner's own sheet.
    """
    if not registry_path.exists():
        return {}
    try:
        raw = json.loads(registry_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        log.warning("share registry at %s is unreadable; treating as empty", registry_path)
        return {}
    shares = raw.get("shares") if isinstance(raw, dict) else None
    return shares if isinstance(shares, dict) else {}


def _write(registry_path: Path, shares: dict[str, dict[str, str]]) -> None:
    """Write atomically. This is the one file every user's shares live in, so a
    crash mid-write must not lose or truncate everyone else's."""
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = registry_path.with_name(registry_path.name + ".tmp")
    tmp.write_text(json.dumps({"shares": shares}, indent=2), encoding="utf-8")
    os.replace(tmp, registry_path)


def _matches(entry: dict[str, str], uid: str, character_id: str) -> bool:
    return entry.get("uid") == uid and entry.get("character_id") == character_id


def token_for(registry_path: Path, uid: str, character_id: str) -> str | None:
    """The character's live token, or ``None`` if it is not shared."""
    for token, entry in _read(registry_path).items():
        if _matches(entry, uid, character_id):
            return token
    return None


def mint(registry_path: Path, uid: str, character_id: str) -> str:
    """Return the character's token, creating one if it has none.

    Idempotent, so re-clicking Share never invalidates a URL already sent.
    """
    shares = _read(registry_path)
    for token, entry in shares.items():
        if _matches(entry, uid, character_id):
            return token
    token = secrets.token_urlsafe(_TOKEN_BYTES)
    shares[token] = {"uid": uid, "character_id": character_id}
    _write(registry_path, shares)
    return token


def revoke(registry_path: Path, uid: str, character_id: str) -> None:
    """Drop the character's share, if any. Safe to call on an unshared character."""
    shares = _read(registry_path)
    remaining = {t: e for t, e in shares.items() if not _matches(e, uid, character_id)}
    if len(remaining) != len(shares):
        _write(registry_path, remaining)


def drop_token(registry_path: Path, token: str) -> None:
    """Remove one token by value — used to self-heal an entry whose target is gone."""
    shares = _read(registry_path)
    if shares.pop(token, None) is not None:
        _write(registry_path, shares)


def resolve(registry_path: Path, token: str) -> ShareTarget | None:
    """Look a token up. ``None`` covers unknown, revoked, and malformed alike —
    callers must not distinguish them to a viewer."""
    entry = _read(registry_path).get(token)
    if not isinstance(entry, dict):
        return None
    uid, character_id = entry.get("uid"), entry.get("character_id")
    if not uid or not character_id:
        return None
    return ShareTarget(uid=uid, character_id=character_id)


def shared_character_ids(registry_path: Path, uid: str) -> frozenset[str]:
    """Every character id this user currently has a live link for.

    One file read for a whole index page, rather than one per character.
    """
    return frozenset(
        entry["character_id"]
        for entry in _read(registry_path).values()
        if isinstance(entry, dict) and entry.get("uid") == uid and entry.get("character_id")
    )
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
.venv/Scripts/python.exe -m pytest tests/test_shares.py -q
```

Expected: PASS (17 tests).

- [ ] **Step 5: Commit**

```bash
git add aose/characters/shares.py tests/test_shares.py
git commit -m "feat(shares): share link registry with atomic writes"
```

---

## Task 3: Wire the registry path and `current_uid`

Plumbing only, no behaviour change. Doing it separately keeps Task 4's diff to the actual feature.

**Files:**
- Modify: `aose/web/auth/workspace.py`
- Modify: `aose/web/app.py:55-92`
- Modify: `tests/test_auth_flow.py:14-30`
- Test: `tests/test_share_routes.py` (create)

- [ ] **Step 1: Write the failing test**

Create `tests/test_share_routes.py`:

```python
from pathlib import Path

from fastapi.testclient import TestClient

from aose.web.app import create_app
from aose.web.auth.config import AuthConfig
from aose.web.auth.verify import FakeVerifier, VerifiedUser

PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def test_shares_path_defaults_under_the_state_root(tmp_path, monkeypatch):
    """The registry must ride AOSE_STATE_DIR like every other mutable path."""
    monkeypatch.setenv("AOSE_STATE_DIR", str(tmp_path))
    app = create_app(data_dir=DATA_DIR, auth_config=None, seed_from_examples=False)
    assert app.state.shares_path == tmp_path / "shares.json"
```

- [ ] **Step 2: Run test to verify it fails**

```bash
.venv/Scripts/python.exe -m pytest tests/test_share_routes.py -q
```

Expected: FAIL — `AttributeError: 'State' object has no attribute 'shares_path'`.

- [ ] **Step 3: Add `current_uid`**

In `aose/web/auth/workspace.py`, add at the end of the module:

```python
def current_uid(request: Request) -> str | None:
    """The signed-in user's uid, or ``None`` when auth is off.

    ``None`` is the auth-off answer, not an error: local single-user mode has no
    user identity, and identity-keyed features (sharing) are inert there.
    """
    if getattr(request.app.state, "auth_config", None) is None:
        return None
    return safe_uid(request.session["uid"])
```

`safe_uid` and `Request` are already imported at the top of that file.

- [ ] **Step 4: Add `shares_path` to `create_app`**

In `aose/web/app.py`, add the parameter to the signature after `settings_path`:

```python
    settings_path: Path | None = None,
    shares_path: Path | None = None,
```

Add the default resolution beside the other paths (after the `settings_path` line, ~line 72):

```python
    shares_path = shares_path if shares_path is not None else state_root / "shares.json"
```

And the state assignment after `app.state.settings_path` (~line 79):

```python
    app.state.shares_path = shares_path
```

- [ ] **Step 5: Point the auth test harness at tmp_path**

Without this, auth tests would write `shares.json` into the repo root. In `tests/test_auth_flow.py`, change the `create_app` call inside `_make`:

```python
    app = create_app(
        data_dir=DATA_DIR,
        auth_config=cfg,
        auth_verifier=FakeVerifier(tokens),
        shares_path=tmp_path / "shares.json",
    )
```

- [ ] **Step 6: Run the full suite**

```bash
.venv/Scripts/python.exe -m pytest tests/ -q
```

Expected: all pass, and `git status` shows no stray `shares.json` at the repo root.

- [ ] **Step 7: Commit**

```bash
git add aose/web/app.py aose/web/auth/workspace.py tests/test_auth_flow.py tests/test_share_routes.py
git commit -m "feat(shares): wire shares_path into app state and add current_uid"
```

---

## Task 4: One render path for the print sheet

Three call sites will render `sheet_print.html`. Give them one function first, so the share route cannot drift from the print route.

**Files:**
- Create: `aose/web/print_render.py`
- Modify: `aose/web/routes.py:110-115, 228-284`
- Modify: `aose/web/templates/sheet_print.html:8-15`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_share_routes.py`:

```python
def test_print_render_has_no_forms_or_links():
    """Read-only is a property of this template, not of hidden buttons."""
    from aose.data.loader import GameData
    from aose.characters.storage import load_character
    from aose.sheet.view import build_sheet
    from aose.web.print_render import render_print_sheet

    game_data = GameData.load(DATA_DIR)
    example = sorted((PROJECT_ROOT / "examples").glob("*.json"))[0]
    spec = load_character(example.stem, PROJECT_ROOT / "examples")
    html = render_print_sheet(build_sheet(spec, game_data), auto_print=False)

    assert "<form" not in html
    assert "action=" not in html
    assert "href=" not in html
    assert "onload=" not in html


def test_print_render_shared_view_adds_a_banner_but_no_controls():
    from aose.data.loader import GameData
    from aose.characters.storage import load_character
    from aose.sheet.view import build_sheet
    from aose.web.print_render import render_print_sheet

    game_data = GameData.load(DATA_DIR)
    example = sorted((PROJECT_ROOT / "examples").glob("*.json"))[0]
    spec = load_character(example.stem, PROJECT_ROOT / "examples")
    html = render_print_sheet(build_sheet(spec, game_data), auto_print=False, shared_view=True)

    assert "Read-only shared view" in html
    assert "<form" not in html
    assert "href=" not in html
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
.venv/Scripts/python.exe -m pytest tests/test_share_routes.py -q
```

Expected: FAIL — `ModuleNotFoundError: No module named 'aose.web.print_render'`.

- [ ] **Step 3: Create the render module**

Create `aose/web/print_render.py`:

```python
"""The one render path for the standalone print sheet.

``sheet_print.html`` is the only character render in the app with no form and no
link, which is what makes it safe to hand to someone who is not the owner. The
owner's print route, the PDF route, and the public share route all go through
here so that property has a single place to be tested and a single place to be
broken.
"""

from __future__ import annotations

from pathlib import Path

from aose.web.templating import make_templates

TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"

_templates = make_templates(str(TEMPLATES_DIR))

# Read once at import so routes don't hit the filesystem per request.
PRINT_CSS = (STATIC_DIR / "print.css").read_text(encoding="utf-8")


def render_print_sheet(sheet, *, auto_print: bool, shared_view: bool = False) -> str:
    """Render a character sheet as standalone print HTML.

    Args:
        sheet: the assembled ``CharacterSheet`` from ``build_sheet``.
        auto_print: emit ``onload="window.print()"``. True for the owner's print
            route; False everywhere else — a share link must not ambush its
            viewer with a print dialog.
        shared_view: show the read-only banner.
    """
    return _templates.get_template("sheet_print.html").render(
        sheet=sheet,
        print_css=PRINT_CSS,
        auto_print=auto_print,
        shared_view=shared_view,
    )
```

- [ ] **Step 4: Add the banner to the template**

In `aose/web/templates/sheet_print.html`, replace lines 8-15 (the `<body>` tag through the closing `</header>`) with:

```html
<body{% if auto_print %} onload="window.print()"{% endif %}>

{% if shared_view %}
<p style="margin:0 0 8px;padding:6px 10px;border:1px solid #999;font-size:12px;text-align:center;">
    Read-only shared view — changes can only be made by the character's owner.
</p>
{% endif %}

<header class="sheet-header">
    <h1>{{ sheet.name }}</h1>
    <p class="subtitle">
        {% if not sheet.race_as_class %}{{ sheet.race_name }} &middot; {% endif %}{{ sheet.class_summary }} &middot; {{ sheet.alignment }}
    </p>
</header>
```

The banner is styled inline rather than via `print.css` so it cannot accidentally acquire a link or a control from a future stylesheet edit.

- [ ] **Step 5: Point the existing routes at the new module**

In `aose/web/routes.py`, delete the module-level print CSS read (~lines 114-115):

```python
# Read print CSS once at import time so routes don't hit the filesystem per request.
_PRINT_CSS = (STATIC_DIR / "print.css").read_text(encoding="utf-8")
```

Add to the imports near the top:

```python
from aose.web.print_render import render_print_sheet
```

In `character_print`, replace the render:

```python
    sheet = build_sheet(spec, request.app.state.game_data)
    return HTMLResponse(content=render_print_sheet(sheet, auto_print=True))
```

In `character_pdf`, replace the render:

```python
    sheet = build_sheet(spec, request.app.state.game_data)
    pdf_bytes = render_pdf(render_print_sheet(sheet, auto_print=False))
```

- [ ] **Step 6: Run the tests**

```bash
.venv/Scripts/python.exe -m pytest tests/test_share_routes.py tests/ -q
```

Expected: all pass. If any test greps for `_PRINT_CSS`, update it to `PRINT_CSS` from `aose.web.print_render`.

- [ ] **Step 7: Commit**

```bash
git add aose/web/print_render.py aose/web/routes.py aose/web/templates/sheet_print.html tests/test_share_routes.py
git commit -m "refactor(print): single render path for the print sheet, plus shared-view banner"
```

---

## Task 5: The public share route

**Files:**
- Create: `aose/web/share_routes.py`
- Modify: `aose/web/auth/middleware.py:9`
- Modify: `aose/web/app.py` (router registration)
- Test: `tests/test_share_routes.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_share_routes.py`:

```python
def _make(tmp_path, whitelist=("alice@gmail.com", "bob@example.org")):
    """An auth-on app with a fake verifier, all state under tmp_path."""
    (tmp_path / "whitelist.txt").write_text("\n".join(whitelist), encoding="utf-8")
    cfg = AuthConfig(
        session_secret="test-session-secret",
        whitelist_path=tmp_path / "whitelist.txt",
        users_root=tmp_path / "users",
        firebase_project_id="demo", firebase_api_key="k",
        firebase_auth_domain="demo.firebaseapp.com",
        use_emulator=True, emulator_host="localhost:9099", cookie_secure=False,
    )
    tokens = {
        "tok-alice": VerifiedUser(uid="uid-alice", email="alice@gmail.com", email_verified=True),
        "tok-bob": VerifiedUser(uid="uid-bob", email="bob@example.org", email_verified=True),
    }
    app = create_app(
        data_dir=DATA_DIR,
        auth_config=cfg,
        auth_verifier=FakeVerifier(tokens),
        shares_path=tmp_path / "shares.json",
        examples_dir=PROJECT_ROOT / "examples",
    )
    return app, TestClient(app)


def _alice_with_a_character(tmp_path):
    """Sign Alice in (which seeds her workspace from examples) and return a
    client plus one of her character ids."""
    app, client = _make(tmp_path)
    client.post("/login/session", json={"idToken": "tok-alice"})
    cids = sorted(p.stem for p in (tmp_path / "users/uid-alice/characters").glob("*.json"))
    assert cids, "login should have seeded example characters"
    return app, client, cids[0]


def test_unknown_token_is_404(tmp_path):
    _, client = _make(tmp_path)
    assert client.get("/share/not-a-real-token").status_code == 404


def test_share_link_needs_no_session(tmp_path):
    """The whole point: a viewer with the link but no account can read it."""
    from aose.characters import shares

    app, _, cid = _alice_with_a_character(tmp_path)
    token = shares.mint(app.state.shares_path, "uid-alice", cid)

    anon = TestClient(app)  # no cookies, never signed in
    resp = anon.get(f"/share/{token}")
    assert resp.status_code == 200
    assert "Read-only shared view" in resp.text


def test_shared_page_offers_no_way_to_change_anything(tmp_path):
    from aose.characters import shares

    app, _, cid = _alice_with_a_character(tmp_path)
    token = shares.mint(app.state.shares_path, "uid-alice", cid)
    body = TestClient(app).get(f"/share/{token}").text

    assert "<form" not in body
    assert "action=" not in body
    assert "href=" not in body


def test_revoked_link_stops_working(tmp_path):
    from aose.characters import shares

    app, _, cid = _alice_with_a_character(tmp_path)
    token = shares.mint(app.state.shares_path, "uid-alice", cid)
    assert TestClient(app).get(f"/share/{token}").status_code == 200

    shares.revoke(app.state.shares_path, "uid-alice", cid)
    assert TestClient(app).get(f"/share/{token}").status_code == 404


def test_link_to_a_deleted_character_404s_and_self_heals(tmp_path):
    from aose.characters import shares

    app, _, cid = _alice_with_a_character(tmp_path)
    token = shares.mint(app.state.shares_path, "uid-alice", cid)
    (tmp_path / f"users/uid-alice/characters/{cid}.json").unlink()

    assert TestClient(app).get(f"/share/{token}").status_code == 404
    assert shares.resolve(app.state.shares_path, token) is None


def test_registry_uid_traversal_is_rejected(tmp_path):
    """The registry is a file on disk — treat its contents as untrusted."""
    import json

    app, _, cid = _alice_with_a_character(tmp_path)
    (tmp_path / "shares.json").write_text(
        json.dumps({"shares": {"evil": {"uid": "../../..", "character_id": cid}}}),
        encoding="utf-8",
    )
    assert TestClient(app).get("/share/evil").status_code == 404


def test_registry_character_id_traversal_is_rejected(tmp_path):
    import json

    app, _, _cid = _alice_with_a_character(tmp_path)
    (tmp_path / "shares.json").write_text(
        json.dumps({"shares": {"evil": {"uid": "uid-alice", "character_id": "../../settings"}}}),
        encoding="utf-8",
    )
    assert TestClient(app).get("/share/evil").status_code == 404


def test_sharing_is_inert_when_auth_is_off(tmp_path):
    app = create_app(
        data_dir=DATA_DIR,
        auth_config=None,
        characters_dir=tmp_path / "characters",
        drafts_dir=tmp_path / "drafts",
        settings_path=tmp_path / "settings.json",
        shares_path=tmp_path / "shares.json",
        seed_from_examples=True,
        examples_dir=PROJECT_ROOT / "examples",
    )
    client = TestClient(app)
    assert client.get("/share/anything").status_code == 404
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
.venv/Scripts/python.exe -m pytest tests/test_share_routes.py -q
```

Expected: FAIL — the share URLs 303-redirect to `/login` or 404 from no route.

- [ ] **Step 3: Write the share router**

Create `aose/web/share_routes.py`:

```python
"""Public read-only share links.

``GET /share/{token}`` is the only route in the app that reads outside the
caller's own workspace. Three properties keep that safe, and each has a test:

1. It is GET-only. Every mutating route in the app resolves storage through
   ``request.state.characters_dir`` and takes no owner parameter, so no write
   can be aimed at another user's directory.
2. It never assigns the owner's directory to ``request.state``. The path lives
   in a local variable and goes straight to ``load_character``.
3. It renders ``sheet_print.html``, which has no form and no link. A viewer has
   nothing to press.

The router is registered only when auth is on — see ``create_app``.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from aose.characters import shares
from aose.characters.storage import load_character
from aose.sheet.view import build_sheet
from aose.web.auth.identity import safe_uid
from aose.web.auth.workspace import current_uid
from aose.web.print_render import render_print_sheet

router = APIRouter()

# One message for unknown, revoked, and stale alike: distinguishing them would
# let someone probing tokens confirm a guess.
_GONE_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><title>Link unavailable</title></head>
<body style="font-family:Georgia,serif;margin:4rem auto;max-width:32rem;text-align:center">
<h1>This link is no longer available</h1>
<p>The character may have been un-shared or deleted.</p>
</body></html>
"""


def _gone() -> HTMLResponse:
    return HTMLResponse(_GONE_HTML, status_code=404)


@router.get("/share/{token}", response_class=HTMLResponse)
async def shared_sheet(request: Request, token: str):
    """Render a shared character read-only. No session required."""
    state = request.app.state
    target = shares.resolve(state.shares_path, token)
    if target is None:
        return _gone()
    try:
        owner_characters = (
            state.auth_config.users_root / safe_uid(target.uid) / "characters"
        )
        spec = load_character(target.character_id, owner_characters)
    except (FileNotFoundError, ValueError):
        # Deleted target, or a registry entry that fails validation. Drop the
        # dead entry so the registry does not accumulate them.
        shares.drop_token(state.shares_path, token)
        return _gone()
    sheet = build_sheet(spec, state.game_data)
    return HTMLResponse(render_print_sheet(sheet, auto_print=False, shared_view=True))


@router.post("/character/{character_id}/share/enable")
async def share_enable(request: Request, character_id: str):
    """Mint (or re-return) this character's share token. Owner-scoped: the uid
    comes from the session and the character must exist in the caller's own
    workspace."""
    uid = current_uid(request)
    try:
        load_character(character_id, request.state.characters_dir)
    except (FileNotFoundError, ValueError):
        raise HTTPException(status_code=404, detail=f"Character '{character_id}' not found")
    shares.mint(request.app.state.shares_path, uid, character_id)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/share/disable")
async def share_disable(request: Request, character_id: str):
    """Revoke this character's share token. The old URL dies immediately."""
    uid = current_uid(request)
    shares.revoke(request.app.state.shares_path, uid, character_id)
    return RedirectResponse(f"/character/{character_id}", status_code=303)
```

`current_uid` cannot return `None` here because the router is only registered when auth is on and the middleware has already required a session for these non-public paths.

- [ ] **Step 4: Make `/share` public**

In `aose/web/auth/middleware.py`, add `/share` to the tuple on line 9:

```python
_PUBLIC_PREFIXES = ("/login", "/logout", "/static", "/healthz", "/robots.txt", "/share")
```

The existing match is `path == p or path.startswith(p + "/")`, so this exposes `/share` and `/share/<token>` and nothing else. Note the owner-scoped enable/disable routes live under `/character/...`, so they stay gated.

- [ ] **Step 5: Register the router**

In `aose/web/app.py`, add the import beside the other routers:

```python
from .share_routes import router as share_router
```

And register it inside the existing `if auth_config is not None:` block, next to `app.include_router(auth_router)`:

```python
        app.include_router(auth_router)
        # Sharing needs a stable uid to own a link, so it exists only with auth on.
        app.include_router(share_router)
```

- [ ] **Step 6: Run the tests**

```bash
.venv/Scripts/python.exe -m pytest tests/test_share_routes.py -q
```

Expected: PASS.

- [ ] **Step 7: Run the full suite**

```bash
.venv/Scripts/python.exe -m pytest tests/ -q
```

Expected: all pass.

- [ ] **Step 8: Commit**

```bash
git add aose/web/share_routes.py aose/web/app.py aose/web/auth/middleware.py tests/test_share_routes.py
git commit -m "feat(shares): public read-only share link route"
```

---

## Task 6: Owner isolation and delete cleanup

Two things the feature must not break, plus the one cleanup it owes.

**Files:**
- Modify: `aose/web/routes.py:220-224`
- Test: `tests/test_share_routes.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_share_routes.py`:

```python
def test_a_link_holder_cannot_reach_the_owners_character_routes(tmp_path):
    """Holding a share link grants nothing beyond the shared page itself."""
    from aose.characters import shares

    app, _, cid = _alice_with_a_character(tmp_path)
    shares.mint(app.state.shares_path, "uid-alice", cid)

    anon = TestClient(app)
    assert anon.get(f"/character/{cid}", follow_redirects=False).status_code == 303
    assert anon.post(f"/character/{cid}/xp", data={"amount": "5000"},
                     follow_redirects=False).status_code == 303


def test_another_signed_in_user_cannot_read_or_write_the_owners_character(tmp_path):
    """Bob is a legitimate user; cid resolves inside HIS workspace, not Alice's."""
    from aose.characters import shares

    app, _, cid = _alice_with_a_character(tmp_path)
    shares.mint(app.state.shares_path, "uid-alice", cid)
    alice_file = tmp_path / f"users/uid-alice/characters/{cid}.json"
    before = alice_file.read_text(encoding="utf-8")

    bob = TestClient(app)
    bob.post("/login/session", json={"idToken": "tok-bob"})
    bob.post(f"/character/{cid}/xp", data={"amount": "5000"})

    assert alice_file.read_text(encoding="utf-8") == before


def test_bob_cannot_revoke_alices_share(tmp_path):
    from aose.characters import shares

    app, _, cid = _alice_with_a_character(tmp_path)
    token = shares.mint(app.state.shares_path, "uid-alice", cid)

    bob = TestClient(app)
    bob.post("/login/session", json={"idToken": "tok-bob"})
    bob.post(f"/character/{cid}/share/disable")

    assert shares.resolve(app.state.shares_path, token) is not None


def test_deleting_a_character_revokes_its_share(tmp_path):
    from aose.characters import shares

    app, client, cid = _alice_with_a_character(tmp_path)
    token = shares.mint(app.state.shares_path, "uid-alice", cid)

    client.post(f"/character/{cid}/delete")

    assert shares.resolve(app.state.shares_path, token) is None
    assert TestClient(app).get(f"/share/{token}").status_code == 404


def test_enable_then_view_then_disable_round_trip(tmp_path):
    app, client, cid = _alice_with_a_character(tmp_path)

    client.post(f"/character/{cid}/share/enable")
    from aose.characters import shares
    token = shares.token_for(app.state.shares_path, "uid-alice", cid)
    assert token

    assert TestClient(app).get(f"/share/{token}").status_code == 200
    client.post(f"/character/{cid}/share/disable")
    assert TestClient(app).get(f"/share/{token}").status_code == 404


def test_enabling_twice_keeps_the_same_url(tmp_path):
    from aose.characters import shares

    app, client, cid = _alice_with_a_character(tmp_path)
    client.post(f"/character/{cid}/share/enable")
    first = shares.token_for(app.state.shares_path, "uid-alice", cid)
    client.post(f"/character/{cid}/share/enable")
    assert shares.token_for(app.state.shares_path, "uid-alice", cid) == first


def test_enable_on_a_missing_character_is_404(tmp_path):
    _, client, _cid = _alice_with_a_character(tmp_path)
    assert client.post("/character/no-such-character/share/enable").status_code == 404
```

Note on `test_bob_cannot_revoke_alices_share`: Bob's disable call revokes a share for `(uid-bob, cid)`, which does not exist, so Alice's is untouched. The test pins that the uid comes from the session and never from the URL.

- [ ] **Step 2: Run tests to verify the delete test fails**

```bash
.venv/Scripts/python.exe -m pytest tests/test_share_routes.py -q
```

Expected: `test_deleting_a_character_revokes_its_share` FAILS (the share outlives the character); the isolation tests should already pass — they are pinning existing behaviour.

- [ ] **Step 3: Revoke on delete**

In `aose/web/routes.py`, add the imports near the other `aose.characters` import:

```python
from aose.characters import shares
from aose.web.auth.workspace import current_uid
```

Replace `character_delete` (~line 220):

```python
@router.post("/character/{character_id}/delete")
async def character_delete(request: Request, character_id: str):
    try:
        delete_character(character_id, request.state.characters_dir)
    except ValueError:
        raise HTTPException(status_code=404, detail=f"Character '{character_id}' not found")
    uid = current_uid(request)
    if uid is not None:
        # Don't leave a live link pointing at a character that no longer exists.
        shares.revoke(request.app.state.shares_path, uid, character_id)
    return RedirectResponse("/", status_code=303)
```

- [ ] **Step 4: Run the tests**

```bash
.venv/Scripts/python.exe -m pytest tests/test_share_routes.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add aose/web/routes.py tests/test_share_routes.py
git commit -m "feat(shares): revoke a character's link when it is deleted"
```

---

## Task 7: Share control on the sheet

**Files:**
- Modify: `aose/web/routes.py:174-215`
- Modify: `aose/web/templates/sheet.html:11-16`
- Modify: `aose/web/static/sheet.css` (append)
- Test: `tests/test_share_routes.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_share_routes.py`:

```python
def test_sheet_offers_share_when_not_yet_shared(tmp_path):
    _, client, cid = _alice_with_a_character(tmp_path)
    body = client.get(f"/character/{cid}").text
    assert f"/character/{cid}/share/enable" in body
    assert f"/character/{cid}/share/disable" not in body


def test_sheet_shows_the_link_and_stop_control_once_shared(tmp_path):
    from aose.characters import shares

    app, client, cid = _alice_with_a_character(tmp_path)
    token = shares.mint(app.state.shares_path, "uid-alice", cid)

    body = client.get(f"/character/{cid}").text
    assert f"/share/{token}" in body
    assert f"/character/{cid}/share/disable" in body
    assert f"/character/{cid}/share/enable" not in body


def test_sheet_has_no_share_control_when_auth_is_off(tmp_path):
    app = create_app(
        data_dir=DATA_DIR,
        auth_config=None,
        characters_dir=tmp_path / "characters",
        drafts_dir=tmp_path / "drafts",
        settings_path=tmp_path / "settings.json",
        shares_path=tmp_path / "shares.json",
        seed_from_examples=True,
        examples_dir=PROJECT_ROOT / "examples",
    )
    client = TestClient(app)
    cid = sorted(p.stem for p in (tmp_path / "characters").glob("*.json"))[0]
    body = client.get(f"/character/{cid}").text
    assert "/share/" not in body
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
.venv/Scripts/python.exe -m pytest tests/test_share_routes.py -q
```

Expected: the first two FAIL (no share markup in the sheet).

- [ ] **Step 3: Pass share context to the template**

In `aose/web/routes.py`, inside `character_sheet`, after `sheet = build_sheet(spec, game_data)`:

```python
    uid = current_uid(request)
    share_token = (
        shares.token_for(request.app.state.shares_path, uid, character_id)
        if uid is not None
        else None
    )
```

Add these two entries to the template context dict (next to `"character_id": character_id`):

```python
            "sharing_available": uid is not None,
            "share_token": share_token,
```

- [ ] **Step 4: Add the control to the sheet**

In `aose/web/templates/sheet.html`, replace the `.sheet-actions` block (lines 11-16) with:

```html
<div class="sheet-actions no-print">
    <a href="/character/{{ character_id }}/print" target="_blank" class="button primary">Print / Save PDF</a>
    <a href="/character/{{ character_id }}/pdf" class="button">Download PDF</a>
    <a href="/" class="button">Back</a>
    {% if sharing_available %}
    <div class="share-control">
        {% if share_token %}
        <input type="text" readonly id="share-url" class="share-url"
               data-path="/share/{{ share_token }}" aria-label="Read-only share link">
        <button type="button" class="button" id="share-copy">Copy</button>
        <form method="post" action="/character/{{ character_id }}/share/disable">
            <button class="button" type="submit">Stop sharing</button>
        </form>
        {% else %}
        <form method="post" action="/character/{{ character_id }}/share/enable">
            <button class="button" type="submit">Share read-only link</button>
        </form>
        {% endif %}
    </div>
    {% endif %}
    <button class="button" style="margin-left:auto" data-modal="modal-delete">Delete</button>
</div>

{% if share_token %}
<script>
(function () {
  var input = document.getElementById('share-url');
  if (!input) return;
  // Built client-side rather than server-side so the scheme and host always
  // match how the viewer actually reached the app, proxy headers or not.
  input.value = window.location.origin + input.dataset.path;
  document.getElementById('share-copy').addEventListener('click', function () {
    input.select();
    if (navigator.clipboard) navigator.clipboard.writeText(input.value);
  });
})();
</script>
{% endif %}
```

- [ ] **Step 5: Style it**

Append to `aose/web/static/sheet.css`:

```css
/* share control (sheet actions) */
.share-control{ display:flex; align-items:center; gap:6px; }
.share-control form{ display:inline; margin:0; }
.share-url{
  width:22ch; font-family:var(--body,serif); font-size:12px;
  padding:4px 6px; border:1px solid var(--hair); background:transparent; color:var(--ink);
}
```

- [ ] **Step 6: Run the tests**

```bash
.venv/Scripts/python.exe -m pytest tests/test_share_routes.py -q
```

Expected: PASS.

- [ ] **Step 7: Verify in the browser**

Start the app with auth on and a fake verifier is not available here, so check the auth-off path renders unchanged:

```bash
.venv/Scripts/python.exe -m uvicorn aose.web.app:app --reload
```

Open a character sheet and confirm the actions row is unchanged (no share control, since auth is off) and nothing shifted layout.

- [ ] **Step 8: Commit**

```bash
git add aose/web/routes.py aose/web/templates/sheet.html aose/web/static/sheet.css tests/test_share_routes.py
git commit -m "feat(shares): share control on the character sheet"
```

---

## Task 8: Shared badge on the index

**Files:**
- Modify: `aose/web/routes.py:137-169`
- Modify: `aose/web/templates/index.html:11-17`
- Modify: `aose/web/static/sheet.css` (append)
- Test: `tests/test_share_routes.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_share_routes.py`:

```python
def test_index_badges_only_the_shared_character(tmp_path):
    from aose.characters import shares

    app, client, cid = _alice_with_a_character(tmp_path)
    # examples/ ships a single character, so make a second one to prove the
    # badge is scoped to the shared character rather than painted on every row.
    chars = tmp_path / "users/uid-alice/characters"
    (chars / "second.json").write_bytes((chars / f"{cid}.json").read_bytes())
    shares.mint(app.state.shares_path, "uid-alice", cid)

    body = client.get("/").text
    assert len(list(chars.glob("*.json"))) == 2
    assert body.count("char-shared") == 1


def test_index_has_no_badges_when_nothing_is_shared(tmp_path):
    _, client, _cid = _alice_with_a_character(tmp_path)
    assert "char-shared" not in client.get("/").text
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
.venv/Scripts/python.exe -m pytest tests/test_share_routes.py -q
```

Expected: `test_index_badges_only_the_shared_character` FAILS (`0 == 1`).

- [ ] **Step 3: Thread `shared` through the summaries**

In `aose/web/routes.py`, change `_character_summaries` to take the shared set:

```python
def _character_summaries(characters_dir: Path, game_data, shared_ids=frozenset()):
    summaries = []
    for cid in list_character_ids(characters_dir):
        try:
            spec = load_character(cid, characters_dir)
        except Exception:
            continue
        class_name = "/".join(
            game_data.classes[e.class_id].name
            for e in spec.classes
            if e.class_id in game_data.classes
        )
        race = game_data.races.get(spec.race_id)
        summaries.append({
            "id": cid,
            "name": spec.name,
            "class_name": class_name,
            "race_name": race.name if race else "",
            "separate_race_class": spec.ruleset.separate_race_class,
            "shared": cid in shared_ids,
        })
    return summaries
```

And update `index`:

```python
@router.get("/", response_class=HTMLResponse)
async def index(request: Request):
    uid = current_uid(request)
    shared_ids = (
        shares.shared_character_ids(request.app.state.shares_path, uid)
        if uid is not None
        else frozenset()
    )
    characters = _character_summaries(
        request.state.characters_dir, request.app.state.game_data, shared_ids
    )
    return templates.TemplateResponse(
        request, "index.html", {"characters": characters}
    )
```

- [ ] **Step 4: Render the badge**

In `aose/web/templates/index.html`, replace the `<li>` block (lines 12-16) with:

```html
        <li>
            <a href="/character/{{ c.id }}">{{ c.name }}</a>
            <span class="char-meta">{{ c.class_name }}{% if c.separate_race_class %} · {{ c.race_name }}{% endif %}</span>
            {% if c.shared %}<span class="char-shared" title="A read-only share link is active">Shared</span>{% endif %}
            <a href="/character/{{ c.id }}/export" class="char-export">Export</a>
        </li>
```

- [ ] **Step 5: Style it**

Append to `aose/web/static/sheet.css`:

```css
.char-shared{
  font-size:11px; letter-spacing:.06em; text-transform:uppercase;
  padding:1px 6px; border:1px solid var(--hair); color:var(--gray);
}
```

- [ ] **Step 6: Run the full suite**

```bash
.venv/Scripts/python.exe -m pytest tests/ -q
```

Expected: all pass.

- [ ] **Step 7: Commit**

```bash
git add aose/web/routes.py aose/web/templates/index.html aose/web/static/sheet.css tests/test_share_routes.py
git commit -m "feat(shares): shared badge on the character index"
```

---

## Task 9: Documentation

**Files:**
- Modify: `docs/CHANGELOG.md` (top row)
- Modify: `docs/ARCHITECTURE.md` (auth/multi-tenancy section)

- [ ] **Step 1: Add the changelog row**

In `docs/CHANGELOG.md`, insert this row immediately below the `|---|---|---|---|` separator (line 10), above the existing `2026-08-03` keyless-verification row:

```markdown
| 2026-08-03 | Character sharing: owner mints an unlisted read-only link (`GET /share/{token}`, no sign-in needed) backed by a `shares.json` token registry under `AOSE_STATE_DIR`; the shared page is the form-free print sheet, so read-only is structural; `safe_character_id` now guards every character path build | feat/containerised-deployment | specs/2026-08-03-character-sharing-design.md · plans/2026-08-03-character-sharing.md |
```

- [ ] **Step 2: Update the architecture doc**

In `docs/ARCHITECTURE.md`, edit the `## Hosting & auth` section (starts at line 816) **in place** — per `CLAUDE.md`, update the existing topic rather than appending a dated entry. Add a `### Character sharing` subsection under it covering:

- `shares.json` under `AOSE_STATE_DIR` maps token → `{uid, character_id}`; deliberately outside `CharacterSpec` so exports never carry a token.
- `GET /share/{token}` is the only route reading outside the caller's workspace: GET-only, renders `sheet_print.html` (no form, no link), never assigns to `request.state.characters_dir`.
- The invariant: no mutating route takes an owner or uid parameter; writes go through `request.state.characters_dir` only.
- `safe_character_id` in `aose/characters/storage.py` guards every path build; `safe_uid` guards uids read from the registry as well as from the session.
- Sharing exists only when auth is on.

- [ ] **Step 3: Run the full suite one last time**

```bash
.venv/Scripts/python.exe -m pytest tests/ -q
```

Expected: all pass.

- [ ] **Step 4: Commit**

```bash
git add docs/CHANGELOG.md docs/ARCHITECTURE.md
git commit -m "docs: character sharing in changelog and architecture"
```

---

## Verification checklist

Run before declaring the feature done:

- [ ] `.venv/Scripts/python.exe -m pytest tests/ -q` passes.
- [ ] `git status` shows no stray `shares.json` or `shares.json.tmp` in the repo root.
- [ ] `grep -rn "characters_dir" aose/web/share_routes.py` shows `request.state.characters_dir` only inside the two owner-scoped POST handlers, never in `shared_sheet`.
- [ ] No route signature anywhere in `aose/web/` takes a `uid` or owner path/query/form parameter.
