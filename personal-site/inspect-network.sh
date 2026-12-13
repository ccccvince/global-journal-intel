#!/usr/bin/env bash
set -euo pipefail

METADATA="http://metadata.google.internal/computeMetadata/v1"
HEADERS=(-H "Metadata-Flavor: Google")

PROJECT_ID=$(curl -fsS "${HEADERS[@]}" "${METADATA}/project/project-id")
EXTERNAL_IP=$(curl -fsS "${HEADERS[@]}" "${METADATA}/instance/network-interfaces/0/access-configs/0/external-ip")
NETWORK_URL=$(curl -fsS "${HEADERS[@]}" "${METADATA}/instance/network-interfaces/0/network")
NETWORK="${NETWORK_URL##*/}"
TAGS=$(curl -fsS "${HEADERS[@]}" "${METADATA}/instance/tags")

echo "project_id=${PROJECT_ID}"
echo "external_ip=${EXTERNAL_IP}"
echo "network=${NETWORK}"
echo "tags=${TAGS}"

TOKEN=$(curl -fsS "${HEADERS[@]}" "${METADATA}/instance/service-accounts/default/token" | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
curl -fsS \
  -H "Authorization: Bearer ${TOKEN}" \
  "https://compute.googleapis.com/compute/v1/projects/${PROJECT_ID}/global/firewalls" \
  | python3 -c '
import json, sys
data = json.load(sys.stdin)
for item in data.get("items", []):
    if item.get("direction", "INGRESS") != "INGRESS":
        continue
    allowed = item.get("allowed", [])
    if any("tcp" == rule.get("IPProtocol") and ("80" in rule.get("ports", []) or not rule.get("ports")) for rule in allowed):
        print(json.dumps({
            "name": item.get("name"),
            "priority": item.get("priority"),
            "sourceRanges": item.get("sourceRanges"),
            "targetTags": item.get("targetTags"),
            "disabled": item.get("disabled", False),
        }, ensure_ascii=False))
'
