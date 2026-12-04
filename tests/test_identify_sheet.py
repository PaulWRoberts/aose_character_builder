"""Sheets and export disguise unidentified magic; stats stay identical."""
import json
from pathlib import Path

import pytest

from aose.data.loader import GameData
from aose.models import CharacterSpec, ClassEntry
from aose.models.character import ItemInstance, MagicItemInstance
from aose.sheet.view import build_sheet


@pytest.fixture(scope="module")
def data():
    return GameData.load(Path(__file__).parents[1] / "data")


def armed_spec():
    return CharacterSpec(
        name="Ada", race_id="human", alignment="neutral",
        abilities={"STR": 12, "INT": 10, "WIS": 10, "DEX": 10, "CON": 10, "CHA": 10},
        classes=[ClassEntry(class_id="fighter", hp_rolls=[8])],
        items=[ItemInstance(instance_id="sw1", catalog_id="sword", enchantment_id="sword_plus_1",
                            equip="main_hand", identified=False),
               ItemInstance(instance_id="p1", catalog_id="potion_clairaudience", count=2,
                            identified=False)],
        magic_items=[
            MagicItemInstance(instance_id="ring1", catalog_id="ring_protection_plus_1",
                              equipped=True, identified=False),
            MagicItemInstance(instance_id="wand1", catalog_id="wand_cold", identified=False,
                              charges_max=10, charges_remaining=10)])


def test_sheet_stats_match_when_disguised(data):
    spec = armed_spec()
    hidden, shown = build_sheet(spec, data), build_sheet(spec, data, reveal=True)
    assert (hidden.ac_descending, hidden.ac_ascending) == (shown.ac_descending, shown.ac_ascending)
    assert [(s.name, s.modified) for s in hidden.saves] == [(s.name, s.modified) for s in shown.saves]
    assert [(a.to_hit_thac0, a.to_hit_ascending, a.damage) for a in hidden.attacks] == \
        [(a.to_hit_thac0, a.to_hit_ascending, a.damage) for a in shown.attacks]
    # The ring really does count: AC better than without it.
    bare = armed_spec()
    bare.magic_items = []
    assert hidden.ac_descending < build_sheet(bare, data).ac_descending


def test_sheet_payload_has_no_true_identity(data):
    payload = build_sheet(armed_spec(), data).model_dump_json()
    for secret in ("Ring of Protection", "ring_protection_plus_1", "sword_plus_1", "Sword +1",
                   "Wand of Cold", "wand_cold", "Clairaudience", "potion_clairaudience"):
        assert secret not in payload, secret
    for shown in ("Unidentified ring", "Unidentified Sword", "Unidentified wand", "Unidentified potion"):
        assert shown in payload, shown
    sheet = json.loads(payload)
    assert '"charges_max":10' not in payload and sheet


def test_reveal_shows_truth(data):
    payload = build_sheet(armed_spec(), data, reveal=True).model_dump_json()
    assert "Ring of Protection +1" in payload


def test_export_route_disguises(tmp_path):
    from fastapi.testclient import TestClient
    from aose.characters import save_character
    from aose.web.app import create_app
    examples = tmp_path / "examples"
    examples.mkdir()
    app = create_app(data_dir=Path(__file__).parents[1] / "data",
                     characters_dir=tmp_path / "characters", drafts_dir=tmp_path / "drafts",
                     examples_dir=examples, settings_path=tmp_path / "settings.json")
    save_character("ada", armed_spec(), tmp_path / "characters")
    client = TestClient(app, follow_redirects=False)
    exported = client.get("/character/ada/export").text
    assert "ring_protection_plus_1" not in exported and "sword_plus_1" not in exported
    assert "Unidentified ring" in exported
    # The owner page also carries the full magic-item Add catalog by design,
    # so only its sheet payload must be disguised.
    page = client.get("/character/ada").text
    assert "Unidentified ring" in page and "Unidentified Sword" in page
    assert "Sword +1" not in page
    printed = client.get("/character/ada/print").text
    assert "Ring of Protection" not in printed


def test_unidentified_rows_hide_bonus_summary(data):
    """Bonuses apply to the totals, but the item row doesn't spell them out."""
    sheet = build_sheet(armed_spec(), data)
    rows = [m for g in sheet.inventory_groups
            for m in [*g.equipped_magic, *g.magic_items, *g.enchanted]
            if m.instance_id in ("ring1", "sw1")]
    assert {m.instance_id for m in rows} == {"ring1", "sw1"}
    assert all(m.modifier_summary == [] for m in rows)
    revealed = build_sheet(armed_spec(), data, reveal=True)
    assert any(m.modifier_summary for g in revealed.inventory_groups
               for m in [*g.equipped_magic, *g.magic_items, *g.enchanted] if m.instance_id == "ring1")
