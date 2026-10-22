# Campaign management — design and implementation

Date: 2026-10-20. Updated 2026-10-22 during implementation.

Implementation includes the campaign policy amendment below, which takes
precedence over the original investigation where they differ. Validation and
completion evidence are recorded in the implementation plan.

## Confirmed campaign policy and creation requirements (2026-10-21)

The GM controls the campaign's optional rules and available content. A player
cannot override those choices for a campaign character. Characters are created
for a campaign through a campaign-bound wizard; completed or imported standalone
characters cannot be assigned afterward. This supersedes the assignment workflow
and per-character optional-rule freedom described in the original investigation.

The GM may change policy after characters exist. New characters and future
optional choices and acquisitions use current policy. Existing class/race/feature/spell/item choices are
grandfathered when the new policy would invalidate them: retain the owned choices
and necessary compatibility settings rather than erase or rebuild a character.
An established grandfathered class retains ordinary class progression, including
its normal spell list; this does not reopen optional talents, proficiencies,
cantrips, equipment, or physical spell documents disabled by current policy.
Grandfathered exceptions are derived and stored by the server, not editable by
players. Mechanical/display settings that do not invalidate existing choices
apply normally. Policy changes and affected character revisions commit together,
invalidating stale award previews and owner forms. A draft started under an older
policy must restart under the current policy before completion.

An owner can always withdraw a character without GM permission. Withdrawal is a
danger action with an explicit confirmation explaining the loss of campaign
access and that the character cannot be re-added. The character keeps its saved
state and effective rules as an independent character. Campaign membership can
remain for the owner's other characters. Leaving the campaign withdraws all of
that member's characters through the same confirmed danger flow.

## Intent and confirmed requirements

Support a referee running a party, especially distributing items, treasure, and
experience. A user continues to own multiple characters. Each character belongs
to zero or one campaign; one user's characters can belong to different campaigns.
Campaign membership never transfers character ownership.

Confirmed in discussion:

- Referees can see all characters assigned to their campaign, manage their
  health, and award items, currency, and XP to individuals or the party.
- Each player chooses whether to share **each character** with other players.
- Start with one referee per campaign, with a way to hand over that role.
- No existing hosted character data or public share links need preserving;
  a fresh hosted store is acceptable.
- Items, treasure, and XP are the central during-play workflow. Other features
  below are recommendations, not additional requirements attributed to the user.

## Recommended scope and product defaults

Ship campaign membership, character assignment, optional peer viewing, referee
HP controls, award previews, and a durable activity history. Include recipient
selection so an absent character need not receive an award. Session labels are
optional text on awards; a full session/calendar subsystem is unnecessary.

Defaults adopted for implementation:

- Campaigns are an authenticated, hosted feature (`AOSE_AUTH=1`). Local mode
  retains its existing single-user behavior. Local campaign organization is a
  separate possible addition, not simulated multiple user identities.
- Any signed-in user can create a campaign and becomes its referee. A user can
  referee several campaigns and play in others, including their own campaign.
- Character owners retain existing editing rights, including XP and inventory,
  except that campaign rules/content and grandfathered exceptions are GM-controlled.
  Campaigns grant referee authority; they do not introduce an anti-cheating or
  referee-only editing mode.
- Peer sharing is off when a character joins. The choice belongs to the
  character's assignment and resets when it leaves or changes campaigns.
- Personal character notes stay private to the owner. Referees see all assigned
  character sheets, including inventory and spells, but not personal notes.
  This is a proposed privacy boundary, not a confirmed exception from the user.
- No automatic treasure-to-XP conversion, automatic level-up, retainer awards,
  unidentified-item system, party bank, item transfers between players,
  initiative tracker, maps, encounter builder, or chat in this first release.
- Referee awards are grants, not purchases: they do not debit a shop balance or
  a campaign treasury. Existing character rules and content gates still apply.

## Investigation: what already exists

