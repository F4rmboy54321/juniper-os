"""Wi-Fi, Ethernet and Bluetooth for Juniper.

Talks to NetworkManager with `nmcli` and to BlueZ with `bluetoothctl`, so it
works the same in the taskbar popup, in Settings and in first-boot setup.
Every function is safe to call when the tool or the hardware is missing.
"""

import glob
import os
import re
import shutil
import subprocess
import time


def _run(args, timeout=25):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, (r.stderr or r.stdout).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)


def _fields(line):
    """Split one line of `nmcli -t` output (':' separated, '\\:' escaped)."""
    out, cur, esc = [], [], False
    for ch in line:
        if esc:
            cur.append(ch)
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return out


# =================================================================== network
def has_networkmanager():
    return shutil.which("nmcli") is not None and _run(["nmcli", "-t", "general"], 5)[0] == 0


def devices():
    """[{device, type, state, connection}] for every network device."""
    code, out, _ = _run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"], 8)
    result = []
    if code == 0:
        for line in out.splitlines():
            f = _fields(line)
            if len(f) >= 4:
                result.append({"device": f[0], "type": f[1], "state": f[2], "connection": f[3]})
    return result


def connected_ethernet():
    """The Ethernet device that is connected, or None."""
    for d in devices():
        if d["type"] == "ethernet" and d["state"].startswith("connected"):
            return d
    return None


def wifi_device():
    for d in devices():
        if d["type"] == "wifi":
            return d
    return None


def wifi_enabled():
    code, out, _ = _run(["nmcli", "radio", "wifi"], 5)
    return code == 0 and out.strip() == "enabled"


def set_wifi_enabled(on):
    return _run(["nmcli", "radio", "wifi", "on" if on else "off"], 10)[0] == 0


def known_wifi():
    """Names of Wi-Fi networks this device has joined before."""
    code, out, _ = _run(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show"], 8)
    names = set()
    if code == 0:
        for line in out.splitlines():
            f = _fields(line)
            if len(f) >= 2 and f[1] in ("802-11-wireless", "wifi"):
                names.add(f[0])
    return names


def _list_wifi():
    code, out, _ = _run(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi",
                         "list", "--rescan", "no"], 15)
    return out if code == 0 else ""


def wifi_networks(rescan=False):
    """Visible Wi-Fi networks, the connected one first, then strongest first:
    [{ssid, signal (0-100), secure, active, known}]
    With rescan=True (or when nothing is known yet) it asks the Wi-Fi card to
    look again and waits a few seconds for the answers to come in."""
    out = "" if rescan else _list_wifi()
    if not out.strip():
        _run(["nmcli", "device", "wifi", "rescan"], 10)    # may be refused if a scan just ran
        for _ in range(8):
            time.sleep(1)
            out = _list_wifi()
            if out.strip():
                time.sleep(1)                             # let the rest of the list arrive
                out = _list_wifi() or out
                break
    known = known_wifi()
    best = {}
    for line in out.splitlines():
        f = _fields(line)
        if len(f) < 4 or not f[1]:
            continue                     # hidden networks have no name
        try:
            signal = int(f[2] or 0)
        except ValueError:
            signal = 0
        net = {"ssid": f[1], "signal": signal, "active": f[0].strip() == "*",
               "secure": f[3] not in ("", "--"), "known": f[1] in known}
        old = best.get(net["ssid"])
        if old is None or net["active"] or (net["signal"] > old["signal"] and not old["active"]):
            best[net["ssid"]] = net
    return sorted(best.values(), key=lambda n: (not n["active"], -n["signal"]))


def rfkill(kind="wlan"):
    """(turned off in software, turned off by a key/switch) for 'wlan' or 'bluetooth'."""
    soft = hard = False
    for dev in glob.glob("/sys/class/rfkill/rfkill*"):
        try:
            if open(f"{dev}/type").read().strip() != kind:
                continue
            soft = soft or open(f"{dev}/soft").read().strip() == "1"
            hard = hard or open(f"{dev}/hard").read().strip() == "1"
        except OSError:
            pass
    return soft, hard


def wifi_problem(dev):
    """A sentence explaining why Wi-Fi can't be used right now, or None."""
    _soft, hard = rfkill("wlan")
    if hard:
        return ("Wi-Fi is turned off by a key or switch on this device (airplane mode). "
                "Press the airplane or Wi-Fi key, then try again.")
    if dev and dev["state"].startswith("unavailable"):
        if not os.path.exists("/usr/sbin/wpa_supplicant") and not os.path.exists("/sbin/wpa_supplicant"):
            return ("A part Juniper needs for Wi-Fi is missing (wpasupplicant). Connect a network "
                    "cable and run: sudo apt install wpasupplicant")
        return "Wi-Fi isn't ready yet. Wait a moment, or restart the device if this keeps happening."
    return None


def active_wifi():
    for n in wifi_networks():
        if n["active"]:
            return n
    return None


def signal_icon(signal):
    if signal >= 75:
        return "network-wireless-signal-excellent-symbolic"
    if signal >= 50:
        return "network-wireless-signal-good-symbolic"
    if signal >= 25:
        return "network-wireless-signal-ok-symbolic"
    return "network-wireless-signal-weak-symbolic"


