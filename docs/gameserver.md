# Community game server

VM 109 in the Gameserver VLAN (192.168.50.2) runs one community game at a time.
The games are recipes in the `firephenix-gameserver-catalog` repo; this repo owns
the VM, its firewall, the tunnel and the backups.

```
player -> VPS (firephenix.de) == WireGuard ==> VM 109 -> game container
```

The VM dials the VPS, so no port is open at home and nobody sees the home IP. The
game still sees the player's real address, so bans work. The Proxmox firewall
gives the VM internet access and nothing else on the home network.

## Daily use (on the VM)

```bash
gamectl status                     # all games, the active one marked with *
gamectl start terraria             # save and stop the current game, start another
gamectl stop                       # save and stop; stays off until the next start
gamectl console whitelist add Bob  # one line to the game's console
gamectl backup                     # save now
gamectl restore terraria <file>    # go back; the replaced files are kept
```

If the new game does not start, the previous one comes back. Worlds stay in
`/srv/games/<game>/data` when you switch away.

## Connection to the website

`gameagent` asks firephenix.de every 5 seconds which game to run and who is on the
Minecraft whitelist, and sends players the code that links their account. The
website cannot reach the VM on its own.

- A vote or the admin area decides the game. A game started by hand with `gamectl
  start` is switched back; choose it in the admin area instead.
- `gamectl stop` keeps the server off until somebody runs `gamectl start`.
- Minecraft names added by hand stay on the whitelist.
- Log: `journalctl -u gameagent`. To play without the website: `systemctl stop
  gameagent`.

The login is the Proton Pass item `gameserver-website` (`agent_token`), shared with
firephenix-server-ansible. The backend must know it before the VM does.

## Backups

- Nightly, and at every switch, to `/srv/backups` on the VM: the last 7 per game,
  skipped if nothing changed.
- Weekly, the whole VM to `/mediapool/gameserver-backups`: the last 4.

## Changing games

Change the catalogue, then run `ansible-playbook playbooks/proxmox.yml --tags
gameserver` from the controller. It installs the state of the catalogue checkout
next to this repo and restarts the active game only if its definition changed.

## First installation

Done on 2026-12-23:

- **UniFi:** the Gameserver network has its own zone "Gameserver". Allowed are only
  the internet and SSH from the dev VM (.18) and Proxmox (.10) to 192.168.50.2;
  the gateway itself, the home network and all other VLANs are blocked.
- **Keys:** Proton Pass item `gameserver-tunnel` (vault `Server`, folder
  `homeserver`) with `vm_private_key`, `vm_public_key`, `vps_private_key` and
  `vps_public_key`.

Still to do:

1. **VPS:** `ansible-playbook playbooks/gameserver.yml` in firephenix-server-ansible.
2. **VM:** `ansible-playbook playbooks/proxmox.yml --tags gameserver` here.
3. **DNS:** a name for players with only an IPv4 (A) record to the VPS, because the
   tunnel carries no IPv6.
