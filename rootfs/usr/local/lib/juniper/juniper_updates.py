"""Update checks for Juniper.

`juniper-update-check` (run as root through pkexec, no password needed) asks
Debian for app and system updates and asks GitHub whether a newer Juniper has
been released. It writes the result to STATUS, which Settings and the
background checker read.
"""

import configparser
import os
import re
import time

STATUS = "/var/lib/juniper/update-status"
USER_CONF = os.path.join(os.path.expanduser("~"), ".config", "juniper", "updates.conf")
VERSION_FILE = "/etc/juniper/version"

FREQUENCIES = [("24", "Every day"), ("72", "Every 3 days"), ("168", "Every week"),
               ("336", "Every 2 weeks"), ("720", "Every month"), ("custom", "Custom…")]


def read_status():
    """{checked (epoch or 0), apt (count), juniper (newer version or ''), error}"""
    s = {"checked": 0, "apt": 0, "juniper": "", "juniper_tag": "", "error": "", "juniper_error": ""}
    try:
        for line in open(STATUS):
            k, _, v = line.strip().partition("=")
            s[k] = v
    except OSError:
        pass
    for k in ("checked", "apt"):
        try:
            s[k] = int(s[k])
        except (TypeError, ValueError):
            s[k] = 0
    return s


def installed_version():
    try:
        return open(VERSION_FILE).read().strip()
    except OSError:
        return "0"


def version_key(v):
    """'0.10 beta' > '0.3 beta' > '0.3 alpha'; a final release beats its beta."""
    nums = [int(n) for n in re.findall(r"\d+", v.split()[0] if v.split() else "0")]
    stage = {"alpha": 0, "beta": 1, "rc": 2}.get(v.split()[1].lower(), 3) if len(v.split()) > 1 else 3
    return nums + [0] * (4 - len(nums)), stage


def is_newer(candidate, current=None):
    if not candidate:
        return False
    return version_key(candidate) > version_key(current or installed_version())


def user_settings():
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(USER_CONF)
    s = {"auto": "yes", "every": "168", "custom_number": "1", "custom_unit": "days"}
    if cp.has_section("updates"):
        s.update(dict(cp["updates"]))
    return s


def save_user_settings(**values):
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(USER_CONF)
    if not cp.has_section("updates"):
        cp.add_section("updates")
    for k, v in values.items():
        cp.set("updates", k, str(v))
    os.makedirs(os.path.dirname(USER_CONF), exist_ok=True)
    with open(USER_CONF, "w") as f:
        cp.write(f)


def interval_hours(s=None):
    s = s or user_settings()
    if s["every"] == "custom":
        try:
            n = max(1, int(s["custom_number"]))
        except ValueError:
            n = 1
        return n * (24 if s["custom_unit"] == "days" else 1)
    try:
        return max(1, int(s["every"]))
    except ValueError:
        return 168


def check_due(s=None):
    s = s or user_settings()
    if s["auto"] != "yes":
        return False
    return time.time() - read_status()["checked"] >= interval_hours(s) * 3600


def describe_time(ts):
    if not ts:
        return "Never"
    now = time.localtime()
    t = time.localtime(ts)
    clock = time.strftime("%-I:%M %p", t)
    if t.tm_yday == now.tm_yday and t.tm_year == now.tm_year:
        return f"Today, {clock}"
    if time.time() - ts < 2 * 86400 and (now.tm_yday - t.tm_yday) % 365 == 1:
        return f"Yesterday, {clock}"
    return time.strftime("%B %-d, ", t) + clock


RESTART_FILE = "/run/juniper-restart-needed"


def restart_needed():
    """Why a restart is needed to finish an update ("kernel", "drivers", "system",
    "juniper"), or "" if none is needed."""
    try:
        with open(RESTART_FILE) as f:
            return f.readline().strip() or "system"
    except OSError:
        return "system" if os.path.exists("/run/reboot-required") else ""


RESTART_REASONS = {
    "kernel": "The update includes a new Linux kernel, the core of the system. Restart to start using it.",
    "drivers": "New drivers or firmware were installed. Restart to start using them.",
    "system": "Some important system parts were updated. Restart to finish applying them.",
    "juniper": "Restart to finish updating Juniper.",
}


def restart_reason_text(reason):
    return RESTART_REASONS.get(reason, RESTART_REASONS["system"])
