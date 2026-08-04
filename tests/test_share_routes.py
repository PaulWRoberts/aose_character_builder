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
