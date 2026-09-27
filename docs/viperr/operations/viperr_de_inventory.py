"""Read only safe Remnawave inbound metadata for DE transport planning."""
import json
import os
import subprocess
from urllib.request import Request, urlopen

base = os.environ['REMNAWAVE_API_URL'].rstrip('/')
key = os.environ['REMNAWAVE_API_KEY']
headers = {'Authorization': f'Bearer {key}', 'X-Api-Key': key}
with urlopen(Request(base + '/api/config-profiles', headers=headers), timeout=20) as response:
    profiles = json.load(response)['response']['configProfiles']
profile = next(p for p in profiles if p['uuid'] == 'b5138a25-4b3a-43d3-8dec-c8213e5b5b19')
config = profile['config']
if isinstance(config, str):
    config = json.loads(config)
rows = []
for inbound in config.get('inbounds', []):
    stream = inbound.get('streamSettings') or {}
    tls = stream.get('tlsSettings') or {}
    reality = stream.get('realitySettings') or {}
    certs = tls.get('certificates') or []
    expiry = None
    if certs:
        pem = '\n'.join(certs[0].get('certificate') or []) + '\n'
        result = subprocess.run(['openssl', 'x509', '-noout', '-enddate'],
                                input=pem, text=True, capture_output=True)
        expiry = result.stdout.strip() if result.returncode == 0 else 'unreadable'
    rows.append({
        'tag': inbound.get('tag'), 'port': inbound.get('port'),
        'listen': inbound.get('listen'), 'protocol': inbound.get('protocol'),
        'network': stream.get('network') or stream.get('method'),
        'security': stream.get('security'),
        'settingsKeys': sorted((inbound.get('settings') or {}).keys()),
        'sniffingEnabled': (inbound.get('sniffing') or {}).get('enabled'),
        'certificateCount': len(certs), 'certificateExpiry': expiry,
        'tlsKeys': sorted(tls.keys()), 'tlsAlpn': tls.get('alpn'),
        'realityServerNames': reality.get('serverNames'),
    })
print(json.dumps(rows, ensure_ascii=False))
