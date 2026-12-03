#!/usr/bin/env bash
# Deploy the latest pushed code on the host (run on the EC2 box).
#
#     /srv/aose/aose-builder/deploy/deploy.sh            # deploy origin/main
#     /srv/aose/aose-builder/deploy/deploy.sh my-branch  # deploy another branch
#
# Steps: preflight checks → fast-forward the checkout → snapshot state with
# backup.sh → rebuild and restart the app → wait for the container healthcheck.
# If the new container never turns healthy, the previous image and commit are
# restored and the script exits non-zero.
#
# Env overrides:
#     AOSE_DEPLOY_SKIP_BACKUP=1     skip the pre-deploy backup
#     AOSE_DEPLOY_HEALTH_TIMEOUT=120 seconds to wait for "healthy"

set -euo pipefail

# The whole body is one brace group so bash parses it before running: the
# git update below may rewrite this very file mid-run.
{
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/.." && pwd)"
branch="${1:-main}"
health_timeout="${AOSE_DEPLOY_HEALTH_TIMEOUT:-120}"
image="aose-builder:local"
previous_image="aose-builder:previous"

log() { printf '\033[1m[deploy]\033[0m %s\n' "$*"; }
die() { printf '\033[31m[deploy] %s\033[0m\n' "$*" >&2; exit 1; }

cd "$repo"

# ── Preflight ──────────────────────────────────────────────────────────
command -v docker >/dev/null || die "docker is not installed"
# Users outside the docker group (e.g. ubuntu before `usermod -aG docker`)
# reach the daemon through passwordless sudo instead.
if ! docker info >/dev/null 2>&1; then
	sudo -n docker info >/dev/null 2>&1 || die "cannot reach the docker daemon (join the docker group or allow passwordless sudo)"
	log "using sudo for docker"
	docker() { sudo -n docker "$@"; }
fi
docker compose version >/dev/null 2>&1 || die "docker compose plugin is missing"
[[ -f .env ]] || die ".env not found in $repo (copy .env.example and fill it in)"
grep -q '^AOSE_SESSION_SECRET=..' .env || die "AOSE_SESSION_SECRET is empty in .env"
mkdir -p deploy/data
owner="$(stat -c %u deploy/data)"
[[ "$owner" == "1000" ]] || die "deploy/data is owned by uid $owner, not 1000 (sudo chown -R 1000:1000 deploy/data)"
if ! git diff --quiet || ! git diff --cached --quiet; then
	die "checkout has local changes; commit, stash or discard them first"
fi

# ── Update code ────────────────────────────────────────────────────────
old_rev="$(git rev-parse HEAD)"
log "fetching origin/$branch"
git fetch --quiet origin "$branch"
if [[ "$(git rev-parse --abbrev-ref HEAD)" != "$branch" ]]; then
	git checkout --quiet "$branch"
fi
git merge --ff-only --quiet "origin/$branch" || die "cannot fast-forward to origin/$branch"
new_rev="$(git rev-parse HEAD)"

if [[ "$old_rev" == "$new_rev" ]]; then
	log "already at $(git log -1 --format='%h %s'); rebuilding anyway"
else
	log "updating $(git rev-parse --short "$old_rev") → $(git rev-parse --short "$new_rev"):"
	git log --format='    %h %s' "$old_rev..$new_rev"
fi

# ── Backup ─────────────────────────────────────────────────────────────
if [[ "${AOSE_DEPLOY_SKIP_BACKUP:-0}" != "1" ]]; then
	log "snapshotting state"
	"$here/backup.sh"
else
	log "skipping backup (AOSE_DEPLOY_SKIP_BACKUP=1)"
fi

# ── Build and restart ──────────────────────────────────────────────────
have_previous=0
if docker image inspect "$image" >/dev/null 2>&1; then
	docker tag "$image" "$previous_image"
	have_previous=1
fi

log "building and starting the app"
docker compose up -d --build app

wait_healthy() {
	local cid status deadline=$((SECONDS + health_timeout))
	cid="$(docker compose ps -q app)"
	[[ -n "$cid" ]] || return 1
	while (( SECONDS < deadline )); do
		status="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$cid" 2>/dev/null || echo missing)"
		case "$status" in
			healthy) return 0 ;;
			unhealthy|exited|dead|missing) return 1 ;;
		esac
		sleep 3
	done
	return 1
}

log "waiting up to ${health_timeout}s for the healthcheck"
if wait_healthy; then
	log "healthy: $(curl -fsS http://127.0.0.1:8000/healthz || echo '(healthz unreachable from host)')"
	docker image prune -f >/dev/null
	docker builder prune -f >/dev/null   # small instance disks fill up fast
	log "deployed $(git log -1 --format='%h %s')"
	exit 0
fi

# ── Roll back ──────────────────────────────────────────────────────────
printf '\033[31m[deploy] new container did not become healthy; last log lines:\033[0m\n' >&2
docker compose logs --tail 40 app >&2 || true

if (( have_previous )); then
	log "rolling back to $(git rev-parse --short "$old_rev")"
	git reset --quiet --hard "$old_rev"
	docker tag "$previous_image" "$image"
	docker compose up -d --no-build --force-recreate app
	if wait_healthy; then
		die "rolled back; the previous version is running again"
	fi
	die "rollback also failed to become healthy; investigate with: docker compose logs app"
fi
die "no previous image to roll back to; investigate with: docker compose logs app"
exit
}
