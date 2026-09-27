"""Stage disabled German TCP Host scoped exclusively to owner test squad."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key, 'Content-Type': 'application/json'}
remark = '🇩🇪 Германия TCP тест'
node = '9b43a301-a5b3-4c53-bd7a-c33b53164218'
profile = 'b5138a25-4b3a-43d3-8dec-c8213e5b5b19'
inbound = '795e396e-7622-4f16-8a22-eab05e9fb342'
squad = '76f9b626-e074-4a67-8eab-a7758eee2e47'
with urlopen(Request(base + '/api/hosts', headers=headers), timeout=15) as response:
    payload = json.load(response)['response']
hosts = payload if isinstance(payload, list) else payload['hosts']
if any(h.get('remark') == remark for h in hosts):
    raise SystemExit('TCP test host already exists; refusing duplicate')
body = {
    'inbound': {'configProfileUuid': profile, 'configProfileInboundUuid': inbound},
    'remark': remark,
    'address': '193.5.64.108',
    'port': 443,
    'sni': 'www.cloudflare.com',
    'fingerprint': 'ios',
    'isDisabled': True,
    'nodes': [node],
    'internalSquads': {'mode': 'ALLOW_ONLY', 'squads': [squad]},
}
with urlopen(Request(base + '/api/hosts', data=json.dumps(body).encode(), headers=headers, method='POST'), timeout=20) as response:
    host = json.load(response)['response']
    print(json.dumps({'status': response.status, 'testHostUuid': host.get('uuid'), 'disabled': host.get('isDisabled')}))
