"""Test-session setup for the Svelte front end.

Pages are Svelte components now. With ``AOSE_SSR=1`` every page response a test
client receives carries the components server-rendered (through Node) for the
exact payload the route built, so HTML assertions check the real UI.

The SSR bundle is rebuilt automatically when any front-end source is newer.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile

os.environ.setdefault("AOSE_SSR", "1")

# Tests that leave a path argument out of create_app() fall back to the state
# root, which defaults to the project root -- the developer's own characters/,
# drafts/ and settings.json. Point it at a throwaway directory per process (and
# so per xdist worker). Tests that care about it still set it via monkeypatch.
os.environ["AOSE_STATE_DIR"] = tempfile.mkdtemp(prefix="aose-test-state-")


def _cache_game_data_loads() -> None:
    """Parse each data directory once per process; hand every caller a fresh copy.

    create_app() and most ``data`` fixtures call GameData.load, ~1200 times a
    run -- over half the suite's time. Unpickling a cached snapshot is ~10x
    cheaper than a load (and ~2x cheaper than copy.deepcopy), and gives every
    caller its own objects, so tests that add or replace catalog entries stay
    isolated. The key fingerprints every file under the directory (path,
    mtime, size), so a test that writes its own YAML still gets a real load.
    """
    import pickle
    from pathlib import Path

    from aose.data.loader import GameData

    original = GameData.load.__func__
    cache: dict = {}

    def fingerprint(data_dir) -> tuple:
        root = Path(data_dir).resolve()
        files = []
        for path in root.rglob("*"):
            if path.is_file():
                stat = path.stat()
                files.append((str(path.relative_to(root)), stat.st_mtime_ns, stat.st_size))
        return str(root), tuple(sorted(files))

    def load(cls, data_dir):
        key = (cls, fingerprint(data_dir))
        if key not in cache:
            cache[key] = pickle.dumps(original(cls, data_dir), pickle.HIGHEST_PROTOCOL)
        return pickle.loads(cache[key])

    GameData.load = classmethod(load)


_cache_game_data_loads()


def pytest_sessionstart(session):
    if os.environ.get("AOSE_SSR") != "1":
        return
    if hasattr(session.config, "workerinput"):
        return  # xdist worker: the controller already rebuilt the bundle
    from aose.web import ssr

    if not ssr.bundle_is_stale():
        return
    npm = shutil.which("npm")
    if npm is None:
        raise RuntimeError("AOSE_SSR=1 needs npm to build the Svelte SSR bundle.")
    if not (ssr.FRONTEND_DIR / "node_modules").exists():
        subprocess.run([npm, "install"], cwd=ssr.FRONTEND_DIR, check=True)
    subprocess.run([npm, "run", "build"], cwd=ssr.FRONTEND_DIR, check=True)


def give_username(database, uid, username):
    """Give a hosted test user their username, so they pass the /welcome gate."""
    from aose.web.auth.usernames import claim_username

    return claim_username(database, uid, username)


def ensure_username(database, uid, name):
    # Normalises old free-text display names into valid usernames, for test convenience only.
    """Idempotent ``give_username`` for service-level campaign tests.

    ``name`` is coerced into a valid username (and made unique if another uid
    holds it), so old display-name fixtures like "Other Ref" still work.
    """
    import re

    from aose.web.auth.usernames import UsernameError, username_for

    existing = username_for(database, uid)
    if existing is not None:
        return existing
    base = re.sub(r"[^A-Za-z0-9_-]", "_", name)[:24].ljust(3, "_")
    try:
        return give_username(database, uid, base)
    except UsernameError:
        return give_username(database, uid, (base[:15] + "_" + re.sub(r"[^A-Za-z0-9_-]", "_", uid))[:24])


def create_campaign_as(service, uid, name, display_name, *args, **kwargs):
    """``CampaignService.create`` for a user whose username is ``display_name``."""
    ensure_username(service.database, uid, display_name)
    return service.create(uid, name, *args, **kwargs)


def request_join_as(service, token, uid, display_name):
    """``CampaignService.request_join`` for a user whose username is ``display_name``."""
    ensure_username(service.database, uid, display_name)
    return service.request_join(token, uid)
