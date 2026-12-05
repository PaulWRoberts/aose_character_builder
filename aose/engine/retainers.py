"""Retainer generation, loyalty, hiring rules, XP, and PC<->retainer transfer.

A retainer is an embedded CharacterSpec, so this module orchestrates existing
engine helpers (quick_equipment, leveling, ability_mods, equip) rather than
re-implementing them. Cycle-free: models/loader + those engine modules.
"""
from __future__ import annotations

import random
import uuid
from typing import Optional

from aose.data.loader import GameData
from aose.engine import ability_mods, leveling, quick_equipment
from aose.engine import spells as spell_engine
from aose.engine.ability_mods import apply_racial_modifiers
from aose.engine.dice import roll_hp, unrecorded
from aose.engine.sources import class_available, content_enabled
from aose.models import Ability, CharacterSpec, ClassEntry, Retainer, RuleSet


def _features_with(spec: CharacterSpec, data: GameData, key: str):
    """Yield mechanical dicts carrying ``key`` from the hiring PC's race features
    (all) and class features reached at the class's level. Read-only scan.

    Race-as-class: when the primary class is race-locked to the same race as
    spec.race_id, only class features are scanned (race entries are redundant
    and would double-count a modifier shared by both stat blocks)."""
    primary = data.classes.get(spec.classes[0].class_id) if spec.classes else None
    is_race_as_class = bool(primary and primary.race_locked == spec.race_id)

    if not is_race_as_class:
        race = data.races.get(spec.race_id)
        if race is not None:
            for f in race.features:
                if f.mechanical and key in f.mechanical:
                    yield f.mechanical[key]
    for entry in spec.classes:
        cls = data.classes.get(entry.class_id)
        if not cls:
            continue
        for f in cls.features:
            if f.gained_at_level <= entry.level and f.mechanical and key in f.mechanical:
                yield f.mechanical[key]


_ABILITIES = ["STR", "INT", "WIS", "DEX", "CON", "CHA"]


def roll_starting_spells(entry: ClassEntry, data: GameData, ruleset: RuleSet,
                         int_score: int, rng: random.Random) -> ClassEntry:
    """A generated caster's known spells, drawn at random — the retainer's
    stand-in for the wizard's spell step (same candidates: the class's enabled
    lists, accessible levels, the Read Magic Cantrip swap).

    arcane: enough spells to fill each level's slots (the standard book), topped
    up to the INT beginning count under the advanced rule, plus the beginning
    cantrips under the Cantrips rule. mental: the powers known at the level.
    divine (whole list known) and non-casters are returned unchanged."""
    cls = data.classes[entry.class_id]
    ctype = spell_engine.caster_type_of(cls, data)
    if ctype not in ("arcane", "mental"):
        return entry
    enabled = {lid for lid in cls.spell_lists if lid in data.spell_lists
               and content_enabled(data.spell_lists[lid].source, "classes", ruleset)}
    pool = [s for s in spell_engine.learnable_spells(entry, cls, data, ruleset)
            if set(s.spell_lists) & enabled]

    def pick(cands, n):
        return [s.id for s in rng.sample(cands, min(n, len(cands)))]

    if ctype == "mental":
        book = pick(pool, spell_engine.powers_known_cap(entry, cls))
    else:
        book = []
        slots = spell_engine.memorizable_slots(entry, cls, data, ruleset)
        for level in sorted(lv for lv in slots if lv > 0):
            book += pick([s for s in pool if s.level == level], slots[level])
        if ruleset.advanced_spell_books:
            short = spell_engine.beginning_spell_count(entry, cls, int_score, ruleset) - len(book)
            if short > 0:
                book += pick([s for s in pool if s.level > 0 and s.id not in book], short)
        book += pick([s for s in pool if s.level == 0],
                     spell_engine.beginning_cantrip_count(entry, cls, data, ruleset))
    return entry.model_copy(update={"spellbook": book})


def generate_retainer(*, name: str, class_ids: list[str], level: int,
                      race_id: str, alignment: str,
                      hiring_spec: CharacterSpec, data: GameData,
                      rng: Optional[random.Random] = None) -> Retainer:
    # Hit dice, kit and spells roll out of sight: the hire shows no readout of
    # them, so the dice tray stays empty.
    with unrecorded():
        return _generate_retainer(
            name=name, class_ids=class_ids, level=level, race_id=race_id,
            alignment=alignment, hiring_spec=hiring_spec, data=data,
            rng=rng or random.Random())


