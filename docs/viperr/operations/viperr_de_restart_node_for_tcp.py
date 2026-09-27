"""Restart only DE Node so its newly selected test inbound is applied."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key, 'Content-Type': 'application/json'}
uuid = '9b43a301-a5b3-4c53-bd7a-c33b53164218'
with urlopen(Request(base + '/api/nodes', headers=headers), timeout=15) as response:
    payload = json.load(response)['response']
nodes = payload if isinstance(payload, list) else payload['nodes']
node = next(n for n in nodes if n['uuid'] == uuid)
active = [i['uuid'] for i in node['configProfile']['activeInbounds']]
if node['name'] != 'VIPERR-DE01' or not node.get('isConnected') or active != ['4900ec2b-dac3-4db1-8a8c-353e7e1c78bc', '795e396e-7622-4f16-8a22-eab05e9fb342']:
    raise SystemExit('DE Node state changed; refusing targeted restart')
with urlopen(Request(base + f'/api/nodes/{uuid}/actions/restart', data=b'{"forceRestart":true}', headers=headers, method='POST'), timeout=30) as response:
    response.read()
    print(json.dumps({'status': response.status, 'target': 'VIPERR-DE01'}))
