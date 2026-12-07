#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

# Host-level lock when invoked manually outside GitHub Actions SSH wrapper
if [ -z "${GJI_LOCK_HELD:-}" ] && command -v flock >/dev/null 2>&1; then
  export GJI_LOCK_HELD=1
  exec flock -w 600 /tmp/gji_deploy.lock bash "$0" "$@"
fi

COMPOSE="sudo docker compose -f docker-compose.bluegreen.yml"
mkdir -p data/pdfs data/router

UPSTREAM_FILE="data/router/active_upstream.inc"
SLOT_TAGS_FILE="data/router/slot_tags.env"
EXTERNAL_HEALTH_URL="${EXTERNAL_HEALTH_URL:-https://qikanpublishing.bond/api/health}"

if [ ! -f "$UPSTREAM_FILE" ]; then
  echo 'set $active_backend "publisher-blue";' > "$UPSTREAM_FILE"
fi
if [ ! -f "$SLOT_TAGS_FILE" ]; then
  cat > "$SLOT_TAGS_FILE" <<'EOF'
BLUE_IMAGE_TAG=latest
GREEN_IMAGE_TAG=latest
PREV_IMAGE_TAG=
EOF
fi

# shellcheck disable=SC1090
source "$SLOT_TAGS_FILE"
BLUE_IMAGE_TAG="${BLUE_IMAGE_TAG:-latest}"
GREEN_IMAGE_TAG="${GREEN_IMAGE_TAG:-latest}"
PREV_IMAGE_TAG="${PREV_IMAGE_TAG:-}"

OLD_HEAD="${OLD_HEAD:-$(git rev-parse HEAD)}"
if [ "$OLD_HEAD" = "$(git rev-parse HEAD)" ]; then
  git pull --ff-only origin main || true
fi
NEW_HEAD=$(git rev-parse HEAD)
NEW_SHA="${NEW_HEAD:0:7}"

CHANGED_FILES=$(git diff --name-only "$OLD_HEAD" "$NEW_HEAD" 2>/dev/null || echo "")
echo "=== Deploying ${OLD_HEAD:0:7} -> ${NEW_SHA} ==="
echo "${CHANGED_FILES:-"(manual / same commit)"}"

# Reload nginx config if nginx/ changed
if echo "$CHANGED_FILES" | grep -q '^nginx/'; then
  echo "=== Reloading Nginx router config ==="
  sudo docker exec global_journal_router nginx -t && sudo docker exec global_journal_router nginx -s reload || true
fi

