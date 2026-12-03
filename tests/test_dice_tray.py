"""The dice tray: every real die the server rolls during an app request is
reported back with the redirect so the front end can replay it in 3D."""
import random
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aose.characters.drafts import load_draft
from aose.engine.dice import (
    roll, roll_3d6_in_order_detailed, roll_blessed_hp_sets, roll_hp, tray,
)
from aose.web.app import create_app

DATA_DIR = Path(__file__).parent.parent / "data"
SPA = {"X-AOSE-SPA": "1", "Accept": "application/json"}


def test_roll_records_each_die():
    with tray() as t:
        total = roll("3d6+2", random.Random(1))
    assert len(t) == 3
    assert all(d["sides"] == 6 for d in t)
    assert sum(d["value"] for d in t) + 2 == total


def test_odd_sided_table_dice_are_not_recorded():
    with tray() as t:
        roll("1d7", random.Random(1))
    assert t == []


def test_roll_hp_records_only_the_kept_value():
    rng = random.Random(4)
    with tray() as t:
        for _ in range(30):
            roll_hp("1d8", rng, min_die=3)
    assert len(t) == 30
    assert all(d["sides"] == 8 and 3 <= d["value"] <= 8 for d in t)


def test_detailed_abilities_and_blessed_sets_are_recorded():
    with tray() as t:
        sets = roll_3d6_in_order_detailed(random.Random(2))
        a, b = roll_blessed_hp_sets(["1d8", "1d4"], rng=random.Random(3))
    assert [d["value"] for d in t[:18]] == [v for s in sets for v in s]
    assert [(d["sides"], d["value"]) for d in t[18:]] == [
        (8, a[0]), (4, a[1]), (8, b[0]), (4, b[1])]


def test_nothing_recorded_outside_a_tray():
    with tray() as t:
        pass
    roll("2d6")
    assert t == []


@pytest.fixture
def client(tmp_path):
    (tmp_path / "examples").mkdir()
    app = create_app(
        data_dir=DATA_DIR,
        characters_dir=tmp_path / "characters",
        drafts_dir=tmp_path / "drafts",
        examples_dir=tmp_path / "examples",
    )
    c = TestClient(app, follow_redirects=False)
    c._drafts = tmp_path / "drafts"
    return c


def _new(client):
    return client.get("/wizard/new").headers["location"].split("/")[2]


def test_spa_roll_redirect_carries_the_dice(client):
    draft_id = _new(client)
    r = client.post(f"/wizard/{draft_id}/abilities/roll", headers=SPA)
    assert r.status_code == 200
    body = r.json()
    assert body["redirect"]
    assert len(body["dice"]) == 3                      # one score: STR's 3d6
    str_dice = load_draft(draft_id, client._drafts)["ability_dice"]["STR"]
    assert [d["value"] for d in body["dice"]] == str_dice
    assert all(d["sides"] == 6 for d in body["dice"])


def test_spa_redirect_without_rolls_has_no_dice_key(client):
    r = client.get("/wizard/new", headers=SPA)
    assert "dice" not in r.json()


def test_plain_post_is_still_a_303(client):
    draft_id = _new(client)
    r = client.post(f"/wizard/{draft_id}/abilities/roll")
    assert r.status_code == 303
