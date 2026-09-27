#!/bin/bash
set -euo pipefail
umask 077
stamp=$(date -u +%Y%m%dT%H%M%SZ)
dir="/root/viperr-backups/de-transport-${stamp}"
install -d -m 700 "$dir"
cp -p /opt/remnanode/compose.yaml "$dir/compose.yaml"
cp -p /opt/remnanode/.env "$dir/node.env"
ufw status numbered > "$dir/ufw-status.txt"
chmod 600 "$dir"/*
sha256sum "$dir/compose.yaml" "$dir/node.env" "$dir/ufw-status.txt" > "$dir/SHA256SUMS"
chmod 600 "$dir/SHA256SUMS"
printf 'backup=%s files=compose,env,firewall verified=sha256\n' "$dir"
exit 0
