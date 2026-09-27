"""Give existing subscribers credentials on DE inbound; no Host is public yet."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key, 'Content-Type': 'application/json'}
squad_uuid = 'bd9f0958-debb-42dc-9f03-bef594258cb3'
de = '4900ec2b-dac3-4db1-8a8c-353e7e1c78bc'
with urlopen(Request(base + '/api/internal-squads', headers=headers), timeout=15) as response:
    payload = json.load(response)['response']
squads = payload if isinstance(payload, list) else payload['internalSquads']
squad = next(s for s in squads if s['uuid'] == squad_uuid)
actual = [i['uuid'] if isinstance(i, dict) else i for i in squad['inbounds']]
if actual != ['16130fb7-95aa-4b68-9e7f-e38ea5bcdf83']:
    raise SystemExit('Squad inbound set changed; refusing update')
body = json.dumps({'uuid': squad_uuid, 'inbounds': actual + [de]}).encode()
with urlopen(Request(base + '/api/internal-squads', data=body, headers=headers, method='PATCH'), timeout=30) as response:
    print(json.dumps({'status': response.status, 'squadInboundCount': len(actual) + 1}))
