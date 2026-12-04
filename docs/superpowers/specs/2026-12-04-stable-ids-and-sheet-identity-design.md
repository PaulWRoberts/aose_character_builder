# Stable character ids & editable sheet identity — design

Date: 2026-12-04 · Status: draft for approval

## Intent

1. The sheet header shows **Player** and **Campaign** (the c5 mockup placed them in the
   meta block, `docs/redesign/glowup/c5-scrolls.html:377-378`). In a campaign they are
   populated from the campaign; outside one they are free text you fill in on the sheet.
2. Names can be changed from the sheet:
   - the **character name** — always, by the owner;
   - the **campaign name** — by the campaign's referee;
   - **your player name in a campaign** — by that member, unique within the campaign;
   - the free-text Player / Campaign — by the owner, when not in a campaign.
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
- Anti-goal: name uniqueness checks on characters. Only the campaign player name is unique.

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

### C. Player & Campaign fields

- `CharacterSpec` gains `player: str = ""` and `campaign: str = ""` (free text, max 80,
  stripped). They are exported with the character like the name.
- Sheet payload gains `identity`:
  - not assigned: `{player: spec.player, campaign: spec.campaign, campaign_id: None,
    is_referee: False}`;
  - assigned (hosted): `{player: <member display_name>, campaign: <campaign name>,
    campaign_id, is_referee}`. The free-text values stay stored underneath and reappear if
    the character is withdrawn.
- The public shared view (print template) also shows Player and Campaign, using the same
  `identity` — for an assigned character that is the campaign name and the member's
  campaign display name (user decision: acceptable to expose via the share link). The
  lookup is a read-only query by character id; it never touches the viewer's workspace.
  The owner's print view shows the same.
- Header (`RecordSheet.svelte` `.metab`): always render `Player:` and `Campaign:` rows above
  `Rules:`. Campaign keeps its `☞` link to the campaign and the "GM rules" line when assigned.

### D. Renaming

Each editable value is a click-to-edit field: clicking shows a single-line `<input>` sized to
the field (~30ch, `maxlength` 80, same ink-on-parchment style as the XP grant input), Enter
submits, Escape cancels. Not the Notes textarea. Empty submit for the character name is
rejected (400); empty free-text is allowed (clears it).

| Value | Who | Route | Rule |
|---|---|---|---|
| Character name | owner | `POST /character/<id>/name` | non-empty, ≤ 80 |
| Free-text player / campaign | owner, not assigned | `POST /character/<id>/identity` (`player`, `campaign`) | ≤ 80; 409 if assigned |
| Campaign name | referee | `POST /campaigns/<cid>/name` (CSRF) | non-empty, ≤ 80 (existing `_text`) |
| My player name in campaign | that member | `POST /campaigns/<cid>/members/me/name` (CSRF) | non-empty, ≤ 80, unique in campaign case-insensitively (trimmed) → 409 "Another member already uses that name" |

- The campaign renames are also offered on the campaign roster page (referee: campaign name;
  everyone: own name) so they are not sheet-only.
- From the sheet, the campaign rename forms post to the campaign routes and redirect back to
  the sheet (`next` param restricted to a local `/character/<id>` path).
- Uniqueness is also enforced at campaign create (trivially) and when a join request is
  **approved**: if the requested name collides with an existing member, approval returns
  409 "A member already uses that name" and the request stays pending (builder call; the
  referee can decline it and the player re-requests). Existing duplicates are not touched.
- Campaign renames use `require_active` like other campaign actions (builder call). A
  character whose campaign is archived already counts as unassigned on the sheet
  (`_campaign_assignments` filters `status='active'`), so it shows and edits the free text.
- Renames bump the campaign revision (`_bump`) so open campaign pages refresh; character
  name changes bump the character revision via the normal save path.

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
4. spec JSON gains `player`/`campaign` via model defaults on next load — no rewrite needed.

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
