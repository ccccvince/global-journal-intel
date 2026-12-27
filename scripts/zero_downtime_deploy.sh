#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

# Host-level lock when invoked manually outside GitHub Actions SSH wrapper
if [ -z "${GJI_LOCK_HELD:-}" ] && command -v flock >/dev/null 2>&1; then
  export GJI_LOCK_HELD=1
  exec flock -w 600 /tmp/gji_deploy.lock bash "$0" "$@"
fi

# Deployment control state must never live under the application-writable data
# directory. Migrate the legacy location once, then keep it outside ./data.
ROUTER_STATE_DIR="${ROUTER_STATE_DIR:-deploy-state/router}"
mkdir -p data/pdfs "$ROUTER_STATE_DIR"
if [ -d data/router ] && [ ! -f "$ROUTER_STATE_DIR/slot_tags.env" ]; then
  cp -a data/router/. "$ROUTER_STATE_DIR/"
fi

UPSTREAM_FILE="$ROUTER_STATE_DIR/active_upstream.inc"
SLOT_TAGS_FILE="$ROUTER_STATE_DIR/slot_tags.env"
EXTERNAL_HEALTH_URL="${EXTERNAL_HEALTH_URL:-https://qikanpublishing.bond/api/health}"

if [ ! -f "$UPSTREAM_FILE" ]; then
  printf 'set $active_backend "publisher-blue";\n' > "$UPSTREAM_FILE"
fi

BLUE_IMAGE=""
GREEN_IMAGE=""
PREV_IMAGE=""
BLUE_IMAGE_TAG=""
GREEN_IMAGE_TAG=""
PREV_IMAGE_TAG=""
if [ -f "$SLOT_TAGS_FILE" ]; then
  # shellcheck disable=SC1090
  source "$SLOT_TAGS_FILE"
fi
# Backward-compatible upgrade from legacy tag-only slot_tags.env
BLUE_IMAGE="${BLUE_IMAGE:-global-journal-intel:${BLUE_IMAGE_TAG:-latest}}"
GREEN_IMAGE="${GREEN_IMAGE:-global-journal-intel:${GREEN_IMAGE_TAG:-latest}}"
PREV_IMAGE="${PREV_IMAGE:-${PREV_IMAGE_TAG:+global-journal-intel:${PREV_IMAGE_TAG}}}"

NEW_HEAD=$(git rev-parse HEAD)
if [ -n "${DEPLOY_SHA:-}" ]; then
  if [[ ! "$DEPLOY_SHA" =~ ^[0-9a-fA-F]{40}$ ]] || [ "$(git rev-parse HEAD)" != "$DEPLOY_SHA" ]; then
    echo "❌ DEPLOY_SHA must be the exact 40-character commit checked out on the host."
    exit 1
  fi
fi
NEW_SHA="${NEW_SHA:-$NEW_HEAD}"
if [[ ! "$NEW_SHA" =~ ^[0-9a-fA-F]{7,40}$ ]]; then
  echo "❌ Invalid NEW_SHA: ${NEW_SHA}"
  exit 1
fi
OLD_HEAD="${OLD_HEAD:-$NEW_HEAD}"

CHANGED_FILES=$(git diff --name-only "$OLD_HEAD" "$NEW_HEAD" 2>/dev/null || true)
echo "=== Deploying ${OLD_HEAD:0:7} -> ${NEW_SHA} ==="
echo "${CHANGED_FILES:-"(manual / same commit)"}"

