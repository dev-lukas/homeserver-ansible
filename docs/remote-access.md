# Remote access (Home Assistant, Immich, registry)

Two nginx listeners on the reverse proxy (LXC 103):

| Listener | Reachable from | Serves | Protection |
|----------|----------------|--------|------------|
| `:443` (+ `:80` redirect) | LAN + WireGuard VPN | every backend | source subnet (pve firewall + nginx) |
| `:8443` | internet (UniFi forwards WAN tcp/443 here) | backends with an `external:` block | GeoIP DE, CrowdSec, client certificate |

A name without an `external:` block does not exist on `:8443`; the TLS
handshake is rejected. Port 80 is not forwarded (certificates use DNS-01).

## DNS

- `gateway.lukas-roth.dev` — A record, follows the WAN IPv4. Updated by
  `hetzner-ddns.timer` in the proxy LXC (every 2 min, API call only on change).
- `ha`, `photos`, `registry` — CNAME to `gateway`, created by the role for
  every external backend.
- everything else — wildcard `*.lukas-roth.dev → 192.168.47.12`.
- At home AdGuard rewrites `ha`, `photos`, `registry` to `192.168.47.12`, so
  LAN/VPN clients use `:443` and are never asked for a certificate. A new
  external backend needs its rewrite added in AdGuard (not managed here).

## Client certificates

`scripts/mtls.sh` keeps a private CA and issues one certificate per device.
Files land in `~/.local/share/homeserver-mtls`; store `ca.key` and the `.p12`
bundles in Proton Pass and delete them locally. The repo only holds the CA
certificate and fingerprints (`inventory/group_vars/proxmox/mtls.yml`).

Add a device:

1. Restore `ca.key` + `ca.crt` from Proton Pass into `~/.local/share/homeserver-mtls`.
2. `scripts/mtls.sh issue <name>`, then `scripts/mtls.sh show`.
3. Add the fingerprint to `reverse_proxy_mtls_clients` and the name to the
   backend's `external.clients` (phones: `reverse_proxy_mtls_phone_clients`).
4. `ansible-playbook playbooks/proxmox.yml --tags reverse_proxy`.

Revoke a device (lost phone): delete its line from `reverse_proxy_mtls_clients`
and from the client lists, then run the same playbook. No CA key needed.

Certificates are valid for three years; `scripts/mtls.sh show` prints expiry.

### Android (ColorOS)

Copy the `.p12` to the phone, then:

- **Home Assistant app** uses the system store: Settings → Security &
  privacy → More security → Credential storage → Install certificates from
  storage → *VPN & app user certificate*. The app asks which certificate to
  use the first time it connects from outside.
- **Immich app**: login screen → settings (gear) → Advanced → SSL client
  certificate → pick the certificate installed above (current versions offer
  the system store; importing the `.p12` into the app also works).

Delete the `.p12` from the phone afterwards.

Both apps keep using `https://ha.lukas-roth.dev` / `https://photos.lukas-roth.dev`.
If the import is refused, re-export with legacy encryption:
`openssl pkcs12 -legacy -export -inkey <name>.key -in <name>.crt -certfile ca.crt -out <name>.p12`.

### Registry

Off-site, only the FirePhenix VPS may pull: source-IP allowlist
(`firephenix_vps_sources`), client certificate `firephenix-vps` (installed by
firephenix-server-ansible into `/etc/docker/certs.d/`), plus the usual login.

## Abroad

The external listener only answers German addresses. Elsewhere, connect the
UniFi WireGuard VPN first; it is not geo-blocked and lands on `:443`.

## Checks

```bash
ansible-playbook playbooks/reverse_proxy_verify.yml
# from outside, without a certificate -> 403
curl -s -o /dev/null -w '%{http_code}\n' https://ha.lukas-roth.dev/
# inside the proxy LXC
journalctl -u hetzner-ddns.service -n 5
tail /var/log/nginx/homeassistant-external.access.log   # shows client_dn
```
