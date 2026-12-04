# Stable character ids & editable sheet identity — design

Date: 2026-12-04 · Status: draft for approval

## Intent

1. The sheet header shows **Player** and **Campaign** (the c5 mockup placed them in the
   meta block, `docs/redesign/glowup/c5-scrolls.html:377-378`). In a campaign they are
   populated from the campaign; outside one Campaign is free text. Player is always the
   owner's permanent site-wide username (hosted) or "Local player" (local) — §F.
2. Names can be changed from the sheet:
   - the **character name** — always, by the owner;
   - the **campaign name** — by the campaign's referee;
   - the free-text Campaign — by the owner, when not in a campaign.
3. Character names are not unique (per owner or globally), so the URL must not derive from
   the name. Every character gets **one system-wide stable id**; that id is its only
   address — the owner's sheet and the public share link are the same URL.

## Goals / non-goals / anti-goals

- Goal: `/character/<id>` where `<id>` is a random, permanent, globally unique id; renaming
  never changes it.
- Goal: one address for sharing (user chose "A"): owner sees the editable sheet; anyone
  else sees the read-only sheet while sharing is on; otherwise nothing.
- Non-goal: per-viewer revocation. Turning sharing off and on again re-admits anyone who has
  the URL. Accepted trade-off.
- Non-goal: changing the campaign peer-view route (`/campaigns/<cid>/characters/<assignment>`)
  — it is a different, member-scoped projection. (Builder call; unchanged.)
- Goal: the live hosted database (testers) migrates in place on startup — see §E. Local JSON
  needs no migration (re-seed/re-import; AGENTS.md "No migrations").
- Anti-goal: a non-owner ever reaching a mutating route or the owner's repository
  (`request.state.characters_dir`) through the shared address.
- Anti-goal: name uniqueness checks on characters. Only usernames are unique (site-wide, §F).

## Approaches considered

- **Slug stays fixed on rename** — readable URL that drifts from the name. Rejected by user:
  wants no slug at all.
- **Re-slug on rename** — URL follows the name but breaks links and must move share tokens /
  files. Rejected.
- **Stable id, single address (chosen)** — drop slugs; the existing hosted UUID becomes the
  URL. Sharing becomes a flag on the character instead of a separate secret token.
- (Sharing sub-choice) **Stable id + separate revocable share token** — safer, two URLs.
  Rejected by user in favour of one address.

## Design

### A. Stable ids

- **Id format:** `uuid4().hex` (32 lowercase hex chars). Already the hosted `characters.id`;
  already matches `_CHARACTER_ID_RE`.
- **Hosted (`aose/characters/database.py`):** drop the `slug` column and
  `UNIQUE(owner_uid, slug)`. `HostedCharacters.row(id)` looks up
  `WHERE owner_uid = ? AND id = ?` — owner scoping is unchanged, so a non-owner's POST still
  404s. `loaded_revisions` / `loaded_identities` key by id (identity == id; keep the
  identity check in the middleware form-versioning, it is now trivially consistent).
  Add `shared INTEGER NOT NULL DEFAULT 0` to `characters`; drop the `public_shares` table.
- **Local JSON (`aose/characters/storage.py`):** file name is `<id>.json`. Remove `slugify`
  and `unique_character_id`; add `new_character_id() -> str` (uuid4 hex). Everything that
  created a slug (wizard finalize ×2, import at `routes.py:379`, retainer → character if any,
  example seeding) calls `new_character_id()` instead.
- **Examples:** `examples/*.json` seeding (`app.py:_bootstrap_characters`, hosted per-user
  seed) assigns a fresh id per seeded copy (hosted ids must be globally unique, so example
  ids cannot be fixed across users). Tests that hard-code `/character/thorin` etc. look the
  id up (e.g. a fixture returning the seeded id by name) instead.
- **Campaign service:** `assign(campaign_id, uid, slug)` → takes the id; `own_characters`
  returns `id` instead of `slug`; `ORDER BY ch.slug` → order by name (from spec) in Python.
  Roster/sheet links use the id.
- **Wizard finalize idempotency:** `hosted_finalizations` already stores the UUID; the
  "previous" branch returns it directly (the `slug IS NULL` deleted-check becomes a
  `LEFT JOIN … c.id IS NULL`).
- **Front end:** anything that builds `/character/${…}` already uses `character_id` from the
  payload — it now carries the id. Index cards link by id.

### B. Single-address sharing

