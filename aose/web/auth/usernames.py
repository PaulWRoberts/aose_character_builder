"""Hosted, site-wide usernames: chosen once at first sign-in, never changed.

Stored in the ``usernames`` table (created by ``Database``). Uniqueness is
case-insensitive (``COLLATE NOCASE``); the case the user typed is kept for
display. Campaign ``members`` / ``join_requests`` keep a denormalized copy in
their ``display_name`` column, rewritten here when the username is claimed.
"""
from __future__ import annotations

import re
import sqlite3

USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{3,24}$")

_FORMAT = "Usernames are 3–24 letters, numbers, _ or -."
_TAKEN = "That username is taken."
_ALREADY_SET = "Your username is already set."


class UsernameError(ValueError):
    """A refused claim; the message is shown to the user."""


def username_for(database, uid: str) -> str | None:
    with database.connect() as conn:
        row = conn.execute("SELECT username FROM usernames WHERE uid = ?", (uid,)).fetchone()
    return row[0] if row else None


def _has_table(conn, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                        (name,)).fetchone() is not None


def claim_username(database, uid: str, username: str) -> str:
    """Give ``uid`` its permanent ``username``; returns the stored spelling."""
    username = (username or "").strip()
    if not USERNAME_RE.fullmatch(username):
        raise UsernameError(_FORMAT)
    with database.transaction() as conn:
        if conn.execute("SELECT 1 FROM usernames WHERE uid = ?", (uid,)).fetchone():
            raise UsernameError(_ALREADY_SET)
        try:
            conn.execute("INSERT INTO usernames(uid, username) VALUES (?, ?)", (uid, username))
        except sqlite3.IntegrityError as exc:
            raise UsernameError(_TAKEN) from exc
        for table in ("members", "join_requests"):
            if _has_table(conn, table):
                conn.execute(f"UPDATE {table} SET display_name = ? WHERE uid = ?", (username, uid))
    return username
