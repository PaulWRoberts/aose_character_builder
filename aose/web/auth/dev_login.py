"""Dev-only sign-in: become any named test user without Google or an emulator.

Exists so hosted-only pages (campaigns, sharing) can be opened and driven on a
local checkout, by a person or an agent in a browser pane. ``GET
/dev/login?as=Referee`` signs the browser in as uid ``dev-referee`` with the
username ``Referee`` (claimed on first use), seeding that user's workspace
exactly as a real first sign-in does.

Three guards keep it out of a deployment:

* the router is mounted only when ``AuthConfig.dev_login`` is set
  (``AOSE_DEV_LOGIN=1``);
* ``AuthConfig.from_env`` refuses ``AOSE_DEV_LOGIN`` unless
  ``AOSE_COOKIE_INSECURE`` is also set, which no HTTPS deployment does;
* the route answers only requests from a loopback client address.

``python -m aose.devserver`` sets all of this up (see ``aose/devserver.py``).
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from aose.characters.database import HostedCharacters
from aose.web.auth.routes import _next_path
from aose.web.auth.usernames import USERNAME_RE, UsernameError, claim_username, username_for
from aose.web.auth.workspace import seed_user_workspace

router = APIRouter()

# The client addresses allowed to use the route. Module-level so tests can add
# Starlette TestClient's "testclient" host.
LOOPBACK_HOSTS = {"127.0.0.1", "::1"}


def dev_uid(name: str) -> str:
    """The fixed uid behind a dev username: ``Referee`` -> ``dev-referee``."""
    return "dev-" + name.lower()


def ensure_dev_user(database, users_root: Path, examples_dir, name: str, game_data=None) -> str:
    """Create (or reuse) dev user ``name`` and return its uid.

    Seeds the workspace like a first real sign-in and claims ``name`` as the
    username, so the user passes the ``/welcome`` gate straight away.
    """
    if not USERNAME_RE.fullmatch(name or ""):
        raise UsernameError("Dev user names are 3–24 letters, numbers, _ or -.")
    uid = dev_uid(name)
    seed_user_workspace(users_root / uid, HostedCharacters(database, uid, game_data), examples_dir)
    if username_for(database, uid) is None:
        claim_username(database, uid, name)
    return uid


@router.get("/dev/login")
def dev_login(request: Request):
    # Sync handler: FastAPI runs it in the threadpool, so the SQLite writes
    # below never block the event loop.
    client = request.client.host if request.client else ""
    if client not in LOOPBACK_HOSTS:
        raise HTTPException(404)
    name = request.query_params.get("as", "").strip()
    state = request.app.state
    try:
        uid = ensure_dev_user(state.database, state.auth_config.users_root,
                              getattr(state, "examples_dir", None), name,
                              getattr(state, "game_data", None))
    except UsernameError as exc:
        raise HTTPException(400, str(exc)) from exc
    request.session.clear()
    request.session["uid"] = uid
    request.session["email"] = f"{uid}@dev.test"
    return RedirectResponse(url=_next_path(request.query_params.get("next")), status_code=303)


def seed_dev_campaign(database, users_root: Path, examples_dir: Path, game_data) -> dict:
    """A ready-made campaign for trying the hosted UI.

    * ``Referee`` runs "Dev Campaign" (rules taken from the first example
      character, so that character is valid under them);
    * ``Player`` is a member with one character in the campaign;
    * ``Player2`` has a pending join request for the referee to review.

    Returns the campaign id and the users' uids.
    """
    from aose.campaigns.service import CampaignService
    from aose.characters.storage import load_character, new_character_id, save_character

    service = CampaignService(database, game_data)
    referee = ensure_dev_user(database, users_root, examples_dir, "Referee", game_data)
    player = ensure_dev_user(database, users_root, examples_dir, "Player", game_data)
    player2 = ensure_dev_user(database, users_root, examples_dir, "Player2", game_data)

    example = sorted(Path(examples_dir).glob("*.json"))[0]
    spec = load_character(example.stem, Path(examples_dir))
    campaign = service.create(referee, "Dev Campaign", ruleset=spec.ruleset)
    invitation = service.invite(campaign["id"], referee)
    request = service.request_join(invitation["token"], player)
    service.review_join(campaign["id"], referee, request["id"], True)
    service.request_join(invitation["token"], player2)

    owner = HostedCharacters(database, player, game_data)
    rules_revision = service.creation_rules(campaign["id"], player)["rules_revision"]
    with database.transaction() as conn:
        identity = save_character(new_character_id(), spec, owner)
        service.complete_creation(conn, campaign["id"], player, identity, rules_revision)
    return {"campaign_id": campaign["id"], "referee": referee, "player": player, "player2": player2,
            "invite_token": invitation["token"]}
