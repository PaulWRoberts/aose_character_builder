"""Read-only share links: token -> (owner uid, character id).

One registry file for the whole deployment, so resolving a link is a single
lookup rather than a scan of every user's workspace.

Share state deliberately lives outside :class:`CharacterSpec`: a character's
exported JSON must never carry a live share token, or mailing someone your
character file would hand them a working link.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

# 32 bytes -> 256 bits of entropy, ~43 URL-safe characters.
_TOKEN_BYTES = 32


@dataclass(frozen=True)
class ShareTarget:
    """Where a share token points. Both fields are untrusted until validated."""

    uid: str
    character_id: str


def _read(registry_path: Path) -> dict[str, object]:
    """Return the token map, or an empty one if unreadable.

    Values are typed as ``object`` rather than ``dict[str, str]`` because the
    file is untrusted JSON — an individual entry is not guaranteed to be a
    dict. Callers must go through :func:`_matches` (or check ``isinstance``
    themselves) before touching an entry's contents.

    Degrades to "nothing is shared" rather than raising: a corrupt registry
    must not take down an owner's own sheet.
    """
    if not registry_path.exists():
        return {}
    try:
        raw = json.loads(registry_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        log.warning("share registry at %s is unreadable; treating as empty", registry_path)
        return {}
    shares = raw.get("shares") if isinstance(raw, dict) else None
    return shares if isinstance(shares, dict) else {}


def _write(registry_path: Path, shares: dict[str, object]) -> None:
    """Write atomically. This is the one file every user's shares live in, so a
    crash mid-write must not lose or truncate everyone else's."""
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = registry_path.with_name(registry_path.name + ".tmp")
    tmp.write_text(json.dumps({"shares": shares}, indent=2), encoding="utf-8")
    os.replace(tmp, registry_path)


def _matches(entry: object, uid: str, character_id: str) -> bool:
    return (
        isinstance(entry, dict)
        and entry.get("uid") == uid
        and entry.get("character_id") == character_id
    )


def token_for(registry_path: Path, uid: str, character_id: str) -> str | None:
    """The character's live token, or ``None`` if it is not shared."""
    for token, entry in _read(registry_path).items():
        if _matches(entry, uid, character_id):
            return token
    return None


def mint(registry_path: Path, uid: str, character_id: str) -> str:
    """Return the character's token, creating one if it has none.

    Idempotent, so re-clicking Share never invalidates a URL already sent.
    """
    shares = _read(registry_path)
    for token, entry in shares.items():
        if _matches(entry, uid, character_id):
            return token
    token = secrets.token_urlsafe(_TOKEN_BYTES)
    shares[token] = {"uid": uid, "character_id": character_id}
    _write(registry_path, shares)
    return token


def revoke(registry_path: Path, uid: str, character_id: str) -> None:
    """Drop the character's share, if any. Safe to call on an unshared character."""
    shares = _read(registry_path)
    remaining = {t: e for t, e in shares.items() if not _matches(e, uid, character_id)}
    if len(remaining) != len(shares):
        _write(registry_path, remaining)


def drop_token(registry_path: Path, token: str) -> None:
    """Remove one token by value — used to self-heal an entry whose target is gone."""
    shares = _read(registry_path)
    if shares.pop(token, None) is not None:
        _write(registry_path, shares)


def resolve(registry_path: Path, token: str) -> ShareTarget | None:
    """Look a token up. ``None`` covers unknown, revoked, and malformed alike —
    callers must not distinguish them to a viewer."""
    entry = _read(registry_path).get(token)
    if not isinstance(entry, dict):
        return None
    uid, character_id = entry.get("uid"), entry.get("character_id")
    if not uid or not character_id:
        return None
    return ShareTarget(uid=uid, character_id=character_id)


def shared_character_ids(registry_path: Path, uid: str) -> frozenset[str]:
    """Every character id this user currently has a live link for.

    One file read for a whole index page, rather than one per character.
    """
    return frozenset(
        entry["character_id"]
        for entry in _read(registry_path).values()
        if isinstance(entry, dict) and entry.get("uid") == uid and entry.get("character_id")
    )
