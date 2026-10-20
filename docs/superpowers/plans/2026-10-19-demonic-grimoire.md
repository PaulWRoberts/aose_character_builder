# Demonic Grimoire Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add Chaos Knight, Cultist, Demon Hunter, and both Demonic Grimoire Tiefling options from the user's supplied rules excerpt.

**Architecture:** YAML defines progression, features, choices, sources and restrictions. Generic engine extensions support weighted choices, banded daily uses and level-specific spell restrictions, without class/race ID checks.

**Tech Stack:** Python, Pydantic v2, YAML, FastAPI/Jinja2, pytest.

**Spec:** User-provided `demonic-grimoire_classes-and-races.md`, pages 118–127, and request to retain the existing Carcass Crawler Tiefling separately.

## Constraints and decisions

- Source: `ose_demonic_grimoire`, display name `Old-School Essentials Demonic Grimoire`.
- Separate `tiefling_demonic_grimoire` IDs for race and class; display name `Tiefling (Demonic Grimoire)`.
- Preserve existing user edits and existing CC3 Tiefling content.
- Standard HD used; optional Advanced HD documented in features, as the app has no Advanced HD rule.
- Rules outside the excerpt (new spells, garrotte statistics, demonology rituals) remain references, with no fabricated mechanics.
- Referee adjudicates conditional attacks, resistance, rituals, possessions, alignment loss and commanding; show complete supplied tables/text.

## Review focus

- Weighted percentile tables must preserve singleton outcomes and reroll duplicates.
- Race-as-class must not double-grant choices or abilities.
- Restricted spells must be rejected through learning, copying and preparation.
- Hellish Strike must share one counter as its cap grows at levels 5 and 10.
- Disabled sources and split race/class mode must filter all new choices consistently.

## Tasks

- [x] Add regression tests for percentile weights, banded uses, spell eligibility, source/mode filtering and content progression.
- [x] Extend `ChoiceOption.roll_weight`, `DailyUses.per_day_by_level`, and `ClassLevelData.allowed_spell_ids`; consume in choice, innate and spell engines.
- [x] Add four class YAML files, one race, source registration and Demonic language; encode all supplied progression rows, skills, commanding tables and weighted heritage tables.
- [x] Exercise wizard, live sheet and print rendering; run focused tests and full suite.
- [x] Review changes and update architecture/changelog with verification results.

## Execution ledger

- Native worktree created, but sandbox denies normal worktree access. Working on local `codex/demonic-grimoire` branch in original checkout.
- Baseline attempt stalled on sandboxed HTTP execution; cancelled after confirming that the same HTTP tests pass outside the sandbox. Final suite runs against the reviewed code in four disjoint file batches.
- Ruling: Missing garrotte statistics remain descriptive; Cultist mechanically permits dagger/staff. Creation spends all selectable proficiency capacity while retaining surplus earned slots for future equipment. This avoids both unrestricted weapons and an impossible wizard step.
- Initial focused tests failed for missing models/content as expected, then passed. Wizard and live/print routes passed outside the sandbox, whose HTTP execution stalls.
- Independent review caught the unresolved garrotte permission fallback and malformed gift emphasis; both corrected with regression coverage.
- Review-fix verification: 89 related tests passed, including all new content tests, weapon proficiency, wizard class setup and unspent capacity. Follow-up independent review found no further regressions.
- Final verification: all 168 test files ran against the final code in four disjoint batches: 670 + 578 + 482 + 432 = **2,162 passed**, zero failures. `git diff --check` passed. The unused native worktree was archived; implementation remains in the original checkout on `codex/demonic-grimoire`.
