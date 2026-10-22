"""Public read-only share links.

``GET /share/{token}`` reads a public capability outside the caller's own
workspace. Three properties keep that safe, and each has a test:

1. It is GET-only. Owner mutations resolve their own repository through
   ``request.state.characters_dir``; campaign writes have a separate service.
2. It never assigns the owner's repository to ``request.state``. Its local
   handle loads exactly the immutable character identity that was shared.
3. It renders ``sheet_print.html``, which has no form and no link. A viewer has
   nothing to press.

The router is registered only when auth is on — see ``create_app``.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from aose.characters import shares
from aose.characters.database import HostedCharacters
from aose.characters.storage import InvalidCharacterId, load_character
from aose.sheet.view import build_sheet
from aose.web.auth.identity import safe_uid
from aose.web.auth.workspace import current_uid
from aose.web.print_render import render_print_sheet

router = APIRouter()

# One message for unknown, revoked, and stale alike: distinguishing them would
# let someone probing tokens confirm a guess.
_GONE_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><title>Link unavailable</title></head>
<body style="font-family:Georgia,serif;margin:4rem auto;max-width:32rem;text-align:center">
<h1>This link is no longer available</h1>
<p>The character may have been un-shared or deleted.</p>
</body></html>
"""


def _gone() -> HTMLResponse:
    return HTMLResponse(_GONE_HTML, status_code=404)


@router.get("/share/{token}", response_class=HTMLResponse)
async def shared_sheet(request: Request, token: str):
    """Render a shared character read-only. No session required."""
    state = request.app.state
    target = shares.resolve(state.shares_path, token)
    if target is None:
        return _gone()
    try:
        uid = safe_uid(target.uid)
    except ValueError:
        # A registry entry whose uid isn't path-safe (e.g. tampered JSON).
        # Distinct from the load_character except below on purpose: this
        # ValueError is safe_uid's own "not a valid uid" signal, not a
        # pydantic ValidationError from a malformed character file — so
        # catching it here can't accidentally mask a real data bug.
        shares.drop_token(state.shares_path, token)
        return _gone()
    try:
        owner_characters = HostedCharacters(state.database, uid)
        spec = load_character(target.character_id, owner_characters, identity=target.immutable_id)
    except (FileNotFoundError, InvalidCharacterId):
        # Deleted target, or a registry entry with a malformed character id.
        # Drop the dead entry so the registry does not accumulate them.
        shares.drop_token(state.shares_path, token)
        return _gone()
    sheet = build_sheet(spec, state.game_data)
    response = HTMLResponse(render_print_sheet(sheet, auto_print=False, shared_view=True))
    # A shared sheet is a one-time look via a possession-is-permission link, not
    # something an intermediate cache or a shared computer's browser should keep
    # around after the viewer leaves.
    response.headers["Cache-Control"] = "private, no-store"
    return response


@router.post("/character/{character_id}/share/enable")
async def share_enable(request: Request, character_id: str):
    """Mint (or re-return) this character's share token. Owner-scoped: the uid
    comes from the session and the character must exist in the caller's own
    workspace."""
    uid = current_uid(request)
    try:
        load_character(character_id, request.state.characters_dir)
    except (FileNotFoundError, InvalidCharacterId):
        raise HTTPException(status_code=404, detail=f"Character '{character_id}' not found")
    shares.mint(request.app.state.shares_path, uid, character_id)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/share/disable")
async def share_disable(request: Request, character_id: str):
    """Revoke this character's share token. The old URL dies immediately."""
    uid = current_uid(request)
    shares.revoke(request.app.state.shares_path, uid, character_id)
    return RedirectResponse(f"/character/{character_id}", status_code=303)
