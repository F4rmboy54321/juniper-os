"""Drivers for Juniper: find Wi-Fi, Ethernet, Bluetooth, graphics and sound
hardware, show which driver each uses, notice missing firmware, and know
which Debian packages bring the best driver and firmware for it.

On Linux most drivers are part of the kernel; what usually needs adding or
updating is the device's firmware (and sometimes an optional vendor driver).

    python3 juniper_drivers.py              list the hardware (for testing)
    python3 juniper_drivers.py allowed      packages Settings may install
"""

import glob
import os
import re
import subprocess
import sys

CATEGORIES = [
    ("wifi", "Wi-Fi", "network-wireless"),
    ("ethernet", "Ethernet", "network-wired"),
    ("bluetooth", "Bluetooth", "bluetooth"),
    ("graphics", "Graphics", "video-display"),
    ("sound", "Sound", "audio-card"),
]

KERNEL = ["linux-image-amd64"] if os.uname().machine == "x86_64" else []

# firmware packages by kernel driver name (prefix match)
FIRMWARE_BY_DRIVER = [
    ("iwlwifi", ["firmware-iwlwifi"]), ("iwlmvm", ["firmware-iwlwifi"]),
    ("ath", ["firmware-atheros"]), ("qca", ["firmware-atheros"]),
    ("rtw", ["firmware-realtek"]), ("rtl", ["firmware-realtek"]), ("r8169", ["firmware-realtek"]),
    ("r8152", ["firmware-realtek"]),
    ("brcm", ["firmware-brcm80211"]), ("b43", ["firmware-b43-installer"]),
    ("mt7", ["firmware-mediatek"]), ("mt76", ["firmware-mediatek"]),
    ("i915", ["firmware-intel-graphics", "firmware-misc-nonfree"]),
    ("xe", ["firmware-intel-graphics", "firmware-misc-nonfree"]),
    ("amdgpu", ["firmware-amd-graphics"]), ("radeon", ["firmware-amd-graphics"]),
    ("nouveau", ["firmware-nvidia-graphics"]), ("nvidia", ["firmware-nvidia-gsp"]),
    ("snd_sof", ["firmware-sof-signed", "firmware-intel-sound", "alsa-ucm-conf"]),
    ("snd_hda_intel", ["firmware-sof-signed", "firmware-intel-sound", "alsa-ucm-conf"]),
    ("bnx2", ["firmware-bnx2"]), ("bnx2x", ["firmware-bnx2x"]), ("tg3", ["firmware-misc-nonfree"]),
]
# firmware packages by the firmware file the kernel asked for
FIRMWARE_BY_FILE = [
    (r"^iwlwifi|^intel/ibt", "firmware-iwlwifi"), (r"^ath\d|^qca/", "firmware-atheros"),
    (r"^rtw|^rtl", "firmware-realtek"), (r"^brcm/", "firmware-brcm80211"),
    (r"^mediatek/|^mt7", "firmware-mediatek"), (r"^i915/|^xe/", "firmware-intel-graphics"),
    (r"^amdgpu/|^radeon/", "firmware-amd-graphics"), (r"^nvidia/", "firmware-nvidia-graphics"),
    (r"^intel/sof", "firmware-sof-signed"), (r"^bnx2", "firmware-bnx2"),
]
CATEGORY_EXTRAS = {
    "wifi": ["wireless-regdb"],
    "bluetooth": ["bluez", "bluez-firmware"],
    "graphics": ["libgl1-mesa-dri", "mesa-vulkan-drivers", "mesa-va-drivers"],
    "sound": ["alsa-ucm-conf"],
    "ethernet": [],
}
# optional vendor drivers people can pick by hand: (id, label, packages, needs non-free)
CHOICES = {
    "nvidia": ("nvidia", "NVIDIA's own driver (faster for games; needs a restart, and with "
                         "Secure Boot on you may be asked to approve it at start-up)",
               ["nvidia-driver", "firmware-nvidia-gsp", "linux-headers-amd64"], True),
    "broadcom": ("broadcom-sta", "Broadcom's own Wi-Fi driver (for older Broadcom cards that "
                                 "don't work otherwise; needs a restart)",
                 ["broadcom-sta-dkms", "linux-headers-amd64"], True),
}


