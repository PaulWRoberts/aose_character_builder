# Stable Character IDs & Editable Sheet Identity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Address every character by one permanent random id (owner and public share use the same URL), and show/edit Character name, Player and Campaign on the sheet.

**Architecture:** Hosted `characters` drops `slug`; `id` (already a uuid4 hex) is the URL key, and a `shared` flag replaces the `public_shares` token table, migrated in place at startup. Local JSON files are named `<id>.json`. `CharacterSpec` gains free-text `player`/`campaign`; the sheet payload gets an `identity` block that prefers the live campaign values. Renames are small POST routes plus one Svelte `InlineEdit` component.

**Tech Stack:** Python 3.14, FastAPI, SQLite, Pydantic v2, Svelte 5, pytest.

**Spec:** `docs/superpowers/specs/2026-12-04-stable-ids-and-sheet-identity-design.md`

## Global Constraints

- New character ids: `uuid.uuid4().hex`. Storage still accepts any id matching `_CHARACTER_ID_RE` (`^[A-Za-z0-9_-]{1,128}$`) so tests may save fixed ids like `"thorin"`.
- URLs stay `/character/<id>` (singular).
- Name limits: every name/free-text field ≤ 80 chars after `strip()`. Character name, campaign name, member name must be non-empty; free-text player/campaign may be empty.
- Member name uniqueness: within one campaign, compared `strip().casefold()`; error 409 text **"Another member already uses that name."**
- Inline edit is a single-line `<input>` (`size="30"`, `maxlength="80"`), never a textarea; Enter submits, Escape cancels.
- Unknown / unshared / deleted share target text stays the existing `_GONE_HTML` page (404).
- Run tests with `.venv\Scripts\python.exe -m pytest tests/ -q` (ignore the trailing `pytest-current` PermissionError). Rebuild front end with `npm --prefix frontend run build`.

## Review Focus

1. **Signed-in non-owner hits a mutating route on someone else's id** → 404, never a write. (Task 2 test `test_non_owner_post_404`.)
2. **Anonymous GET of a shared character must never set or read `request.state.characters_dir`** and must render no forms. (Task 2 test `test_shared_view_has_no_forms`.)
3. **Migration on an old DB with assignments + shares + finalizations** keeps every row, FK-valid, and is a no-op on second open. (Task 2 `test_migrates_old_shape`.)
4. **Member renames to a name differing only in case/whitespace from another member** → 409; renaming to their *own* current name with different case → allowed. (Task 5.)
5. **`next` redirect param on campaign renames** only accepts a local `/character/<id>` path; anything else falls back to `/campaigns/<cid>`. (Task 5 `test_rename_next_is_local_only`.)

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

### Task 3: Player & Campaign on the sheet

**Files:**
- Modify: `aose/models/character.py` (`CharacterSpec`)
- Modify: `aose/campaigns/service.py` (new `campaign_identity`)
- Modify: `aose/web/routes.py` `character_sheet` (payload `identity`, `campaign_csrf`), print route
- Modify: `aose/web/print_render.py`, `aose/web/templates/sheet_print.html` (header line)
- Modify: `frontend/src/pages/sheet/RecordSheet.svelte` (`.metab` rows)
- Test: `tests/test_sheaf_sheet.py`, `tests/test_campaign_routes.py`, `tests/test_pdf.py` (print)

