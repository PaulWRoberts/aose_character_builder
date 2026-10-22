# Campaign Management Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement hosted campaign membership, private character viewing, referee health controls, and atomic, reviewable party awards.

**Architecture:** SQLite stores every hosted character and campaign record; local mode keeps JSON files. A database unit of work surrounds hosted owner mutations and campaign service transactions. Campaign services reuse pure engine functions; Jinja forms provide the complete workflow.

**Tech Stack:** Python, sqlite3, FastAPI, Pydantic v2, Jinja2, existing CSS and vanilla JavaScript.

**Spec:** `docs/superpowers/specs/2026-10-20-campaign-management-design.md`

## Global Constraints

- Campaigns require `AOSE_AUTH=1`; local storage and portable character exports keep their existing contracts.
- Fresh hosted database; no migration, legacy JSON fallback, or deletion of legacy files.
- Character ownership and immutable identity are distinct from campaign assignment; one active assignment per character.
- Personal and nested notes are owner-only. All campaign POSTs require session-bound CSRF, and responses use private, no-store caching.
- Party awards, receipts, idempotency, and reversals commit atomically; previews expire after 30 minutes, nominations after seven days.
- No new AOSE mechanics, automatic level-up, treasure XP, retainers, animals, vehicles, or party bank.

## Review Focus

- Same slug across owners and delete/reimport must never restore assignment or share authority.
- Owner/referee concurrent edits and stale absolute setters must preserve state or report 409.
- Mixed receipts must not leak another owner's awards, aggregate totals, account IDs, or notes.
- Handover/archive/removal must invalidate invitations, previews, and authority immediately.
- A failed recipient, retry after restart, or consumed item must never cause partial grants, duplicate grants, or unsafe reversal.

## Shared interfaces and schema

`aose/characters/database.py`: `Database(path)`, `connect()` and `transaction()` context managers yielding sqlite3 connections with Row results and foreign keys. Transactions reuse a request-scoped current connection for the same database, acquire BEGIN IMMEDIATE before reads, roll back on failure, and use bounded busy_timeout. `HostedCharacters(database, uid)` is an owner-scoped storage handle accepted by existing storage functions. Character rows: `id, owner_uid, slug, spec, revision`, unique owner/slug. Hosted public shares reference character IDs.

`aose/campaigns/repository.py` defines campaign schema once. Tables:
`campaigns(id,name,referee_uid,status,revision,ruleset,rules_revision)`, `members(id,campaign_id,uid,display_name)`, `assignments(id,campaign_id,character_id,peer_shared,rules_overrides,grandfathered_items)`, `invitations(id,campaign_id,token_hash,expires_at,revoked)`, `join_requests(id,campaign_id,uid,display_name,status)`, `nominations(id,campaign_id,nominee_uid,expires_at,status)`, `award_previews(id,campaign_id,actor_uid,campaign_revision,expires_at,payload)`, `operations(id,campaign_id,actor_uid,kind,created_at,session_label,reason,payload,reverses_id)`, `operation_recipients(operation_id,character_id,owner_uid,name,before_spec,after_spec,post_revision,details)`. Timestamps are UTC Unix seconds; JSON fields are strings; assignment character IDs are globally unique. History recipient identity survives character deletion without a character foreign key. Operations IDs are unique and reverses_id is unique when non-null.

`CampaignService(database)` owns membership and lifecycle. `require_campaign(conn,campaign_id,uid,referee=False)` resolves fresh membership/role, returns campaign Row, and raises `CampaignError(status,message)` (404 unrelated, 403 insufficient capability, 409 stale/lifecycle conflict). `AwardsService(database,data)` uses that boundary and produces persisted preview/receipt dictionaries. UI never accepts destination owner IDs or paths.

### Task 1: Hosted character repository and existing routes

**Files:** create `aose/characters/database.py`; modify storage/shares, auth workspace/middleware, app initialization and public share routes; add `tests/test_hosted_storage.py`.

**Interfaces:** Database and HostedCharacters above; keep existing storage function names and local behavior. App exposes `state.database`; environment-configured hosting uses the state root's `aose.sqlite3`, while an injected AuthConfig defaults beside its users directory unless database_path is specified. Share registry storage dispatches to Database.

