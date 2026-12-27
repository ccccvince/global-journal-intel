#!/usr/bin/env bash
set -euo pipefail

# Zero-downtime rollback to a recorded immutable image. The old slot is stopped
# only after the router has converged on the exact target slot and image SHA.
cd "$(dirname "$0")/.."

if [ -z "${GJI_LOCK_HELD:-}" ] && command -v flock >/dev/null 2>&1; then
  export GJI_LOCK_HELD=1
  exec flock -w 300 /tmp/gji_deploy.lock bash "$0" "$@"
fi

ROUTER_STATE_DIR="${ROUTER_STATE_DIR:-deploy-state/router}"
mkdir -p "$ROUTER_STATE_DIR"
if [ -d data/router ] && [ ! -f "$ROUTER_STATE_DIR/slot_tags.env" ]; then
  cp -a data/router/. "$ROUTER_STATE_DIR/"
fi
UPSTREAM_FILE="$ROUTER_STATE_DIR/active_upstream.inc"
SLOT_TAGS_FILE="$ROUTER_STATE_DIR/slot_tags.env"
EXTERNAL_HEALTH_URL="${EXTERNAL_HEALTH_URL:-https://qikanpublishing.bond/api/health}"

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

image_git_sha() {
  local image="$1" sha=""
  sha=$(sudo docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image" 2>/dev/null || true)
  if [ -z "$sha" ]; then
    sha=$(sudo docker image inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$image" 2>/dev/null | sed -n 's/^GPI_GIT_SHA=//p' | head -n 1 || true)
  fi
  printf '%s' "$sha"
}

TARGET_SHA=$(image_git_sha "$TARGET_IMAGE")
if [ -z "$TARGET_SHA" ]; then
  echo "❌ Cannot determine target image SHA; refusing rollback without an exact version check."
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
ACTIVE_SHA=$(sudo docker exec "$ACTIVE_CONTAINER" printenv GPI_GIT_SHA 2>/dev/null || image_git_sha "$CUR_IMAGE")
if [ -z "$ACTIVE_SHA" ]; then
  echo "❌ Cannot determine active image SHA; refusing an unsafe rollback."
  exit 1
fi

write_upstream() {
  local tmp="${UPSTREAM_FILE}.tmp"
  printf 'set $active_backend "%s";\n' "$1" > "$tmp"
  chmod 644 "$tmp"
  mv "$tmp" "$UPSTREAM_FILE"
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

restore_active_after_failed_switch() {
  echo "❌ Rollback switch failed; restoring ${ACTIVE} @ ${ACTIVE_SHA} and keeping it online."
  write_upstream "$ACTIVE"
  if ! sudo docker exec global_journal_router sh -c 'nginx -t && nginx -s reload'; then
    echo "❌ CRITICAL: could not reload ${ACTIVE}; leaving ${NEXT} running because traffic may still point to it."
    exit 1
  fi
  if ! wait_for_router "$ACTIVE" "$ACTIVE_SHA" 15; then
    echo "❌ CRITICAL: ${ACTIVE} did not reconverge; leaving ${NEXT} running."
    exit 1
  fi
  sudo docker stop -t 10 "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  sudo docker rm "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  exit 1
}

echo "=== Rolling back ${ACTIVE} (${CUR_IMAGE} @ ${ACTIVE_SHA}) -> ${NEXT} (${TARGET_IMAGE} @ ${TARGET_SHA}) ==="
sudo env BLUE_IMAGE="$NEXT_BLUE_IMAGE" GREEN_IMAGE="$NEXT_GREEN_IMAGE" \
  docker compose -f docker-compose.bluegreen.yml $NEXT_PROFILE up -d --force-recreate --no-deps "$NEXT"

if ! sudo docker exec global_journal_router sh -c '
  NEXT="$1"
  TARGET_SHA="$2"
  sleep 3
  i=1
  while [ "$i" -le 40 ]; do
    BODY=$(wget -qO- -T 5 "http://${NEXT}:8000/api/health" 2>/dev/null || true)
    if printf "%s" "$BODY" | grep -q "\"status\":\"ok\"" && printf "%s" "$BODY" | grep -q "\"git_sha\":\"${TARGET_SHA}\""; then
      exit 0
    fi
    sleep 3
    i=$((i + 1))
  done
  echo "  Last target response: ${BODY:-(empty)}"
  exit 1
' _ "$NEXT" "$TARGET_SHA"; then
  echo "❌ Rollback target ${NEXT} failed exact health check; keeping ${ACTIVE}."
  sudo docker logs --tail 40 "$NEXT_CONTAINER" || true
  sudo docker stop -t 10 "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  sudo docker rm "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  exit 1
fi

write_upstream "$NEXT"
if ! sudo docker exec global_journal_router sh -c 'cat /etc/nginx/router/active_upstream.inc && nginx -t && nginx -s reload'; then
  restore_active_after_failed_switch
fi
if ! wait_for_router "$NEXT" "$TARGET_SHA" 15; then
  restore_active_after_failed_switch
fi
if ! curl -fsS --max-time 10 -H "Connection: close" "http://127.0.0.1:8000/api/bootstrap" >/dev/null 2>&1; then
  restore_active_after_failed_switch
fi

EXT_HEALTH=$(curl -fsS --max-time 10 -H "User-Agent: Mozilla/5.0" "$EXTERNAL_HEALTH_URL" 2>/dev/null || true)
if ! printf '%s' "$EXT_HEALTH" | grep -q '"status":"ok"'; then
  persist_slot_tags "$NEXT_BLUE_IMAGE" "$NEXT_GREEN_IMAGE" "$CUR_IMAGE"
  echo "❌ External HTTPS probe failed after rollback; ${ACTIVE_CONTAINER} is retained as a warm target."
  exit 1
fi

persist_slot_tags "$NEXT_BLUE_IMAGE" "$NEXT_GREEN_IMAGE" "$CUR_IMAGE"
sleep 5
sudo docker stop -t 15 "$ACTIVE_CONTAINER" >/dev/null 2>&1 || true
sudo docker rm "$ACTIVE_CONTAINER" >/dev/null 2>&1 || true
echo "✅ Zero-downtime rollback complete! Active: ${NEXT} (${TARGET_IMAGE} @ ${TARGET_SHA})"