def _generate_retainer(*, name: str, class_ids: list[str], level: int,
                       race_id: str, alignment: str,
                       hiring_spec: CharacterSpec, data: GameData,
                       rng: random.Random) -> Retainer:
    primary = data.classes[class_ids[0]]

    # 1. baseline 10s
    abilities: dict[str, int] = {a: 10 for a in _ABILITIES}

    # 2. race-as-class vs split: a race-locked class is self-contained (no racial
    #    mods); a split race+class applies Advanced racial modifiers.
    race_locked = primary.race_locked is not None
    if race_locked:
        race_id = primary.race_locked
    elif hiring_spec.ruleset.separate_race_class and race_id in data.races:
        abilities = apply_racial_modifiers(
            abilities, data.races[race_id],
            include_optional=hiring_spec.ruleset.human_racial_abilities,
        )

    # 3. bump each class's ability_requirements to its minimum (post-racial)
    for cid in class_ids:
        for ab, req in data.classes[cid].ability_requirements.items():
            k = ab.value
            if abilities.get(k, 0) < req:
                abilities[k] = req

    # 4. class entries: roll `level` hit dice (capped at name level); xp set to
    #    the level's threshold so XP is consistent with the level.
    entries: list[ClassEntry] = []
    for cid in class_ids:
        cls = data.classes[cid]
        n_rolls = min(level, cls.name_level)
        rolls = [roll_hp(cls.hit_die, rng) for _ in range(max(1, n_rolls))]
        xp = cls.progression[level].xp_required if level in cls.progression else 0
        entries.append(ClassEntry(class_id=cid, level=level, hp_rolls=rolls, xp=xp))

    ruleset = hiring_spec.ruleset.model_copy(deep=True)
    entries = [roll_starting_spells(e, data, ruleset, abilities["INT"], rng) for e in entries]
    spec = CharacterSpec(
        name=name, abilities=abilities, race_id=race_id, classes=entries,
        alignment=alignment, ruleset=ruleset)

    # 5. quick-equipment kit
    kit = quick_equipment.roll_kit(class_ids[0], data, rng=rng)
    quick_equipment.apply_kit(spec, kit, data)

    # 6. loyalty
    loyalty = initial_loyalty(hiring_spec, race_id, data)

    return Retainer(id=uuid.uuid4().hex, spec=spec, loyalty=loyalty, role="")


def allowed_retainer_classes(hiring_spec: CharacterSpec, data: GameData):
    """Effective hiring allowance across the PC's classes (most permissive wins):
    returns "any", or a set of class ids (empty set == may not hire). A class
    with no retainer_hiring rules is unrestricted ("any")."""
    per_class = []
    for entry in hiring_spec.classes:
        cls = data.classes.get(entry.class_id)
        if not cls or not cls.retainer_hiring:
            return "any"                      # an unrestricted class permits all
        tier = None
        for rule in sorted(cls.retainer_hiring, key=lambda r: r.min_level):
            if entry.level >= rule.min_level:
                tier = rule
        if tier is None or tier.allows == "any":
            return "any"
        per_class.append(set() if tier.allows == "none" else set(tier.allows))
    union: set = set()
    for s in per_class:
        union |= s
    return union


def retainer_class_ids(hiring_spec: CharacterSpec, data: GameData) -> set[str]:
    """The class ids a retainer may be hired as: ``normal_human`` always, plus
    every class that is content/edition-available to the player AND permitted by
    the AOSE per-class hiring tier (``allowed_retainer_classes``)."""
    allowed = allowed_retainer_classes(hiring_spec, data)
    rs = hiring_spec.ruleset
    ids: set[str] = set()
    for c in data.classes.values():
        if c.id == "normal_human":
            ids.add(c.id)
            continue
        if not class_available(c, rs):
            continue
        if allowed == "any" or (isinstance(allowed, set) and c.id in allowed):
            ids.add(c.id)
    return ids


def initial_loyalty(hiring_spec: CharacterSpec, retainer_race_id: str,
                    data: GameData) -> int:
    """Base loyalty from the hiring PC's CHA, adjusted by class/race
    retainer_loyalty_modifier features (human +1; half-orc -1 except for
    half-orc retainers)."""
    cha = hiring_spec.abilities.get(Ability.CHA, 9)
    total = ability_mods.base_loyalty(int(cha))
    for mod in _features_with(hiring_spec, data, "retainer_loyalty_modifier"):
        if mod.get("except_same_race") and retainer_race_id == hiring_spec.race_id:
            continue
        total += int(mod.get("value", 0))
    return total


def grant_retainer_xp(retainer: Retainer, data: GameData, amount: int) -> None:
    """Award XP to a retainer with the AOSE -50% penalty on positive awards
    (retainers follow orders rather than solve problems). Clawbacks pass through."""
    adjusted = amount // 2 if amount > 0 else amount
    leveling.grant_xp(retainer.spec, data, adjusted)



def promote_normal_human(retainer: Retainer, new_class_id: str, data: GameData,
                         rng: Optional[random.Random] = None) -> None:
    """A 0-level normal human 'chooses a class' on gaining XP: replace the
    normal_human entry with a level-1 entry of the new class (fresh HD roll),
    keeping accrued XP, and bump abilities to the new class's requirements."""
    rng = rng or random.Random()
    entry = retainer.spec.classes[0]
    if entry.class_id != "normal_human":
        raise ValueError("Only a normal human can be promoted")
    cls = data.classes[new_class_id]
    kept_xp = entry.xp
    spec = retainer.spec
    with unrecorded():          # like a hire: no readout of the new hit die
        hp_roll = roll_hp(cls.hit_die, rng)
    for ab, req in cls.ability_requirements.items():
        if spec.abilities.get(ab, 0) < req:
            spec.abilities[ab] = req
    spec.classes[0] = roll_starting_spells(
        ClassEntry(class_id=new_class_id, level=1, hp_rolls=[hp_roll], xp=kept_xp),
        data, spec.ruleset, spec.abilities.get(Ability.INT, 10), rng)
