# Character sharing (read-only links) — design

**Date:** 2026-08-03
**Status:** approved, ready for planning

## Goal

Let a user hand someone else a read-only view of one of their characters — a GM,
another player, a Discord channel — without giving that person any ability to
change it, and without requiring them to have an account.

Two guarantees, stated as the user framed them:

1. Folks can allow others to view their character.
2. Only the owner of a character can make changes to it.

## Current state

Guarantee 2 already holds, and holds structurally rather than by check.

`WorkspaceAuthMiddleware` resolves `users/<uid>/characters` from `session["uid"]`
and puts it on `request.state.characters_dir`. Every route — all ~100 mutating
POSTs in `aose/web/routes.py`, plus the wizard and settings routers — reads and
writes through that value. No route anywhere accepts an owner or uid parameter,
so `character_id` is only ever a filename inside the caller's own directory.
Cross-user writes are not blocked; they are unreachable.
`tests/test_auth_flow.py::test_two_users_have_isolated_workspaces` pins this.

Guarantee 1 does not exist at all. There is no route, no storage field, and no UI
by which one user can see another's character. This design builds it.

One pre-existing gap, relevant because this work makes it load-bearing:
`safe_uid()` guards the uid, but `character_id` is interpolated straight into a
path in `aose/characters/storage.py` (`characters_dir / f"{character_id}.json"`)
with no validation. It is a single path segment and traversal is very likely
unreachable today, but nothing pins it.

## Decisions

| Question | Decision |
|---|---|
| How is a viewer identified? | Unlisted secret link. No sign-in, no whitelist entry. Possession of the link is the permission. |
| What does a viewer see? | The existing print view (`sheet_print.html`) initially. A read-only parchment sheet is a later, separate spec. |
| Link lifecycle | One link per character. Enable mints, disable revokes. No expiry, no per-recipient links. |
| Token storage | Central registry file, `token → {uid, character_id}`. Share state stays out of `CharacterSpec`. |
| Auth off | Sharing is inert. No control rendered, `/share/{token}` 404s. |

### Why the print view first

`sheet_print.html` contains zero `<form>` elements and zero `href` attributes —
verified. A viewer therefore has no control to press and no link back into the
app. Read-only is enforced by rendering a template that structurally has no
mutation affordances, not by hiding buttons on one that does.

The full parchment sheet (`sheet.html` plus its ~8 partials) is dense with
mutating forms. Making it read-only means threading a flag through every partial
and trusting that no future partial forgets it. That is worth doing, but it is a
separate piece of work with its own risk, and it should not gate shipping
sharing. The cost of deferring: a shared view omits the interactive drawers
(inventory, spell detail) and is print-styled rather than parchment.

### Why a central registry rather than a field on the character

Putting `share_token` on `CharacterSpec` would mean resolving a link globs every
`users/*/characters/*.json`, and — the disqualifying part — the token lands in
exported JSON. Mailing someone your character file would hand them a live share
link. A signed stateless token avoids storage until you need revocation, which
forces per-character server state back in anyway, plus a signing dependency.

The registry keeps the sharing subsystem entirely outside the character data
model, which matters because character files are already load-bearing for
export/import.

## Components

Two new modules, following the existing split (persistence in
`aose/characters/`, routes in `aose/web/`).

### `aose/characters/shares.py`

The registry. Pure functions over one JSON file; no FastAPI import.

- `mint(registry_path, uid, character_id) -> str` — returns the existing token if
  one exists, else creates one. Idempotent.
- `revoke(registry_path, uid, character_id) -> None`
- `resolve(registry_path, token) -> ShareTarget | None` — `ShareTarget` is a
  frozen dataclass of `(uid, character_id)`.
- `token_for(registry_path, uid, character_id) -> str | None` — powers the owner
  UI on a single sheet.
- `shared_character_ids(registry_path, uid) -> frozenset[str]` — one file read
  for a whole index page, rather than one `token_for` call per character.
- `drop_token(registry_path, token) -> None` — removes one entry by token rather
  than by owner. Needed for the self-heal path, where all that is known is the
  token that just failed to resolve.

Character deletion reuses `revoke`; it needs no separate function.

File location: `state_dir() / "shares.json"`, so it rides the existing
`AOSE_STATE_DIR` volume and the nightly backup with no change to either.

Shape:

```json
{
  "shares": {
    "<token>": { "uid": "...", "character_id": "..." }
  }
}
```

Token: `secrets.token_urlsafe(32)` — 256 bits of entropy.

Writes go through temp file + `os.replace`, unlike `settings.py`'s plain
`write_text`. This is the only file shared across all users; a crash mid-write
must not corrupt everyone's shares. The read-modify-write sequence stays
synchronous with no `await` between read and write, so concurrent handlers in a
single-process event loop cannot interleave.

### `aose/web/share_routes.py`

- `GET /share/{token}` — public. Resolves, renders, or 404s.
- `POST /character/{character_id}/share/enable` — owner-scoped, redirects back to
  the sheet.
