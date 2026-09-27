"""Write the owner's generated XHTTP profile as a protected temporary client config."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
admins = {int(x.strip()) for x in os.environ.get('ADMIN_IDS', '').split(',') if x.strip()}
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key}
live_squad = 'bd9f0958-debb-42dc-9f03-bef594258cb3'
test_squad = '76f9b626-e074-4a67-8eab-a7758eee2e47'
with urlopen(Request(base + '/api/users?start=0&size=1000', headers=headers), timeout=20) as response:
    payload = json.load(response)['response']
users = payload if isinstance(payload, list) else payload['users']
def squads(user):
    return [s['uuid'] if isinstance(s, dict) else s for s in user.get('activeInternalSquads', [])]
owners = [u for u in users if u.get('status') == 'ACTIVE' and u.get('telegramId') in admins
          and live_squad in squads(u) and test_squad in squads(u)]
if len(owners) != 1:
    raise SystemExit('Owner-only subscription invariant failed')
with urlopen(Request(owners[0]['subscriptionUrl'], headers={'User-Agent': 'Happ/2.0'}), timeout=20) as response:
    profiles = json.load(response)
if [p.get('remarks') for p in profiles] != [
        '🇳🇱 Нидерланды', '🇩🇪 Германия', '🇩🇪 Германия XHTTP тест']:
    raise SystemExit('Unexpected owner subscription profiles')
config = profiles[2]
vless = [o for o in config.get('outbounds', []) if o.get('protocol') == 'vless']
if len(vless) != 1:
    raise SystemExit('Expected exactly one VLESS outbound')
stream = vless[0].get('streamSettings') or {}
if stream.get('network') != 'xhttp' or stream.get('security') != 'reality':
    raise SystemExit('Owner profile is not XHTTP Reality')
xhttp = stream.get('xhttpSettings') or {}
reality = stream.get('realitySettings') or {}
server = ((vless[0].get('settings') or {}).get('vnext') or [{}])[0]
if (server.get('address') != '193.5.64.108' or server.get('port') != 443
        or xhttp.get('mode') != 'packet-up' or not xhttp.get('path')
        or not reality.get('publicKey') or not reality.get('shortId')):
    raise SystemExit('Generated owner profile failed structural validation')
config['inbounds'] = [{'tag': 'viperr-local-xhttp-test', 'listen': '127.0.0.1',
                       'port': 18183, 'protocol': 'socks', 'settings': {'udp': False}}]
config['log'] = {'loglevel': 'warning'}
path = '/tmp/viperr-de-xhttp-client.json'
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, 'w', encoding='utf-8') as output:
    json.dump(config, output, ensure_ascii=False)
print(json.dumps({'testClientSaved': True, 'network': 'xhttp',
                  'security': 'reality', 'mode': xhttp['mode'],
                  'vlessFlowPresent': bool(((server.get('users') or [{}])[0]).get('flow'))}))
