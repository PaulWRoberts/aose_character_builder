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
- DNS control for `my-website.com`, to add an `ose-creator` subdomain.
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
5. Add the authorised domain: Identity Platform → **Settings** →
   **Security** → **Authorised domains** → add `ose-creator.my-website.com`.
   Without this, the Google sign-in popup is rejected by Firebase and login
   fails silently — no error the user can act on.
6. **No service-account key is required.** Token verification
   (`aose/web/auth/verify.py`) checks the JWT signature against Google's
   public certificates and validates it against the project ID; it never
   calls an authenticated API. This must be confirmed with a real sign-in in
   step 10 below — if it turns out to be wrong, the fix is mounting a
   service-account JSON read-only and setting
   `GOOGLE_APPLICATION_CREDENTIALS` in `docker-compose.yml`, not a redesign.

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

Create an `A` record for `ose-creator` pointing at the instance's elastic IP.
Verify it has propagated before continuing — Caddy's certificate request
will fail otherwise:

```bash
dig +short ose-creator.my-website.com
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
ose-creator.my-website.com {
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

## 10. Verify end to end

This is where the two things that couldn't be checked from a development
machine get confirmed for real:

1. Visit `https://ose-creator.my-website.com`. Expect a redirect to
   `/login`.
2. Sign in with a whitelisted Google account. **This is the real test of the
   no-service-account-key assumption from step 3** — if it fails with a
   verification error rather than a whitelist rejection, see
   Troubleshooting below.
3. Confirm the character list loads with the seeded example characters —
   this confirms the per-user workspace was created under
   `deploy/data/users/<uid>/`.
4. Confirm no-index headers are present:

   ```bash
   curl -sI https://ose-creator.my-website.com/ | grep -i x-robots-tag
   curl -s https://ose-creator.my-website.com/robots.txt
   ```

   Expect `x-robots-tag: noindex, nofollow, noarchive, nosnippet` and a
   `Disallow: /` body.

## 11. Updating

No registry, no CI — the box builds from its own checkout:

```bash
cd /srv/aose/aose-builder
git pull
docker compose up -d --build
```

## 12. Backups

`deploy/backup.sh` tars `deploy/data/` nightly, keeps 14 days locally, and
optionally copies to S3. Install the cron job:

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

**Restoring** (stop the stack first):

```bash
docker compose down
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
  expected.
- **Sign-in popup closes with no visible error** — the domain is missing
  from GCIP's authorised domains list (step 3.5).
- **Token verification error on sign-in** — the no-service-account-key
  assumption from step 3.6 was wrong for this project configuration. Mount a
  service-account JSON read-only in `docker-compose.yml` and set
  `GOOGLE_APPLICATION_CREDENTIALS=/run/secrets/firebase-key.json` (or
  similar), then redeploy.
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
