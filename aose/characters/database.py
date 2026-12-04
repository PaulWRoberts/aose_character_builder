"""Transactional storage for all hosted characters and shared capabilities."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
import logging
import sqlite3
import uuid


_connections: ContextVar[dict[str, sqlite3.Connection]] = ContextVar("aose_connections", default={})
log = logging.getLogger(__name__)


class _Connection(sqlite3.Connection):
    """Post-commit filesystem cleanup never runs for a failed transaction."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.after_commit_callbacks = []

    def commit(self):
        super().commit()
        pending, self.after_commit_callbacks = self.after_commit_callbacks, []
        for callback in pending:
            try:
                callback()
            except Exception:
                # The database commit already succeeded. Keep its result and
                # let durable operation markers make cleanup safe to retry.
                log.exception("Post-commit cleanup failed")

    def rollback(self):
        super().rollback()
        self.after_commit_callbacks.clear()


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._key = str(self.path.resolve())
        with self.transaction() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS characters (
                id TEXT PRIMARY KEY, owner_uid TEXT NOT NULL,
                spec TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1)""")
            conn.execute("CREATE INDEX IF NOT EXISTS characters_owner ON characters(owner_uid)")
            conn.execute("""CREATE TABLE IF NOT EXISTS public_shares (
                token TEXT PRIMARY KEY, character_id TEXT NOT NULL UNIQUE
                REFERENCES characters(id) ON DELETE CASCADE)""")
            conn.execute("CREATE TABLE IF NOT EXISTS hosted_users (uid TEXT PRIMARY KEY)")
            conn.execute("""CREATE TABLE IF NOT EXISTS hosted_finalizations (
                owner_uid TEXT NOT NULL, draft_id TEXT NOT NULL, character_id TEXT NOT NULL,
                PRIMARY KEY(owner_uid, draft_id))""")

    @contextmanager
    def connect(self):
        """Reuse the current request's connection, otherwise open a short read."""
        current = _connections.get().get(self._key)
        if current is not None:
            yield current
            return
        conn = sqlite3.connect(self.path, timeout=5, isolation_level=None,
                               check_same_thread=False, factory=_Connection)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        token = _connections.set({**_connections.get(), self._key: conn})
        try:
            yield conn
        finally:
            _connections.reset(token)
            conn.close()

    @contextmanager
    def transaction(self):
        """Lock before reading; nested callers share the transaction safely."""
        with self.connect() as conn:
            nested = conn.in_transaction
            callback_count = len(conn.after_commit_callbacks)
            savepoint = "nested_" + uuid.uuid4().hex
            conn.execute(f"SAVEPOINT {savepoint}" if nested else "BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                if nested:
                    conn.execute(f"ROLLBACK TO {savepoint}")
                    conn.execute(f"RELEASE {savepoint}")
                    del conn.after_commit_callbacks[callback_count:]
                else:
                    conn.rollback()
                raise
            else:
                if nested:
                    conn.execute(f"RELEASE {savepoint}")
                else:
                    conn.commit()

    def after_commit(self, callback):
        """Queue cleanup on the active connection; nested rollback cancels it."""
        conn = _connections.get().get(self._key)
        if conn is None or not conn.in_transaction:
            raise RuntimeError("after_commit requires an active transaction")
        conn.after_commit_callbacks.append(callback)


@dataclass(frozen=True)
class HostedCharacters:
    database: Database
    uid: str
    game_data: object | None = field(default=None, compare=False, repr=False)
    loaded_revisions: dict[str, int] = field(default_factory=dict, compare=False, repr=False)
    loaded_identities: dict[str, str] = field(default_factory=dict, compare=False, repr=False)

    def row(self, character_id: str, *, identity: str | None = None):
        """Return fresh identity/revision metadata for one of this owner's characters."""
        with self.database.connect() as conn:
            row = conn.execute("SELECT * FROM characters WHERE owner_uid = ? AND id = ?",
                               (self.uid, character_id)).fetchone()
        if row is None or (identity is not None and row["id"] != identity):
            raise FileNotFoundError(f"Character '{character_id}' not found")
        return row

    def revision(self, character_id: str) -> int:
        return self.row(character_id)["revision"]