- `POST /character/<id>/share/enable|disable` set/clear `characters.shared` (owner-scoped).
- `GET /character/<id>` (hosted, auth on):
  1. Signed in and the owner → the editable sheet (today's behaviour).
  2. Otherwise, if a character with that id exists **and** `shared = 1` → the read-only
     print render (`render_print_sheet(..., shared_view=True)`), `Cache-Control: private,
     no-store`, built from a loader that reads that one row by id without touching
     `request.state.characters_dir`.
  3. Otherwise: anonymous → redirect to `/login` (same as any protected page, so it reveals
     nothing); signed-in non-owner → the existing "This link is no longer available" 404.
- Middleware: `/character/<id>` GET (exactly that path, no sub-path) is allowed through
  without a session; every other `/character/...` path keeps requiring sign-in and the
  owner check. The shared branch lives in its own handler path so it can never return
  owner-workspace data.
- `/share/<token>` route and `aose/characters/shares.py` token machinery are removed. The
  Share popover shows the sheet's own URL with a copy button and the on/off toggle.
- Auth off (local): no sharing (unchanged — the share UI is hidden when
  `sharing_available` is false).

### C. Player & Campaign fields (revised 2026-12-04: Player = username)

- **Player is never free text.** Hosted: the owner's site-wide username (§F), always shown,
  never editable on the sheet. Local (auth off): the fixed placeholder **"Local player"**,
  not editable — no local edit flow.
- `CharacterSpec` gains only `campaign: str = ""` (free text, ≤ 80, stripped), exported
  with the character like the name.
- Sheet payload gains `identity`:
  - not assigned: `{assigned: False, player: <owner username | "Local player">,
    campaign: spec.campaign, campaign_id: None, is_referee: False}`;
  - assigned (hosted, active campaign): `{assigned: True, player: <owner username>,
    campaign: <campaign name>, campaign_id, is_referee}`. The free-text campaign stays stored
    underneath and reappears if the character is withdrawn or the campaign archived.
- The public shared view (print template) shows Player and Campaign from the same
  `identity` (user decision: acceptable to expose via the share link). The lookup is a
  read-only query by character id; it never touches the viewer's workspace. The owner's
  print view shows the same.
- Header (`RecordSheet.svelte` `.metab`): always render `Player:` and `Campaign:` rows above
  `Rules:`. Campaign keeps its `☞` link and the "GM rules" line when assigned.

### D. Renaming

Each editable value is a click-to-edit field: clicking shows a single-line `<input>` sized to
the field (~30ch, `maxlength` 80, same ink-on-parchment style as the XP grant input), Enter
submits, Escape cancels. Not the Notes textarea. Empty character/campaign name → 400;
empty free-text campaign is allowed (clears it).

| Value | Who | Route | Rule |
|---|---|---|---|
| Character name | owner | `POST /character/<id>/name` | non-empty, ≤ 80 |
| Free-text campaign | owner, not assigned | `POST /character/<id>/campaign` (`campaign`) | ≤ 80; 409 if assigned |
| Campaign name | referee | `POST /campaigns/<cid>/name` (CSRF) | non-empty, ≤ 80 (existing `_text`) |

- No per-campaign player names and no member rename: the username replaces them (§F).
- Campaign rename is also offered on the roster page. From the sheet it posts with a `next`
  param restricted to a local `/character/<id>` path.
- Campaign rename uses `require_active` (builder call). A character whose campaign is
  archived counts as unassigned (`_campaign_assignments` filters `status='active'`), so it
  shows and edits the free-text campaign.
- Renames bump the campaign revision (`_bump`); character name changes bump the character
  revision via the normal save path.

### F. Usernames (hosted only)

- Every signed-in user has one **username**: unique across the environment
  (case-insensitive), chosen once, **never changeable**. Email is never displayed.
- Rule: 3–24 characters, `^[A-Za-z0-9_-]{3,24}$`. Case is preserved for display; uniqueness
  compares case-insensitively. Taken → "That username is taken."
- Storage: new table `usernames(uid TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE
  NOCASE)` in `aose.sqlite3`. Insert-only; there is no update path.
- Gate: a signed-in user without a username is redirected (303) to `GET /welcome` from every
  non-public path (JSON/SPA requests get the same redirect). `/welcome`, `/logout`,
  `/static`, `/login*` are exempt. `POST /welcome` (`username`) inserts and redirects to `/`.
  A user who already has one visiting `/welcome` is redirected to `/`. Existing testers hit
  the gate on their next request.
- Campaigns: creating and joining no longer ask "Your name in this campaign". The
  `members.display_name` / `join_requests.display_name` columns stay as a denormalized copy
  of the username, written at insert from `usernames` (builder call — avoids rewriting every
  roster/award/receipt query). When a user sets their username, the same transaction
  rewrites `display_name` on all their existing `members` and `join_requests` rows. Past
  award receipts keep the name recorded at the time.
- Local mode: no usernames, no gate.

### E. Hosted database migration (user decision: migrate, don't wipe)

Schema is created with `CREATE TABLE IF NOT EXISTS`, so the new shape must be applied
explicitly. In `Database.__init__`, inside the existing startup transaction, detect the old
shape (`PRAGMA table_info(characters)` has `slug`) and:

1. create `characters_new(id PK, owner_uid, spec, revision, shared DEFAULT 0)`;
2. copy rows keeping `id`, `owner_uid`, `spec`, `revision`; set `shared = 1` where a
   `public_shares` row exists for the id;
3. drop `public_shares` and `characters`, rename `characters_new` → `characters`
   (with `PRAGMA foreign_keys=OFF` around the swap, `foreign_key_check` after, so
   `assignments` / `hosted_finalizations` references stay valid);
4. spec JSON gains `campaign` via the model default on next load — no rewrite needed.

Idempotent (no-op once `slug` is gone). Character ids are unchanged, so campaign
assignments survive; URLs change from `/character/<slug>` to `/character/<id>` once, and
old `/share/<token>` links stop working (shared characters stay shared at their new
address). Test: build an old-shape DB fixture, open `Database`, assert rows/shares/
assignments preserved. Deploy note in `docs/DEPLOYMENT.md`: the nightly backup runs first;
take a manual backup before deploying this version.

## Left to the builder

- Exact CSS for the inline edit field (follow `docs/STYLE-GUIDE.md`).
- Whether the click-to-edit is a shared Svelte component (recommended: one `InlineEdit`).
- Test fixture shape for looking up seeded example ids.

## Docs to update on landing

CHANGELOG row; ARCHITECTURE sections for persistence/sharing and campaigns; AGENTS.md
"Storage shapes" (hosted characters: UUID identity, no slug; sharing flag).
