# Containerised deployment — design

**Date:** 2026-08-03
**Status:** approved, ready for planning

## Goal

Deploy the AOSE builder as a hosted, multi-tenant service at
`ose-creator.my-website.com`, running on an AWS EC2 Ubuntu instance that also
hosts Foundry VTT. The deployment must be portable — the same artefacts should
bring the app up on any Docker host — must run with `AOSE_AUTH=1` (GCIP sign-in,
per-user workspaces), and must not be crawled or indexed.

The overriding constraint on the EC2 box: **Foundry must be left alone.** It runs
on the host under node + pm2 behind a host-installed Caddy, and its update path
must not become harder.

## Constraints and context

- App entry point is `aose.web.app:app` (FastAPI + uvicorn).
- `PROJECT_ROOT` is derived from the package location, and all mutable state
  (`characters/`, `drafts/`, `settings.json`, `users/`, `whitelist.txt`) resolves
  relative to it. In a container that state would land inside the image layer.
- Auth-on requires `AOSE_AUTH=1`, `AOSE_SESSION_SECRET`, and the three
  `AOSE_FIREBASE_*` values. No GCP project exists yet.
- Host Caddy already owns :80 and :443 for Foundry.
- Server-side PDF (WeasyPrint) has never worked and is explicitly out of scope.

### GCIP needs no service-account key

`FirebaseVerifier.__init__` falls back to
`firebase_admin.initialize_app(options={"projectId": project_id})` when
Application Default Credentials are unavailable
(`aose/web/auth/verify.py:42`). `auth.verify_id_token` validates the JWT
signature against Google's public certificates and checks `aud`/`iss` against the
project ID; it does not call any authenticated API, because `check_revoked`
is left at its default of `False`.

Consequence: the container needs **no credential file and no mounted secret from
GCP** — only `AOSE_FIREBASE_PROJECT_ID`. This must be confirmed against a real
ID token during implementation; if it proves wrong, the fallback is mounting a
service-account JSON read-only and setting `GOOGLE_APPLICATION_CREDENTIALS`,
which changes only the compose file and the runbook.

## Application changes

Four changes, all of which default to today's behaviour when their environment
variable is absent. None alters the local-dev experience.

### 1. `AOSE_STATE_DIR`

A single environment variable that relocates every mutable path:

```
$AOSE_STATE_DIR/characters/
$AOSE_STATE_DIR/drafts/
$AOSE_STATE_DIR/settings.json
$AOSE_STATE_DIR/users/
$AOSE_STATE_DIR/whitelist.txt
```

Defaults to `PROJECT_ROOT`, so existing local runs and the whole test suite are
unaffected. `create_app()` keeps its explicit directory keyword arguments — the
env var only changes the *defaults* — so tests that inject `tmp_path` continue to
work untouched.

`AuthConfig.from_env()` is currently called with `PROJECT_ROOT`; it will be
called with the state dir instead, which is what moves `users/` and
`whitelist.txt`. The existing `AOSE_WHITELIST` and `AOSE_USERS_DIR` overrides
stay, and remain relative to the state dir.

The alternative — bind-mounting each of the five paths separately — was rejected:
it encodes container layout into the compose file and makes backup a five-path
operation.

### 2. `GET /healthz`

Public (no auth), returns `{"status": "ok"}` with 200. Backs the container
`HEALTHCHECK` and gives any reverse proxy something to probe. Must be added to
`_PUBLIC_PREFIXES` in `aose/web/auth/middleware.py`.

### 3. `GET /robots.txt`

Public, `text/plain`:

```
User-agent: *
Disallow: /
```

Also added to `_PUBLIC_PREFIXES`.

### 4. `X-Robots-Tag` on every response

A small dedicated `SecurityHeadersMiddleware` in `aose/web/app.py` sets:

```
X-Robots-Tag: noindex, nofollow, noarchive, nosnippet
```

Placed in the app rather than in the proxy so the no-index guarantee travels with
the application to any host. Kept separate from `WorkspaceAuthMiddleware` because
it has nothing to do with auth or workspace resolution.

Note that whitelist gating already means an anonymous crawler can only ever reach
`/login`; `robots.txt` plus the header make that explicit rather than incidental.

## Container image

`python:3.12-slim`, single stage — there is no compile step worth splitting out.

- Installs the project with the `web` extra only. **No `pdf` extra, no WeasyPrint,
  no GTK/Pango apt packages.** The `/character/{id}/pdf` route already degrades
  to a clear "unavailable" message via `aose/web/pdf.py`, so it stays dormant
  rather than erroring.
- Runs as a non-root `aose` user (uid 1000).
- `HEALTHCHECK` hits `/healthz` using `python -c` + `urllib` — the slim image has
  no `curl`, and adding one for this would be silly.
