"""Sheaf stage 2: the live character sheet as a sheaf of fixed sheets."""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aose.characters.storage import save_character
from aose.models.character import CharacterSpec, ClassEntry
from aose.models.ruleset import RuleSet
from aose.web.app import create_app

PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"
SHEET_CSS = PROJECT_ROOT / "aose" / "web" / "static" / "sheaf" / "sheet.css"


def _spec(name, class_id, race_id="human", **kw):
    return CharacterSpec(
        name=name, race_id=race_id,
        abilities={"STR": 15, "INT": 16, "WIS": 12, "DEX": 13, "CON": 14, "CHA": 10},
        alignment="law", classes=[ClassEntry(class_id=class_id, level=1, hp_rolls=[6], **kw)],
        ruleset=RuleSet(),
    )


@pytest.fixture
def client(tmp_path):
    chars = tmp_path / "characters"
    chars.mkdir()
    save_character("thorin", _spec("Thorin", "fighter", race_id="dwarf"), chars)
    save_character("mira", _spec("Mira", "magic_user"), chars)
    app = create_app(data_dir=DATA_DIR, characters_dir=chars,
                     drafts_dir=tmp_path / "drafts", examples_dir=tmp_path / "examples")
    return TestClient(app, follow_redirects=False)


def _leaves(html):
    return re.findall(r'<section class="leaf[^"]*"[^>]*id="(sheet-\d)"', html)


def test_non_caster_has_three_sheets_with_tabs(client):
    html = client.get("/character/thorin").text
    assert _leaves(html) == ["sheet-1", "sheet-2", "sheet-3"]
    assert html.count('role="tab"') == 3 and html.count('role="tabpanel"') == 3
    assert "Sheet III of III" in html and "Sheet IV" not in html


def test_caster_gets_the_grimoire(client):
    html = client.get("/character/mira").text
    assert _leaves(html) == ["sheet-1", "sheet-2", "sheet-3", "sheet-4"]
    assert "Sheet IV of IV" in html and ">Grimoire<" in html


def test_only_the_top_sheet_is_live(client):
    """Sheet I starts on top; lower sheets are inert and their tabs unselected."""
    html = client.get("/character/thorin").text
    panels = re.findall(r'<div class="parch folio"[^>]*>', html)
    assert len(panels) == 3
    assert "inert" not in panels[0]
    assert all("inert" in p for p in panels[1:])
    tabs = re.findall(r'<button class="ltab"[^>]*>', html)
    assert 'aria-selected="true"' in tabs[0]
    assert all('aria-selected="false"' in t for t in tabs[1:])


def test_sheet_page_drops_the_backing_page(client):
    html = client.get("/character/thorin").text
    assert re.search(r'class="page-lay bare"', html)
    assert "page-lay bare" not in client.get("/settings").text


def test_record_sheet_triggers_keep_their_overlays(client):
    html = client.get("/character/thorin").text
    for trigger in ('data-modal="modal-rest"', 'data-pop="pop-hp"', 'data-modal="modal-matrix"',
                    'data-modal="modal-ac"', 'data-modal="modal-drain"', 'data-modal="modal-rules"',
                    'data-modal="modal-ability-STR"', 'data-pop="pop-temp"', 'data-modal="modal-notes"',
                    'data-modal="modal-wealth"', 'data-drawer="drawer-equip"'):
        assert trigger in html, trigger
    for overlay in ("modal-rest", "pop-hp", "modal-matrix", "modal-ac", "modal-drain",
                    "modal-rules", "modal-wealth", "drawer-equip", "modal-notes"):
        assert f'id="{overlay}"' in html, overlay
    assert 'action="/character/thorin/xp"' in html


def test_level_up_seal_is_grey_until_the_xp_is_there(client):
    html = client.get("/character/thorin").text
    assert 'class="levelup"' in html and "levelup live" not in html


def test_level_up_seal_goes_live(tmp_path):
    chars = tmp_path / "characters"
    chars.mkdir()
    spec = _spec("Bram", "fighter")
    spec.classes[0].xp = 2500
    save_character("bram", spec, chars)
    app = create_app(data_dir=DATA_DIR, characters_dir=chars,
                     drafts_dir=tmp_path / "drafts", examples_dir=tmp_path / "examples")
    html = TestClient(app).get("/character/bram").text
    assert re.search(r'class="levelup live"[^>]*data-modal="modal-levelup-fighter"', html)
    assert "Level up → 2" in html


def test_delete_lives_on_the_roster_not_the_sheet(client):
    sheet = client.get("/character/thorin").text
    assert "modal-delete" not in sheet
    roster = client.get("/").text
    assert 'data-modal="modal-delete-thorin"' in roster and 'id="modal-delete-thorin"' in roster
    assert "Strike From the Record" in roster
    assert 'action="/character/thorin/delete"' in roster


def test_purse_shows_carried_coins_only(client):
    html = client.get("/character/thorin").text
    assert html.count('class="coin') == 5


def test_sketch_is_self_hosted(client):
    html = client.get("/character/thorin").text
    assert 'src="/static/img/sketch-placeholder.jpg"' in html


def test_sheet_css_is_scoped_and_loaded(client):
    html = client.get("/").text
    assert "/static/sheaf/sheet.css" in html
    css = SHEET_CSS.read_text(encoding="utf-8")
    body = re.sub(r"/\*.*?\*/", "", re.sub(r"@media[^{]*\{", "", css), flags=re.S)
    rules = [r.strip() for r in re.findall(r"([^{}]+)\{", body)]
    bare = [r for r in rules if r
            and ".sheaf" not in r and ".page-lay.bare" not in r and ".purse-tag" not in r
            and not re.match(r"^\d", r)]
    assert bare == [], bare
    assert "mix-blend-mode" not in css and "http" not in css


# ── Stage 3: phones ─────────────────────────────────────────────────────────

def test_phone_layout_lives_in_the_sheet_css():
    css = SHEET_CSS.read_text(encoding="utf-8")
    assert "@media (max-width:900px)" in css
    assert ".sa.open" in css and ".qbar.leafbar" in css


# ── Stage 4: companion mini sheets ─────────────────────────────────────────

def test_company_rows_lay_mini_sheets(client, tmp_path):
    from aose.characters.storage import load_character
    from aose.models import AnimalInstance
    chars = tmp_path / "characters"
    spec = load_character("thorin", chars)
    spec.animals = [AnimalInstance(instance_id="a1", catalog_id="mule")]
    save_character("thorin", spec, chars)
    r = client.post("/character/thorin/retainer/add", data={
        "name": "Sten", "class_id": "fighter", "level": "1",
        "race_id": "human", "alignment": "neutral"})
    assert r.status_code == 303
    rid = load_character("thorin", chars).retainers[0].id
    html = client.get("/character/thorin").text
    assert f'data-modal="modal-companion-{rid}"' in html
    assert 'data-modal="modal-companion-a1"' in html
    assert re.search(rf'id="modal-companion-{rid}"[^>]*data-keep-open', html) or \
        re.search(rf'data-keep-open[^>]*id="modal-companion-{rid}"', html)
    assert 'id="modal-companion-a1"' in html
    assert f'action="/character/thorin/retainer/{rid}/hp"' in html
    assert 'action="/character/thorin/animal/a1/hp"' in html


def test_hire_is_a_modal_on_possessions(client):
    html = client.get("/character/thorin").text
    assert 'data-modal="modal-hire"' in html and 'id="modal-hire"' in html
    assert 'action="/character/thorin/retainer/add"' in html
