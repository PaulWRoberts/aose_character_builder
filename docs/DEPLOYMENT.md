# Deployment

How to run the AOSE Character Builder as a hosted, multi-tenant Docker
container on an AWS EC2 Ubuntu instance, alongside an existing Foundry VTT
install, unindexed and invite-only. Follow the sections in order — the app
will not work correctly until GCIP is set up (step 3), and it should not go
live behind a public DNS name until it does.

See also: [`docs/ARCHITECTURE.md`](ARCHITECTURE.md#deployment) for how the
pieces fit together, and
[`docs/superpowers/specs/2026-08-03-containerised-deployment-design.md`](superpowers/specs/2026-08-03-containerised-deployment-design.md)
for the full design rationale.

## 1. What this deploys

A single Docker container running the app with `AOSE_AUTH=1` (Google sign-in
via GCIP, per-user workspaces), bound to `127.0.0.1:8000` on the host. The
existing host Caddy — the one already fronting Foundry VTT — gets one
additional site block and reverse-proxies the new hostname to that port.
Nothing about the Foundry install changes. All mutable state (characters,
drafts, settings, per-user workspaces, the invite whitelist) lives on one
bind-mounted directory, `deploy/data/`.

## 2. Prerequisites

- An EC2 Ubuntu instance already running Foundry VTT under pm2, behind a
  host-installed Caddy.
- Ports 80 and 443 already open in the instance's security group (Foundry
  already needs these — no new ports are required).
- DNS control for `dungeoncrawl.quest`, to add an `ose-builder` subdomain.
- A Google account to create a Google Cloud project.

## 3. Google Cloud Identity Platform setup

Nothing exists yet for this app, so start from scratch:

1. Create a Google Cloud project at
   <https://console.cloud.google.com/projectcreate>. Note the **project ID**
   (not the display name) — it's a lowercase, hyphenated string you can also
   set explicitly on this screen.
2. Enable Identity Platform: <https://console.cloud.google.com/customer-identity>.
   Click **Enable Identity Platform**.
3. Add the Google sign-in provider: Identity Platform → **Providers** →
   **Add a provider** → **Google** → toggle Enable → **Save**.
4. Get the web app config: Identity Platform → **Providers** →
   **Application setup details**. Copy the `apiKey` and `authDomain` values
   shown there.
5. Configure the OAuth consent screen: **APIs & Services** → **OAuth consent
   screen**. User type **External**; fill in app name, support email and
   developer email. The default `email`/`profile` scopes are non-sensitive, so
   no Google verification review is needed. Leave it in **Testing** and only
   accounts listed under "Test users" can sign in at all — a second gate to
   maintain alongside `whitelist.txt`. **Publish** it and `whitelist.txt`
   becomes the single invite gate, which is the intended design.
6. Add the authorised domains: Identity Platform → **Settings** →
   **Security** → **Authorised domains** → add `ose-builder.dungeoncrawl.quest`,
   and `localhost` if you plan to test locally first. A GCIP-created project
   starts with only `<project-id>.firebaseapp.com` and `<project-id>.web.app`
   — unlike a Firebase-console project, `localhost` is **not** there by
   default. The web SDK checks the page's domain against this list before
   opening the popup, so a missing entry fails as
   `auth/unauthorized-domain`, which `login.html` renders as the generic
   "Sign-in was cancelled or failed" — no error the user can act on.
7. **No service-account key is required**, and this is a property of how
   `aose/web/auth/verify.py` is written rather than a lucky default. It
   verifies the JWT against Google's public certificates using `google-auth`
   and binds it to the project via the `aud`/`iss` claims; it never calls an
   authenticated API. It deliberately does **not** use `firebase-admin`,
   which resolves Application Default Credentials before it inspects a token
   and therefore fails every sign-in on a keyless box. Confirmed end to end
   against a real GCIP project on 2026-08-03.

Map the values you collected to the `.env` variables you'll set in step 5:

| Console value | `.env` variable |
|---|---|
| Project ID | `AOSE_FIREBASE_PROJECT_ID` |
| `apiKey` | `AOSE_FIREBASE_API_KEY` |
| `authDomain` | `AOSE_FIREBASE_AUTH_DOMAIN` |

## 4. Install Docker on Ubuntu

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

The group change requires a new login shell (log out and back in, or
`newgrp docker`) before `docker` works without `sudo`.

**Small instances (e.g. `t3.micro`, 1 GB RAM):** the image build can run out
of memory. Add swap first:

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

## 5. Clone and configure

