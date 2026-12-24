#!/usr/bin/env bash
# Switches the game server VM on and off as the website says (vote, admin area,
# or nobody played for days). Without a clear answer everything stays as it is.
# Config comes from /etc/gameserver-power.env.
set -euo pipefail

: "${URL:?}" "${TOKEN:?}" "${VMID:?}"

# The header comes from a pipe, so the token never shows up in the process list.
answer=$(curl -fsS --max-time 20 -H @<(printf 'Authorization: Bearer %s\n' "$TOKEN") "$URL") || exit 0
wanted=$(jq -r '.on' <<< "$answer" 2>/dev/null) || exit 0

# A backup or another task is using the VM; the next run is a minute away.
if qm config "$VMID" | grep -q '^lock:'; then
  exit 0
fi
status=$(qm status "$VMID" | awk '{print $2}')

if [[ $wanted == true && $status == stopped ]]; then
  echo "Switching the game server on"
  qm start "$VMID"
elif [[ $wanted == false && $status == running ]]; then
  echo "Saving the game and switching the game server off"
  # Should this fail, the shutdown itself still saves the game.
  qm guest exec "$VMID" --timeout 900 -- /usr/local/bin/gamectl standby || true
  qm shutdown "$VMID" --timeout 420
fi
