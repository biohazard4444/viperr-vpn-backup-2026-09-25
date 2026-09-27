"""Clone the existing Reality inbound onto DE TCP/443, inactive on NL."""
import copy
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key, 'Content-Type': 'application/json'}
profile_uuid = 'b5138a25-4b3a-43d3-8dec-c8213e5b5b19'
with urlopen(Request(base + '/api/config-profiles', headers=headers), timeout=15) as response:
    profiles = json.load(response)['response']['configProfiles']
profile = next(p for p in profiles if p['uuid'] == profile_uuid)
config = profile['config']
if isinstance(config, str):
    config = json.loads(config)
inbounds = config['inbounds']
tag = 'VLESS_DE_TCP_REALITY_443'
if any(i.get('tag') == tag for i in inbounds):
    raise SystemExit('DE TCP inbound already exists; refusing duplicate')
source = [i for i in inbounds if i.get('tag') == 'VLESS_TCP_REALITY']
if len(source) != 1 or (source[0].get('listen'), source[0].get('port')) != ('127.0.0.1', 8443):
    raise SystemExit('NL Reality source changed; refusing clone')
new = copy.deepcopy(source[0])
new.pop('uuid', None)
new['tag'] = tag
new['listen'] = '0.0.0.0'
new['port'] = 443
inbounds.append(new)
body = json.dumps({'uuid': profile_uuid, 'config': config}).encode()
with urlopen(Request(base + '/api/config-profiles', data=body, headers=headers, method='PATCH'), timeout=30) as response:
    result = json.load(response)['response']
    print(json.dumps({'status': response.status, 'deTcpInboundUuid': next((i['uuid'] for i in result['inbounds'] if i['tag'] == tag), None)}))
