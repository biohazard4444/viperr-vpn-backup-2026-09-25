"""Count only inbound DE test packets for a short mobile retest; print no IPs."""
import json
import subprocess
import time

start = time.time()
cmd = [
    'timeout', '100', 'tcpdump', '-Q', 'in', '-n', '-l', '-tt', '-q',
    '-i', 'enp0s3',
    '(tcp dst port 443 and (tcp[13] & 2 != 0)) or (udp dst port 8443)',
]
counts = {}
with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                      text=True, bufsize=1) as process:
    for line in process.stdout:
        try:
            when = float(line.split(' ', 1)[0])
        except (ValueError, IndexError):
            continue
        bucket = str(int((when - start) // 10) * 10)
        kind = 'tcp443_syn' if 'Flags [S]' in line else 'udp8443'
        counts.setdefault(bucket, {'tcp443_syn': 0, 'udp8443': 0})[kind] += 1
print(json.dumps({'durationSeconds': round(time.time() - start), 'tenSecondBuckets': counts}))
