#!/usr/bin/env bash
set -euo pipefail

BASE_URL="https://raw.githubusercontent.com/ccccvince/global-journal-intel/main/personal-site"
INSTALL_DIR="${HOME}/phd-personal-site"

if [ -z "${PERSONAL_SITE_PORT:-}" ]; then
  if sudo ss -ltnp | grep -qE ':80[[:space:]]'; then
    PERSONAL_SITE_PORT=8080
    echo "Port 80 is already in use; using port 8080 instead."
  else
    PERSONAL_SITE_PORT=80
  fi
fi

if sudo ss -ltnp | grep -qE ":${PERSONAL_SITE_PORT}[[:space:]]"; then
  echo "Port ${PERSONAL_SITE_PORT} is already in use. Stop the conflicting service or set PERSONAL_SITE_PORT to another port." >&2
  exit 1
fi

mkdir -p "${INSTALL_DIR}/site"
for file in \
  docker-compose.yml \
  nginx-default.conf \
  site/index.html \
  site/styles.css \
  site/script.js \
  site/favicon.svg; do
  curl -fsSL "${BASE_URL}/${file}" -o "${INSTALL_DIR}/${file}"
done

if ! command -v docker >/dev/null 2>&1 || ! sudo docker compose version >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y docker.io docker-compose-v2
fi

cd "${INSTALL_DIR}"
sudo env PERSONAL_SITE_PORT="${PERSONAL_SITE_PORT}" docker compose pull web
sudo env PERSONAL_SITE_PORT="${PERSONAL_SITE_PORT}" docker compose up -d --force-recreate web

for _ in $(seq 1 20); do
  if curl -fsS --max-time 5 "http://127.0.0.1:${PERSONAL_SITE_PORT}/healthz" 2>/dev/null | grep -qx 'ok'; then
    PUBLIC_IP=$(curl --noproxy '*' -fsS \
      -H 'Metadata-Flavor: Google' \
      http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip \
      2>/dev/null || true)
    echo "✅ Personal site is live."
    echo "URL: http://${PUBLIC_IP:-<your-public-ip>}:${PERSONAL_SITE_PORT}/"
    if [ "${PERSONAL_SITE_PORT}" != "80" ]; then
      echo "Note: allow TCP port ${PERSONAL_SITE_PORT} in the GCP firewall if it is not already open."
    fi
    exit 0
  fi
  sleep 1
done

echo "Personal site container started but health check failed." >&2
sudo docker logs --tail=50 phd_personal_site >&2 || true
exit 1
