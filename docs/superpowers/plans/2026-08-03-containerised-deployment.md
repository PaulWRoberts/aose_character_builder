# Containerised Deployment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the AOSE builder as a Docker container running with `AOSE_AUTH=1` behind the host Caddy that already serves Foundry VTT on an EC2 Ubuntu box, reachable at `ose-creator.my-website.com` and never indexed.

**Architecture:** Four small additive app changes (one state-directory env var, a health endpoint, a robots endpoint, a no-index response header), then the deployment artefacts: a single-stage Dockerfile with an editable install, a compose file whose only default service is the app bound to `127.0.0.1:8000`, and an opt-in `proxy` profile carrying a Caddy service for hosts that have no proxy of their own. The EC2 host's existing Caddy gains one site block; Foundry is not touched.

**Tech Stack:** Python 3.12, FastAPI/Starlette, uvicorn, Docker + Compose v2, Caddy 2, bash + cron for backups.

**Spec:** [`docs/superpowers/specs/2026-08-03-containerised-deployment-design.md`](../specs/2026-08-03-containerised-deployment-design.md)

---

## Background the implementer needs

**Running the app locally (Windows):**

```powershell
.venv\Scripts\python.exe -m uvicorn aose.web.app:app --reload
```

**Running tests:**

```powershell
.venv\Scripts\python.exe -m pytest tests/ -q
```

A trailing `PermissionError` on `pytest-current` is a known Windows-tempdir quirk in pytest 9. Ignore it. Every task below assumes the full suite is green before you start and green when you finish.

**How auth works today.** `AuthConfig.from_env(project_root)` returns `None` unless `AOSE_AUTH` is set, in which case the app requires a session cookie for every non-public path. "Public" is a tuple of path prefixes in `aose/web/auth/middleware.py`. Per-user storage lives at `users/<uid>/`, resolved by `resolve_workspace()` and stashed on `request.state` by `WorkspaceAuthMiddleware`. Routes only ever read `request.state.characters_dir` / `.drafts_dir` / `.settings_path` — they never touch app-level paths directly.

**Why `create_app` defaults must move.** `aose/web/app.py` currently computes `DEFAULT_CHARACTERS_DIR` and friends at import time from `PROJECT_ROOT`, and uses them as function default arguments. Default arguments are evaluated once, at import — so an environment variable read at import time cannot be changed by a test using `monkeypatch`. The defaults therefore become `None` sentinels resolved inside the function body.

**What is deliberately NOT changed.** `aose/characters/storage.py`, `drafts.py`, and `settings.py` each define their own `DEFAULT_*` module constants. These are only ever function defaults, and every call site in `aose/web/` passes explicit paths from `request.state`. Leave them alone — changing them adds risk and buys nothing.

**Middleware ordering matters.** Starlette applies middleware in reverse registration order: the **last** one added is the **outermost**. `SecurityHeadersMiddleware` must be added last so it wraps everything — including the 303 redirect that `WorkspaceAuthMiddleware` returns for unauthenticated requests, and the mounted `/static` app.

---

## File structure

**Created:**

| Path | Responsibility |
|---|---|
| `aose/paths.py` | Single source of truth for where mutable state lives (`state_dir()`). No dependencies beyond stdlib, so anything may import it. |
| `aose/web/ops_routes.py` | `/healthz` and `/robots.txt`. Operational endpoints only — no game logic. |
| `aose/web/security_headers.py` | `SecurityHeadersMiddleware` — the `X-Robots-Tag` policy. |
| `tests/test_ops_routes.py` | Coverage for the two ops routes and the no-index header. |
| `tests/test_state_dir.py` | Coverage for `AOSE_STATE_DIR` resolution and precedence. |
| `Dockerfile` | Production image. |
| `.dockerignore` | Build-context exclusions. |
| `docker-compose.yml` | App service; Caddy service behind the `proxy` profile. |
| `.env.example` | Documented template for the real `.env`. |
| `deploy/Caddyfile` | Config for the bundled Caddy (portable hosts only). |
| `deploy/caddy-site.example` | The snippet to paste into an existing host Caddyfile. |
| `deploy/backup.sh` | Nightly state tarball, rotation, optional S3 copy. |
| `docs/DEPLOYMENT.md` | The operator runbook. |

**Modified:**

| Path | Change |
|---|---|
| `aose/web/app.py` | Resolve defaults through `state_dir()`; register ops router and security middleware. |
| `aose/web/auth/middleware.py` | Add `/healthz` and `/robots.txt` to `_PUBLIC_PREFIXES`. |
| `.gitignore` | Ignore `.env` and `/deploy/data/`. |
| `docs/ARCHITECTURE.md` | New "Deployment" section. |
| `docs/CHANGELOG.md` | One row at the top of the table. |
| `CLAUDE.md` | `deploy/` row in the layout table; `AOSE_STATE_DIR` note. |

---

## Task 0: Branch

- [ ] **Step 1: Create the feature branch**

```bash
git checkout -b feat/containerised-deployment
```

- [ ] **Step 2: Confirm the suite is green before you start**

Run: `.venv\Scripts\python.exe -m pytest tests/ -q`
Expected: all tests pass (ignore any trailing `PermissionError` on `pytest-current`).

---

