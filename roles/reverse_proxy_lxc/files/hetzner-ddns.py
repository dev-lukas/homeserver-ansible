#!/usr/bin/env python3
"""Keep one Hetzner Cloud DNS A record pointed at this network's public IPv4.

Runs from a systemd timer. The API is only called when the address changed
(or once a day, to repair a record edited by hand).
"""
import ipaddress
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

CONFIG = Path("/etc/hetzner-ddns.json")
CREDENTIALS = Path("/etc/letsencrypt/hetzner-credentials.ini")
STATE = Path("/var/lib/hetzner-ddns/last_ip")
RECHECK_SECONDS = 24 * 3600


def public_ipv4(services):
    """Ask every echo service; they must agree on one public address."""
    seen = set()
    for url in services:
        try:
            with urllib.request.urlopen(url, timeout=10) as response:
                address = ipaddress.IPv4Address(response.read(64).decode().strip())
        except (OSError, ValueError):
            continue
        if address.is_global:
            seen.add(str(address))
    if len(seen) != 1:
        raise SystemExit(f"no single public IPv4 (answers: {sorted(seen) or 'none'})")
    return seen.pop()


def api(config, token, method, path, body=None):
    request = urllib.request.Request(
        f"{config['api_url']}/zones/{config['zone']}{path}",
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return 404, {}
        raise SystemExit(f"{method} {path}: HTTP {error.code} {error.read(300).decode(errors='replace')}")


def main():
    config = json.loads(CONFIG.read_text())
    address = public_ipv4(config["ip_services"])

    fresh = STATE.exists() and time.time() - STATE.stat().st_mtime < RECHECK_SECONDS
    if fresh and STATE.read_text().strip() == address:
        return

    match = re.search(r"^dns_hetzner_cloud_api_token\s*=\s*(\S+)", CREDENTIALS.read_text(), re.M)
    if not match:
        raise SystemExit(f"no API token in {CREDENTIALS}")
    token = match.group(1)

    record = f"/rrsets/{config['record']}/A"
    status, data = api(config, token, "GET", record)
    current = [r["value"] for r in data.get("rrset", {}).get("records", [])]
    if status == 404:
        body = {"name": config["record"], "type": "A", "ttl": config["ttl"], "records": [{"value": address}]}
        api(config, token, "POST", "/rrsets", body)
        print(f"created {config['record']}.{config['zone']} -> {address}")
    elif current != [address]:
        api(config, token, "POST", f"{record}/actions/set_records", {"records": [{"value": address}]})
        print(f"updated {config['record']}.{config['zone']}: {current} -> {address}")

    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(address + "\n")


if __name__ == "__main__":
    sys.exit(main())
