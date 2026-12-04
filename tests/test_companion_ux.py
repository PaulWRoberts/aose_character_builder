"""Companion UX rework: carrier removal guard, barding on sale, hire alignment,
and the view-model fields the companion cards / retainer sheet read."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aose.characters import load_character, save_character
from aose.data.loader import GameData
from aose.engine import retainers as retainers_engine
from aose.engine.storage import holdings_count
from aose.models import (AnimalInstance, CharacterSpec, ClassEntry, CoinStack,
                         ItemInstance, VehicleInstance)
from aose.models.storage import StorageLocation
from aose.sheet.view import _RETAINER_SHEET_EXCLUDE, build_sheet
from aose.web.app import create_app

DATA_DIR = Path(__file__).parent.parent / "data"
MULE = StorageLocation(kind="animal", id="a1")
CART = StorageLocation(kind="vehicle", id="v1")


@pytest.fixture(scope="module")
def data():
    return GameData.load(DATA_DIR)


@pytest.fixture
def client(tmp_path):
    examples = tmp_path / "examples"
    examples.mkdir()
    app = create_app(
        data_dir=DATA_DIR, characters_dir=tmp_path / "characters",
        drafts_dir=tmp_path / "drafts", examples_dir=examples,
        settings_path=tmp_path / "settings.json",
    )
    c = TestClient(app, follow_redirects=False)
    c._dir = tmp_path / "characters"
    return c


def _spec(**kw) -> CharacterSpec:
    base = dict(
        name="Finn",
        abilities={"STR": 10, "INT": 10, "WIS": 10, "DEX": 10, "CON": 10, "CHA": 13},
        race_id="human",
        classes=[ClassEntry(class_id="fighter", level=3, hp_rolls=[8, 5, 5])],
        alignment="neutral",
        coins=[CoinStack(denom="gp", count=0)],
    )
    base.update(kw)
    return CharacterSpec(**base)


def _gp(spec):
    return next((s.count for s in spec.coins
                 if s.denom == "gp" and s.location.kind == "carried"), 0)


# ── holdings_count ─────────────────────────────────────────────────────────

def test_holdings_count_counts_cargo_not_worn_tack_or_empty_coin_stacks():
    spec = _spec(
        animals=[AnimalInstance(instance_id="a1", catalog_id="mule")],
        items=[ItemInstance(instance_id="i1", catalog_id="torch", location=MULE),
               ItemInstance(instance_id="i2", catalog_id="torch", location=MULE, equip="armor")],
        coins=[CoinStack(denom="gp", count=5, location=MULE),
               CoinStack(denom="sp", count=0, location=MULE)],
    )
    assert holdings_count(spec, MULE) == 2      # the loose torch + the gp stack
    assert holdings_count(spec, CART) == 0


# ── selling / releasing a carrier ──────────────────────────────────────────

def test_selling_a_loaded_animal_is_refused_and_keeps_it(client):
    save_character("finn", _spec(
        animals=[AnimalInstance(instance_id="a1", catalog_id="mule", name="Biscuit")],
        items=[ItemInstance(instance_id="i1", catalog_id="rope_50ft", location=MULE)],
    ), client._dir)
    r = client.post("/character/finn/animal/remove", data={"instance_id": "a1", "mode": "sell"})
    assert r.status_code == 400
    assert "Biscuit still carries 1 thing" in r.json()["detail"]
    spec = load_character("finn", client._dir)
    assert [a.instance_id for a in spec.animals] == ["a1"]
    assert spec.items[0].location == MULE


def test_selling_a_barded_horse_returns_the_barding(client):
    save_character("finn", _spec(
        animals=[AnimalInstance(instance_id="a1", catalog_id="war_horse",
                                armor_id="horse_barding")],
    ), client._dir)
    r = client.post("/character/finn/animal/remove", data={"instance_id": "a1", "mode": "sell"})
    assert r.status_code == 303
    spec = load_character("finn", client._dir)
    assert spec.animals == []
    assert [(i.catalog_id, i.location.kind) for i in spec.items] == [("horse_barding", "carried")]
    assert _gp(spec) > 0


def test_releasing_a_loaded_vehicle_is_refused_empty_one_goes(client):
    save_character("finn", _spec(
        vehicles=[VehicleInstance(instance_id="v1", catalog_id="cart", hull_max=4)],
        coins=[CoinStack(denom="gp", count=0), CoinStack(denom="sp", count=30, location=CART)],
    ), client._dir)
    r = client.post("/character/finn/vehicle/remove", data={"instance_id": "v1", "mode": "drop"})
    assert r.status_code == 400
    spec = load_character("finn", client._dir)
    spec.coins = [c for c in spec.coins if c.location != CART]
    save_character("finn", spec, client._dir)
    r = client.post("/character/finn/vehicle/remove", data={"instance_id": "v1", "mode": "drop"})
    assert r.status_code == 303
    assert load_character("finn", client._dir).vehicles == []


# ── hiring ─────────────────────────────────────────────────────────────────

def test_hire_class_options_carry_allowed_alignments(data):
    sheet = build_sheet(_spec(), data)
    opts = {o["id"]: o for o in sheet.retainer_class_options}
    assert opts["fighter"]["alignments"] == ["law", "neutral", "chaos"]
    assert opts["assassin"]["alignments"] == ["neutral", "chaos"]


def test_hire_refuses_an_alignment_the_class_forbids(client):
    save_character("finn", _spec(), client._dir)
    r = client.post("/character/finn/retainer/add", data={
        "name": "Vex", "class_id": "assassin", "level": 1, "alignment": "law"})
    assert r.status_code == 400
    r = client.post("/character/finn/retainer/add", data={
        "name": "Vex", "class_id": "assassin", "level": 1, "alignment": "chaos"})
    assert r.status_code == 303
    assert load_character("finn", client._dir).retainers[0].spec.alignment == "chaos"


# ── the retainer sheet's payload ───────────────────────────────────────────

def _with_retainer(data):
    spec = _spec()
    ret = retainers_engine.generate_retainer(
        name="Aldric", class_ids=["fighter"], level=2, race_id="human",
        alignment="law", hiring_spec=spec, data=data)
    spec.retainers.append(ret)
    return spec, ret


def test_retainer_card_carries_its_own_trimmed_sheet(data):
    spec, ret = _with_retainer(data)
    card = build_sheet(spec, data).companions.retainers[0]
    assert card.sheet["name"] == "Aldric"
    assert card.sheet["advancement"][0]["current_level"] == 2
    assert {"abilities", "saves", "attacks", "movement_base"} <= card.sheet.keys()
    assert not (_RETAINER_SHEET_EXCLUDE & card.sheet.keys())


def test_retainer_gear_is_listed_once_and_worn_rows_name_the_instance(data):
    spec, ret = _with_retainer(data)
    worn_ids = {i.instance_id for i in ret.spec.items if i.equip is not None}
    assert worn_ids, "the fighter kit equips something"
    group = next(g for g in build_sheet(spec, data).inventory_groups if g.kind == "retainer")
    assert not worn_ids & {r.instance_id for r in group.loose}
    assert group.equipped_worn                     # fighter kits always wear armour
    for row in group.equipped_worn:
        assert row.item_id in worn_ids and row.catalog_id
