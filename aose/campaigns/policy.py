"""Apply campaign rules without invalidating an existing character's choices.

Exceptions belong to the server-managed campaign assignment. This module only
derives the effective RuleSet: it never edits a character, rerolls creation
values, or relaxes acquisition gates because an item is already owned.
"""
from __future__ import annotations

from collections import Counter

from aose.data.loader import GameData
from aose.engine import spells
from aose.engine.equip import slot_item
from aose.engine.features import is_race_as_class, iter_reached
from aose.engine.proficiency import allowed_weapon_ids, base_weapon_id
from aose.engine.sources import class_allowed_for_race, class_level_cap
from aose.models import CharacterSpec, RuleSet, Weapon


def _intrinsic_race_choice(race):
    """A separate racial identity that an unbound Basic class cannot express.

    Optional racial benefits are handled separately; an otherwise unrestricted
    baseline race does not need to keep Advanced mode just for its label.
    """
    if any(getattr(race, field) for field in (
        "ability_requirements", "ability_maxima", "ability_minima",
        "ability_modifiers", "infravision", "allowed_classes", "class_level_caps",
        "feature_choices",
    )):
        return True
    if race.base_movement != type(race).model_fields["base_movement"].default:
        return True
    return any(not (feature.mechanical or {}).get("optional_rule") for feature in race.features)


def _derive(spec: CharacterSpec, old_rules: RuleSet, new_rules: RuleSet, data: GameData):
    effective = new_rules.model_copy(deep=True)
    explanations: dict[str, list[str]] = {}

    def retain(field, reason):
        if field not in RuleSet.model_fields:
            return
        previous = getattr(old_rules, field)
        if type(previous) is not bool:
            return
        setattr(effective, field, previous)
        explanations.setdefault(field, []).append(reason)

    classes = [data.classes[e.class_id] for e in spec.classes if e.class_id in data.classes]
    race = data.races.get(spec.race_id)
    race_as_class = is_race_as_class(spec, data)

    if old_rules.separate_race_class != new_rules.separate_race_class:
        if new_rules.separate_race_class and any(cls.race_locked for cls in classes):
            retain("separate_race_class", "The existing race-as-class entry must keep its original interpretation.")
        elif (not new_rules.separate_race_class and old_rules.separate_race_class
              and (len(spec.classes) > 1 or (race is not None and not race_as_class and _intrinsic_race_choice(race)))):
            retain("separate_race_class", "The existing separate race and class choices require Advanced mode.")

    if len(spec.classes) > 1 and old_rules.multiclassing and not new_rules.multiclassing:
        retain("multiclassing", "The character already has multiple classes.")
    if race is not None and old_rules.lift_demihuman_restrictions and not effective.lift_demihuman_restrictions:
        for entry in spec.classes:
            cap = class_level_cap(race, entry.class_id, effective)
            if not class_allowed_for_race(entry.class_id, race, effective) or (cap is not None and entry.level > cap):
                retain("lift_demihuman_restrictions", "An existing race/class choice or attained level exceeds the new racial restrictions.")
                break

    # Only the class-content category participates in identity exceptions.
    # Equipment and magic-item keys remain exactly as the referee set them.
    required_sources = {cls.source for cls in classes}
    if race is not None:
        required_sources.add(race.source)
    protected_keys = {f"{source}:classes" for source in required_sources}
    disabled = [key for key in effective.disabled_content if key not in protected_keys]
    if disabled != effective.disabled_content:
        effective.disabled_content = disabled
        explanations["disabled_content"] = ["Existing class and race sources remain available for their established abilities and progression."]

    if spec.secondary_skills and old_rules.secondary_skills and not effective.secondary_skills:
        retain("secondary_skills", "The character already has a selected secondary skill.")
    if (spec.weapon_proficiencies or spec.weapon_specialisations) and old_rules.weapon_proficiency and not effective.weapon_proficiency:
        retain("weapon_proficiency", "The character already has trained or specialised weapons.")

    owners = [*classes, *([race] if race is not None and not race_as_class else [])]
    for owner in owners:
        for group in owner.feature_choices:
            chosen = {option.id: option for option in group.options if option.id in spec.feature_choices.get(group.id, [])}
            if not chosen:
                continue
            if group.requires_rule and getattr(old_rules, group.requires_rule, False) and not getattr(effective, group.requires_rule, False):
                retain(group.requires_rule, f"Already selected {group.name} choices require this rule.")
            for option in chosen.values():
                field = option.excluded_when_rule
                if field and not getattr(old_rules, field, False) and getattr(effective, field, False):
                    retain(field, f"The already selected {option.name} option conflicts with enabling this rule.")

    reached = [feature for feature, _, _ in iter_reached(spec, data)]
    for feature in reached:
        field = (feature.mechanical or {}).get("requires_rule")
        if field and getattr(old_rules, field, False) and not getattr(effective, field, False):
            retain(field, f"The already earned {feature.name} ability requires this rule.")
    if (race is not None and not race_as_class and old_rules.human_racial_abilities
        and not effective.human_racial_abilities
        and (race.optional_ability_modifiers or any((f.mechanical or {}).get("optional_rule") for f in race.features))):
        retain("human_racial_abilities", "The character already received the race's optional abilities and creation benefits.")

    spell_ids = {sid for entry in spec.classes for sid in entry.spellbook}
    spell_ids.update(slot.spell_id for entry in spec.classes for slot in entry.slots if slot.spell_id)
    spell_ids.update(feature.spell_id for feature in reached if feature.spell_id)
    has_level_zero = (any(slot.level == 0 for entry in spec.classes for slot in entry.slots)
                      or any(sid in data.spells and data.spells[sid].level == 0 for sid in spell_ids))
    if old_rules.cantrips and not effective.cantrips and has_level_zero:
        retain("cantrips", "An existing known spell, prepared slot, or earned ability is a cantrip.")

    for entry in spec.classes:
        cls = data.classes.get(entry.class_id)
        if cls is None or spells.caster_type_of(cls, data) != "arcane":
            continue
        known_before = {spell.id for spell in spells.known_spells(entry, cls, data, old_rules)}
        if (old_rules.read_magic_cantrip and spells.READ_MAGIC_CANTRIP_ID in known_before
            and (not effective.read_magic_cantrip or not effective.cantrips)):
            retain("read_magic_cantrip", "The character already knows the granted Read Magic cantrip.")
            retain("cantrips", "The character's granted Read Magic cantrip requires cantrips.")
        elif (not old_rules.read_magic_cantrip and effective.read_magic_cantrip and effective.cantrips
              and spells.DEMOTED_READ_MAGIC_IDS & (known_before | spell_ids)):
            retain("read_magic_cantrip", "The existing first-level Read Magic choice must remain known and prepared at its original level.")
        if old_rules.advanced_spell_books and not effective.advanced_spell_books:
            cap = spells.memorizable_slots(entry, cls, data, effective)
            counts = Counter(data.spells[sid].level for sid in entry.spellbook if sid in data.spells
                             and not (effective.read_magic_cantrip and sid == spells.READ_MAGIC_CANTRIP_ID))
            if any(count > cap.get(level, 0) for level, count in counts.items()):
                retain("advanced_spell_books", "The existing spell book contains more known spells than the standard per-level limit.")

    if old_rules.two_weapon_fighting and not effective.two_weapon_fighting and isinstance(slot_item(spec, "off_hand", data), Weapon):
        retain("two_weapon_fighting", "The character already has a weapon equipped in the off hand.")
    if old_rules.optional_staves and not effective.optional_staves:
        previously_allowed = allowed_weapon_ids(classes, data, old_rules)
        newly_allowed = allowed_weapon_ids(classes, data, effective)
        used_weapons = set(spec.weapon_proficiencies) | set(spec.weapon_specialisations)
        for slot in ("main_hand", "off_hand"):
            item = slot_item(spec, slot, data)
            if isinstance(item, Weapon):
                used_weapons.add(base_weapon_id(item))
        if any((previously_allowed == "all" or weapon in previously_allowed)
               and newly_allowed != "all" and weapon not in newly_allowed for weapon in used_weapons):
            retain("optional_staves", "An equipped or already trained weapon requires the optional class weapon permission.")

    reasons = {field: " ".join(dict.fromkeys(explanations[field]))
               for field in RuleSet.model_fields if getattr(effective, field) != getattr(new_rules, field)
               and field in explanations}
    return effective, reasons


