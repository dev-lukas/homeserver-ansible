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

## Backups

- Nightly, and at every switch, to `/srv/backups` on the VM: the last 7 per game,
  skipped if nothing changed.
- Weekly, the whole VM to `/mediapool/gameserver-backups`: the last 4.

## Changing games

Change the catalogue, then run `ansible-playbook playbooks/proxmox.yml --tags
gameserver` from the controller. It installs the state of the catalogue checkout
next to this repo and restarts the active game only if its definition changed.

## First installation

1. **UniFi:** the Gameserver network is in the zone "Internal" together with the
   home network, so nothing separates them yet. Give it its own zone and allow
   only: dev VM (.18) and Proxmox (.10) to 192.168.50.2 tcp/22, and the zone to
   the internet. Block the rest, including the gateway. The switch port of the
   Proxmox host must carry VLAN 50.
2. **Keys:** two WireGuard key pairs. Proton Pass item `gameserver-tunnel` in the
   vault `Server` with `vm_private_key`, `vps_public_key` and, for the VPS,
   `vps_private_key`, `vm_public_key`.
3. **VPS** (`firephenix-server-ansible`, not written yet): WireGuard on udp/51820
   with 10.109.0.1, forward each game port to 10.109.0.2 without changing the
   player's address, and drop everything the VM starts towards the VPS.
4. Run the playbook with `--tags gameserver`.