```bash
sudo mkdir -p /srv/aose && sudo chown "$USER" /srv/aose
cd /srv/aose
git clone <repo-url> aose-builder
cd aose-builder
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(32))"   # paste into AOSE_SESSION_SECRET
chmod 600 .env
mkdir -p deploy/data
sudo chown -R 1000:1000 deploy/data
```

Edit `.env` and fill in `AOSE_SESSION_SECRET` (from the command above) and
the three `AOSE_FIREBASE_*` values from step 3. Leave `AOSE_AUTH=1` and
`AOSE_STATE_DIR=/data` as they are in the template.

The final `chown` matters: the container runs as a non-root user (uid 1000),
and the bind-mounted `deploy/data` directory inherits host ownership, so the
app needs write access to it from the start.

## 6. DNS

Create an `A` record for `ose-builder` pointing at the instance's elastic IP.
Verify it has propagated before continuing — Caddy's certificate request
will fail otherwise:

```bash
dig +short ose-builder.dungeoncrawl.quest
```

## 7. Start the app

```bash
docker compose up -d --build
docker compose ps          # expect STATUS "running (healthy)" within ~30s
curl -s localhost:8000/healthz
```

Expected: `{"status":"ok"}`.

This starts only the `app` service — the bundled `caddy` service is gated
behind the `proxy` compose profile and is never activated here, so it cannot
contend with the host Caddy that already serves Foundry.

## 8. Add the Caddy site block

Foundry's Caddyfile already exists on the host and must not be replaced.
Append the contents of `deploy/caddy-site.example` to it:

```
ose-builder.dungeoncrawl.quest {
	reverse_proxy 127.0.0.1:8000
}
```

Then validate and reload:

```bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

Nothing about the existing Foundry site block changes — same pm2 process,
same update path, same Caddy binary. Caddy obtains and renews the TLS
certificate for the new hostname automatically once this reload succeeds and
DNS is pointing at the instance.

## 9. Invite users

Add one email address per line to `deploy/data/whitelist.txt`:

```bash
echo "someone@gmail.com" >> deploy/data/whitelist.txt
```

The file is read fresh on every request — no restart needed. A
Google-authenticated user whose email isn't listed gets a 403. Blank lines
and lines starting with `#` are ignored.

A lone `*` on a line admits **any** Google account that signs in — the invite
gate off. That is a local-development convenience only. With the consent
screen published, it means open registration for anyone who finds the
hostname, so the whitelist must contain real addresses before this is
reachable at `ose-builder.dungeoncrawl.quest`.

## 10. Verify end to end

This is where the two things that couldn't be checked from a development
machine get confirmed for real:

1. Visit `https://ose-builder.dungeoncrawl.quest`. Expect a redirect to
   `/login`.
2. Sign in with a whitelisted Google account. If it fails, the uvicorn log
   inside the container is where the reason is legible — every rejection
   writes a `sign-in rejected:` line naming the cause (bad token, unverified
   email, or not on the invite list). The browser deliberately only ever says
   "sign-in failed".

   ```bash
   docker compose logs -f app | grep "sign-in rejected"
   ```
3. Confirm the character list loads with seeded examples. Hosted characters
   live in `deploy/data/aose.sqlite3`; per-user drafts/settings remain under
   `deploy/data/users/<uid>/`.
4. Confirm no-index headers are present:

   ```bash
   curl -sI https://ose-builder.dungeoncrawl.quest/ | grep -i x-robots-tag
   curl -s https://ose-builder.dungeoncrawl.quest/robots.txt
   ```

   Expect `x-robots-tag: noindex, nofollow, noarchive, nosnippet` and a
   `Disallow: /` body.

## 11. Updating

Campaign management uses a fresh hosted SQLite store. Existing hosted character
JSON and `shares.json` are left untouched but are not imported or read as a
fallback. New logins seed examples once per user
in the database. Local auth-off JSON characters are unaffected. Export/import
remains the portable character format, without campaign membership or share
state. Campaigns are available only with `AOSE_AUTH=1`.

**Stable character ids (one-time).** Before deploying the version that addresses
characters by a stable id, run `deploy/backup.sh` by hand on the box and check
the archive exists — do not rely on the deploy script's backup alone. The first
start migrates `aose.sqlite3` in place: the per-owner slug column goes, and the
`public_shares` table becomes a `shared` flag on each character. Later starts
skip the migration. Old public share links (`/share/<token>`) no longer work; a
shared character is read at its own `/character/<id>` address, so owners
re-send that. Rolling back across this release (`deploy.sh` restores the previous
image/commit but not `deploy/data`) also requires restoring the pre-deploy DB
backup, because the old code cannot read the migrated `characters` table.