## Task 1: Ops routes — `/healthz` and `/robots.txt`

**Files:**
- Create: `aose/web/ops_routes.py`
- Create: `tests/test_ops_routes.py`
- Modify: `aose/web/app.py`
- Modify: `aose/web/auth/middleware.py:9`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_ops_routes.py`:

```python
# tests/test_ops_routes.py
from pathlib import Path

from fastapi.testclient import TestClient

from aose.web.app import create_app
from aose.web.auth.config import AuthConfig
from aose.web.auth.verify import FakeVerifier, VerifiedUser

PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def _auth_client(tmp_path) -> TestClient:
    """A client for an auth-ON app — the deployed configuration."""
    (tmp_path / "whitelist.txt").write_text("alice@gmail.com", encoding="utf-8")
    cfg = AuthConfig(
        session_secret="test-session-secret",
        whitelist_path=tmp_path / "whitelist.txt",
        users_root=tmp_path / "users",
        firebase_project_id="demo", firebase_api_key="k",
        firebase_auth_domain="demo.firebaseapp.com",
        use_emulator=True, emulator_host="localhost:9099", cookie_secure=False,
    )
    tokens = {
        "tok-alice": VerifiedUser(
            uid="uid-alice", email="alice@gmail.com", email_verified=True
        )
    }
    app = create_app(
        data_dir=DATA_DIR,
        characters_dir=tmp_path / "characters",
        drafts_dir=tmp_path / "drafts",
        settings_path=tmp_path / "settings.json",
        auth_config=cfg,
        auth_verifier=FakeVerifier(tokens),
    )
    return TestClient(app)


def test_healthz_is_public_when_auth_on(tmp_path):
    resp = _auth_client(tmp_path).get("/healthz", follow_redirects=False)
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_robots_txt_is_public_when_auth_on(tmp_path):
    resp = _auth_client(tmp_path).get("/robots.txt", follow_redirects=False)
    assert resp.status_code == 200
    assert "User-agent: *" in resp.text
    assert "Disallow: /" in resp.text


