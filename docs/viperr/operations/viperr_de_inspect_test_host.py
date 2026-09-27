"""Show only safe access-control metadata for the staged TCP host."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key}
with urlopen(Request(base + '/api/hosts', headers=headers), timeout=15) as response:
    payload = json.load(response)['response']
hosts = payload if isinstance(payload, list) else payload['hosts']
host = next(h for h in hosts if h['uuid'] == 'c1cd2661-cb66-4e07-90ab-22779e651c0d')
access = host.get('internalSquads') or {}
print(json.dumps({'disabled': host.get('isDisabled'), 'mode': access.get('mode'),
                  'squadUuids': [s['uuid'] if isinstance(s, dict) else s for s in access.get('squads', [])],
                  'nodeUuids': [n['uuid'] if isinstance(n, dict) else n for n in host.get('nodes', [])],
                  'port': host.get('port')}))
