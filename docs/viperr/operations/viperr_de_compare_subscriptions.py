"""Compare existing owner and buyer Happ URLs without printing either URL."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
admins = {int(x.strip()) for x in os.environ.get('ADMIN_IDS', '').split(',') if x.strip()}
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key}
with urlopen(Request(base + '/api/users?start=0&size=1000', headers=headers), timeout=20) as response:
    payload = json.load(response)['response']
users = payload if isinstance(payload, list) else payload['users']
live_squad = 'bd9f0958-debb-42dc-9f03-bef594258cb3'
def in_live_squad(user):
    return live_squad in [s['uuid'] if isinstance(s, dict) else s for s in user.get('activeInternalSquads', [])]
owner = [u for u in users if u.get('status') == 'ACTIVE' and u.get('telegramId') in admins and in_live_squad(u)]
buyers = [u for u in users if u.get('status') == 'ACTIVE' and u.get('telegramId') not in admins and in_live_squad(u)]
if len(owner) != 1 or not buyers:
    raise SystemExit('Cannot safely identify owner and buyer sample')
def names(user):
    with urlopen(Request(user['subscriptionUrl'], headers={'User-Agent': 'Happ/2.0'}), timeout=20) as response:
        return [item.get('remarks') for item in json.load(response)]
buyer_names = names(buyers[0])
owner_names = names(owner[0])
print(json.dumps({'ownerProfiles': owner_names, 'buyerSampleProfiles': buyer_names}, ensure_ascii=False))
if buyer_names != ['🇳🇱 Нидерланды', '🇩🇪 Германия']:
    raise SystemExit('Buyer subscription changed unexpectedly')
