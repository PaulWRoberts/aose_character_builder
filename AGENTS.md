# AOSE Character Builder — agent notes

Python + FastAPI character builder for Advanced Old-School Essentials, with a
Svelte 5 front end (no page reloads). Pydantic v2 models, YAML data.
Local-only single-user by default; opt-in hosted multi-user via `AOSE_AUTH=1` (GCIP Google sign-in,
per-user workspaces). Every route still mutates by URL: pages return a JSON
payload to the Svelte app (or an HTML shell embedding it), POSTs still 303.

**Doing any sheet/UI work?** Read `docs/STYLE-GUIDE.md` first — the sheaf design
system (parchment sheets on a desk; stylesheets under `aose/web/static/sheaf/`;
frozen reference `docs/redesign/glowup/c5-scrolls.html`) plus hard-won invariants
(closed-overlay `pointer-events`, overlays outside the transformed stage, font
coverage, `no-cache` static).

**Working on a subsystem?** Read [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) —
the living design of every subsystem (the modifier pipeline, magic items, spells,
encumbrance, etc.), where each lives, and its invariants. This file is just the
quick orientation. [`docs/CHANGELOG.md`](docs/CHANGELOG.md) is the dated landing
ledger; full per-feature designs are in `docs/superpowers/{specs,plans}/`.

**Landing a feature?** Keep the docs current, and keep them lean:
- Add a one-line row to the top of `docs/CHANGELOG.md` (date, feature, branch,
  spec/plan slug). Full prose belongs in the spec/plan, not here.