def allowed_packages():
    """Every package the driver tools may install (checked by juniper-admin)."""
    pkgs = set(KERNEL)
    for _d, p in FIRMWARE_BY_DRIVER:
        pkgs.update(p)
    pkgs.update(p for _r, p in FIRMWARE_BY_FILE)
    for p in CATEGORY_EXTRAS.values():
        pkgs.update(p)
    for _i, _l, p, _n in CHOICES.values():
        pkgs.update(p)
    return pkgs


def _run(args):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _read(path):
    try:
        return open(path).read().strip()
    except OSError:
        return ""


def _driver(device_path):
    link = os.path.join(device_path, "driver")
    return os.path.basename(os.path.realpath(link)) if os.path.exists(link) else ""


def _usb_name(device_path):
    """Product name of the USB device that a sysfs path belongs to."""
    p = os.path.realpath(device_path)
    while p and p != "/":
        if os.path.exists(os.path.join(p, "product")):
            vendor = _read(os.path.join(p, "manufacturer"))
            product = _read(os.path.join(p, "product"))
            return f"{vendor} {product}".strip()
        p = os.path.dirname(p)
    return ""


def missing_firmware():
    """{driver: [firmware files the kernel couldn't find]} since start-up."""
    out = _run(["journalctl", "-k", "-b", "-o", "cat", "--no-pager"])
    missing = {}
    for line in out.splitlines():
        m = re.search(r"^(\S+) [^:]+: (?:Direct firmware load for (\S+) failed|"
                      r"firmware: failed to load (\S+))", line)
        if m:
            missing.setdefault(m[1], []).append(m[2] or m[3])
    return missing


def _pci_devices():
    out = _run(["lspci", "-vmmnnk"])
    devs = []
    for block in out.strip().split("\n\n"):
        rec = {}
        for line in block.splitlines():
            k, _, v = line.partition(":\t")
            rec[k.strip()] = v.strip()
        if rec:
            devs.append(rec)
    return devs


def _split_name(text):
    """'Intel Corporation [8086]' -> ('Intel Corporation', '8086')"""
    m = re.match(r"^(.*?)\s*\[([0-9a-f]{4})\]$", text or "")
    return (m[1], m[2]) if m else (text or "", "")


def _short_vendor(v):
    for long, short in (("Intel Corporation", "Intel"), ("Advanced Micro Devices, Inc. [AMD/ATI]", "AMD"),
                        ("Advanced Micro Devices, Inc.", "AMD"), ("NVIDIA Corporation", "NVIDIA"),
                        ("Realtek Semiconductor Co., Ltd.", "Realtek"), ("Qualcomm Atheros", "Qualcomm"),
                        ("Broadcom Inc. and subsidiaries", "Broadcom"), ("Broadcom Limited", "Broadcom"),
                        ("MEDIATEK Corp.", "MediaTek")):
        if v.startswith(long):
            return short
    return v


