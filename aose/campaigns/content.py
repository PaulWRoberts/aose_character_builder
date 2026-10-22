"""Admission checks for campaign character creation and later acquisitions.

The current campaign policy controls new choices. Existing character state is
compared by ownership totals so moving or consuming grandfathered possessions
does not become a new acquisition. Display/casting compatibility rules and the
referee's canonical policy are deliberately separate inputs.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Collection

from aose.data.loader import GameData
from aose.engine import enchant, spells
from aose.engine.features import is_race_as_class
from aose.engine.proficiency import allowed_weapon_ids, base_weapon_id
from aose.engine.sources import class_available, class_allowed_for_race, class_level_cap, content_enabled, race_available
from aose.models import CharacterSpec, RuleSet, Weapon


class CampaignContentError(ValueError):
    """A new choice is unavailable under the referee's campaign policy."""


def _worlds(spec, path=()):
    yield path, spec
    for retainer in spec.retainers:
        yield from _worlds(retainer.spec, (*path, retainer.id))


def _facts(spec):
    facts = {key: Counter() for key in (
        "catalog", "enchantments", "documents", "document_entries", "classes", "races",
        "known", "choices", "proficiencies", "skills", "slots", "equipped",
    )}
    if spec is None:
        return facts
    for path, world in _worlds(spec):
        facts["races"][path, world.race_id] += 1
        for collection in (world.items, world.containers, world.magic_items, world.animals, world.vehicles):
            for item in collection:
                count = getattr(item, "count", 1)
                facts["catalog"][item.catalog_id] += count
                enchantment_id = getattr(item, "enchantment_id", None)
                if enchantment_id:
                    facts["enchantments"][item.catalog_id, enchantment_id] += count
                if getattr(item, "equip", None):
                    facts["equipped"][path, item.instance_id, item.catalog_id, enchantment_id, item.equip] += 1
        for animal in world.animals:
            if animal.armor_id:
                facts["catalog"][animal.armor_id] += 1
        for source in world.spell_sources:
            facts["documents"][source.kind, source.caster_type] += 1
            for entry in source.entries:
                facts["document_entries"][source.kind, source.caster_type, entry.spell_id] += 1
        for entry in world.classes:
            facts["classes"][path, entry.class_id] += 1
            for spell_id in entry.spellbook:
                facts["known"][path, entry.class_id, spell_id] += 1
            for slot in entry.slots:
                if slot.spell_id:
                    facts["slots"][path, entry.class_id, slot.level, slot.spell_id] += 1
        for group_id, chosen in world.feature_choices.items():
            for option_id in chosen:
                facts["choices"][path, group_id, option_id] += 1
        for kind, values in (("trained", world.weapon_proficiencies), ("specialised", world.weapon_specialisations)):
            for weapon_id in values:
                facts["proficiencies"][path, kind, weapon_id] += 1
        for skill in world.secondary_skills:
            facts["skills"][path, skill] += 1
    return facts


def campaign_acquisitions_changed(before: CharacterSpec, after: CharacterSpec) -> bool:
    """Whether catalog data is required to authorize this mutation.

    Location, note, charge, HP and removal-only changes are deliberately absent.
    Equipment changes count because optional wielding permissions may differ
    from the compatibility settings retained on an existing character.
    """
    previous, current = _facts(before), _facts(after)
    return any(current[key] - previous[key] for key in current)


def _catalog(catalog_id, rules, data):
    item = data.items.get(catalog_id)
    if item is None:
        raise CampaignContentError(f"Unknown item {catalog_id!r}.")
    category = "magic_items" if item.magic or item.item_type == "magic" else "equipment"
    if not any(content_enabled(source, category, rules) for source in (item.source, *item.additional_sources)):
        raise CampaignContentError(f"{item.name} is unavailable under campaign content rules.")
    return item


def _enchantment(base_id, enchantment_id, rules, data):
    base, entry = data.items.get(base_id), data.enchantments.get(enchantment_id)
    if base is None or entry is None or not enchant.is_compatible(base, entry):
        raise CampaignContentError("Choose a valid base item and compatible enchantment.")
    if not content_enabled(entry.source, "magic_items", rules):
        raise CampaignContentError("This enchantment is unavailable under campaign content rules.")