- [x] Write/run failing tests for owner isolation, UUID identity, transaction rollback, revisions, DB seeding, no JSON fallback, public shares and delete/reimport.
- [x] Implement repository and route integration; hold owner POST transaction before loading and through response generation. Attach expected character revision and UUID to hosted owner forms and reject stale submissions. Keep local forms usable.
- [x] Run hosted and existing auth/share/import/wizard tests; inspect direct storage call sites.

### Task 2: Campaign lifecycle and private projection

**Files:** create `aose/campaigns/{__init__,repository,service,projection}.py`; add `tests/test_campaigns.py`.

**Interfaces:** service methods `create(uid,name,display_name)`, `list_for(uid)`, `detail(campaign_id,uid)`, `invite(campaign_id,uid)`, `invitation(token,uid)`, `request_join(token,uid,display_name)`, `review_join(campaign_id,uid,request_id,approve)`, `assign(campaign_id,uid,slug)`, `set_sharing(campaign_id,uid,assignment_id,shared)`, `withdraw(campaign_id,uid,assignment_id)`, `remove_member(campaign_id,uid,member_uid)`, `leave(campaign_id,uid)`, `nominate(campaign_id,uid,member_uid)`, `respond_nomination(campaign_id,uid,nomination_id,accept)`, `cancel_nomination(campaign_id,uid,nomination_id)`, `archive(campaign_id,uid)`, `sheet(campaign_id,uid,assignment_id)`. Sheet returns validated sanitized CharacterSpec plus assignment/character metadata. Display roster exposes only name/display name unless authorized; no raw UID in rendered page.

- [x] Write/run failing lifecycle tests including concurrent assignment, unrelated IDs, revoked tokens, archive, referee-without-PC, nomination acceptance, and nested note privacy.
- [x] Implement schema, permissions, services and allowlisted projection, bump campaign revision for membership/assignment/role changes.
- [x] Run lifecycle tests including deletion cascades and handover preview invalidation.

### Task 3: Health, grant previews, receipts and reversal

**Files:** create `aose/campaigns/awards.py`; add `tests/test_campaign_awards.py`.

**Interfaces:** `AwardsService.health(campaign_id,uid,assignment_id,action,amount,revision,operation_id,reason='')`; `preview(campaign_id,uid,allocations,session_label='',reason='')`; `get_preview(campaign_id,uid,operation_id)`; `confirm(campaign_id,uid,operation_id)`; `receipt(operation_id,uid)`; `history(campaign_id,uid)`; `reverse(campaign_id,uid,operation_id,reversal_id)`. Allocations are explicit per assignment: `{assignment_id, xp: int, coins: {denom: int}, grants: [{kind,...}]}`. Supported grant kinds: item, container, magic_item, enchanted, spell_source, gem, jewellery, possession. Resolved copies, revisions, detailed deltas and encumbrance live in the stored preview. Receipt returns only permitted recipients; departed owners retain personal receipts.

- [x] Write/run failing tests for atomic rollback, once-only random properties, source gates, multiclass XP, stale preview, retry/restart, HP duplicate, private receipts, exact and refused reversal.
- [x] Implement grant adapters using existing engine constructors; never negative grant_xp for reversal. Validate nonnegative bounded integers and reject duplicate/empty recipients.
- [x] Run award and relevant engine tests.

### Task 4: Campaign web workflow

**Files:** create `aose/web/campaign_routes.py`, campaign templates and static CSS; modify base/index/sheet and app registration; add `tests/test_campaign_routes.py`.

**Interfaces:** authenticated `/campaigns`, campaign roster/settings, invitation join, character projection, award allocation/preview/confirm/receipt, activity, personal receipts; lifecycle POSTs use opaque IDs and session CSRF. Invitation GET never mutates. HP forms include operation ID and revision. Award form supports each/party/individual XP and each/pool coins, explicit remainder allocation, per-recipient grant quantities and bundles.

- [x] Write/run failing HTTP tests for complete referee/player workflow, CSRF, 404/403, note privacy, receipts after departure, auth-off exclusion, cache headers and stale forms.
- [x] Implement forms and actionable error pages with the existing OSR-zine tokens; no framework or external dependencies.
- [x] Exercise roster, preview and receipt rendering, then run route tests.

