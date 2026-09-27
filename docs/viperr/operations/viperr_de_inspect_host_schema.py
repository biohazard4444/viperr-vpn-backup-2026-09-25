"""Print selected test Host fields only, omitting any credential values."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key}
with urlopen(Request(base + '/api/hosts', headers=headers), timeout=20) as response:
    payload = json.load(response)['response']
hosts = payload if isinstance(payload, list) else payload['hosts']
host = next(h for h in hosts if h.get('uuid') == 'c1cd2661-cb66-4e07-90ab-22779e651c0d')
safe = {k: host.get(k) for k in (
    'uuid', 'remark', 'isDisabled', 'address', 'port', 'sni', 'fingerprint',
    'flow', 'network', 'security', 'path', 'serviceName', 'alpn', 'xhttpSettings',
    'tlsSettings', 'realitySettings', 'transportProtocol'
) if k in host}
inbound = host.get('inbound') or {}
safe['inbound'] = {k: inbound.get(k) for k in (
    'configProfileUuid', 'configProfileInboundUuid', 'tag', 'type', 'protocol'
) if k in inbound}
print(json.dumps({'hostKeys': sorted(host.keys()), 'safeHost': safe}, ensure_ascii=False))
