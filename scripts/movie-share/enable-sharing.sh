#!/usr/bin/env bash
# One bounded administrative step; does not change the tailnet operator or other ports.
set -euo pipefail
if [[ $(id -u) != 0 ]]; then
  echo 'Run: sudo bash /home/sunny/movie-share/enable-sharing.sh' >&2
  exit 1
fi
socket=/home/sunny/movie-share/state/socket/player.sock
curl --fail --silent --unix-socket "$socket" --output /dev/null http://localhost/watch/
status=$(curl --silent --output /dev/null --write-out '%{http_code}' http://127.0.0.1:8891/movie-shares/)
[[ "$status" == 401 ]] || { echo 'Private manager did not require login; refusing activation.' >&2; exit 1; }
tailscale serve status --json | python3 -c '
import json,sys
s=json.load(sys.stdin)
for port in ("10000",):
 if port in s.get("TCP",{}):
  web=s.get("Web",{}).get("homeserver.tail7acae5.ts.net:"+port,{})
  if web.get("Handlers",{}).get("/",{}).get("Proxy")!="unix:/home/sunny/movie-share/state/socket/player.sock":
   raise SystemExit("Port 10000 already belongs to another service; activation stopped")
'
umask 077
backup=/home/sunny/movie-share/state/tailscale-before-sharing.json
if [[ ! -e "$backup" ]]; then tailscale serve status --json > "$backup"; fi
tailscale serve --bg --https=443 --set-path=/movie-shares http://127.0.0.1:8891
tailscale funnel --bg --https=10000 unix:/home/sunny/movie-share/state/socket/player.sock
echo 'Private manager: https://homeserver.tail7acae5.ts.net/movie-shares/'
echo 'Public player: https://homeserver.tail7acae5.ts.net:10000/watch/'
tailscale funnel status
