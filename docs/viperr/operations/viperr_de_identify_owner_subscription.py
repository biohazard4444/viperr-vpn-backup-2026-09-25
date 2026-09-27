"""Identify the owner's current panel user without printing account details."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
admin_ids = {int(x.strip()) for x in os.environ.get('ADMIN_IDS', '').split(',') if x.strip()}
if not admin_ids:
    raise SystemExit('No Telegram admin IDs configured')
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key}
with urlopen(Request(base + '/api/users?start=0&size=1000', headers=headers), timeout=20) as response:
    payload = json.load(response)['response']
users = payload if isinstance(payload, list) else payload['users']
live_squad = 'bd9f0958-debb-42dc-9f03-bef594258cb3'
def squad_ids(user):
    return [s['uuid'] if isinstance(s, dict) else s for s in user.get('activeInternalSquads', [])]
candidates = [u for u in users if u.get('telegramId') in admin_ids and u.get('status') == 'ACTIVE' and live_squad in squad_ids(u)]
buyers = [u for u in users if u.get('status') == 'ACTIVE' and live_squad in squad_ids(u) and u.get('telegramId') not in admin_ids]
print(json.dumps({'ownerCurrentSubscriptionCandidates': len(candidates), 'buyerSampleAvailable': bool(buyers)}))
if len(candidates) != 1 or not buyers:
    raise SystemExit('Owner-only test cannot be staged safely')