def test_ordinary_page_is_still_gated(tmp_path):
    """Guard: making two paths public must not make everything public."""
    resp = _auth_client(tmp_path).get("/", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/login"
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_ops_routes.py -q`
Expected: `test_healthz_is_public_when_auth_on` and `test_robots_txt_is_public_when_auth_on` FAIL with status 303 (the auth middleware redirects them, because the routes do not exist and are not public). `test_ordinary_page_is_still_gated` PASSES already.

- [ ] **Step 3: Create the ops router**

Create `aose/web/ops_routes.py`:

```python
"""Operational endpoints: container health probe and crawler policy.

Both routes must answer before any session exists, so they are listed in
``_PUBLIC_PREFIXES`` in :mod:`aose.web.auth.middleware`. Neither touches game
data, per-user storage, or templates.
"""

from fastapi import APIRouter
from fastapi.responses import JSONResponse, PlainTextResponse

router = APIRouter()

ROBOTS_TXT = "User-agent: *\nDisallow: /\n"


@router.get("/healthz")
async def healthz() -> JSONResponse:
    """Liveness probe for the container HEALTHCHECK and any reverse proxy."""
    return JSONResponse({"status": "ok"})


@router.get("/robots.txt", response_class=PlainTextResponse)
async def robots_txt() -> PlainTextResponse:
    """Disallow all crawling. The deployment is invite-only and unlisted."""
    return PlainTextResponse(ROBOTS_TXT)
```

- [ ] **Step 4: Make both paths public**

In `aose/web/auth/middleware.py`, replace line 9:

```python
_PUBLIC_PREFIXES = ("/login", "/logout", "/static")
```

with:

```python
_PUBLIC_PREFIXES = ("/login", "/logout", "/static", "/healthz", "/robots.txt")
```

`_is_public` matches on `path == p or path.startswith(p + "/")`, so `/robots.txt` matches by exact equality — no trailing-slash concern.

- [ ] **Step 5: Register the router**

In `aose/web/app.py`, add the import alongside the existing router imports (after `from .auth.whitelist import Whitelist`):

```python
from .ops_routes import router as ops_router
```

and register it in `create_app`, immediately before `app.include_router(router)`:

```python
    app.include_router(ops_router)
    app.include_router(router)
```

- [ ] **Step 6: Run the tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_ops_routes.py -q`
Expected: 3 passed.

- [ ] **Step 7: Run the full suite**

Run: `.venv\Scripts\python.exe -m pytest tests/ -q`
Expected: all pass.

- [ ] **Step 8: Commit**

```bash
git add aose/web/ops_routes.py aose/web/app.py aose/web/auth/middleware.py tests/test_ops_routes.py
git commit -m "feat(web): public /healthz and /robots.txt endpoints"
```

---

## Task 2: `X-Robots-Tag` on every response

**Files:**
- Create: `aose/web/security_headers.py`
- Modify: `aose/web/app.py`
- Modify: `tests/test_ops_routes.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_ops_routes.py`:

```python
NOINDEX = "noindex, nofollow, noarchive, nosnippet"


def test_x_robots_tag_on_login_page(tmp_path):
    resp = _auth_client(tmp_path).get("/login")
    assert resp.headers["x-robots-tag"] == NOINDEX


def test_x_robots_tag_on_gated_redirect(tmp_path):
    """The header must survive the auth middleware's 303, not just 200s."""
    resp = _auth_client(tmp_path).get("/", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["x-robots-tag"] == NOINDEX


def test_x_robots_tag_on_robots_txt(tmp_path):
    resp = _auth_client(tmp_path).get("/robots.txt")
    assert resp.headers["x-robots-tag"] == NOINDEX
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_ops_routes.py -q`
Expected: 3 FAIL with `KeyError: 'x-robots-tag'`.

- [ ] **Step 3: Create the middleware**

Create `aose/web/security_headers.py`:

```python
"""Response headers that must hold regardless of which proxy fronts the app.

The hosted deployment is invite-only and must never appear in a search index.
Asserting that here rather than in the reverse-proxy config means the guarantee
travels with the application to any host.
"""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

ROBOTS_TAG = "noindex, nofollow, noarchive, nosnippet"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Stamp ``X-Robots-Tag`` onto every response.

    Registered last in ``create_app`` so it is the outermost layer and therefore
    also covers the auth middleware's redirect responses and the ``/static``
    mount.
    """

    async def dispatch(self, request: Request, call_next):  # type: ignore[override]
        response: Response = await call_next(request)
        response.headers["X-Robots-Tag"] = ROBOTS_TAG
        return response
```

- [ ] **Step 4: Register it outermost**

In `aose/web/app.py`, add the import next to the other local imports:

```python
from .security_headers import SecurityHeadersMiddleware
```

and add the registration in `create_app` **after** the `if auth_config is not None:` block that adds `SessionMiddleware`, and before the `include_router` calls:

```python
    # Registered last => outermost, so it also stamps auth redirects and /static.
    app.add_middleware(SecurityHeadersMiddleware)
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_ops_routes.py -q`
Expected: 6 passed.

- [ ] **Step 6: Run the full suite**

Run: `.venv\Scripts\python.exe -m pytest tests/ -q`
Expected: all pass.

- [ ] **Step 7: Commit**

```bash
git add aose/web/security_headers.py aose/web/app.py tests/test_ops_routes.py
git commit -m "feat(web): X-Robots-Tag noindex on every response"
```

---

## Task 3: `AOSE_STATE_DIR`

**Files:**
- Create: `aose/paths.py`
- Create: `tests/test_state_dir.py`
- Modify: `aose/web/app.py:35-72`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_state_dir.py`:

```python
# tests/test_state_dir.py
from pathlib import Path

from aose.paths import PROJECT_ROOT, state_dir
from aose.web.app import create_app

DATA_DIR = PROJECT_ROOT / "data"


def test_state_dir_defaults_to_project_root(monkeypatch):
    monkeypatch.delenv("AOSE_STATE_DIR", raising=False)
    assert state_dir() == PROJECT_ROOT


def test_state_dir_honours_env(monkeypatch, tmp_path):
    monkeypatch.setenv("AOSE_STATE_DIR", str(tmp_path))
    assert state_dir() == tmp_path


def test_state_dir_is_read_at_call_time(monkeypatch, tmp_path):
    """Not captured at import — a container sets it before create_app() runs."""
    monkeypatch.setenv("AOSE_STATE_DIR", str(tmp_path / "one"))
    assert state_dir() == tmp_path / "one"
    monkeypatch.setenv("AOSE_STATE_DIR", str(tmp_path / "two"))
    assert state_dir() == tmp_path / "two"


def test_create_app_places_all_state_under_state_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("AOSE_STATE_DIR", str(tmp_path))
    monkeypatch.delenv("AOSE_AUTH", raising=False)
    app = create_app(data_dir=DATA_DIR, seed_from_examples=False)
    assert app.state.characters_dir == tmp_path / "characters"
    assert app.state.drafts_dir == tmp_path / "drafts"
    assert app.state.settings_path == tmp_path / "settings.json"


def test_explicit_arguments_beat_the_env_var(monkeypatch, tmp_path):
    """Tests inject tmp_path directly; that must keep working."""
    monkeypatch.setenv("AOSE_STATE_DIR", str(tmp_path / "ignored"))
    monkeypatch.delenv("AOSE_AUTH", raising=False)
    explicit = tmp_path / "explicit"
    app = create_app(
        data_dir=DATA_DIR,
        characters_dir=explicit / "characters",
        drafts_dir=explicit / "drafts",
        settings_path=explicit / "settings.json",
        seed_from_examples=False,
    )
    assert app.state.characters_dir == explicit / "characters"
    assert app.state.drafts_dir == explicit / "drafts"
    assert app.state.settings_path == explicit / "settings.json"


def test_auth_config_resolves_whitelist_and_users_under_state_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("AOSE_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("AOSE_AUTH", "1")
    monkeypatch.setenv("AOSE_SESSION_SECRET", "sess")
    monkeypatch.setenv("AOSE_FIREBASE_PROJECT_ID", "demo")
    monkeypatch.delenv("FIREBASE_AUTH_EMULATOR_HOST", raising=False)
    app = create_app(data_dir=DATA_DIR, seed_from_examples=False, auth_verifier=object())
    cfg = app.state.auth_config
    assert cfg is not None
    assert cfg.whitelist_path == tmp_path / "whitelist.txt"
    assert cfg.users_root == tmp_path / "users"
```

Note on the last test: `auth_verifier=object()` is passed so `create_app` does not call `build_verifier`, which would import `firebase_admin`. `create_app` uses `auth_verifier or build_verifier(auth_config)`, and a bare `object()` is truthy, so the real verifier is never constructed.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest tests/test_state_dir.py -q`
Expected: FAIL at collection with `ModuleNotFoundError: No module named 'aose.paths'`.

- [ ] **Step 3: Create the paths module**

Create `aose/paths.py`:

```python
"""Where mutable state lives.

Everything the app writes — saved characters, drafts, the global settings file,
per-user workspaces, and the invite whitelist — hangs off one directory, so a
container deployment persists all of it with a single volume mount.

Defaults to the project root, which is exactly the historical layout, so a local
checkout is unaffected. Only stdlib imports here: any module may import this
without risking a cycle.
"""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def state_dir() -> Path:
    """Root directory for all mutable state, honouring ``AOSE_STATE_DIR``.

    Read at call time rather than at import, so the value is not frozen into
    function default arguments and tests can vary it with ``monkeypatch``.
    """
    configured = os.environ.get("AOSE_STATE_DIR")
    return Path(configured) if configured else PROJECT_ROOT
```

- [ ] **Step 4: Resolve the app defaults at call time**

In `aose/web/app.py`, replace lines 35–40:

```python
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_CHARACTERS_DIR = PROJECT_ROOT / "characters"
DEFAULT_EXAMPLES_DIR = PROJECT_ROOT / "examples"
DEFAULT_DRAFTS_DIR = PROJECT_ROOT / "drafts"
DEFAULT_SETTINGS_PATH = PROJECT_ROOT / "settings.json"
```

with:

```python
# data/ and examples/ are read-only content that ships with the code, so they
# stay anchored to the source tree. Everything mutable moves with AOSE_STATE_DIR.
DEFAULT_DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_EXAMPLES_DIR = PROJECT_ROOT / "examples"
```

and add to the imports at the top of the file:

```python
from aose.paths import PROJECT_ROOT, state_dir
```

Then replace the `create_app` signature (lines 54–63) and the opening of its body:

```python
def create_app(
    data_dir: Path | None = None,
    characters_dir: Path | None = None,
    drafts_dir: Path | None = None,
    examples_dir: Path | None = None,
    settings_path: Path | None = None,
    seed_from_examples: bool = True,
    auth_config: "AuthConfig | None" = None,
    auth_verifier=None,
) -> FastAPI:
    # None means "derive from the environment"; explicit arguments always win,
    # which is what lets tests inject tmp_path.
    state_root = state_dir()
    data_dir = data_dir if data_dir is not None else DEFAULT_DATA_DIR
    examples_dir = examples_dir if examples_dir is not None else DEFAULT_EXAMPLES_DIR
    characters_dir = characters_dir if characters_dir is not None else state_root / "characters"
    drafts_dir = drafts_dir if drafts_dir is not None else state_root / "drafts"
    settings_path = settings_path if settings_path is not None else state_root / "settings.json"

    app = FastAPI(title="AOSE Character Builder")
```

Leave the rest of the body unchanged except line 72, which becomes:

```python
        auth_config = AuthConfig.from_env(state_root)
```

That single substitution is what moves `users/` and `whitelist.txt` onto the volume.

- [ ] **Step 5: Run the tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest tests/test_state_dir.py -q`
Expected: 6 passed.

- [ ] **Step 6: Run the full suite**

Run: `.venv\Scripts\python.exe -m pytest tests/ -q`
Expected: all pass. If anything fails, the likely cause is a test relying on a `create_app` default that used to be a `PROJECT_ROOT` path — fix by passing the path explicitly in that test, not by reverting this task.

- [ ] **Step 7: Commit**

```bash
git add aose/paths.py aose/web/app.py tests/test_state_dir.py
git commit -m "feat: AOSE_STATE_DIR relocates all mutable state under one root"
```

---

## Task 4: Dockerfile and build context

**Files:**
- Create: `Dockerfile`
- Create: `.dockerignore`

- [ ] **Step 1: Create `.dockerignore`**

Keeps the context small and, critically, keeps `import/` (large copyrighted source PDFs) and any local user data out of the image.

```
.git/
.gitignore
.venv/
venv/
env/
.claude/
.pytest_cache/
__pycache__/
**/__pycache__/
*.pyc
*.egg-info/

# Local user data — the container gets these from the mounted volume
characters/
drafts/
users/
settings.json
whitelist.txt
.env
deploy/data/

# Not needed at runtime
import/
docs/
tests/
tools/
```

- [ ] **Step 2: Create `Dockerfile`**

```dockerfile
# AOSE Character Builder — production image.
#
# Deliberately single-stage: there is no compile step worth isolating. The
# editable install keeps PROJECT_ROOT at /app, so data/, examples/, templates/
# and static/ resolve exactly as they do in a local checkout — a non-editable
# install would drop those non-Python files, since pyproject.toml declares no
# package-data.
#
# WeasyPrint / the "pdf" extra is intentionally NOT installed: server-side PDF
# has never worked and is deferred. /character/{id}/pdf degrades to a clear
# "unavailable" message via aose/web/pdf.py.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    AOSE_STATE_DIR=/data

WORKDIR /app

COPY . /app

RUN pip install --no-cache-dir -e ".[web]" \
    && useradd --create-home --uid 1000 aose \
    && mkdir -p /data \
    && chown -R aose:aose /app /data

USER aose

EXPOSE 8000

# The slim image has no curl; urllib is already there.
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status == 200 else 1)"

# --proxy-headers is required: without it the app sees http behind Caddy and
# gets the request scheme wrong. --forwarded-allow-ips=* is safe because the
# port is published only to 127.0.0.1 on the host, so only the proxy reaches it.
CMD ["uvicorn", "aose.web.app:app", \
     "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips=*"]
```

- [ ] **Step 3: Build the image**

Run: `docker build -t aose-builder:local .`
Expected: build succeeds. Roughly 1–3 minutes on first run; `firebase-admin` pulls `grpcio` and `google-cloud-*`, all as prebuilt linux wheels, so nothing compiles.

If Docker is not installed on the development machine, skip Steps 3–4 and note in the commit message that the image is verified on the EC2 host instead. Do not mark them complete if they were not run.

- [ ] **Step 4: Smoke-test the image with auth off**

```bash
docker run --rm -d --name aose-smoke -p 127.0.0.1:8000:8000 aose-builder:local
```

Then:

Run: `curl -i http://127.0.0.1:8000/healthz`
Expected: `HTTP/1.1 200 OK`, header `x-robots-tag: noindex, nofollow, noarchive, nosnippet`, body `{"status":"ok"}`.

Run: `curl -s http://127.0.0.1:8000/robots.txt`
Expected: `User-agent: *` and `Disallow: /`.

Clean up: `docker rm -f aose-smoke`

- [ ] **Step 5: Commit**

```bash
git add Dockerfile .dockerignore
git commit -m "build: production Dockerfile and build-context exclusions"
```

---

## Task 5: Compose, environment template, gitignore

**Files:**
- Create: `docker-compose.yml`
- Create: `.env.example`
- Create: `deploy/Caddyfile`
- Create: `deploy/caddy-site.example`
- Modify: `.gitignore`

- [ ] **Step 1: Create `docker-compose.yml`**

```yaml
# Default stack is the app alone, published to 127.0.0.1 only, so an existing
# host reverse proxy (the EC2 box already runs Caddy for Foundry VTT) can front
# it without any port contention.
#
# On a host with no proxy of its own:
#     docker compose --profile proxy up -d
# which additionally starts a Caddy container that terminates TLS automatically.

services:
  app:
    build: .
    image: aose-builder:local
    env_file: .env
    environment:
      AOSE_STATE_DIR: /data
    ports:
      - "127.0.0.1:8000:8000"
    volumes:
      - ./deploy/data:/data
    restart: unless-stopped

  caddy:
    image: caddy:2-alpine
    profiles: ["proxy"]
    depends_on:
      - app
    env_file: .env
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./deploy/Caddyfile:/etc/caddy/Caddyfile:ro
      - caddy_data:/data
      - caddy_config:/config
    restart: unless-stopped

volumes:
  caddy_data:
  caddy_config:
```

- [ ] **Step 2: Create `deploy/Caddyfile`**

Only read by the bundled Caddy under the `proxy` profile. `{$VAR}` is Caddy's environment substitution, filled from `.env` via `env_file`.

```
{$AOSE_SITE_ADDRESS} {
	reverse_proxy app:8000
}
```

- [ ] **Step 3: Create `deploy/caddy-site.example`**

This is the snippet the operator pastes into the *host* Caddyfile on EC2 — the one Foundry already uses. It is not read by anything automatically.

```
# Paste into the Caddyfile that already serves Foundry VTT, then:
#     sudo caddy reload --config /etc/caddy/Caddyfile
# Caddy obtains and renews the certificate automatically once the DNS A record
# for this name points at the instance and ports 80/443 are reachable.

ose-creator.my-website.com {
	reverse_proxy 127.0.0.1:8000
}
```

- [ ] **Step 4: Create `.env.example`**

```bash
# Copy to .env, fill in, then: chmod 600 .env
# .env is gitignored and must never be committed.

# ── Auth: hosted, multi-user ───────────────────────────────────────────
AOSE_AUTH=1

# Generate with:
#   python -c "import secrets; print(secrets.token_urlsafe(32))"
# Changing this invalidates every existing session cookie.
AOSE_SESSION_SECRET=

# From the Firebase/GCIP console web app config. No service-account key is
# needed: token verification checks the JWT against Google's public certs and
# the project id, and calls no authenticated API.
AOSE_FIREBASE_PROJECT_ID=
AOSE_FIREBASE_API_KEY=
AOSE_FIREBASE_AUTH_DOMAIN=

# ── State ──────────────────────────────────────────────────────────────
# Container path; the compose file mounts ./deploy/data here.
AOSE_STATE_DIR=/data

# ── Bundled Caddy — only used with `--profile proxy` ───────────────────
# Ignored on the EC2 host, where the existing host Caddy fronts the app.
AOSE_SITE_ADDRESS=ose-creator.my-website.com

# ── Backups ────────────────────────────────────────────────────────────
# Optional. When set, deploy/backup.sh also copies each tarball off-instance.
# Requires the AWS CLI and an instance role with s3:PutObject on the bucket.
#AOSE_BACKUP_S3=s3://my-bucket/aose
```

- [ ] **Step 5: Update `.gitignore`**

Append to the end of `.gitignore`:

```
# Deployment secrets and live state
.env
/deploy/data/
```

- [ ] **Step 6: Verify the compose file parses and the profile is inert**

Run: `docker compose config --services`
Expected: prints `app` only — `caddy` is hidden because the `proxy` profile is not active. This is the guarantee that the bundled Caddy cannot contend with the host Caddy for :80/:443.

Run: `docker compose --profile proxy config --services`
Expected: prints both `app` and `caddy`.

Note: `docker compose config` requires a `.env` to exist because of `env_file`. Create a throwaway one first (`cp .env.example .env`) if needed; it is gitignored.

- [ ] **Step 7: Commit**

```bash
git add docker-compose.yml .env.example deploy/Caddyfile deploy/caddy-site.example .gitignore
git commit -m "build: compose stack, env template, optional Caddy proxy profile"
```

---

## Task 6: Backup script

**Files:**
- Create: `deploy/backup.sh`

- [ ] **Step 1: Create the script**

```bash
#!/usr/bin/env bash
# Nightly backup of the AOSE state directory.
#
# The state dir is small JSON (per-user characters, drafts, settings, and the
# whitelist), so a full tarball per night is cheap. Local rotation protects
# against app bugs and accidental deletion; set AOSE_BACKUP_S3 in .env for
# off-instance copies that survive losing the instance.
#
# Install:
#     chmod +x deploy/backup.sh
#     crontab -e
#     0 3 * * * /srv/aose/aose-builder/deploy/backup.sh >> /var/log/aose-backup.log 2>&1

set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
state_dir="${AOSE_BACKUP_SOURCE:-$here/data}"
backup_dir="${AOSE_BACKUP_DIR:-/srv/aose/backups}"
retain_days="${AOSE_BACKUP_RETAIN_DAYS:-14}"
env_file="$here/../.env"

if [[ ! -d "$state_dir" ]]; then
	echo "state dir not found: $state_dir" >&2
	exit 1
fi

# Read only the one setting we need, rather than sourcing .env wholesale —
# .env holds container-side paths that would clobber this script's variables.
s3_dest="${AOSE_BACKUP_S3:-}"
if [[ -z "$s3_dest" && -f "$env_file" ]]; then
	s3_dest="$(sed -n 's/^AOSE_BACKUP_S3=//p' "$env_file" | tail -n 1)"
fi

mkdir -p "$backup_dir"
archive="$backup_dir/aose-$(date -u +%Y%m%d-%H%M%S).tar.gz"

tar -czf "$archive" -C "$(dirname "$state_dir")" "$(basename "$state_dir")"
echo "wrote $archive"

find "$backup_dir" -name 'aose-*.tar.gz' -mtime "+$retain_days" -delete

if [[ -n "$s3_dest" ]]; then
	aws s3 cp "$archive" "$s3_dest/" --only-show-errors
	echo "uploaded to $s3_dest"
fi
```

- [ ] **Step 2: Mark it executable in git**

Windows checkouts do not carry the execute bit, so set it explicitly:

```bash
git update-index --add --chmod=+x deploy/backup.sh
```

- [ ] **Step 3: Verify it runs**

This must be run on a Linux host (the EC2 box, or WSL). On Windows, defer to first deploy and do not mark this step complete.

```bash
mkdir -p deploy/data/users/demo && echo '{}' > deploy/data/users/demo/probe.json
AOSE_BACKUP_DIR=/tmp/aose-backup-test ./deploy/backup.sh
tar -tzf /tmp/aose-backup-test/aose-*.tar.gz | grep users/demo/probe.json
```

Expected: `wrote /tmp/aose-backup-test/aose-<stamp>.tar.gz`, and the `grep` prints `data/users/demo/probe.json`.

Clean up: `rm -rf /tmp/aose-backup-test deploy/data/users/demo`

- [ ] **Step 4: Commit**

```bash
git add deploy/backup.sh
git commit -m "ops: nightly state backup with rotation and optional S3 copy"
```

---

## Task 7: Deployment runbook

**Files:**
- Create: `docs/DEPLOYMENT.md`

- [ ] **Step 1: Write the runbook**

Write `docs/DEPLOYMENT.md` with the sections below, in this order — it is meant to be followed top to bottom by an operator who has an EC2 Ubuntu instance already running Foundry VTT and nothing else prepared.

**1. What this deploys.** One paragraph: Docker container, auth-on multi-tenant, behind the host's existing Caddy, no crawling. State on one bind-mounted volume.

**2. Prerequisites.** EC2 Ubuntu with Foundry already running behind host Caddy; ports 80 and 443 already open in the security group (no new ports needed); DNS control for `my-website.com`; a Google Cloud account.

**3. Google Cloud Identity Platform setup.** Nothing exists yet, so give explicit console steps:

   1. Create a Google Cloud project at <https://console.cloud.google.com/projectcreate>. Note the **project ID** (not the display name).
   2. Enable Identity Platform: <https://console.cloud.google.com/customer-identity>. Click **Enable Identity Platform**.
   3. Add the Google provider: Identity Platform → **Providers** → **Add a provider** → **Google** → Enable → Save.
   4. Get the web config: Identity Platform → **Providers** → **Application setup details**. Copy `apiKey` and `authDomain`.
   5. Authorised domains: Identity Platform → **Settings** → **Security** → **Authorised domains** → add `ose-creator.my-website.com`. Without this the Google sign-in popup is rejected by Firebase and login silently fails.
   6. No service-account key is required — the app verifies ID tokens against Google's public certificates using the project ID alone.

   State that `AOSE_FIREBASE_PROJECT_ID` is the project ID, `AOSE_FIREBASE_API_KEY` is `apiKey`, and `AOSE_FIREBASE_AUTH_DOMAIN` is `authDomain`.

**4. Install Docker on Ubuntu.**

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER"
```

Note that the group change needs a new login shell to take effect. Add a warning that on a 1 GB instance (`t3.micro`) the image build can run out of memory, with the fix:

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

**5. Clone and configure.**

```bash
sudo mkdir -p /srv/aose && sudo chown "$USER" /srv/aose
cd /srv/aose
git clone <repo-url> aose-builder
cd aose-builder
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(32))"   # paste into AOSE_SESSION_SECRET
chmod 600 .env
mkdir -p deploy/data
sudo chown -R 1000:1000 deploy/data     # container runs as uid 1000
```

Explain that the `chown` is required because the container runs as a non-root user and the bind mount inherits host ownership.

**6. DNS.** Create an `A` record for `ose-creator` pointing at the instance's elastic IP. Verify with `dig +short ose-creator.my-website.com` before continuing — Caddy's certificate request will fail if DNS has not propagated.

**7. Start the app.**

```bash
docker compose up -d --build
docker compose ps          # expect state "running (healthy)" within ~30s
curl -s localhost:8000/healthz
```

Expected: `{"status":"ok"}`.

**8. Add the Caddy site block.** Show the contents of `deploy/caddy-site.example`, say to append it to the existing Caddyfile that serves Foundry, then:

```bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