| Area | Existing implementation | Consequence for campaigns |
|---|---|---|
| Ownership | `aose/web/auth/workspace.py` resolves `users/<uid>/characters/` | Owner identity must remain distinct from campaign membership. |
| Character identity | `aose/characters/storage.py` uses owner-local filename slugs | `thorin` is not globally unique. References need owner plus slug, or a new immutable internal ID. |
| Cross-user reads | `aose/web/share_routes.py` resolves an unlisted token and renders a form-free print sheet | Useful rendering precedent; public possession-based sharing is not campaign authorization. |
| Writes | `aose/web/routes.py` loads and saves the entire owner's character JSON | New cross-user writes need explicit capabilities; swapping request workspace paths is unsafe. |
| Persistence | `save_character` truncates/writes JSON; no revision check or multi-character transaction | Concurrent owner/referee updates and party awards require a stronger write boundary. |
| HP | `aose/engine/hp.py` derives current HP from `damage_taken` | Reuse damage/heal/set helpers; do not introduce another current-HP field. |
| XP | `aose/engine/leveling.py:grant_xp` distributes within a character's classes and applies class bonuses | Party allocation must precede this helper. Display base and final per-class awards. |
| Items | `shop.add_free_item`, magic/enchantment/source/valuable helpers | Reuse type-specific constructors, stack handling, and storage models. |
| Notes | `sheet_print.html` renders `sheet.notes` | Reusing the print view unchanged would disclose personal notes. |
| Backups | `deploy/backup.sh` archives the state directory | A database proposal also needs a consistent database snapshot in backups. |

The engine remains pure and independent of users, campaigns, HTTP, and storage.
Campaign orchestration belongs in a service layer above it. Keep FastAPI,
Pydantic v2, Jinja, YAML game data, and the existing vanilla-JS UI model.

## Membership and lifecycle

Distinguish users admitted to a campaign from characters assigned to it. A user
may be a member with no assigned characters; one member may assign several.
The referee is a user role, never a flag attached to a particular character.

Suggested admission workflow:

1. The referee creates a revocable, expiring invitation link and copies it.
   No email integration or message sending is required.
2. A signed-in user opens it and submits a join request. A GET does not consume
   the invitation or admit the user. Invitations do not bypass the site's
   existing sign-in/whitelist gate.
3. The referee approves or declines the request. Approval admits that user;
   it does not add their characters or reveal their private character list.
4. The admitted player creates a character through the campaign's wizard,
   inheriting its current GM rules and available content. Completion adds a
   private assignment atomically. Existing or imported characters cannot join.

The owner can withdraw a character or leave a campaign without permission.
Leaving removes all of that user's assignments in that campaign. The referee
can remove an assignment or member; neither action deletes the owned character
or reverses past awards. All access changes take effect on the next request.

Handover is a two-person operation: the current referee nominates an existing
member, and that member accepts. Until acceptance, the current referee remains
in charge. Acceptance atomically replaces the referee; the previous referee
remains an ordinary member. Nomination can be cancelled or declined and expires
after seven days. Referee transfer invalidates outstanding invitations and
unconfirmed award previews. There is never a period with two active referees.

A referee cannot leave an active campaign without handing it over or archiving
it. Archiving revokes invitations/previews, detaches characters, freezes history,
and stops referee writes. An archived campaign retains read access for its
members to permitted historical entries, but no live character access. Initial
release has no hard-delete or reopen operation. Recovery from a lost referee
account is an operator action, not an automatic role claim.

Character deletion removes its assignment transactionally and revokes any
public share. A newly imported character is unassigned and unshared even when
its name matches an old character. Historical awards retain a name snapshot and
immutable character identity, so slug reuse cannot reattach old permissions.

## Visibility and permissions

All members can see a minimal roster: character name and the member's
campaign-specific display name. Do not publish emails or raw account IDs.
If a character is not shared, peers cannot see its HP, class details, items,
currency, spells, XP, or award details. Membership never exposes a user's other
characters in this or another workspace.

| Capability | Owner | Current campaign referee | Other campaign player |
|---|---|---|---|
| View assigned character's game sheet | Yes | Yes | Only if owner enables peer sharing |
| Read personal notes | Yes | No, proposed default | No |
| Use existing full owner editing controls | Yes | Only on own characters | Only on own characters |
| Damage / heal / set current HP | Yes | Yes | No |
| Grant items, valuables, coins, XP | Existing owner behavior | Yes | No |
| Change peer sharing / withdraw character | Yes | May remove assignment, cannot enable sharing | No |
| Delete/export character or change its rules/classes | Yes | No, unless owner | No |
| Admit/remove members, invite, hand over, archive | If referee | Yes | No |

Capabilities are checked on the server for every request. Rendering fewer
buttons is not authorization. Keep owner routes owner-scoped; campaign routes
resolve an opaque assignment ID to the current campaign and owner internally.
Never accept a filesystem path or owner UID as a destination form field, and
never rebind `request.state.characters_dir` to a different owner's workspace.

