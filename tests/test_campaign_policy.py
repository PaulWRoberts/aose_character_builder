"""Only existing, actually used choices create campaign-rule exceptions."""
from dataclasses import replace
from pathlib import Path

import pytest

from aose.data.loader import GameData
from aose.engine.hp import max_hp
from aose.engine.spells import known_spells, memorizable_slots
from aose.models import CharacterSpec, ClassEntry, ItemInstance, RuleSet, SpellSlot
from aose.models.choice import ChoiceOption, FeatureChoice


@pytest.fixture(scope="module")
def data():
    return GameData.load(Path(__file__).parents[1] / "data")


def character(rules=None, race="human", classes=None, **updates):
    return CharacterSpec(
        name="Ada", race_id=race, alignment="neutral",
        abilities={"STR": 14, "INT": 14, "WIS": 12, "DEX": 12, "CON": 12, "CHA": 12},
        classes=classes or [ClassEntry(class_id="fighter", hp_rolls=[6])],
        ruleset=rules or RuleSet(), **updates,
    )


def derive(spec, new, data):
    from aose.campaigns.policy import derive_effective_rules
    return derive_effective_rules(spec, spec.ruleset, new, data)


def test_grandfather_equipment_ids_do_not_launder_later_purchases(data):
    from aose.campaigns.policy import grandfather_equipment_ids
    old = RuleSet(optional_staves=True)
    new = RuleSet(optional_staves=False)
    spec = character(old, classes=[ClassEntry(class_id='magic_user', hp_rolls=[4])], items=[
        ItemInstance(instance_id='original-staff', catalog_id='staff', equip='main_hand')])
    approved = grandfather_equipment_ids(spec, old, new, [], data)
    assert approved == ['original-staff']
    spec.items.append(ItemInstance(instance_id='new-staff', catalog_id='staff'))
    assert grandfather_equipment_ids(spec, new, new, approved, data) == ['original-staff']
    spec.items = [item for item in spec.items if item.instance_id != 'original-staff']
    assert grandfather_equipment_ids(spec, new, new, approved, data) == []


def test_generic_preferences_and_creation_hp_flags_follow_referee(data):
    old = RuleSet(ascending_ac=False, encumbrance="basic", variable_weapon_damage=False,
                  individual_initiative=False, strict_mode=True, reroll_1s_2s_hp_l1=True)
    spec = character(old)
    snapshot = spec.model_dump(mode="json")
    new = old.model_copy(update={"ascending_ac": True, "encumbrance": "detailed", "variable_weapon_damage": True,
                                 "individual_initiative": True, "strict_mode": False, "reroll_1s_2s_hp_l1": False})
    effective = derive(spec, new, data)
    assert effective == new
    assert spec.model_dump(mode="json") == snapshot
    updated = spec.model_copy(update={"ruleset": effective})
    assert max_hp(updated, data) == max_hp(spec, data)
    effective.disabled_content.append("later:equipment")
    assert "later:equipment" not in new.disabled_content


def test_existing_class_and_race_source_exceptions_do_not_reenable_owned_item_sources(data):
    cls = data.classes["fighter"].model_copy(update={"id": "custom-class", "source": "class-book"})
    race = data.races["human"].model_copy(update={"id": "custom-race", "source": "race-book"})
    game = replace(data, classes={**data.classes, cls.id: cls}, races={**data.races, race.id: race})
    spec = character(race=race.id, classes=[ClassEntry(class_id=cls.id, hp_rolls=[6])],
                     items=[ItemInstance(instance_id="existing-item", catalog_id="sword")])
    disabled = ["class-book:classes", "race-book:classes", "unrelated:classes", "class-book:equipment",
                "class-book:magic_items", "item-book:equipment", "item-book:magic_items"]
    effective = derive(spec, RuleSet(disabled_content=disabled), game)
    assert effective.disabled_content == disabled[2:]
    assert spec.items[0].instance_id == "existing-item"


def test_multiple_classes_retain_multiclass_rule_and_split_mode(data):
    spec = character(RuleSet(multiclassing=True), race="elf", classes=[
        ClassEntry(class_id="fighter", hp_rolls=[6]), ClassEntry(class_id="magic_user", hp_rolls=[3])])
    effective = derive(spec, RuleSet(multiclassing=False, separate_race_class=False), data)
    assert effective.multiclassing and effective.separate_race_class


