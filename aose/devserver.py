"""Run the app in hosted (signed-in) mode on this machine, for trying hosted-only UI.

    .venv\\Scripts\\python.exe -m aose.devserver            # port 8139, seeded
    .venv\\Scripts\\python.exe -m aose.devserver --reset    # wipe and re-seed

Sets ``AOSE_AUTH`` with the dev sign-in route on (no Google, no emulator),
keeps every write in a throwaway state folder (``.devstate/`` by default) so
local characters are untouched, and on a fresh folder seeds the campaign from
:func:`aose.web.auth.dev_login.seed_dev_campaign`. Then sign in by visiting
``/dev/login?as=Referee`` (or ``Player``, ``Player2``, or any new name).

The session is a cookie, and tabs of one browser share cookies per host name.
To be two users at once, give each its own host: Chromium resolves every
``*.localhost`` name to this machine, so ``http://referee.localhost:8139`` and
``http://player.localhost:8139`` hold separate sign-ins side by side.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

from aose.paths import PROJECT_ROOT

DEFAULT_PORT = 8139
DEFAULT_STATE = PROJECT_ROOT / ".devstate"


def dev_environment(state_dir: Path) -> dict[str, str]:
    return {
        "AOSE_AUTH": "1",
        "AOSE_DEV_LOGIN": "1",
        "AOSE_COOKIE_INSECURE": "1",
        "AOSE_SESSION_SECRET": "dev-only-session-secret",
        "AOSE_STATE_DIR": str(state_dir),
        # The login page renders a Firebase config; dev sign-in never uses it.
        "AOSE_FIREBASE_PROJECT_ID": "demo-aose",
        "AOSE_FIREBASE_API_KEY": "demo-key",
        "AOSE_FIREBASE_AUTH_DOMAIN": "localhost",
    }


def seed(state_dir: Path) -> dict:
    from aose.characters.database import Database
    from aose.data.loader import GameData
    from aose.web.auth.dev_login import seed_dev_campaign

    return seed_dev_campaign(Database(state_dir / "aose.sqlite3"), state_dir / "users",
                             PROJECT_ROOT / "examples", GameData.load(PROJECT_ROOT / "data"))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m aose.devserver", description="Run the app locally in signed-in mode, with /dev/login.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE,
                        help="throwaway state folder (default: .devstate/)")
    parser.add_argument("--reset", action="store_true", help="delete the state folder first")
    parser.add_argument("--no-seed", action="store_true", help="don't seed the dev campaign")
    parser.add_argument("--reload", action="store_true", help="restart on code changes")
    args = parser.parse_args(argv)

    state_dir = args.state_dir.resolve()
    if args.reset and state_dir.exists():
        shutil.rmtree(state_dir)
    fresh = not (state_dir / "aose.sqlite3").exists()
    state_dir.mkdir(parents=True, exist_ok=True)
    whitelist = state_dir / "whitelist.txt"
    if not whitelist.exists():
        whitelist.write_text("*\n", encoding="utf-8")
    # Before any aose.web import: the app module builds its config at import.
    os.environ.update(dev_environment(state_dir))

    if not (PROJECT_ROOT / "aose/web/static/app").exists():
        print("warning: front end not built; run `npm --prefix frontend run build`", file=sys.stderr)
    if fresh and not args.no_seed:
        seeded = seed(state_dir)
        print(f"seeded Dev Campaign {seeded['campaign_id']} (Referee, Player, Player2 pending)")
    for name in ("Referee", "Player", "Player2"):
        print(f"sign in as {name}: http://{name.lower()}.localhost:{args.port}/dev/login?as={name}")

    import uvicorn
    uvicorn.run("aose.web.app:app", host="127.0.0.1", port=args.port, reload=args.reload,
                reload_dirs=[str(PROJECT_ROOT / "aose")] if args.reload else None)


if __name__ == "__main__":
    main()
