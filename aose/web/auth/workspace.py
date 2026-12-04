from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from starlette.requests import Request

from aose.web.auth.identity import safe_uid
from aose.characters.database import HostedCharacters
from aose.characters.storage import load_character, new_character_id, save_character


@dataclass(frozen=True)
class Workspace:
    """Owner-scoped character storage and the remaining workspace paths."""

    characters_dir: Path | HostedCharacters
    drafts_dir: Path
    settings_path: Path


def resolve_workspace(request: Request) -> Workspace:
    """Resolve the per-request workspace.

    Auth off (``app.state.auth_config is None``): mirror the global dirs.
    Auth on: use SQLite characters and ``users/<uid>/`` drafts/settings.
    """
    state = request.app.state
    config = getattr(state, "auth_config", None)
    if config is None:
        return Workspace(
            characters_dir=state.characters_dir,
            drafts_dir=state.drafts_dir,
            settings_path=state.settings_path,
        )
    uid = safe_uid(request.session["uid"])  # gate guarantees presence when auth on
    user_base = config.users_root / uid
    characters_dir = HostedCharacters(state.database, uid, getattr(state, "game_data", None))
    drafts_dir = user_base / "drafts"
    settings_path = user_base / "settings.json"
    seed_user_workspace(user_base, characters_dir, getattr(state, "examples_dir", None))
    return Workspace(
        characters_dir=characters_dir,
        drafts_dir=drafts_dir,
        settings_path=settings_path,
    )


def seed_user_workspace(user_base: Path, characters_dir: Path | HostedCharacters, examples_dir) -> None:
    """Seed hosted examples once per database uid; preserve legacy files."""
    if isinstance(characters_dir, HostedCharacters):
        (user_base / "drafts").mkdir(parents=True, exist_ok=True)
        with characters_dir.database.connect() as conn:
            if conn.execute("SELECT 1 FROM hosted_users WHERE uid = ?", (characters_dir.uid,)).fetchone():
                return
        with characters_dir.database.transaction() as conn:
            if conn.execute("SELECT 1 FROM hosted_users WHERE uid = ?", (characters_dir.uid,)).fetchone():
                return
            if examples_dir is not None and Path(examples_dir).exists():
                for example in sorted(Path(examples_dir).glob("*.json")):
                    save_character(new_character_id(), load_character(example.stem, Path(examples_dir)), characters_dir)
            conn.execute("INSERT INTO hosted_users(uid) VALUES (?)", (characters_dir.uid,))
        return
    if user_base.exists():
        return
    characters_dir.mkdir(parents=True, exist_ok=True)
    (user_base / "drafts").mkdir(parents=True, exist_ok=True)
    if examples_dir is not None and Path(examples_dir).exists():
        for example in Path(examples_dir).glob("*.json"):
            (characters_dir / example.name).write_bytes(example.read_bytes())


def current_uid(request: Request) -> str | None:
    """The signed-in user's uid, or ``None`` when auth is off.

    ``None`` is the auth-off answer, not an error: local single-user mode has no
    user identity, and identity-keyed features (sharing) are inert there.
    """
    if getattr(request.app.state, "auth_config", None) is None:
        return None
    uid = request.session.get("uid")
    return safe_uid(uid) if uid else None
