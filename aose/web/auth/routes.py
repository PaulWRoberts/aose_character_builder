from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from aose.web.auth.identity import normalise_email, safe_uid
from aose.web.auth.verify import TokenError
from aose.web.auth.workspace import seed_user_workspace
from aose.characters.database import HostedCharacters
from aose.web.templating import make_templates

router = APIRouter()

# The browser only ever sees "sign-in failed" — deliberately, since the reason
# is often something the user can't act on. The server log is where the actual
# cause has to be legible, or a misconfigured deployment looks like a bad password.
log = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = make_templates(str(TEMPLATES_DIR))


@router.get("/login", response_class=HTMLResponse)
async def login_form(request: Request):
    cfg = request.app.state.auth_config
    return templates.TemplateResponse(
        request,
        "auth/login.html",
        {
            "firebase_api_key": cfg.firebase_api_key,
            "firebase_auth_domain": cfg.firebase_auth_domain,
            "firebase_project_id": cfg.firebase_project_id,
            "use_emulator": cfg.use_emulator,
            "emulator_host": cfg.emulator_host,
        },
    )


@router.post("/login/session")
async def login_session(request: Request):
    verifier = request.app.state.auth_verifier
    whitelist = request.app.state.auth_whitelist
    body = await request.json()
    id_token = body.get("idToken", "")
    try:
        user = verifier.verify(id_token)
    except TokenError as exc:
        log.warning("sign-in rejected: token verification failed: %s", exc)
        return JSONResponse({"error": "invalid token"}, status_code=401)
    if not user.email_verified:
        log.warning("sign-in rejected: email not verified for uid %s", user.uid)
        return JSONResponse({"error": "not invited"}, status_code=403)
    if not whitelist.allows(user.email):
        log.warning("sign-in rejected: %s is not on the invite list", normalise_email(user.email))
        return JSONResponse({"error": "not invited"}, status_code=403)
    request.session["uid"] = user.uid
    request.session["email"] = normalise_email(user.email)
    # Eagerly seed the per-user workspace so it exists before the first page load.
    cfg = request.app.state.auth_config
    uid = safe_uid(user.uid)
    user_base = cfg.users_root / uid
    seed_user_workspace(user_base, HostedCharacters(request.app.state.database, uid, request.app.state.game_data),
                        getattr(request.app.state, "examples_dir", None))
    return JSONResponse({"ok": True})


@router.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)
