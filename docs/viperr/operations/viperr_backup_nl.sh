#!/bin/bash
set -euo pipefail
umask 077
stamp=$(date -u +%Y%m%dT%H%M%SZ)
dir="/root/viperr-backups/de-transport-${stamp}"
install -d -m 700 "$dir"
docker exec remnawave-db sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$dir/remnawave.dump"
docker exec -i remnawave-db pg_restore -l < "$dir/remnawave.dump" >/dev/null
chmod 600 "$dir/remnawave.dump"
sha256sum "$dir/remnawave.dump" > "$dir/SHA256SUMS"
chmod 600 "$dir/SHA256SUMS"
printf 'backup=%s dump_bytes=%s verified=pg_restore-list\n' "$dir" "$(stat -c %s "$dir/remnawave.dump")"
exit 0
