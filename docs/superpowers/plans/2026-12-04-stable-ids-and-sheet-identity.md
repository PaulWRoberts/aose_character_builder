# Stable Character IDs & Editable Sheet Identity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Address every character by one permanent random id (owner and public share use the same URL), give every hosted user a permanent site-wide username, and show Character name, Player and Campaign on the sheet with the editable ones editable.

**Architecture:** Hosted `characters` drops `slug`; `id` (already a uuid4 hex) is the URL key, and a `shared` flag replaces the `public_shares` token table, migrated in place at startup. Local JSON files are named `<id>.json`. `CharacterSpec` gains free-text `player`/`campaign`; the sheet payload gets an `identity` block that prefers the live campaign values. Renames are small POST routes plus one Svelte `InlineEdit` component.

**Tech Stack:** Python 3.14, FastAPI, SQLite, Pydantic v2, Svelte 5, pytest.

**Spec:** `docs/superpowers/specs/2026-12-04-stable-ids-and-sheet-identity-design.md`

## Global Constraints

- New character ids: `uuid.uuid4().hex`. Storage still accepts any id matching `_CHARACTER_ID_RE` (`^[A-Za-z0-9_-]{1,128}$`) so tests may save fixed ids like `"thorin"`.
- URLs stay `/character/<id>` (singular).
- Name limits: every name/free-text field ≤ 80 chars after `strip()`. Character name, campaign name, member name must be non-empty; free-text player/campaign may be empty.
- Usernames (hosted): `^[A-Za-z0-9_-]{3,24}$`, unique case-insensitively site-wide, immutable; errors **"That username is taken."**, **"Your username is already set."**; local-mode player placeholder **"Local player"**.
- Inline edit is a single-line `<input>` (`size="30"`, `maxlength="80"`), never a textarea; Enter submits, Escape cancels.
- Unknown / unshared / deleted share target text stays the existing `_GONE_HTML` page (404).
- Run tests with `.venv\Scripts\python.exe -m pytest tests/ -q` (ignore the trailing `pytest-current` PermissionError). Rebuild front end with `npm --prefix frontend run build`.

## Review Focus

1. **Signed-in non-owner hits a mutating route on someone else's id** → 404, never a write. (Task 2 test `test_non_owner_post_404`.)
2. **Anonymous GET of a shared character must never set or read `request.state.characters_dir`** and must render no forms. (Task 2 test `test_shared_view_has_no_forms`.)
3. **Migration on an old DB with assignments + shares + finalizations** keeps every row, FK-valid, and is a no-op on second open. (Task 2 `test_migrates_old_shape`.)
4. **Signed-in user with no username** (every existing tester) must be sent to `/welcome` from every page, including SPA/JSON requests and campaign invite links, and still be able to log out. (Task 3 gate tests.)
5. **`next` redirect param on campaign renames** only accepts a local `/character/<id>` path; anything else falls back to `/campaigns/<cid>`. (Task 6 `test_rename_next_is_local_only`.)

---

### Task 1: Id-keyed character storage

**Files:**
- Modify: `aose/characters/database.py` (`characters` DDL; `HostedCharacters.row`)
- Modify: `aose/characters/storage.py` (remove `slugify`, `unique_character_id`; add `new_character_id`; hosted SQL by `id`)
- Modify: `aose/characters/__init__.py` (exports)
- Modify: `aose/characters/shares.py` (replace `c.slug` with `c.id` in every query — interim until Task 2)
- Modify: `aose/web/routes.py:379` (import), `:115-130` (`_campaign_assignments` keys by `ch.id`)
- Modify: `aose/web/wizard.py:2405-2446` (finalize, both branches)
- Modify: `aose/web/app.py:_bootstrap_characters`, `aose/web/auth/workspace.py:seed_user_workspace`
- Modify: `aose/campaigns/service.py` (`_assignment` select, `own_characters`, `assign` param name)
- Modify: `aose/web/auth/middleware.py`, `aose/web/spa.py` (rename `slug` variables to `character_id`; logic unchanged)
- Test: `tests/test_hosted_storage.py`, `tests/test_storage_helpers.py`, `tests/test_wizard.py`, `tests/test_export_import.py`, others that assert a name-derived URL