Emphasise that nothing about the Foundry site block changes, and Foundry's pm2 process and update path are unaffected.

**9. Invite users.** Add one email per line to `deploy/data/whitelist.txt`. The file is re-read on every request, so no restart is needed. A Google-authenticated user whose email is absent gets a 403. Blank lines and `#` comments are ignored.

**10. Verify end to end.** Visit `https://ose-creator.my-website.com`, expect a redirect to `/login`, sign in with a whitelisted Google account, and confirm the character list loads with the seeded examples. Then confirm `curl -sI https://ose-creator.my-website.com/ | grep -i x-robots-tag` returns the noindex header, and that `/robots.txt` disallows everything.

**11. Updating.**

```bash
cd /srv/aose/aose-builder
git pull
docker compose up -d --build
```

Note there is no registry and no CI — the box builds from the checkout.

**12. Backups.** The cron line from `deploy/backup.sh`, and how to enable S3 (set `AOSE_BACKUP_S3` in `.env`, attach an instance role with `s3:PutObject`). Restoring is `tar -xzf <archive> -C deploy/` after stopping the stack.

**13. Troubleshooting.**
   - *Redirect loop on login* — `AOSE_SESSION_SECRET` empty, or the app is not receiving `X-Forwarded-Proto`. Check that the Caddy block uses `reverse_proxy` (which sets the header automatically) and that the container command retains `--proxy-headers`.
   - *"not invited" 403* — email missing from `deploy/data/whitelist.txt`, or a different Google account than expected.
   - *Sign-in popup closes with no error* — the domain is not in GCIP's authorised domains list.
   - *Permission errors writing characters* — `deploy/data` not owned by uid 1000.
   - *Certificate not issued* — DNS not yet pointing at the instance, or port 80 blocked in the security group.

