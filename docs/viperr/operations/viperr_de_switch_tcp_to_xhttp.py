"""Change only the owner's staged DE VLESS test inbound from RAW to XHTTP."""
import json
import os
import secrets
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
admins = {int(x.strip()) for x in os.environ.get('ADMIN_IDS', '').split(',') if x.strip()}
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key,
           'Content-Type': 'application/json'}
profile_id = 'b5138a25-4b3a-43d3-8dec-c8213e5b5b19'
node_id = '9b43a301-a5b3-4c53-bd7a-c33b53164218'
inbound_id = '795e396e-7622-4f16-8a22-eab05e9fb342'
host_id = 'c1cd2661-cb66-4e07-90ab-22779e651c0d'
test_squad = '76f9b626-e074-4a67-8eab-a7758eee2e47'
live_squad = 'bd9f0958-debb-42dc-9f03-bef594258cb3'
old_names = ['🇳🇱 Нидерланды', '🇩🇪 Германия', '🇩🇪 Германия TCP тест']

def get(path):
    with urlopen(Request(base + path, headers=headers), timeout=20) as response:
        return json.load(response)['response']

def ids(items):
    return [item['uuid'] if isinstance(item, dict) else item for item in items or []]

def sub_names(user):
    with urlopen(Request(user['subscriptionUrl'], headers={'User-Agent': 'Happ/2.0'}), timeout=20) as response:
        return [item.get('remarks') for item in json.load(response)]

# Guard the exact live state before editing the shared profile.
profiles_data = get('/api/config-profiles')
profiles = profiles_data.get('configProfiles', profiles_data if isinstance(profiles_data, list) else [])
profile = next(p for p in profiles if p.get('uuid') == profile_id)
config = profile['config']
if isinstance(config, str):
    config = json.loads(config)
matches = [i for i in config.get('inbounds', []) if i.get('tag') == 'VLESS_DE_TCP_REALITY_443']
if len(matches) != 1:
    raise SystemExit('Staged DE inbound is missing or duplicated')
inbound = matches[0]
stream = inbound.get('streamSettings') or {}
nodes_data = get('/api/nodes')
nodes = nodes_data if isinstance(nodes_data, list) else nodes_data.get('nodes', [])
node = next(n for n in nodes if n.get('uuid') == node_id)
active = ids((node.get('configProfile') or {}).get('activeInbounds', []))
if (node.get('name') != 'VIPERR-DE01' or not node.get('isConnected')
        or inbound.get('tag') != 'VLESS_DE_TCP_REALITY_443'
        or inbound.get('protocol') != 'vless' or inbound.get('port') != 443
        or inbound.get('listen') != '0.0.0.0' or stream.get('network') != 'raw'
        or stream.get('security') != 'reality'
        or active != ['4900ec2b-dac3-4db1-8a8c-353e7e1c78bc', inbound_id]):
    raise SystemExit('Live DE test state changed; refusing transport update')

hosts_data = get('/api/hosts')
hosts = hosts_data if isinstance(hosts_data, list) else hosts_data.get('hosts', [])
host = next(h for h in hosts if h.get('uuid') == host_id)
access = host.get('internalSquads') or {}
if (host.get('isDisabled') or host.get('remark') != '🇩🇪 Германия TCP тест'
        or host.get('address') != '193.5.64.108' or host.get('port') != 443
        or host.get('inbound', {}).get('configProfileInboundUuid') != inbound_id
        or access.get('mode') != 'ALLOW_ONLY' or ids(access.get('squads')) != [test_squad]
        or ids(host.get('nodes')) != [node_id]):
    raise SystemExit('Owner-only test Host guard failed')

users_data = get('/api/users?start=0&size=1000')
users = users_data if isinstance(users_data, list) else users_data.get('users', [])
owner_candidates = [u for u in users if u.get('status') == 'ACTIVE'
                    and u.get('telegramId') in admins and live_squad in ids(u.get('activeInternalSquads'))
                    and test_squad in ids(u.get('activeInternalSquads'))]
buyers = [u for u in users if u.get('status') == 'ACTIVE'
          and live_squad in ids(u.get('activeInternalSquads')) and u.get('telegramId') not in admins]
if len(owner_candidates) != 1 or not buyers:
    raise SystemExit('Owner or buyer sample is ambiguous')
owner = owner_candidates[0]
buyer = buyers[0]
if sub_names(owner) != old_names or sub_names(buyer) != old_names[:2]:
    raise SystemExit('Current subscription isolation differs from expected state')

# XHTTP auto is the Xray default. Explicit packet-up uses the documented mode
# with broad client/server compatibility and avoids a client auto-mode mismatch.
path = '/x/' + secrets.token_hex(12)
stream['network'] = 'xhttp'
stream.pop('rawSettings', None)
stream['xhttpSettings'] = {'path': path, 'mode': 'packet-up'}
body = json.dumps({'uuid': profile_id, 'config': config}).encode()
with urlopen(Request(base + '/api/config-profiles', data=body, headers=headers, method='PATCH'), timeout=30) as response:
    response.read()

# The Host path is an explicit client-side override; update it to match exactly.
host_patch = json.dumps({'uuid': host_id, 'path': path}).encode()
with urlopen(Request(base + '/api/hosts', data=host_patch, headers=headers, method='PATCH'), timeout=20) as response:
    response.read()

# Verify generated Happ JSON and prove buyer isolation before reporting success.
owner_after = sub_names(owner)
buyer_after = sub_names(buyer)
if owner_after != old_names or buyer_after != old_names[:2]:
    raise SystemExit('Subscription isolation changed unexpectedly')
with urlopen(Request(owner['subscriptionUrl'], headers={'User-Agent': 'Happ/2.0'}), timeout=20) as response:
    output = json.load(response)
test_profile = next(p for p in output if p.get('remarks') == old_names[2])
vless = next(o for o in test_profile.get('outbounds', []) if o.get('protocol') == 'vless')
out_stream = vless.get('streamSettings') or {}
out_reality = out_stream.get('realitySettings') or {}
out_xhttp = out_stream.get('xhttpSettings') or {}
if (out_stream.get('network') != 'xhttp' or out_stream.get('security') != 'reality'
        or out_xhttp.get('path') != path or out_xhttp.get('mode') != 'packet-up'
        or not out_reality.get('publicKey') or not out_reality.get('shortId')):
    raise SystemExit('Generated Happ XHTTP Reality config failed validation')
print(json.dumps({'ownerProfiles': owner_after, 'buyerSampleProfiles': buyer_after,
                  'protocol': 'VLESS', 'network': 'xhttp', 'security': 'reality',
                  'port': 443, 'mode': 'packet-up', 'pathMatched': True,
                  'realityParametersPresent': True}, ensure_ascii=False))
