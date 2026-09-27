"""Expose Germany TCP trial only on owner's existing Happ subscription."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
admins = {int(x.strip()) for x in os.environ.get('ADMIN_IDS', '').split(',') if x.strip()}
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key, 'Content-Type': 'application/json'}
host_uuid = 'c1cd2661-cb66-4e07-90ab-22779e651c0d'
test_squad = '76f9b626-e074-4a67-8eab-a7758eee2e47'
live_squad = 'bd9f0958-debb-42dc-9f03-bef594258cb3'
test_name = '🇩🇪 Германия TCP тест'
baseline = ['🇳🇱 Нидерланды', '🇩🇪 Германия']
def get(path):
    with urlopen(Request(base + path, headers=headers), timeout=20) as response:
        return json.load(response)['response']
def patch_host(disabled):
    body = json.dumps({'uuid': host_uuid, 'isDisabled': disabled}).encode()
    with urlopen(Request(base + '/api/hosts', data=body, headers=headers, method='PATCH'), timeout=20) as response:
        response.read()
        return response.status
def ids(values):
    return [item['uuid'] if isinstance(item, dict) else item for item in values]
def names(user):
    with urlopen(Request(user['subscriptionUrl'], headers={'User-Agent': 'Happ/2.0'}), timeout=20) as response:
        return [item.get('remarks') for item in json.load(response)]
hosts_data = get('/api/hosts')
hosts = hosts_data if isinstance(hosts_data, list) else hosts_data['hosts']
host = next(h for h in hosts if h['uuid'] == host_uuid)
access = host.get('internalSquads') or {}
if (not host.get('isDisabled') or access.get('mode') != 'ALLOW_ONLY'
        or ids(access.get('squads', [])) != [test_squad]
        or ids(host.get('nodes', [])) != ['9b43a301-a5b3-4c53-bd7a-c33b53164218']
        or host.get('port') != 443):
    raise SystemExit('Staged Host access control changed; refusing enable')
users_data = get('/api/users?start=0&size=1000')
users = users_data if isinstance(users_data, list) else users_data['users']
test_members = [u for u in users if test_squad in ids(u.get('activeInternalSquads', []))]
if len(test_members) != 1 or test_members[0].get('telegramId') not in admins:
    raise SystemExit('Test squad is not owner-only; refusing enable')
owner = test_members[0]
if live_squad not in ids(owner.get('activeInternalSquads', [])) or owner.get('status') != 'ACTIVE':
    raise SystemExit('Owner does not have the active subscription')
buyers = [u for u in users if u.get('status') == 'ACTIVE' and live_squad in ids(u.get('activeInternalSquads', [])) and u.get('telegramId') not in admins]
if not buyers or names(buyers[0]) != baseline or names(owner) != baseline:
    raise SystemExit('Baseline subscription comparison failed')
status = patch_host(False)
try:
    owner_names = names(owner)
    buyer_names = names(buyers[0])
    if owner_names != baseline + [test_name] or buyer_names != baseline:
        raise ValueError('Subscription isolation failed')
except Exception:
    patch_host(True)
    raise
print(json.dumps({'status': status, 'ownerProfiles': owner_names, 'buyerSampleProfiles': buyer_names}, ensure_ascii=False))
