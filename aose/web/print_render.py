"""The one render path for the standalone print sheet.

``sheet_print.html`` is the only character render in the app with no form and no
link, which is what makes it safe to hand to someone who is not the owner. The
owner's print route, the PDF route, and the public share route all go through
here so that property has a single place to be tested and a single place to be
broken.
"""

from __future__ import annotations

from pathlib import Path

from aose.web.templating import make_templates

TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"

_templates = make_templates(str(TEMPLATES_DIR))

# Read once at import so routes don't hit the filesystem per request.
PRINT_CSS = (STATIC_DIR / "print.css").read_text(encoding="utf-8")


def render_print_sheet(sheet, *, auto_print: bool, shared_view: bool = False) -> str:
    """Render a character sheet as standalone print HTML.

    Args:
        sheet: the assembled ``CharacterSheet`` from ``build_sheet``.
        auto_print: emit ``onload="window.print()"``. True for the owner's print
            route; False everywhere else — a share link must not ambush its
            viewer with a print dialog.
        shared_view: show the read-only banner.
    """
    return _templates.get_template("sheet_print.html").render(
        sheet=sheet,
        print_css=PRINT_CSS,
        auto_print=auto_print,
        shared_view=shared_view,
    )
