"""Add Germany's UDP/8443 inbound to the managed profile without enabling it on NL."""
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
if any(i.get('tag') == 'HYSTERIA2_DE_8443' for i in inbounds):
    raise SystemExit('DE inbound already exists; refusing duplicate')
source = [i for i in inbounds if i.get('tag') == 'HYSTERIA2_UDP_TEST']
if len(source) != 1 or (source[0].get('listen'), source[0].get('port')) != ('0.0.0.0', 443):
    raise SystemExit('NL Hysteria inbound changed; refusing update')
new = copy.deepcopy(source[0])
new.pop('uuid', None)
new['tag'] = 'HYSTERIA2_DE_8443'
new['port'] = 8443
inbounds.append(new)
body = json.dumps({'uuid': profile_uuid, 'config': config}).encode()
with urlopen(Request(base + '/api/config-profiles', data=body, headers=headers, method='PATCH'), timeout=30) as response:
    result = json.load(response)['response']
    status = response.status
print(json.dumps({'status': status, 'deInboundUuid': next((i['uuid'] for i in result['inbounds'] if i['tag'] == new['tag']), None), 'inboundCount': len(result['inbounds'])}))
