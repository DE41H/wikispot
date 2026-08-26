#!/usr/bin/env bash
# Deploy (or redeploy) the production stack.
#
# Run from anywhere:
#   ./docker/deploy.sh
#
# What this does that a bare `docker compose up` doesn't:
#   - always exports DOCKER_UID/DOCKER_GID for this invocation, so the
#     container user matches whoever runs this script even under cron/systemd
#     (a plain `export` in an interactive shell doesn't reach those)
#   - creates db.sqlite3 on the host first if it's missing, owned by that
#     same uid:gid - otherwise Docker auto-creates the bind-mount target as
#     root on first `up`, and every connection then fails with
#     "attempt to write a readonly database" because the container user
#     can't write to a root-owned file
#   - fixes ownership/perms on an existing db.sqlite3 that's drifted (e.g.
#     someone ran migrate as root outside the container at some point)
#   - fails fast with a clear message if docker/.env is missing, instead of
#     letting compose start with empty secrets
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "$script_dir/.." && pwd)"
compose_file="$script_dir/docker-compose.prod.yaml"
env_file="$script_dir/.env"
db_file="$repo_root/db.sqlite3"

if [[ ! -f "$env_file" ]]; then
    echo "error: $env_file not found." >&2
    echo "  cp docker/.env.example docker/.env   # then fill it in" >&2
    exit 1
fi

export DOCKER_UID="${DOCKER_UID:-$(id -u)}"
export DOCKER_GID="${DOCKER_GID:-$(id -g)}"

if [[ ! -e "$db_file" ]]; then
    echo "==> $db_file not found, creating it (uid:gid $DOCKER_UID:$DOCKER_GID)"
    install -m 664 -o "$DOCKER_UID" -g "$DOCKER_GID" /dev/null "$db_file"
else
    owner="$(stat -c '%u:%g' "$db_file")"
    if [[ "$owner" != "$DOCKER_UID:$DOCKER_GID" ]]; then
        echo "==> $db_file is owned by $owner, not $DOCKER_UID:$DOCKER_GID - fixing"
        chown "$DOCKER_UID:$DOCKER_GID" "$db_file"
    fi
    if [[ ! -w "$db_file" ]]; then
        echo "==> $db_file is not writable by $DOCKER_UID:$DOCKER_GID - fixing"
        chmod u+w "$db_file"
    fi
fi

echo "==> docker compose up (DOCKER_UID=$DOCKER_UID DOCKER_GID=$DOCKER_GID)"
docker compose -f "$compose_file" up -d --build "$@"