Build an allowlisted campaign sheet projection before templating, excluding
personal notes and private nested note fields on items/retainers. Omit export
and owner-only mutation controls entirely. Do not embed restricted fields in
HTML, data attributes, scripts, history responses, or print responses.

Campaign pages require authentication and `Cache-Control: private, no-store`.
Unrelated users receive a generic 404 for campaign/assignment IDs. A known
member lacking an action capability receives 403. Membership and role are
resolved fresh at the transaction boundary. Protect campaign state-changing
POSTs with session-bound CSRF tokens. Public share URLs remain a separate,
explicit owner choice; campaign departure does not revoke them.

## Referee actions during play

### Health

Each character has Damage, Heal, and Set HP controls. Damage/healing are
nonnegative deltas; set HP is an absolute value. Reuse the existing HP bounds
and zero-HP behavior. Do not invent death saves, revival rules, conditions, or
automatic rest effects. Show the resulting HP and record the actual change.
Health actions target one character initially; group awards use the workflow
below. Referee and owner see the same saved character state after refresh.
Each HP submission also carries a single-use operation ID and expected
character revision. Commit its receipt with the change, return the saved result
on retry, and require refresh on a revision conflict. A double-click must not
inflict damage twice.

### Items and treasure

Select recipients, then prepare grants of mundane equipment, ammunition,
containers, catalog magic items, enchanted equipment, spell sources, coins,
gems, or jewellery using existing models. Custom possessions can use the
existing possession model. Animal, vehicle, and retainer acquisition is deferred.

Specify per-recipient item quantities explicitly; a sword is never silently
divided or duplicated across a party. Label bundle quantities (e.g. two bundles
of 20 arrows = 40 arrows). Generate new instance IDs for awarded objects,
preserve stack semantics, and place awards Carried and unequipped. The player
can subsequently move or equip them. Respect source gates per recipient and
distinguish possession from class eligibility to wield an item.

For coins, offer a per-character amount or a total pool to allocate. Denominations
remain explicit; no implicit conversion. Gems/jewellery are assigned as whole
objects/stacks, not fractionally split. The preview lists every recipient's
actual items and coins. It also shows encumbrance consequences without inventing
a new capacity rejection rule for carried items.

Random initial charges or other random instance properties are resolved once
during preview and persisted with it. Confirming or retrying cannot reroll.
Disabled content or invalid grants produce recipient-specific errors before
confirmation; the referee can revise the selection. No silent skipping.

### XP

Offer three clearly labelled allocation modes:

- **Each selected character:** give the entered base XP to every selected PC.
- **Party total:** divide a base XP pool between selected PCs.
- **Individual amounts:** enter a base XP amount per selected PC.

For party totals, propose equal integer shares and require the referee to assign
any remainder in the preview; confirmation is unavailable until allocations
sum to the pool. This is a product allocation aid, not a newly asserted AOSE
rule. Attendance is the explicit recipient selection, never all characters
owned by the participating users. Do not automatically exclude a character at
zero HP or maximum level, or include retainers.

Apply `grant_xp` independently to each recipient's base amount. Show each
class's actual XP delta after existing division, bonuses, and rounding; a
multiclass character is still one party recipient. Preserve existing manual
level-up rolls/confirmation. Awarding treasure does not also grant XP.

No new AOSE mechanics are specified here. Before changing allocation mechanics,
retainer shares, treasure XP, or current engine rules, locate the relevant rule
PDF/Markdown excerpt or request it, as required by AGENTS.md.

### Preview, confirmation, history, and corrections

Award flow: choose recipients → allocate → preview → confirm → receipt.
All targets are explicit. The server stores the preview, exact resolved payload,
actor, campaign revision, recipient revisions, and a random operation ID.
Previews expire after 30 minutes. Confirmation rechecks authorization,
membership, content eligibility, and all relevant revisions.

Commit the whole award and its receipt together or commit nothing. A stale
preview returns 409 and requires a fresh preview. A repeated confirmation with
the same operation ID returns the existing receipt without awarding again.
Successful POSTs redirect to a receipt; browser reload cannot repeat a grant.

Record actor, timestamp, campaign, recipient identities/name snapshots, optional
session/reason, supplied base amounts, actual per-class XP deltas, exact item
identities/count changes, coin deltas, and affected values before/after. Keep
history immutable. It is an application accountability log, not protection
against an administrator editing the database.

