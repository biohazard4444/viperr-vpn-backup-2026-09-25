"""Activate test Reality TCP/443 only on German Node."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key, 'Content-Type': 'application/json'}
node_uuid = '9b43a301-a5b3-4c53-bd7a-c33b53164218'
profile_uuid = 'b5138a25-4b3a-43d3-8dec-c8213e5b5b19'
hy2 = '4900ec2b-dac3-4db1-8a8c-353e7e1c78bc'
reality = '795e396e-7622-4f16-8a22-eab05e9fb342'
with urlopen(Request(base + '/api/nodes', headers=headers), timeout=15) as response:
    payload = json.load(response)['response']
nodes = payload if isinstance(payload, list) else payload['nodes']
node = next(n for n in nodes if n['uuid'] == node_uuid)
active = [i['uuid'] for i in node['configProfile']['activeInbounds']]
if node['name'] != 'VIPERR-DE01' or active != [hy2]:
    raise SystemExit('Unexpected DE Node inbounds; refusing activation')
body = json.dumps({'uuid': node_uuid, 'configProfile': {'activeConfigProfileUuid': profile_uuid, 'activeInbounds': [hy2, reality]}}).encode()
with urlopen(Request(base + '/api/nodes', data=body, headers=headers, method='PATCH'), timeout=30) as response:
    print(json.dumps({'status': response.status, 'deActivePorts': ['8443/udp', '443/tcp']}))
