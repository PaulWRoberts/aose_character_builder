"""Explicit game-state allowlist for every campaign sheet renderer.

Do not derive this from model fields: newly introduced owner data must receive
a privacy decision before it can appear on a campaign page.
"""
from copy import deepcopy

from aose.models import CharacterSpec


CHARACTER_FIELDS = (
    'name', 'abilities', 'race_id', 'alignment', 'carrying_treasure',
    'damage_taken', 'pending_level_up', 'pending_rest_heal',
    'temp_ability_modifiers', 'secondary_skills', 'other_possessions',
    'languages', 'weapon_proficiencies', 'weapon_specialisations',
    'feature_choices', 'choice_params', 'innate_uses',
)
RULE_FIELDS = (
    'ascending_ac', 'secondary_skills', 'weapon_proficiency', 'multiclassing',
    'reroll_1s_2s_hp_l1', 'separate_race_class', 'lift_demihuman_restrictions',
    'variable_weapon_damage', 'advanced_spell_books', 'human_racial_abilities',
    'strict_mode', 'optional_staves', 'two_weapon_fighting',
    'individual_initiative', 'combat_talents', 'cantrips', 'read_magic_cantrip',
    'encumbrance', 'disabled_content',
)
LIST_FIELDS = {
    'classes': ('class_id', 'level', 'xp', 'hp_rolls', 'spellbook', 'powers_used'),
    'coins': ('denom', 'count'),
    'items': ('instance_id', 'catalog_id', 'enchantment_id', 'count', 'equip',
              'tailored', 'loaded_ammo_id', 'charges_max', 'charges_remaining',
              'identified', 'appearance'),
    'magic_items': ('instance_id', 'catalog_id', 'equipped', 'charges_max', 'charges_remaining',
                    'identified', 'appearance'),
    'containers': ('instance_id', 'catalog_id'),
    'animals': ('instance_id', 'catalog_id', 'name', 'hp_damage', 'armor_id'),
    'vehicles': ('instance_id', 'catalog_id', 'name', 'hull_max', 'hull_damage', 'extra_animals'),
    'spell_sources': ('instance_id', 'kind', 'caster_type', 'name', 'language', 'unlocked'),
    'gems': ('instance_id', 'value', 'count', 'label'),
    'jewellery': ('instance_id', 'value', 'damaged', 'label'),
}


def _select(value, fields):
    return {key: deepcopy(value[key]) for key in fields if key in value}


def _character(value):
    result = _select(value, CHARACTER_FIELDS)
    result['ruleset'] = _select(value.get('ruleset', {}), RULE_FIELDS)
    for key, fields in LIST_FIELDS.items():
        result[key] = []
        for entry in value.get(key, []):
            row = _select(entry, fields)
            if 'location' in entry:
                row['location'] = _select(entry['location'], ('kind', 'id'))
            if key in ('items', 'magic_items'):
                row['extra_modifiers'] = [
                    _select(modifier, ('target', 'op', 'value', 'condition', 'source'))
                    for modifier in entry.get('extra_modifiers', [])
                ]
            if key == 'classes':
                row['slots'] = [_select(slot, ('level', 'spell_id', 'reversed', 'spent'))
                                for slot in entry.get('slots', [])]
            if key == 'spell_sources':
                row['entries'] = [_select(spell, ('spell_id', 'copy_failed'))
                                  for spell in entry.get('entries', [])]
            result[key].append(row)
    result['retainers'] = [
        {**_select(retainer, ('id', 'loyalty')), 'spec': _character(retainer['spec'])}
        for retainer in value.get('retainers', [])
    ]
    return result


def campaign_spec(spec: CharacterSpec) -> CharacterSpec:
    """Return an independent, validated game-only character, including NPCs."""
    return CharacterSpec.model_validate(_character(spec.model_dump(mode='json')))


project_character = campaign_spec
