"""Verify public Happ JSON without printing subscription URL or credentials."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key}
with urlopen(Request(base + '/api/users?start=0&size=100', headers=headers), timeout=15) as response:
    payload = json.load(response)['response']
users = payload if isinstance(payload, list) else payload['users']
user = next(u for u in users if u.get('status') == 'ACTIVE' and u.get('subscriptionUrl'))
with urlopen(Request(user['subscriptionUrl'], headers={'User-Agent': 'Happ/2.0'}), timeout=20) as response:
    profiles = json.load(response)
names = [p.get('remarks') for p in profiles]
rows = []
for profile in profiles:
    body = json.dumps(profile, ensure_ascii=False)
    rows.append({'name': profile.get('remarks'),
                 'netherlandsAddress': '160.119.71.70' in body,
                 'germanyAddress': '193.5.64.108' in body,
                 'port8443': '8443' in body,
                 'port443': '443' in body,
                 'hysteriaCount': sum(o.get('protocol') == 'hysteria' for o in profile.get('outbounds', [])),
                 'vlessCount': sum(o.get('protocol') == 'vless' for o in profile.get('outbounds', []))})
print(json.dumps({'profileCount': len(profiles), 'profiles': rows}, ensure_ascii=False))
assert names == ['🇳🇱 Нидерланды', '🇩🇪 Германия']
assert rows[0]['netherlandsAddress'] and rows[0]['port443'] and rows[0]['hysteriaCount'] == 1
assert rows[1]['germanyAddress'] and rows[1]['port8443'] and rows[1]['hysteriaCount'] == 1
assert all(row['vlessCount'] == 0 for row in rows)