**14. Known gaps.** Server-side PDF (`/character/{id}/pdf`) is deliberately disabled: WeasyPrint is not installed in the image, and the route returns an "unavailable" message. To be developed properly later.

- [ ] **Step 2: Commit**

```bash
git add docs/DEPLOYMENT.md
git commit -m "docs: deployment runbook"
```

---

## Task 8: Project documentation

**Files:**
- Modify: `docs/ARCHITECTURE.md`
- Modify: `docs/CHANGELOG.md`
- Modify: `CLAUDE.md`

- [ ] **Step 1: Add a Deployment section to `docs/ARCHITECTURE.md`**

Add a new top-level section immediately after the existing "Hosting & auth" section (it ends just before `## Companions & Holdings`). Deployment is a genuinely new subsystem, so a new section is correct rather than an in-place edit.

```markdown
---

## Deployment

The app ships as a single Docker image and is deployed by building on the target
host (`git pull && docker compose up -d --build`) — no registry, no CI.

- **`aose/paths.py`** — `state_dir()` returns `AOSE_STATE_DIR` or, unset, the
  project root. Every mutable path (`characters/`, `drafts/`, `settings.json`,
  `users/`, `whitelist.txt`) hangs off it, so one volume mount persists all
  state. `data/` and `examples/` stay anchored to the source tree: they are
  read-only content that ships with the code.
- **`create_app()` defaults are resolved at call time**, not as function default
  arguments, because default arguments freeze at import and would capture the
  environment too early. Explicit arguments still win, which is what lets tests
  inject `tmp_path`.
- **Image** (`Dockerfile`) — `python:3.12-slim`, single stage, editable install
  so `PROJECT_ROOT` lands at `/app` and templates/static/data resolve normally.
  Runs as uid 1000. `HEALTHCHECK` polls `/healthz`. WeasyPrint is deliberately
  absent; server-side PDF stays dormant.
- **uvicorn runs with `--proxy-headers`** so the app sees the real scheme behind
  a TLS-terminating proxy; the port is published only on `127.0.0.1`.
- **`docker-compose.yml`** — the app is the only default service. A `caddy`
  service sits behind `profiles: ["proxy"]` for hosts with no proxy of their
  own; on the production EC2 box the profile is never activated, so it cannot
  contend for :80/:443 with the host Caddy that already serves Foundry VTT.
- **`aose/web/ops_routes.py`** — `/healthz` and `/robots.txt`, both listed in
  `_PUBLIC_PREFIXES` so they answer without a session.
- **`aose/web/security_headers.py`** — `SecurityHeadersMiddleware` stamps
  `X-Robots-Tag: noindex, nofollow, noarchive, nosnippet` on every response.
  Registered last in `create_app`, so it is outermost and also covers auth
  redirects and `/static`. Kept in the app rather than the proxy so the
  guarantee travels to any host.
- **`deploy/backup.sh`** — nightly tarball of the state dir, 14-day rotation,
  optional S3 copy via `AOSE_BACKUP_S3`.

The operator runbook is [`DEPLOYMENT.md`](DEPLOYMENT.md).
```

