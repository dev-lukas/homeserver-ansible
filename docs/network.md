# Network layout

UniFi (UCG Fiber, `192.168.47.1`) since 2026-12-07. Four networks; every one
hands out AdGuard (`192.168.47.11`) as DHCP DNS.

| Network    | VLAN | Subnet            | SSID       | Firewall zone | DHCP pool   |
|------------|------|-------------------|------------|---------------|-------------|
| Default    | –    | `192.168.47.0/24` | `MeinWLAN` | Internal      | `.100–.254` |
| IoT        | 48   | `192.168.48.0/24` | `IoTWLAN`  | IoT           | `.100–.254` |
| Guest      | 49   | `192.168.49.0/24` | `DeinWLAN` | Hotspot       | `.6–.254`   |
| Gameserver | 50   | `192.168.50.0/24` | –          | Internal      | `.6–.254`   |

Both planned networks follow the same rule: `.1` gateway, `.2–.9` UniFi gear,
fixed addresses below `.100` ordered by importance, DHCP pool from `.100`.

## Default (`192.168.47.0/24`)

Source of truth: `inventory/group_vars/proxmox/network.yml`. Guests carry
static addresses in their Proxmox config, not DHCP reservations.

| Address     | Host                                        |
|-------------|---------------------------------------------|
| `.10`       | Proxmox                                     |
| `.11`       | AdGuard (LXC 100)                           |
| `.12`       | Reverse proxy (LXC 103)                     |
| `.13`       | Home Assistant (VM 101)                     |
| `.14`       | Registry (LXC 106)                          |
| `.15`       | local-services (LXC 102)                    |
| `.16`       | Jellyfin (LXC 105)                          |
| `.17`       | media-services (LXC 104)                    |
| `.18`       | Dev VM (VM 107)                             |
| `.19`       | CI runner (VM 108)                          |
| `.20–.39`   | spare for future VMs/LXCs                   |
| `.40–.49`   | backup and other physical infra (PBS `.40`) |

## IoT (`192.168.48.0/24`)

Addresses are DHCP reservations in UniFi (client → Fixed IP), keyed by MAC.

| Range       | Use                                              |
|-------------|--------------------------------------------------|
| `.10–.19`   | radios and bridges other devices depend on       |
| `.20–.39`   | ESPHome devices (firmware built from our repo)   |
| `.40–.59`   | vendor appliances (cloud or local-API firmware)  |
| `.60–.99`   | spare                                            |

| Address | Device                         | MAC                 |
|---------|--------------------------------|---------------------|
| `.10`   | Home Assistant Connect ZWA-2   | `20:f8:3b:0e:24:70` |
| `.20`   | Mi Desk Lamp 1S, lamp 1        | `04:cf:8c:21:35:95` |
| `.21`   | Mi Desk Lamp 1S, lamp 2        | `64:90:c1:94:e2:21` |
| `.22`   | Levoit Vital 100S              | `dc:06:75:18:c6:30` |
| `.40`   | Midea washer (not moved yet)   |                     |

Home Assistant stores these addresses in its ESPHome entries and in the
Z-Wave JS device path (`esphome://192.168.48.10:6053`). It does not follow an
address change by itself; use each integration's Reconfigure.

### Isolation

IoT has its own firewall zone. Nothing passes between it and the Internal
zone except the policies below; replies are allowed automatically.

| Policy                     | From             | To                 | Ports          | Why                                   |
|----------------------------|------------------|--------------------|----------------|---------------------------------------|
| HA to IoT ESPHome API      | `192.168.47.13`  | IoT                | TCP 6053       | ESPHome API, incl. Z-Wave proxy       |
| Dev VM to IoT ESPHome OTA  | `192.168.47.18`  | IoT                | TCP 3232, 6053 | OTA flashing and logs                 |
| IoT to AdGuard DNS         | IoT              | `192.168.47.11`    | TCP/UDP 53     | DNS                                   |

A new IoT device that Home Assistant reaches on another port needs its own
policy (the Midea washer: TCP 6444 from `192.168.47.13`). UniFi's defaults
still let IoT reach the gateway itself and the internet.

## Not isolated yet

Gameserver shares the Internal zone with Default, so it can reach the whole
main LAN.