### Task 5: Operations, docs and final review

**Files:** modify `deploy/backup.sh`, `docs/DEPLOYMENT.md`, relevant architecture sections, `AGENTS.md`, changelog, and this plan's checkboxes.

- [x] Add/test SQLite backup snapshot alongside remaining state; document restore and fresh hosted cutover.
- [x] Update storage orientation and subsystem docs in place, and add one dated changelog row.
- [x] Run `.venv\Scripts\python.exe -m pytest tests/ -q`; review implementation against every acceptance scenario with an independent agent; resolve findings and rerun affected checks.

## Execution ledger

- 2026-10-21: User requested building the existing campaign spec; this authorizes its proposed product defaults. Work proceeds in the existing feature checkout to preserve the user's visible workspace. Tasks 1–3 are delegated in parallel with fixed database/service boundaries; Task 4 is integrated by the controller.
- Initial implementation: lifecycle, hosted storage, HP/awards, private projection, full game-sheet rendering, web forms and backups implemented. Independent review identified and verified repairs for wizard commit/draft loss, omitted spell state, and omitted exact grant properties. Integrated targeted suite: 85 passed; browser party allocation/confirmation verified with disposable state.
- User steering: GM controls rules/content; characters originate in campaign wizard rather than attaching completed PCs. GM can change policy, grandfathering existing invalidated choices. This supersedes Task 2's public `assign` interface and Task 4's assignment picker. Owner withdrawal becomes a confirmed danger action.
- 2026-10-22: Policy enforcement review passed 60 targeted policy/content/wizard/HTTP checks with no remaining material findings. Final award validation passed 61 award/content tests; independent follow-up confirmed both preview and confirmation enforce canonical acquisition policy without changing existing possessions. Browser checks verified roster, GM policy save, and campaign creation beginning at abilities with the GM-policy banner and no editable rules step; no console warnings/errors. Disposable preview server and browser tab were stopped after verification.
- Completion verification, 2026-10-22: full regression suite **2,388 passed** in 1,323.79 seconds (exit 0), using `.venv\Scripts\python.exe -m pytest tests/ -q --tb=short --basetemp=.test-runs/full-final-20261022`. Log: `.test-runs/full-final.log`; final roster/policy/wizard screenshots: `.test-runs/campaign-final-*.png`. All review findings resolved; implementation remains in the shared checkout without deployment.

### Task 6: GM policy and campaign-bound creation (supersedes assignment picker)

**Files:** campaign repository/service plus `aose/campaigns/policy.py`; wizard/storage; campaign and wizard templates/routes; `tests/test_campaign_policy.py`, `tests/test_campaign_wizard.py`, updated lifecycle/HTTP tests and docs.

**Interfaces:** campaigns store JSON `ruleset` and integer `rules_revision`; assignments store server-managed `rules_overrides`. `CampaignService.creation_rules(campaign_id,uid)` returns current RuleSet/name/revision after fresh membership checks. `complete_creation(conn,campaign_id,uid,character_id,expected_rules_revision)` attaches only the wizard's newly created row in its finalization transaction. `update_rules(...ruleset,expected_revision,data)` is GM-only and atomically updates policy/effective rules/revisions using `derive_effective_rules(spec,old_rules,new_rules,data)->RuleSet`. Existing-content exceptions preserve prior valid choices without reopening disabled equipment/magic acquisition.

- [x] Add failing tests for no existing-character assignment, GM-only policy edits, immutable player rules, bound wizard inheritance, forbidden rule override, policy-stale draft, atomic completion/assignment, and membership revocation during creation.
- [x] Implement policy derivation with per-setting grandfathering; test race/class structure, multiclass/restrictions, retained spells/features and content versus future acquisitions.
- [x] Replace assignment picker with CSRF-protected campaign creation entry; skip editable rule step for bound drafts, enforce policy at every load/finalize and owner save, expose GM policy form and effective exceptions.
- [x] Add danger confirmation for character withdrawal/member departure and test that normal/forged one-click submissions cannot bypass confirmation.
- [x] Re-run affected suites and full regression suite, request independent review of this policy extension, update architecture/orientation/spec notes.
