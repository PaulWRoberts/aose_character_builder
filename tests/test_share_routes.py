from pathlib import Path

from fastapi.testclient import TestClient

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