- Command:

  ```
  uvicorn aose.web.app:app --host 0.0.0.0 --port 8000 \
      --proxy-headers --forwarded-allow-ips=*
  ```

  `--proxy-headers` is required: without it the app sees `http` behind Caddy.
  `--forwarded-allow-ips=*` is safe because the port is published only to
  `127.0.0.1` on the host, so nothing but the proxy can reach it.

`data/`, `examples/`, templates and static assets are baked into the image —
they are read-only content that ships with the code.

### `.dockerignore`

Excludes `.venv/`, `.git/`, `import/` (large copyrighted source PDFs),
`characters/`, `drafts/`, `users/`, `settings.json`, `.pytest_cache/`,
`__pycache__/`, `*.egg-info/`, and `docs/`.

### Static caching

`NoCacheStaticFiles` sets `Cache-Control: no-cache` on all static assets. In a
hosted context this costs a revalidation round-trip per asset per page load,
answered with 304s. Left as-is: it is a documented deliberate choice, the payload
is small, and changing it is not part of this work.

## Compose

Default stack is one service:

```yaml
services:
  app:
    build: .
    ports: ["127.0.0.1:8000:8000"]
    volumes: ["./deploy/data:/data"]
    env_file: .env
    restart: unless-stopped
```

Plus a `caddy` service under `profiles: [proxy]`. On the EC2 instance the profile
is never activated, so the service never starts and cannot contend for :80/:443
with Foundry's Caddy. On a fresh host with no existing proxy,
`docker compose --profile proxy up -d` brings up full automatic TLS. This is how
"portable" and "don't disturb Foundry" are satisfied at once.

The bind mount (rather than a named volume) is deliberate: the state is small
JSON that the operator should be able to inspect, edit (`whitelist.txt`), and
`tar` without entering a container.

Container uid 1000 must own `deploy/data`; the runbook covers the one-time
`chown`.

## EC2 integration

Foundry's existing Caddyfile gains one site block and a `caddy reload`:

```
ose-creator.my-website.com {
    reverse_proxy 127.0.0.1:8000
}
```

Nothing else about the Foundry installation changes — same pm2 process, same
update path, same Caddy binary.

- **DNS:** an A record for `ose-creator` pointing at the instance's elastic IP.
- **Security group:** 80 and 443 must be open — both already are, for Foundry.
  No new ports.
- **GCIP authorized domains** must include `ose-creator.my-website.com`, or the
  Google sign-in popup is rejected by Firebase.

## Backups

`deploy/backup.sh`, run nightly from cron:

1. `tar` the state dir to `/srv/aose/backups/aose-YYYYmmdd-HHMMSS.tar.gz`.
2. Prune tarballs older than 14 days.
3. If `AOSE_BACKUP_S3` is set in `.env`, `aws s3 cp` the new tarball to that
   bucket.

Local rotation works from the first run with no AWS setup; enabling off-instance
backup later is one env var plus an instance IAM role. The script exits non-zero
on tar failure so cron mails the failure. `users/` is the only irreplaceable
data and it is kilobytes of JSON.

## Documentation

`docs/DEPLOYMENT.md`, ordered as an operator actually performs it:

1. **GCP / GCIP first-time setup** — create project, enable Identity Platform,
   enable the Google provider, add the authorized domain, copy the web API key,
   auth domain, and project ID. Written as explicit console steps, since none of
   this exists yet.
2. **Generate the session secret** — `python -c "import secrets; ..."`.
3. **`.env`** from `.env.example`; `chmod 600`; gitignored.
4. **Ubuntu prep** — Docker Engine + compose plugin install, `deploy/data`
   ownership.
5. **DNS** — the A record.
6. **Caddy** — the site block, and `caddy reload`.
7. **Whitelist** — adding invitee emails to `deploy/data/whitelist.txt`
   (read fresh per request; no restart needed).
8. **Updating** — `git pull && docker compose up -d --build`.
9. **Backups** — the cron line, and enabling S3.
10. **Known gaps** — server-side PDF is disabled by design.

Also: a one-line row at the top of `docs/CHANGELOG.md`, and a new
"Deployment" section in `docs/ARCHITECTURE.md` (this is a genuinely new
subsystem, so a section rather than an in-place edit).

`.gitignore` gains `.env` and `/deploy/data/`.

## Testing

- `/healthz` returns 200 without a session when auth is on.
- `/robots.txt` returns 200, `Disallow: /`, without a session when auth is on.
- `X-Robots-Tag` is present on an authenticated page response and on `/login`.
- `AOSE_STATE_DIR` relocates all five paths; unset leaves defaults at
  `PROJECT_ROOT`.
- Explicit `create_app()` directory arguments still win over the env var.
- The existing suite passes unchanged.
- Manual, on first deploy: a real Google sign-in through the deployed domain,
  confirming the no-service-account-key conclusion above.

## Out of scope

- Server-side PDF generation (deferred; to be developed properly later).
- CI/CD, image registries — deployment is `git pull` + local build by choice.
- Moving Foundry behind Docker.
- Any change to the auth model itself; this deploys what exists.
