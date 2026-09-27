"""Enable the verified German Hysteria2 host in the current subscription."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key, 'Content-Type': 'application/json'}
uuid = '0b8b1c01-07d9-4e91-a5ce-4f1c1534dbde'
with urlopen(Request(base + '/api/hosts', headers=headers), timeout=15) as response:
    payload = json.load(response)['response']
hosts = payload if isinstance(payload, list) else payload['hosts']
host = next(h for h in hosts if h['uuid'] == uuid)
inbound = host.get('inbound') or {}
if (not host.get('isDisabled') or host.get('address') != '193.5.64.108'
        or host.get('port') != 8443 or inbound.get('configProfileInboundUuid') != '4900ec2b-dac3-4db1-8a8c-353e7e1c78bc'):
    raise SystemExit('Staged German host changed; refusing enable')
body = json.dumps({'uuid': uuid, 'isDisabled': False}).encode()
with urlopen(Request(base + '/api/hosts', data=body, headers=headers, method='PATCH'), timeout=20) as response:
    print(json.dumps({'status': response.status, 'hostUuid': uuid}))
