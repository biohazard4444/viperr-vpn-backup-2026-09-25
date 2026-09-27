"""Summarize node connection and active transports without secrets."""
import json
import os
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key}
with urlopen(Request(base + '/api/nodes', headers=headers), timeout=15) as response:
    payload = json.load(response)['response']
nodes = payload if isinstance(payload, list) else payload['nodes']
selected = [n for n in nodes if n.get('name') in {'VIPERR-NL01', 'VIPERR-DE01'}]
rows = [{'name': n['name'], 'connected': n.get('isConnected'),
         'activeInbounds': [i.get('tag') for i in (n.get('configProfile') or {}).get('activeInbounds', [])]}
        for n in selected]
print(json.dumps(rows))
assert len(rows) == 2 and all(row['connected'] for row in rows)