# Skip deploy only for a non-prebuilt docs-only change.
if [ -z "${PREBUILT_IMAGE:-}" ] && [ -n "$CHANGED_FILES" ] && [ "${FORCE_DEPLOY:-0}" != "1" ]; then
  NEEDS_APP_DEPLOY=0
  while IFS= read -r f; do
    [ -z "$f" ] && continue
    case "$f" in
      README*|*.md|.github/*) ;;
      *) NEEDS_APP_DEPLOY=1 ;;
    esac
  done <<< "$CHANGED_FILES"
  if [ "$NEEDS_APP_DEPLOY" -eq 0 ]; then
    echo "✅ 仅文档/工作流变更，无需构建或切换流量。"
    exit 0
  fi
fi

# Acquire an immutable image: prefer the CI-built image to avoid build CPU on
# the small production VM. The image tag contains the full commit SHA.
if [ -n "${PREBUILT_IMAGE:-}" ]; then
  NEW_IMAGE="$PREBUILT_IMAGE"
  echo "=== Pulling cloud-built immutable image: ${NEW_IMAGE} ==="
  if [ -n "${GHCR_TOKEN:-}" ] && [ -n "${GHCR_USER:-}" ]; then
    printf '%s\n' "$GHCR_TOKEN" | sudo docker login ghcr.io -u "$GHCR_USER" --password-stdin >/dev/null
    trap 'sudo docker logout ghcr.io >/dev/null 2>&1 || true' EXIT
  fi
  sudo docker pull "$NEW_IMAGE"
  sudo docker logout ghcr.io >/dev/null 2>&1 || true
else
  NEW_IMAGE="global-journal-intel:${NEW_SHA}"
  echo "=== Building local immutable image: ${NEW_IMAGE} ==="
  sudo env DOCKER_BUILDKIT=1 docker build --build-arg "GIT_SHA=${NEW_SHA}" -t "$NEW_IMAGE" .
fi

image_git_sha() {
  local image="$1" sha=""
  sha=$(sudo docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image" 2>/dev/null || true)
  if [ -z "$sha" ]; then
    sha=$(sudo docker image inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$image" 2>/dev/null | sed -n 's/^GPI_GIT_SHA=//p' | head -n 1 || true)
  fi
  printf '%s' "$sha"
}

CANDIDATE_SHA=$(image_git_sha "$NEW_IMAGE")
if [ -z "$CANDIDATE_SHA" ]; then
  echo "❌ Cannot determine candidate image revision."
  exit 1
fi
# Verify before candidate code runs with production data mounted for backup.
if [ "$CANDIDATE_SHA" != "$NEW_SHA" ]; then
  echo "❌ Candidate image revision ${CANDIDATE_SHA} does not match requested ${NEW_SHA}."
  exit 1
fi

write_upstream() {
  local tmp="${UPSTREAM_FILE}.tmp"
  printf 'set $active_backend "%s";\n' "$1" > "$tmp"
  chmod 644 "$tmp"
  mv "$tmp" "$UPSTREAM_FILE"
  # A router created before the state migration still bind-mounts data/router.
  # Keep that legacy view in sync until the router is next recreated; otherwise
  # the first safe deployment would fail convergence despite a healthy switch.
  if [ "$ROUTER_STATE_DIR" != "data/router" ] && [ -d data/router ] && [ -f data/router/active_upstream.inc ]; then
    cp "$UPSTREAM_FILE" "${UPSTREAM_FILE}.tmp"
    mv "${UPSTREAM_FILE}.tmp" data/router/active_upstream.inc
  fi
}

persist_slot_tags() {
  local tmp="${SLOT_TAGS_FILE}.tmp"
  cat > "$tmp" <<EOF
BLUE_IMAGE=$1
GREEN_IMAGE=$2
PREV_IMAGE=$3
EOF
  chmod 600 "$tmp"
  mv "$tmp" "$SLOT_TAGS_FILE"
  if [ "$ROUTER_STATE_DIR" != "data/router" ] && [ -d data/router ]; then
    cp "$SLOT_TAGS_FILE" "${SLOT_TAGS_FILE}.tmp"
    mv "${SLOT_TAGS_FILE}.tmp" data/router/slot_tags.env
  fi
}

wait_for_router() {
  local expected_slot="$1" expected_sha="$2" attempts="${3:-15}" body="" i
  for i in $(seq 1 "$attempts"); do
    body=$(curl -fsS --max-time 8 -H "Connection: close" "http://127.0.0.1:8000/api/health" 2>/dev/null || true)
    if printf '%s' "$body" | grep -q "\"slot\":\"${expected_slot}\"" && printf '%s' "$body" | grep -q "\"git_sha\":\"${expected_sha}\"" && printf '%s' "$body" | grep -q '"status":"ok"'; then
      return 0
    fi
    sleep 2
  done
  echo "  Last router response: ${body:-"(empty)"}"
  return 1
}

# The application now runs as UID/GID 10001. Make the bind-mounted data tree
# writable before either backup or candidate startup.
sudo chown -R 10001:10001 data

# Take a verified online backup before a candidate image can migrate the shared
# database. The backup container has no network access.
echo "=== Pre-switch database backup ==="
BACKUP_OUTPUT=$(sudo docker run --rm --network none --user 10001:10001 \
  -v "$PWD/data:/app/data" --entrypoint python "$NEW_IMAGE" -c \
  'import json; from app.database import create_sqlite_backup; from app.services.frontier.db import create_frontier_backup; print(json.dumps({"intel": create_sqlite_backup(keep_count=14), "frontier": create_frontier_backup(keep_count=14)}))')
if ! printf '%s' "$BACKUP_OUTPUT" | grep -q '"filename": "[^"]*\.db\.gz"'; then
  echo "❌ Pre-switch backup could not be verified: ${BACKUP_OUTPUT}"
  exit 1
fi
echo "  ✓ Backup verified: ${BACKUP_OUTPUT}"

# First-time bootstrap if router isn't running yet.
if ! sudo docker ps --format '{{.Names}}' | grep -qx "global_journal_router"; then
  echo "=== Bootstrapping Blue-Green Router Architecture ==="
  BLUE_IMAGE="$NEW_IMAGE"
  persist_slot_tags "$BLUE_IMAGE" "$GREEN_IMAGE" "$PREV_IMAGE"
  write_upstream "publisher-blue"
  sudo docker stop global_publisher_intel 2>/dev/null || true
  sudo docker rm global_publisher_intel 2>/dev/null || true
  sudo env BLUE_IMAGE="$BLUE_IMAGE" GREEN_IMAGE="$GREEN_IMAGE" \
    docker compose -f docker-compose.bluegreen.yml up -d publisher-blue router cloudflared
  for _ in $(seq 1 45); do
    if sudo docker exec global_journal_router wget -qO- http://publisher-blue:8000/api/health 2>/dev/null | grep -q "\"git_sha\":\"${NEW_SHA}\""; then
      echo "✅ Blue-Green Architecture is LIVE on publisher-blue (${NEW_IMAGE})!"
      exit 0
    fi
    sleep 2
  done
  echo "❌ publisher-blue failed initial health check"
  sudo docker logs --tail 40 global_publisher_blue || true
  exit 1
fi

# Determine active vs standby slot.
if grep -q "publisher-blue" "$UPSTREAM_FILE"; then
  ACTIVE="publisher-blue"
  ACTIVE_CONTAINER="global_publisher_blue"
  ACTIVE_IMAGE="$BLUE_IMAGE"
  NEXT="publisher-green"
  NEXT_CONTAINER="global_publisher_green"
  NEXT_PROFILE="--profile green"
  NEXT_BLUE_IMAGE="$BLUE_IMAGE"
  NEXT_GREEN_IMAGE="$NEW_IMAGE"
else
  ACTIVE="publisher-green"
  ACTIVE_CONTAINER="global_publisher_green"
  ACTIVE_IMAGE="$GREEN_IMAGE"
  NEXT="publisher-blue"
  NEXT_CONTAINER="global_publisher_blue"
  NEXT_PROFILE=""
  NEXT_BLUE_IMAGE="$NEW_IMAGE"
  NEXT_GREEN_IMAGE="$GREEN_IMAGE"
fi
ACTIVE_SHA=$(sudo docker exec "$ACTIVE_CONTAINER" printenv GPI_GIT_SHA 2>/dev/null || image_git_sha "$ACTIVE_IMAGE")
if [ -z "$ACTIVE_SHA" ]; then
  echo "❌ Cannot determine the active image SHA; refusing an unsafe rollback path."
  exit 1
fi

echo "=== Immutable Blue-Green Switch: ${ACTIVE} (${ACTIVE_IMAGE} @ ${ACTIVE_SHA}) -> ${NEXT} (${NEW_IMAGE} @ ${NEW_SHA}) ==="
sudo env BLUE_IMAGE="$NEXT_BLUE_IMAGE" GREEN_IMAGE="$NEXT_GREEN_IMAGE" \
  docker compose -f docker-compose.bluegreen.yml $NEXT_PROFILE up -d --force-recreate --no-deps "$NEXT"

# 1. Pre-switch health verification on the standby container.
echo "=== [1/3] Pre-switch health check on ${NEXT} (${NEW_SHA}) ==="
if ! sudo docker exec global_journal_router sh -c '
  NEXT="$1"
  NEW_SHA="$2"
  sleep 3
  i=1
  while [ "$i" -le 45 ]; do
    BODY=$(wget -qO- -T 5 "http://${NEXT}:8000/api/health" 2>/dev/null || true)
    if printf "%s" "$BODY" | grep -q "\"status\":\"ok\"" && printf "%s" "$BODY" | grep -q "\"git_sha\":\"${NEW_SHA}\""; then
      echo "  ✓ Pre-switch health check passed on attempt #${i} (${NEXT} @ ${NEW_SHA})"
      exit 0
    fi
    sleep 3
    i=$((i + 1))
  done
  echo "  Last pre-switch response: ${BODY:-(empty)}"
  exit 1
' _ "$NEXT" "$NEW_SHA"; then
  echo "❌ ${NEXT} failed pre-switch health check! Keeping ${ACTIVE} online."
  sudo docker logs --tail 40 "$NEXT_CONTAINER" || true
  sudo docker stop -t 10 "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  sudo docker rm "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  exit 1
fi

# 2. Validate and switch the router only after the candidate is healthy.
echo "=== [2/3] Switching Nginx router upstream: ${ACTIVE} -> ${NEXT} ==="
write_upstream "$NEXT"
if ! sudo docker exec global_journal_router sh -c 'cat /etc/nginx/router/active_upstream.inc && nginx -t && nginx -s reload'; then
  echo "❌ Nginx validation/reload failed; restoring ${ACTIVE} and keeping both containers."
  write_upstream "$ACTIVE"
  sudo docker exec global_journal_router sh -c 'nginx -t && nginx -s reload' || true
  exit 1
fi

rollback_to_active() {
  echo "⚠️ Post-switch verification failed! Executing AUTOMATIC ROLLBACK to ${ACTIVE} (${ACTIVE_IMAGE} @ ${ACTIVE_SHA})..."
  write_upstream "$ACTIVE"
  if ! sudo docker exec global_journal_router sh -c 'nginx -t && nginx -s reload'; then
    echo "❌ CRITICAL: rollback reload failed; keeping ${NEXT} running because traffic may still point to it."
    exit 1
  fi
  if ! wait_for_router "$ACTIVE" "$ACTIVE_SHA" 15; then
    echo "❌ CRITICAL: rollback did not converge; keeping ${NEXT} running."
    exit 1
  fi
  if ! curl -fsS --max-time 10 -H "Connection: close" "http://127.0.0.1:8000/api/bootstrap" >/dev/null 2>&1; then
    echo "❌ CRITICAL: rollback bootstrap probe failed; keeping ${NEXT} running."
    exit 1
  fi
  sudo docker logs --tail 40 "$NEXT_CONTAINER" || true
  sudo docker stop -t 10 "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  sudo docker rm "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  exit 1
}

# 3. Verify exact slot/SHA convergence, bootstrap, and external HTTPS.
echo "=== [3/3] Post-switch router & external verification ==="
if ! wait_for_router "$NEXT" "$NEW_SHA" 15; then
  echo "❌ Router did not converge to ${NEXT} @ ${NEW_SHA} within 30s."
  sudo docker logs --tail 25 global_journal_router || true
  rollback_to_active
fi

for attempt in 1 2 3; do
  sleep 2
  ROUTER_HEALTH=$(curl -fsS --max-time 8 -H "Connection: close" "http://127.0.0.1:8000/api/health" 2>/dev/null || true)
  if ! printf '%s' "$ROUTER_HEALTH" | grep -q "\"slot\":\"${NEXT}\"" || ! printf '%s' "$ROUTER_HEALTH" | grep -q "\"git_sha\":\"${NEW_SHA}\""; then
    echo "❌ Router probe #${attempt} mismatch: ${ROUTER_HEALTH:-"(empty)"}"
    rollback_to_active
  fi
  if ! curl -fsS --max-time 10 -H "Connection: close" "http://127.0.0.1:8000/api/bootstrap" >/dev/null 2>&1; then
    echo "❌ Router /api/bootstrap probe #${attempt} failed"
    rollback_to_active
  fi
  echo "  ✓ Router probe #${attempt}/3 OK (${NEXT} @ ${NEW_SHA})"
done

EXT_HEALTH=$(curl -fsS --max-time 10 -H "User-Agent: Mozilla/5.0" "$EXTERNAL_HEALTH_URL" 2>/dev/null || true)
if ! printf '%s' "$EXT_HEALTH" | grep -q '"status":"ok"'; then
  persist_slot_tags "$NEXT_BLUE_IMAGE" "$NEXT_GREEN_IMAGE" "$ACTIVE_IMAGE"
  echo "❌ External HTTPS probe failed: ${EXT_HEALTH:-"(unreachable)"}."
  echo "   Local router is healthy, but ${ACTIVE_CONTAINER} is retained as a warm rollback target."
  exit 1
fi
echo "  ✓ External HTTPS probe OK: ${EXTERNAL_HEALTH_URL}"

# Persist only after local and external verification; then retire the old slot.
persist_slot_tags "$NEXT_BLUE_IMAGE" "$NEXT_GREEN_IMAGE" "$ACTIVE_IMAGE"
echo "=== Draining in-flight requests on ${ACTIVE_CONTAINER} (8s grace + 15s SIGTERM) ==="
sleep 8
sudo docker stop -t 15 "$ACTIVE_CONTAINER" >/dev/null 2>&1 || true
sudo docker rm "$ACTIVE_CONTAINER" >/dev/null 2>&1 || true

# Prune older app images while retaining current and rollback images.
sudo docker image prune -f >/dev/null 2>&1 || true
for ref in $(sudo docker images --format '{{.Repository}}:{{.Tag}}' | grep -E '(^|/)global-journal-intel:' | grep -v ':<none>$'); do
  if [ "$ref" != "$NEW_IMAGE" ] && [ "$ref" != "$ACTIVE_IMAGE" ]; then
    sudo docker rmi "$ref" >/dev/null 2>&1 || true
  fi
done

echo "✅ Zero-downtime cloud-image deployment complete! Active: ${NEXT} (${NEW_IMAGE}), Rollback ready: ${ACTIVE_IMAGE}"
