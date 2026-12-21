# Pairing Matter devices

Matter devices live in the IoT VLAN (192.168.48.0/24). Home Assistant has a
second interface there (`haos_iot_ip`), the Thread border router is the
SLZB-06Mg26U at 192.168.48.11 (network `IoTThread`, channel 25).

Pairing runs through the Home Assistant Companion app. The phone must reach
the new device directly, so it has to be on **IoTWLAN** while pairing. From
MeinWLAN the app fails with "keine Verbindung zum Thread-Netzwerk möglich".

On IoTWLAN the phone has no internet and cannot reach Home Assistant. Two
UniFi firewall policies open that up for the phone only. Both are **disabled**
by default; switch them on for a pairing session and off again afterwards.

| UniFi policy | Allows | Needed for |
|--------------|--------|------------|
| `Pairing phone to internet` | phone (by MAC) → internet | Google Play Services checks the device certificate online |
| `Pairing phone to reverse proxy` | phone (by MAC) → 192.168.47.12 tcp/443 | the app hands the device over to Home Assistant |

`Pairing phone to internet` must stay ordered above `IoT to internet block rest`.

The phone has a fixed address on IoTWLAN (`pairing_phone_iot_ip` in
`inventory/group_vars/proxmox/network.yml`). That address is admitted by the
reverse proxy (`reverse_proxy_internal_only_subnets`: nginx allowlist + LXC 103
firewall). This part is always in place; only the UniFi policies gate it.

The match is a MAC address, which another IoT device could copy. That is why
the proxy policy stays off outside pairing sessions.

## Steps

1. UniFi → Firewall policies: enable both `Pairing phone …` policies.
2. Phone: join IoTWLAN.
3. Factory-reset the device so it is in pairing mode
   (IKEA drivers and remotes: hold the system button for about 10 seconds).
4. Companion app → Settings → Devices & services → Add Matter device → scan the QR code.
5. If it fails, reset the device and try once more.
6. Phone back to MeinWLAN, disable both policies.

## Not managed by this repo

The UniFi policies, the phone's fixed IP and the SLZB-06 port profile
(native IoT) are set in UniFi by hand. A new phone needs its IoTWLAN MAC in
both policies and the fixed IP `pairing_phone_iot_ip`.
