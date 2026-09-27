"""Add only the Telegram admin's existing panel user to test squad."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
admins = {int(x.strip()) for x in os.environ.get('ADMIN_IDS', '').split(',') if x.strip()}
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key, 'Content-Type': 'application/json'}
live = 'bd9f0958-debb-42dc-9f03-bef594258cb3'
test = '76f9b626-e074-4a67-8eab-a7758eee2e47'
with urlopen(Request(base + '/api/users?start=0&size=1000', headers=headers), timeout=20) as response:
    payload = json.load(response)['response']
users = payload if isinstance(payload, list) else payload['users']
def squads(user):
    return [s['uuid'] if isinstance(s, dict) else s for s in user.get('activeInternalSquads', [])]
matches = [u for u in users if u.get('status') == 'ACTIVE' and u.get('telegramId') in admins and live in squads(u)]
if len(matches) != 1:
    raise SystemExit('Owner user is ambiguous; refusing test assignment')
owner = matches[0]
current = squads(owner)
if test in current:
    raise SystemExit('Owner already in test squad; refusing duplicate patch')
with urlopen(Request(base + '/api/internal-squads', headers=headers), timeout=15) as response:
    group_payload = json.load(response)['response']
groups = group_payload if isinstance(group_payload, list) else group_payload['internalSquads']
group = next(g for g in groups if g['uuid'] == test)
group_inbounds = [i['uuid'] if isinstance(i, dict) else i for i in group['inbounds']]
if group['name'] != 'VIPERR DE TCP Test' or group_inbounds != ['795e396e-7622-4f16-8a22-eab05e9fb342']:
    raise SystemExit('Test group changed; refusing assignment')
body = json.dumps({'id': owner['id'], 'activeInternalSquads': current + [test]}).encode()
with urlopen(Request(base + '/api/users', data=body, headers=headers, method='PATCH'), timeout=20) as response:
    response.read()
    print(json.dumps({'status': response.status, 'ownerAssigned': True, 'otherUsersTouched': 0}))