No registry, no CI — the box builds from its own checkout. `deploy/deploy.sh`
does the whole update: checks `.env` and `deploy/data` ownership, refuses a
dirty checkout, fast-forwards to `origin/main` (or a branch given as the first
argument), takes a backup with `backup.sh`, rebuilds and restarts the app, and
waits for the container healthcheck. If the new container doesn't turn healthy
within 120 s, it restores the previous image and commit and exits non-zero.

On the box:

```bash
/srv/aose/aose-builder/deploy/deploy.sh
```

From a Windows dev machine (checks the branch is committed and pushed, then
runs the same script over SSH):

```powershell
.\deploy\deploy.ps1 -SshHost ubuntu@ose-builder.dungeoncrawl.quest -KeyFile D:\key.ppk
```

Set `AOSE_DEPLOY_HOST` (a `user@host` or an `~/.ssh/config` alias) and
`AOSE_DEPLOY_KEY` to drop the flags. A `.ppk` key is used through PuTTY's
`plink`; any other key (or none) goes through OpenSSH. If the `ubuntu` user
isn't in the `docker` group, `deploy.sh` uses passwordless `sudo docker`. `-SkipBackup` (or `AOSE_DEPLOY_SKIP_BACKUP=1` on the box) skips the
pre-deploy backup; `AOSE_DEPLOY_HEALTH_TIMEOUT` changes the wait. Backups land
in the same `/srv/aose/backups` rotation as the nightly cron job.

The manual equivalent, if ever needed:

```bash
cd /srv/aose/aose-builder
git pull
docker compose up -d --build
```

## 12. Backups

`deploy/backup.sh` archives `deploy/data/` nightly, keeps 14 days locally, and
optionally copies to S3. `backup_state.py` first uses SQLite's online backup
facility and checks the resulting snapshot. The tarball includes that complete
`data/aose.sqlite3` snapshot and other state files; live database/WAL/SHM/journal
files are excluded. The helper needs host Python 3.10+ with sqlite3 (no external
packages); set `AOSE_BACKUP_PYTHON` to its executable if it is not `python3`.
Install the cron job:

```bash
crontab -e
```

```
0 3 * * * /srv/aose/aose-builder/deploy/backup.sh >> /var/log/aose-backup.log 2>&1
```

To also copy off-instance, set `AOSE_BACKUP_S3=s3://your-bucket/aose` in
`.env` and attach an IAM role to the instance granting `s3:PutObject` on
that bucket. The AWS CLI must be installed (`sudo apt-get install -y
awscli`).

**Restoring** (stop the stack first, preserve the previous state separately,
and extract into a clean directory so stale database sidecars cannot survive):

```bash
docker compose down
mv deploy/data deploy/data-before-restore
tar -xzf /srv/aose/backups/aose-<timestamp>.tar.gz -C deploy/
docker compose up -d
```

## 13. Troubleshooting

- **Redirect loop on login** — `AOSE_SESSION_SECRET` is empty, or the app
  isn't seeing `X-Forwarded-Proto`. Confirm the Caddy block uses
  `reverse_proxy` (which sets forwarding headers automatically) and that the
  container command still has `--proxy-headers` (it's baked into the
  `Dockerfile` `CMD`, so this only breaks if that was overridden).
- **"not invited" 403 after sign-in** — the email isn't in
  `deploy/data/whitelist.txt`, or a different Google account was used than
  expected. The log line distinguishes this from an unverified email address,
  which returns the same 403 for a completely different reason.
- **Sign-in popup closes with no visible error** — the domain is missing
  from GCIP's authorised domains list (step 3.6), or the consent screen is
  still in Testing mode and this account isn't a listed test user.
- **`DefaultCredentialsError` in the log** — something has reintroduced
  `firebase-admin` into the verification path. It cannot work without a
  service-account key; see step 3.7 and `aose/web/auth/verify.py`.
- **Permission errors writing characters/drafts** — `deploy/data` isn't
  owned by uid 1000 on the host; re-run the `chown` from step 5.
- **Certificate not issued** — DNS isn't pointing at the instance yet, or
  port 80 is blocked in the security group.

## 14. Known gaps

Server-side PDF export (`/character/{id}/pdf`) is deliberately not available
in this image — WeasyPrint is not installed, since the feature has never
worked even in local dev. The route returns a clear "unavailable" message
rather than erroring. It's deferred to be developed properly later, not
forgotten.