- [ ] **Step 2: Add the changelog row**

In `docs/CHANGELOG.md`, insert immediately below the `|---|---|---|---|` separator line:

```markdown
| 2026-08-03 | Containerised deployment: `AOSE_STATE_DIR` single-volume state root, public `/healthz` + `/robots.txt`, `X-Robots-Tag` noindex middleware, Dockerfile + compose (app-only by default, opt-in `proxy` Caddy profile), backup script, and a full EC2/GCIP runbook | feat/containerised-deployment | specs/2026-08-03-containerised-deployment-design.md · plans/2026-08-03-containerised-deployment.md |
```

- [ ] **Step 3: Update `CLAUDE.md`**

Add a row to the Layout table, after the `aose/web/auth/` row:

```markdown
| `deploy/` | Deployment assets: `Caddyfile` (bundled proxy profile), `caddy-site.example` (snippet for an existing host proxy), `backup.sh`, and the gitignored `data/` state volume |
```

Add this paragraph at the end of the "Storage shapes" section:

```markdown
- `AOSE_STATE_DIR` (see `aose/paths.py`) relocates every mutable path —
  `characters/`, `drafts/`, `settings.json`, `users/`, `whitelist.txt` — under a
  single root. Unset it defaults to the project root, so local dev is unchanged;
  the container sets it to `/data`. `data/` and `examples/` are read-only and
  stay in the source tree. See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).
```

