"""Campaign schema shared by lifecycle and atomic award services."""
from contextlib import contextmanager

# Each statement runs separately so initialization never commits an enclosing
# character transaction (sqlite3.executescript would do so).
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS campaigns (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, referee_uid TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('active','archived')),
        revision INTEGER NOT NULL DEFAULT 1 CHECK(revision > 0),
        ruleset TEXT NOT NULL DEFAULT '{}',
        rules_revision INTEGER NOT NULL DEFAULT 1 CHECK(rules_revision > 0))""",
    """CREATE TABLE IF NOT EXISTS members (
        campaign_id TEXT NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
        uid TEXT NOT NULL, display_name TEXT NOT NULL, id TEXT NOT NULL UNIQUE,
        PRIMARY KEY(campaign_id,uid))""",
    """CREATE TABLE IF NOT EXISTS assignments (
        id TEXT PRIMARY KEY,
        campaign_id TEXT NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
        character_id TEXT NOT NULL UNIQUE REFERENCES characters(id) ON DELETE CASCADE,
        peer_shared INTEGER NOT NULL DEFAULT 0 CHECK(peer_shared IN (0,1)),
        rules_overrides TEXT NOT NULL DEFAULT '{}',
        grandfathered_items TEXT NOT NULL DEFAULT '[]')""",
    """CREATE TABLE IF NOT EXISTS invitations (
        id TEXT PRIMARY KEY,
        campaign_id TEXT NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
        token_hash TEXT NOT NULL UNIQUE, expires_at INTEGER NOT NULL,
        revoked INTEGER NOT NULL DEFAULT 0 CHECK(revoked IN (0,1)))""",
    """CREATE TABLE IF NOT EXISTS join_requests (
        id TEXT PRIMARY KEY,
        campaign_id TEXT NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
        uid TEXT NOT NULL, display_name TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending','approved','declined','cancelled')))""",
    """CREATE UNIQUE INDEX IF NOT EXISTS campaign_pending_join
        ON join_requests(campaign_id,uid) WHERE status='pending'""",
    """CREATE TABLE IF NOT EXISTS nominations (
        id TEXT PRIMARY KEY,
        campaign_id TEXT NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
        nominee_uid TEXT NOT NULL, expires_at INTEGER NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending','accepted','declined','cancelled')))""",
    """CREATE UNIQUE INDEX IF NOT EXISTS campaign_pending_nomination
        ON nominations(campaign_id) WHERE status='pending'""",
    """CREATE TABLE IF NOT EXISTS award_previews (
        id TEXT PRIMARY KEY,
        campaign_id TEXT NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
        actor_uid TEXT NOT NULL, campaign_revision INTEGER NOT NULL,
        expires_at INTEGER NOT NULL, payload TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS operations (
        id TEXT PRIMARY KEY,
        campaign_id TEXT NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
        actor_uid TEXT NOT NULL, kind TEXT NOT NULL, created_at INTEGER NOT NULL,
        session_label TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL DEFAULT '',
        payload TEXT NOT NULL, reverses_id TEXT UNIQUE REFERENCES operations(id))""",
    """CREATE TABLE IF NOT EXISTS operation_recipients (
        operation_id TEXT NOT NULL REFERENCES operations(id) ON DELETE CASCADE,
        character_id TEXT NOT NULL, owner_uid TEXT NOT NULL, name TEXT NOT NULL,
        before_spec TEXT NOT NULL, after_spec TEXT NOT NULL,
        post_revision INTEGER NOT NULL, details TEXT NOT NULL,
        PRIMARY KEY(operation_id,character_id))""",
    """CREATE INDEX IF NOT EXISTS campaign_receipt_owner
        ON operation_recipients(owner_uid,operation_id)""",
    """CREATE TRIGGER IF NOT EXISTS assignment_removed
        AFTER DELETE ON assignments BEGIN
          UPDATE campaigns SET revision=revision+1 WHERE id=OLD.campaign_id;
          DELETE FROM award_previews WHERE campaign_id=OLD.campaign_id;
        END""",
)


def initialize_schema(conn):
    for statement in SCHEMA:
        conn.execute(statement)


init_schema = initialize_schema


def ensure_schema(database):
    """An already initialized service must not acquire a writer lock on GET."""
    with database.connect() as conn:
        ready = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='campaigns'").fetchone()
    if ready:
        return
    with database.transaction() as conn:
        initialize_schema(conn)


@contextmanager
def read_snapshot(database):
    """Read one authority/data snapshot without blocking an active writer."""
    with database.connect() as conn:
        own_transaction = not conn.in_transaction
        if own_transaction:
            conn.execute('BEGIN')
        try:
            yield conn
        except BaseException:
            if own_transaction:
                conn.rollback()
            raise
        else:
            if own_transaction:
                conn.commit()