def test_unused_multiclass_rule_can_turn_off(data):
    spec = character(RuleSet(multiclassing=True))
    assert not derive(spec, RuleSet(multiclassing=False), data).multiclassing


def test_race_as_class_cannot_be_reinterpreted_as_split(data):
    spec = character(RuleSet(separate_race_class=False), race="dwarf",
                     classes=[ClassEntry(class_id="dwarf", hp_rolls=[6])])
    assert not derive(spec, RuleSet(separate_race_class=True), data).separate_race_class


def test_split_demihuman_identity_cannot_be_reinterpreted_as_basic_human(data):
    spec = character(race="dwarf")
    assert derive(spec, RuleSet(separate_race_class=False), data).separate_race_class


def test_plain_human_single_class_can_accept_basic_mode(data):
    assert not derive(character(), RuleSet(separate_race_class=False), data).separate_race_class


@pytest.mark.parametrize("invalid_class,level", [(True, 1), (False, 8)])
def test_lift_restrictions_retained_only_for_existing_class_or_level_conflict(data, invalid_class, level):
    race = data.races["dwarf"].model_copy(update={
        "id": "policy-race", "allowed_classes": ["cleric"] if invalid_class else ["fighter"],
        "class_level_caps": {"fighter": 5}})
    game = replace(data, races={**data.races, race.id: race})
    spec = character(RuleSet(lift_demihuman_restrictions=True), race=race.id,
                     classes=[ClassEntry(class_id="fighter", level=level, hp_rolls=[6])])
    assert derive(spec, RuleSet(lift_demihuman_restrictions=False), game).lift_demihuman_restrictions


def test_lift_restrictions_turns_off_when_existing_class_and_level_are_legal(data):
    assert not derive(character(RuleSet(lift_demihuman_restrictions=True)), RuleSet(), data).lift_demihuman_restrictions


def test_secondary_skills_and_proficiencies_retained_only_when_selected(data):
    old = RuleSet(secondary_skills=True, weapon_proficiency=True)
    used = character(old, secondary_skills=["Fisher"], weapon_proficiencies=["sword"])
    result = derive(used, RuleSet(), data)
    assert result.secondary_skills and result.weapon_proficiency
    result = derive(character(old), RuleSet(), data)
    assert not result.secondary_skills and not result.weapon_proficiency


def test_choice_rule_and_conflicting_option_gate_follow_data(data):
    group = FeatureChoice(id="policy-choices", name="Chosen talent", requires_rule="combat_talents",
                          options=[ChoiceOption(id="learned", name="Learned", excluded_when_rule="weapon_proficiency")])
    cls = data.classes["fighter"].model_copy(update={"id": "policy-class", "feature_choices": [group]})
    game = replace(data, classes={**data.classes, cls.id: cls})
    old = RuleSet(combat_talents=True, weapon_proficiency=False)
    spec = character(old, classes=[ClassEntry(class_id=cls.id, hp_rolls=[6])], feature_choices={group.id: ["learned"]})
    effective = derive(spec, RuleSet(combat_talents=False, weapon_proficiency=True), game)
    assert effective.combat_talents and not effective.weapon_proficiency
    unused = spec.model_copy(update={"feature_choices": {}})
    effective = derive(unused, RuleSet(combat_talents=False, weapon_proficiency=True), game)
    assert not effective.combat_talents and effective.weapon_proficiency


def test_optional_racial_benefits_are_earned_from_race_data(data):
    old = RuleSet(human_racial_abilities=True, lift_demihuman_restrictions=True)
    spec = character(old)
    effective = derive(spec, RuleSet(), data)
    assert effective.human_racial_abilities
    assert not effective.lift_demihuman_restrictions
    without_optional_features = character(old, race="dwarf")
    assert not derive(without_optional_features, RuleSet(), data).human_racial_abilities


def arcane(old=None, book=None, slots=None):
    return character(old, classes=[ClassEntry(class_id="magic_user", hp_rolls=[4],
                                             spellbook=book or [], slots=slots or [])])


def test_known_cantrip_and_prepared_cantrip_keep_accessible_slots(data):
    spell = next(s for s in data.spells.values() if s.level == 0 and "magic_user" in s.spell_lists and s.id != "read_magic_cantrip")
    old = RuleSet(cantrips=True)
    for spec in (arcane(old, book=[spell.id]), arcane(old, slots=[SpellSlot(level=0, spell_id=spell.id)])):
        effective = derive(spec, RuleSet(cantrips=False), data)
        assert effective.cantrips
        assert memorizable_slots(spec.classes[0], data.classes["magic_user"], data, effective)[0] > 0
    assert not derive(arcane(old), RuleSet(cantrips=False), data).cantrips