# Skip build/switch if ONLY docs or workflow metadata changed (unless forced)
if [ -n "$CHANGED_FILES" ] && [ "${FORCE_DEPLOY:-0}" != "1" ]; then
  NEEDS_APP_DEPLOY=0
  while IFS= read -r f; do
    [ -z "$f" ] && continue
    case "$f" in
      README*|*.md|.github/*) ;;
      *) NEEDS_APP_DEPLOY=1 ;;
    esac
  done <<< "$CHANGED_FILES"
  if [ "$NEEDS_APP_DEPLOY" -eq 0 ]; then
    echo "✅ 仅文档/工作流变更，无需构建镜像或切换流量。"
    exit 0
  fi
fi

# Build immutable SHA-tagged image (isolated from active slot's running image!)
echo "=== Building immutable image global-journal-intel:${NEW_SHA} ==="
sudo docker build --build-arg "GIT_SHA=${NEW_SHA}" -t "global-journal-intel:${NEW_SHA}" -t "global-journal-intel:latest" .

# First-time bootstrap if router isn't running yet
if ! sudo docker ps --format '{{.Names}}' | grep -qx "global_journal_router"; then
  echo "=== Bootstrapping Blue-Green Router Architecture ==="
  BLUE_IMAGE_TAG="$NEW_SHA"
  cat > "$SLOT_TAGS_FILE" <<EOF
BLUE_IMAGE_TAG=${BLUE_IMAGE_TAG}
GREEN_IMAGE_TAG=${GREEN_IMAGE_TAG}
PREV_IMAGE_TAG=${PREV_IMAGE_TAG}
EOF
  echo 'set $active_backend "publisher-blue";' > "$UPSTREAM_FILE"
  sudo docker stop global_publisher_intel 2>/dev/null || true
  sudo docker rm global_publisher_intel 2>/dev/null || true
  sudo env BLUE_IMAGE_TAG="$BLUE_IMAGE_TAG" GREEN_IMAGE_TAG="$GREEN_IMAGE_TAG" \
    docker compose -f docker-compose.bluegreen.yml up -d publisher-blue router cloudflared
  for i in $(seq 1 45); do
    if sudo docker exec global_journal_router wget -qO- http://publisher-blue:8000/api/health 2>/dev/null | grep -q "\"git_sha\":\"${NEW_SHA}\""; then
      echo "✅ Blue-Green Architecture is LIVE on publisher-blue (${NEW_SHA})!"
      exit 0
    fi
    sleep 2
  done
  echo "❌ publisher-blue failed initial health check"
  sudo docker logs --tail 40 global_publisher_blue || true
  exit 1
fi

# Determine active vs standby slot
if grep -q "publisher-blue" "$UPSTREAM_FILE"; then
  ACTIVE="publisher-blue"
  ACTIVE_CONTAINER="global_publisher_blue"
  ACTIVE_TAG="$BLUE_IMAGE_TAG"
  NEXT="publisher-green"
  NEXT_CONTAINER="global_publisher_green"
  NEXT_PROFILE="--profile green"
  NEXT_BLUE_TAG="$BLUE_IMAGE_TAG"
  NEXT_GREEN_TAG="$NEW_SHA"
else
  ACTIVE="publisher-green"
  ACTIVE_CONTAINER="global_publisher_green"
  ACTIVE_TAG="$GREEN_IMAGE_TAG"
  NEXT="publisher-blue"
  NEXT_CONTAINER="global_publisher_blue"
  NEXT_PROFILE=""
  NEXT_BLUE_TAG="$NEW_SHA"
  NEXT_GREEN_TAG="$GREEN_IMAGE_TAG"
fi

echo "=== Immutable Blue-Green Switch: ${ACTIVE} (${ACTIVE_TAG}) -> ${NEXT} (${NEW_SHA}) ==="
sudo env BLUE_IMAGE_TAG="$NEXT_BLUE_TAG" GREEN_IMAGE_TAG="$NEXT_GREEN_TAG" \
  docker compose -f docker-compose.bluegreen.yml $NEXT_PROFILE up -d --force-recreate --no-deps "$NEXT"

# 1. Pre-switch health verification on standby container (must report 200 + matching slot + matching git_sha)
echo "=== [1/3] Pre-switch health check on ${NEXT} (${NEW_SHA}) ==="
HEALTHY=0
for i in $(seq 1 45); do
  BODY=$(sudo docker exec global_journal_router wget -qO- "http://${NEXT}:8000/api/health" 2>/dev/null || true)
  if echo "$BODY" | grep -q '"status":"ok"' && echo "$BODY" | grep -q "\"git_sha\":\"${NEW_SHA}\""; then
    HEALTHY=1
    break
  fi
  sleep 2
done

if [ "$HEALTHY" -ne 1 ]; then
  echo "❌ ${NEXT} failed pre-switch health check! Keeping ${ACTIVE} online (0 downtime)."
  sudo docker logs --tail 40 "$NEXT_CONTAINER" || true
  sudo docker stop -t 10 "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  sudo docker rm "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  exit 1
fi

# 2. Switch Nginx router traffic to standby slot
echo "=== [2/3] Switching Nginx router upstream: ${ACTIVE} -> ${NEXT} ==="
echo "set \$active_backend \"${NEXT}\";" > "$UPSTREAM_FILE"
sudo docker exec global_journal_router nginx -s reload

rollback_to_active() {
  echo "⚠️ Post-switch verification failed! Executing AUTOMATIC ROLLBACK to ${ACTIVE} (${ACTIVE_TAG})..."
  echo "set \$active_backend \"${ACTIVE}\";" > "$UPSTREAM_FILE"
  sudo docker exec global_journal_router nginx -s reload || true
  sleep 2
  ROLLBACK_BODY=$(curl -fsS --max-time 8 "http://127.0.0.1:8000/api/health" 2>/dev/null || true)
  echo "Rollback probe response: ${ROLLBACK_BODY:-"(empty)"}"
  sudo docker logs --tail 40 "$NEXT_CONTAINER" || true
  sudo docker stop -t 10 "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  sudo docker rm "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  exit 1
}

# 3. Post-switch end-to-end verification (3 consecutive probes through live Nginx router + bootstrap + external HTTPS)
echo "=== [3/3] Post-switch router & external verification ==="
for attempt in 1 2 3; do
  sleep 2
  ROUTER_HEALTH=$(curl -fsS --max-time 8 "http://127.0.0.1:8000/api/health" 2>/dev/null || true)
  if ! echo "$ROUTER_HEALTH" | grep -q "\"slot\":\"${NEXT}\"" || ! echo "$ROUTER_HEALTH" | grep -q "\"git_sha\":\"${NEW_SHA}\""; then
    echo "❌ Router probe #${attempt} mismatch: ${ROUTER_HEALTH:-"(empty)"}"
    rollback_to_active
  fi
  if ! curl -fsS --max-time 10 "http://127.0.0.1:8000/api/bootstrap" >/dev/null 2>&1; then
    echo "❌ Router /api/bootstrap probe #${attempt} failed"
    rollback_to_active
  fi
  echo "  ✓ Router probe #${attempt}/3 OK (${NEXT} @ ${NEW_SHA})"
done

# Non-blocking external HTTPS verification through Cloudflare Tunnel (warns if CF edge hiccups, checks sha)
EXT_HEALTH=$(curl -fsS --max-time 10 "$EXTERNAL_HEALTH_URL" 2>/dev/null || true)
if echo "$EXT_HEALTH" | grep -q "\"git_sha\":\"${NEW_SHA}\""; then
  echo "  ✓ External HTTPS probe OK: ${EXTERNAL_HEALTH_URL} (${NEXT} @ ${NEW_SHA})"
else
  echo "  ! External HTTPS probe returned: ${EXT_HEALTH:-"(unreachable)"} (router local probes already 3/3 OK)"
fi

# Persist verified slot image tags for fast rollback
cat > "$SLOT_TAGS_FILE" <<EOF
BLUE_IMAGE_TAG=${NEXT_BLUE_TAG}
GREEN_IMAGE_TAG=${NEXT_GREEN_TAG}
PREV_IMAGE_TAG=${ACTIVE_TAG}
EOF

# Graceful drain before retiring old slot (allows in-flight AI/translation/PDF requests to complete)
echo "=== Draining in-flight requests on ${ACTIVE_CONTAINER} (8s grace + 15s SIGTERM) ==="
sleep 8
sudo docker stop -t 15 "$ACTIVE_CONTAINER" >/dev/null 2>&1 || true
sudo docker rm "$ACTIVE_CONTAINER" >/dev/null 2>&1 || true

# Prune dangling layers & older SHA images while ALWAYS retaining current + previous rollback tag
sudo docker image prune -f >/dev/null 2>&1 || true
for img_tag in $(sudo docker images --format '{{.Tag}}' global-journal-intel | grep -vE '^(latest|<none>)$'); do
  if [ "$img_tag" != "$NEW_SHA" ] && [ "$img_tag" != "$ACTIVE_TAG" ]; then
    sudo docker rmi "global-journal-intel:${img_tag}" >/dev/null 2>&1 || true
  fi
done

echo "✅ Zero-downtime immutable deployment complete! Active: ${NEXT} (${NEW_SHA}), Rollback ready: ${ACTIVE_TAG}"
