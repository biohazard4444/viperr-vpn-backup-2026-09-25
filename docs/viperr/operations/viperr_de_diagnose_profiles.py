"""Print only structural metadata for owner Happ profiles; never print credentials."""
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
owners = [u for u in users if u.get('status') == 'ACTIVE' and u.get('telegramId') in admins
          and u.get('subscriptionUrl')]
if len(owners) != 1:
    raise SystemExit('Owner selection is ambiguous')
with urlopen(Request(owners[0]['subscriptionUrl'], headers={'User-Agent': 'Happ/2.0'}), timeout=20) as response:
    profiles = json.load(response)
rows = []
for profile in profiles:
    outbounds = []
    for outbound in profile.get('outbounds', []):
        if outbound.get('protocol') not in {'vless', 'hysteria', 'trojan'}:
            continue
        stream = outbound.get('streamSettings') or {}
        target = (outbound.get('settings') or {}).get('vnext') or []
        server = target[0] if target else {}
        users = server.get('users') or []
        user = users[0] if users else {}
        reality = stream.get('realitySettings') or {}
        tls = stream.get('tlsSettings') or {}
        outbounds.append({
            'tag': outbound.get('tag'),
            'protocol': outbound.get('protocol'),
            'address': server.get('address'),
            'port': server.get('port'),
            'flow': user.get('flow'),
            'encryption': user.get('encryption'),
            'network': stream.get('network') or stream.get('method'),
            'security': stream.get('security'),
            'fingerprint': reality.get('fingerprint') or tls.get('fingerprint'),
            'serverName': reality.get('serverName') or tls.get('serverName'),
            'realityPublicKeyPresent': bool(reality.get('publicKey')),
            'realityShortIdLength': len(reality.get('shortId') or ''),
            'tlsAllowInsecure': tls.get('allowInsecure'),
        })
    rows.append({'name': profile.get('remarks'), 'outbounds': outbounds,
                 'routingProxyTags': sorted({r.get('outboundTag') for r in
                    (profile.get('routing') or {}).get('rules', []) if r.get('outboundTag') != 'direct'})})
print(json.dumps(rows, ensure_ascii=False))
