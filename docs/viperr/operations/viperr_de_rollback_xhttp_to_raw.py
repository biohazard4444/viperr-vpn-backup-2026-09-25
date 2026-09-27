"""Restore the owner-only DE test inbound to its prior VLESS RAW + REALITY form."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key,
           'Content-Type': 'application/json'}
profile_id = 'b5138a25-4b3a-43d3-8dec-c8213e5b5b19'
host_id = 'c1cd2661-cb66-4e07-90ab-22779e651c0d'
tag = 'VLESS_DE_TCP_REALITY_443'

def get(path):
    with urlopen(Request(base + path, headers=headers), timeout=20) as response:
        return json.load(response)['response']

profiles_data = get('/api/config-profiles')
profile = next(p for p in profiles_data['configProfiles'] if p.get('uuid') == profile_id)
config = profile['config']
if isinstance(config, str):
    config = json.loads(config)
inbounds = [i for i in config.get('inbounds', []) if i.get('tag') == tag]
if len(inbounds) != 1:
    raise SystemExit('DE test inbound is missing or duplicated')
stream = inbounds[0].get('streamSettings') or {}
if (inbounds[0].get('protocol') != 'vless' or inbounds[0].get('port') != 443
        or stream.get('network') != 'xhttp' or stream.get('security') != 'reality'):
    raise SystemExit('Current inbound is not the expected XHTTP Reality test')
stream['network'] = 'raw'
stream.pop('xhttpSettings', None)
body = json.dumps({'uuid': profile_id, 'config': config}).encode()
with urlopen(Request(base + '/api/config-profiles', data=body, headers=headers, method='PATCH'), timeout=30) as response:
    response.read()

hosts_data = get('/api/hosts')
hosts = hosts_data if isinstance(hosts_data, list) else hosts_data['hosts']
host = next(h for h in hosts if h.get('uuid') == host_id)
if (host.get('remark') != '🇩🇪 Германия XHTTP тест'
        or host.get('inbound', {}).get('configProfileInboundUuid') != '795e396e-7622-4f16-8a22-eab05e9fb342'):
    raise SystemExit('Test Host changed; refusing to rename it')
body = json.dumps({'uuid': host_id, 'remark': '🇩🇪 Германия TCP тест', 'path': None}).encode()
with urlopen(Request(base + '/api/hosts', data=body, headers=headers, method='PATCH'), timeout=20) as response:
    response.read()
print(json.dumps({'restored': 'VLESS RAW + REALITY', 'port': 443,
                  'ownerOnlyHost': True}, ensure_ascii=False))
