from pathlib import Path

from fastapi.testclient import TestClient
from aose.characters.database import HostedCharacters
from aose.characters.storage import delete_character, list_character_ids, load_character, save_character

from aose.web.app import create_app
from aose.web.auth.config import AuthConfig
from aose.web.auth.verify import FakeVerifier, VerifiedUser

PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def test_shares_path_defaults_under_the_state_root(tmp_path, monkeypatch):
    """The registry must ride AOSE_STATE_DIR like every other mutable path."""
    monkeypatch.setenv("AOSE_STATE_DIR", str(tmp_path))
    app = create_app(data_dir=DATA_DIR, auth_config=None, seed_from_examples=False)
    assert app.state.shares_path == tmp_path / "shares.json"


def test_shares_path_can_be_overridden_explicitly(tmp_path):
    app = create_app(
        data_dir=DATA_DIR, auth_config=None, seed_from_examples=False,
        shares_path=tmp_path / "custom-shares.json",
    )
    assert app.state.shares_path == tmp_path / "custom-shares.json"


def test_print_render_has_no_forms_or_links():
    """Read-only is a property of this template, not of hidden buttons."""
    from aose.data.loader import GameData
    from aose.characters.storage import load_character
    from aose.sheet.view import build_sheet
    from aose.web.print_render import render_print_sheet

    game_data = GameData.load(DATA_DIR)
    example = sorted((PROJECT_ROOT / "examples").glob("*.json"))[0]
    spec = load_character(example.stem, PROJECT_ROOT / "examples")
    html = render_print_sheet(build_sheet(spec, game_data), auto_print=False)

    assert "<form" not in html
    assert "action=" not in html
    assert "href=" not in html
    assert "onload=" not in html


def test_print_render_shared_view_adds_a_banner_but_no_controls():
    from aose.data.loader import GameData
    from aose.characters.storage import load_character
    from aose.sheet.view import build_sheet
    from aose.web.print_render import render_print_sheet

    game_data = GameData.load(DATA_DIR)
    example = sorted((PROJECT_ROOT / "examples").glob("*.json"))[0]
    spec = load_character(example.stem, PROJECT_ROOT / "examples")
    html = render_print_sheet(build_sheet(spec, game_data), auto_print=False, shared_view=True)

    assert "Read-only shared view" in html
    assert "<form" not in html
    assert "href=" not in html


def _make(tmp_path, whitelist=("alice@gmail.com", "bob@example.org")):
    """An auth-on app with a fake verifier, all state under tmp_path."""
    (tmp_path / "whitelist.txt").write_text("\n".join(whitelist), encoding="utf-8")
    cfg = AuthConfig(
        session_secret="test-session-secret",
        whitelist_path=tmp_path / "whitelist.txt",
        users_root=tmp_path / "users",
        firebase_project_id="demo", firebase_api_key="k",
        firebase_auth_domain="demo.firebaseapp.com",
        use_emulator=True, emulator_host="localhost:9099", cookie_secure=False,
    )
    tokens = {
        "tok-alice": VerifiedUser(uid="uid-alice", email="alice@gmail.com", email_verified=True),
        "tok-bob": VerifiedUser(uid="uid-bob", email="bob@example.org", email_verified=True),
    }
    app = create_app(
        data_dir=DATA_DIR,
        auth_config=cfg,
        auth_verifier=FakeVerifier(tokens),
        shares_path=tmp_path / "shares.json",
        examples_dir=PROJECT_ROOT / "examples",
    )
    return app, TestClient(app)


def _alice_with_a_character(tmp_path):
    """Sign Alice in (which seeds her workspace from examples) and return a
    client plus one of her character ids."""
    app, client = _make(tmp_path)
    client.post("/login/session", json={"idToken": "tok-alice"})
    cids = list_character_ids(HostedCharacters(app.state.database, "uid-alice"))
    assert cids, "login should have seeded example characters"
    return app, client, cids[0]


def _owner_form(app, cid, uid="uid-alice", **fields):
    row = HostedCharacters(app.state.database, uid).row(cid)
    return {"revision": row["revision"], "character_identity": row["id"], **fields}


def test_unknown_token_is_404(tmp_path):
    _, client = _make(tmp_path)
    assert client.get("/share/not-a-real-token").status_code == 404


def test_share_link_needs_no_session(tmp_path):
    """The whole point: a viewer with the link but no account can read it."""
    from aose.characters import shares

    app, _, cid = _alice_with_a_character(tmp_path)
    token = shares.mint(app.state.shares_path, "uid-alice", cid)

    anon = TestClient(app)  # no cookies, never signed in
    resp = anon.get(f"/share/{token}")
    assert resp.status_code == 200
    assert "Read-only shared view" in resp.text