def devices():
    """[{category, name, driver, vendor_id, missing: [files], packages, choices}]"""
    found = []
    missing = missing_firmware()
    for rec in _pci_devices():
        cls_name, cls = _split_name(rec.get("Class", ""))
        vendor, vid = _split_name(rec.get("Vendor", ""))
        device, _did = _split_name(rec.get("Device", ""))
        cat = None
        if cls == "0280":
            cat = "wifi"
        elif cls == "0200":
            cat = "ethernet"
        elif cls.startswith("03"):
            cat = "graphics"
        elif cls in ("0403", "0401"):
            cat = "sound"
        if cat:
            name = f"{_short_vendor(vendor)} {device}".strip()
            if not name or name in ("Vendor Device",) or device.startswith("Device "):
                # no model name known (e.g. inside a virtual machine)
                title = dict((k, t) for k, t, _i in CATEGORIES)[cat]
                name = f"{title} device" + (f" ({rec.get('Driver')})" if rec.get("Driver") else "")
            found.append({"category": cat, "name": name,
                          "driver": rec.get("Driver", ""), "vendor_id": vid})
    # USB Wi-Fi / Ethernet adapters
    for net in glob.glob("/sys/class/net/*"):
        dev = os.path.join(net, "device")
        if "/usb" not in os.path.realpath(dev):
            continue
        cat = "wifi" if os.path.exists(os.path.join(net, "wireless")) else "ethernet"
        found.append({"category": cat, "name": _usb_name(dev) or os.path.basename(net),
                      "driver": _driver(dev), "vendor_id": ""})
    # Bluetooth (almost always USB, even inside laptops)
    seen = set()
    for hci in glob.glob("/sys/class/bluetooth/hci*"):
        dev = os.path.join(hci, "device")
        real = os.path.realpath(dev)
        if real in seen:
            continue
        seen.add(real)
        found.append({"category": "bluetooth", "name": _usb_name(dev) or "Bluetooth adapter",
                      "driver": _driver(dev), "vendor_id": ""})
    if not any(d["category"] == "bluetooth" for d in found):
        # a Bluetooth chip that no driver picked up
        for intf in glob.glob("/sys/bus/usb/devices/*:*"):
            if (_read(f"{intf}/bInterfaceClass"), _read(f"{intf}/bInterfaceSubClass"),
                    _read(f"{intf}/bInterfaceProtocol")) == ("e0", "01", "01"):
                found.append({"category": "bluetooth", "name": _usb_name(intf) or "Bluetooth adapter",
                              "driver": _driver(intf), "vendor_id": ""})
                break
    for d in found:
        d["missing"] = []
        for drv, files in missing.items():
            if d["driver"] and (drv == d["driver"] or drv.startswith(d["driver"])):
                d["missing"] += files
        d["packages"] = packages_for(d)
        d["choices"] = choices_for(d)
    return found


def packages_for(d):
    pkgs = list(KERNEL) + CATEGORY_EXTRAS.get(d["category"], [])
    drv = d["driver"].lower()
    for prefix, p in FIRMWARE_BY_DRIVER:
        if drv.startswith(prefix):
            pkgs += p
    for f in d.get("missing", []):
        for rx, p in FIRMWARE_BY_FILE:
            if re.search(rx, f):
                pkgs.append(p)
    if d["category"] == "bluetooth":
        # the Bluetooth chip's maker isn't always known: bring the usual firmware
        pkgs += ["firmware-iwlwifi", "firmware-realtek", "firmware-atheros",
                 "firmware-brcm80211", "firmware-mediatek"]
    if d["category"] == "wifi" and not drv:
        pkgs += ["firmware-iwlwifi", "firmware-realtek", "firmware-atheros",
                 "firmware-brcm80211", "firmware-mediatek"]
    return list(dict.fromkeys(pkgs))          # keep order, drop repeats


def choices_for(d):
    out = []
    if d["category"] == "graphics" and d["vendor_id"] == "10de":
        out.append(CHOICES["nvidia"])
    if d["category"] == "wifi" and d["vendor_id"] == "14e4":
        out.append(CHOICES["broadcom"])
    return out


def status(d):
    """(ok, text) describing how the device is doing."""
    if not d["driver"]:
        return False, "No driver is working for this device"
    if d["missing"]:
        return False, f"Missing firmware ({os.path.basename(d['missing'][0])}). Driver: {d['driver']}"
    return True, f"Working. Driver: {d['driver']}"


if __name__ == "__main__":
    if sys.argv[1:] == ["allowed"]:
        print("\n".join(sorted(allowed_packages())))
    else:
        for d in devices():
            print(d["category"], "|", d["name"], "|", status(d)[1], "|", " ".join(d["packages"]))
