#!/usr/bin/env python3
"""Daily SMART check of all SATA/NVMe drives.

Mails root when a new problem appears and pushes a summary to the Homepage API.
"""
import argparse
import json
import os
import socket
import subprocess
import sys
from datetime import datetime

STATE_PATH = "/var/lib/smart-health/state.json"
SSH_KEY = "/root/.ssh/id_rsa"
WEAR_LIMIT = 90  # percent of rated endurance used

# Counters that must not rise above the drive's baseline. True: these exist on
# healthy used drives, so the first reading is the baseline instead of zero.
ATA_COUNTERS = {
    5: ("reallocated sectors", True),
    184: ("end-to-end errors", False),
    187: ("uncorrectable errors", False),
    197: ("pending sectors", False),
    198: ("offline uncorrectable sectors", False),
    199: ("SATA CRC errors (cable?)", True),
}
MEDIA_ERRORS = "media errors"
FAILED, UNREADABLE, MISSING = "SMART self-assessment FAILED", "SMART not readable", "drive missing"

# cron's PATH has no sbin.
os.environ["PATH"] = os.environ.get("PATH", "/usr/bin:/bin") + ":/usr/sbin:/sbin"


def run_text(*cmd):
    # smartctl's exit code is a bitmask of findings, so a non-zero one is normal.
    # A dying drive can hang it; that must not stop the mail.
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout
    except subprocess.TimeoutExpired:
        return ""


def run_json(*cmd):
    try:
        return json.loads(run_text(*cmd))
    except ValueError:
        return {}


def list_drives():
    devices = run_json("lsblk", "-dJo", "NAME,TRAN,SERIAL,MODEL").get("blockdevices", [])
    drives = [d for d in devices if d["tran"] in ("sata", "sas", "nvme")]
    if not drives:
        sys.exit("smart-health: lsblk lists no drives")
    return drives


def read_counters(data):
    counters = {}
    for attr in data.get("ata_smart_attributes", {}).get("table", []):
        if attr["id"] in ATA_COUNTERS:
            counters[ATA_COUNTERS[attr["id"]][0]] = attr["raw"]["value"]
    nvme = data.get("nvme_smart_health_information_log", {})
    if "media_errors" in nvme:
        counters[MEDIA_ERRORS] = nvme["media_errors"]
    return counters


def first_baseline(counters):
    keep = {label for label, from_first in ATA_COUNTERS.values() if from_first}
    return {label: value if label in keep else 0 for label, value in counters.items()}


def percent_used(data):
    if "endurance_used" in data:
        return data["endurance_used"]["current_percent"]
    for attr in data.get("ata_smart_attributes", {}).get("table", []):
        if attr["name"] == "Percent_Lifetime_Remain":
            return 100 - attr["value"]
    return None


def find_problems(data, counters, baseline):
    if "smart_status" not in data:
        return [UNREADABLE]
    problems = []
    if not data["smart_status"]["passed"]:
        problems.append(FAILED)
    for attr in data.get("ata_smart_attributes", {}).get("table", []):
        if attr.get("when_failed") == "now":
            problems.append(f"{attr['name']} below threshold")
    warning = data.get("nvme_smart_health_information_log", {}).get("critical_warning", 0)
    if warning:
        problems.append(f"NVMe critical warning 0x{warning:02x}")
    for label, value in counters.items():
        base = baseline.get(label, 0)
        if value > base:
            problems.append(f"{value} {label}" + (f" (was {base})" if base else ""))
    used = percent_used(data)
    if used is not None and used >= WEAR_LIMIT:
        problems.append(f"{used}% worn")
    return problems


def load_state():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"drives": {}, "problems": []}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, STATE_PATH)


def send_mail(problems):
    names = ", ".join(sorted({p["name"] for p in problems}))
    lines = ["The daily SMART check found:", ""]
    lines += [f"  {p['name']} ({p['model']}, serial {p['serial']}): {p['text']}" for p in problems]
    lines += [
        "",
        "Once this is dealt with (drive replaced, or the value is fine), run on the host:",
        "  smart-health.py --accept",
    ]
    for device in sorted({p["name"] for p in problems if p["present"]}):
        report = run_text("smartctl", "-a", f"/dev/{device}")
        lines += ["", f"===== {device} =====", report or "smartctl gave no answer"]
    subject = f"SMART problem on {socket.gethostname()}: {names}"
    subprocess.run(["mail", "-s", subject, "root"], input="\n".join(lines), text=True, check=True)


def push(host, path, summary):
    subprocess.run(
        ["ssh", "-i", SSH_KEY, "-o", "StrictHostKeyChecking=accept-new", "-o", "BatchMode=yes",
         "-o", "ConnectTimeout=10", f"root@{host}", f"cat > {path}.tmp && mv {path}.tmp {path}"],
        input=json.dumps(summary) + "\n", text=True, check=True, timeout=60,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", nargs="?", default="192.168.47.15")
    parser.add_argument("path", nargs="?", default="/opt/stacks/homepage/api/smart.json")
    parser.add_argument("--accept", action="store_true",
                        help="take the current counters and drives as normal")
    args = parser.parse_args()
    accept = args.accept

    state = load_state()
    known = state["drives"]
    seen, problems = set(), []

    for drive in list_drives():
        serial, name, model = drive["serial"] or drive["name"], drive["name"], drive["model"]
        seen.add(serial)
        data = run_json("smartctl", "--json", "-a", f"/dev/{name}")
        counters = read_counters(data)
        entry = known.setdefault(serial, {"baseline": {}})
        entry.update(name=name, model=model)
        if counters and (accept or not entry["baseline"]):
            entry["baseline"] = counters if accept else first_baseline(counters)
        problems += [
            {"serial": serial, "name": name, "model": model, "text": text, "present": True}
            for text in find_problems(data, counters, entry["baseline"])
        ]

    for serial in [s for s in known if s not in seen]:
        if accept:
            del known[serial]
            continue
        gone = known[serial]
        problems.append({"serial": serial, "name": gone["name"], "model": gone["model"],
                         "text": MISSING, "present": False})

    # Worst first: the tile only has room for one.
    problems.sort(key=lambda p: p["text"] not in (FAILED, UNREADABLE, MISSING))

    # Drive names can change on a reboot, so compare by serial.
    keys = [f"{p['serial']}: {p['text']}" for p in problems]
    if not accept and any(key not in state["problems"] for key in keys):
        send_mail(problems)
    state["problems"] = keys
    save_state(state)

    if problems:
        status = f"{problems[0]['name']}: {problems[0]['text']}"
        if len(problems) > 1:
            status += f" (+{len(problems) - 1} more)"
    else:
        status = "Passed"
    bad = {p["serial"] for p in problems}
    summary = {
        "status": status,
        "drives": f"{len(known) - len(bad)} of {len(known)} OK",
        "problems": [f"{p['name']} ({p['serial']}): {p['text']}" for p in problems],
        "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    # Silent under cron, which would mail any output.
    if sys.stdout.isatty():
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    push(args.host, args.path, summary)


if __name__ == "__main__":
    main()