The referee can see campaign action history. Players see entries for their own
characters. Peer sharing exposes the current sheet, not another player's past
award history. A mixed-recipient receipt must filter out other players' entries
and aggregate totals that would reveal private awards. Departed members lose
campaign access; their own character receipt history remains available.

Include a conservative **Reverse award** action: allowed only for the current
referee while the campaign and every target assignment remain active, and only
if every target is still at the post-award revision recorded in the receipt.
Restore exactly the affected pre-award state in one transaction, append a linked
reversal, and refuse repeated reversals. Never run negative `grant_xp` to undo
positive XP: bonus/rounding behavior makes that non-inverse. If any recipient
has since changed, refuse automatic reversal rather than overwrite later play;
the referee/owner can make explicit new adjustments with a reason. Arbitrary
inventory clawbacks and automatic reversal after items are consumed are deferred.

## Persistence recommendation and alternatives

This is the largest engineering decision in the proposal. Adding a campaign ID
to each existing character file is insufficient for safe multi-user awards.

| Approach | Benefit | Cost / limitation |
|---|---|---|
| JSON character files plus campaign JSON | Small initial change | Needs cross-process locks, atomic replacement, a durable recovery journal, and idempotency spanning multiple files. A simple loop of saves can partially award a party. |
| SQLite for hosted characters and campaign records (recommended) | One transaction can cover permissions, all recipients, receipt, and uniqueness | Requires routing every hosted character read/write through a repository, including owner routes and wizard completion. |
| External database/service | Supports a different deployment scale | Adds infrastructure unjustified by this project's current scope. |

Recommend one hosted `state_dir()/aose.sqlite3`, with `CharacterSpec` retained
as validated JSON payloads inside character rows. Keep local auth-off JSON
storage and the portable character export format. Campaign metadata does not
belong inside `CharacterSpec` or its exports. Drafts/settings can remain files.
Hosted public-share records should use the same database so delete/revoke and
character deletion can commit together.