def test_shared_page_offers_no_way_to_change_anything(tmp_path):
    from aose.characters import shares

    app, _, cid = _alice_with_a_character(tmp_path)
    token = shares.mint(app.state.shares_path, "uid-alice", cid)
    body = TestClient(app).get(f"/share/{token}").text

    assert "<form" not in body
    assert "action=" not in body
    assert "href=" not in body


def test_revoked_link_stops_working(tmp_path):
    from aose.characters import shares

    app, _, cid = _alice_with_a_character(tmp_path)
    token = shares.mint(app.state.shares_path, "uid-alice", cid)
    assert TestClient(app).get(f"/share/{token}").status_code == 200

    shares.revoke(app.state.shares_path, "uid-alice", cid)
    assert TestClient(app).get(f"/share/{token}").status_code == 404


def test_link_to_a_deleted_character_404s_and_self_heals(tmp_path):
    from aose.characters import shares

    app, _, cid = _alice_with_a_character(tmp_path)
    token = shares.mint(app.state.shares_path, "uid-alice", cid)
    delete_character(cid, HostedCharacters(app.state.database, "uid-alice"))

    assert TestClient(app).get(f"/share/{token}").status_code == 404
    assert shares.resolve(app.state.shares_path, token) is None


def test_registry_uid_traversal_is_rejected(tmp_path):
    """The registry is a file on disk — treat its contents as untrusted."""
    import json

    app, _, cid = _alice_with_a_character(tmp_path)
    (tmp_path / "shares.json").write_text(
        json.dumps({"shares": {"evil": {"uid": "../../..", "character_id": cid}}}),
        encoding="utf-8",
    )
    assert TestClient(app).get("/share/evil").status_code == 404


def test_registry_entry_for_nonexistent_uid_is_404(tmp_path):
    """A syntactically valid but nonexistent uid should degrade cleanly, not error."""
    import json

    app, _, cid = _alice_with_a_character(tmp_path)
    (tmp_path / "shares.json").write_text(
        json.dumps({"shares": {"evil": {"uid": "uid-ghost", "character_id": cid}}}),
        encoding="utf-8",
    )
    assert TestClient(app).get("/share/evil").status_code == 404


def test_registry_character_id_traversal_is_rejected(tmp_path):
    import json

    app, _, _cid = _alice_with_a_character(tmp_path)
    (tmp_path / "shares.json").write_text(
        json.dumps({"shares": {"evil": {"uid": "uid-alice", "character_id": "../../settings"}}}),
        encoding="utf-8",
    )
    assert TestClient(app).get("/share/evil").status_code == 404


def test_sharing_is_inert_when_auth_is_off(tmp_path):
    app = create_app(
        data_dir=DATA_DIR,
        auth_config=None,
        characters_dir=tmp_path / "characters",
        drafts_dir=tmp_path / "drafts",
        settings_path=tmp_path / "settings.json",
        shares_path=tmp_path / "shares.json",
        seed_from_examples=True,
        examples_dir=PROJECT_ROOT / "examples",
    )
    client = TestClient(app)
    assert client.get("/share/anything").status_code == 404


def test_deleting_a_never_shared_character_does_not_error(tmp_path):
    app, client, cid = _alice_with_a_character(tmp_path)
    assert client.post(f"/character/{cid}/delete", data=_owner_form(app, cid), follow_redirects=False).status_code == 303


def test_a_link_holder_cannot_reach_the_owners_character_routes(tmp_path):
    """Holding a share link grants nothing beyond the shared page itself."""
    from aose.characters import shares

    app, _, cid = _alice_with_a_character(tmp_path)
    shares.mint(app.state.shares_path, "uid-alice", cid)

    anon = TestClient(app)
    assert anon.get(f"/character/{cid}", follow_redirects=False).status_code == 303
    assert anon.post(f"/character/{cid}/xp", data={"amount": "5000"},
                     follow_redirects=False).status_code == 303


def test_another_signed_in_user_cannot_read_or_write_the_owners_character(tmp_path):
    """Bob is a legitimate user; cid resolves inside HIS workspace, not Alice's."""
    from aose.characters import shares

    app, _, cid = _alice_with_a_character(tmp_path)
    shares.mint(app.state.shares_path, "uid-alice", cid)
    owner = HostedCharacters(app.state.database, "uid-alice")
    before = load_character(cid, owner).model_dump()

    bob = TestClient(app)
    bob.post("/login/session", json={"idToken": "tok-bob"})
    bob.post(f"/character/{cid}/xp", data=_owner_form(app, cid, "uid-bob", amount="5000"))

    assert load_character(cid, owner).model_dump() == before