- Update the relevant subsystem section in `docs/ARCHITECTURE.md` in place (edit
  the existing topic — don't append a dated entry). Add a section only for a
  genuinely new subsystem.
- Touch `AGENTS.md` only if orientation changed (a new top-level dir, a wizard
  step, a storage shape). Do **not** add per-feature "Current state" notes here —
  that is what bloated this file before.

## Running

Build the front end once (and after editing `frontend/src/`; `run watch` rebuilds
on save):

```powershell
npm --prefix frontend install
```

```powershell
npm --prefix frontend run build
```

```powershell
.venv\Scripts\python.exe -m uvicorn aose.web.app:app --reload
```

`uvicorn` bare won't work — the venv isn't auto-activated. The built bundle
(`aose/web/static/app/`) is gitignored; without it pages show a "not built" notice.

**Hosted-only pages (campaigns, sharing, usernames) need signed-in mode.** Don't
test a copy of the page — run the real thing with dev sign-in (`preview_start`
name `aose-app-auth`, or the command below). It uses a throwaway `.devstate/`
and seeds "Dev Campaign" (`Referee` GM, `Player` member with a character,
`Player2` pending). Sign in by visiting `/dev/login?as=Referee` (any 3–24 char
name works). Tabs share cookies per host, so to be two users at once use
`http://referee.localhost:8139/...` and `http://player.localhost:8139/...`.
`--reset` re-seeds.

```powershell
.venv\Scripts\python.exe -m aose.devserver --reset
```

## Tests

```powershell
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
```

`-n auto` (pytest-xdist, in the `dev` extra) spreads the suite over every core;
drop it when running a single test. Tests never touch the real state root:
`tests/conftest.py` points `AOSE_STATE_DIR` at a temp dir per process.

The trailing PermissionError on `pytest-current` is a known Windows-tempdir
quirk in pytest 9; ignore it. Tests need Node/npm: `tests/conftest.py` sets
`AOSE_SSR=1` so page HTML is the real Svelte markup, rebuilding the bundle when
`frontend/src/` is newer.

## Layout

| Path | What it holds |
|---|---|
| `aose/models/` | Pydantic v2 models (CharacterSpec, RuleSet, Race, CharClass, Item discriminated union, ProficiencyConfig) |
| `aose/data/loader.py` | `GameData.load(data_dir)` — single side-effecting entry; `items` is a flat dict keyed by id |
| `aose/engine/` | Pure, cycle-free derivations: `ability_mods`, `armor_class`, `attack_bonus`, `saves`, `hp`, `dice`, `proficiency`, `leveling`, `attacks`, `equip`, `shop`, `encumbrance`, `magic`, `features`, `currency`, `valuables`, `ammo`, `enchant`, `spells`, `spell_sources`, `secondary_skills`, `sources`, `monster_stats`, `companions`, `quick_equipment`, `retainers`, `storage` |
| `aose/sheet/view.py` | `build_sheet(spec, data) -> CharacterSheet` — assembles every derivation for the live sheet |
| `aose/characters/` | Persistence: `storage.py` (local JSON / hosted repository), `database.py` (SQLite unit of work), `drafts.py`, `settings.py` |
| `aose/campaigns/` | Hosted membership/lifecycle, GM policy and grandfathering/content admission, private projections, transactional HP/awards, receipts and reversal |
| `aose/web/` | FastAPI routes (`routes.py`, `wizard.py`, `settings_routes.py`, `campaign_routes.py`), `spa.py` (page payload/shell negotiation), `ssr.py` (test-time Node SSR); Jinja only for print/share sheet and login |
| `frontend/` | Svelte 5 + Vite app: `src/pages/` (one component per page, `registry.js`), `src/components/`, `src/lib/` (request cycle, overlays). Builds to `aose/web/static/app/` |
| `aose/web/auth/` | Auth package: `AuthConfig`, `WorkspaceAuthMiddleware`, `Whitelist`, verifier (Firebase+fake), workspace resolver, login/logout routes |
| `data/` | YAML game data: `races/`, `classes/`, `equipment/` (weapons, armor, adventuring_gear, ...), `spells/`, `spell_lists.yaml`, `enchantments.yaml`, `sources.yaml`, `languages.yaml`, `secondary_skills.yaml` |
| `deploy/` | Deployment assets: `Caddyfile` (bundled proxy profile), `caddy-site.example` (snippet for an existing host proxy), `backup.sh`, and the gitignored `data/` state volume |

The engine import DAG is roughly `models → loader → magic → features →
{armor_class, saves, attacks}`. Keep it acyclic. See `docs/ARCHITECTURE.md` for
the full picture.

## Wizard flow

Per-character ruleset gates which steps run:
`rules → abilities → [race] → class → alignment → [skill] → [proficiencies] → hp → [spells] → equipment → review`

Steps in `[brackets]` are gated by an optional rule (or, for `spells`, a cached
`draft["spellcasting"]` flag). `_wizard_steps(draft)` builds the list per-draft
from the snapshot ruleset. The breadcrumb shows completed steps as
back-navigation links (or a 🔒 when a roll has locked an earlier step).

Hosted campaign characters start from a CSRF-protected campaign action. Their
draft stores campaign ID + policy revision, inherits GM rules, and skips the
editable rules step. Each load rechecks membership/policy; finalization creates
the character and private assignment atomically. Existing/imported characters
cannot join. Policy changes grandfather necessary existing choices via
server-owned assignment overrides and original equipment IDs; canonical policy
still gates new choices/acquisitions. Withdrawal is a confirmed danger action.

## Storage shapes

- `items: list[ItemInstance]` — unified flat list replacing `inventory`/`stashed`/
  `equipped`/`ammo`/`enchanted`. Each `ItemInstance` carries:
  - `instance_id: str` (uuid4 hex, required — no default)
  - `catalog_id: str` — references `GameData.items`
  - `location: StorageLocation` (default `carried`); `kind ∈ {carried, stashed, animal, vehicle, container}`
  - `equip: str | None` — `"armor"`, `"main_hand"`, or `"off_hand"` when worn/wielded
  - `count: int` — stack size (stackable items auto-merge on buy/add)
  - `enchantment_id: str | None` — non-None makes it an enchanted item
  - `loaded_ammo_id: str | None` — ranged weapon with loaded ammo
- Off-hand weapon requires `two_weapon_fighting` rule + `two_weapon_eligible` +
  `off_hand_eligible`; total hand cost (via `hand_cost`) ≤ 2
- `magic_items: list[MagicItemInstance]` / `spell_sources: list[SpellSource]` — each
  carries `location: StorageLocation` (default Carried); movement goes through
  `storage.move_thing` + `POST /inventory/move`. Cast/decipher/copy on spell sources
  require `location.kind == "carried"`.
- `coins`: `list[CoinStack]` — each `CoinStack(denom, count, location: StorageLocation)`
  is at most one stack per `(denom, location)`; replaces five int fields
  `gold/platinum/electrum/silver/copper`. `StorageLocation(kind, id)` where
  `kind ∈ {"carried","stashed","animal","vehicle","container"}`. Shop spends only Carried coins (lowest-first).
- `gems: list[GemStack]` / `jewellery: list[JewelleryPiece]` — each carry a
  `location: StorageLocation` (default Carried). Encumbrance counts only Carried.
- `animals`: `list[AnimalInstance]` / `vehicles`: `list[VehicleInstance]` — per-instance
  roster entries; each is a storage carrier with its own load capacity, never counted toward
  PC encumbrance; `ContainerInstance.location: StorageLocation` (carried/stashed/animal/vehicle,
  never container) puts a container at a location; old `state`+`location`+`location_id`
  shape is coerced on load
- `retainers`: `list[Retainer]` — each wraps a full `CharacterSpec` (the NPC) plus
  `id` (uuid4 hex), `loyalty: int`, `role: str`; `Retainer` is defined after `CharacterSpec`
  with `model_rebuild()` to resolve the forward reference; retainer spec's own `retainers`
  is always empty (no nesting)
- `feature_choices`: `dict[str, list[str]]` — group id → chosen option ids (CC3 pick/roll)
- `innate_uses`: `dict[str, int]` — daily-use ability id → uses spent today (reset on rest)
- `RuleSet.disabled_content`: `list[str]` — `"{source_id}:{category}"` keys for disabled
  content categories (`classes`, `equipment`, `magic_items`); Classic source never added
- Hosted characters (auth-on): `aose.sqlite3` `characters(id, owner_uid, spec, revision, shared)` — the uuid4-hex `id` is the permanent URL key (`/character/<id>`, no slug; local files are `<id>.json`); `shared` is the read-only-sharing flag (no tokens). A `usernames` table holds each user's immutable site-wide username, chosen at `/welcome` on first sign-in. `HostedCharacters(database, uid)` is the owner-scoped handle accepted by storage helpers; hosted POSTs share a transaction and owner character forms carry id + revision. Campaign membership stays outside `CharacterSpec` and exports. Drafts/settings remain under `users/<uid>/`; examples seed once per user in SQLite. Auth off → global JSON dirs unchanged.
- `AOSE_STATE_DIR` (see `aose/paths.py`) relocates every mutable path —
  `characters/`, `drafts/`, `settings.json`, `users/`, `whitelist.txt`, `aose.sqlite3` — under a
  single root. Unset it defaults to the project root, so local dev is unchanged;
  the container sets it to `/data`. `data/` and `examples/` are read-only and
  stay in the source tree. See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).

## Settings vs per-character ruleset

`/settings` (global, in `settings.json` at project root, gitignored) is the
*default* for new drafts. The wizard's first step `/rules` is a per-character
override. Changing a rule mid-wizard applies targeted downstream clears
(`_apply_rule_changes` in `wizard.py`). Every flag in `RuleSet` is integrated
end-to-end; the settings page never renders a "pending" badge (a regression
test guards this).

Campaign-bound drafts use the GM's campaign policy instead of personal defaults
and do not expose the `/rules` override. Only the GM can update that policy.

## Conventions

- **Migrations** — local JSON/spec shapes need no migration shims (change the
  shape, update example data and tests). The hosted SQLite DB holds tester
  data, so schema changes need an idempotent startup migration (see
  `_migrate_characters` in `aose/characters/database.py`).
- **Verify rules against the Rules** before encoding AOSE mechanics (ensure you
  have the PDF or exerpts from the PDF in Markdown - if rules are being added
  without either prompt the user for this).
- **Data, not code** — class/race bonuses are `GrantedModifier` data; no engine
  module references any class or race id.

See `docs/ARCHITECTURE.md` for the longer architectural narrative.