- [ ] **Step 4: Commit**

```bash
git add docs/ARCHITECTURE.md docs/CHANGELOG.md CLAUDE.md
git commit -m "docs: deployment architecture, changelog row, orientation notes"
```

---

## Task 9: Final verification

- [ ] **Step 1: Full test suite**

Run: `.venv\Scripts\python.exe -m pytest tests/ -q`
Expected: all pass. Record the actual count in the summary — do not claim a pass you have not seen.

- [ ] **Step 2: Confirm auth-off local behaviour is unchanged**

Run: `.venv\Scripts\python.exe -m uvicorn aose.web.app:app --port 8001`
Then in another shell: `curl -s http://127.0.0.1:8001/healthz` and open `http://127.0.0.1:8001/`.
Expected: health returns `{"status":"ok"}`, the character list renders without any login, and `characters/`, `drafts/`, `settings.json` are still read from the project root (no `AOSE_STATE_DIR` set).

- [ ] **Step 3: Confirm no secrets are staged**

Run: `git status --short` and `git check-ignore -v .env deploy/data`
Expected: `.env` and `deploy/data` are both reported as ignored; neither appears in `git status`.

- [ ] **Step 4: Push the branch**

```bash
git push -u origin feat/containerised-deployment
```

- [ ] **Step 5: Report what was and was not verified**

State explicitly which steps ran on Windows only, and which of the Docker/bash steps (Task 4 Steps 3–4, Task 6 Step 3) are deferred to the EC2 host. The remaining live checks — a real Google sign-in through the deployed domain, and confirming that token verification genuinely needs no service-account key — happen during the first deploy and are listed in the runbook's verification section.

---

## Deferred to first deploy

These cannot be verified from the development machine and are called out in `docs/DEPLOYMENT.md` step 10:

1. **The no-service-account-key conclusion.** If `auth.verify_id_token` turns out to require credentials, the fix is to mount a service-account JSON read-only and set `GOOGLE_APPLICATION_CREDENTIALS` in the compose file — a compose change and a runbook step, not a redesign.
2. **Caddy certificate issuance** for the new hostname.
3. **End-to-end Google sign-in** and per-user workspace creation under `deploy/data/users/`.