def test_bob_cannot_revoke_alices_share(tmp_path):
    from aose.characters import shares

    app, _, cid = _alice_with_a_character(tmp_path)
    token = shares.mint(app.state.shares_path, "uid-alice", cid)

    bob = TestClient(app)
    bob.post("/login/session", json={"idToken": "tok-bob"})
    bob.post(f"/character/{cid}/share/disable", data=_owner_form(app, cid, "uid-bob"))

    assert shares.resolve(app.state.shares_path, token) is not None


def test_deleting_a_character_revokes_its_share(tmp_path):
    from aose.characters import shares

    app, client, cid = _alice_with_a_character(tmp_path)
    token = shares.mint(app.state.shares_path, "uid-alice", cid)

    client.post(f"/character/{cid}/delete", data=_owner_form(app, cid))

    assert shares.resolve(app.state.shares_path, token) is None
    assert TestClient(app).get(f"/share/{token}").status_code == 404


def test_enable_then_view_then_disable_round_trip(tmp_path):
    app, client, cid = _alice_with_a_character(tmp_path)

    client.post(f"/character/{cid}/share/enable", data=_owner_form(app, cid))
    from aose.characters import shares
    token = shares.token_for(app.state.shares_path, "uid-alice", cid)
    assert token

    assert TestClient(app).get(f"/share/{token}").status_code == 200
    client.post(f"/character/{cid}/share/disable", data=_owner_form(app, cid))
    assert TestClient(app).get(f"/share/{token}").status_code == 404


def test_enabling_twice_keeps_the_same_url(tmp_path):
    from aose.characters import shares

    app, client, cid = _alice_with_a_character(tmp_path)
    client.post(f"/character/{cid}/share/enable", data=_owner_form(app, cid))
    first = shares.token_for(app.state.shares_path, "uid-alice", cid)
    client.post(f"/character/{cid}/share/enable", data=_owner_form(app, cid))
    assert shares.token_for(app.state.shares_path, "uid-alice", cid) == first


def test_enable_on_a_missing_character_is_404(tmp_path):
    _, client, _cid = _alice_with_a_character(tmp_path)
    assert client.post("/character/no-such-character/share/enable").status_code == 404


def test_sheet_offers_share_when_not_yet_shared(tmp_path):
    _, client, cid = _alice_with_a_character(tmp_path)
    body = client.get(f"/character/{cid}").text
    assert f"/character/{cid}/share/enable" in body
    assert f"/character/{cid}/share/disable" not in body


def test_sheet_shows_the_link_and_stop_control_once_shared(tmp_path):
    from aose.characters import shares

    app, client, cid = _alice_with_a_character(tmp_path)
    token = shares.mint(app.state.shares_path, "uid-alice", cid)

    body = client.get(f"/character/{cid}").text
    assert f"/share/{token}" in body
    assert f"/character/{cid}/share/disable" in body
    assert f"/character/{cid}/share/enable" not in body


def test_sheet_has_no_share_control_when_auth_is_off(tmp_path):
    app = create_app(
        data_dir=DATA_DIR,
        auth_config=None,
        characters_dir=tmp_path / "characters",
        drafts_dir=tmp_path / "drafts",
        settings_path=tmp_path / "settings.json",
        shares_path=tmp_path / "shares.json",
        seed_from_examples=True,
        examples_dir=PROJECT_ROOT / "examples",
    )
    client = TestClient(app)
    cid = sorted(p.stem for p in (tmp_path / "characters").glob("*.json"))[0]
    body = client.get(f"/character/{cid}").text
    assert "/share/" not in body


def test_index_badges_only_the_shared_character(tmp_path):
    from aose.characters import shares

    app, client, cid = _alice_with_a_character(tmp_path)
    # examples/ ships a single character, so make a second one to prove the
    # badge is scoped to the shared character rather than painted on every row.
    chars = HostedCharacters(app.state.database, "uid-alice")
    save_character("second", load_character(cid, chars), chars)
    shares.mint(app.state.shares_path, "uid-alice", cid)

    body = client.get("/").text
    assert len(list_character_ids(chars)) == 2
    assert body.count("char-shared") == 1


def test_index_has_no_badges_when_nothing_is_shared(tmp_path):
    _, client, _cid = _alice_with_a_character(tmp_path)
    assert "char-shared" not in client.get("/").text