def test_automatic_read_magic_cantrip_stays_known_after_rule_disabled(data):
    old = RuleSet(cantrips=True, read_magic_cantrip=True)
    spec = arcane(old)
    effective = derive(spec, RuleSet(cantrips=False, read_magic_cantrip=False), data)
    assert effective.cantrips and effective.read_magic_cantrip
    assert "read_magic_cantrip" in {s.id for s in known_spells(spec.classes[0], data.classes["magic_user"], data, effective)}


def test_enabling_read_magic_cantrip_does_not_hide_existing_level_one_choice(data):
    spec = arcane(RuleSet(cantrips=True), book=["magic_user_read_magic"],
                  slots=[SpellSlot(level=1, spell_id="magic_user_read_magic")])
    effective = derive(spec, RuleSet(cantrips=True, read_magic_cantrip=True), data)
    assert not effective.read_magic_cantrip
    assert "magic_user_read_magic" in {s.id for s in known_spells(spec.classes[0], data.classes["magic_user"], data, effective)}


def test_advanced_book_only_stays_enabled_for_existing_over_cap_book(data):
    spells = [s.id for s in data.spells.values() if s.level == 1 and "magic_user" in s.spell_lists][:3]
    old = RuleSet(advanced_spell_books=True)
    assert derive(arcane(old, book=spells), RuleSet(advanced_spell_books=False), data).advanced_spell_books
    assert not derive(arcane(old, book=spells[:1]), RuleSet(advanced_spell_books=False), data).advanced_spell_books
    assert derive(arcane(RuleSet(), book=spells[:1]), RuleSet(advanced_spell_books=True), data).advanced_spell_books


def test_offhand_weapon_preserves_current_configuration_but_shield_does_not(data):
    from aose.models import Armor, Weapon
    weapon = next(i for i in data.items.values() if isinstance(i, Weapon))
    shield = next(i for i in data.items.values() if isinstance(i, Armor) and i.is_shield)
    old = RuleSet(two_weapon_fighting=True)
    spec = character(old, items=[ItemInstance(instance_id="offhand", catalog_id=weapon.id, equip="off_hand")])
    assert derive(spec, RuleSet(two_weapon_fighting=False), data).two_weapon_fighting
    spec.items[0].catalog_id = shield.id
    assert not derive(spec, RuleSet(two_weapon_fighting=False), data).two_weapon_fighting


def test_optional_weapon_permission_only_retained_for_equipped_or_trained_weapon(data):
    from aose.engine.proficiency import allowed_weapon_ids
    old = RuleSet(optional_staves=True)
    cls = next(c for c in data.classes.values() if c.optional_weapons_allowed and allowed_weapon_ids([c], data, old) != allowed_weapon_ids([c], data, RuleSet()))
    old_allowed = allowed_weapon_ids([cls], data, old)
    new_allowed = allowed_weapon_ids([cls], data, RuleSet())
    weapon_id = next(w for w in old_allowed if w not in new_allowed)
    spec = character(old, classes=[ClassEntry(class_id=cls.id, hp_rolls=[4])],
                     items=[ItemInstance(instance_id="staff", catalog_id=weapon_id, equip="main_hand")])
    assert derive(spec, RuleSet(optional_staves=False), data).optional_staves
    spec.items[0].equip = None
    assert not derive(spec, RuleSet(optional_staves=False), data).optional_staves
    spec.weapon_proficiencies = [weapon_id]
    assert derive(spec, RuleSet(optional_staves=False), data).optional_staves


def test_existing_overrides_are_recomputed_and_reasons_match_effective_differences(data):
    from aose.campaigns.policy import grandfather_reasons
    old = RuleSet(secondary_skills=True, multiclassing=True)
    spec = character(old, secondary_skills=["Fisher"])
    new = RuleSet()
    result = derive(spec, new, data)
    reasons = grandfather_reasons(spec, old, new, data)
    assert set(reasons) == {field for field in RuleSet.model_fields if getattr(result, field) != getattr(new, field)}
    assert reasons["secondary_skills"]
    assert not result.multiclassing
    spec.secondary_skills = []
    assert derive(spec, new, data) == new
