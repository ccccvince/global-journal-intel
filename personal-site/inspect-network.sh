#!/usr/bin/env bash
set -u

METADATA="http://169.254.169.254/computeMetadata/v1"

for path in \
  project/project-id \
  instance/network-interfaces/0/access-configs/0/external-ip \
  instance/network-interfaces/0/network \
  instance/tags; do
  echo "=== ${path} ==="
  curl --noproxy '*' -sS -i \
    -H "Metadata-Flavor: Google" \
    "${METADATA}/${path}" || true
  echo
done

echo "=== host firewall ==="
sudo ufw status || true
echo "=== gcloud ==="
command -v gcloud || true
echo "=== listeners ==="
sudo ss -ltnp | grep ':80' || true