def _spell(spell_id, rules, data, *, caster_type=None, class_lists=None, choices=None):
    spell = data.spells.get(spell_id)
    if spell is None:
        raise CampaignContentError(f"Unknown spell {spell_id!r}.")
    if not content_enabled(spell.source, "classes", rules):
        raise CampaignContentError(f"{spell.name} is unavailable under campaign content rules.")
    enabled = [data.spell_lists[lid] for lid in spell.spell_lists if lid in data.spell_lists
               and (class_lists is None or lid in class_lists)
               and (caster_type is None or data.spell_lists[lid].caster_type == caster_type)
               and content_enabled(data.spell_lists[lid].source, "classes", rules)]
    if not enabled:
        raise CampaignContentError(f"{spell.name} has no available campaign spell list.")
    if spell.level == 0 and not (choices or rules).cantrips:
        raise CampaignContentError("The campaign does not allow acquiring new cantrips.")
    return spell


def _identity(world, path, rules, data, new_classes, new_race, creation):
    for entry in world.classes:
        if entry.class_id not in new_classes:
            continue
        cls = data.classes.get(entry.class_id)
        if cls is None or not class_available(cls, rules):
            raise CampaignContentError("This class is unavailable under campaign content rules.")
        if creation and not path and cls.id == "normal_human":
            raise CampaignContentError("Choose a player character class.")
        race = data.races.get(world.race_id)
        if rules.separate_race_class and race is not None:
            if not class_allowed_for_race(cls.id, race, rules):
                raise CampaignContentError("This race and class combination is unavailable under campaign rules.")
            cap = class_level_cap(race, cls.id, rules)
            if cap is not None and entry.level > cap:
                raise CampaignContentError("This class exceeds the campaign's racial level limit.")
    if new_classes and len(world.classes) > 1 and not (rules.multiclassing and rules.separate_race_class):
        raise CampaignContentError("The campaign does not allow choosing multiple classes.")
    if new_race:
        race = data.races.get(world.race_id)
        if race is None:
            raise CampaignContentError("Choose a valid race.")
        # Basic's racial identity is derived from the class. Its linked Race
        # can come from Advanced data even when the classic class is enabled.
        if rules.separate_race_class and not race_available(race, rules):
            raise CampaignContentError("This race is unavailable under campaign content rules.")


def _choice(world, group_id, option_id, rules, data):
    owners = [data.classes[entry.class_id] for entry in world.classes if entry.class_id in data.classes]
    if not is_race_as_class(world, data) and world.race_id in data.races:
        owners.append(data.races[world.race_id])
    group = next((g for owner in owners for g in owner.feature_choices if g.id == group_id), None)
    option = next((o for o in group.options if o.id == option_id), None) if group else None
    if option is None:
        raise CampaignContentError("Choose a valid class or race feature option.")
    if group.requires_rule and not getattr(rules, group.requires_rule, False):
        raise CampaignContentError(f"The campaign does not allow new {group.name} choices.")
    if option.excluded_when_rule and getattr(rules, option.excluded_when_rule, False):
        raise CampaignContentError(f"{option.name} is unavailable under current campaign rules.")
    required = (option.mechanical or {}).get("requires_rule")
    if required and not getattr(rules, required, False):
        raise CampaignContentError(f"{option.name} requires a rule the campaign has disabled.")
    return option


def _talent_specialisation(world, rules, data):
    for group_id, selected in world.feature_choices.items():
        for option_id in selected:
            try:
                option = _choice(world, group_id, option_id, rules, data)
            except CampaignContentError:
                continue
            if option.param is not None and option.param.kind == "weapon":
                return True
    return False


def _allowed(weapon_id, allowance):
    return allowance == "all" or weapon_id in allowance