This recommendation relies on SQLite's documented all-or-nothing transactions:
[SQLite transactional guarantees](https://www.sqlite.org/transactional.html).
It is a design inference that they fit these party-award requirements; SQLite
does not automatically make a separate JSON character write transactional.

Suggested records (field names are illustrative, constraints are required):

- `characters`: immutable UUID, owner UID, owner-local slug, JSON spec, revision;
  unique `(owner_uid, slug)`. Ownership does not change when joining a campaign.
- `campaigns`: UUID, name, referee UID, active/archived status, revision.
- `members`: campaign ID, user UID, campaign display name; unique pair. Referee
  must be a member. Referee role has one source of truth on the campaign.
- `assignments`: UUID, campaign ID, character UUID, peer-sharing flag;
  globally unique character UUID enforces zero-or-one campaign membership.
- `invitations`, `join_requests`, `referee_nominations`: expiry/revocation/status;
  store invitation token hashes, never clear tokens in the activity log.
- `award_previews`, `operations`, `operation_recipients`: actor, payload,
  expected revisions, before/after values, unique operation ID, reversal link.
- `public_shares`: existing token behavior referencing immutable character IDs.

All hosted writes, including existing owner mutations, must enter the same
repository unit of work. Acquire the transaction before reading the state to
mutate, apply engine functions to current validated models, increment revisions,
and commit. Absolute setters and previewed actions also check the version shown
to the user; stale values cannot replace newer state. Retry only safe database
contention failures, with bounded waits; report a recoverable failure rather
than resubmit an award under a new operation ID.

Do not create a parallel JSON source of truth for campaign characters or move
characters between storage backends on join/leave. All hosted characters use
the same backend, assigned or not. Repository operations must preserve owner
scoping on index, load, save, delete, print, PDF, import, export, wizard finish,
and share rendering; search the whole codebase for direct storage access.

Honor the project's **no migrations** convention: implementation may change
storage shapes and update fixtures/examples directly. Do not silently erase or
delete existing files. The user confirmed that no hosted data needs preserving,
so initialize a fresh hosted database, seed examples through the new repository,
and do not import legacy hosted characters or retain their public share tokens.
Legacy hosted JSON files are not read as a fallback or maintained as a second
source of truth. No migration tooling, compatibility layer, or further storage
cutover decision is needed. Local auth-off character files remain unaffected.

Place the hosted database on the deployment's local state volume. Backups must
snapshot it with SQLite's backup facility (or stop writes for the snapshot),
then archive that snapshot with remaining state. Do not assume the current live
tar command creates a consistent database backup. See
[SQLite backup documentation](https://www.sqlite.org/backup.html).

## Integration and delivery outline

This is a project with several dependent pieces, not a field-and-template edit.
The following is sequencing for later planning, not an implementation checklist:

1. Repository/unit-of-work foundation and tests for existing hosted behavior;
   fresh hosted database initialization and consistent backups.
2. Campaign records, invitations/admission, assignment uniqueness, permissions,
   withdrawal/removal/archive, and accepted referee handover.
3. Campaign sheet projection and peer visibility, followed by single-target HP.
4. Grant adapters, recipient selection, previews, transactional awards,
   private receipts, and conservative reversal.
5. Interface integration and complete authorization/concurrency regression checks.

Likely modules: `aose/campaigns/{models,repository,permissions,service}.py`,
shared hosted persistence under `aose/characters/`,
`aose/web/campaign_routes.py`, and campaign view models/templates. Do not add
campaign/account lookups to `aose/engine/` or `build_sheet` derivations.

Proposed UI surfaces are Campaigns, a campaign roster, a selected-character
view, an Award dialog, Activity, and Settings. My Characters shows campaign
assignment and a per-character peer-sharing control. The referee's roster
shows HP and award selection; players receive only permitted fields. Use
existing OSR-zine tokens/components, accessible forms, and overlay behavior.
Refresh after actions and provide an explicit roster refresh initially; live
push updates are not required. Read-only detail views may remain interactive
for descriptions without including owner mutation forms.

The implementation uses the existing OSR-zine design system and Jinja forms.
Architecture, AGENTS.md storage orientation, deployment notes, and the feature
changelog describe the implemented subsystem. Browser verification uses
disposable hosted state.

## Acceptance scenarios

- One user has characters A/B/C in campaigns X/Y/no campaign; two users with
  the same character slug never collide. Concurrent joins cannot assign A twice.
- A campaign member without characters can participate; a referee with no PC
  can manage the campaign. A character owner never exposes their entire library.
- Referee sees unshared assigned characters; peers cannot fetch their sheets,
  notes, restricted fields, or receipts by guessing IDs. Sharing A exposes only
  A to current campaign members and resets when A leaves.
- An ordinary member cannot use referee POSTs, fake a destination owner, or
  become referee by editing form data. Missing/invalid CSRF tokens are rejected.
- Removal, archive, withdrawal, and handover invalidate stale authority and
  previews. The previous referee loses special access immediately after transfer.
- Competing handover acceptances cannot create two current referees. An old
  invitation cannot rejoin an archived campaign or survive handover.
- Owner and referee simultaneous changes preserve unrelated state or produce a
  visible conflict; an absolute HP setter cannot erase a newer change silently.
- An invalid recipient or storage failure leaves a party award unapplied to
  everyone; repeated confirmation, network retry, and crash/restart do not double it.
- XP preview matches actual per-class outcomes, including multiclass rounding,
  bonuses, explicit party remainders, and a user with several selected PCs.
- Item awards preserve type/instance/stack semantics, bundle counts, source
  restrictions, Carried location, and once-only random initialization.
- Reversal restores exact XP/items/coins only when unchanged and cannot erase
  a subsequent purchase, level-up, spell use, or other owner/referee edit.
- Character deletion and reimport do not resurrect old membership, public links,
  or awards. History retains identity without granting live access.
- Auth-off use, hosted owner-only routes, public sharing, wizard, import/export,
  print/PDF, and restore from a backup continue to satisfy their contracts.

## Adopted decisions

Confirmed: per-character owner-controlled sharing; one referee with handover.
No hosted data needs preserving; use a fresh hosted database without migration
or preservation of existing public share links. The builder review's deployment
question is resolved.

Most consequential calls: hosted-only first release; notes private to
owners; referee-approved membership; owners retain gameplay editing rights while
the GM controls campaign rules and content;
explicit award selection/allocation with history and conservative reversal;
transactional hosted storage rather than additional loosely coupled JSON files.
The user's request to build this spec authorized these product defaults. The
confirmed policy amendment supersedes existing-character assignment and
player-editable campaign rules in the original investigation.
