"""Mouse and touchpad settings for Juniper (used by Settings and first-boot setup).

Settings are saved in an INI file (normally ~/.config/juniper/input.conf) and
applied to every connected mouse and touchpad with `xinput`.
"""

import configparser
import os
import re
import shutil
import subprocess

USER_CONF = os.path.join(os.path.expanduser("~"), ".config", "juniper", "input.conf")

# "natural" = yes means "down motion scrolls up" (content follows your fingers)
DEFAULTS = {
    "mouse": {"speed": "0", "left_handed": "no", "natural": "no"},
    "touchpad": {"enabled": "yes", "speed": "0", "tap": "yes", "natural": "yes",
                 "two_finger": "yes", "dwt": "yes"},
}
SCROLL_CHOICES = [("no", "Down motion scrolls down"), ("yes", "Down motion scrolls up")]


def _run(args):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=10)
        return r.returncode, r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def devices():
    """Connected mice and touchpads: [{id, name, touchpad, props}]"""
    if not shutil.which("xinput"):
        return []
    code, out = _run(["xinput", "list"])
    found = []
    for line in out.splitlines() if code == 0 else []:
        m = re.search(r"\u21b3\s+(.*?)\s+id=(\d+)\s+\[slave\s+pointer", line)
        if not m or "XTEST" in m[1]:
            continue
        _c, props = _run(["xinput", "list-props", m[2]])
        names = {re.sub(r"\s*\(\d+\):.*$", "", p).strip() for p in props.splitlines()[1:]}
        if "libinput Accel Speed" not in names and "libinput Tapping Enabled" not in names:
            continue                         # not a real mouse (e.g. the power button)
        found.append({"id": m[2], "name": m[1], "touchpad": "libinput Tapping Enabled" in names,
                      "props": names})
    return found


def has_touchpad():
    return any(d["touchpad"] for d in devices())


def settings(kind, path=USER_CONF):
    s = dict(DEFAULTS[kind])
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(path)
    if cp.has_section(kind):
        s.update(dict(cp[kind]))
    return s


def save(kind, key, value, path=USER_CONF, apply_now=True):
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(path)
    if not cp.has_section(kind):
        cp.add_section(kind)
    cp.set(kind, key, str(value))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        cp.write(f)
    if apply_now:
        apply(path)


def apply(path=USER_CONF):
    def yes(v):
        return "1" if v in ("yes", "true", "1") else "0"

    for d in devices():
        s = settings("touchpad" if d["touchpad"] else "mouse", path)
        props = [("libinput Accel Speed", [s["speed"]]),
                 ("libinput Natural Scrolling Enabled", [yes(s["natural"])])]
        if d["touchpad"]:
            props += [("libinput Tapping Enabled", [yes(s["tap"])]),
                      ("libinput Disable While Typing Enabled", [yes(s["dwt"])]),
                      ("libinput Scroll Method Enabled",
                       ["1", "0", "0"] if s["two_finger"] == "yes" else ["0", "1", "0"]),
                      ("Device Enabled", [yes(s["enabled"])])]
        else:
            props += [("libinput Left Handed Enabled", [yes(s["left_handed"])])]
        for prop, values in props:
            if prop in d["props"] or prop == "Device Enabled":
                subprocess.run(["xinput", "set-prop", d["id"], prop, *values], capture_output=True)
