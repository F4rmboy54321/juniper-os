"""Battery, power modes, energy saver and sleep settings for Juniper.

Sleep, screen and lid settings are stored for xfce4-power-manager (xfconf
channel "xfce4-power-manager"), which does the actual work.
"""

import configparser
import glob
import os
import shutil
import subprocess

CONF = os.path.join(os.path.expanduser("~"), ".config", "juniper", "power.conf")
XFPM = "xfce4-power-manager"

# xfce4-power-manager's numbers
DO_NOTHING, DO_SUSPEND, DO_HIBERNATE, DO_ASK, DO_SHUTDOWN = 0, 1, 2, 3, 4
LID_SCREEN_OFF, LID_SUSPEND, LID_HIBERNATE, LID_LOCK, LID_NOTHING, LID_SHUTDOWN = 0, 1, 2, 3, 4, 6

TIMES = [("1", "1 minute"), ("2", "2 minutes"), ("3", "3 minutes"), ("5", "5 minutes"),
         ("10", "10 minutes"), ("15", "15 minutes"), ("20", "20 minutes"), ("25", "25 minutes"),
         ("30", "30 minutes"), ("45", "45 minutes"), ("60", "1 hour"), ("120", "2 hours"),
         ("180", "3 hours"), ("300", "5 hours"), ("0", "Never")]
SAVER_CHOICES = [("never", "Never"), ("10", "At 10% battery"), ("20", "At 20% battery"),
                 ("30", "At 30% battery"), ("50", "At 50% battery"), ("always", "Always")]
MODES = [("power-saver", "Best power efficiency"), ("balanced", "Balanced"),
         ("performance", "Best performance")]


def _run(args, timeout=10):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def _read(path, default=None):
    try:
        return open(path).read().strip()
    except OSError:
        return default


# ================================================================= battery
def battery():
    """None on PCs without a battery, else {percent, status, minutes, charging,
    plugged_in}. minutes = time left (discharging) or until full (charging)."""
    for bat in sorted(glob.glob("/sys/class/power_supply/BAT*")):
        cap = _read(f"{bat}/capacity")
        if cap is None:
            continue
        status = _read(f"{bat}/status", "Unknown")
        now = _read(f"{bat}/energy_now") or _read(f"{bat}/charge_now")
        full = _read(f"{bat}/energy_full") or _read(f"{bat}/charge_full")
        rate = _read(f"{bat}/power_now") or _read(f"{bat}/current_now")
        minutes = None
        try:
            now, full, rate = int(now), int(full), abs(int(rate))
            if rate > 0 and status == "Discharging":
                minutes = round(now / rate * 60)
            elif rate > 0 and status == "Charging":
                minutes = round((full - now) / rate * 60)
        except (TypeError, ValueError):
            pass
        return {"percent": int(cap), "status": status, "minutes": minutes,
                "charging": status == "Charging", "plugged_in": status in ("Charging", "Full", "Not charging")}
    return None


def on_battery():
    b = battery()
    return b is not None and not b["plugged_in"]


def format_minutes(m):
    if m is None:
        return ""
    h, mins = divmod(int(m), 60)
    if h and mins:
        return f"{h} h {mins} min"
    return f"{h} h" if h else f"{mins} min"


def battery_text(b):
    if b is None:
        return ""
    if b["status"] == "Full" or (b["plugged_in"] and b["percent"] >= 99):
        return "Fully charged"
    if b["charging"]:
        left = format_minutes(b["minutes"])
        return f"Charging" + (f", full in {left}" if left else "")
    if b["plugged_in"]:
        return "Plugged in, not charging"
    left = format_minutes(b["minutes"])
    return f"About {left} left" if left else "On battery"


# ============================================================== power mode
def has_power_modes():
    return shutil.which("powerprofilesctl") is not None and _run(["powerprofilesctl", "get"])[0] == 0


def power_mode():
    code, out = _run(["powerprofilesctl", "get"])
    return out.strip() if code == 0 else "balanced"


def available_modes():
    code, out = _run(["powerprofilesctl", "list"])
    have = {k for k, _t in MODES if f"{k}:" in out} if code == 0 else set()
    return [m for m in MODES if m[0] in have] or MODES[:2]


def set_power_mode(mode):
    return _run(["powerprofilesctl", "set", mode])[0] == 0


# ============================================================ energy saver
def read_conf():
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(CONF)
    return dict(cp["power"]) if cp.has_section("power") else {}


def write_conf(**values):
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(CONF)
    if not cp.has_section("power"):
        cp.add_section("power")
    for k, v in values.items():
        cp.set("power", k, str(v))
    os.makedirs(os.path.dirname(CONF), exist_ok=True)
    with open(CONF, "w") as f:
        cp.write(f)


def saver_on():
    return read_conf().get("saver", "off") == "on"


def set_saver(on):
    """Energy saver: power-saving mode and a dimmer screen (done by juniper-power)."""
    subprocess.run(["juniper-power", "saver", "on" if on else "off"], capture_output=True)


# =========================================================== sleep & screen
def xfpm_get(prop, default):
    code, out = _run(["xfconf-query", "-c", XFPM, "-p", f"/{XFPM}/{prop}"])
    return out.strip() if code == 0 and out.strip() else str(default)


def xfpm_set(prop, value, typ="uint"):
    subprocess.run(["xfconf-query", "-c", XFPM, "-p", f"/{XFPM}/{prop}", "-n", "-t", typ,
                    "-s", str(value).lower() if typ == "bool" else str(value)], capture_output=True)


def can_hibernate():
    """Hibernate needs kernel support and swap space at least as big as the memory."""
    if "disk" not in (_read("/sys/power/state", "") or ""):
        return False
    try:
        mem = swap = 0
        for line in open("/proc/meminfo"):
            if line.startswith("MemTotal:"):
                mem = int(line.split()[1])
            elif line.startswith("SwapTotal:"):
                swap = int(line.split()[1])
        return swap >= mem > 0
    except (OSError, ValueError):
        return False


def has_lid():
    return bool(glob.glob("/proc/acpi/button/lid/*"))


def set_screen_off(minutes, on_ac=True):
    """Turn the screen off after this many idle minutes (0 = never)."""
    suffix = "ac" if on_ac else "battery"
    xfpm_set("dpms-enabled", True, "bool")
    xfpm_set(f"dpms-on-{suffix}-sleep", minutes)
    xfpm_set(f"dpms-on-{suffix}-off", minutes)


def set_sleep_after(minutes, on_ac=True):
    xfpm_set(f"inactivity-on-{'ac' if on_ac else 'battery'}", minutes)


def set_sleep_mode(mode, on_ac=True):
    xfpm_set(f"inactivity-sleep-mode-on-{'ac' if on_ac else 'battery'}", mode)