- `POST /character/{character_id}/share/disable` — owner-scoped, redirects back.

The two POSTs are ordinary workspace routes: they take no uid, and they derive
the owner from the session exactly as every other mutating route does.

Router registration is conditional on `auth_config is not None`, mirroring how
`auth_router` is already registered in `create_app`.

## The mutation invariant

The rule this feature must not break, stated so tests can enforce it:

> **No route that writes may take an owner or uid parameter.** Writes resolve
> storage exclusively through `request.state.characters_dir`.

Sharing adds exactly one route that reads outside the caller's workspace,
`GET /share/{token}`. It is GET-only. It resolves the owner's path into a local
variable and passes it directly to `load_character` — it never assigns to
`request.state.characters_dir`, so no downstream code can be tricked into
treating the owner's directory as the caller's workspace.

### Path safety

The registry is a file on disk, and its contents feed a filesystem path.
Treat it as untrusted input:

- `safe_uid()` applied to the uid read *out of* the registry, not only to the uid
  read out of the session.
- A new `safe_character_id()` defined in `aose/characters/storage.py` alongside
  `slugify`, and applied in that module's path builders. This closes the
  pre-existing gap noted above, and makes the registry path safe by the same
  mechanism.

  It goes in `storage.py` rather than next to `safe_uid` in
  `aose/web/auth/identity.py` deliberately: `aose/characters/` must not import
  from `aose/web/`, and character ids are a storage concern that exists with auth
  off too. `safe_uid` stays where it is — uids only exist when auth is on.

### Public-path exposure

`/share` is added to `_PUBLIC_PREFIXES` in `aose/web/auth/middleware.py`. The
existing match is `path == p or path.startswith(p + "/")`, which exposes `/share`
and `/share/<token>` and nothing else.

With auth on and a public path, the middleware already skips workspace
resolution entirely (the existing behaviour for `/login`). The share handler
therefore runs with no `request.state.characters_dir` set at all, which is
correct — an anonymous viewer has no workspace.

### Crawling

Already covered and needs no new work: `SecurityHeadersMiddleware` stamps
`X-Robots-Tag: noindex, nofollow, noarchive, nosnippet` on every response, and
`/robots.txt` disallows everything.

## Lifecycle

- **Mint is idempotent.** Enabling an already-shared character returns the
  existing token, so re-clicking Share never churns a URL already sent to
  someone.
- **Disable deletes the entry.** The old URL 404s immediately. Re-enabling mints
  a fresh token; the old one stays dead.
- **Delete cleans up.** `character_delete` calls `drop_character`.
- **Stale entries self-heal.** A share whose target file is missing resolves to a
  404 and drops itself, covering any path where delete and revoke diverge.

## UI

**Owner's sheet.** A Share control in the sheet actions. Not shared → a "Share
read-only link" button posting to `.../share/enable`. Shared → the URL with a
copy button, and a "Stop sharing" button posting to `.../share/disable`.

**Index.** A badge on characters that currently have a live link, so "which of
mine are exposed?" is answerable at a glance. `_character_summaries` gains a
`shared: bool` per entry.

**Viewer page.** `sheet_print.html` rendered with `auto_print=False` — no print
dialog ambushing someone who opens a link — plus a banner marking it a read-only
shared view. The banner is the only addition to that template, and it must not
introduce a link or a form.

Both owner-side controls render only when auth is on.

## Error handling

- Unknown, revoked, or stale token → a generic 404 page reading "This link is no
  longer available". No distinction between "never existed" and "revoked", so
  probing cannot confirm a guess.
- Missing registry file → treated as empty.
- Corrupt registry file → treated as empty, logged at warning. A broken sharing
  subsystem must never 500 an owner's own sheet.

## Testing

**Registry unit tests** (`tests/test_shares.py`): mint idempotence, revoke,
resolve unknown token, resolve after the target character is deleted, missing
file, corrupt file.

**Route tests** (`tests/test_share_routes.py`, reusing the fake-verifier harness
from `test_auth_flow.py`):

- Owner enables → an *unauthenticated* client successfully GETs the link.
- Owner disables → the same link 404s.
- A second signed-in user still cannot GET or POST the owner's
  `/character/<cid>` (extends the existing isolation test).

**Structural read-only test:** assert the shared response body contains no
`<form` and no `action=`. This is the test that catches a future change swapping
in the real sheet and silently handing viewers write controls.

**Path-safety tests:** `../` in `character_id` is rejected by `storage.py`, and a
registry entry with a traversal `uid` is rejected at resolve time.

**Auth-off tests:** `/share/<anything>` 404s, and no Share control renders on the
sheet or index.

## Out of scope

- A read-only render of the full parchment sheet — separate spec, later.
- Per-recipient links, link labels, expiry dates.
- Sharing anything other than a character (drafts, settings).
- Any form of collaborative or delegated editing.
- Sharing when auth is off.
