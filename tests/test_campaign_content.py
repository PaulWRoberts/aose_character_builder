"""Server-side admission gates preserve existing holdings, never picker trust."""
from dataclasses import replace
from pathlib import Path

import pytest

from aose.data.loader import GameData
from aose.models import CharacterSpec, ClassEntry, ContainerInstance, ItemInstance, MagicItemInstance, Retainer, RuleSet, SpellSource, SpellSourceEntry, SpellSlot
from aose.models.storage import StorageLocation


@pytest.fixture(scope="module")
def data():
    return GameData.load(Path(__file__).parents[1] / "data")


def character(rules=None, **kwargs):
    return CharacterSpec(name="Ada", race_id="human", alignment="neutral",
                         abilities={s:12 for s in ("STR", "INT", "WIS", "DEX", "CON", "CHA")},
                         classes=[ClassEntry(class_id="fighter", hp_rolls=[6])],
                         ruleset=rules or RuleSet(), **kwargs)


def validate(before, after, rules, data, **kwargs):
    from aose.campaigns.content import validate_campaign_acquisitions
    return validate_campaign_acquisitions(before, after, rules, data, **kwargs)


def forbidden(fn):
    from aose.campaigns.content import CampaignContentError
    with pytest.raises(CampaignContentError):
        fn()


def custom_item(data, item_id="torch", **updates):
    item = data.items[item_id].model_copy(update={"source": "blocked", "additional_sources": [], **updates})
    return item, replace(data, items={**data.items, item_id: item})


def test_disabled_existing_item_can_move_equip_consume_or_drop(data):
    item, game = custom_item(data, "sword")
    rules = RuleSet(disabled_content=["blocked:equipment"])
    before = character(rules, items=[ItemInstance(instance_id="old", catalog_id=item.id)])
    moved = before.model_copy(deep=True)
    moved.items[0].location = StorageLocation(kind="stashed")
    validate(before, moved, rules, game)
    equipped = before.model_copy(deep=True)
    equipped.items[0].equip = "main_hand"
    validate(before, equipped, rules, game)
    removed = before.model_copy(update={"items": []})
    validate(before, removed, rules, game)
    damaged = before.model_copy(update={"damage_taken": 2, "notes": "new note"})
    validate(before, damaged, rules, game)


def test_incrementing_disabled_stack_is_new_acquisition(data):
    item, game = custom_item(data)
    rules = RuleSet(disabled_content=["blocked:equipment"])
    before = character(rules, items=[ItemInstance(instance_id="old", catalog_id=item.id, count=5)])
    after = before.model_copy(deep=True)
    after.items[0].count += 1
    forbidden(lambda: validate(before, after, rules, game))


def test_primary_or_reprint_source_can_admit_new_item(data):
    item, game = custom_item(data, additional_sources=["reprint"])
    rules = RuleSet(disabled_content=["blocked:equipment"])
    before = character(rules)
    after = before.model_copy(update={"items": [ItemInstance(instance_id="new", catalog_id=item.id)]})
    validate(before, after, rules, game)
    rules.disabled_content.append("reprint:equipment")
    forbidden(lambda: validate(before, after, rules, game))


def test_use_as_container_and_nested_transfer_are_not_acquisitions(data):
    from aose.models import Container
    container = next(i for i in data.items.values() if isinstance(i, Container))
    item, game = custom_item(data, container.id)
    rules = RuleSet(disabled_content=["blocked:equipment"])
    npc = character()
    before = character(rules, items=[ItemInstance(instance_id="bag", catalog_id=item.id)],
                       retainers=[Retainer(id="npc", spec=npc, loyalty=7, role="Porter")])
    after = before.model_copy(deep=True)
    after.items = []
    after.retainers[0].spec.containers = [ContainerInstance(instance_id="bag", catalog_id=item.id)]
    validate(before, after, rules, game)


def test_new_magic_source_is_gated_but_using_old_charges_is_allowed(data):
    from aose.models import MagicItem
    magic = next(i for i in data.items.values() if isinstance(i, MagicItem))
    item, game = custom_item(data, magic.id)
    rules = RuleSet(disabled_content=["blocked:magic_items"])
    before = character(rules, magic_items=[MagicItemInstance(instance_id="old", catalog_id=item.id, charges_max=3, charges_remaining=3)])
    used = before.model_copy(deep=True)
    used.magic_items[0].charges_remaining = 2
    validate(before, used, rules, game)
    added = used.model_copy(deep=True)
    added.magic_items.append(MagicItemInstance(instance_id="new", catalog_id=item.id))
    forbidden(lambda: validate(before, added, rules, game))


