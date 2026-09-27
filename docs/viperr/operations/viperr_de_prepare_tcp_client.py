"""Save an owner-only Happ TCP profile as a temporary local SOCKS client.

Run inside the production bot container. Never print subscription data.
"""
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
test_squad = '76f9b626-e074-4a67-8eab-a7758eee2e47'
def squads(user):
    return [s['uuid'] if isinstance(s, dict) else s for s in user.get('activeInternalSquads', [])]
owner = [u for u in users if u.get('status') == 'ACTIVE' and u.get('telegramId') in admins
         and live_squad in squads(u) and test_squad in squads(u)]
if len(owner) != 1:
    raise SystemExit('Owner-only subscription invariant failed')
with urlopen(Request(owner[0]['subscriptionUrl'], headers={'User-Agent': 'Happ/2.0'}), timeout=20) as response:
    profiles = json.load(response)
if [p.get('remarks') for p in profiles] != ['🇳🇱 Нидерланды', '🇩🇪 Германия', '🇩🇪 Германия TCP тест']:
    raise SystemExit('Unexpected owner subscription profiles')
config = profiles[2]
if not isinstance(config, dict) or not any(
    o.get('protocol') == 'vless' and any(
        v.get('address') == '193.5.64.108' and v.get('port') == 443
        for v in o.get('settings', {}).get('vnext', []))
    for o in config.get('outbounds', [])):
    raise SystemExit('DE TCP/443 outbound missing')
config['inbounds'] = [{'tag': 'viperr-local-test', 'listen': '127.0.0.1', 'port': 18083,
                       'protocol': 'socks', 'settings': {'udp': False}}]
config['log'] = {'loglevel': 'warning'}
path = '/tmp/viperr-de-tcp-client.json'
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, 'w', encoding='utf-8') as output:
    json.dump(config, output, ensure_ascii=False)
print('test_client_saved=true')
