"""Stage disabled Germany host in the existing VIPERR subscription."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key, 'Content-Type': 'application/json'}
node_uuid = '9b43a301-a5b3-4c53-bd7a-c33b53164218'
profile_uuid = 'b5138a25-4b3a-43d3-8dec-c8213e5b5b19'
inbound_uuid = '4900ec2b-dac3-4db1-8a8c-353e7e1c78bc'
squad_uuid = 'bd9f0958-debb-42dc-9f03-bef594258cb3'
remark = '🇩🇪 Германия'
with urlopen(Request(base + '/api/hosts', headers=headers), timeout=15) as response:
    payload = json.load(response)['response']
hosts = payload if isinstance(payload, list) else payload['hosts']
if any(h.get('remark') == remark or (h.get('address') == '193.5.64.108' and h.get('port') == 8443) for h in hosts):
    raise SystemExit('German host already exists; refusing duplicate')
body = {
    'inbound': {'configProfileUuid': profile_uuid, 'configProfileInboundUuid': inbound_uuid},
    'remark': remark,
    'address': '193.5.64.108',
    'port': 8443,
    'sni': 'viperrvpn.duckdns.org',
    'isDisabled': True,
    'nodes': [node_uuid],
    'internalSquads': {'mode': 'ALLOW_ONLY', 'squads': [squad_uuid]},
}
with urlopen(Request(base + '/api/hosts', data=json.dumps(body).encode(), headers=headers, method='POST'), timeout=20) as response:
    host = json.load(response)['response']
    print(json.dumps({'status': response.status, 'hostUuid': host.get('uuid'), 'disabled': host.get('isDisabled')}))