def connect_wifi(ssid, password=None, hidden=False):
    """Join a network. Returns (ok, message)."""
    if password is None and not hidden and ssid in known_wifi():
        code, _out, err = _run(["nmcli", "connection", "up", "id", ssid], 60)
    else:
        args = ["nmcli", "device", "wifi", "connect", ssid]
        if password:
            args += ["password", password]
        if hidden:
            args += ["hidden", "yes"]
        code, _out, err = _run(args, 60)
    if code == 0:
        return True, f"Connected to {ssid}"
    low = err.lower()
    if "secrets were required" in low or "802-11-wireless-security.psk" in low \
            or "no secrets" in low or "invalid passphrase" in low:
        # don't keep a saved network with the wrong password
        _run(["nmcli", "connection", "delete", "id", ssid], 10)
        return False, "That password didn't work. Check it and try again."
    if "no network with ssid" in low:
        return False, f"Couldn't find \u201c{ssid}\u201d. Move closer or check the name."
    return False, "Couldn't connect: " + (err.splitlines()[-1] if err else "unknown error")


def disconnect_wifi():
    d = wifi_device()
    return bool(d) and _run(["nmcli", "device", "disconnect", d["device"]], 15)[0] == 0


def forget_wifi(ssid):
    return _run(["nmcli", "connection", "delete", "id", ssid], 10)[0] == 0


def ip_address(device):
    code, out, _ = _run(["nmcli", "-g", "IP4.ADDRESS", "device", "show", device], 5)
    return out.split("|")[0].split("/")[0].strip() if code == 0 else ""


# ================================================================= bluetooth
def bt_available():
    if not shutil.which("bluetoothctl"):
        return False
    code, out, _ = _run(["bluetoothctl", "list"], 5)
    return code == 0 and "Controller" in out


def bt_powered():
    code, out, _ = _run(["bluetoothctl", "show"], 5)
    return code == 0 and re.search(r"Powered:\s*yes", out) is not None


def bt_problem():
    _soft, hard = rfkill("bluetooth")
    if hard:
        return ("Bluetooth is turned off by a key or switch on this device (airplane mode). "
                "Press the airplane key, then try again.")
    has_adapter = os.path.isdir("/sys/class/bluetooth") and os.listdir("/sys/class/bluetooth")
    if has_adapter and subprocess.run(["systemctl", "is-active", "--quiet", "bluetooth"]).returncode != 0:
        return "The Bluetooth service isn't running. Restart the device and try again."
    return None


def bt_set_power(on):
    if on and shutil.which("rfkill"):
        _run(["rfkill", "unblock", "bluetooth"], 5)
    return _run(["bluetoothctl", "power", "on" if on else "off"], 10)[0] == 0


def _bt_list(which=None):
    args = ["bluetoothctl", "devices"] + ([which] if which else [])
    code, out, _ = _run(args, 8)
    found = []
    for line in out.splitlines() if code == 0 else []:
        m = re.match(r"Device\s+([0-9A-F:]{17})\s+(.*)", line.strip())
        if m:
            found.append((m.group(1), m.group(2)))
    return found


def bt_info(mac):
    code, out, _ = _run(["bluetoothctl", "info", mac], 8)
    info = {"mac": mac, "name": mac, "connected": False, "paired": False, "icon": "bluetooth"}
    for line in out.splitlines() if code == 0 else []:
        k, _, v = line.strip().partition(": ")
        if k == "Name":
            info["name"] = v
        elif k == "Alias":
            info["name"] = v
        elif k == "Connected":
            info["connected"] = v == "yes"
        elif k == "Paired":
            info["paired"] = v == "yes"
        elif k == "Icon":
            info["icon"] = v
    return info


def bt_devices():
    """Paired devices: [{mac, name, connected, paired, icon}]"""
    return [bt_info(mac) for mac, _n in _bt_list("Paired")]


def bt_scan(seconds=10):
    """Look for new devices nearby. Returns [{mac, name}] of unpaired ones."""
    paired = {mac for mac, _n in _bt_list("Paired")}
    _run(["bluetoothctl", "--timeout", str(seconds), "scan", "on"], seconds + 10)
    found = []
    for mac, name in _bt_list():
        if mac not in paired and name.replace("-", ":") != mac:
            found.append({"mac": mac, "name": name})
    return found


def bt_connect(mac):
    code, _o, err = _run(["bluetoothctl", "connect", mac], 30)
    return code == 0, err


def bt_disconnect(mac):
    return _run(["bluetoothctl", "disconnect", mac], 15)[0] == 0


def bt_pair(mac):
    """Pair, trust and connect. Returns (ok, message)."""
    code, _o, err = _run(["bluetoothctl", "pair", mac], 60)
    if code != 0 and "AlreadyExists" not in err:
        return False, "Pairing didn't work. Make sure the device is in pairing mode."
    _run(["bluetoothctl", "trust", mac], 10)
    ok, _err = bt_connect(mac)
    return True, "Connected" if ok else "Paired"


def bt_remove(mac):
    return _run(["bluetoothctl", "remove", mac], 15)[0] == 0


def bt_icon(kind):
    return {"audio-headset": "audio-headset", "audio-headphones": "audio-headphones",
            "audio-card": "audio-speakers", "input-keyboard": "input-keyboard",
            "input-mouse": "input-mouse", "input-gaming": "input-gaming",
            "phone": "phone", "computer": "computer"}.get(kind, "bluetooth")
