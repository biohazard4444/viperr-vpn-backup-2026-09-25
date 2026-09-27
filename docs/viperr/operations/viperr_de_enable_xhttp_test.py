"""Re-open the owner-only DE XHTTP test after the control-plane migration."""
import json
import os
import sys
from urllib.request import Request, urlopen

if sys.argv[1:] != ['--control-plane-migrated']:
    raise SystemExit('After migration only: pass --control-plane-migrated to confirm the control plane moved')

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
admins = {int(x.strip()) for x in os.environ.get('ADMIN_IDS', '').split(',') if x.strip()}
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key,
           'Content-Type': 'application/json'}
profile_id = 'b5138a25-4b3a-43d3-8dec-c8213e5b5b19'
node_id = '9b43a301-a5b3-4c53-bd7a-c33b53164218'
inbound_id = '795e396e-7622-4f16-8a22-eab05e9fb342'
hy2_inbound_id = '4900ec2b-dac3-4db1-8a8c-353e7e1c78bc'
host_id = 'c1cd2661-cb66-4e07-90ab-22779e651c0d'
test_squad = '76f9b626-e074-4a67-8eab-a7758eee2e47'
live_squad = 'bd9f0958-debb-42dc-9f03-bef594258cb3'
baseline = ['🇳🇱 Нидерланды', '🇩🇪 Германия']
test_name = '🇩🇪 Германия XHTTP тест'


def get(path):
    with urlopen(Request(base + path, headers=headers), timeout=20) as response:
        return json.load(response)['response']


def ids(items):
    return [item['uuid'] if isinstance(item, dict) else item for item in items or []]


def rows(payload, key_name):
    return payload if isinstance(payload, list) else payload.get(key_name, [])


def subscription_names(user):
    with urlopen(Request(user['subscriptionUrl'],
                        headers={'User-Agent': 'Happ/2.0'}), timeout=20) as response:
        return [item.get('remarks') for item in json.load(response)]


hosts = rows(get('/api/hosts'), 'hosts')
matches = [item for item in hosts if item.get('uuid') == host_id]
if len(matches) != 1:
    raise SystemExit('Expected one staged DE Host; refusing to enable')
host = matches[0]
access = host.get('internalSquads') or {}
if (not host.get('isDisabled') or host.get('remark') != test_name
        or host.get('address') != '193.5.64.108' or host.get('port') != 443
        or host.get('inbound', {}).get('configProfileInboundUuid') != inbound_id
        or access.get('mode') != 'ALLOW_ONLY'
        or ids(access.get('squads')) != [test_squad]
        or ids(host.get('nodes')) != [node_id]):
    raise SystemExit('Host identity or owner-only access changed; refusing to enable')

profiles_data = get('/api/config-profiles')
profiles = rows(profiles_data, 'configProfiles')
matches = [item for item in profiles if item.get('uuid') == profile_id]
if len(matches) != 1:
    raise SystemExit('Expected one DE config profile; refusing to enable')
config = matches[0]['config']
if isinstance(config, str):
    config = json.loads(config)
inbounds = [item for item in config.get('inbounds', []) if item.get('tag') == 'VLESS_DE_TCP_REALITY_443']
if len(inbounds) != 1:
    raise SystemExit('Expected one staged DE inbound; refusing to enable')
inbound = inbounds[0]
stream = inbound.get('streamSettings') or {}
if (inbound.get('protocol') != 'vless' or inbound.get('port') != 443
        or stream.get('network') != 'xhttp' or stream.get('security') != 'reality'
        or (stream.get('xhttpSettings') or {}).get('mode') != 'packet-up'):
    raise SystemExit('DE inbound is no longer XHTTP Reality packet-up; refusing to enable')

nodes = rows(get('/api/nodes'), 'nodes')
matches = [item for item in nodes if item.get('uuid') == node_id]
if len(matches) != 1 or not matches[0].get('isConnected'):
    raise SystemExit('DE Node is missing or disconnected; refusing to enable')
active = ids((matches[0].get('configProfile') or {}).get('activeInbounds', []))
if active != [hy2_inbound_id, inbound_id]:
    raise SystemExit('DE active inbound set changed; refusing to enable')

users = rows(get('/api/users?start=0&size=1000'), 'users')
owners = [user for user in users if user.get('status') == 'ACTIVE'
          and user.get('telegramId') in admins
          and live_squad in ids(user.get('activeInternalSquads'))
          and test_squad in ids(user.get('activeInternalSquads'))]
buyers = [user for user in users if user.get('status') == 'ACTIVE'
          and live_squad in ids(user.get('activeInternalSquads'))
          and user.get('telegramId') not in admins]
if len(owners) != 1 or not buyers:
    raise SystemExit('Owner or buyer sample is ambiguous; refusing to enable')
owner, buyer = owners[0], buyers[0]
if (subscription_names(owner) != baseline or subscription_names(buyer) != baseline):
    raise SystemExit('Owner/buyer baseline differs; refusing to enable')

body = json.dumps({'uuid': host_id, 'isDisabled': False}).encode()
with urlopen(Request(base + '/api/hosts', data=body, headers=headers,
                     method='PATCH'), timeout=20) as response:
    response.read()

try:
    owner_after = subscription_names(owner)
    buyer_after = subscription_names(buyer)
    if owner_after != baseline + [test_name] or buyer_after != baseline:
        raise ValueError('Owner/buyer profile isolation check failed')
    print(json.dumps({'ownerProfiles': owner_after,
                      'buyerSampleProfiles': buyer_after}, ensure_ascii=False))
except Exception:
    # Restore the hidden state if subscription generation did not match.
    rollback = json.dumps({'uuid': host_id, 'isDisabled': True}).encode()
    with urlopen(Request(base + '/api/hosts', data=rollback, headers=headers,
                         method='PATCH'), timeout=20) as response:
        response.read()
    raise
