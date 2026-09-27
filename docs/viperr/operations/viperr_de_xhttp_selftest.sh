#!/usr/bin/env bash
set -euo pipefail
umask 077

bot=remnawave_bot
node=viperr-node
bot_config=/tmp/viperr-de-xhttp-client.json
node_config=/tmp/viperr-de-xhttp-client.json
node_log=/tmp/viperr-de-xhttp-client.log
pid=

cleanup() {
  if [[ -n "$pid" ]]; then
    docker exec "$node" sh -c "kill '$pid' 2>/dev/null || true" >/dev/null 2>&1 || true
  fi
  docker exec "$node" rm -f "$node_config" "$node_log" >/dev/null 2>&1 || true
  docker exec "$bot" rm -f "$bot_config" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker exec "$bot" cat "$bot_config" | docker exec -i "$node" sh -c "umask 077; cat > '$node_config'"
if ! docker exec "$node" rw-core run -test -config "$node_config" >/dev/null 2>&1; then
  echo 'client_config_valid=false'
  exit 1
fi
echo 'client_config_valid=true'

pid=$(docker exec "$node" sh -c "rw-core run -config '$node_config' > '$node_log' 2>&1 & echo \$!")
sleep 4
if ! docker exec "$node" sh -c "kill -0 '$pid' 2>/dev/null"; then
  if docker exec "$node" grep -qi 'xhttp' "$node_log"; then
    echo 'client_start_error=xhttp'
  elif docker exec "$node" grep -Eqi 'reality|tls' "$node_log"; then
    echo 'client_start_error=reality_or_tls'
  else
    echo 'client_start_error=other'
  fi
  exit 1
fi

if ! egress=$(curl --fail --silent --show-error --max-time 25 \
    --socks5-hostname 127.0.0.1:18183 https://api.ipify.org); then
  echo 'proxy_request_ok=false'
  if docker exec "$node" grep -qi 'xhttp' "$node_log"; then
    echo 'client_error_class=xhttp'
  elif docker exec "$node" grep -Eqi 'reality|tls' "$node_log"; then
    echo 'client_error_class=reality_or_tls'
  elif docker exec "$node" grep -Eqi 'timeout|handshake|connection refused' "$node_log"; then
    echo 'client_error_class=network_or_handshake'
  else
    echo 'client_error_class=other'
  fi
  exit 1
fi
status=$(curl --silent --show-error --max-time 25 \
  --socks5-hostname 127.0.0.1:18183 --output /dev/null --write-out '%{http_code}' \
  https://example.com)
printf 'proxy_request_ok=true de_egress_matches=%s example_http_status=%s\n' \
  "$( [[ "$egress" == '193.5.64.108' ]] && echo true || echo false )" "$status"
[[ "$egress" == '193.5.64.108' && "$status" == 200 ]]
exit 0
