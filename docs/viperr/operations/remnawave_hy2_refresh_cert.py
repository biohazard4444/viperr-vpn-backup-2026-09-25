"""Sync renewed Caddy TLS material into the managed Hysteria inbound."""

import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

base = os.environ["REMNAWAVE_API_URL"].rstrip("/")
key = os.environ["REMNAWAVE_API_KEY"]
headers = {"Authorization": f"Bearer {key}", "X-Api-Key": key, "Content-Type": "application/json"}
profile_uuid = "b5138a25-4b3a-43d3-8dec-c8213e5b5b19"
cert = Path("/tmp/viperr-hy2-renew-cert.crt").read_text().splitlines()
private_key = Path("/tmp/viperr-hy2-renew-cert.key").read_text().splitlines()
if not cert or not private_key:
    raise SystemExit("Certificate material missing")
with urlopen(Request(base + "/api/config-profiles", headers=headers), timeout=15) as response:
    profiles = json.load(response)["response"]["configProfiles"]
profile = next(p for p in profiles if p.get("uuid") == profile_uuid)
config = profile["config"]
if isinstance(config, str):
    config = json.loads(config)
expected = {"HYSTERIA2_UDP_TEST": 443, "HYSTERIA2_DE_8443": 8443}
inbounds = [item for item in config.get("inbounds", []) if item.get("tag") in expected]
if len(inbounds) != len(expected) or {item.get("tag") for item in inbounds} != set(expected):
    raise SystemExit("Managed Hysteria inbounds missing or duplicated")
changed = False
for inbound in inbounds:
    if (inbound.get("listen"), inbound.get("port")) != ("0.0.0.0", expected[inbound["tag"]]):
        raise SystemExit("Managed Hysteria listen address or port changed")
    certificates = inbound["streamSettings"]["tlsSettings"]["certificates"]
    if len(certificates) != 1:
        raise SystemExit("Unexpected number of Hysteria certificates")
    existing = certificates[0]
    if existing.get("certificate") != cert or existing.get("key") != private_key:
        certificates[0] = {"certificate": cert, "key": private_key}
        changed = True
if not changed:
    print("hy2_cert_unchanged")
    raise SystemExit(0)
request = Request(
    base + "/api/config-profiles",
    data=json.dumps({"uuid": profile_uuid, "config": config}).encode(),
    headers=headers,
    method="PATCH",
)
with urlopen(request, timeout=30) as response:
    response.read()
    print("hy2_cert_updated", response.status)
