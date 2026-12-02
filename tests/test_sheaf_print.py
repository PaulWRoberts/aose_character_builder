"""Sheaf stage 6: the read-only render (print, shares, campaign view) as sheets."""
import re
from pathlib import Path

from aose.data.loader import GameData
from aose.models.character import CharacterSpec, ClassEntry
from aose.models.ruleset import RuleSet
from aose.sheet.view import build_sheet
from aose.web.print_render import render_print_sheet

DATA = GameData.load(Path(__file__).parent.parent / "data")


def _render(class_id="fighter", **kw):
    spec = CharacterSpec(
        name="Thorin", race_id="human",
        abilities={"STR": 15, "INT": 16, "WIS": 12, "DEX": 13, "CON": 14, "CHA": 10},
        alignment="law", classes=[ClassEntry(class_id=class_id, level=1, hp_rolls=[6], **kw)],
        ruleset=RuleSet())
    return render_print_sheet(build_sheet(spec, DATA), auto_print=False)


def test_saves_print_their_numbers():
    html = _render()
    rows = re.findall(r'<tr><td>([^<]+)</td><td class="num">(\d+)</td></tr>', html)
    assert len(rows) == 5, rows


def test_render_is_grouped_into_sheets():
    html = _render()
    assert re.findall(r'data-sheet="([^"]+)"', html) == ["I", "II", "III"]
    assert "Sheet I</span> The Record" in html


def test_caster_render_adds_the_grimoire():
    html = _render("magic_user", spellbook=["magic_user_magic_missile"])
    assert 'data-sheet="IV"' in html and "Magic Missile" in html


def test_print_is_one_landscape_sheet_per_page():
    css = (Path(__file__).parent.parent / "aose/web/static/print.css").read_text(encoding="utf-8")
    assert "size: letter landscape" in css and "break-after: page" in css


def test_campaign_ledger_css_is_linked_and_clean():
    from aose.web.spa import _STYLESHEETS
    root = Path(__file__).parent.parent / "aose/web/static"
    assert "/static/sheaf/ledger.css" in _STYLESHEETS
    css = (root / "sheaf/ledger.css").read_text(encoding="utf-8")
    assert "http" not in css and "mix-blend-mode" not in css
    shell = (Path(__file__).parent.parent / "frontend/src/pages/campaigns/Shell.svelte").read_text(encoding="utf-8")
    assert 'class="campaign-shell leafpage ledger"' in shell
