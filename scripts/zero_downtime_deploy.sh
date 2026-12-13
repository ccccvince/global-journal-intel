#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

# Host-level lock when invoked manually outside GitHub Actions SSH wrapper
if [ -z "${GJI_LOCK_HELD:-}" ] && command -v flock >/dev/null 2>&1; then
  export GJI_LOCK_HELD=1
  exec flock -w 600 /tmp/gji_deploy.lock bash "$0" "$@"
fi

mkdir -p data/pdfs data/router

UPSTREAM_FILE="data/router/active_upstream.inc"
SLOT_TAGS_FILE="data/router/slot_tags.env"
EXTERNAL_HEALTH_URL="${EXTERNAL_HEALTH_URL:-https://qikanpublishing.bond/api/health}"

if [ ! -f "$UPSTREAM_FILE" ]; then
  echo 'set $active_backend "publisher-blue";' > "$UPSTREAM_FILE"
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

OLD_HEAD="${OLD_HEAD:-$(git rev-parse HEAD)}"
if [ "$OLD_HEAD" = "$(git rev-parse HEAD)" ]; then
  git pull --ff-only origin main || true
fi
NEW_HEAD=$(git rev-parse HEAD)
NEW_SHA="${NEW_SHA:-${NEW_HEAD:0:7}}"

CHANGED_FILES=$(git diff --name-only "$OLD_HEAD" "$NEW_HEAD" 2>/dev/null || echo "")
echo "=== Deploying ${OLD_HEAD:0:7} -> ${NEW_SHA} ==="
echo "${CHANGED_FILES:-"(manual / same commit)"}"

# Reload nginx config if nginx/ changed
if echo "$CHANGED_FILES" | grep -q '^nginx/'; then
  echo "=== Reloading Nginx router config ==="
  sudo docker exec global_journal_router nginx -t && sudo docker exec global_journal_router nginx -s reload || true
fi

# Skip deploy only if non-prebuilt docs-only change (when PREBUILT_IMAGE is given, always roll it out)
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

# Acquire immutable image: prefer GHCR prebuilt image (0% build CPU on GCP e2-micro!)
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

# First-time bootstrap if router isn't running yet
if ! sudo docker ps --format '{{.Names}}' | grep -qx "global_journal_router"; then
  echo "=== Bootstrapping Blue-Green Router Architecture ==="
  BLUE_IMAGE="$NEW_IMAGE"
  cat > "$SLOT_TAGS_FILE" <<EOF
BLUE_IMAGE=${BLUE_IMAGE}
GREEN_IMAGE=${GREEN_IMAGE}
PREV_IMAGE=${PREV_IMAGE}
EOF
  echo 'set $active_backend "publisher-blue";' > "$UPSTREAM_FILE"
  sudo docker stop global_publisher_intel 2>/dev/null || true
  sudo docker rm global_publisher_intel 2>/dev/null || true
  sudo env BLUE_IMAGE="$BLUE_IMAGE" GREEN_IMAGE="$GREEN_IMAGE" \
    docker compose -f docker-compose.bluegreen.yml up -d publisher-blue router cloudflared
  for i in $(seq 1 45); do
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

# Determine active vs standby slot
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

echo "=== Immutable Blue-Green Switch: ${ACTIVE} (${ACTIVE_IMAGE}) -> ${NEXT} (${NEW_IMAGE}) ==="
sudo env BLUE_IMAGE="$NEXT_BLUE_IMAGE" GREEN_IMAGE="$NEXT_GREEN_IMAGE" \
  docker compose -f docker-compose.bluegreen.yml $NEXT_PROFILE up -d --force-recreate --no-deps "$NEXT"

# 1. Pre-switch health verification on standby container (single docker exec avoids CPU thrashing on e2-micro)
echo "=== [1/3] Pre-switch health check on ${NEXT} (${NEW_SHA}) ==="
HEALTHY=0
if sudo docker exec global_journal_router sh -c '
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
  HEALTHY=1
fi

if [ "$HEALTHY" -ne 1 ]; then
  echo "❌ ${NEXT} failed pre-switch health check! Keeping ${ACTIVE} online (0 downtime)."
  sudo docker logs --tail 40 "$NEXT_CONTAINER" || true
  sudo docker stop -t 10 "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  sudo docker rm "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  exit 1
fi

# 2. Switch Nginx router traffic to standby slot
echo "=== [2/3] Switching Nginx router upstream: ${ACTIVE} -> ${NEXT} ==="
printf 'set $active_backend "%s";\n' "${NEXT}" > "$UPSTREAM_FILE"
sudo docker exec global_journal_router sh -c 'cat /etc/nginx/router/active_upstream.inc && nginx -t && nginx -s reload'

