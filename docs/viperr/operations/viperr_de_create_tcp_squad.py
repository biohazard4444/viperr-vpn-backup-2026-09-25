"""Create owner-only trial squad for the German TCP inbound."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key, 'Content-Type': 'application/json'}
name = 'VIPERR DE TCP Test'
inbound_uuid = '795e396e-7622-4f16-8a22-eab05e9fb342'
with urlopen(Request(base + '/api/internal-squads', headers=headers), timeout=15) as response:
    payload = json.load(response)['response']
squads = payload if isinstance(payload, list) else payload['internalSquads']
if any(s.get('name') == name for s in squads):
    raise SystemExit('Test squad already exists; refusing duplicate')
body = json.dumps({'name': name, 'inbounds': [inbound_uuid]}).encode()
with urlopen(Request(base + '/api/internal-squads', data=body, headers=headers, method='POST'), timeout=20) as response:
    squad = json.load(response)['response']
    print(json.dumps({'status': response.status, 'testSquadUuid': squad.get('uuid')}))
