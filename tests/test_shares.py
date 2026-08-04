import json

from aose.characters import shares


def test_mint_returns_a_token_and_resolves_back(tmp_path):
    reg = tmp_path / "shares.json"
    token = shares.mint(reg, "uid-alice", "grim")
    assert token
    target = shares.resolve(reg, token)
    assert target == shares.ShareTarget(uid="uid-alice", character_id="grim")


def test_mint_is_idempotent(tmp_path):
    """Re-clicking Share must not invalidate a URL already sent to someone."""
    reg = tmp_path / "shares.json"
    first = shares.mint(reg, "uid-alice", "grim")
    second = shares.mint(reg, "uid-alice", "grim")
    assert first == second
    assert len(json.loads(reg.read_text(encoding="utf-8"))["shares"]) == 1


def test_mint_gives_different_characters_different_tokens(tmp_path):
    reg = tmp_path / "shares.json"
    assert shares.mint(reg, "uid-alice", "grim") != shares.mint(reg, "uid-alice", "vera")


def test_same_character_id_for_two_users_is_two_shares(tmp_path):
    reg = tmp_path / "shares.json"
    a = shares.mint(reg, "uid-alice", "grim")
    b = shares.mint(reg, "uid-bob", "grim")
    assert a != b
    assert shares.resolve(reg, a).uid == "uid-alice"
    assert shares.resolve(reg, b).uid == "uid-bob"


def test_revoke_kills_the_token(tmp_path):
    reg = tmp_path / "shares.json"
    token = shares.mint(reg, "uid-alice", "grim")
    shares.revoke(reg, "uid-alice", "grim")
    assert shares.resolve(reg, token) is None


def test_revoking_again_is_a_no_op(tmp_path):
    reg = tmp_path / "shares.json"
    shares.mint(reg, "uid-alice", "grim")
    shares.revoke(reg, "uid-alice", "grim")
    shares.revoke(reg, "uid-alice", "grim")
    assert shares.token_for(reg, "uid-alice", "grim") is None


def test_re_enabling_mints_a_fresh_token(tmp_path):
    reg = tmp_path / "shares.json"
    old = shares.mint(reg, "uid-alice", "grim")
    shares.revoke(reg, "uid-alice", "grim")
    new = shares.mint(reg, "uid-alice", "grim")
    assert new != old
    assert shares.resolve(reg, old) is None


def test_revoke_leaves_other_shares_alone(tmp_path):
    reg = tmp_path / "shares.json"
    keep = shares.mint(reg, "uid-bob", "vera")
    shares.mint(reg, "uid-alice", "grim")
    shares.revoke(reg, "uid-alice", "grim")
    assert shares.resolve(reg, keep) is not None


def test_drop_token_removes_one_entry(tmp_path):
    reg = tmp_path / "shares.json"
    token = shares.mint(reg, "uid-alice", "grim")
    keep = shares.mint(reg, "uid-bob", "vera")
    shares.drop_token(reg, token)
    assert shares.resolve(reg, token) is None
    assert shares.resolve(reg, keep) is not None


def test_token_for_finds_and_misses(tmp_path):
    reg = tmp_path / "shares.json"
    token = shares.mint(reg, "uid-alice", "grim")
    assert shares.token_for(reg, "uid-alice", "grim") == token
    assert shares.token_for(reg, "uid-alice", "vera") is None
    assert shares.token_for(reg, "uid-bob", "grim") is None


def test_shared_character_ids_is_scoped_to_one_user(tmp_path):
    reg = tmp_path / "shares.json"
    shares.mint(reg, "uid-alice", "grim")
    shares.mint(reg, "uid-alice", "vera")
    shares.mint(reg, "uid-bob", "zed")
    assert shares.shared_character_ids(reg, "uid-alice") == frozenset({"grim", "vera"})
    assert shares.shared_character_ids(reg, "uid-nobody") == frozenset()


def test_missing_registry_reads_as_empty(tmp_path):
    reg = tmp_path / "nope.json"
    assert shares.resolve(reg, "anything") is None
    assert shares.shared_character_ids(reg, "uid-alice") == frozenset()


def test_corrupt_registry_reads_as_empty_and_does_not_raise(tmp_path):
    """A broken registry must never take down an owner's own sheet."""
    reg = tmp_path / "shares.json"
    reg.write_text("{not json at all", encoding="utf-8")
    assert shares.resolve(reg, "anything") is None
    assert shares.token_for(reg, "uid-alice", "grim") is None


def test_registry_with_wrong_shape_reads_as_empty(tmp_path):
    reg = tmp_path / "shares.json"
    reg.write_text(json.dumps({"shares": ["not", "a", "dict"]}), encoding="utf-8")
    assert shares.resolve(reg, "anything") is None


def test_malformed_entry_resolves_to_none(tmp_path):
    reg = tmp_path / "shares.json"
    reg.write_text(json.dumps({"shares": {"tok": {"uid": "uid-alice"}}}), encoding="utf-8")
    assert shares.resolve(reg, "tok") is None


def test_non_dict_entry_does_not_crash_mint_revoke_or_token_for(tmp_path):
    """A neighbour's corrupted entry must not 500 the share toggle for anyone else."""
    reg = tmp_path / "shares.json"
    reg.write_text(
        json.dumps(
            {
                "shares": {
                    "tok2": "not-a-dict",
                    "tok1": {"uid": "uid-alice", "character_id": "grim"},
                }
            }
        ),
        encoding="utf-8",
    )
    assert shares.token_for(reg, "uid-alice", "grim") == "tok1"
    assert shares.mint(reg, "uid-alice", "grim") == "tok1"
    shares.revoke(reg, "uid-alice", "grim")
    assert shares.token_for(reg, "uid-alice", "grim") is None


def test_write_leaves_no_temp_file_behind(tmp_path):
    reg = tmp_path / "shares.json"
    shares.mint(reg, "uid-alice", "grim")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["shares.json"]


def test_tokens_are_long_and_url_safe(tmp_path):
    reg = tmp_path / "shares.json"
    token = shares.mint(reg, "uid-alice", "grim")
    assert len(token) >= 40
    assert "/" not in token and "+" not in token and "=" not in token