**Interfaces:**
- Produces: `CharacterSpec.player: str = ""`, `CharacterSpec.campaign: str = ""` (`Field(max_length=80)`).
- Produces: `campaign_identity(conn, character_id: str, viewer_uid: str | None) -> dict | None` in `aose/campaigns/service.py` — for an assignment in an **active** campaign returns `{"campaign_id", "campaign", "player", "is_referee"}` (`player` = the character owner's `members.display_name`; `is_referee` = `viewer_uid == referee_uid`), else `None`.
- Produces: `sheet_identity(request_or_db, character_id, spec, viewer_uid) -> dict` in `aose/web/routes.py`: `campaign_identity(...)` if not None (plus `"assigned": True`), else `{"assigned": False, "campaign_id": None, "campaign": spec.campaign, "player": spec.player, "is_referee": False}`. Auth off → always the free-text form.
- Produces: page payload `identity` (that dict) and `campaign_csrf` (from `campaign_routes.csrf_token(request)` when hosted, else `None`); `render_print_sheet(..., identity: dict | None = None)`.

- [ ] **Step 1: Failing tests.** `test_sheet_shows_free_text_player_campaign` (local: spec with `player="Paul"`, `campaign="Barrows"` → SSR HTML contains `Player:` … `Paul` and `Campaign:` … `Barrows`); `test_sheet_shows_empty_rows_when_blank` (both labels present with empty spec fields); `test_assigned_sheet_uses_campaign_values` (hosted campaign character: campaign name and the member's display name shown, free-text `player` on spec not shown); `test_shared_print_shows_identity` (anonymous shared view contains campaign name + member display name); `test_archived_campaign_falls_back_to_free_text`.
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement.** In `RecordSheet.svelte` `.metab`, before Rules: always render `Player:` and `Campaign:` rows (`.f` / `.k` / `.v` markup as today); assigned Campaign value keeps its `☞` link and the "GM rules & grandfathered choices" line. Print header: a `<p class="subtitle">Player: … · Campaign: …</p>` line, omitted entirely when both are empty.
- [ ] **Step 4: Run full suite + build** — PASS.
- [ ] **Step 5: Commit** `feat(sheet): Player and Campaign in the sheet header`.

### Task 4: Owner renames (character name, free text) + InlineEdit

**Files:**
- Create: `frontend/src/components/sheaf/InlineEdit.svelte`
- Modify: `aose/web/routes.py` (two routes, beside `notes/set`)
- Modify: `frontend/src/pages/sheet/RecordSheet.svelte` (name `h1`, Player/Campaign rows)
- Modify: relevant sheaf stylesheet under `aose/web/static/sheaf/` (follow `docs/STYLE-GUIDE.md`)
- Test: `tests/test_sheaf_sheet.py` (or `tests/test_web.py`)

**Interfaces:**
- Consumes: Task 3 `identity`.
- Produces: `POST /character/{character_id}/name` (form `name`) — 400 if empty after strip or > 80; saves; 303 to the sheet. `POST /character/{character_id}/identity` (forms `player`, `campaign`) — ≤ 80 each, empty allowed; 409 "This character is in a campaign; its player and campaign come from there." when `campaign_identity` is not None; 303 to sheet.
- Produces: `InlineEdit.svelte` props `{ action: string, name: string, value: string, label: string, extra?: Record<string,string> }` — renders the value as a `button.hot` showing `value || '—'` plus a ✎ glyph; click swaps to a `<form method="post" action={action}>` with one `<input name={name} size="30" maxlength="80">`, hidden inputs from `extra`, autofocus + select; Escape restores the button; blur without change restores. Submission goes through the app's normal form interception (no custom fetch).

- [ ] **Step 1: Failing tests:** `test_rename_character_keeps_url` (POST name → 303 `Location` is the same `/character/<id>`; sheet shows new name); `test_rename_empty_rejected` (400; name unchanged); `test_rename_too_long_rejected` (81 chars → 400); `test_set_free_text_identity` (POST player/campaign → shown on sheet; empty clears); `test_free_text_rejected_when_assigned` (409).
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement** routes and component; use `InlineEdit` for the character name (wrapping the `h1` text, keeping the drop-cap `<span>` rendering when not editing), and for Player/Campaign when `!identity.assigned`.
- [ ] **Step 4: Run full suite + build** — PASS.
- [ ] **Step 5: Commit** `feat(sheet): rename character and edit player/campaign inline`.

### Task 5: Campaign renames (referee: campaign; member: own name)

**Files:**
- Modify: `aose/campaigns/service.py` (`rename`, `rename_member`, uniqueness helper, `review_join`)
- Modify: `aose/web/campaign_routes.py` (two POST routes)
- Modify: `frontend/src/pages/campaigns/Roster.svelte` (two inline forms)
- Modify: `frontend/src/pages/sheet/RecordSheet.svelte` (InlineEdit for assigned rows)
- Test: `tests/test_campaigns.py`, `tests/test_campaign_routes.py`

**Interfaces:**
- Consumes: Task 3 `identity`, `campaign_csrf`; Task 4 `InlineEdit` (`extra` carries `csrf` and `next`).
- Produces: `CampaignService.rename(campaign_id, uid, name) -> dict` (referee only, `require_active`, `_text(name,'Campaign name',80)`, `_bump`); `CampaignService.rename_member(campaign_id, uid, display_name) -> dict` (member only, `require_active`, `_text(...,'Display name',80)`, uniqueness vs. *other* members, `_bump`); private `_name_taken(conn, campaign_id, display_name, except_uid=None) -> bool` (casefold compare). `review_join(approve=True)` raises `CampaignError(409, "A member already uses that name.")` when `_name_taken`, leaving the request pending.
- Produces: `POST /campaigns/{campaign_id}/name` (form `name`, `next`) and `POST /campaigns/{campaign_id}/members/me/name` (form `display_name`, `next`); both CSRF-checked by `CampaignRoute`; redirect to `next` iff it matches `^/character/[A-Za-z0-9_-]{1,128}$`, else `/campaigns/{campaign_id}`.

- [ ] **Step 1: Failing tests:** `test_referee_renames_campaign`; `test_member_cannot_rename_campaign` (403); `test_member_renames_self`; `test_member_name_unique_casefold` (" alice " vs "Alice" → 409 with exact text); `test_member_may_recase_own_name` ("alice" → "Alice" OK); `test_approve_join_with_taken_name_409_pending`; `test_rename_archived_campaign_409`; `test_rename_next_is_local_only` (`next=https://evil.example` → redirect to `/campaigns/<cid>`; `next=/character/<id>` honoured); `test_sheet_rename_round_trip` (POST from sheet with `next` → the sheet shows the new campaign/player name).
- [ ] **Step 2: Run** — FAIL.
- [ ] **Step 3: Implement** service + routes. Roster: referee sees an `InlineEdit` on the campaign heading; each member sees an `InlineEdit` on their own row in Members. Sheet: when `identity.assigned`, Player is an `InlineEdit` (→ `/campaigns/{id}/members/me/name`) — only if the viewer owns the character, which is always true on the editable sheet; Campaign is an `InlineEdit` only when `identity.is_referee`, otherwise plain text with the `☞` link.
- [ ] **Step 4: Run full suite + build** — PASS.
- [ ] **Step 5: Commit** `feat(campaigns): rename campaign and member names, unique per campaign`.

### Task 6: Verify in the browser, docs

**Files:**
- Modify: `docs/CHANGELOG.md` (top row), `docs/ARCHITECTURE.md` (persistence/sharing + campaigns sections, in place), `AGENTS.md` (Storage shapes: hosted characters line — UUID id is the URL, no slug, `shared` flag; and the "No migrations" convention: hosted SQLite holds tester data, schema changes need an idempotent startup migration)

- [ ] **Step 1:** Start the app locally (`.venv\Scripts\python.exe -m uvicorn aose.web.app:app --reload` via a `.claude/launch.json` preview config). Check: sheet header shows Player/Campaign; click-to-edit name/player/campaign works and the URL is unchanged after renaming; new character URL is 32-hex. Screenshot the header.
- [ ] **Step 2:** Update docs as listed.
- [ ] **Step 3:** Full suite PASS; commit `docs: stable ids and sheet identity`.
