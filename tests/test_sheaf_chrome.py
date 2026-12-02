"""The Sheaf's global chrome: stylesheets, tokens, desk, plaque, overlays."""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aose.characters.storage import save_character
from aose.models.character import CharacterSpec, ClassEntry
from aose.models.ruleset import RuleSet
from aose.web.app import create_app
from aose.web.auth.config import AuthConfig
from aose.web.auth.verify import FakeVerifier, VerifiedUser

PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CSS_DIR = PROJECT_ROOT / "aose" / "web" / "static" / "sheaf"
SHEAF = ["/static/sheaf/tokens.css", "/static/sheaf/chrome.css", "/static/sheaf/parts.css"]


@pytest.fixture
def client(tmp_path):
    characters_dir = tmp_path / "characters"
    characters_dir.mkdir()
    spec = CharacterSpec(
        name="Thorin", race_id="dwarf",
        abilities={"STR": 15, "INT": 11, "WIS": 12, "DEX": 13, "CON": 14, "CHA": 10},
        alignment="law", classes=[ClassEntry(class_id="fighter", level=1, hp_rolls=[7])],
        ruleset=RuleSet(),
    )
    save_character("thorin", spec, characters_dir)
    app = create_app(data_dir=DATA_DIR, characters_dir=characters_dir,
                     drafts_dir=tmp_path / "drafts", examples_dir=tmp_path / "examples")
    return TestClient(app, follow_redirects=False)


def _auth_client(tmp_path):
    (tmp_path / "whitelist.txt").write_text("alice@gmail.com", encoding="utf-8")
    cfg = AuthConfig(
        session_secret="test-session-secret", whitelist_path=tmp_path / "whitelist.txt",
        users_root=tmp_path / "users", firebase_project_id="demo", firebase_api_key="k",
        firebase_auth_domain="demo.firebaseapp.com", use_emulator=True,
        emulator_host="localhost:9099", cookie_secure=False,
    )
    tokens = {"tok-alice": VerifiedUser(uid="uid-alice", email="alice@gmail.com", email_verified=True)}
    app = create_app(data_dir=DATA_DIR, auth_config=cfg, auth_verifier=FakeVerifier(tokens),
                     shares_path=tmp_path / "shares.json")
    return TestClient(app)


def _css():
    return "".join((CSS_DIR / f).read_text(encoding="utf-8")
                   for f in ("tokens.css", "chrome.css", "parts.css"))


def test_sheaf_stylesheets_load_last_on_spa_pages(client):
    html = client.get("/").text
    positions = [html.index(href) for href in ["/static/sheet.css", *SHEAF]]
    assert positions == sorted(positions)


def test_sheaf_stylesheets_load_on_jinja_pages(tmp_path):
    html = _auth_client(tmp_path).get("/login").text
    assert all(href in html for href in SHEAF)


def test_tokens_match_the_spec():
    css = _css().replace(" ", "")
    for decl in ["--ink:#1b1009", "--ink-2:#3f2a18", "--paper:#ecdcb2", "--paper-hi:#f6ebcc",
                 "--paper-lo:#d6bd86", "--rubric:#a3160d", "--rubric-dk:#6e0c06",
                 "--mute:#5e4428", "--rule:#2a1a0e", "--unc:'UncialAntiqua'", "--num:'Alegreya'",
                 "--body:'IMFellEnglish'", "--cap:'AlegreyaSansSC'"]:
        assert decl in css, decl


def test_old_tokens_alias_to_sheaf_values():
    css = _css().replace(" ", "")
    for decl in ["--stamp:var(--rubric)", "--stamp-dk:var(--rubric-dk)", "--display:var(--cap)",
                 "--sheet:var(--paper-hi)", "--gray:var(--mute)"]:
        assert decl in css, decl


def test_no_remote_urls_or_forbidden_effects():
    css = _css()
    assert "http://" not in css and "https://" not in css
    assert "feTurbulence" not in css and "mix-blend-mode" not in css


def test_closed_overlays_do_not_capture_clicks():
    css = _css().replace(" ", "")
    assert re.search(r"\.overlay\{[^}]*pointer-events:none", css)
    assert re.search(r"\.overlay\.on\{[^}]*pointer-events:auto", css)


def test_print_hides_desk_chrome_and_reduced_motion_stops_flicker():
    css = _css().replace(" ", "").replace("\n", "")
    assert re.search(r"@mediaprint\{[^@]*\.plaque[^}]*display:none", css)
    assert re.search(r"@media\(prefers-reduced-motion:reduce\)\{[^@]*\.glow\{animation:none", css)