rollback_to_active() {
  echo "⚠️ Post-switch verification failed! Executing AUTOMATIC ROLLBACK to ${ACTIVE} (${ACTIVE_IMAGE})..."
  printf 'set $active_backend "%s";\n' "${ACTIVE}" > "$UPSTREAM_FILE"
  sudo docker exec global_journal_router sh -c 'nginx -t && nginx -s reload' || true
  sleep 3
  ROLLBACK_BODY=$(curl -fsS --max-time 8 -H "Connection: close" "http://127.0.0.1:8000/api/health" 2>/dev/null || true)
  echo "Rollback probe response: ${ROLLBACK_BODY:-"(empty)"}"
  sudo docker logs --tail 40 "$NEXT_CONTAINER" || true
  sudo docker stop -t 10 "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  sudo docker rm "$NEXT_CONTAINER" >/dev/null 2>&1 || true
  exit 1
}

# 3. Post-switch end-to-end verification:
#    (a) Wait for async Nginx SIGHUP worker handoff (can take 3-10s under e2-micro CPU throttling)
#    (b) Verify 3 consecutive probes through live Nginx router + /api/bootstrap + external HTTPS
echo "=== [3/3] Post-switch router & external verification ==="
SWITCHED=0
LAST_ROUTER_HEALTH=""
for wait_try in $(seq 1 15); do
  sleep 2
  LAST_ROUTER_HEALTH=$(curl -fsS --max-time 8 -H "Connection: close" "http://127.0.0.1:8000/api/health" 2>/dev/null || true)
  if printf '%s' "$LAST_ROUTER_HEALTH" | grep -q "\"slot\":\"${NEXT}\"" && printf '%s' "$LAST_ROUTER_HEALTH" | grep -q "\"git_sha\":\"${NEW_SHA}\""; then
    SWITCHED=1
    echo "  ✓ Nginx worker handoff converged on check #${wait_try} (${NEXT} @ ${NEW_SHA})"
    break
  fi
  echo "  ... waiting for Nginx reload (${wait_try}/15): ${LAST_ROUTER_HEALTH:-"(empty)"}"
done

if [ "$SWITCHED" -ne 1 ]; then
  echo "❌ Router did not converge to ${NEXT} @ ${NEW_SHA} within 30s (last: ${LAST_ROUTER_HEALTH:-"(empty)"})"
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
if echo "$EXT_HEALTH" | grep -q "\"status\":\"ok\""; then
  echo "  ✓ External HTTPS probe OK: ${EXTERNAL_HEALTH_URL} (${NEXT} @ ${NEW_SHA})"
else
  echo "  ! External HTTPS probe returned: ${EXT_HEALTH:-"(unreachable)"} (router local probes already 3/3 OK)"
fi

# Persist verified slot images for fast rollback
cat > "$SLOT_TAGS_FILE" <<EOF
BLUE_IMAGE=${NEXT_BLUE_IMAGE}
GREEN_IMAGE=${NEXT_GREEN_IMAGE}
PREV_IMAGE=${ACTIVE_IMAGE}
EOF

# Graceful drain before retiring old slot
echo "=== Draining in-flight requests on ${ACTIVE_CONTAINER} (8s grace + 15s SIGTERM) ==="
sleep 8
sudo docker stop -t 15 "$ACTIVE_CONTAINER" >/dev/null 2>&1 || true
sudo docker rm "$ACTIVE_CONTAINER" >/dev/null 2>&1 || true

# Prune older app images while ALWAYS retaining current ($NEW_IMAGE) + rollback ($ACTIVE_IMAGE)
sudo docker image prune -f >/dev/null 2>&1 || true
for ref in $(sudo docker images --format '{{.Repository}}:{{.Tag}}' | grep -E '(^|/)global-journal-intel:' | grep -v ':<none>$'); do
  if [ "$ref" != "$NEW_IMAGE" ] && [ "$ref" != "$ACTIVE_IMAGE" ]; then
    sudo docker rmi "$ref" >/dev/null 2>&1 || true
  fi
done

echo "✅ Zero-downtime cloud-image deployment complete! Active: ${NEXT} (${NEW_IMAGE}), Rollback ready: ${ACTIVE_IMAGE}"

# Deploy the lightweight personal site after the main application is healthy.
PERSONAL_SITE_SRC="${PWD}/personal-site"
PERSONAL_SITE_DIR="${HOME}/phd-personal-site"
if [ -d "${PERSONAL_SITE_SRC}" ]; then
  echo "=== Deploying personal site ==="
  mkdir -p "${PERSONAL_SITE_DIR}"
  cp -a "${PERSONAL_SITE_SRC}/." "${PERSONAL_SITE_DIR}/"
  (
    cd "${PERSONAL_SITE_DIR}"
    sudo docker compose pull web
    sudo docker compose up -d --force-recreate web
  )
  for i in $(seq 1 20); do
    if curl -fsS --max-time 5 http://127.0.0.1/healthz 2>/dev/null | grep -qx 'ok'; then
      echo "✅ Personal site is live at http://127.0.0.1/ (container: phd_personal_site)"
      if [ -f "${PERSONAL_SITE_DIR}/open_lightsail_port.py" ]; then
        python3 "${PERSONAL_SITE_DIR}/open_lightsail_port.py"
      fi
      exit 0
    fi
    sleep 1
  done
  echo "❌ Personal site health check failed"
  sudo docker logs --tail 40 phd_personal_site || true
  exit 1
fi
