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

os.environ.setdefault("AOSE_SSR", "1")


def pytest_sessionstart(session):  # noqa: ARG001 - pytest hook signature
    if os.environ.get("AOSE_SSR") != "1":
        return
    from aose.web import ssr

    if not ssr.bundle_is_stale():
        return
    npm = shutil.which("npm")
    if npm is None:
        raise RuntimeError("AOSE_SSR=1 needs npm to build the Svelte SSR bundle.")
    if not (ssr.FRONTEND_DIR / "node_modules").exists():
        subprocess.run([npm, "install"], cwd=ssr.FRONTEND_DIR, check=True)
    subprocess.run([npm, "run", "build"], cwd=ssr.FRONTEND_DIR, check=True)