def _validate(before, after, rules, data, canonical, grandfathered_items, creation=False):
    old, new = _facts(before), _facts(after)
    additions = {key: new[key] - old[key] for key in new}
    worlds = dict(_worlds(after))
    previous_worlds = dict(_worlds(before)) if before is not None else {}
    for catalog_id in additions["catalog"]:
        _catalog(catalog_id, canonical, data)
    for base_id, enchantment_id in additions["enchantments"]:
        _enchantment(base_id, enchantment_id, canonical, data)
    for _, caster_type, spell_id in additions["document_entries"]:
        _spell(spell_id, canonical, data, caster_type=caster_type)
    for path, world in worlds.items():
        new_classes = {class_id for owner, class_id in additions["classes"] if owner == path}
        _identity(world, path, canonical, data, new_classes, (path, world.race_id) in additions["races"], creation)
    for path, class_id, spell_id in additions["known"]:
        cls = data.classes.get(class_id)
        if cls is None:
            raise CampaignContentError("Choose a valid casting class.")
        _spell(spell_id, rules, data, class_lists=set(cls.spell_lists), choices=canonical)
    if additions["known"] and not canonical.advanced_spell_books:
        for path, world in worlds.items():
            previous = previous_worlds.get(path)
            for entry in world.classes:
                cls = data.classes.get(entry.class_id)
                if cls is None or spells.caster_type_of(cls, data) != "arcane":
                    continue
                old_entry = next((e for e in previous.classes if e.class_id == entry.class_id), None) if previous else None
                def book_counts(ids):
                    return Counter(data.spells[sid].level for sid in ids if sid in data.spells
                                   and not (canonical.cantrips and canonical.read_magic_cantrip and sid == spells.READ_MAGIC_CANTRIP_ID))
                old_counts = book_counts(old_entry.spellbook if old_entry else [])
                counts = book_counts(entry.spellbook)
                caps = spells.memorizable_slots(entry, cls, data, canonical)
                if any(count > max(old_counts[level], caps.get(level, 0)) for level, count in counts.items()):
                    raise CampaignContentError("New spells exceed the campaign's standard spell-book limit; existing known spells are retained.")
    for path, group_id, option_id in additions["choices"]:
        _choice(worlds[path], group_id, option_id, canonical, data)
    for path, kind, weapon_id in additions["proficiencies"]:
        world = worlds[path]
        classes = [data.classes[e.class_id] for e in world.classes if e.class_id in data.classes]
        talent = kind == "specialised" and _talent_specialisation(world, canonical, data)
        if not canonical.weapon_proficiency and not talent:
            raise CampaignContentError("The campaign does not allow choosing new weapon proficiencies.")
        weapon = data.items.get(weapon_id)
        if not isinstance(weapon, Weapon) or not _allowed(base_weapon_id(weapon), allowed_weapon_ids(classes, data, canonical)):
            raise CampaignContentError("This trained weapon is unavailable under current campaign class permissions.")
    if additions["skills"] and not canonical.secondary_skills:
        raise CampaignContentError("The campaign does not allow choosing new secondary skills.")
    for path, class_id, level, spell_id in additions["slots"]:
        if level != 0 or canonical.cantrips:
            continue
        previous = previous_worlds.get(path)
        entry = next((e for e in previous.classes if e.class_id == class_id), None) if previous else None
        cls = data.classes.get(class_id)
        known = {s.id for s in spells.known_spells(entry, cls, data, rules)} if entry and cls else set()
        if spell_id not in known:
            raise CampaignContentError("Only an already known grandfathered cantrip may be prepared.")
    grandfathered = set(grandfathered_items)
    for path, instance_id, catalog_id, enchantment_id, slot in additions["equipped"]:
        world = worlds[path]
        item = next(i for i in world.items if i.instance_id == instance_id)
        weapon = enchant.resolve_instance(item, data) if enchantment_id else data.items.get(catalog_id)
        if not isinstance(weapon, Weapon):
            continue
        if slot == "off_hand" and not canonical.two_weapon_fighting:
            if not rules.two_weapon_fighting or instance_id not in grandfathered:
                raise CampaignContentError("The campaign does not allow a new off-hand weapon choice.")
        classes = [data.classes[e.class_id] for e in world.classes if e.class_id in data.classes]
        weapon_id = base_weapon_id(weapon)
        if (_allowed(weapon_id, allowed_weapon_ids(classes, data, rules))
            and not _allowed(weapon_id, allowed_weapon_ids(classes, data, canonical))
            and instance_id not in grandfathered):
            raise CampaignContentError("Only the original grandfathered weapon may use this optional class permission.")


def validate_campaign_creation(spec: CharacterSpec, rules: RuleSet, data: GameData) -> None:
    """Validate all starting choices against the canonical campaign policy."""
    _validate(None, spec, rules, data, rules, (), creation=True)


def validate_campaign_acquisitions(before: CharacterSpec, after: CharacterSpec,
                                   rules: RuleSet, data: GameData, *,
                                   canonical_rules: RuleSet | None = None,
                                   grandfathered_items: Collection[str] = ()) -> None:
    """Validate only additions, retaining legitimate existing choices and uses.

    ``rules`` is the previous effective ruleset for established character
    progression. ``canonical_rules`` controls new optional choices and sources
    for tangible acquisitions. Stable server-recorded item identities authorize
    re-equipping original compatible gear, without allowing later purchases to
    inherit that exception.
    """
    _validate(before, after, rules, data, canonical_rules or rules, grandfathered_items)
