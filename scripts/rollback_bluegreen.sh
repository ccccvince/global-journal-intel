#!/usr/bin/env bash
set -euo pipefail

# Instant zero-downtime rollback to previous immutable SHA image tag (or an explicit tag arg)
cd "$(dirname "$0")/.."

if [ -z "${GJI_LOCK_HELD:-}" ] && command -v flock >/dev/null 2>&1; then
  export GJI_LOCK_HELD=1
  exec flock -w 300 /tmp/gji_deploy.lock bash "$0" "$@"
fi

UPSTREAM_FILE="data/router/active_upstream.inc"
SLOT_TAGS_FILE="data/router/slot_tags.env"
# shellcheck disable=SC1090
source "$SLOT_TAGS_FILE"

TARGET_TAG="${1:-${PREV_IMAGE_TAG:-}}"
if [ -z "$TARGET_TAG" ]; then
  echo "❌ No previous image tag recorded. Usage: bash scripts/rollback_bluegreen.sh <git_sha>"
  sudo docker images global-journal-intel
  exit 1
fi
if ! sudo docker image inspect "global-journal-intel:${TARGET_TAG}" >/dev/null 2>&1; then
  echo "❌ Image global-journal-intel:${TARGET_TAG} not found locally."
  sudo docker images global-journal-intel
  exit 1
fi

if grep -q "publisher-blue" "$UPSTREAM_FILE"; then
  ACTIVE="publisher-blue"; ACTIVE_CONTAINER="global_publisher_blue"; CUR_TAG="${BLUE_IMAGE_TAG:-latest}"
  NEXT="publisher-green"; NEXT_CONTAINER="global_publisher_green"; NEXT_PROFILE="--profile green"
  NEXT_BLUE_TAG="$CUR_TAG"; NEXT_GREEN_TAG="$TARGET_TAG"
else
  ACTIVE="publisher-green"; ACTIVE_CONTAINER="global_publisher_green"; CUR_TAG="${GREEN_IMAGE_TAG:-latest}"
  NEXT="publisher-blue"; NEXT_CONTAINER="global_publisher_blue"; NEXT_PROFILE=""
  NEXT_BLUE_TAG="$TARGET_TAG"; NEXT_GREEN_TAG="$CUR_TAG"
fi

echo "=== Rolling back ${ACTIVE} (${CUR_TAG}) -> ${NEXT} (${TARGET_TAG}) ==="
sudo env BLUE_IMAGE_TAG="$NEXT_BLUE_TAG" GREEN_IMAGE_TAG="$NEXT_GREEN_TAG" \
  docker compose -f docker-compose.bluegreen.yml $NEXT_PROFILE up -d --force-recreate --no-deps "$NEXT"

for i in $(seq 1 30); do
  if sudo docker exec global_journal_router wget -qO- "http://${NEXT}:8000/api/health" 2>/dev/null | grep -q '"status":"ok"'; then
    echo "set \$active_backend \"${NEXT}\";" > "$UPSTREAM_FILE"
    sudo docker exec global_journal_router nginx -s reload
    cat > "$SLOT_TAGS_FILE" <<EOF
BLUE_IMAGE_TAG=${NEXT_BLUE_TAG}
GREEN_IMAGE_TAG=${NEXT_GREEN_TAG}
PREV_IMAGE_TAG=${CUR_TAG}
EOF
    sleep 5
    sudo docker stop -t 15 "$ACTIVE_CONTAINER" >/dev/null 2>&1 || true
    sudo docker rm "$ACTIVE_CONTAINER" >/dev/null 2>&1 || true
    echo "✅ Zero-downtime rollback complete! Active: ${NEXT} (${TARGET_TAG})"
    exit 0
  fi
  sleep 2
done

echo "❌ Rollback target ${NEXT} (${TARGET_TAG}) failed health check; keeping ${ACTIVE}."
exit 1
