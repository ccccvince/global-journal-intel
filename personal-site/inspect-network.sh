#!/usr/bin/env bash
set -u

IMDS="http://169.254.169.254/latest"
TOKEN=$(curl --noproxy '*' -sS -X PUT \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 21600" \
  "${IMDS}/api/token" || true)

echo "imds_token_length=${#TOKEN}"
if [ -n "$TOKEN" ]; then
  echo "=== instance identity ==="
  curl --noproxy '*' -fsS \
    -H "X-aws-ec2-metadata-token: ${TOKEN}" \
    "${IMDS}/dynamic/instance-identity/document" || true
  echo
  echo "=== iam role ==="
  curl --noproxy '*' -fsS \
    -H "X-aws-ec2-metadata-token: ${TOKEN}" \
    "${IMDS}/meta-data/iam/info" || true
  echo
fi

echo "=== aws cli ==="
command -v aws || true
echo "=== host firewall ==="
sudo ufw status || true
echo "=== listeners ==="
sudo ss -ltnp | grep ':80' || true
