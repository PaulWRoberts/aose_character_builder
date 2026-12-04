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
