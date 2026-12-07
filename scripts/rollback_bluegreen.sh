#!/usr/bin/env bash
set -euo pipefail

# Instant zero-downtime rollback to previous immutable image (local or ghcr.io)
cd "$(dirname "$0")/.."

if [ -z "${GJI_LOCK_HELD:-}" ] && command -v flock >/dev/null 2>&1; then
  export GJI_LOCK_HELD=1
  exec flock -w 300 /tmp/gji_deploy.lock bash "$0" "$@"
fi

UPSTREAM_FILE="data/router/active_upstream.inc"
SLOT_TAGS_FILE="data/router/slot_tags.env"
BLUE_IMAGE=""
GREEN_IMAGE=""
PREV_IMAGE=""
BLUE_IMAGE_TAG=""
GREEN_IMAGE_TAG=""
PREV_IMAGE_TAG=""
# shellcheck disable=SC1090
[ -f "$SLOT_TAGS_FILE" ] && source "$SLOT_TAGS_FILE"
BLUE_IMAGE="${BLUE_IMAGE:-global-journal-intel:${BLUE_IMAGE_TAG:-latest}}"
GREEN_IMAGE="${GREEN_IMAGE:-global-journal-intel:${GREEN_IMAGE_TAG:-latest}}"
PREV_IMAGE="${PREV_IMAGE:-${PREV_IMAGE_TAG:+global-journal-intel:${PREV_IMAGE_TAG}}}"

TARGET_IMAGE="${1:-${PREV_IMAGE:-}}"
if [ -z "$TARGET_IMAGE" ]; then
  echo "❌ No previous image recorded. Usage: bash scripts/rollback_bluegreen.sh <image_ref>"
  sudo docker images | grep -E 'REPOSITORY|global-journal-intel' || true
  exit 1
fi
if ! sudo docker image inspect "$TARGET_IMAGE" >/dev/null 2>&1; then
  echo "❌ Image ${TARGET_IMAGE} not found locally."
  sudo docker images | grep -E 'REPOSITORY|global-journal-intel' || true
  exit 1
fi

if grep -q "publisher-blue" "$UPSTREAM_FILE"; then
  ACTIVE="publisher-blue"; ACTIVE_CONTAINER="global_publisher_blue"; CUR_IMAGE="$BLUE_IMAGE"
  NEXT="publisher-green"; NEXT_CONTAINER="global_publisher_green"; NEXT_PROFILE="--profile green"
  NEXT_BLUE_IMAGE="$CUR_IMAGE"; NEXT_GREEN_IMAGE="$TARGET_IMAGE"
else
  ACTIVE="publisher-green"; ACTIVE_CONTAINER="global_publisher_green"; CUR_IMAGE="$GREEN_IMAGE"
  NEXT="publisher-blue"; NEXT_CONTAINER="global_publisher_blue"; NEXT_PROFILE=""
  NEXT_BLUE_IMAGE="$TARGET_IMAGE"; NEXT_GREEN_IMAGE="$CUR_IMAGE"
fi

echo "=== Rolling back ${ACTIVE} (${CUR_IMAGE}) -> ${NEXT} (${TARGET_IMAGE}) ==="
sudo env BLUE_IMAGE="$NEXT_BLUE_IMAGE" GREEN_IMAGE="$NEXT_GREEN_IMAGE" \
  docker compose -f docker-compose.bluegreen.yml $NEXT_PROFILE up -d --force-recreate --no-deps "$NEXT"

if sudo docker exec global_journal_router sh -c '
  NEXT="$1"
  sleep 3
  i=1
  while [ "$i" -le 40 ]; do
    if wget -qO- -T 5 "http://${NEXT}:8000/api/health" 2>/dev/null | grep -q "\"status\":\"ok\""; then
      exit 0
    fi
    sleep 3
    i=$((i + 1))
  done
  exit 1
' _ "$NEXT"; then
  printf 'set $active_backend "%s";\n' "${NEXT}" > "$UPSTREAM_FILE"
  sudo docker exec global_journal_router sh -c 'cat /etc/nginx/router/active_upstream.inc && nginx -t && nginx -s reload'
  for wait_try in $(seq 1 15); do
    sleep 2
    if curl -fsS --max-time 8 -H "Connection: close" "http://127.0.0.1:8000/api/health" 2>/dev/null | grep -q "\"slot\":\"${NEXT}\""; then
      break
    fi
  done
  cat > "$SLOT_TAGS_FILE" <<EOF
BLUE_IMAGE=${NEXT_BLUE_IMAGE}
GREEN_IMAGE=${NEXT_GREEN_IMAGE}
PREV_IMAGE=${CUR_IMAGE}
EOF
  sleep 5
  sudo docker stop -t 15 "$ACTIVE_CONTAINER" >/dev/null 2>&1 || true
  sudo docker rm "$ACTIVE_CONTAINER" >/dev/null 2>&1 || true
  echo "✅ Zero-downtime rollback complete! Active: ${NEXT} (${TARGET_IMAGE})"
  exit 0
fi

echo "❌ Rollback target ${NEXT} (${TARGET_IMAGE}) failed health check; keeping ${ACTIVE}."
exit 1
