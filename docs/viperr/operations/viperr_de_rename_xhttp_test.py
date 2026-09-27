"""Rename the already isolated owner-only test Host and verify subscriptions."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
admins = {int(x.strip()) for x in os.environ.get('ADMIN_IDS', '').split(',') if x.strip()}
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key,
           'Content-Type': 'application/json'}
host_id = 'c1cd2661-cb66-4e07-90ab-22779e651c0d'
inbound_id = '795e396e-7622-4f16-8a22-eab05e9fb342'
node_id = '9b43a301-a5b3-4c53-bd7a-c33b53164218'
test_squad = '76f9b626-e074-4a67-8eab-a7758eee2e47'
live_squad = 'bd9f0958-debb-42dc-9f03-bef594258cb3'
old_name = '🇩🇪 Германия TCP тест'
new_name = '🇩🇪 Германия XHTTP тест'

def get(path):
    with urlopen(Request(base + path, headers=headers), timeout=20) as response:
        return json.load(response)['response']

def ids(items):
    return [item['uuid'] if isinstance(item, dict) else item for item in items or []]

def names(user):
    with urlopen(Request(user['subscriptionUrl'], headers={'User-Agent': 'Happ/2.0'}), timeout=20) as response:
        return [p.get('remarks') for p in json.load(response)]

hosts_data = get('/api/hosts')
hosts = hosts_data if isinstance(hosts_data, list) else hosts_data.get('hosts', [])
host = next(h for h in hosts if h.get('uuid') == host_id)
access = host.get('internalSquads') or {}
if (host.get('remark') != old_name or host.get('isDisabled')
        or host.get('address') != '193.5.64.108' or host.get('port') != 443
        or host.get('inbound', {}).get('configProfileInboundUuid') != inbound_id
        or access.get('mode') != 'ALLOW_ONLY' or ids(access.get('squads')) != [test_squad]
        or ids(host.get('nodes')) != [node_id] or host.get('path') is None):
    raise SystemExit('Owner-only XHTTP Host changed; refusing rename')

profiles_data = get('/api/config-profiles')
profiles = profiles_data.get('configProfiles', [])
profile = next(p for p in profiles if p.get('uuid') == 'b5138a25-4b3a-43d3-8dec-c8213e5b5b19')
config = profile['config']
if isinstance(config, str):
    config = json.loads(config)
inbound = next(i for i in config.get('inbounds', []) if i.get('tag') == 'VLESS_DE_TCP_REALITY_443')
stream = inbound.get('streamSettings') or {}
if (inbound.get('port') != 443 or stream.get('network') != 'xhttp'
        or stream.get('security') != 'reality'
        or (stream.get('xhttpSettings') or {}).get('mode') != 'packet-up'):
    raise SystemExit('XHTTP Reality config changed; refusing rename')

users_data = get('/api/users?start=0&size=1000')
users = users_data if isinstance(users_data, list) else users_data.get('users', [])
owners = [u for u in users if u.get('status') == 'ACTIVE' and u.get('telegramId') in admins
          and live_squad in ids(u.get('activeInternalSquads')) and test_squad in ids(u.get('activeInternalSquads'))]
buyers = [u for u in users if u.get('status') == 'ACTIVE'
          and live_squad in ids(u.get('activeInternalSquads')) and u.get('telegramId') not in admins]
if len(owners) != 1 or not buyers or names(owners[0]) != [
        '🇳🇱 Нидерланды', '🇩🇪 Германия', old_name] or names(buyers[0]) != [
        '🇳🇱 Нидерланды', '🇩🇪 Германия']:
    raise SystemExit('Subscription isolation check failed')

body = json.dumps({'uuid': host_id, 'remark': new_name}).encode()
with urlopen(Request(base + '/api/hosts', data=body, headers=headers, method='PATCH'), timeout=20) as response:
    response.read()
owner_names = names(owners[0])
buyer_names = names(buyers[0])
if owner_names != ['🇳🇱 Нидерланды', '🇩🇪 Германия', new_name] or buyer_names != [
        '🇳🇱 Нидерланды', '🇩🇪 Германия']:
    raise SystemExit('Post-rename subscription isolation check failed')
print(json.dumps({'ownerProfiles': owner_names, 'buyerSampleProfiles': buyer_names}, ensure_ascii=False))