def test_adding_enchantment_to_owned_base_is_a_new_enchantment(data):
    from aose.engine.enchant import compatible_bases
    enchantment = next(e for e in data.enchantments.values() if compatible_bases(e, data))
    base = compatible_bases(enchantment, data)[0]
    enchantment = enchantment.model_copy(update={"source": "blocked"})
    game = replace(data, enchantments={**data.enchantments, enchantment.id: enchantment})
    rules = RuleSet(disabled_content=["blocked:magic_items"])
    before = character(rules, items=[ItemInstance(instance_id="old", catalog_id=base.id)])
    after = before.model_copy(deep=True)
    after.items[0].enchantment_id = enchantment.id
    forbidden(lambda: validate(before, after, rules, game))


def test_new_spell_document_entry_is_gated_without_blocking_old_scroll_move(data):
    spell = next(s for s in data.spells.values() if s.level == 1 and "magic_user" in s.spell_lists)
    spell = spell.model_copy(update={"source": "blocked"})
    game = replace(data, spells={**data.spells, spell.id: spell})
    rules = RuleSet(disabled_content=["blocked:classes"])
    source = SpellSource(instance_id="scroll", kind="scroll", caster_type="arcane", entries=[SpellSourceEntry(spell_id=spell.id)])
    before = character(rules, spell_sources=[source])
    moved = before.model_copy(deep=True)
    moved.spell_sources[0].location = StorageLocation(kind="stashed")
    validate(before, moved, rules, game)
    added = before.model_copy(deep=True)
    added.spell_sources[0].entries.append(SpellSourceEntry(spell_id=spell.id))
    forbidden(lambda: validate(before, added, rules, game))


def test_spell_document_list_source_is_gated(data):
    spell = next(s for s in data.spells.values() if s.level == 1 and s.spell_lists == ["magic_user"])
    lists = {**data.spell_lists, "magic_user": data.spell_lists["magic_user"].model_copy(update={"source": "blocked"})}
    game = replace(data, spell_lists=lists)
    rules = RuleSet(disabled_content=["blocked:classes"])
    before = character(rules)
    after = before.model_copy(update={"spell_sources": [SpellSource(instance_id="scroll", kind="scroll", caster_type="arcane", entries=[SpellSourceEntry(spell_id=spell.id)])]})
    forbidden(lambda: validate(before, after, rules, game))


def test_new_physical_scroll_source_uses_canonical_not_class_grandfather_exception(data):
    spell = next(s for s in data.spells.values() if s.level == 1 and "magic_user" in s.spell_lists)
    spell = spell.model_copy(update={"source": "blocked"})
    game = replace(data, spells={**data.spells, spell.id: spell})
    effective, canonical = RuleSet(), RuleSet(disabled_content=["blocked:classes"])
    before = character(effective)
    source = SpellSource(instance_id="new", kind="scroll", caster_type="arcane", entries=[SpellSourceEntry(spell_id=spell.id)])
    after = before.model_copy(update={"spell_sources": [source]})
    forbidden(lambda: validate(before, after, effective, game, canonical_rules=canonical))


def test_standard_books_rule_does_not_forbid_possessing_a_found_spell_book(data):
    spell = next(s for s in data.spells.values() if s.level == 1 and "magic_user" in s.spell_lists)
    before = character(RuleSet(advanced_spell_books=False))
    source = SpellSource(instance_id="book", kind="spellbook", caster_type="arcane", entries=[SpellSourceEntry(spell_id=spell.id)])
    after = before.model_copy(update={"spell_sources": [source]})
    validate(before, after, before.ruleset, data)


@pytest.mark.parametrize("kind", ["class", "race"])
def test_creation_rejects_disabled_identity_sources(data, kind):
    from aose.campaigns.content import validate_campaign_creation
    spec = character()
    rules = RuleSet(disabled_content=["blocked:classes"])
    game = (replace(data, classes={**data.classes, "fighter": data.classes["fighter"].model_copy(update={"source": "blocked"})})
            if kind == "class" else replace(data, races={**data.races, "human": data.races["human"].model_copy(update={"source": "blocked"})}))
    forbidden(lambda: validate_campaign_creation(spec, rules, game))


def test_basic_race_as_class_uses_class_source_for_derived_race(data):
    from aose.campaigns.content import validate_campaign_creation
    rules = RuleSet(separate_race_class=False, disabled_content=["ose_advanced_fantasy:classes"])
    spec = character(rules)
    spec.race_id = "dwarf"
    spec.classes = [ClassEntry(class_id="dwarf", hp_rolls=[6])]
    validate_campaign_creation(spec, rules, data)


def test_new_retainer_class_is_gated_while_existing_retainer_level_up_remains_allowed(data):
    cls = data.classes["fighter"].model_copy(update={"source": "blocked"})
    game = replace(data, classes={**data.classes, cls.id: cls})
    rules = RuleSet(disabled_content=["blocked:classes"])
    before = character(rules)
    after = before.model_copy(deep=True)
    after.retainers = [Retainer(id="new", spec=character(), loyalty=7, role="")]
    forbidden(lambda: validate(before, after, rules, game))
    before.retainers = after.retainers
    after = before.model_copy(deep=True)
    after.retainers[0].spec.classes[0].level = 2
    validate(before, after, rules, game)