def derive_effective_rules(spec: CharacterSpec, old_rules: RuleSet, new_rules: RuleSet,
                           data: GameData) -> RuleSet:
    """Return referee rules plus the exceptions required by existing choices.

    ``old_rules`` is the character's previous effective rules, including earlier
    server-managed exceptions. Recomputing from the current character removes
    exceptions when their last affected choice has been removed.
    """
    return _derive(spec, old_rules, new_rules, data)[0]


def grandfather_reasons(spec: CharacterSpec, old_rules: RuleSet, new_rules: RuleSet,
                        data: GameData) -> dict[str, str]:
    """Human-readable explanations keyed by each effective RuleSet override."""
    return _derive(spec, old_rules, new_rules, data)[1]


def grandfather_equipment_ids(spec: CharacterSpec, old_campaign_rules: RuleSet,
                              new_campaign_rules: RuleSet, previous_ids, data: GameData) -> list[str]:
    """Remember original instances whose optional wield permission was removed.

    Compare canonical policies, never a character's effective exception. Thus
    later purchases cannot acquire permission merely by surviving until the
    GM's next settings change.
    """
    all_specs = [spec, *(retainer.spec for retainer in spec.retainers)]
    owned = {item.instance_id for owner in all_specs for item in owner.items}
    allowed_ids = set(previous_ids) & owned
    for owner in all_specs:
        classes = [data.classes[e.class_id] for e in owner.classes if e.class_id in data.classes]
        old_allowed = allowed_weapon_ids(classes, data, old_campaign_rules)
        new_allowed = allowed_weapon_ids(classes, data, new_campaign_rules)
        if old_campaign_rules.optional_staves and not new_campaign_rules.optional_staves:
            for instance in owner.items:
                weapon = data.items.get(instance.catalog_id)
                if not isinstance(weapon, Weapon):
                    continue
                base = base_weapon_id(weapon)
                if ((old_allowed == 'all' or base in old_allowed)
                        and new_allowed != 'all' and base not in new_allowed):
                    allowed_ids.add(instance.instance_id)
        if old_campaign_rules.two_weapon_fighting and not new_campaign_rules.two_weapon_fighting:
            if isinstance(slot_item(owner, 'off_hand', data), Weapon):
                allowed_ids.update(item.instance_id for item in owner.items
                                   if item.equip in ('main_hand', 'off_hand'))
    return sorted(allowed_ids)
