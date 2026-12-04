from __future__ import annotations

from contextlib import asynccontextmanager
from html import unescape
import re
import sqlite3
from urllib.parse import quote

from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse, Response

from aose.characters.storage import CharacterRulesConflict
from aose.web.auth.identity import safe_uid
from aose.web.auth.usernames import username_for
from aose.web.auth.workspace import resolve_workspace

# /dev/login only exists when AuthConfig.dev_login mounts it; otherwise 404.
_PUBLIC_PREFIXES = ("/login", "/logout", "/static", "/healthz", "/robots.txt", "/dev/login")

# A character's one address. Anonymous GETs pass through to the route, which
# serves it read-only if shared and otherwise redirects to /login. Only this
# exact path: subpaths (print, export, every POST) stay behind the gate.
_SHAREABLE = re.compile(r"^/character/[^/]+$")

# Signed-in users without a username may only reach the page that sets one.
_WELCOME = "/welcome"
# Invite links survive the detour: /welcome sends the user on afterwards.
_INVITE = re.compile(r"^/campaigns/join/[^/]+$")


def _is_public(path: str) -> bool:
    return any(path == p or path.startswith(p + "/")
               for p in _PUBLIC_PREFIXES)


@asynccontextmanager
async def _mutation(database):
    # Acquire the write lock away from the event loop: a second request must
    # never block the first request while it is awaiting its body or renderer.
    with database.connect() as conn:
        await run_in_threadpool(conn.execute, "BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.rollback()
            raise
        else:
            conn.commit()


_CHARACTER_PATH = re.compile(r"^/character/([^/]+)(?:/|$)")
_FORM = re.compile(r"<form\b[^>]*>", re.IGNORECASE)
_ACTION = re.compile(r"\baction\s*=\s*([\"'])(.*?)\1", re.IGNORECASE)
_POST = re.compile(r"\bmethod\s*=\s*([\"'])post\1", re.IGNORECASE)


async def _owner_response(request, call_next):
    owner = request.state.characters_dir
    match = _CHARACTER_PATH.match(request.url.path)
    if request.method == "POST" and match:
        try:
            row = owner.row(match[1])
        except FileNotFoundError:
            return JSONResponse({"detail": "Character not found"}, status_code=404)
        # Cache bytes first so downstream Form parameters can still read them.
        await request.body()
        form = await request.form()
        try:
            expected = int(form.get("revision", ""))
        except (ValueError, TypeError):
            expected = None
        if expected != row["revision"] or form.get("character_identity") != row["id"]:
            return JSONResponse({"detail": "This character has changed. Refresh and try again."}, status_code=409)

    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    if "text/html" not in response.headers.get("content-type", ""):
        return response
    # Templates can share arbitrary owner forms. Add versions at one boundary
    # so sheet drawers and future forms cannot omit one. Use the revision read
    # with the displayed spec, even if another writer commits before rendering.
    body = b"".join([chunk async for chunk in response.body_iterator])
    versions = {}

    def versioned_form(found):
        opening = found.group(0)
        if not _POST.search(opening):
            return opening
        action = _ACTION.search(opening)
        target = _CHARACTER_PATH.match(unescape(action[2])) if action else None
        if not target:
            return opening
        character_id = target[1]
        if character_id not in versions:
            try:
                if character_id in owner.loaded_revisions:
                    versions[character_id] = (owner.loaded_identities[character_id],
                                              owner.loaded_revisions[character_id])
                else:
                    row = owner.row(character_id)
                    versions[character_id] = (row["id"], row["revision"])
            except FileNotFoundError:
                return opening
        identity, revision = versions[character_id]
        return (opening + f'<input type="hidden" name="revision" value="{revision}">'
                + f'<input type="hidden" name="character_identity" value="{identity}">')

    rendered = _FORM.sub(versioned_form, body.decode("utf-8")).encode("utf-8")
    headers = dict(response.headers)
    headers.pop("content-length", None)
    return Response(rendered, status_code=response.status_code, headers=headers, background=response.background)


class WorkspaceAuthMiddleware(BaseHTTPMiddleware):
    """Resolve the per-request workspace and gate unauthenticated requests.

    Auth off: set ``request.state`` dirs from globals and pass through.
    Auth on: require a session ``uid`` for non-public paths (else redirect to
    ``/login``) and a username (else redirect to ``/welcome``), then resolve
    the per-user workspace.
    """

    async def dispatch(self, request: Request, call_next):  # type: ignore[override]
        config = getattr(request.app.state, "auth_config", None)
        is_public = _is_public(request.url.path)

        if config is not None and is_public and request.method == "POST" and request.url.path == "/login/session":
            # First login seeds hosted characters; use the same nonblocking
            # write boundary as authenticated routes.
            try:
                async with _mutation(request.app.state.database) as conn:
                    response = await call_next(request)
                    if response.status_code >= 400:
                        conn.rollback()
                    return response
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).lower() and "busy" not in str(exc).lower():
                    raise
                return JSONResponse({"detail": "Storage is busy. Please try again."}, status_code=503)
        if config is not None and not is_public:
            uid = request.session.get("uid") if "session" in request.scope else None
            if not uid:
                if request.method == "GET" and _SHAREABLE.match(request.url.path):
                    # No workspace: request.state.characters_dir stays unset,
                    # so the route can only read via shares.load_shared.
                    return await call_next(request)
                return RedirectResponse(url="/login", status_code=303)
            if (request.url.path != _WELCOME
                    and await run_in_threadpool(username_for, request.app.state.database,
                                                safe_uid(uid)) is None):
                target = _WELCOME
                if request.method == "GET" and (_INVITE.match(request.url.path)
                                                or _SHAREABLE.match(request.url.path)):
                    target += "?next=" + quote(request.url.path, safe="/")
                return RedirectResponse(url=target, status_code=303)

        if not (config is not None and is_public):
            # Skip workspace resolution for public auth routes (login/logout) —
            # they have no uid yet and don't need per-user storage dirs.
            ws = resolve_workspace(request)
            request.state.characters_dir = ws.characters_dir
            request.state.drafts_dir = ws.drafts_dir
            request.state.settings_path = ws.settings_path

        if config is not None and not is_public:
            try:
                if request.method == "POST":
                    async with _mutation(request.app.state.database) as conn:
                        response = await _owner_response(request, call_next)
                        if response.status_code >= 400:
                            conn.rollback()
                        return response
                return await _owner_response(request, call_next)
            except CharacterRulesConflict as exc:
                return JSONResponse({"detail": str(exc)}, status_code=409,
                                    headers={"Cache-Control": "private, no-store"})
            except ValueError as exc:
                from aose.campaigns.content import CampaignContentError
                if not isinstance(exc, CampaignContentError):
                    raise
                return JSONResponse({"detail": str(exc)}, status_code=403,
                                    headers={"Cache-Control": "private, no-store"})
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).lower() and "busy" not in str(exc).lower():
                    raise
                return JSONResponse({"detail": "Storage is busy. Please try again."}, status_code=503)
        return await call_next(request)