@pytest.mark.parametrize("choice", ["talent", "proficiency", "cantrip"])
def test_effective_grandfather_flags_do_not_admit_new_optional_choices(data, choice):
    effective = RuleSet(combat_talents=True, weapon_proficiency=True, cantrips=True)
    canonical = RuleSet()
    before = character(effective, feature_choices={"combat_talents": ["cleave"]}, weapon_proficiencies=["sword"])
    after = before.model_copy(deep=True)
    if choice == "talent":
        after.feature_choices["combat_talents"].append("defender")
    elif choice == "proficiency":
        after.weapon_proficiencies.append("dagger")
    else:
        ids = [s.id for s in data.spells.values() if s.level == 0 and "magic_user" in s.spell_lists and s.id != "read_magic_cantrip"][:2]
        before.classes = [ClassEntry(class_id="magic_user", hp_rolls=[4], spellbook=ids[:1])]
        after.classes = [ClassEntry(class_id="magic_user", hp_rolls=[4], spellbook=ids)]
    forbidden(lambda: validate(before, after, effective, data, canonical_rules=canonical))


def test_known_and_automatic_cantrips_can_still_be_memorized(data):
    effective = RuleSet(cantrips=True, read_magic_cantrip=True)
    before = character(effective)
    before.classes = [ClassEntry(class_id="magic_user", hp_rolls=[4])]
    after = before.model_copy(deep=True)
    after.classes[0].slots = [SpellSlot(level=0, spell_id="read_magic_cantrip")]
    validate(before, after, effective, data, canonical_rules=RuleSet())


def test_grandfathered_advanced_book_cannot_grow_beyond_canonical_standard_cap(data):
    ids = [s.id for s in data.spells.values() if s.level == 1 and "magic_user" in s.spell_lists][:4]
    effective, canonical = RuleSet(advanced_spell_books=True), RuleSet(advanced_spell_books=False)
    before = character(effective)
    before.classes = [ClassEntry(class_id="magic_user", hp_rolls=[4], spellbook=ids[:3])]
    validate(before, before.model_copy(update={"damage_taken": 1}), effective, data, canonical_rules=canonical)
    after = before.model_copy(deep=True)
    after.classes[0].spellbook.append(ids[3])
    forbidden(lambda: validate(before, after, effective, data, canonical_rules=canonical))


def test_stable_item_allowlist_prevents_purchase_then_optional_equip_laundering(data):
    from aose.engine.proficiency import allowed_weapon_ids
    effective, canonical = RuleSet(optional_staves=True), RuleSet(optional_staves=False)
    cls = next(c for c in data.classes.values() if c.optional_weapons_allowed and allowed_weapon_ids([c], data, effective) != allowed_weapon_ids([c], data, canonical))
    weapon_id = next(i for i in allowed_weapon_ids([cls], data, effective) if i not in allowed_weapon_ids([cls], data, canonical))
    before = character(effective, items=[ItemInstance(instance_id="old", catalog_id=weapon_id), ItemInstance(instance_id="bought-later", catalog_id=weapon_id)])
    before.classes = [ClassEntry(class_id=cls.id, hp_rolls=[4])]
    after = before.model_copy(deep=True)
    after.items[0].equip = "main_hand"
    validate(before, after, effective, data, canonical_rules=canonical, grandfathered_items={"old"})
    after.items[0].equip = None
    after.items[1].equip = "main_hand"
    forbidden(lambda: validate(before, after, effective, data, canonical_rules=canonical, grandfathered_items={"old"}))


def test_stable_item_allowlist_also_limits_new_offhand_weapon_choices(data):
    effective, canonical = RuleSet(two_weapon_fighting=True), RuleSet(two_weapon_fighting=False)
    before = character(effective, items=[ItemInstance(instance_id="old", catalog_id="dagger"), ItemInstance(instance_id="later", catalog_id="dagger")])
    after = before.model_copy(deep=True)
    after.items[0].equip = "off_hand"
    validate(before, after, effective, data, canonical_rules=canonical, grandfathered_items={"old"})
    after.items[0].equip = None
    after.items[1].equip = "off_hand"
    forbidden(lambda: validate(before, after, effective, data, canonical_rules=canonical, grandfathered_items={"old"}))


def test_no_data_change_signal_ignores_movement_use_notes_and_removal(data):
    from aose.campaigns.content import campaign_acquisitions_changed
    before = character(items=[ItemInstance(instance_id="old", catalog_id="torch", count=3)])
    after = before.model_copy(deep=True)
    after.items[0].location = StorageLocation(kind="stashed")
    after.items[0].count -= 1
    after.damage_taken = 1
    after.notes = "new"
    assert not campaign_acquisitions_changed(before, after)
    after.items[0].count = 4
    assert campaign_acquisitions_changed(before, after)
    after.items[0].count = 3
    after.items[0].equip = "main_hand"
    assert campaign_acquisitions_changed(before, after)
