import pytest

from aose.characters.storage import (
    delete_character,
    load_character,
    safe_character_id,
)


@pytest.mark.parametrize("cid", ["fighter", "grim-the-bold", "a_b-2", "X" * 128])
def test_safe_character_id_accepts_slugs(cid):
    assert safe_character_id(cid) == cid


@pytest.mark.parametrize(
    "cid",
    ["../secrets", "..", "a/b", "a\\b", "", "with space", "X" * 129, "dot.dot"],
)
def test_safe_character_id_rejects_path_tricks(cid):
    with pytest.raises(ValueError):
        safe_character_id(cid)


def test_load_character_rejects_traversal(tmp_path):
    with pytest.raises(ValueError):
        load_character("../../etc/passwd", tmp_path)


def test_delete_character_rejects_traversal(tmp_path):
    victim = tmp_path / "victim.json"
    victim.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError):
        delete_character("../victim", tmp_path / "sub")
    assert victim.exists()
