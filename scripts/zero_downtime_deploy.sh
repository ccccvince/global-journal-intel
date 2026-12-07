#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
COMPOSE="sudo docker compose -f docker-compose.bluegreen.yml"

mkdir -p data/pdfs data/router
UPSTREAM_FILE="data/router/active_upstream.inc"
if [ ! -f "$UPSTREAM_FILE" ]; then
  echo 'set $active_backend "publisher-blue";' > "$UPSTREAM_FILE"
fi

OLD_HEAD="${OLD_HEAD:-$(git rev-parse HEAD)}"
git pull origin main
NEW_HEAD=$(git rev-parse HEAD)

CHANGED_FILES=$(git diff --name-only "$OLD_HEAD" "$NEW_HEAD" 2>/dev/null || echo "")
echo "=== Changed files (${OLD_HEAD:0:7} -> ${NEW_HEAD:0:7}) ==="
echo "${CHANGED_FILES:-"(none)"}"

# First-time migration from legacy single container to Blue-Green Router
if ! sudo docker ps --format '{{.Names}}' | grep -qx "global_journal_router"; then
  echo "=== Migrating to Hot-Mount + Blue-Green Router Architecture ==="
  $COMPOSE build publisher-blue
  echo 'set $active_backend "publisher-blue";' > "$UPSTREAM_FILE"
  # Stop legacy container cleanly right before binding 127.0.0.1:8000 on router
  sudo docker stop global_publisher_intel 2>/dev/null || true
  sudo docker rm global_publisher_intel 2>/dev/null || true
  $COMPOSE up -d publisher-blue router cloudflared
  echo "Waiting for publisher-blue (/api/health)..."
  for i in $(seq 1 45); do
    if sudo docker exec global_journal_router wget -qO- http://publisher-blue:8000/api/health >/dev/null 2>&1; then
      echo "✅ Hot-Mount + Blue-Green Architecture is LIVE!"
      exit 0
    fi
    sleep 2
  done
  echo "❌ publisher-blue failed health check"
  sudo docker logs --tail 30 global_publisher_blue || true
  exit 1
fi

# Classify changed files
NEEDS_BACKEND_RELOAD=0
NEEDS_IMAGE_BUILD=0

while IFS= read -r f; do
  [ -z "$f" ] && continue
  case "$f" in
    requirements.txt|Dockerfile)
      NEEDS_IMAGE_BUILD=1
      NEEDS_BACKEND_RELOAD=1
      ;;
    app/static/*|README*|*.md|.github/*)
      # Hot-mounted ./app:/app/app -> 0.0s live update without container restart!
      ;;
    nginx/*)
      sudo docker exec global_journal_router nginx -s reload || true
      ;;
    *)
      NEEDS_BACKEND_RELOAD=1
      ;;
  esac
done <<< "$CHANGED_FILES"

if [ "$NEEDS_BACKEND_RELOAD" -eq 0 ]; then
  echo "✅ 仅前端/静态文件变更：热挂载已 0.0 秒无感生效，零重启、零 502！"
  exit 0
fi

if [ "$NEEDS_IMAGE_BUILD" -eq 1 ]; then
  echo "=== Dependencies changed: building image while active slot keeps serving ==="
  $COMPOSE build publisher-blue
fi

if grep -q "publisher-blue" "$UPSTREAM_FILE"; then
  ACTIVE="publisher-blue"
  ACTIVE_CONTAINER="global_publisher_blue"
  NEXT="publisher-green"
  NEXT_CONTAINER="global_publisher_green"
  NEXT_PROFILE="--profile green"
else
  ACTIVE="publisher-green"
  ACTIVE_CONTAINER="global_publisher_green"
  NEXT="publisher-blue"
  NEXT_CONTAINER="global_publisher_blue"
  NEXT_PROFILE=""
fi

echo "=== Blue-Green Zero-Downtime Switch: $ACTIVE -> $NEXT ==="
$COMPOSE $NEXT_PROFILE up -d --force-recreate --no-deps "$NEXT"

echo "Waiting for $NEXT (/api/health) to return 200 OK while $ACTIVE keeps serving..."
HEALTHY=0
for i in $(seq 1 45); do
  if sudo docker exec global_journal_router wget -qO- "http://${NEXT}:8000/api/health" >/dev/null 2>&1; then
    HEALTHY=1
    break
  fi
  sleep 2
done

if [ "$HEALTHY" -ne 1 ]; then
  echo "❌ $NEXT failed health check! Keeping $ACTIVE online (0 downtime rollback)."
  sudo docker logs --tail 30 "$NEXT_CONTAINER" || true
  sudo docker stop "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  exit 1
fi

echo "set \$active_backend \"${NEXT}\";" > "$UPSTREAM_FILE"
sudo docker exec global_journal_router nginx -s reload
echo "✅ Switched traffic to $NEXT in <1ms (0.0s downtime)!"

sleep 3
echo "Stopping old slot: $ACTIVE_CONTAINER ..."
sudo docker stop "$ACTIVE_CONTAINER" >/dev/null 2>&1 || true
sudo docker rm "$ACTIVE_CONTAINER" >/dev/null 2>&1 || true
sudo docker image prune -f >/dev/null 2>&1 || true
echo "✅ Zero-downtime deployment complete! Active slot: $NEXT"