**Interfaces:**
- Produces: `new_character_id() -> str` (in `aose.characters.storage`, exported from `aose.characters`).
- Produces: hosted `characters(id TEXT PRIMARY KEY, owner_uid TEXT NOT NULL, spec TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1)` for **fresh** databases (old-shape DBs are handled in Task 2). Index `characters_owner ON characters(owner_uid)`.
- Produces: `HostedCharacters.row(character_id, *, identity=None)` → row `WHERE owner_uid=? AND id=?`; raises `FileNotFoundError` otherwise.
- Produces: `save_character(id, spec, HostedCharacters)` upserts `ON CONFLICT(id) DO UPDATE ... WHERE characters.owner_uid = excluded.owner_uid`, then `row(id)` (a foreign owner's id therefore raises `FileNotFoundError`); returns the id.
- Produces: `_campaign_assignments(request)` dict keyed by character id; `CampaignService.own_characters` returns `id` (no `slug`), ordered by name casefold in Python.

- [ ] **Step 1: Write failing tests** in `tests/test_hosted_storage.py`:
  - `test_new_character_id_is_uuid_hex`: `re.fullmatch(r"[0-9a-f]{32}", new_character_id())`, two calls differ.
  - `test_same_name_two_characters_distinct_ids`: save two specs both named "Bob" under `new_character_id()`; `list_character_ids` has 2 entries.
  - `test_foreign_owner_cannot_overwrite`: uid `a` saves id `x`; `HostedCharacters(db,"b")` `save_character("x", ...)` raises `FileNotFoundError`, and `a`'s spec is unchanged.
  - In `tests/test_wizard.py`: finalize redirect location matches `^/character/[0-9a-f]{32}$` (local and hosted); finalizing twice (hosted retry) returns the same id.
  - In `tests/test_export_import.py`: import redirects to `/character/<32 hex>`; importing the same file twice yields two different ids.
- [ ] **Step 2: Run** `.venv\Scripts\python.exe -m pytest tests/test_hosted_storage.py tests/test_wizard.py tests/test_export_import.py -q` — expect FAIL (`new_character_id` missing / slug URLs).
- [ ] **Step 3: Implement** per Interfaces. Creation sites (wizard finalize ×2, `/import`, local bootstrap, hosted seed) call `new_character_id()`; local bootstrap writes `characters_dir / f"{new_character_id()}.json"`; hosted seed `save_character(new_character_id(), load_character(stem, examples_dir), characters_dir)`. Wizard hosted "previous" branch: `SELECT f.character_id, c.id AS live FROM hosted_finalizations f LEFT JOIN characters c ON c.id=f.character_id`, 409 when `live IS NULL`, else redirect to `f.character_id`. `list_character_ids` (hosted) selects `id` ordered by `id`.
- [ ] **Step 4: Fix remaining tests** that hard-coded name-derived URLs after creation/seeding (grep `thorin` and `/character/` in tests that use the real `examples/` dir or finalize/import). Pattern: look up the id from `list_character_ids(...)` or the redirect `Location`, or save the fixture under an explicit id. Do not change tests that `save_character("thorin", …)` themselves — explicit ids are still valid.
- [ ] **Step 5: Run full suite** — expect PASS.
- [ ] **Step 6: Commit** `feat(storage): characters addressed by a stable random id, no slug`.

### Task 2: Single-address sharing + hosted migration

**Files:**
- Modify: `aose/characters/database.py` (add `shared` column; `_migrate(conn)` in `Database.__init__`)
- Rewrite: `aose/characters/shares.py` (flag-based; drop token/registry code)
- Rewrite: `aose/web/share_routes.py` (enable/disable only; delete `/share/{token}`)
- Modify: `aose/web/routes.py` `character_sheet` (shared/anonymous branch), `_character_summaries` call
- Modify: `aose/web/auth/middleware.py` (`/character/<id>` GET pass-through when anonymous)
- Modify: `aose/web/app.py` (remove `shares_path` JSON default; keep `app.state.database`)
- Modify: `frontend/src/pages/Sheet.svelte` share popover; `frontend/src/lib/state.svelte.js:79` (drop `/share/` pattern)
- Modify: `docs/DEPLOYMENT.md` (pre-deploy manual backup note)
- Test: `tests/test_shares.py`, `tests/test_share_routes.py`, new `tests/test_character_migration.py`

**Interfaces:**
- Consumes: Task 1 id-keyed `characters`, `HostedCharacters.row`.
- Produces: `characters.shared INTEGER NOT NULL DEFAULT 0 CHECK(shared IN (0,1))`; no `public_shares` table.
- Produces (`aose.characters.shares`): `set_shared(database: Database, uid: str, character_id: str, shared: bool) -> None` (owner-scoped; `FileNotFoundError` if not owner's); `is_shared(database, uid, character_id) -> bool`; `shared_character_ids(database, uid) -> frozenset[str]`; `load_shared(database, character_id) -> CharacterSpec | None` (spec only if row exists and `shared=1`; never returns owner info).
- Produces: payload key `shared: bool` replaces `share_token` on the sheet page.

- [ ] **Step 1: Write failing migration test** `tests/test_character_migration.py::test_migrates_old_shape`: build a sqlite file with the *old* DDL (copy the pre-Task-1 `characters` with `slug` + `UNIQUE(owner_uid, slug)`, `public_shares`, `hosted_finalizations`, and the campaign `SCHEMA` from `aose/campaigns/repository.py`); insert two characters (one with a `public_shares` row, one with an assignment and a finalization). Open `Database(path)`. Assert: `slug` not in `PRAGMA table_info(characters)`; `public_shares` table absent; both ids/specs/revisions preserved; shared row has `shared=1`, other `0`; `PRAGMA foreign_key_check` empty; assignment still joins. `test_migration_idempotent`: open `Database(path)` twice, second open changes nothing.
- [ ] **Step 2: Write failing route tests** in `tests/test_share_routes.py` (hosted app with `FakeVerifier`, as existing tests do):
  - `test_owner_sees_editable_sheet`: owner GET `/character/<id>` → 200 SPA sheet.
  - `test_anonymous_shared_read_only`: after owner `POST /character/<id>/share/enable`, anonymous GET → 200, contains character name and "Read-only shared view", `Cache-Control` `private, no-store`.
  - `test_shared_view_has_no_forms`: that body has no `<form`.
  - `test_anonymous_unshared_redirects_login`: → 303 to `/login`; same for a nonexistent id.
  - `test_signed_in_non_owner`: shared → read-only 200; unshared → 404 with "This link is no longer available".
  - `test_non_owner_post_404`: user B `POST /character/<A's id>/xp` → 404 and A's spec unchanged.
  - `test_disable_then_enable_same_url`: disable → anonymous redirected to login; enable → 200 again at the same URL.
  - `test_share_token_route_gone`: GET `/share/anything` → 404.
- [ ] **Step 3: Run** those tests — expect FAIL.
- [ ] **Step 4: Implement migration** `_migrate_characters(path)` called at the top of `Database.__init__` on its own connection (before the normal init transaction), only when `slug` is in `PRAGMA table_info(characters)`. Order (foreign keys must be off for the swap, and `PRAGMA foreign_keys` is a no-op inside a transaction):
  ```
  PRAGMA foreign_keys=OFF; BEGIN;
  CREATE TABLE characters_new(id TEXT PRIMARY KEY, owner_uid TEXT NOT NULL, spec TEXT NOT NULL,
      revision INTEGER NOT NULL DEFAULT 1, shared INTEGER NOT NULL DEFAULT 0 CHECK(shared IN (0,1)));
  INSERT INTO characters_new SELECT c.id, c.owner_uid, c.spec, c.revision,
      EXISTS(SELECT 1 FROM public_shares p WHERE p.character_id = c.id) FROM characters c;
  DROP TABLE public_shares; DROP TABLE characters;
  ALTER TABLE characters_new RENAME TO characters;
  CREATE INDEX IF NOT EXISTS characters_owner ON characters(owner_uid);
  -- PRAGMA foreign_key_check must return no rows, else ROLLBACK and raise
  COMMIT; PRAGMA foreign_keys=ON;
  ```
  Also add the `shared` column to the fresh-DB `characters` DDL from Task 1.
- [ ] **Step 5: Implement sharing.** `shares.py` per Interfaces. Middleware: add `_SHAREABLE = re.compile(r"^/character/[^/]+$")`; when auth is on, method is GET, path matches and there is no session uid, skip the login redirect and workspace resolution and call the route. In `character_sheet`: if `request.state` has no `characters_dir` (anonymous) or the owner `load_character` raises `FileNotFoundError`: `spec = shares.load_shared(db, character_id)`; if found → `HTMLResponse(render_print_sheet(build_sheet(spec, data), auto_print=False, shared_view=True, identity=...))` with `Cache-Control: private, no-store` (`identity` arrives in Task 3 — pass nothing until then); if not found → anonymous: `RedirectResponse("/login", 303)`, signed-in: `_GONE_HTML` 404 (move `_GONE_HTML` to `share_routes.py` exports and import it). Auth off: unchanged 404. Share popover: shows `{origin}/character/{character_id}` with Copy, and an on/off toggle posting to `share/enable|disable`.
- [ ] **Step 6:** Delete obsolete tests in `tests/test_shares.py` for tokens/registry; replace with `set_shared`/`is_shared`/`shared_character_ids`/`load_shared` unit tests (including `set_shared` on a foreign id raises `FileNotFoundError`).
- [ ] **Step 7: Run full suite + `npm --prefix frontend run build`** — expect PASS.
- [ ] **Step 8:** Add to `docs/DEPLOYMENT.md`: before deploying this version, run `deploy/backup.sh` manually; first start migrates the DB in place; old `/share/<token>` links stop working.
- [ ] **Step 9: Commit** `feat(share): one address per character; migrate hosted DB in place`.

### Task 3: Site-wide usernames (hosted)

**Files:**
- Create: `aose/web/auth/usernames.py` (storage + validation), `frontend/src/pages/Welcome.svelte` (register in `frontend/src/pages/registry.js`)
- Modify: `aose/characters/database.py` (`usernames` DDL in `Database.__init__`)
- Modify: `aose/web/auth/middleware.py` (gate), `aose/web/auth/routes.py` or a new router file registered only when auth is on (`/welcome` GET/POST)
- Modify: `aose/campaigns/service.py` (`create`, `request_join` drop the `display_name` arg and read the username), `aose/web/campaign_routes.py` (stop reading `display_name` from forms)
- Modify: `frontend/src/pages/campaigns/Index.svelte:19`, `frontend/src/pages/campaigns/Join.svelte:12` (remove "Your name in this campaign" inputs)
- Test: new `tests/test_usernames.py`; update `tests/test_campaigns.py`, `tests/test_campaign_routes.py`, `tests/test_campaign_awards.py`, `tests/test_auth_flow.py` and any hosted-app fixture so test users have usernames

**Interfaces:**
- Produces (`aose.web.auth.usernames`): `USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{3,24}$")`; `class UsernameError(ValueError)` (message is user-facing); `username_for(database, uid) -> str | None`; `claim_username(database, uid, username) -> str` — strips, validates (`"Usernames are 3–24 letters, numbers, _ or -."`), raises `UsernameError("That username is taken.")` on a case-insensitive clash, `UsernameError("Your username is already set.")` if the uid has one; in the same transaction `UPDATE members SET display_name=?` and `UPDATE join_requests SET display_name=?` for that uid (only if those tables exist).
- Produces: table `usernames(uid TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE)`.
- Produces: `CampaignService.create(uid, name, ruleset=None)` and `CampaignService.request_join(token, uid)` — both read `username_for(...)` for the member/request `display_name`; `CampaignError(403, "Choose a username first.")` if none.
- Produces: test helper in `tests/conftest.py` or the hosted fixtures: `give_username(database, uid, username)` (wraps `claim_username`) so existing hosted tests sign in as users that already have usernames.

- [ ] **Step 1: Failing tests** (`tests/test_usernames.py`): `test_claim_and_read`; `test_username_case_insensitive_unique` ("Alice" then "alice" by another uid → "That username is taken."); `test_username_immutable` (second claim → "Your username is already set."); `test_username_format` (`"ab"`, 25 chars, `"a b"`, `"é"` rejected; `"A_b-9"` ok); `test_claim_rewrites_member_names` (member row with old display_name gets the username); `test_gate_redirects_to_welcome` (signed-in user without username: GET `/` → 303 `/welcome`; GET `/character/<id>` → 303 `/welcome`; `/logout` not redirected); `test_welcome_post_sets_and_redirects` (→ 303 `/`, then `/` renders); `test_welcome_when_set_redirects_home`; `test_welcome_taken_shows_error` (form re-rendered with "That username is taken.", status 400); `test_campaign_create_uses_username` (POST `/campaigns` without `display_name` → member display_name equals username); `test_join_uses_username`; `test_no_gate_auth_off`.
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement.** Gate in `WorkspaceAuthMiddleware.dispatch` right after the session-uid check: if auth on, path not public, path not `/welcome`, and `username_for(db, uid)` is None → `RedirectResponse("/welcome", 303)`. The anonymous shared-character GET from Task 2 is unaffected (no uid). `Welcome.svelte`: sheaf-styled single form — heading "Choose your username", one-line explanation "This is how you appear to other players. It can't be changed later.", input `name="username"` (`maxlength="24"`, `pattern` matching `USERNAME_RE`), error text, submit "Save username". Render via the existing `page(request, "welcome", {...})` mechanism.
- [ ] **Step 4: Update existing hosted tests** to give their users usernames via the helper (sign-in flows that expect to land on `/` need one).
- [ ] **Step 5: Run full suite + build** — PASS.
- [ ] **Step 6: Commit** `feat(auth): permanent site-wide usernames chosen at first sign-in`.

### Task 4: Player & Campaign on the sheet

**Files:**
- Modify: `aose/models/character.py` (`CharacterSpec`)
- Modify: `aose/campaigns/service.py` (new `campaign_identity`)
- Modify: `aose/web/routes.py` (`sheet_identity`, `character_sheet` payload, print route), `aose/web/share_routes.py` or wherever Task 2 put the shared render
- Modify: `aose/web/print_render.py`, `aose/web/templates/sheet_print.html` (header line)
- Modify: `frontend/src/pages/sheet/RecordSheet.svelte` (`.metab` rows)
- Test: `tests/test_sheaf_sheet.py`, `tests/test_campaign_routes.py`, `tests/test_share_routes.py`

**Interfaces:**
- Consumes: Task 3 `username_for`; Task 2 shared render path.
- Produces: `CharacterSpec.campaign: str = Field("", max_length=80)`.
- Produces: `campaign_identity(conn, character_id: str, viewer_uid: str | None) -> dict | None` in `aose/campaigns/service.py` — for an assignment in an **active** campaign returns `{"campaign_id", "campaign", "is_referee"}` (`is_referee = viewer_uid == referee_uid`), else `None`.
- Produces: `LOCAL_PLAYER = "Local player"` and `sheet_identity(request, character_id: str, spec, owner_uid: str | None) -> dict` in `aose/web/routes.py` → `{"assigned": bool, "player": str, "campaign": str, "campaign_id": str | None, "is_referee": bool}`; `player` = `username_for(db, owner_uid)` when hosted (owner_uid from the characters row, so it is right for anonymous viewers too), else `LOCAL_PLAYER`; campaign fields from `campaign_identity` if not None, else `spec.campaign` / `None` / `False`.
- Produces: page payload `identity` and `campaign_csrf` (`campaign_routes.csrf_token(request)` when hosted, else `None`); `render_print_sheet(..., identity: dict | None = None)`.

- [ ] **Step 1: Failing tests:** `test_local_sheet_shows_local_player` (SSR contains `Player:` and `Local player`); `test_free_text_campaign_shown` (spec `campaign="Barrows"` → shown); `test_blank_campaign_row_present`; `test_hosted_sheet_shows_username`; `test_assigned_sheet_uses_campaign_name` (campaign name shown, spec.campaign not shown); `test_shared_print_shows_identity` (anonymous shared view contains username + campaign name); `test_archived_campaign_falls_back_to_free_text`.
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement.** `.metab`: always render `Player:` (plain text) and `Campaign:` rows before Rules (`.f`/`.k`/`.v` markup as today); assigned Campaign keeps `☞` link + "GM rules & grandfathered choices" line. Print header: `<p class="subtitle">Player: … · Campaign: …</p>`, dropping the Campaign part when empty.
- [ ] **Step 4: Run full suite + build** — PASS.
- [ ] **Step 5: Commit** `feat(sheet): Player and Campaign in the sheet header`.

### Task 5: Owner edits (character name, free-text campaign) + InlineEdit

**Files:**
- Create: `frontend/src/components/sheaf/InlineEdit.svelte`
- Modify: `aose/web/routes.py` (two routes, beside `notes/set`)
- Modify: `frontend/src/pages/sheet/RecordSheet.svelte` (name `h1`, Campaign row)
- Modify: relevant sheaf stylesheet under `aose/web/static/sheaf/` (follow `docs/STYLE-GUIDE.md`)
- Test: `tests/test_sheaf_sheet.py` (or `tests/test_web.py`)

**Interfaces:**
- Consumes: Task 4 `identity`, `campaign_identity`.
- Produces: `POST /character/{character_id}/name` (form `name`) — 400 if empty after strip or > 80; saves; 303 to the sheet. `POST /character/{character_id}/campaign` (form `campaign`) — ≤ 80, empty allowed; 409 "This character is in a campaign; its campaign name comes from there." when `campaign_identity` is not None; 303 to sheet.
- Produces: `InlineEdit.svelte` props `{ action: string, name: string, value: string, label: string, extra?: Record<string,string> }` — shows `value || '—'` as a `button.hot` with a ✎ glyph; click swaps to `<form method="post" action={action}>` with one `<input name={name} size="30" maxlength="80">` plus hidden inputs from `extra`, autofocus + select; Escape or blur-without-change restores the button. Submits through the app's normal form interception (no custom fetch).

- [ ] **Step 1: Failing tests:** `test_rename_character_keeps_url` (303 `Location` is the same `/character/<id>`; sheet shows new name); `test_rename_empty_rejected` (400, unchanged); `test_rename_too_long_rejected` (81 chars → 400); `test_set_free_text_campaign` (shown; empty clears); `test_free_text_campaign_rejected_when_assigned` (409).
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement** routes + component; `InlineEdit` for the character name (keep the drop-cap rendering when not editing) and for Campaign when `!identity.assigned`. Player is never editable.
- [ ] **Step 4: Run full suite + build** — PASS.
- [ ] **Step 5: Commit** `feat(sheet): rename character and edit campaign inline`.

### Task 6: Referee renames the campaign

**Files:**
- Modify: `aose/campaigns/service.py` (`rename`), `aose/web/campaign_routes.py` (POST route)
- Modify: `frontend/src/pages/campaigns/Roster.svelte` (heading InlineEdit for referee), `frontend/src/pages/sheet/RecordSheet.svelte` (Campaign InlineEdit when `identity.is_referee`)
- Test: `tests/test_campaigns.py`, `tests/test_campaign_routes.py`

**Interfaces:**
- Consumes: Task 4 `identity`, `campaign_csrf`; Task 5 `InlineEdit` (`extra` carries `csrf`, `next`).
- Produces: `CampaignService.rename(campaign_id, uid, name) -> dict` (referee only, `require_active`, `_text(name, 'Campaign name', 80)`, `_bump`); `POST /campaigns/{campaign_id}/name` (form `name`, `next`, CSRF via `CampaignRoute`) redirecting to `next` iff it matches `^/character/[A-Za-z0-9_-]{1,128}$`, else `/campaigns/{campaign_id}`.

- [ ] **Step 1: Failing tests:** `test_referee_renames_campaign`; `test_member_cannot_rename_campaign` (403); `test_rename_archived_campaign_409`; `test_rename_empty_400`; `test_rename_next_is_local_only` (`next=https://evil.example` → `/campaigns/<cid>`; `next=/character/<id>` honoured); `test_sheet_rename_round_trip` (from the sheet with `next` → sheet shows the new campaign name).
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement** service, route, roster heading edit, sheet Campaign edit for the referee (others see plain text + `☞`).
- [ ] **Step 4: Run full suite + build** — PASS.
- [ ] **Step 5: Commit** `feat(campaigns): referee renames the campaign`.

### Task 7: Verify in the browser, docs

**Files:**
- Modify: `docs/CHANGELOG.md` (top row), `docs/ARCHITECTURE.md` (persistence/sharing, auth/usernames, campaigns — in place), `AGENTS.md` (Storage shapes: hosted characters line — UUID id is the URL, no slug, `shared` flag, `usernames` table; first-login username step; the "No migrations" convention: hosted SQLite holds tester data, schema changes need an idempotent startup migration)

- [ ] **Step 1:** Start the app locally via a `.claude/launch.json` preview config. Check: header shows `Player: Local player` and Campaign; click-to-edit name/campaign works and the URL is unchanged after renaming; new character URL is 32-hex. Screenshot the header.
- [ ] **Step 2:** Update docs as listed.
- [ ] **Step 3:** Full suite PASS; commit `docs: stable ids, usernames and sheet identity`.
