#!/usr/bin/env python3
import datetime
import hashlib
import hmac
import json
import urllib.error
import urllib.request

IMDS = "http://169.254.169.254/latest"
REGION = "ap-southeast-2"
SERVICE = "lightsail"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def imds_request(path, token=None, method="GET"):
    headers = {}
    if token:
        headers["X-aws-ec2-metadata-token"] = token
    request = urllib.request.Request(f"{IMDS}/{path}", method=method, headers=headers)
    with opener.open(request, timeout=10) as response:
        return response.read()


def imds_get(path):
    return imds_request(path, token=token)


# IMDSv2 token request with an explicit TTL.
token_request = urllib.request.Request(
    f"{IMDS}/api/token",
    method="PUT",
    headers={"X-aws-ec2-metadata-token-ttl-seconds": "21600"},
)
with opener.open(token_request, timeout=10) as response:
    token = response.read().decode()

identity = json.loads(imds_get("dynamic/instance-identity/document"))
public_ip = imds_get("meta-data/public-ipv4").decode().strip()
role_name = imds_get("meta-data/iam/security-credentials/").decode().strip()
credentials = json.loads(imds_get(f"meta-data/iam/security-credentials/{role_name}"))


def sign(key, message):
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).digest()


def lightsail(action, payload):
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    now = datetime.datetime.now(datetime.timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")
    host = f"{SERVICE}.{REGION}.amazonaws.com"
    target = f"Lightsail_20161128.{action}"

    header_pairs = {
        "content-type": "application/x-amz-json-1.1",
        "host": host,
        "x-amz-date": amz_date,
        "x-amz-security-token": credentials["Token"],
        "x-amz-target": target,
    }
    canonical_headers = "".join(
        f"{name}:{header_pairs[name].strip()}\n" for name in sorted(header_pairs)
    )
    signed_headers = ";".join(sorted(header_pairs))
    payload_hash = hashlib.sha256(body).hexdigest()
    canonical_request = "\n".join(
        [
            "POST",
            "/",
            "",
            canonical_headers,
            signed_headers,
            payload_hash,
        ]
    )
    credential_scope = f"{date_stamp}/{REGION}/{SERVICE}/aws4_request"
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            credential_scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )
    k_date = sign(("AWS4" + credentials["SecretAccessKey"]).encode("utf-8"), date_stamp)
    k_region = sign(k_date, REGION)
    k_service = sign(k_region, SERVICE)
    k_signing = sign(k_service, "aws4_request")
    signature = hmac.new(
        k_signing, string_to_sign.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    authorization = (
        "AWS4-HMAC-SHA256 "
        f"Credential={credentials['AccessKeyId']}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )

    headers = {
        "Authorization": authorization,
        "Content-Type": "application/x-amz-json-1.1",
        "Host": host,
        "X-Amz-Date": amz_date,
        "X-Amz-Security-Token": credentials["Token"],
        "X-Amz-Target": target,
    }
    request = urllib.request.Request(
        f"https://{host}/", data=body, method="POST", headers=headers
    )
    try:
        with opener.open(request, timeout=20) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Lightsail {action} failed: HTTP {error.code}: {detail}") from error


instances = lightsail("GetInstances", {}).get("instances", [])
instance_name = None
for instance in instances:
    if instance.get("publicIpAddress") == public_ip:
        instance_name = instance["name"]
        break

if not instance_name:
    candidates = [
        instance
        for instance in instances
        if instance.get("location", {}).get("availabilityZone")
        == identity.get("availabilityZone")
    ]
    if len(candidates) == 1:
        instance_name = candidates[0]["name"]

if not instance_name:
    raise RuntimeError(
        f"Could not match Lightsail instance for public IP {public_ip} in {identity.get('availabilityZone')}"
    )

print(f"instance_name={instance_name}")
print(f"public_ip={public_ip}")
print(f"region={REGION}")

result = lightsail(
    "OpenInstancePublicPorts",
    {
        "instanceName": instance_name,
        "portInfos": [{"fromPort": 80, "toPort": 80, "protocol": "tcp"}],
    },
)
print(json.dumps(result, ensure_ascii=False))

states = lightsail("GetInstancePortStates", {"instanceName": instance_name})
print(json.dumps(states, ensure_ascii=False))
